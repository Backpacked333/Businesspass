// Every page at phone and desktop sizes: accessibility, narrow screens, keyboard use.
const {test} = require('node:test')
const kit = require('./kit.cjs')
const {assert, open, press, sees, type} = kit
const SHOTS = process.env.SHOTS  // Set to a folder to save a picture of each screen.

async function check(page, name) {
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

test('customer and counter pages', {timeout: 60000}, async () => {
  const visitor = await open('/s/forma', kit.phone)
  await sees(visitor, 'Get your Forma Studio card')
  await visitor.getByText('Add your name and email').click()
  await check(visitor, 'join')
  const customer = await kit.join()
  await check(customer, 'card')
  const desktop = await open(`/s/forma#${customer.code}`)
  await sees(desktop, 'Show this at checkout')
  await check(desktop, 'card-desktop')
  // A link to another card asks before replacing the one already here.
  const other = await kit.join()
  await desktop.goto(`/s/forma#${other.code}`)
  await sees(desktop, 'Open a different card?')
  await press(desktop, 'Cancel')
  await desktop.getByText(`Card ${customer.code.slice(-4)}`).waitFor()
  await check(await open('/privacy'), 'privacy')
  await check(await open('/counter', kit.phone), 'counter-new')

  const till = await kit.till(await kit.camera(await kit.photograph(await open('/s/forma', kit.phone).then(async page => {
    await page.locator('main').evaluate(main => { main.innerHTML = '<div class="qr"><img alt="" src="data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\'/%3E"></div>' })
    return page
  }))))
  await sees(till, 'Scan a card')
  await check(till, 'scan')
  await type(till, customer.code)
  await sees(till, 'Stamp added')
  await check(till, 'stamped')
  for (let n = 0; n < 2; n++) {
    await press(till, 'Scan next customer')
    await type(till, customer.code)
    await press(till, 'Add another stamp anyway')
    await sees(till, n ? 'Reward earned' : 'Stamp added')
  }
  await check(till, 'earned')
  await customer.reload()
  await customer.getByText('1 reward ready to use').waitFor()
  await check(customer, 'card-reward')
  await press(till, 'Sign out Sam')
  await sees(till, 'Who’s at the counter?')
  await check(till, 'staff')
})

test('owner and operator pages', {timeout: 60000}, async () => {
  await check(await open('/login'), 'login')
  const setup = await open(`/welcome#${kit.ready.operator}`)
  await sees(setup, 'Set up your sign-in')
  await check(setup, 'welcome')
  await setup.getByText('Can’t scan it?').click()
  const secret = await setup.locator('fieldset code').textContent()
  await setup.getByLabel('New password').fill(kit.PASSWORD)
  await setup.getByLabel('6-digit code').fill(kit.totp(secret))
  await press(setup, 'Save and continue')
  await setup.getByLabel('Email').fill('operator@example.com')
  await setup.getByLabel('Password').fill(kit.PASSWORD)
  await press(setup, 'Sign in')
  kit.ahead = 1
  await setup.getByLabel('Authenticator code').fill(kit.totp(secret))
  await press(setup, 'Sign in')
  await sees(setup, 'All shops')
  await check(setup, 'home')
  await press(setup, 'Add a shop')
  await check(setup, 'new-shop')

  const owner = await kit.owner()
  const plot = owner.getByRole('slider', {name: /Visits by day/})
  await plot.focus()
  await owner.keyboard.press('ArrowLeft')
  assert.match(await plot.getAttribute('aria-valuetext'), /visit/)
  await check(owner, 'overview')
  for (const tab of ['Counter', 'Members', 'Shop']) {
    await owner.getByRole('link', {name: tab, exact: true}).click()
    await check(owner, tab.toLowerCase())
  }
  await owner.getByLabel('Stamp color').fill('#3a2550')
  await owner.getByText('too close to read').waitFor()
})
