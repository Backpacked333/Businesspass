// The home page, from the first tap to an operator setting up the shop.
const {test} = require('node:test')
const kit = require('./kit.cjs')
const {assert, check, open, press, sees} = kit

test('a visitor plays with a card, designs one and sends it in', {timeout: 60000}, async () => {
  const page = await open('/', kit.phone)
  await sees(page, 'Your punch card, in Apple Wallet')
  assert.equal(await page.title(), 'Punch Pass | Punch cards in Apple Wallet')
  // The page stamps the front card once by itself. The visitor does the rest.
  const hint = page.getByRole('status')
  const front = page.getByRole('button', {name: 'Stamp the Side Street Barber card'})
  for (let taps = 0; !/on the house/.test(await hint.textContent()); taps++) {
    assert.ok(taps < 11, 'the card never filled up')
    await front.click()
  }
  await front.click()
  await page.locator('.hint', {hasText: '10 stamps to go'}).waitFor()
  await page.getByRole('button', {name: 'Show the Rise Bakery card'}).focus()
  await page.keyboard.press('Enter')
  await page.getByRole('button', {name: 'Stamp the Rise Bakery card'}).waitFor()
  await page.locator('.week').scrollIntoViewIfNeeded()
  await page.locator('.week.grown').waitFor()
  await check(page, 'landing')

  const card = page.locator('.proof .wallet')
  await page.getByLabel('Shop name').fill('Ana’s Pizza')
  await page.getByLabel('Reward').fill('Free pie')
  await page.getByRole('combobox', {name: 'Visits'}).selectOption('6')
  await press(page, 'Peach')
  await page.getByText('Heart', {exact: true}).locator('..').click()
  await card.getByText('Free pie').waitFor()
  assert.equal(await card.locator('.coin').count(), 1 + 6)
  await page.getByLabel('Your email or phone').fill('call me')
  await press(page, 'Send us this card')
  await page.getByText('Enter an email address or a phone number.').waitFor()
  assert.equal(await page.getByLabel('Your email or phone').getAttribute('aria-invalid'), 'true')
  await page.getByLabel('Your email or phone').fill('(201) 555-0123')
  await press(page, 'Send us this card')
  await sees(page, 'Got it!')
  await check(page, 'landing-sent')

  const operator = await kit.operator()
  await operator.getByRole('link', {name: 'Requests (1)'}).click()
  assert.equal(await operator.getByRole('link', {name: '(201) 555-0123'}).getAttribute('href'), 'tel:2015550123')
  await check(operator, 'requests')
  await press(operator, 'Set up shop')
  assert.equal(await operator.getByLabel('Web address').inputValue(), 'anas-pizza')
  await press(operator, 'Add shop')
  await operator.waitForURL('**/manage/anas-pizza#shop')
  await operator.goto('/admin#requests')
  await sees(operator, 'No requests waiting')
})

test('the home page on a desktop', {timeout: 60000}, async () => {
  const page = await open('/', {viewport: {width: 1440, height: 900}, reducedMotion: 'reduce'})
  await page.getByText('4 stamps to go').first().waitFor()
  await check(page, 'landing-desktop')
})
