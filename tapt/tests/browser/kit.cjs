// Starts the app and browsers for one test file. Each file gets its own database.
const {spawn} = require('node:child_process')
const {createHmac} = require('node:crypto')
const {mkdtempSync, rmSync, writeFileSync} = require('node:fs')
const {tmpdir} = require('node:os')
const {join, resolve} = require('node:path')
const {after, before} = require('node:test')
const assert = require('node:assert/strict')
const {chromium, devices} = require('playwright')

const root = resolve(__dirname, '../..')
const PASSWORD = 'correct horse battery'
const kit = {assert, PASSWORD, phone: {...devices['iPhone 13'], defaultBrowserType: undefined}}
const SHOTS = process.env.SHOTS  // Set to a folder to save a picture of each screen.
let server, browsers = [], folder

before(async () => {
  folder = mkdtempSync(join(tmpdir(), 'tapt-'))
  server = spawn(process.env.PYTHON || 'python3', ['-W', 'ignore', '-m', 'tests.browser.server'], {cwd: root, stdio: ['ignore', 'pipe', 'inherit']})
  kit.ready = await new Promise((done, fail) => {
    server.once('exit', code => fail(new Error(`The app stopped early (${code}).`)))
    server.stdout.once('data', text => done(JSON.parse(text)))
  })
  kit.browser = await launch()
}, {timeout: 30000})

after(async () => {
  await Promise.all(browsers.map(browser => browser.close()))
  const stopped = new Promise(done => server.once('exit', done))
  server.kill('SIGINT')
  await stopped
  rmSync(folder, {recursive: true})
})

async function launch(args = []) {
  const browser = await chromium.launch({args})
  browsers.push(browser)
  return browser
}

/** A page in its own session. Any script error or blocked resource fails the test that made it. */
kit.open = async (path, options = {}, browser = kit.browser) => {
  const context = await browser.newContext({baseURL: kit.ready.url, locale: 'en-US', ...options})
  context.setDefaultTimeout(8000)
  const page = await context.newPage()
  page.problems = []
  page.on('pageerror', error => page.problems.push(String(error)))
  page.on('console', message => {
    if (/Content Security Policy|Refused to/.test(message.text())) page.problems.push(message.text())
  })
  await page.goto(path)
  return page
}

/** A browser whose camera sees this picture, as if a card were held in front of it. */
kit.camera = async picture => {
  const file = join(folder, `${browsers.length}.mjpeg`)
  writeFileSync(file, picture)
  return launch(['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', `--use-file-for-fake-video-capture=${file}`])
}

/** A photo-like frame with the page's QR code in the middle. */
kit.photograph = async page => {
  const src = await page.locator('.qr img').getAttribute('src')
  const table = await kit.browser.newPage({viewport: {width: 1280, height: 720}})
  await table.setContent(`<body style="margin:0;background:#8a8f88;display:grid;place-items:center;height:720px"><img src='${src}' width=400>`)
  const picture = await table.screenshot({type: 'jpeg', quality: 90})
  await table.close()
  return picture
}

kit.totp = secret => {
  const bits = [...secret].map(c => 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'.indexOf(c).toString(2).padStart(5, '0')).join('')
  const key = Buffer.from(bits.match(/.{8}/g).map(byte => parseInt(byte, 2)))
  const step = Buffer.alloc(8)
  step.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000) + (kit.ahead ?? 0)))
  const mac = createHmac('sha1', key).update(step).digest()
  return String((mac.readUInt32BE(mac[19] & 15) & 0x7fffffff) % 1e6).padStart(6, '0')
}

kit.join = async (slug = 'forma', options = kit.phone) => {
  const page = await kit.open(`/s/${slug}`, options)
  await page.getByRole('button', {name: 'Join for free'}).click()
  await page.getByRole('heading', {name: 'Show this at checkout'}).waitFor()
  page.code = (await page.locator('.code').textContent()).replace(/\s/g, '')
  return page
}

/** A paired counter with Sam signed in. */
kit.till = async (browser, options = {}) => {
  const page = await kit.open(`/pair#${(options.links ?? kit.ready.pair).pop()}`, {...kit.phone, ...options}, browser)
  await page.getByRole('button', {name: 'Set up this device'}).click()
  await kit.pin(page)
  return page
}
kit.pin = async page => {
  await page.getByRole('button', {name: 'Sam'}).click()
  await page.getByLabel('PIN').fill('4826')
  await page.getByRole('button', {name: 'Sign in'}).click()
  await page.getByRole('button', {name: 'Sign out Sam'}).waitFor()
}

kit.type = async (page, code) => {
  const field = page.getByLabel('Card code')
  await field.waitFor({state: 'attached'})
  await page.locator('details').evaluate(details => { details.open = true })
  await field.fill(code)
  await page.getByRole('button', {name: 'Continue'}).click()
}
/** Come back to the page, which refreshes the card at once instead of at the next check. */
kit.look = page => page.evaluate(() => { document.dispatchEvent(new Event('visibilitychange')) })
kit.sees = (page, name, role = 'heading') => page.getByRole(role, {name}).waitFor()
kit.press = (page, name) => page.getByRole('button', {name, exact: typeof name === 'string'}).click()

kit.owner = async (who = 'owner', shop = 'Forma Studio') => {
  const page = await kit.open(`/welcome#${kit.ready[who]}`)
  await page.getByLabel('New password').fill(PASSWORD)
  await kit.press(page, 'Save and continue')
  await page.waitForURL('**/login')
  await page.getByLabel('Email').fill(`${who}@example.com`)
  await page.getByLabel('Password').fill(PASSWORD)
  await kit.press(page, 'Sign in')
  await kit.sees(page, shop)
  return page
}

/** Accessibility, blocked resources and narrow screens, for whatever the page shows now. */
kit.check = async (page, name) => {
  await page.evaluate(() => Promise.all(document.getAnimations().map(each => each.finished.catch(() => {}))))
  await page.addScriptTag({path: require.resolve('axe-core/axe.min.js')}).catch(() => {})
  if (!await page.evaluate(() => 'axe' in window)) await page.evaluate(require('node:fs').readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8'))
  const found = await page.evaluate(() => window.axe.run(document, {runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice']}))
  const issues = found.violations.map(v => `${v.id}: ${v.nodes.map(n => n.target).join(' | ')}`)
  const size = page.viewportSize()
  if (SHOTS) await page.screenshot({path: `${SHOTS}/${name}.png`, fullPage: true})
  await page.setViewportSize({width: 320, height: 700})
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
  if (wide > 0) issues.push(`${wide}px too wide at 320px`)
  if (SHOTS) await page.screenshot({path: `${SHOTS}/${name}-320.png`, fullPage: true})
  await page.setViewportSize(size)
  page.problems = page.problems.filter(problem => !/axe/.test(problem) && !/addScriptTag|inline script/i.test(problem))
  assert.deepEqual([...issues, ...page.problems], [], name)
}

kit.operator = async (welcomed = () => {}) => {
  const page = await kit.open(`/welcome#${kit.ready.operator}`)
  await kit.sees(page, 'Set up your sign-in')
  await welcomed(page)
  await page.getByText('Can’t scan it?').click()
  const secret = await page.locator('fieldset code').textContent()
  await page.getByLabel('New password').fill(kit.PASSWORD)
  await page.getByLabel('6-digit code').fill(kit.totp(secret))
  await kit.press(page, 'Save and continue')
  await page.getByLabel('Email').fill('operator@example.com')
  await page.getByLabel('Password').fill(kit.PASSWORD)
  await kit.press(page, 'Sign in')
  kit.ahead = 1
  await page.getByLabel('Authenticator code').fill(kit.totp(secret))
  await kit.press(page, 'Sign in')
  await kit.sees(page, 'All shops')
  return page
}

module.exports = kit
