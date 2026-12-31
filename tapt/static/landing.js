// The home page: a phone with passes to stamp, a week to look through, and a card to design and send in.
import {mix} from './color.js'
import {LOOKS, readLook, studio} from './look.js'
import {$, api, faces, field, form, h, mark, paint, standing, walletView} from './ui.js'

const still = matchMedia('(prefers-reduced-motion: reduce)').matches
const wait = time => new Promise(done => setTimeout(done, still ? 0 : time))

// --- the phone ------------------------------------------------------------------

const looks = Object.fromEntries(LOOKS)
const shop = (name, file, reward, goal, mark, style, look, stamps) => ({its: {name, logo: `/static/home/logos/${file}.svg`, logo_tag: file, logo_wide: true, reward, goal, mark, style, kind: 'punch', lettering: 'modern', shape: 'round', ...looks[look]}, card: {stamps, rewards: 0}})
// Made-up shops, each with a logo of its own, as real ones have.
const SHOPS = [
  shop('Low Tide', 'low-tide', 'Free rental', 6, 'sun', 'icons', 'Tide', 2),
  shop('Golden Hour', 'golden-hour', 'Any loaf', 8, 'bread', 'icons', 'Cream', 4),
  shop('Halloran’s', 'hallorans', 'Free haircut', 10, 'scissors', 'dots', 'Oxblood', 7),
  shop('Ironside', 'ironside', 'Guest pass', 12, 'barbell', 'number', 'Volt', 9),
  shop('Wildfern', 'wildfern', 'Free bouquet', 6, 'flower', 'dots', 'Fern', 4),
]
const screen = $('.screen'), hint = $('.hint')
const top = [$('header'), $('.hero')], floor = $('.floor'), air = h('div', {className: 'air', 'aria-hidden': 'true'})
document.body.append(air)

/** Little stamps that fly out from a point on the screen. */
function scatter(from, marks, colors, count = 9, reach = 90) {
  if (still || !from) return
  const box = from.getBoundingClientRect(), left = box.left + box.width / 2, topmost = box.top + box.height / 2
  for (let n = 0; n < count; n++) {
    const bit = h('i', {className: 'bit'}, mark(marks[n % marks.length]))
    const angle = Math.PI * (2 * n / count - .5) + (Math.random() - .5) * .5, far = reach * (.6 + Math.random() * .6), spin = (Math.random() - .5) * 300
    Object.assign(bit.style, {left: `${left}px`, top: `${topmost}px`, color: colors[n % colors.length]})
    air.append(bit)
    const at = (x, y, size, by) => `translate(${x}px, ${y}px) rotate(${by}deg) scale(${size})`
    bit.animate([{transform: at(0, 0, .3, 0)}, {transform: at(Math.cos(angle) * far, Math.sin(angle) * far, 1, spin * .7), opacity: 1, offset: .45, easing: 'ease-in'},
      {transform: at(Math.cos(angle) * far * 1.15, Math.sin(angle) * far + reach, .7, spin), opacity: 0}], {duration: 850 + Math.random() * 250, delay: 260, fill: 'backwards', easing: 'cubic-bezier(.1, .8, .3, 1)'}).onfinish = () => bit.remove()
  }
}
const PARTY = ['#d5401b', '#f2a51f', '#12355b', '#f7b9c6', '#1f4030', '#4a45f0']

/** Press a stamp onto the page itself. */
function press(x, y, size, by, className = '') {
  const node = h('i', {className}, mark(order[0].its.mark))
  Object.assign(node.style, {left: x, top: y, rotate: `${by}deg`})
  node.style.setProperty('--size', `${size}px`)
  floor.append(node)
  return node
}
const seats = SHOPS.map(({its, card}) => {
  const button = h('button', {type: 'button', onclick: () => {
    touched = true
    if (order[0] === seat) stamp()
    else bring(seat)
  }})
  const face = h('div', {'aria-hidden': 'true'})
  const seat = {its, card, button, face, node: h('div', {className: 'seat'}, face, button)}
  return seat
})
let order = [...seats], touched = false, banner, gone

const draw = (seat, before = null) => seat.face.replaceChildren(walletView(seat.its, seat.card, before))

/** Pull a pass out of the stack, the way Wallet does. The rest wait underneath with their tops showing. */
function bring(seat) {
  order = [seat, ...order.filter(other => other !== seat)]
  order.forEach((other, at) => {
    other.node.style.setProperty('--at', at)
    other.node.classList.toggle('front', !at)
    other.button.setAttribute('aria-label', at ? `Show the ${other.its.name} card` : `Stamp the ${other.its.name} card`)
  })
  for (const part of top) paint(part, seat.its)
  $('meta[name=theme-color]').content = seat.its.color
  floor.querySelectorAll('i').forEach((node, n) => {
    const next = node.cloneNode()
    next.append(mark(seat.its.mark))
    next.style.setProperty('--wait', `${n * 45}ms`)
    node.replaceWith(next)
  })
  say()
}

function say() {
  const [{its, card}] = order
  hint.textContent = card.rewards ? 'That one’s on the house! Tap to start again' : touched ? standing(its, card)[1] : 'Go on, stamp it'
}

function stamp() {
  const [seat] = order, before = {...seat.card}
  if (before.rewards) seat.card = {stamps: 0, rewards: 0}
  else if (before.stamps + 1 === seat.its.goal) seat.card = {stamps: seat.its.goal, rewards: 1}
  else seat.card = {stamps: before.stamps + 1, rewards: 0}
  draw(seat, before)
  if (!before.rewards) {
    tell(seat)
    const fresh = seat.face.querySelectorAll('.fresh')
    if (seat.card.rewards) scatter(fresh[fresh.length - 1], [seat.its.mark, 'gift', 'star', 'heart'], PARTY, 26, 210)
    else scatter(fresh[0], [seat.its.mark], [seat.its.accent])
    if (touched) navigator.vibrate?.(8)
  }
  say()
}

/** What the phone shows when a pass changes. */
const alert = (its, card, when = 'now') => paint(h('div', {className: 'alert'}, h('i', {className: 'app'}, mark(its.mark)), h('b', {}, its.name), h('small', {}, when), h('span', {}, standing(its, card)[1])), its)

function tell(seat) {
  banner?.remove()
  clearTimeout(gone)
  screen.append(banner = alert(seat.its, seat.card))
  banner.setAttribute('aria-hidden', 'true')
  gone = setTimeout(() => {
    banner.classList.add('gone')
    gone = setTimeout(() => banner.remove(), 500)
  }, 2600)
}

seats.forEach(seat => draw(seat))
screen.append(...seats.map(seat => seat.node))
for (const [x, y, size, by] of innerWidth > 1000 ? [[4, 7, 74, -12], [26, 3, 58, 16], [49, 13, 92, -18], [55, 46, 60, 22], [50, 84, 116, 10], [23, 92, 84, -10], [3, 84, 62, 20], [93, 12, 88, 16], [96, 52, 60, -14], [91, 90, 100, 12]]
  : [[3, 50, 56, -14], [95, 58, 64, 14], [4, 74, 70, 12], [97, 82, 52, -16], [6, 96, 58, 10], [90, 97, 66, -8]]) press(`${x}%`, `${y}%`, size, by)
bring(seats[0])
// Anywhere around the phone can be stamped too.
$('.hero').addEventListener('click', event => {
  if (event.target.closest('a, .phone')) return
  const box = floor.getBoundingClientRect(), mine = floor.querySelectorAll('.mine')
  if (mine.length > 11) mine[0].remove()
  press(`${event.clientX - box.left}px`, `${event.clientY - box.top}px`, 62 + Math.random() * 40, Math.random() * 50 - 25, 'mine')
})
// It plays by itself for a few seconds, so it's clear the passes are there to be tapped.
wait(1100).then(() => {
  if (touched) return
  stamp()
  if (!still) wait(1900).then(() => touched || bring(seats[1])).then(() => wait(900)).then(() => touched || stamp())
})

/** Run something the first time a part of the page comes into view. */
const seen = (node, run, share = .45) => new IntersectionObserver(([entry], watch) => {
  if (!entry.isIntersecting) return
  watch.disconnect()
  run()
}, {threshold: share}).observe(node)

// --- three steps ----------------------------------------------------------------

const sample = SHOPS.find(its => its.its.mark === 'bread')
const sign = $('.scene > img'), stamped = $('[data-scene=stamped]'), told = $('[data-scene=told]')
sign.classList.add('waiting')
seen(sign.parentNode, () => sign.classList.remove('waiting'))
stamped.append(walletView(sample.its, {stamps: 5}))
seen(stamped, () => {
  stamped.replaceChildren(walletView(sample.its, {stamps: 6}, {stamps: 5}))
  scatter(stamped.querySelector('.fresh'), ['bread'], [sample.its.accent])
})
const note = alert(sample.its, {rewards: 1})
note.classList.add('gone')
told.append(h('div', {className: 'lock'}, h('time', {}, '9:41'), note))
seen(told, () => {
  note.classList.remove('gone')
  scatter(note, ['bread', 'gift', 'heart'], PARTY, 16, 170)
})

// --- the week -------------------------------------------------------------------

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const WEEK = [[10, 32, 14, 10, 12, 11, 11, 5, 5, 12, 3], [19, 25, 21, 16, 7, 17, 6, 3, 7, 14, 2], [8, 34, 12, 14, 8, 6, 14, 8, 5, 8, 4], [18, 22, 24, 13, 10, 15, 6, 2, 8, 7, 0],
  [16, 28, 14, 11, 10, 10, 13, 6, 7, 7, 3], [15, 26, 18, 12, 10, 11, 10, 6, 5, 3, 1], [13, 27, 20, 8, 11, 13, 12, 2, 4, 7, 4]]
const OPENS = 7, MOST = 34
const clock = hour => `${hour % 12 || 12} ${hour < 12 ? 'AM' : 'PM'}`
const week = $('.week'), readout = $('.readout')
const read = (day, hour) => {
  const visits = WEEK[day][hour]
  readout.children[0].textContent = `${DAYS[day]}, ${clock(OPENS + hour)}`
  readout.children[1].textContent = visits === 1 ? '1 visit' : `${visits} visits`
}
WEEK.forEach((hours, day) => {
  week.append(h('span', {}, DAYS[day].slice(0, 3)), ...hours.map((visits, hour) => {
    const dot = h('i', {onpointerenter: () => read(day, hour)})
    dot.style.setProperty('--size', Math.sqrt(visits / MOST).toFixed(3))
    dot.style.setProperty('--n', day + hour * 3)
    return dot
  }))
})
for (const hour of [0, 5, 10]) {
  const label = h('span', {className: 'hour'}, clock(OPENS + hour))
  label.style.gridColumn = `${hour + (hour === 10 ? 0 : 2)} / span ${hour === 10 ? 3 : 2}`
  if (hour === 10) label.style.textAlign = 'right'
  week.append(label)
}
week.addEventListener('pointerleave', () => read(2, 1))
seen(week, () => week.classList.add('grown'), .3)

// --- make yours ----------------------------------------------------------------

const start = {name: '', reward: '', goal: 8, mark: 'pizza', kind: 'punch', logo_tag: '', style: 'icons', lettering: 'retro', shape: 'round', ...looks.Brick}
const proof = faces($('.proof'))
const node = form([
  h('div', {className: 'row'}, field('Shop name', 'name', {required: true, maxlength: '60', placeholder: 'Your shop', autocomplete: 'organization'}),
    field('Reward', 'reward', {required: true, maxlength: '60', placeholder: 'Free slice', autocomplete: 'off'}),
    field('Visits', 'goal', {options: [5, 6, 8, 10, 12].map(n => [String(n), String(n)])})),
  studio(start, innerWidth < 1000),
  h('div', {className: 'post'}, h('div', {className: 'ends'}, field('Your email or phone', 'contact', {required: true, maxlength: '254', autocomplete: 'email'}),
    h('button', {type: 'submit', className: 'send'}, 'Send us this card')),
    h('p', {}, 'We’ll get back to you about setting it up. ', h('a', {href: '/privacy'}, 'What we store'))),
], async ({contact, name, reward, goal}) => {
  await api('/api/leads', {contact, name, reward, goal: Number(goal), ...readLook(node)})
  const title = h('h3', {tabindex: '-1'}, 'Got it!')
  node.replaceWith(h('div', {className: 'sent'}, title, h('p', {}, `Your card for ${name.trim()} is with us. We’ll be in touch at ${contact.trim()}.`)))
  title.focus()
})
const show = () => {
  const {name, reward, goal} = node.elements, visits = Number(goal.value), look = readLook(node)
  $('.make').style.backgroundColor = mix(look.color, '#ffffff', .8)
  proof({...start, ...look, goal: visits, name: name.value.trim() || 'Your shop', reward: reward.value.trim() || 'Free slice'}, {stamps: Math.ceil(visits / 2), rewards: 0})
}
node.elements.goal.value = String(start.goal)
node.addEventListener('input', show)
$('.bench').replaceChildren(node)
show()

// --- the end ---------------------------------------------------------------------

const full = $('.full')
full.append(...['bread', 'scissors', 'sun', 'barbell', 'flower', 'coffee', 'pizza', 'gift'].map((name, n) => {
  const spot = h('i', {}, mark(name))
  spot.style.setProperty('--n', n)
  return spot
}))
seen(full, () => {
  full.classList.add('done')
  wait(8 * 130).then(() => scatter(full.lastChild, ['gift', 'star', 'heart', 'bread', 'sun', 'flower'], PARTY, 30, 230))
}, 1)
