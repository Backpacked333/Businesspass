// Shared helpers: requests, page building, dialogs, shop colors and the card itself.
import {contrast, shades, textOn} from './color.js'
import ICONS from './icons.js'
import MARKS from './marks.js'

export class ApiError extends Error {
  constructor(status, data) {
    super(data.detail || 'Something went wrong. Try again.')
    this.status = status
    this.code = data.code || 'error'
    this.data = data
  }
}

/** GET without a body, POST with one. Fails with code "offline" when no reply arrived. */
export async function api(path, body) {
  const options = {signal: AbortSignal.timeout(20000)}
  if (body !== undefined) {
    const raw = body instanceof Blob
    options.method = 'POST'
    options.headers = {'Content-Type': raw ? 'application/octet-stream' : 'application/json'}
    options.body = raw ? body : JSON.stringify(body)
  }
  let response, data
  try {
    response = await fetch(path, options)
    data = await response.json()
  } catch {
    throw new ApiError(0, {code: 'offline', detail: 'No connection. Check the internet and try again.'})
  }
  if (!response.ok) throw new ApiError(response.status, data)
  return data
}

export const $ = selector => document.querySelector(selector)
export const product = $('meta[name=application-name]').content

/** Build an element. Text always goes in as text, never as markup. */
export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag)
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value)
    else if (key in node && typeof value !== 'string') node[key] = value
    else node.setAttribute(key === 'className' ? 'class' : key, value === true ? '' : value)
  }
  node.append(...children.flat().filter(child => child !== null && child !== undefined && child !== false))
  return node
}

function drawing(path) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('viewBox', '0 0 256 256')
  svg.setAttribute('aria-hidden', 'true')
  const node = document.createElementNS(svg.namespaceURI, 'path')
  node.setAttribute('d', path)
  svg.append(node)
  return svg
}
export const icon = name => drawing(ICONS[name])
export const mark = name => drawing((MARKS[name] ?? MARKS.star).path)

/** One place on the card. The shape shows once it's earned, and the gift always does. */
function coin(name, on, fresh = false, prize = false) {
  return h('span', {className: ['coin', on && 'on', fresh && 'fresh', prize && 'goal'].filter(Boolean).join(' ')}, mark(name))
}

export const show = (...children) => {
  $('main').replaceChildren(...children.flat().filter(Boolean))
  const heading = $('main h1')
  if (heading) {
    heading.tabIndex = -1
    heading.focus({preventScroll: true})
  }
}

export const primary = (label, onclick, props = {}) =>
  h('button', {className: 'primary', type: onclick ? 'button' : 'submit', onclick, ...props}, label)
export const link = (label, onclick, props = {}) =>
  h('button', {className: 'link', type: 'button', onclick, ...props}, label)

let serial = 0
export function field(label, name, props = {}, hint = '') {
  const id = `f${++serial}`
  const {options, ...rest} = props
  const input = options
    ? h('select', {id, name, ...rest}, options.map(([value, text]) => h('option', {value}, text)))
    : h('input', {id, name, type: 'text', ...rest})
  if (hint) input.setAttribute('aria-describedby', `${id}h`)
  return h('div', {className: 'field'}, h('label', {for: id}, label), input,
    hint && h('small', {id: `${id}h`}, hint))
}

export function tick(label, name, checked = false, hint = '') {
  const id = `f${++serial}`
  return h('div', {className: 'tick'}, h('input', {id, name, type: 'checkbox', checked}),
    h('label', {for: id}, label, hint && h('small', {}, hint)))
}

const FIELD_FOR = {bad_email: 'email', email_used: 'email', bad_slug: 'slug', slug_taken: 'slug', weak_password: 'password',
  bad_pin: 'pin', weak_pin: 'pin', need_code: 'code', bad_code: 'code', bad_amount: 'amount', too_small: 'amount', receipt_needed: 'receipt', receipt_used: 'receipt',
  bad_timezone: 'timezone', bad_phone: 'phone', bad_location: 'location', bad_certificate: 'file', wrong_request: 'file', identity_locked: 'file',
  bad_account: 'file', bad_contact: 'contact'}

/** A form that blocks double submits and shows failures next to its button. */
export function form(children, onsubmit, props = {}) {
  const error = h('p', {className: 'error', role: 'alert'})
  const node = h('form', props, children, error)
  const button = node.querySelector('button[type=submit]')
  button.before(error)
  node.addEventListener('submit', async event => {
    event.preventDefault()
    if (button.disabled) return
    button.disabled = true
    error.textContent = ''
    node.querySelectorAll('[aria-invalid]').forEach(input => input.removeAttribute('aria-invalid'))
    try {
      await onsubmit(Object.fromEntries(new FormData(node)), node)
    } catch (problem) {
      if (!(problem instanceof ApiError)) throw problem
      error.textContent = problem.message
      const input = node.elements[FIELD_FOR[problem.code]]
      if (input) {
        input.setAttribute('aria-invalid', 'true')
        input.focus()
      }
    } finally {
      button.disabled = false
    }
  })
  return node
}

let toastTimer
export function toast(text) {
  let node = $('#toast')
  if (!node) {
    node = h('div', {id: 'toast', role: 'status'})
    document.body.append(node)
  }
  node.textContent = text
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { node.textContent = '' }, 4000)
}

export async function copy(text, done = 'Copied') {
  try {
    await navigator.clipboard.writeText(text)
    toast(done)
  } catch {
    dialog('Copy this link', h('code', {className: 'copyable'}, text))
  }
}

/** Open a dialog. The promise settles with true only when the action was pressed. */
export function dialog(title, body, action) {
  return new Promise(resolve => {
    const id = `d${++serial}`
    const box = h('dialog', {'aria-labelledby': id}, h('h2', {id}, title), body,
      action && primary(action, () => box.close('yes')),
      h('button', {className: 'link wide', type: 'button', onclick: () => box.close()}, action ? 'Cancel' : 'Close'))
    box.addEventListener('close', () => {
      box.remove()
      resolve(box.returnValue === 'yes')
    })
    document.body.append(box)
    box.showModal()
  })
}

export const ask = (title, text, action) => dialog(title, h('p', {}, text), action)

export function shareLink(title, text, url, qr) {
  return dialog(title, h('div', {}, h('p', {}, text), qr && qrImage(qr, 'QR code for this link'),
    h('code', {className: 'copyable'}, url),
    h('button', {className: 'secondary', type: 'button', onclick: () => copy(url, 'Link copied')}, icon('copy'), 'Copy link')))
}

const svgUrl = svg => `data:image/svg+xml,${encodeURIComponent(svg)}`
export const qrImage = (svg, alt) => h('div', {className: 'qr'}, h('img', {src: svgUrl(svg), alt}))

// --- colors ------------------------------------------------------------------

const PAGE = '#f1f1ed'
const INK = '#111110'

/** Apply a shop's colors, swapping any that would be unreadable. */
export function paint(node, shop) {
  const {ground, end, ink, soft, stamp, name: title} = shades(shop), button = contrast(ground, PAGE) >= 3 ? ground : INK
  for (const [name, value] of Object.entries({brand: ground, end, 'on-brand': ink, soft, stamp, title, button, 'on-button': textOn(button)})) node.style.setProperty(`--${name}`, value)
  return node
}

/** Tint the phone's own status bar to match the page. */
export function tintBar() {
  let meta = $('meta[name=theme-color]')
  if (!meta) document.head.append(meta = h('meta', {name: 'theme-color'}))
  meta.setAttribute('content', getComputedStyle(document.body).backgroundColor)
}

export const logoUrl = shop => shop.logo ?? `/api/shops/${shop.slug}/logo?v=${shop.logo_tag}`

export const LETTERING = {modern: 'Modern', script: 'Script', retro: 'Retro', classic: 'Classic', poster: 'Poster', vintage: 'Vintage', soft: 'Soft', fine: 'Fine'}
const pen = document.createElement('canvas').getContext('2d')

/** The shop's name in its own lettering, as large as fits a box measured in hundredths of the card's width. title() in service/art.py does the same. */
export function lettered(shop, wide, tall, most, limit = '99px') {
  const node = h('b', {className: `lettered ${shop.lettering}`}, shop.name), words = shop.name.trim().split(/\s+/)
  const face = `${shop.lettering === 'modern' ? '680 100px "Mona Sans"' : `400 100px "Lettering ${shop.lettering}"`}, sans-serif`
  const fit = () => {
    pen.font = face
    const width = lines => Math.max(1, ...lines.map(line => pen.measureText(line).width))
    const size = lines => Math.min(most, 97 * wide / width(lines), tall / lines.length / 1.02)
    const one = [words.join(' ')], two = words.slice(1).map((_, n) => [words.slice(0, n + 1).join(' '), words.slice(n + 1).join(' ')])
    const best = [one, ...two].reduce((a, b) => size(b) > size(a) || size(b) === size(a) && width(b) < width(a) ? b : a), lines = size(one) >= .8 * size(best) ? one : best
    node.textContent = lines.join('\n')
    node.style.fontSize = `min(${size(lines).toFixed(2)}cqw, ${limit})`
  }
  fit()
  // Measured again once the typeface is here.
  document.fonts.load(face, shop.name).then(fit, () => {})
  return node
}

/** The top of a card, as on a real pass: a logo that spells the name stands alone, a small one sits beside it, and without one the name is set in lettering. */
const heading = (shop, ...box) => !shop.logo_tag ? lettered(shop, ...box)
  : [h('img', {src: logoUrl(shop), alt: '', className: shop.logo_wide ? 'wide' : ''}), h('span', {className: shop.logo_wide ? 'hidden' : 'named-beside'}, shop.name)]
const passHead = (shop, ...box) => h('div', {className: 'pass-head'}, heading(shop, ...box))
const long = text => text.length > 22 ? 'long' : null

/** The card, used on the customer's phone, at the counter and in previews. Anything gained since `before` is shown arriving. */
export function cardView(shop, card, brief = false, before = null) {
  if (shop.kind === 'points') return pointsView(shop, card, brief, before)
  const {stamps = 0, rewards = 0} = card
  const goal = Number(shop.goal), columns = goal <= 5 ? goal : goal === 6 ? 3 : goal <= 8 || goal === 12 ? 4 : 5
  const node = h('article', {className: 'pass', 'aria-label': `${shop.name} loyalty card`}, passHead(shop, 78, 17, 11, '40px'),
    h('h2', {className: long(shop.reward)}, shop.reward, h('em', {}, card.code && stamps && stamps < goal ? `${goal - stamps} more ${goal - stamps === 1 ? 'visit' : 'visits'} to go` : `after ${goal} visits`)),
    progress(shop, stamps, before, columns, `min(${shop.style === 'dots' ? 62 : 56}px, ${84 / columns}%)`),
    rewards > 0 && h('div', {className: before && rewards > before.rewards ? 'ready fresh' : 'ready'}, icon('gift'),
      rewards === 1 ? '1 reward ready to use' : `${rewards} rewards ready to use`),
    h('div', {className: 'balance'}, h('span', {}, shop.style === 'number' ? '' : `${stamps} of ${goal} stamps`),
      h('span', {}, card.code ? `Card ${card.code.slice(-4)}` : stamps < goal ? `${goal - stamps} to go` : 'Next stamp earns it')))
  return paint(node, shop)
}

export const points = count => `${count.toLocaleString()} ${count === 1 ? 'point' : 'points'}`
export const day = moment => new Date(moment).toLocaleDateString(undefined, {year: 'numeric', month: 'short', day: 'numeric'})
export const dollars = cents => (cents / 100).toLocaleString(undefined, {style: 'currency', currency: 'USD'})

/** A points card: the balance, then every reward and how far off it is. */
function pointsView(shop, card, brief, before) {
  const balance = card.points ?? 0
  return paint(h('article', {className: 'pass', 'aria-label': `${shop.name} loyalty card`}, passHead(shop, 78, 17, 11, '40px'),
    h('h2', {className: 'count'}, card.points === undefined ? 'Earn points' : [h('b', {}, balance.toLocaleString()), balance === 1 ? ' point' : ' points'],
      h('em', {}, `${points(shop.points_per_dollar)} per $1`)),
    !brief && h('ul', {className: 'prizes'}, shop.prizes.map(prize => {
      const got = balance >= prize.cost
      const share = points => `${Math.min(100, 100 * points / prize.cost)}%`
      const ring = h('div', {className: before ? 'ring fresh' : 'ring', 'aria-hidden': 'true'}, mark('gift'))
      ring.style.setProperty('--share', share(balance))
      if (before) ring.style.setProperty('--from', share(before.points))
      return h('li', {className: got ? 'got' : ''}, ring, h('span', {}, prize.name),
        h('span', {}, got ? 'Ready to use' : balance ? `${points(prize.cost - balance)} to go` : points(prize.cost)))
    })),
    card.code && h('div', {className: 'balance'}, h('span', {}, `Card ${card.code.slice(-4)}`))), shop)
}

const count = (number, word) => `${number.toLocaleString()} ${word}${number === 1 ? '' : 's'}`

/** How far along a card is, in the words service/wallet.py puts on the pass: a label, and the line a phone shows when it changes. */
export function standing(shop, card) {
  if (shop.kind === 'points') {
    const balance = card.points ?? 0, got = shop.prizes.filter(prize => prize.cost <= balance).pop()
    return got ? ['Show this at checkout', `${got.name} ready`] : [shop.prizes[0].name, `${count(shop.prizes[0].cost - balance, 'point')} to go`]
  }
  if (card.rewards) return ['Show this at checkout', card.rewards === 1 ? `${shop.reward} ready` : `${card.rewards} rewards ready`]
  const left = shop.goal - (card.stamps ?? 0)
  return [shop.reward, left ? `${count(left, 'stamp')} to go` : 'Yours with your next stamp']
}

/** Every stamp in the shop's style. `size` is how wide each one is. */
function progress(shop, stamps, before, columns, size) {
  const goal = Number(shop.goal), node = h('div', {className: `stamps ${shop.style} ${shop.shape}`, 'aria-hidden': 'true'})
  if (shop.style === 'number') node.append(h('p', {}, h('b', {}, String(stamps)), ` of ${goal} visits`), h('div', {}, Array.from({length: goal}, (_, n) =>
    h('i', {className: ['step', n < stamps && 'on', before && n < stamps && n >= before.stamps && 'fresh'].filter(Boolean).join(' ')}))))
  else node.append(...Array.from({length: goal}, (_, n) => coin(n === goal - 1 ? 'gift' : shop.mark, n < stamps, before && n < stamps && n >= before.stamps, n === goal - 1)))
  node.style.setProperty('--columns', columns)
  node.style.setProperty('--size', size)
  node.style.setProperty('--steps', goal)
  return node
}

/** The card as Apple Wallet shows it, on one flat color. service/wallet.py makes the real one, and service/art.py draws the band across it. */
export function walletView(shop, card, before = null) {
  const [label, line] = standing(shop, card), points = shop.kind === 'points', stamps = card.stamps ?? 0
  return paint(h('article', {className: 'wallet', 'aria-label': `${shop.name} card in Apple Wallet`},
    h('div', {className: 'wallet-top'}, h('div', {}, heading(shop, 62, 12.4, 8)),
      h('p', {}, h('small', {}, points ? 'Points' : 'Stamps'), points ? (card.points ?? 0).toLocaleString() : `${stamps}/${shop.goal}`)),
    h('div', {className: 'band', 'aria-hidden': 'true'}, points ? bar(shop, card) : stampsIn(shop, stamps, before)),
    h('div', {className: 'wallet-line'}, h('small', {}, label), h('span', {}, line)),
    h('div', {className: 'wallet-code'}, h('img', {src: '/static/home/qr.svg', width: 37, height: 37, alt: 'Sample QR code'}))), {...shop, fill: 'solid'})
}

/** As few rows as keep each stamp close to its largest size. _stamps in service/art.py does the same. */
function stampsIn(shop, stamps, before) {
  const goal = Number(shop.goal), room = rows => Math.min(92 / Math.ceil(goal / rows), 38.4 * .9 / rows, 20)
  const best = .85 * Math.max(...[1, 2, 3, 4].map(room)), rows = [1, 2, 3, 4].find(n => room(n) >= best), size = room(rows) * (shop.style === 'dots' ? .86 : .8)
  const node = progress(shop, stamps, before, Math.ceil(goal / rows), `${size}cqw`)
  node.style.setProperty('--between', `${room(rows) - size}cqw`)
  return node
}

/** Points along a line, with a gift at each reward. _bar in service/art.py does the same. */
function bar(shop, card) {
  const most = shop.prizes.at(-1).cost, balance = card.points ?? 0
  let placed = Infinity
  const gifts = shop.style === 'number' ? [] : [...shop.prizes].reverse().map(prize => {
    const at = Math.max(4, 4 + 92 * prize.cost / most - 12.3)
    if (placed - at < 13.5) return null  // No room beside the next one.
    placed = at
    const spot = coin('gift', prize.cost <= balance, false, true)
    spot.style.setProperty('--at', `${at}cqw`)
    return spot
  })
  const node = h('div', {className: `line ${shop.style} ${shop.shape}`}, h('i'), gifts)
  node.style.setProperty('--full', Math.min(1, balance / most))
  return node
}

/** One card in both of the places a customer sees it, with a switch between them. */
export function faces(node) {
  const stage = h('div', {className: 'stage'}), sides = [['Wallet', walletView], ['Browser', cardView]]
  let side = 0, last
  const show = (...given) => {
    last = given
    stage.replaceChildren(sides[side][1](...given))
  }
  const buttons = sides.map(([label], n) => h('button', {type: 'button', 'aria-pressed': String(n === side), onclick: () => {
    side = n
    buttons.forEach((button, at) => button.setAttribute('aria-pressed', String(at === n)))
    show(...last)
  }}, label))
  node.append(h('div', {className: 'switch', role: 'group', 'aria-label': 'Where the card is shown'}, buttons), stage)
  return show
}

/** A small shower of stamps when someone earns a reward. */
export function celebrate(shop) {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const burst = paint(h('div', {className: 'burst', 'aria-hidden': 'true'}, Array.from({length: 22}, (_, n) => {
    const piece = h('i', {}, n % 3 ? mark(shop.mark) : mark('gift'))
    for (const [name, value] of Object.entries({left: `${4 + 92 * ((n * 7) % 22) / 21}%`, '--size': `${22 + (n * 13) % 30}px`,
      '--turn': `${(n % 2 ? 1 : -1) * (120 + (n * 47) % 200)}deg`, '--wait': `${(n * 61) % 500}ms`, '--drift': `${((n * 29) % 80) - 40}px`}))
      piece.style.setProperty(name, value)
    return piece
  })), shop)
  document.body.append(burst)
  setTimeout(() => burst.remove(), 3200)
}

/** The links down the side, or along the bottom of a phone. */
export function navigate(label, items, current) {
  $('#nav').setAttribute('aria-label', label)
  $('#nav').replaceChildren(...items.map(([id, text, href = `#${id}`]) =>
    h('a', {href, 'aria-current': id === current ? 'page' : null}, icon(id), h('span', {}, text))))
}

/** A tiny version of a shop's card, for lists. */
export const swatch = shop => paint(h('span', {className: 'swatch', 'aria-hidden': 'true'}, shop.logo_tag && !shop.logo_wide ? h('img', {src: logoUrl(shop), alt: ''}) : mark(shop.mark)), shop)

/** What the printed sign looks like. sign.py draws the real one. */
export function signView(shop, qr, address) {
  const first = shop.prizes?.[0]
  return paint(h('figure', {className: 'sign', role: 'img', 'aria-label': `Preview of the ${shop.name} sign`},
    h('div', {className: 'sign-top'}, passHead(shop, 82, 19, 9.5), h('b', {}, shop.kind === 'points' ? 'Earn points' : shop.reward),
      h('span', {}, shop.kind === 'points' ? `${points(shop.points_per_dollar)} per $1.${first ? ` ${first.name} at ${points(first.cost)}` : ''}` : `after ${shop.goal} visits`)),
    h('div', {className: 'sign-foot'}, h('img', {src: svgUrl(qr), alt: ''}), h('div', {}, h('b', {}, 'Scan to get your card'), h('span', {}, 'Point your phone’s camera at the code.')),
      h('small', {}, address))), shop)
}

export const spaced = code => code.replace(/(.{4})(?=.)/g, '$1 ')
export const newKey = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('')

/** For owner and operator pages: go and sign in, then come back here. */
export function signIn(problem) {
  if (problem.status !== 401) return false
  sessionStorage.setItem('next', location.pathname + location.hash)
  location.assign('/login')
  return true
}

export function failure(problem, again) {
  if (!(problem instanceof ApiError)) throw problem
  show(h('section', {className: 'panel'}, h('h1', {}, problem.status === 404 ? 'Not found' : 'Couldn’t load this page'),
    h('p', {}, problem.message), problem.status !== 404 && primary('Try again', again)))
}
