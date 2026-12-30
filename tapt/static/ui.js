// Shared helpers: requests, page building, dialogs, shop colors and the card itself.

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

const ICONS = {
  arrow: 'M2 12h19m-7-7 7 7-7 7',
  tick: 'm5 12 5 5L19.5 7',
  gift: 'M4 11.5h16V20a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1zM3 7.500h18v4H3zM12 7.500V21M12 7.500C11 4 9.500 3 8 3a2.200 2.200 0 0 0 0 4.500zM12 7.500C13 4 14.500 3 16 3a2.200 2.200 0 0 1 0 4.500z',
  copy: 'M9 9h12v12H9zM5 15H3V3h12v2',
  cross: 'M5 5l14 14M19 5 5 19',
  swap: 'M4 8h14l-4-4M20 16H6l4 4',
  plus: 'M12 5v14M5 12h14',
  back: 'M22 12H3m7-7-7 7 7 7',
}

function drawing(viewBox, ...paths) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('viewBox', viewBox)
  svg.setAttribute('aria-hidden', 'true')
  for (const d of paths) {
    const path = document.createElementNS(svg.namespaceURI, 'path')
    path.setAttribute('d', d)
    svg.append(path)
  }
  return svg
}
export const icon = name => drawing('0 0 24 24', ICONS[name])

/** A closed curve around (cx, cy), drawn from a radius that varies with the angle. */
function curve(cx, cy, steps, radius) {
  let d = ''
  for (let n = 0; n < steps; n++) {
    const angle = 2 * Math.PI * n / steps, r = radius(angle)
    d += `${n ? 'L' : 'M'}${(cx + r * Math.cos(angle)).toFixed(2)} ${(cy + r * Math.sin(angle)).toFixed(2)}`
  }
  return d + 'Z'
}

const SEAL = curve(12, 12, 120, angle => 10.4 + .75 * Math.cos(12 * angle))
function seal() {
  const svg = drawing('0 0 24 24', SEAL, 'm8 12.3 2.7 2.7 5.300-5.800')
  svg.firstChild.setAttribute('class', 'seal')
  return svg
}

/** Fine woven lines, like those on a banknote. The shop's address decides the pattern; sign.py draws the same one. */
export function engraving(seed) {
  let hash = 7
  for (const c of seed) hash = (hash * 31 + c.charCodeAt(0)) % 1000003
  const outer = 6 + hash % 13, inner = 5 + Math.floor(hash / 13) % 9, depth = 4 + Math.floor(hash / 117) % 7
  const rings = []
  for (let n = 0; n < 14; n++) {
    const turn = 2 * Math.PI * n / 14
    rings.push(curve(50, 50, 300, angle => 40 + depth * Math.cos(outer * angle + turn) + 1.5 * Math.cos(2 * outer * angle)))
    rings.push(curve(50, 50, 240, angle => 19 + depth * Math.cos(inner * angle - turn)))
  }
  const svg = drawing('0 0 100 100', rings.join(''))
  svg.setAttribute('class', 'engraving')
  return svg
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
  bad_account: 'file'}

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

const PAGE = '#f4f4f2'
const INK = '#14140f'

function luminance(color) {
  const [r, g, b] = [1, 3, 5].map(at => {
    const c = parseInt(color.slice(at, at + 2), 16) / 255
    return c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4
  })
  return .2126 * r + .7152 * g + .0722 * b
}
export function contrast(a, b) {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (light + .05) / (dark + .05)
}
// White wherever it reads well, otherwise black. One of them always reaches 4.5:1.
const textOn = color => contrast('#ffffff', color) >= 4.5 ? '#ffffff' : '#000000'

/** Apply a shop's colors, swapping any that would be unreadable. */
export function paint(node, shop) {
  const text = textOn(shop.color)
  const shade = text === '#ffffff' ? '#000000' : '#ffffff'  // The card's shading only ever helps its text.
  const deep = '#' + [1, 3, 5].map(at => Math.round(.84 * parseInt(shop.color.slice(at, at + 2), 16)
    + .16 * parseInt(shade.slice(at, at + 2), 16)).toString(16).padStart(2, '0')).join('')
  const reads = Math.min(contrast(shop.accent, shop.color), contrast(shop.accent, deep))
  const accent = reads >= 3 ? shop.accent : text
  const button = contrast(shop.color, PAGE) >= 3 ? shop.color : INK
  for (const [name, value] of Object.entries({brand: shop.color, 'on-brand': text, shade, accent, 'accent-text': reads >= 4.5 ? accent : text, 'on-accent': textOn(accent),
    button, 'on-button': textOn(button)})) node.style.setProperty(`--${name}`, value)
  return node
}

/** Tint the phone's own status bar to match the page. */
export function tintBar() {
  let meta = $('meta[name=theme-color]')
  if (!meta) document.head.append(meta = h('meta', {name: 'theme-color'}))
  meta.setAttribute('content', getComputedStyle(document.body).backgroundColor)
}

export const logoUrl = shop => `/api/shops/${shop.slug}/logo?v=${shop.logo_tag}`

const passHead = shop => h('div', {className: 'pass-head'}, shop.logo_tag && h('img', {src: logoUrl(shop), alt: ''}), h('span', {}, shop.name))
const long = text => text.length > 22 ? 'long' : null

/** The card, used on the customer's phone, at the counter and in previews. Anything gained since `before` is shown arriving. */
export function cardView(shop, card, brief = false, before = null) {
  if (shop.kind === 'points') return pointsView(shop, card, brief, before)
  const {stamps = 0, rewards = 0} = card
  const goal = Number(shop.goal)
  const columns = goal <= 5 ? goal : goal === 6 ? 3 : goal <= 8 || goal === 12 ? 4 : 5
  const grid = h('div', {className: 'stamps', 'aria-hidden': 'true'}, Array.from({length: goal}, (_, n) =>
    h('span', {className: n < stamps ? before && n >= before.stamps ? 'stamp on fresh' : 'stamp on' : 'stamp'},
      n < stamps ? seal() : n === goal - 1 ? icon('gift') : String(n + 1))))
  grid.style.setProperty('--columns', columns)
  const node = h('article', {className: 'pass', 'aria-label': `${shop.name} loyalty card`}, engraving(shop.slug), passHead(shop),
    h('h2', {className: long(shop.reward)}, shop.reward, h('em', {}, `after ${goal} visits`)),
    grid,
    rewards > 0 && h('div', {className: before && rewards > before.rewards ? 'ready fresh' : 'ready'}, icon('gift'),
      rewards === 1 ? '1 reward ready to use' : `${rewards} rewards ready to use`),
    h('div', {className: 'balance'}, h('span', {}, `${stamps} of ${goal} stamps`),
      h('span', {}, card.code ? `Card ${card.code.slice(-4)}` : stamps < goal ? `${goal - stamps} to go` : 'Next stamp earns it')))
  return paint(node, shop)
}

export const points = count => `${count.toLocaleString()} ${count === 1 ? 'point' : 'points'}`
export const day = moment => new Date(moment).toLocaleDateString(undefined, {year: 'numeric', month: 'short', day: 'numeric'})
export const dollars = cents => (cents / 100).toLocaleString(undefined, {style: 'currency', currency: 'USD'})

/** A points card: the balance, then every reward and how far off it is. */
function pointsView(shop, card, brief, before) {
  const balance = card.points ?? 0
  return paint(h('article', {className: 'pass', 'aria-label': `${shop.name} loyalty card`}, engraving(shop.slug), passHead(shop),
    h('h2', {}, card.points === undefined ? 'Earn points' : points(balance),
      h('em', {}, `${points(shop.points_per_dollar)} per $1`)),
    !brief && h('ul', {className: 'prizes'}, shop.prizes.map(prize => {
      const bar = h('i')
      const share = points => `${Math.min(100, 100 * points / prize.cost)}%`
      bar.style.width = share(balance)
      if (before) {
        bar.className = 'fresh'
        bar.style.setProperty('--from', share(before.points))
      }
      return h('li', {className: balance >= prize.cost ? 'got' : ''}, h('span', {}, prize.name),
        h('span', {}, balance >= prize.cost ? 'Ready to use' : balance ? `${points(prize.cost - balance)} to go` : points(prize.cost)),
        h('div', {className: 'meter', 'aria-hidden': 'true'}, bar))
    })),
    card.code && h('div', {className: 'balance'}, h('span', {}, `Card ${card.code.slice(-4)}`))), shop)
}

/** A small shower of stamps when someone earns a reward. */
export function celebrate(shop) {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return
  const burst = paint(h('div', {className: 'burst', 'aria-hidden': 'true'}, Array.from({length: 22}, (_, n) => {
    const piece = h('i', {}, seal())
    for (const [name, value] of Object.entries({left: `${4 + 92 * ((n * 7) % 22) / 21}%`, '--size': `${22 + (n * 13) % 30}px`,
      '--turn': `${(n % 2 ? 1 : -1) * (120 + (n * 47) % 200)}deg`, '--wait': `${(n * 61) % 500}ms`, '--drift': `${((n * 29) % 80) - 40}px`}))
      piece.style.setProperty(name, value)
    return piece
  })), shop)
  document.body.append(burst)
  setTimeout(() => burst.remove(), 3200)
}

/** What the printed sign looks like. sign.py draws the real one. */
export function signView(shop, qr, address) {
  const first = shop.prizes?.[0]
  return paint(h('figure', {className: 'sign', role: 'img', 'aria-label': `Preview of the ${shop.name} sign`},
    h('div', {className: 'sign-top'}, engraving(shop.slug), passHead(shop), h('b', {}, shop.kind === 'points' ? 'Earn points' : shop.reward),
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
