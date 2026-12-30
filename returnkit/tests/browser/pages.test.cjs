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
  await sees(desktop, 'Get your Forma Studio card')
  await press(desktop, 'Open card')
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
  assert.equal(await owner.locator('.activity li').count(), 8)
  await press(owner, 'Show 12 more')
  assert.equal(await owner.locator('.activity li').count(), 20)
  const plot = owner.getByRole('slider', {name: /Visits by day/})
  await plot.focus()
  await owner.keyboard.press('ArrowLeft')
  assert.match(await plot.getAttribute('aria-valuetext'), /visit/)
  await check(owner, 'overview')
  for (const tab of ['Counter', 'Members', 'Shop']) {
    await owner.getByRole('link', {name: tab, exact: true}).click()
    await check(owner, tab.toLowerCase())
  }
  await owner.getByLabel('Accent color').fill('#3a2550')
  await owner.getByText('too close to read').waitFor()
})

test('points pages', {timeout: 60000}, async () => {
  await check(await open('/s/corner', kit.phone), 'points-join')
  const customer = await kit.join('corner')
  const till = await kit.till(undefined, {links: kit.ready.market})
  await type(till, customer.code)
  await sees(till, 'Add points')
  await check(till, 'points-new')
  // The on-screen number pad types into the box and refuses a third decimal.
  const pad = till.getByRole('group', {name: 'Number pad'})
  for (const key of ['7', '6', 'Delete', '5', 'Point', 'Point', '4', '0', '9']) await pad.getByRole('button', {name: key, exact: true}).click()
  assert.equal(await till.getByLabel('Sale total').inputValue(), '75.40')
  await press(till, 'Add 75 points')
  await sees(till, '75 points added')
  await check(till, 'points-added')
  await press(till, 'Use a reward')
  await check(till, 'points-amount')
  await customer.reload()
  await customer.getByText('Ready to use').waitFor()
  await check(customer, 'points-card')
  const owner = await kit.owner('grocer', 'Corner Market')
  await check(owner, 'points-overview')
  await owner.getByRole('link', {name: 'Shop', exact: true}).click()
  await check(owner, 'points-shop')
})

test('a card reads clearly in any colors a shop picks', {timeout: 60000}, async () => {
  const page = await open('/s/forma', kit.phone)
  const worst = await page.evaluate(async () => {
    const {cardView, contrast} = await import('/static/ui.js')
    const steps = ['00', '33', '66', '99', 'cc', 'ff']
    const colors = steps.flatMap(r => steps.flatMap(g => steps.map(b => `#${r}${g}${b}`)))
    const least = {}
    for (const [n, color] of colors.entries()) {
      for (const accent of [color, '#ffffff', '#000000', colors[(n * 37 + 11) % colors.length]]) {
        const card = cardView({slug: 'x', name: 'X', kind: 'punch', reward: 'Tea', goal: 3, color, accent}, {stamps: 1})
        const get = name => card.style.getPropertyValue(`--${name}`)
        // The card darkens or lightens toward one corner by up to 16% of its shade.
        const part = (hex, at) => parseInt(hex.slice(at, at + 2), 16)
        const corner = '#' + [1, 3, 5].map(at => Math.round(.84 * part(color, at) + .16 * part(get('shade'), at)).toString(16).padStart(2, '0')).join('')
        for (const back of [color, corner]) {
          for (const [name, needs] of [['on-brand', 4.5], ['accent-text', 4.5], ['accent', 3]]) least[name] = Math.min(least[name] ?? 99, contrast(get(name), back) / needs)
        }
        for (const [text, back] of [['on-accent', 'accent'], ['on-button', 'button']]) least[text] = Math.min(least[text] ?? 99, contrast(get(text), get(back)) / 4.5)
        least.button = Math.min(least.button ?? 99, contrast(get('button'), '#ffffff') / 3)
      }
    }
    return least
  })
  for (const [name, ratio] of Object.entries(worst)) assert.ok(ratio >= 1, `${name} is too faint: ${ratio}`)
})
