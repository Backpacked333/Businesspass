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
  gift: 'M4 11h16v10H4zM2.5 7h19v4h-19zM12 7v14M12 7S10.500 2.500 7.500 3 7 7 12 7Zm0 0s1.500-4.500 4.500-4S17 7 12 7Z',
  copy: 'M9 9h12v12H9zM5 15H3V3h12v2',
  cross: 'M5 5l14 14M19 5 5 19',
  back: 'M22 12H3m7-7-7 7 7 7',
}

export function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('viewBox', '0 0 24 24')
  svg.setAttribute('aria-hidden', 'true')
  const path = document.createElementNS(svg.namespaceURI, 'path')
  path.setAttribute('d', ICONS[name])
  svg.append(path)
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
  h('button', {className: 'primary', type: onclick ? 'button' : 'submit', onclick, ...props}, label, icon('arrow'))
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
  bad_timezone: 'timezone'}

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

export const qrImage = (svg, alt) =>
  h('div', {className: 'qr'}, h('img', {src: `data:image/svg+xml,${encodeURIComponent(svg)}`, alt}))

// --- colors ------------------------------------------------------------------

const PAGE = '#faf8f3'
const INK = '#152d24'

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
const textOn = color => contrast('#ffffff', color) >= contrast('#000000', color) ? '#ffffff' : '#000000'

/** Apply a shop's colors, swapping any that would be unreadable. */
export function paint(node, shop) {
  const text = textOn(shop.color)
  const accent = contrast(shop.accent, shop.color) >= 3 ? shop.accent : text
  const button = contrast(shop.color, PAGE) >= 3 ? shop.color : INK
  for (const [name, value] of Object.entries({brand: shop.color, 'on-brand': text, accent, 'on-accent': textOn(accent),
    button, 'on-button': textOn(button)})) node.style.setProperty(`--${name}`, value)
  return node
}

export const logoUrl = shop => `/api/shops/${shop.slug}/logo?v=${shop.logo_tag}`

/** The stamp card, used on the customer's phone, at the counter and in previews. */
export function cardView(shop, card, brief = false) {
  if (shop.kind === 'points') return pointsView(shop, card, brief)
  const {stamps = 0, rewards = 0} = card
  const goal = Number(shop.goal)
  const columns = goal <= 4 ? goal : goal <= 8 || goal === 12 ? 4 : 5
  const grid = h('div', {className: 'stamps', 'aria-hidden': 'true'}, Array.from({length: goal}, (_, n) =>
    h('span', {className: n < stamps ? 'stamp on' : 'stamp'},
      n < stamps ? icon('tick') : n === goal - 1 ? icon('gift') : String(n + 1))))
  grid.style.setProperty('--columns', columns)
  const node = h('article', {className: 'pass', 'aria-label': `${shop.name} loyalty card`},
    h('div', {className: 'pass-head'}, shop.logo_tag && h('img', {src: logoUrl(shop), alt: ''}),
      h('span', {}, shop.name)),
    h('h2', {}, shop.reward, h('em', {}, `after ${goal} visits`)),
    grid,
    rewards > 0 && h('div', {className: 'ready'}, icon('gift'),
      rewards === 1 ? '1 reward ready to use' : `${rewards} rewards ready to use`),
    h('div', {className: 'balance'}, h('span', {}, `${stamps} of ${goal} stamps`),
      h('span', {}, card.code ? `Card ${card.code.slice(-4)}` : `${goal - stamps} to go`)))
  return paint(node, shop)
}

export const points = count => `${count.toLocaleString()} ${count === 1 ? 'point' : 'points'}`
export const dollars = cents => (cents / 100).toLocaleString(undefined, {style: 'currency', currency: 'USD'})

/** A points card: the balance, then every reward and how far off it is. */
function pointsView(shop, card, brief) {
  const balance = card.points ?? 0
  return paint(h('article', {className: 'pass', 'aria-label': `${shop.name} loyalty card`},
    h('div', {className: 'pass-head'}, shop.logo_tag && h('img', {src: logoUrl(shop), alt: ''}), h('span', {}, shop.name)),
    h('h2', {}, card.points === undefined ? 'Earn points' : points(balance),
      h('em', {}, `${points(shop.points_per_dollar)} per $1`)),
    !brief && h('ul', {className: 'prizes'}, shop.prizes.map(prize => {
      const bar = h('i')
      bar.style.width = `${Math.min(100, 100 * balance / prize.cost)}%`
      return h('li', {className: balance >= prize.cost ? 'got' : ''}, h('span', {}, prize.name),
        h('span', {}, balance >= prize.cost ? 'Ready to use' : balance ? `${points(prize.cost - balance)} to go` : points(prize.cost)),
        h('div', {className: 'meter', 'aria-hidden': 'true'}, bar))
    })),
    card.code && h('div', {className: 'balance'}, h('span', {}, `Card ${card.code.slice(-4)}`))), shop)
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
