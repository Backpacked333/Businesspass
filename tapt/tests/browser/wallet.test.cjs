// Wallet cards on screen, and the counter as an app on the home screen.
const {readFileSync} = require('node:fs')
const {test} = require('node:test')
const {devices} = require('playwright')
const kit = require('./kit.cjs')
const {assert, check, open, press, sees, type} = kit

const android = {...devices['Pixel 7'], defaultBrowserType: undefined}
const apple = page => page.getByRole('link', {name: 'Add to Apple Wallet'})
const google = page => page.getByRole('link', {name: 'Add to Google Wallet'})

test('connect both wallets, save a card and see it update', {timeout: 60000}, async () => {
  const before = await kit.join('fern')
  assert.equal(await apple(before).count() + await google(before).count(), 0)  // Nothing connected, so nothing offered.

  const boss = await kit.operator()
  await boss.getByRole('link', {name: 'Wallets'}).click()
  await sees(boss, 'Phone wallets')
  await press(boss, 'Connect Apple Wallet')
  await check(boss, 'wallet-connect')
  const [download] = await Promise.all([boss.waitForEvent('download'), press(boss, 'Download the request file')])
  assert.equal(download.suggestedFilename(), 'wallet.certSigningRequest')
  const request = readFileSync(await download.path(), 'utf8')
  const wrong = {name: 'pass.cer', mimeType: 'application/x-x509-ca-cert', buffer: Buffer.from('not a certificate')}
  await boss.getByLabel('Certificate from Apple').setInputFiles(wrong)
  await press(boss, 'Connect')
  await boss.getByRole('alert').filter({hasText: 'certificate'}).waitFor()
  const {file} = await boss.evaluate(async request => (await fetch('/test/certificate', {method: 'POST',
    headers: {'Content-Type': 'application/json'}, body: JSON.stringify({request})})).json(), request)
  await boss.getByLabel('Certificate from Apple').setInputFiles({...wrong, buffer: Buffer.from(file, 'base64')})
  await press(boss, 'Connect')
  await boss.getByText('Connected as pass.com.example.cards').waitFor()
  await press(boss, 'Connect Google Wallet')
  await boss.getByLabel('Issuer ID').fill(kit.ready.google.issuer)
  await boss.getByLabel('Service account key').setInputFiles({name: 'key.json', mimeType: 'application/json', buffer: Buffer.from(kit.ready.google.file)})
  await press(boss, 'Connect')
  await boss.getByText(`Connected as ${kit.ready.google.issuer}`).waitFor()
  await check(boss, 'wallet-home')

  await before.reload()
  await apple(before).waitFor()
  assert.equal(await google(before).count(), 0)  // An iPhone is only offered its own.
  await check(before, 'wallet-card')
  const pass = await Promise.all([before.waitForEvent('download'), apple(before).click()]).then(([saved]) => saved)
  assert.equal(pass.suggestedFilename(), 'fern.pkpass')

  const pixel = await kit.join('fern', android)
  await google(pixel).waitFor()
  assert.equal(await apple(pixel).count(), 0)
  const save = await pixel.request.get(await google(pixel).getAttribute('href'), {maxRedirects: 0})  // Never followed: that page is Google's.
  assert.match(save.headers().location, /^https:\/\/pay\.google\.com\/gp\/v\/save\//)
  const laptop = await kit.join('fern', {})
  assert.equal(await apple(laptop).count() + await google(laptop).count(), 2)
  await check(laptop, 'wallet-desktop')

  // A stamp asks for the update in the background, even when that request fails.
  const till = await kit.till(undefined, {links: kit.ready.cafe})
  let asked = 0
  await till.route('**/api/counter/send', route => { asked++; return route.abort() })
  await type(till, before.code)
  await sees(till, 'Stamp added')
  assert.equal(asked, 1)
  assert.deepEqual(till.problems, [])

  await boss.goto('/manage/fern#shop')
  await sees(boss, 'Wallet cards')
  await boss.getByText('Use this shop’s own Apple or Google account').click()
  await check(boss, 'wallet-shop')
  await boss.getByLabel('Phone').fill('call us')
  await press(boss, 'Save changes')
  await boss.getByRole('alert').filter({hasText: 'phone'}).waitFor()
  assert.equal(await boss.getByLabel('Phone').getAttribute('aria-invalid'), 'true')
  await boss.getByLabel('Address', {exact: true}).fill('')
  await boss.getByLabel('Phone').fill('2015550123')
  await boss.context().grantPermissions(['geolocation'])
  await boss.context().setGeolocation({latitude: 40.81261, longitude: -73.96264})
  await press(boss, 'Use where I am now')
  await boss.waitForFunction(() => document.querySelector('[name=location]').value === '40.81261, -73.96264')
  await press(boss, 'Save changes')
  await boss.getByText('Add the shop’s address.').waitFor()
  await before.reload()
  await sees(before, 'Show this at checkout')
  assert.equal(await apple(before).count(), 0)
  await press(boss, 'Turn off')
  await boss.getByRole('dialog').getByRole('button', {name: 'Turn off'}).click()
  await press(boss, 'Turn on')
  assert.deepEqual([...boss.problems, ...before.problems], [])
})

test('a wallet that can’t be reached leaves the card usable', {timeout: 30000}, async () => {
  const customer = await kit.join('corner')
  await customer.goto('/api/shops/corner/wallet/apple')
  await customer.getByText('That couldn’t be added to your wallet').waitFor()
  await sees(customer, 'Show this at checkout')
  assert.equal(new URL(customer.url()).search, '')
})

test('the counter installs as an app and pairs from inside it', {timeout: 60000}, async () => {
  const owner = await kit.owner()
  await owner.getByRole('navigation').getByRole('link', {name: 'Counter'}).click()
  await press(owner, 'Add a device')
  await owner.getByLabel('Name').fill('Tablet')
  await press(owner, 'Continue')
  await sees(owner, 'Scan this with the counter device')
  const till = await open('/counter', kit.phone, await kit.camera(await kit.photograph(owner)))
  const manifest = await till.evaluate(async () => (await fetch(document.querySelector('link[rel=manifest]').href)).json())
  assert.deepEqual([manifest.display, manifest.start_url], ['standalone', '/counter'])
  for (const {src, sizes} of manifest.icons) {
    const size = await till.evaluate(async src => { const i = new Image(); i.src = src; await i.decode(); return `${i.naturalWidth}x${i.naturalHeight}` }, src)
    assert.equal(size, sizes)
  }
  await press(till, 'Scan the setup code')
  await sees(till, 'Use this device at the counter?')
  await press(till, 'Set up this device')
  await kit.pin(till)
  assert.deepEqual(till.problems, [])

  // A loyalty card, or anything else, isn't a setup code. Without a camera there is still a way in.
  const card = await kit.join('fern')
  const wrong = await open('/counter', kit.phone, await kit.camera(await kit.photograph(card)))
  await press(wrong, 'Scan the setup code')
  await wrong.getByText('That isn’t a setup code').waitFor()
  await check(wrong, 'setup-scan')
  const blind = await open('/counter', kit.phone)
  await press(blind, 'Scan the setup code')
  await blind.getByText('open the setup link in this browser').waitFor()
})
