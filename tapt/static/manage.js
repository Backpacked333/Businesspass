// One shop: how it's doing, the counter, members and settings.
import {$, api, ask, cardView, copy, dialog, dollars, failure, field, form, h, icon, link, navigate, paint, points, primary, product, shareLink, show, signIn, signView,
  swatch, tick, toast} from './ui.js'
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
  $('.whose').replaceChildren(swatch(shop), shop.name)
  navigate('Shop sections', [data.account.role === 'operator' && ['shops', 'All shops', '/admin'], ...Object.entries(TABS)].filter(Boolean), tab)
  const [title, about] = {overview: [shop.name, insight()], counter: ['Counter', 'Your sign, your team and the devices they use.'],
    members: ['Members', 'Everyone with a card, latest visit first.'], shop: ['Shop', 'Your card, contact details and rules.']}[tab]
  show(h('div', {className: 'title'}, h('div', {}, h('h1', {}, title), h('p', {}, about)), shop.status === 'paused' && h('span', {className: 'badge'}, 'Paused'),
    tab === 'overview' && h('a', {className: 'secondary', href: data.url, target: '_blank', rel: 'noopener'}, 'Customer page', icon('open'))),
    {overview, counter, members, shop: settings}[tab]())
}
addEventListener('hashchange', () => { if (data) render() })

// --- overview --------------------------------------------------------------------

const LEAST = 20  // Visits needed before a pattern means anything.
const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const hour = n => new Date(Date.UTC(2024, 0, 1, n)).toLocaleTimeString(undefined, {timeZone: 'UTC', hour: 'numeric'})
const people = count => `${number(count)} ${count === 1 ? 'member' : 'members'}`

/** Percent change on the 30 days before, or null when there's nothing to compare with. */
const change30 = ({visits, before}) => before ? Math.round(100 * (visits - before) / before) : null

const busiest = () => data.busy.reduce((sum, slot) => sum + slot.visits, 0) >= LEAST && data.busy.reduce((most, slot) => slot.visits > most.visits ? slot : most)

/** The one or two things worth knowing today, in words. */
function insight() {
  const {month, groups} = data
  if (!data.totals.visits) return 'This page fills in as customers visit.'
  const share = change30(month)
  const peak = busiest()
  return [month.before >= LEAST && share && `Visits are ${share > 0 ? 'up' : 'down'} ${number(Math.abs(share))}% on the 30 days before.`,
    peak && `${WEEKDAYS[peak.day - 1]} around ${hour(peak.hour)} is your busiest time.`,
    groups.away > 0 && `${people(groups.away)} ${groups.away === 1 ? 'hasn’t' : 'haven’t'} been in for 30 days.`].filter(Boolean).slice(0, 2).join(' ')
    || 'Here’s how your card is doing.'
}

function overview() {
  const {totals, month, daily, recent, devices, staff, shop} = data
  const setUp = devices.length && staff.some(person => person.active)
  const week = daily.slice(-7).reduce((sum, day) => sum + day.visits, 0)
  const waiting = shop.kind === 'points' ? totals.members_ready : totals.rewards_ready
  const step = (title, text, tab) => h('li', {}, h('div', {}, h('strong', {}, title), text), h('a', {className: 'secondary', href: `#${tab}`}, `Open ${TABS[tab]}`))
  return [
    !setUp && h('section', {className: 'panel'}, h('h2', {}, 'Get ready to open'), h('ol', {className: 'steps'},
      step('Check the card', 'Its look, reward and logo.', 'shop'),
      step('Set up the counter', 'Add your team and a device, then print the sign and put it where customers pay.', 'counter'))),
    h('dl', {className: 'tiles'}, [
      ['Members', number(totals.members), month.joined && month.joined < totals.members ? `${number(month.joined)} new in 30 days` : ''],
      ['Repeat rate', percent(totals.repeaters, totals.visitors), 'Customers who came back'],
      ['Rewards used', number(totals.redeemed), waiting ? shop.kind === 'points' ? `${people(waiting)} can use one now` : `${number(waiting)} waiting to be used` : ''],
      shop.kind === 'points' ? ['Sales with cards', dollars(totals.sales_cents), 'Since you started'] : ['Visits this week', number(week), 'The last 7 days']].map(figure)),
    h('div', {className: 'board'}, h('div', {}, chart(daily, month), activity(recent)), h('div', {}, customers(), hours()))]
}

const figure = ([label, value, note]) => h('div', {}, h('dt', {}, label), h('dd', {}, value, note && h('small', {}, note)))

const GROUPS = {regular: ['Regulars', '3 visits or more', 'Regular'], starting: ['Just starting', 'Fewer than 3 visits', 'Just starting'], away: ['Slipping away', 'Not seen for 30 days', 'Slipping away']}

/** Who the customers are. Each line opens that group in Members. */
function customers() {
  const {groups, totals} = data
  const bar = h('div', {className: 'split-bar', 'aria-hidden': 'true'}, Object.keys(GROUPS).filter(id => groups[id]).map(id => {
    const part = h('i', {className: id})
    part.style.flex = groups[id]
    return part
  }))
  return h('section', {className: 'panel'}, h('h2', {}, 'Your customers'), totals.members ? [bar,
    h('ul', {className: 'kinds'}, Object.entries(GROUPS).map(([id, [title, about]]) => h('li', {}, h('a', {href: '#members', onclick: () => { group = id }},
      h('i', {className: id}), h('span', {}, title, h('small', {}, about)), h('b', {}, number(groups[id])), icon('right')))))]
    : h('p', {}, 'Regulars, newcomers and people slipping away show up here once customers join.'))
}

/** Visits by weekday and hour. Darker means busier. */
function hours() {
  const peak = busiest()
  if (!peak) return h('section', {className: 'panel'}, h('h2', {}, 'Busiest times'), h('p', {}, `After ${LEAST} visits you’ll see which days and hours are busiest.`))
  const all = data.busy.map(slot => slot.hour)
  const first = Math.min(...all), span = Math.max(...all) - first + 1
  const count = new Map(data.busy.map(slot => [`${slot.day} ${slot.hour}`, slot.visits]))
  const row = (name, day) => [h('span', {}, name.slice(0, 3)), h('div', {}, Array.from({length: span}, (_, n) => {
    const visited = count.get(`${day + 1} ${first + n}`) ?? 0
    const cell = h('i', {title: `${name} ${hour(first + n)}: ${visits(visited)}`})
    if (visited) cell.style.background = `color-mix(in srgb, var(--deep) ${Math.round(18 + 82 * visited / peak.visits)}%, #fff)`
    return cell
  }))]
  const best = WEEKDAYS.map((name, day) => {
    const top = data.busy.filter(slot => slot.day === day + 1).sort((a, b) => b.visits - a.visits)[0]
    return top ? `${name} ${hour(top.hour)}, ${visits(top.visits)}` : `${name} no visits`
  })
  return h('section', {className: 'panel'}, h('h2', {}, 'Busiest times'), h('p', {}, `${WEEKDAYS[peak.day - 1]} around ${hour(peak.hour)} leads. Darker means busier, over the last 8 weeks.`),
    h('div', {className: 'hours', role: 'img', 'aria-label': `The busiest hour each day. ${best.join('. ')}.`}, WEEKDAYS.flatMap(row),
      h('div', {className: 'ends'}, h('span', {}, hour(first)), h('span', {}, hour(first + span - 1)))))
}

const day = (text, options) => new Date(`${text}T00:00:00Z`).toLocaleDateString(undefined, {timeZone: 'UTC', ...options})
const visits = count => `${number(count)} ${count === 1 ? 'visit' : 'visits'}`

/** Round the top of the scale up to 2, 4, 6, 8, 10, 20, 30, 40 and so on, so its middle is whole. */
function ceiling(value) {
  for (let unit = 1; ; unit *= 10) for (const step of [2, 3, 4, 5, 6, 8, 10]) if (value <= step * unit && step * unit % 2 === 0) return step * unit
}

function chart(daily, month) {
  const share = change30(month)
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
  return h('section', {className: 'panel chart'}, h('div', {}, h('h2', {}, 'Visits in the last 30 days'), h('p', {className: 'big'}, number(month.visits),
      share !== null && h('span', {className: share > 0 ? 'move up' : 'move'}, share ? icon(share > 0 ? 'up' : 'fall') : null,
        share ? `${number(Math.abs(share))}% ${share > 0 ? 'more' : 'fewer'} than the 30 days before` : 'Same as the 30 days before'))),
    h('div', {className: 'figure'}, h('div', {className: 'scale', 'aria-hidden': 'true'}, [top, top / 2, 0].map(n => h('span', {}, number(n)))), plot,
      h('div', {className: 'days', 'aria-hidden': 'true'}, label(0), label(Math.floor(daily.length / 2)), label(daily.length - 1))),
    h('details', {}, h('summary', {}, 'Show as a table'), h('table', {}, h('caption', {className: 'hidden'}, 'Visits by day'),
      h('thead', {}, h('tr', {}, h('th', {scope: 'col'}, 'Day'), h('th', {scope: 'col'}, 'Visits'))),
      h('tbody', {}, daily.toReversed().map(d => h('tr', {}, h('th', {scope: 'row'}, day(d.day, {month: 'short', day: 'numeric'})),
        h('td', {}, number(d.visits))))))))
}

const FIRST = 8  // Rows of activity shown before asking for more.

/** Events grouped by day. `whose` adds the card number, for lists with more than one customer in them. */
function timeline(events, whose = true) {
  const what = event => event.action === 'redeem' ? event.prize ? `Used: ${event.prize}` : 'Reward used'
    : event.points ? `${points(event.points)} added`
    : event.action === 'replace' ? 'Card replaced'
    : event.earned ? 'Stamp added, reward earned' : 'Stamp added'
  const kind = event => event.action === 'redeem' || event.earned ? 'gift' : event.action === 'replace' ? 'swap' : 'tick'
  const at = (event, options) => new Date(event.created_at).toLocaleString(undefined, {timeZone: data.shop.timezone, ...options})
  const today = {weekday: 'long', month: 'long', day: 'numeric'}
  const days = new Map()
  for (const event of events) days.set(at(event, today), [...days.get(at(event, today)) ?? [], event])
  const now = at({created_at: Date.now()}, today)
  return [...days].map(([date, events]) => h('div', {className: 'day'},
    h('h3', {}, date === now ? 'Today' : date), h('ul', {className: 'activity'}, events.map(event =>
      h('li', {className: [event.undone && 'undone', kind(event)].filter(Boolean).join(' ')}, h('i', {'aria-hidden': 'true'}, icon(kind(event))), h('span', {}, what(event),
        event.undone && h('span', {className: 'badge'}, 'Undone'), event.override && h('span', {className: 'badge warn'}, data.shop.kind === 'points' ? 'Soon after another' : 'Extra stamp')),
      h('small', {}, [whose && `Card ${event.card}`, event.amount_cents && dollars(event.amount_cents), event.staff, event.receipt && `Receipt ${event.receipt}`,
        at(event, {hour: 'numeric', minute: '2-digit'})].filter(Boolean).join(' · ')))))))
}

function activity(recent, all = false) {
  const node = h('section', {className: 'panel'}, h('h2', {}, 'Recent activity'),
    recent.length ? h('div', {}, timeline(all ? recent : recent.slice(0, FIRST))) : h('p', {}, 'Visits and rewards show up here as they happen.'),
    !all && recent.length > FIRST && link(`Show ${recent.length - FIRST} more`, () => {
      const full = activity(recent, true)
      node.replaceWith(full)
      full.tabIndex = -1
      full.focus({preventScroll: true})
    }, {className: 'secondary more'}))
  return node
}

// --- counter ---------------------------------------------------------------------

function counter() {
  const {staff, devices} = data
  return [
    h('section', {className: 'panel show-sign'}, h('div', {}, h('h2', {}, 'Counter sign'), h('p', {}, 'Customers scan it to join. Print it and put it where they pay.'),
      data.sign_problem && h('p', {className: 'notice'}, data.sign_problem),
      h('p', {className: 'buttons'}, !data.sign_problem && [
        h('a', {className: 'secondary', href: `${base}/sign.pdf?size=letter`}, icon('download'), 'Download US Letter'),
        h('a', {className: 'secondary', href: `${base}/sign.pdf?size=a5`}, icon('download'), 'Download A5')],
        h('button', {className: 'secondary', type: 'button', onclick: () => copy(data.url, 'Join link copied')}, icon('copy'), 'Copy join link'))),
      !data.sign_problem && signView(data.shop, data.join_qr, data.url.replace(/^https?:\/\//, ''))),
    h('div', {className: 'halves'}, h('section', {className: 'panel'}, h('div', {className: 'title'}, h('h2', {}, 'Team'),
      h('button', {className: 'secondary', type: 'button', onclick: () => staffForm()}, 'Add someone')),
    staff.length ? h('div', {}, staff.map(person => h('div', {className: 'row'}, h('span', {className: 'face', 'aria-hidden': 'true'}, [...person.name][0]), h('div', {className: 'who'}, h('strong', {}, person.name),
      !person.active && h('small', {}, 'Can’t sign in')), h('div', {className: 'actions'},
      person.active && link('Change PIN', () => staffForm(person)),
      link(person.active ? 'Turn off' : 'Turn on', () => change(`/staff/${person.id}`, {active: !person.active},
        person.active ? `${person.name} is signed out and turned off` : `${person.name} can sign in again`))))))
      : h('p', {}, 'Each person gets their own PIN, so you can see who did what.')),
    h('section', {className: 'panel'}, h('div', {className: 'title'}, h('h2', {}, 'Counter devices'),
      h('button', {className: 'secondary', type: 'button', onclick: addDevice}, 'Add a device')),
    devices.length ? h('div', {}, devices.map(device => h('div', {className: 'row'}, h('div', {}, h('strong', {}, device.label),
      h('small', {}, `Added ${new Date(device.created_at).toLocaleDateString()}`)), link('Remove', async () => {
      if (await ask(`Remove ${device.label}?`, 'It stops working right away, until you set it up again.', 'Remove device'))
        change(`/devices/${device.id}/revoke`, {}, `${device.label} is removed`)
    })))) : h('p', {}, 'Use any phone or tablet with a camera. Only devices you add here can work with cards.'))),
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

let group = 'all'  // The group picked in Members. The overview can set it.

function members() {
  const {shop, totals, month} = data
  const list = h('div', {}), status = h('p', {className: 'hidden', role: 'status'})
  const more = link('Show more', () => find(page + 1), {className: 'secondary more', hidden: true})
  let page = 0, turn = 0
  const search = h('input', {type: 'search', id: 'who', maxlength: '254', autocomplete: 'off', autocapitalize: 'none', spellcheck: 'false', placeholder: 'Name, email or card number'})
  const find = async (next = 0) => {
    const mine = ++turn
    try {
      const found = await api(`${base}/members/find`, {who: search.value, group, page: next})
      if (mine !== turn) return  // A newer search has started.
      page = next
      if (!next) list.replaceChildren()
      list.append(...found.members.map(personRow))
      if (!list.children.length) list.append(h('p', {}, search.value || group !== 'all' ? 'No one matches that.' : 'Customers show up here once they join.'))
      more.hidden = !found.more
      status.textContent = found.members.length ? `Showing ${people(list.children.length)}${found.more ? ', with more to load' : ''}` : 'No one matches that.'
    } catch (problem) {
      if (!signIn(problem) && mine === turn) toast(problem.message)
    }
  }
  let typing
  search.addEventListener('input', () => {
    clearTimeout(typing)
    typing = setTimeout(find, 250)
  })
  const waiting = shop.kind === 'points' ? totals.members_ready : totals.rewards_ready
  const chips = Object.entries({all: 'Everyone', ...Object.fromEntries(Object.entries(GROUPS).map(([id, [title]]) => [id, title])), ready: 'Reward ready'}).map(([id, label]) =>
    h('button', {type: 'button', 'aria-pressed': String(id === group), onclick: event => {
      group = id
      for (const chip of event.target.parentElement.children) chip.setAttribute('aria-pressed', String(chip === event.target))
      find()
    }}, label))
  find()
  return [h('dl', {className: 'tiles'}, [['Members', number(totals.members)], ['Came back at least once', number(totals.repeaters)],
    [shop.kind === 'points' ? 'Can use a reward' : 'Rewards waiting', number(waiting)], ['Said yes to offers', number(month.marketing)]].map(figure)),
  h('section', {className: 'panel', 'aria-label': 'Member list'}, h('div', {className: 'tools'},
    h('div', {className: 'search', role: 'search'}, h('label', {for: 'who', className: 'hidden'}, 'Search members'), icon('search'), search),
    h('div', {className: 'chips', role: 'group', 'aria-label': 'Show'}, chips)), status, list, more),
  h('section', {className: 'panel'}, h('div', {className: 'title'}, h('div', {}, h('h2', {}, 'Marketing list'),
    h('p', {}, 'Only people who ticked the box to get your offers. Give everyone you email a way to stop.')),
    h('a', {className: 'secondary', href: `${base}/consent.csv`}, icon('download'), 'Download the list')))]
}

const called = member => member.name || `Card ${member.card}`
const since = moment => moment ? new Date(moment).toLocaleDateString(undefined, {month: 'short', day: 'numeric', year: new Date(moment).getFullYear() === new Date().getFullYear() ? undefined : 'numeric'}) : 'No visits yet'

function personRow(member) {
  const {kind, goal} = data.shop
  return h('button', {type: 'button', className: 'person', onclick: () => openMember(member.id)},
    h('span', {className: 'face', 'aria-hidden': 'true'}, member.name ? [...member.name][0].toUpperCase() : icon('members')),
    h('span', {}, called(member), h('small', {}, member.name ? `Card ${member.card} · ${visits(member.visits)}` : visits(member.visits))),
    h('span', {}, kind === 'points' ? points(member.points) : member.rewards ? `${number(member.rewards)} ${member.rewards === 1 ? 'reward' : 'rewards'} ready` : `${member.stamps} of ${goal} stamps`,
      h('small', {}, since(member.last_visit))),
    h('span', {className: member.group === 'away' ? 'last badge warn' : 'last'}, GROUPS[member.group][2]), icon('right'))
}

async function openMember(id) {
  let member
  try {
    member = await api(`${base}/members/${id}`)
  } catch (problem) {
    if (!signIn(problem)) toast(problem.message)
    return
  }
  const done = dialog(member.name || `Card ${member.card.code}`, h('div', {}, cardView(data.shop, member.card),
    h('p', {}, `Joined ${since(member.joined_at)}. ${member.last_visit ? `Last visit ${since(member.last_visit)}.` : 'No visits yet.'}${member.offers ? ' Said yes to offers.' : ''}`),
    member.history.length > 0 && h('div', {}, timeline(member.history, false)),
    member.details && link('Erase their details', async () => {
      if (!await ask('Erase this person’s details?', 'Their name, email and marketing choice are removed for good. The card keeps working.', 'Erase details')) return
      $('dialog').close()
      await change(`/members/${id}/erase`, {}, 'Details erased')
    })))
  await done
}

// --- settings --------------------------------------------------------------------

function settings() {
  const {shop} = data
  const url = (label, name, placeholder) => field(label, name, {type: 'url', value: shop[name], maxlength: '300', placeholder})
  const node = form([
    ...brandFields(shop, data.totals.members > 0),
    contactFields(shop),
    h('fieldset', {className: 'panel'}, h('legend', {}, 'Rules'),
      field('Minutes between visits', 'wait_minutes', {type: 'number', value: String(shop.wait_minutes), min: '0', max: '1440', required: true, inputmode: 'numeric'},
        'Staff are warned if the same card is used again sooner. Use 0 for no wait.'),
      tick('Ask for a receipt number each time', 'require_receipt', shop.require_receipt, 'Each number can be used once.'),
      timezones(shop.timezone)),
    h('fieldset', {className: 'panel'}, h('legend', {}, 'Links on the customer page'), url('Menu', 'menu_url', 'https://'),
      url('Google review', 'review_url', 'https://g.page/r/…'), url('Instagram', 'instagram_url', 'https://instagram.com/…'),
      h('div', {className: 'pair'}, field('Extra link label', 'link_label', {value: shop.link_label, maxlength: '30', placeholder: 'Book a table'}),
        url('Extra link address', 'link_url', 'https://'))),
    h('div', {className: 'save'}, primary('Save changes')),
  ], async (values, form) => {
    await api(`${base}/settings`, {...shopValues(values, form), wait_minutes: Number(values.wait_minutes),
      require_receipt: 'require_receipt' in values})
    toast('Saved')
    await load()
    sendWallets()
  })
  return h('div', {className: 'split'}, h('div', {}, logo(shop), node, walletPanel(shop)), preview(node, shop))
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
  return h('fieldset', {className: 'panel'}, h('legend', {}, 'Contact details'), h('p', {}, 'Shown on the back of cards saved to a phone’s wallet.'),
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
  return h('fieldset', {className: 'panel'}, h('legend', {}, 'Logo'), h('p', {}, 'PNG, JPEG or WebP. One with a clear background looks best on the card. If it’s wide, it stands in for your name.'),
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
