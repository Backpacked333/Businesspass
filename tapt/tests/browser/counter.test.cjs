// The counter when things go wrong: lost replies, no camera, wrong codes, lost cards.
const {test} = require('node:test')
const kit = require('./kit.cjs')
const {assert, open, press, sees, type} = kit

test('a lost reply can be retried without a second stamp', {timeout: 60000}, async () => {
  const customer = await kit.join()
  const till = await kit.till()
  let drop = true
  await till.route('**/api/counter/stamp', async route => {
    if (!drop) return route.continue()
    await route.fetch()  // The server saves it, then the connection drops.
    await route.abort()
  })
  await type(till, customer.code)
  await sees(till, 'Not sure that went through')
  await till.reload()  // Even a reload keeps the unanswered action.
  await sees(till, 'Not sure that went through')
  drop = false
  await press(till, 'Try again')
  await sees(till, 'Stamp added')
  await till.getByText('1 of 3 stamps').waitFor()
  await press(till, 'Scan next customer')
  await type(till, customer.code)
  await sees(till, 'Already stamped')
  assert.deepEqual(till.problems, [])
})

test('undo goes away after a minute', {timeout: 60000}, async () => {
  const customer = await kit.join()
  const till = await kit.till()
  await till.clock.install()
  await type(till, customer.code)
  await sees(till, 'Stamp added')
  await till.getByRole('button', {name: 'Undo this'}).waitFor()
  await till.clock.runFor(61000)
  await till.getByRole('button', {name: 'Undo this'}).waitFor({state: 'detached'})
})

test('a lost card is replaced and the old one stops working', {timeout: 60000}, async () => {
  const customer = await open('/s/forma', kit.phone)
  await customer.getByText('Add your name and email').click()
  await customer.getByLabel('Name').fill('Ana')
  await customer.getByLabel('Email', {exact: true}).fill('Ana@Example.com')
  assert.equal(await customer.getByLabel('may email me offers').isChecked(), false)
  await press(customer, 'Join for free')
  await sees(customer, 'Show this at checkout')
  const till = await kit.till()
  await press(till, 'Customer lost their card')
  await till.getByLabel('Email').fill('nobody@example.com')
  await press(till, 'Find card')
  await till.getByText('No card uses that email').waitFor()
  await till.getByLabel('Email').fill('ana@example.com')
  await press(till, 'Find card')
  await till.getByText('Ana', {exact: true}).waitFor()
  await press(till, 'Replace card')
  await till.getByRole('dialog').getByRole('button', {name: 'Replace card'}).click()
  await sees(till, 'New card ready')
  const code = (await till.locator('.code').textContent()).replace(/\s/g, '')

  await customer.reload()
  await customer.getByText('no longer works').waitFor()
  const phone = await open(`/s/forma#${code}`, kit.phone)
  await press(phone, 'Open card')
  await sees(phone, 'Show this at checkout')
  assert.equal(new URL(phone.url()).hash, '')
  await phone.goto('/s/forma#ABCDEFGHJKLM')  // A dead link leaves the working card alone.
  await press(phone, 'Open the other card')
  await phone.getByText('This is still your card').waitFor()
  await sees(phone, 'Show this at checkout')
  await sees(await open('/s/forma#%', kit.phone), 'Get your Forma Studio card')
  await phone.reload()
  await sees(phone, 'Show this at checkout')

  // The counter also reads the private link itself, from the replacement screen.
  const reader = await kit.till(await kit.camera(await kit.photograph(till)))
  await sees(reader, 'Stamp added')
})

test('other QR codes are refused and the code can be typed', {timeout: 60000}, async () => {
  const office = await kit.owner()
  await office.getByRole('link', {name: 'Counter', exact: true}).click()
  await press(office, 'Add a device')
  await office.getByLabel('Name').fill('Spare')
  await press(office, 'Continue')
  await sees(office, 'Scan this with the counter device')
  const till = await kit.till(await kit.camera(await kit.photograph(office)))
  await till.getByText('isn’t a loyalty card').waitFor()
  await type(till, 'WRONG')
  await sees(till, 'That didn’t work')
  await press(till, 'Scan again')
  await type(till, 'ABCDEFGHJKLM')
  await sees(till, 'Card not found')

  // Receipts, once the owner turns them on.
  await press(office, 'Close')
  await office.getByRole('link', {name: 'Shop', exact: true}).click()
  await office.getByLabel('Ask for a receipt number').check()
  await office.getByLabel('Minutes between visits').fill('0')
  await press(office, 'Save changes')
  await office.getByText('Saved', {exact: true}).waitFor()
  await till.reload()
  const [first, second] = [await kit.join(), await kit.join()]
  await type(till, first.code)
  await till.getByLabel('Receipt number').fill('A1')
  await press(till, 'Add stamp')
  await sees(till, 'Stamp added')
  await press(till, 'Scan next customer')
  await type(till, second.code)
  await till.getByLabel('Receipt number').fill('a1')
  await press(till, 'Add stamp')
  await till.getByText('already used here').waitFor()
  await till.getByLabel('Receipt number').fill('A2')
  await press(till, 'Add stamp')
  await sees(till, 'Stamp added')

  // A reward refused for its receipt stays a reward, and must not become a stamp.
  for (const receipt of ['B1', 'B2']) {
    await press(till, 'Scan next customer')
    await type(till, second.code)
    await till.getByLabel('Receipt number').fill(receipt)
    await press(till, 'Add stamp')
    await sees(till, receipt === 'B1' ? 'Stamp added' : 'Reward earned')
  }
  await press(till, 'Use it now')
  await till.getByLabel('Receipt number').fill('A1')
  await press(till, 'Yes, use it now')
  await till.getByText('already used here').waitFor()
  await sees(till, 'Use 1 Guest pass?')
  await till.getByLabel('Receipt number').fill('B3')
  await press(till, 'Yes, use it now')
  await sees(till, 'Give them: Guest pass')
  await till.getByText('0 of 3 stamps').waitFor()

  // Removing the device ends its access at once.
  await office.getByRole('link', {name: 'Counter', exact: true}).click()
  await sees(office, 'Counter devices')
  for (let left = await office.getByRole('button', {name: 'Remove'}).count(); left; left--) {
    await office.getByRole('button', {name: 'Remove'}).first().click()
    await press(office, 'Remove device')
    await office.waitForFunction(n => [...document.querySelectorAll('main button')].filter(b => b.textContent === 'Remove').length === n, left - 1)
  }
  await press(till, 'Scan next customer')
  await type(till, first.code)
  await sees(till, 'Set up this counter')
  for (const page of [office, till]) assert.deepEqual(page.problems, [])
})
