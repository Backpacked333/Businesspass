// Run with node --test tests/counter.cjs. See tests/README.md for setup.
const { test } = require('node:test');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const { mkdtemp, rm } = require('node:fs/promises');
const { tmpdir } = require('node:os');
const { join, resolve } = require('node:path');
const { createInterface } = require('node:readline');
const { chromium, expect } = require('playwright/test');

async function startServer(t) {
  const dir = await mkdtemp(join(tmpdir(), 'returnkit-test-'));
  const cwd = resolve(__dirname, '..');
  const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python3';
  const env = { ...process.env };
  for (const key of Object.keys(env)) if (key.startsWith('RETURNKIT_')) delete env[key];
  const child = spawn(join(cwd, python), ['app.py'], {
    cwd, stdio: ['ignore', 'ignore', 'pipe'],
    env: { ...env, PORT: '0', FORMA_PIN: '123456', JUNIPER_PIN: '654321',
      RETURNKIT_DB: join(dir, 'test.sqlite3') },
  });
  const lines = createInterface({ input: child.stderr });
  const closed = new Promise(resolve => child.once('close', resolve));
  t.after(async () => {
    child.kill();
    await closed;
    await rm(dir, { recursive: true, force: true });
  });
  // Uvicorn prints the actual OS-assigned port once it has bound the socket.
  await once(child, 'spawn');
  for await (const line of lines) {
    const match = line.match(/Uvicorn running on (http:\/\/127\.0\.0\.1:\d+)/);
    if (match) return match[1];
    if (!line.startsWith('INFO:')) console.error(line);
  }
  throw new Error('Local app did not start');
}

async function holdOnce(page, url, result) {
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  await page.route(url, async route => {
    await gate;
    await route.fulfill(result);
  }, { times: 1 });
  return release;
}

// Hold A's result until B is displayed. Both canceling A and ignoring its
// late response are valid ways of preventing A from replacing B.
async function checkLateLookup(page, a, b) {
  const url = '/api/forma/members/' + a;
  const release = await holdOnce(page, url, { response: await page.request.get(url) });
  const field = page.locator('#customer');
  const preview = page.locator('#preview');
  const [lookup] = await Promise.all([page.waitForRequest(url), field.fill(a)]);
  try {
    await field.fill(b);
    await expect(preview).toContainText(b.slice(-4));
    await expect(preview).toContainText(/3\s*\/\s*4/);
  } finally {
    release();
  }
  await (await lookup.response())?.finished();
  await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
  await expect(preview).toContainText(b.slice(-4));
  await expect(preview).toContainText(/3\s*\/\s*4/);
  expect((await preview.innerText()).replace(/\s/g, '')).not.toContain(b);
  await expect(preview.locator('img[src*="qr.svg"]')).toHaveCount(0);
}

async function setup(t) {
  const baseURL = await startServer(t);
  const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL });
  t.after(() => browser.close());
  const page = await browser.newPage({ baseURL });
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  t.after(() => expect(errors).toEqual([]));
  const $ = id => page.locator('#' + id);
  const read = async path => {
    const response = await page.request.get('/api/' + path);
    expect(response.status()).toBe(200);
    return response.json();
  };
  async function signIn(pin) {
    await $('pin').fill(pin);
    await $('pin').press('Enter');
    await expect($('customer')).toBeVisible();
  }
  async function enroll(pin) {
    await $('join').click();
    await expect($('member')).toHaveText(/[A-Z2-9]{4}\s[A-Z2-9]{4}\s[A-Z2-9]{4}/);
    const code = (await $('member').innerText()).replace(/\s/g, '');
    await $('staff').click();
    await signIn(pin);
    return code;
  }
  async function visit(member, number, selected = false) {
    if (!selected) await $('customer').fill(member);
    await expect($('change')).toBeVisible();
    await expect($('preview')).toContainText(member.slice(-4));
    await $('receipt').fill('T00' + number);
    await $('visit').click();
    await expect($('visits')).toHaveText(String(number));
  }

  await page.goto('/join/forma');
  return { page, $, read, signIn, enroll, visit };
}

test('Counter uses the selected member and redeems each reward once', { timeout: 60000 }, async t => {
  const { page, $, read, signIn, enroll, visit } = await setup(t);
  const a = await enroll('123456');
  const second = await page.request.post('/api/forma/join', { data: {} });
  expect(second.status()).toBe(200);
  const b = (await second.json()).member;
  for (let n = 1; n <= 3; n++) await visit(b, n);
  await checkLateLookup(page, a, b);
  await visit(b, 4, true);
  await expect($('preview')).toContainText(/1 guest pass ready/i);
  await $('redeem-now').click();
  await expect($('receipt')).toHaveValue('');
  await $('receipt').fill('T004');
  await $('confirm-redeem').click();
  await expect($('alert')).toContainText(/already used/i);
  expect((await read('forma/members/' + b)).rewards).toBe(1);
  // A delayed totals failure must not suppress the confirmed redemption.
  const releaseStats = await holdOnce(page, '/api/forma/stats', {
    status: 503, json: { detail: 'Database unavailable.' },
  });
  try {
    await $('receipt').fill('T005');
    await $('receipt').press('Enter');
    await expect($('next-member')).toBeVisible();
  } finally {
    releaseStats();
  }
  await expect($('stats-warning')).toBeVisible();
  await expect($('next-member')).toBeVisible();
  await $('retry-stats').click();
  await expect($('stats-warning')).toBeHidden();
  await expect($('totals')).toContainText(/Redeemed\s*1/i);
  await $('next-member').click();
  await expect($('customer')).toHaveValue('');
  await expect($('receipt')).toHaveValue('');
  await expect($('preview').filter({ hasText: b.slice(-4) })).toHaveCount(0);
  await expect($('redeem-now')).toBeHidden();
  await $('customer').fill(b);
  await expect($('preview')).toContainText(b.slice(-4));
  await expect($('redeem:visible:enabled')).toHaveCount(0);
  expect(await read('forma/members/' + b)).toMatchObject({ visits: 4, stamps: 0, rewards: 0 });
  expect((await read('forma/members/' + a)).visits).toBe(0);
  await $('mine').click();
  await expect($('member')).toContainText(a.slice(-4));

  await page.setViewportSize({ width: 375, height: 750 });
  await $('shop').selectOption('juniper');
  const coffee = await enroll('654321');
  for (let n = 1; n <= 8; n++) await visit(coffee, n);
  await expect($('redeem-now')).toBeVisible();
  expect(await read('juniper/members/' + coffee)).toMatchObject({ visits: 8, stamps: 0, rewards: 1 });
  expect(await read('forma/stats')).toEqual({ members: 2, visits: 4, repeaters: 1, redemptions: 1 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await $('redeem-now').click();
  await $('receipt').fill('T009');
  await page.context().clearCookies({ name: 'staff_juniper' });
  await $('confirm-redeem').click();
  await expect($('pin')).toBeVisible();
  await expect($('confirm-redeem')).toBeHidden();
  await expect($('preview')).toBeHidden();
  expect((await read('juniper/members/' + coffee)).rewards).toBe(1);

  // The event commits at the server, but the browser loses the reply.
  await signIn('654321');
  await $('customer').fill(coffee);
  await $('redeem').click();
  await $('receipt').fill('T009');
  await page.route('/api/juniper/event', async route => {
    await route.fetch();
    await route.abort('failed');
  }, { times: 1 });
  await $('confirm-redeem').click();
  await expect($('alert')).toContainText(/unknown.*same number/i);
  await expect($('receipt')).toHaveValue('T009');
  expect((await read('juniper/members/' + coffee)).rewards).toBe(0);
  const [retry] = await Promise.all([
    page.waitForResponse('/api/juniper/event'), $('confirm-redeem').click(),
  ]);
  expect(retry.status()).toBe(409);
  expect(retry.request().postDataJSON()).toEqual({ member: coffee, action: 'redeem', receipt: 'T009' });
  await expect($('alert')).toContainText(/already used.*unknown/i);
  await expect($('result')).toBeHidden();
  expect((await read('juniper/stats')).redemptions).toBe(1);

  // A temporary failure keeps the saved card. A confirmed 404 clears it.
  await $('shop').selectOption('forma');
  await expect($('member')).toContainText(a.slice(-4));
  const saved = '/api/forma/members/' + a;
  await page.route(saved, route => route.fulfill({
    status: 503, json: { detail: 'Database unavailable.' },
  }), { times: 1 });
  await $('refresh').click();
  await expect($('alert')).toContainText(/saved code/i);
  await $('retry').click();
  await expect($('member')).toBeVisible();
  expect((await $('member').innerText()).replace(/\s/g, '')).toBe(a);
  await page.route(saved, route => route.fulfill({
    status: 404, json: { detail: 'Card not found at this store.' },
  }), { times: 1 });
  await $('refresh').click();
  await expect($('join')).toBeVisible();
  await expect($('alert')).toContainText(/removed|not found|join again/i);
  await expect($('notice')).not.toContainText(/card updated/i);
  await page.reload();
  await expect($('join')).toBeVisible();
});

test('Redeeming a saved pass preserves the other pass and partial progress', { timeout: 60000 }, async t => {
  const { $, read, enroll, visit } = await setup(t);
  const member = await enroll('123456');
  const balance = () => read('forma/members/' + member);
  for (let n = 1; n <= 9; n++) {
    await visit(member, n);
    if (n === 4 || n === 8) {
      await expect($('redeem-now')).toBeVisible();
      await $('next-member').click();
      await expect($('customer')).toHaveValue('');
    }
  }
  await $('customer').fill(member);
  await expect($('preview')).toContainText(/2 guest passes ready/i);
  await expect($('fraction')).toHaveText('1 / 4');
  await $('redeem').click();
  await $('receipt').fill('SAVED');
  await $('cancel').click();
  await expect($('receipt')).toHaveValue('');
  expect(await balance()).toMatchObject({ visits: 9, stamps: 1, rewards: 2 });
  await $('redeem').click();
  await $('receipt').fill('SAVED');
  await $('confirm-redeem').click();
  await expect($('summary')).toContainText(/1 pass left.*1 of 4 stamps/i);
  await expect($('redemptions')).toHaveText('1');
  await $('next-member').click();
  await $('mine').click();
  await expect($('preview')).toContainText(/1 guest pass ready/i);
  await expect($('fraction')).toHaveText('1 / 4');
  expect(await balance()).toMatchObject({ visits: 9, stamps: 1, rewards: 1 });
});
