// The home page: a phone with passes to stamp, a week to look through, and a card to design and send in.
import {surface} from './glass.js'
import {LOOKS, readLook, studio} from './look.js'
import {$, api, faces, field, form, h, mark, paint, standing, walletView} from './ui.js'

const still = matchMedia('(prefers-reduced-motion: reduce)').matches
const wait = time => new Promise(done => setTimeout(done, still ? 0 : time))

// --- the phone ------------------------------------------------------------------

const looks = Object.fromEntries(LOOKS)
const shop = (name, reward, goal, shape, look, stamps) => ({its: {name, reward, goal, mark: shape, kind: 'punch', logo_tag: '', shape: 'round', ...looks[look]}, card: {stamps, rewards: 0}})
const SHOPS = [
  shop('Side Street Barber', 'Free haircut', 10, 'scissors', 'Midnight', 5),
  shop('Rise Bakery', 'Any loaf', 8, 'bread', 'Peach', 3),
  shop('Corner Gym', 'Guest pass', 6, 'barbell', 'Violet', 2),
  shop('Bloom Florist', 'Free bouquet', 6, 'flower', 'Meadow', 4),
  shop('Tide Surf', 'Free rental', 8, 'drop', 'Lagoon', 6),
]
const screen = $('.screen'), hint = $('.hint')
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
  say()
}

function say() {
  const [{its, card}] = order
  hint.textContent = card.rewards ? 'That one’s on the house! Tap to start again' : touched ? standing(its, card)[1] : 'Tap the pass to stamp it'
}

function stamp() {
  const [seat] = order, before = {...seat.card}
  if (before.rewards) seat.card = {stamps: 0, rewards: 0}
  else if (before.stamps + 1 === seat.its.goal) seat.card = {stamps: seat.its.goal, rewards: 1}
  else seat.card = {stamps: before.stamps + 1, rewards: 0}
  draw(seat, before)
  if (!before.rewards) {
    tell(seat)
    if (touched) navigator.vibrate?.(8)
  }
  say()
}

/** What the phone shows when a pass changes. */
const alert = (its, card, when = 'now') => paint(h('div', {className: 'alert'}, surface(h('i', {className: 'app'}, mark(its.mark)), its), h('b', {}, its.name), h('small', {}, when), h('span', {}, standing(its, card)[1])), its)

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
bring(seats[0])
// One stamp by itself, so it's clear the pass is there to be tapped.
wait(1500).then(() => touched || stamp())

// --- three steps ----------------------------------------------------------------

const sample = SHOPS[1]
$('[data-scene=saved]').append(walletView(sample.its, {stamps: 5}))
const wall = h('div', {className: 'lock'}, h('time', {}, '9:41'), alert(sample.its, {rewards: 1}))
$('[data-scene=told]').append(surface(wall, {...looks.Peach, seed: 9, shape: 'round'}))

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
new IntersectionObserver(([entry], watch) => {
  if (!entry.isIntersecting) return
  week.classList.add('grown')
  watch.disconnect()
}, {threshold: .3}).observe(week)

// --- make yours ----------------------------------------------------------------

const start = {name: '', reward: '', goal: 8, mark: 'pizza', kind: 'punch', logo_tag: '', shape: 'round', ...looks.Ember}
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
  const {name, reward, goal} = node.elements, visits = Number(goal.value)
  proof({...start, ...readLook(node), goal: visits, name: name.value.trim() || 'Your shop', reward: reward.value.trim() || 'Free slice'}, {stamps: Math.ceil(visits / 2), rewards: 0})
}
node.elements.goal.value = String(start.goal)
node.addEventListener('input', show)
$('.bench').replaceChildren(node)
show()
