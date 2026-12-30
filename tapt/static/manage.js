// One shop: how it's doing, the counter, members and settings.
import {$, api, ask, copy, dialog, dollars, engraving, failure, field, form, h, icon, link, paint, points, primary, product, shareLink, show, signIn, signView, tick,
  toast} from './ui.js'
import {brandFields, number, percent, preview, shopValues, timezones} from './fields.js'
import {connections} from './wallet.js'

const slug = location.pathname.split('/')[2]
const base = `/api/manage/${slug}`
const TABS = {overview: 'Overview', counter: 'Counter', members: 'Members', shop: 'Shop'}
let data

$('#out').addEventListener('click', async () => {
  await api('/api/logout', {}).catch(() => {})
  location.assign('/login')
})

async function load() {
  try {
    data = await api(base)
  } catch (problem) {
    return signIn(problem) || failure(problem, load)
  }
  $('#out').hidden = false
  document.title = `${data.shop.name} · ${product}`
  render()
}

/** Send a change, say it worked, and redraw. */
async function change(path, body, done) {
  try {
    const result = await api(base + path, body)
    if (done) toast(done)
    await load()
    return result
  } catch (problem) {
    if (!signIn(problem)) toast(problem.message)
  }
}

/** Update cards saved in phone wallets now. The server also retries by itself. */
const sendWallets = () => { if (data.wallet.saved) api(`${base}/send`, {}).catch(() => {}) }

function render() {
  const {shop} = data
  const tab = location.hash.slice(1) in TABS ? location.hash.slice(1) : 'overview'
  paint(document.body, shop)
  show(h('div', {className: 'hero'}, engraving(slug), data.account.role === 'operator' && h('a', {className: 'back', href: '/admin'}, icon('back'), 'All shops'),
    h('div', {className: 'title'}, h('h1', {}, shop.name), shop.status === 'paused' && h('span', {className: 'badge'}, 'Paused'),
      h('a', {href: data.url, target: '_blank', rel: 'noopener'}, 'Customer page')),
    h('nav', {className: 'tabs', 'aria-label': 'Shop sections'}, Object.entries(TABS).map(([id, label]) =>
      h('a', {href: `#${id}`, 'aria-current': id === tab ? 'page' : null}, label)))),
    {overview, counter, members, shop: settings}[tab]())
}
addEventListener('hashchange', () => { if (data) render() })

// --- overview --------------------------------------------------------------------

function overview() {
  const {totals, month, daily, recent, devices, staff} = data
  const setUp = devices.length && staff.some(person => person.active)
  return [
    !setUp && h('section', {className: 'panel'}, h('h2', {}, 'Get ready to open'), h('ol', {className: 'steps'},
      h('li', {}, 'Check the card, reward and logo under ', h('a', {href: '#shop'}, 'Shop'), '.'),
      h('li', {}, 'Add your team and a counter device under ', h('a', {href: '#counter'}, 'Counter'), '.'),
      h('li', {}, 'Print the sign from the same page and put it where customers pay.'))),
    h('div', {className: 'board'}, h('dl', {className: 'tiles'}, [
      ['Members', number(totals.members), month.joined && month.joined < totals.members ? `${number(month.joined)} new in 30 days` : ''],
      ['Visits, 30 days', number(daily.reduce((sum, day) => sum + day.visits, 0)), change30(month)],
      ['Repeat rate', percent(totals.repeaters, totals.visitors), ''],
      ['Rewards used', number(totals.redeemed), totals.rewards_ready ? `${number(totals.rewards_ready)} waiting to be used` : '']].map(figure)), chart(daily)),
    h('p', {className: 'fine'}, 'Repeat rate is the share of visiting customers who have come back at least once.',
      data.shop.kind === 'points' && ` ${dollars(totals.sales_cents)} in sales recorded with cards. ${number(totals.members_ready)} ${
        totals.members_ready === 1 ? 'member has' : 'members have'} enough points for a reward.`),
    activity(recent)]
}

const figure = ([label, value, note]) => h('div', {}, h('dt', {}, label), h('dd', {}, value, note && h('small', {}, note)))

function change30({visits, before}) {
  if (!before) return ''
  const share = Math.round(100 * (visits - before) / before)
  return share ? `${number(Math.abs(share))}% ${share > 0 ? 'more' : 'fewer'} than the 30 days before` : 'The same as the 30 days before'
}

const day = (text, options) => new Date(`${text}T00:00:00Z`).toLocaleDateString(undefined, {timeZone: 'UTC', ...options})
const visits = count => `${number(count)} ${count === 1 ? 'visit' : 'visits'}`

/** Round the top of the scale up to 2, 4, 6, 8, 10, 20, 40 and so on, so its middle is whole. */
function ceiling(value) {
  for (let unit = 1; ; unit *= 10) for (const step of [2, 4, 6, 8, 10]) if (value <= step * unit) return step * unit
}

function chart(daily) {
  const top = ceiling(Math.max(...daily.map(d => d.visits)))
  const tip = h('div', {className: 'tip', hidden: true}, h('strong'), h('span'))
  const bars = daily.map(d => {
    const bar = h('i')
    bar.style.height = `${100 * d.visits / top}%`
    return h('div', {className: 'slot'}, bar)
  })
  let at = daily.length - 1
  const point = index => {
    bars.forEach((bar, n) => bar.classList.toggle('on', n === index))
    tip.hidden = index < 0
    if (index < 0) return
    at = index
    tip.children[0].textContent = visits(daily[index].visits)
    tip.children[1].textContent = day(daily[index].day, {weekday: 'short', month: 'short', day: 'numeric'})
    tip.style.left = `${100 * (index + .5) / daily.length}%`
    tip.dataset.side = index < daily.length / 4 ? 'start' : index > daily.length * 3 / 4 ? 'end' : 'middle'
    plot.setAttribute('aria-valuenow', index + 1)
    plot.setAttribute('aria-valuetext', `${tip.children[1].textContent}: ${tip.children[0].textContent}`)
  }
  bars.forEach((bar, n) => bar.addEventListener('pointerenter', () => point(n)))
  const plot = h('div', {className: 'plot', tabindex: '0', role: 'slider', 'aria-label': 'Visits by day. Use the arrow keys to read each day.',
    'aria-valuemin': '1', 'aria-valuemax': String(daily.length), 'aria-valuenow': String(daily.length),
    onpointerleave: () => point(-1), onfocus: () => point(at), onblur: () => point(-1),
    onkeydown: event => {
      const move = {ArrowLeft: at - 1, ArrowRight: at + 1, Home: 0, End: daily.length - 1}[event.key]
      if (move === undefined) return
      event.preventDefault()
      point(Math.min(daily.length - 1, Math.max(0, move)))
    }}, bars, tip)
  const label = index => h('span', {}, day(daily[index].day, {month: 'short', day: 'numeric'}))
  return h('section', {className: 'chart'}, h('h2', {}, 'Visits in the last 30 days'),
    h('div', {className: 'figure'}, h('div', {className: 'scale', 'aria-hidden': 'true'}, [top, top / 2, 0].map(n => h('span', {}, number(n)))), plot,
      h('div', {className: 'days', 'aria-hidden': 'true'}, label(0), label(Math.floor(daily.length / 2)), label(daily.length - 1))),
    h('details', {}, h('summary', {}, 'Show as a table'), h('table', {}, h('caption', {className: 'hidden'}, 'Visits by day'),
      h('thead', {}, h('tr', {}, h('th', {scope: 'col'}, 'Day'), h('th', {scope: 'col'}, 'Visits'))),
      h('tbody', {}, daily.toReversed().map(d => h('tr', {}, h('th', {scope: 'row'}, day(d.day, {month: 'short', day: 'numeric'})),
        h('td', {}, number(d.visits))))))))
}

const FIRST = 8  // Rows of activity shown before asking for more.

function activity(recent, all = false) {
  const what = event => event.action === 'redeem' ? event.prize ? `Used: ${event.prize}` : 'Reward used'
    : event.points ? `${points(event.points)} added`
    : event.action === 'replace' ? 'Card replaced'
    : event.earned ? 'Stamp added, reward earned' : 'Stamp added'
  const mark = event => event.action === 'redeem' || event.earned ? 'gift' : event.action === 'replace' ? 'swap' : 'tick'
  const at = (event, options) => new Date(event.created_at).toLocaleString(undefined, {timeZone: data.shop.timezone, ...options})
  const today = {weekday: 'long', month: 'long', day: 'numeric'}
  const days = new Map()
  for (const event of all ? recent : recent.slice(0, FIRST)) {
    const date = at(event, today)
    days.set(date, [...days.get(date) ?? [], event])
  }
  const now = at({created_at: Date.now()}, today)
  const node = h('section', {}, h('h2', {}, 'Recent activity'), recent.length ? [...days].map(([date, events]) => h('div', {className: 'day'},
    h('h3', {}, date === now ? 'Today' : date), h('ul', {className: 'activity'}, events.map(event =>
    h('li', {className: [event.undone && 'undone', mark(event)].filter(Boolean).join(' ')}, h('i', {'aria-hidden': 'true'}, icon(mark(event))), h('span', {}, what(event),
      event.undone && h('span', {className: 'badge'}, 'Undone'), event.override && h('span', {className: 'badge warn'}, data.shop.kind === 'points' ? 'Soon after another' : 'Extra stamp')),
    h('small', {}, [`Card ${event.card}`, event.amount_cents && dollars(event.amount_cents), event.staff, event.receipt && `Receipt ${event.receipt}`,
      at(event, {hour: 'numeric', minute: '2-digit'})].filter(Boolean).join(' · ')))))))
    : h('p', {}, 'Visits and rewards show up here as they happen.'),
    !all && recent.length > FIRST && link(`Show ${recent.length - FIRST} more`, () => {
      const full = activity(recent, true)
      node.replaceWith(full)
      full.tabIndex = -1
      full.focus({preventScroll: true})
    }, {className: 'link more'}))
  return node
}

// --- counter ---------------------------------------------------------------------

function counter() {
  const {staff, devices} = data
  return [
    h('section', {className: 'panel show-sign'}, h('div', {}, h('h2', {}, 'Counter sign'), h('p', {}, 'Customers scan it to join. Print it and put it where they pay.'),
      data.sign_problem && h('p', {className: 'notice'}, data.sign_problem),
      h('p', {className: 'buttons'}, !data.sign_problem && [
        h('a', {className: 'secondary', href: `${base}/sign.pdf?size=letter`}, 'Download US Letter'),
        h('a', {className: 'secondary', href: `${base}/sign.pdf?size=a5`}, 'Download A5')],
        h('button', {className: 'secondary', type: 'button', onclick: () => copy(data.url, 'Join link copied')}, icon('copy'), 'Copy join link'))),
      !data.sign_problem && signView(data.shop, data.join_qr, data.url.replace(/^https?:\/\//, ''))),
    h('section', {}, h('div', {className: 'title'}, h('h2', {}, 'Team'),
      h('button', {className: 'secondary', type: 'button', onclick: () => staffForm()}, 'Add someone')),
    staff.length ? staff.map(person => h('div', {className: 'row'}, h('span', {className: 'face', 'aria-hidden': 'true'}, [...person.name][0]), h('div', {className: 'who'}, h('strong', {}, person.name),
      !person.active && h('small', {}, 'Can’t sign in')), h('div', {className: 'actions'},
      person.active && link('Change PIN', () => staffForm(person)),
      link(person.active ? 'Turn off' : 'Turn on', () => change(`/staff/${person.id}`, {active: !person.active},
        person.active ? `${person.name} is signed out and turned off` : `${person.name} can sign in again`)))))
      : h('p', {}, 'Each person gets their own PIN, so you can see who did what.')),
    h('section', {}, h('div', {className: 'title'}, h('h2', {}, 'Counter devices'),
      h('button', {className: 'secondary', type: 'button', onclick: addDevice}, 'Add a device')),
    devices.length ? devices.map(device => h('div', {className: 'row'}, h('div', {}, h('strong', {}, device.label),
      h('small', {}, `Added ${new Date(device.created_at).toLocaleDateString()}`)), link('Remove', async () => {
      if (await ask(`Remove ${device.label}?`, 'It stops working right away, until you set it up again.', 'Remove device'))
        change(`/devices/${device.id}/revoke`, {}, `${device.label} is removed`)
    }))) : h('p', {}, 'Use any phone or tablet with a camera. Only devices you add here can work with cards.')),
  ]
}

function staffForm(person) {
  const pin = () => field('PIN', 'pin', {type: 'password', inputmode: 'numeric', pattern: '[0-9]{4,6}', maxlength: '6', required: true,
    autocomplete: 'new-password', title: '4 to 6 digits'}, '4 to 6 digits. Avoid easy ones such as 1234.')
  dialog(person ? `New PIN for ${person.name}` : 'Add someone', form([
    !person && field('Name', 'name', {required: true, maxlength: '40', autocomplete: 'off'}), pin(), primary('Save')], async values => {
    await api(person ? `${base}/staff/${person.id}` : `${base}/staff`, values)
    $('dialog').close()
    toast(person ? 'PIN changed' : `${values.name} can sign in at the counter`)
    await load()
  }))
}

function addDevice() {
  dialog('Add a device', form([field('Name', 'label', {required: true, maxlength: '40', placeholder: 'Front counter'}), primary('Continue')],
    async values => {
      const made = await api(`${base}/devices`, values)
      $('dialog').close()
      await shareLink('Scan this with the counter device', `Or open the link on it. It works once, within ${made.minutes} minutes.`, made.link, made.qr)
      await load()
    }))
}

// --- members ---------------------------------------------------------------------

function members() {
  const results = h('div', {className: 'results', 'aria-live': 'polite'})
  const find = async ({who}) => {
    const found = (await api(`${base}/members/find`, {who})).members
    results.replaceChildren(...found.length ? found.map(member => h('div', {className: 'row'},
      h('div', {}, h('strong', {}, member.name || 'No name given'), h('small', {}, data.shop.kind === 'points' ? `${member.visits} visits, ${points(member.points)}` : `${member.visits} visits, ${member.rewards} rewards ready`)),
      link('Erase details', async () => {
        if (!await ask('Erase this person’s details?', 'Their name, email and marketing choice are removed for good. The card keeps working.', 'Erase details')) return
        await change(`/members/${member.id}/erase`, {}, 'Details erased')
      }))) : [h('p', {}, 'No card matches that.')])
  }
  const {totals, month} = data
  return [h('dl', {className: 'tiles strip'}, [['Members', number(totals.members)], ['Came back at least once', number(totals.repeaters)],
    ['Said yes to offers', number(month.marketing)], data.shop.kind === 'points' ? ['Can use a reward', number(totals.members_ready)] : ['Rewards waiting', number(totals.rewards_ready)]].map(figure)),
  h('div', {className: 'halves'}, h('section', {className: 'panel'}, h('h2', {}, 'Find a member'), h('p', {}, 'For requests to remove someone’s details. To replace a lost card, use the counter.'),
      form([field('Email or card code', 'who', {required: true, maxlength: '254', autocomplete: 'off', autocapitalize: 'none', spellcheck: 'false'}), primary('Find')], find, {className: 'short'}), results),
    h('section', {className: 'panel'}, h('h2', {}, 'Marketing list'),
      h('p', {}, 'Only people who ticked the box to get your offers. Give everyone you email a way to stop.'),
      h('p', {}, h('a', {className: 'secondary', href: `${base}/consent.csv`}, 'Download the list'))))]
}

// --- settings --------------------------------------------------------------------

function settings() {
  const {shop} = data
  const url = (label, name, placeholder) => field(label, name, {type: 'url', value: shop[name], maxlength: '300', placeholder})
  const node = form([
    brandFields(shop, data.totals.members > 0),
    contactFields(shop),
    h('fieldset', {}, h('legend', {}, 'Rules'),
      field('Minutes between visits', 'wait_minutes', {type: 'number', value: String(shop.wait_minutes), min: '0', max: '1440', required: true, inputmode: 'numeric'},
        'Staff are warned if the same card is used again sooner. Use 0 for no wait.'),
      tick('Ask for a receipt number each time', 'require_receipt', shop.require_receipt, 'Each number can be used once.'),
      timezones(shop.timezone)),
    h('fieldset', {}, h('legend', {}, 'Links on the customer page'), url('Menu', 'menu_url', 'https://'),
      url('Google review', 'review_url', 'https://g.page/r/…'), url('Instagram', 'instagram_url', 'https://instagram.com/…'),
      h('div', {className: 'pair'}, field('Extra link label', 'link_label', {value: shop.link_label, maxlength: '30', placeholder: 'Book a table'}),
        url('Extra link address', 'link_url', 'https://'))),
    primary('Save changes'),
  ], async (values, form) => {
    await api(`${base}/settings`, {...shopValues(values, form), wait_minutes: Number(values.wait_minutes),
      require_receipt: 'require_receipt' in values})
    toast('Saved')
    await load()
    sendWallets()
  })
  return [walletPanel(shop), h('div', {className: 'split'}, h('div', {}, logo(shop), node), preview(node, shop))]
}

/** Where the shop is and how to reach it. Wallet cards must show this. */
function contactFields(shop) {
  const spot = field('Map location', 'location', {value: shop.location, maxlength: '60', autocomplete: 'off', placeholder: '40.8126, -73.9626'},
    'Optional. Phones can then suggest the card when a customer is near.')
  const locate = link('Use where I am now', () => {
    locate.disabled = true
    navigator.geolocation.getCurrentPosition(({coords}) => {
      spot.querySelector('input').value = `${coords.latitude.toFixed(5)}, ${coords.longitude.toFixed(5)}`
      locate.disabled = false
      toast('Location filled in. Save to keep it.')
    }, () => {
      locate.disabled = false
      toast('We couldn’t get your location. Copy it from a map instead.')
    }, {enableHighAccuracy: true, timeout: 15000})
  })
  return h('fieldset', {}, h('legend', {}, 'Contact details'), h('p', {}, 'Shown on the back of cards saved to a phone’s wallet.'),
    field('Address', 'address', {value: shop.address, maxlength: '200', autocomplete: 'street-address', placeholder: '1 Main Street, Springfield'}),
    h('div', {className: 'pair'}, field('Phone', 'phone', {type: 'tel', value: shop.phone, maxlength: '30', autocomplete: 'tel'}),
      field('Email for customers', 'contact_email', {type: 'email', value: shop.contact_email, maxlength: '254', autocomplete: 'email'})),
    h('div', {className: 'field'}, spot, locate))
}

/** Owners see this once the service is on for their shop. Operators can switch it. */
function walletPanel(shop) {
  const {on, saved, missing, offered, own} = data.wallet
  if (!on && !own) return null
  const shown = Object.entries({apple: 'Apple Wallet', google: 'Google Wallet'}).filter(([kind]) => offered[kind]).map(([, name]) => name).join(' and ')
  return h('section', {className: 'panel'}, h('div', {className: 'title'}, h('h2', {}, 'Wallet cards'),
      own && h('button', {className: 'secondary', type: 'button', onclick: async () => {
        if (on && !await ask(`Turn off wallet cards for ${shop.name}?`, 'New customers can’t save one. Cards already on phones keep updating.', 'Turn off')) return
        try {
          await api(`/api/admin/shops/${slug}/wallet`, {on: !on})
          await load()
        } catch (problem) {
          if (!signIn(problem)) toast(problem.message)
        }
      }}, on ? 'Turn off' : 'Turn on')),
    h('p', {}, !on ? 'Off for this shop. When it’s on, customers can keep their card in their phone’s own wallet.'
      : shown ? `Customers can add their card to ${shown}. ${saved ? saved === 1 ? '1 customer has one saved.' : `${number(saved)} customers have one saved.` : 'No one has saved one yet.'}`
      : missing ? 'Almost ready.' : shop.status === 'paused' ? 'Hidden while the shop is paused.' : 'Not connected yet.'),
    on && missing && h('p', {className: 'notice'}, missing, ' It’s under Contact details below, and wallet cards must show it.'),
    own && h('details', {}, h('summary', {}, 'Use this shop’s own Apple or Google account'),
      h('p', {}, 'Without one, this shop uses the shared connection. Cards already saved stay on the connection they were made with.'), connections(own, load, slug)))
}

function logo(shop) {
  const input = h('input', {type: 'file', id: 'logo', accept: 'image/png,image/jpeg,image/webp', className: 'hidden', onchange: async () => {
    const [file] = input.files
    if (file && await change('/logo', file.size > 2 * 1024 * 1024 ? await shrink(file) : file, 'Logo saved')) sendWallets()
  }})
  return h('fieldset', {}, h('legend', {}, 'Logo'), h('p', {}, 'PNG, JPEG or WebP. It appears on the card and the sign.'),
    h('p', {className: 'buttons'}, input, h('label', {for: 'logo', className: 'secondary'}, shop.logo_tag ? 'Change logo' : 'Upload logo'),
      shop.logo_tag && link('Remove logo', async () => { if (await change('/logo', new Blob([]), 'Logo removed')) sendWallets() })))
}

/** Phone photos are often over the 2 MB limit, so reduce them here first. */
async function shrink(file) {
  try {
    const image = await createImageBitmap(file)
    const scale = Math.min(1, 1024 / Math.max(image.width, image.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(image.width * scale))
    canvas.height = Math.max(1, Math.round(image.height * scale))
    canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height)
    return await new Promise(resolve => canvas.toBlob(blob => resolve(blob ?? file), 'image/webp', .92))
  } catch {
    return file
  }
}

load()
