// The customer's page: join, then show the card.
import {$, api, ApiError, ask, cardView, celebrate, copy, dialog, failure, field, form, h, icon, link, paint, primary,
  newKey, qrImage, show, spaced, tick, tilt, tintBar, toast} from './ui.js'

const slug = location.pathname.split('/')[2]
const url = `/api/shops/${slug}`
const POLL = 5000
let polls = 0
let shown = ''
let joinKey = newKey()  // Repeating a join with the same key can't make a second card.

/** Private card links carry the code after the #, which browsers never send to a server. */
function codeFromLink() {
  const code = location.hash.slice(1).replace(/[^A-Za-z0-9-]/g, '')
  if (location.hash) history.replaceState(null, '', location.pathname)
  return code
}

async function start() {
  const code = codeFromLink()
  const asked = new URLSearchParams(location.search).get('wallet')
  if (asked) history.replaceState(null, '', location.pathname)
  try {
    const data = await api(url)
    render(data)
    if (asked) toast(asked === 'busy' ? 'Too many tries just now. Wait a few minutes and try again.' : 'That couldn’t be added to your wallet. This card still works.')
    if (!code || code === data.card?.code) return
    // Always ask, so a planted link can't quietly collect someone else's visits.
    const swap = data.card ? await ask('Open a different card?',
      `This phone already has a ${data.shop.name} card ending ${data.card.code.slice(-4)}. The link opens another one.`, 'Open the other card')
      : await ask('Open this card?', 'Only open a card link that is yours or that the shop just gave you.', 'Open card')
    if (!swap) return
    try {
      render(await api(`${url}/open`, {code}))
    } catch (problem) {
      if (!(problem instanceof ApiError) || problem.status !== 404) throw problem
      if (data.card) toast('That card no longer works. This is still your card.')
      else render({...data, lost: true})
    }
  } catch (problem) {
    failure(problem, start)
  }
}

let wallets = {}
let last  // The card as last shown, so a new stamp can be seen landing.

function render(data) {
  const {shop, card} = data
  wallets = data.wallet ?? {}
  const before = card && last?.code === card.code ? last : null
  last = card
  document.title = `${shop.name} loyalty card`
  paint(document.body, shop)
  tintBar()
  shown = JSON.stringify(card)
  if (card) return renderCard(shop, card, before)
  if (shop.status === 'paused') return show(ticket(cardView(shop, {}),
    h('h1', {}, 'Not taking new cards'), h('p', {}, `${shop.name}’s loyalty program is paused right now.`)), links(shop))
  show(ticket(cardView(shop, {}),
    data.lost && h('p', {className: 'notice'},
      'The card on this phone no longer works, often because it was replaced. Ask at the counter, or start a new one.'),
    h('h1', {}, `Get your ${shop.name} card`),
    h('p', {}, 'Free, with no app to install.'),
    form([
      h('details', {}, h('summary', {}, 'Add your name and email (optional)'),
        h('p', {}, 'Staff can find your card by email if you lose your phone.'),
        field('Name', 'name', {maxlength: '60', autocomplete: 'given-name'}),
        field('Email', 'email', {type: 'email', maxlength: '254', autocomplete: 'email'}),
        tick(`${shop.name} may email me offers`, 'marketing')),
      primary('Join for free'),
    ], async values => {
      render(await api(`${url}/join`, {name: values.name, email: values.email, marketing: 'marketing' in values, key: joinKey}))
      joinKey = newKey()
      watch()
    }),
    h('p', {className: 'fine'}, 'By joining you agree to keep a loyalty card with this shop. ',
      h('a', {href: '/privacy'}, 'What we store')),
    link('I already have a card', openByCode)), links(shop))
}

/** The card with a stub joined to it along a torn edge. */
const ticket = (card, ...stub) => tilt(h('div', {className: 'ticket'}, card, h('section', {className: 'panel stub'}, stub)))

function openByCode() {
  dialog('Open your card', form([
    field('Card code', 'code', {maxlength: '20', autocapitalize: 'characters', autocomplete: 'off', spellcheck: 'false', required: true},
      'The 12 letters and digits shown under your QR code'),
    primary('Open card'),
  ], async ({code}) => {
    const data = await api(`${url}/open`, {code})
    $('dialog').close()
    render(data)
    watch()
  }))
}

function renderCard(shop, card, before) {
  const privateLink = `${location.origin}/s/${slug}#${card.code}`
  const view = ticket(cardView(shop, card, false, before),
    h('h1', {}, 'Show this at checkout'),
    qrImage(card.qr, 'Your card’s QR code'),
    h('code', {className: 'code'}, spaced(card.code)),
    shop.status === 'paused' && h('p', {className: 'notice'},
      'This card is paused right now. Everything on it is safe.'),
    walletButtons(),
    h('button', {className: 'secondary', type: 'button', onclick: () => save(shop, privateLink)}, icon('copy'), 'Save my card link'),
    h('p', {className: 'fine'}, 'Keep the link private. Anyone who has it can use your card.'))
  view.lastChild.classList.add('center')
  show(view, links(shop))
  const cheapest = Math.min(...(shop.prizes ?? []).map(prize => prize.cost))
  if (before && (card.rewards > before.rewards || before.points < cheapest && card.points >= cheapest)) celebrate(shop)
  stayLit()
}

/** Add to the phone's own wallet. A phone sees its own kind, and a computer sees both. */
function walletButtons() {
  const phone = /iPhone|iPod/.test(navigator.userAgent) ? 'apple' : /Android/.test(navigator.userAgent) ? 'google' : ''
  const buttons = [['apple', 'Add to Apple Wallet'], ['google', 'Add to Google Wallet']]
    .filter(([kind]) => wallets[kind] && (!phone || phone === kind))
  return buttons.length > 0 && h('div', {className: 'wallets'}, buttons.map(([kind, text]) => {
    const official = wallets.badges?.includes(kind)
    return h('a', {href: `${url}/wallet/${kind}`, className: official ? 'official' : 'wallet'}, official ? h('img', {src: `/static/wallet/${kind}.svg`, alt: text}) : text)
  }))
}

/** Keep the screen on while the code is being held up to a scanner. */
let lamp
async function stayLit() {
  if (lamp && !lamp.released || document.hidden) return
  lamp = await navigator.wakeLock?.request('screen').catch(() => null)
}

async function save(shop, privateLink) {
  if (navigator.share && matchMedia('(pointer: coarse)').matches) {
    try {
      return await navigator.share({title: `My ${shop.name} card`, url: privateLink})
    } catch (problem) {
      if (problem.name === 'AbortError') return
    }
  }
  copy(privateLink, 'Card link copied')
}

function links(shop) {
  const items = [[shop.menu_url, 'See the menu'], [shop.review_url, 'Leave a Google review'],
    [shop.instagram_url, 'Instagram'], [shop.link_url, shop.link_label]].filter(([href]) => href)
  return items.length > 0 && h('nav', {className: 'links', 'aria-label': `More from ${shop.name}`},
    items.map(([href, text]) => h('a', {href, target: '_blank', rel: 'noopener noreferrer'}, text, icon('arrow'))))
}

/** Update the card shortly after staff scan it, without checking forever. */
async function refresh() {
  if (document.hidden || !shown || shown === 'null' || $('dialog')) return
  try {
    const data = await api(url)
    if (JSON.stringify(data.card) !== shown) render(data)
  } catch (problem) {
    if (!(problem instanceof ApiError)) throw problem  // Offline: keep showing the last card.
  }
}
function watch() { polls = 36 }
setInterval(() => { if (polls-- > 0) refresh() }, POLL)
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) {
    watch()
    refresh()
    if (lamp) stayLit()
  }
})
addEventListener('hashchange', () => { if (location.hash.length > 1) start() })
await start()
watch()
