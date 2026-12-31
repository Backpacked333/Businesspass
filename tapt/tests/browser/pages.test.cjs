// Every page at phone and desktop sizes: accessibility, narrow screens, keyboard use.
const {test} = require('node:test')
const kit = require('./kit.cjs')
const {assert, check, open, press, sees, type} = kit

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
  const setup = await kit.operator(page => check(page, 'welcome'))
  await check(setup, 'home')
  for (const tab of ['Requests', 'Wallets', 'People']) {
    await setup.getByRole('link', {name: tab}).click()
    await check(setup, `home-${tab.toLowerCase()}`)
  }
  await setup.getByRole('link', {name: 'Shops'}).click()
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
  // From a group on the overview to one person's card.
  await owner.getByRole('link', {name: 'Overview'}).click()
  await owner.getByRole('link', {name: /Regulars/}).click()
  assert.equal(await owner.getByRole('button', {name: 'Regulars'}).getAttribute('aria-pressed'), 'true')
  await owner.getByText(/^Showing 1\d members$/).waitFor({state: 'attached'})
  await owner.getByLabel('Search members').fill('member 14')
  await owner.getByText('Showing 1 member', {exact: true}).waitFor({state: 'attached'})
  await press(owner, /Member 14/)
  await sees(owner, 'Member 14')
  await check(owner, 'member')
  await press(owner, 'Erase their details')
  await press(owner, 'Erase details')
  await owner.getByText('Details erased').waitFor()
  await owner.getByRole('link', {name: 'Shop', exact: true}).click()
  await owner.locator('.preview .wallet').waitFor()
  await press(owner, 'Browser')
  await owner.locator('.preview .pass').waitFor()
  await owner.getByText('Gradient', {exact: true}).click()
  await owner.getByText('Apple Wallet only allows one flat color').waitFor()
  await owner.getByLabel('Stamp color').fill(await owner.getByLabel('Main color').inputValue())
  await owner.getByText('hard to see on this background').waitFor()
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
    const {cardView} = await import('/static/ui.js')
    const {contrast, mix} = await import('/static/color.js')
    const steps = ['00', '33', '66', '99', 'cc', 'ff']
    const colors = steps.flatMap(r => steps.flatMap(g => steps.map(b => `#${r}${g}${b}`)))
    const least = {}
    for (const [n, color] of colors.entries()) {
      const other = colors[(n * 37 + 11) % colors.length]
      for (const [color2, accent] of [[color, color], [other, '#ffffff'], ['#ffffff', '#000000'], [colors[(n * 61 + 5) % colors.length], other]]) {
        const card = cardView({slug: 'x', name: 'X', kind: 'punch', reward: 'Tea', goal: 3, style: 'dots', shape: 'round', mark: 'star', fill: color2 === color ? 'solid' : 'gradient', color, color2, accent}, {stamps: 1})
        const get = name => card.style.getPropertyValue(`--${name}`), note = (name, ratio) => { least[name] = Math.min(least[name] ?? 99, ratio) }
        // All along the background, from where its gradient starts to where it ends.
        for (let along = 0; along <= 1; along += .125) {
          const back = mix(get('brand'), get('end'), along)
          for (const [name, needs] of [['on-brand', 4.5], ['soft', 4.5], ['stamp', 3]]) note(name, contrast(get(name), back) / needs)
        }
        note('on-button', contrast(get('on-button'), get('button')) / 4.5)
        note('button', contrast(get('button'), '#ffffff') / 3)
      }
    }
    return least
  })
  for (const [name, ratio] of Object.entries(worst)) assert.ok(ratio >= 1, `${name} is too faint: ${ratio}`)
})
