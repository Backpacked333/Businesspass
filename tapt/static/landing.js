// The home page: a hand of cards to stamp, a week to look through, and a card to design and send in.
import MARKS from './marks.js'
import {PALETTES} from './fields.js'
import {$, api, cardView, field, form, h, icon, mark, tilt} from './ui.js'

const still = matchMedia('(prefers-reduced-motion: reduce)').matches
const wait = time => new Promise(done => setTimeout(done, still ? 0 : time))

// --- the hand of cards ----------------------------------------------------------

const shop = (name, reward, goal, shape, color, accent) => ({name, reward, goal, mark: shape, color, accent, kind: 'punch', logo_tag: ''})
const SHOPS = [
  shop('Bloom Florist', 'Free bouquet', 6, 'flower', '#1c7c54', '#ffffff'),
  shop('Side Street Barber', 'Free haircut', 8, 'scissors', '#1f5eff', '#ffffff'),
  shop('Juniper Coffee', 'Free coffee', 8, 'coffee', '#ffd23f', '#1d1d1f'),
  shop('Rise Bakery', 'Any loaf', 8, 'bread', '#ff9dc1', '#5b1231'),
  shop('Corner Gym', 'Guest pass', 6, 'barbell', '#6b46e5', '#ffffff'),
]
const fan = $('.fan'), hint = $('.hint')
const seats = SHOPS.map((its, n) => {
  const button = h('button', {type: 'button', onclick: () => {
    touched = true
    if (front === n) stamp()
    else bring(n)
  }})
  const face = h('div', {'aria-hidden': 'true'})
  const node = h('div', {className: 'seat'}, face, button)
  return {its, node, button, face, card: {stamps: Math.min(its.goal - 2, 1 + n), rewards: 0}}
})
let front = 2, touched = false

const draw = (seat, before = null) => seat.face.replaceChildren(cardView(seat.its, seat.card, false, before))

/** Move a card to the middle; the rest close up around it. */
function bring(n) {
  front = n
  const many = seats.length, half = (many - 1) / 2
  seats.forEach((seat, at) => {
    const spot = (at - n + many + half) % many - half
    seat.node.style.setProperty('--spot', spot)
    seat.node.style.setProperty('--far', Math.abs(spot))
    seat.button.setAttribute('aria-label', spot ? `Show the ${seat.its.name} card` : `Stamp the ${seat.its.name} card`)
  })
  say()
}

function say() {
  const {card, its} = seats[front], left = its.goal - card.stamps
  hint.textContent = card.rewards ? 'That one’s on the house! Tap to start again' : left === 1 ? 'One more to go' : touched ? `${left} more to go` : 'Tap the card to stamp it'
}

function stamp() {
  const seat = seats[front], before = {...seat.card}
  if (before.rewards) seat.card = {stamps: 0, rewards: 0}
  else if (before.stamps + 1 === seat.its.goal) seat.card = {stamps: seat.its.goal, rewards: 1}
  else seat.card = {stamps: before.stamps + 1, rewards: 0}
  draw(seat, before)
  if (!before.rewards) {
    const spots = seat.face.querySelectorAll('.coin.fresh')
    burst(spots[spots.length - 1], seat.its, seat.card.rewards ? 34 : 7)
    if (touched) navigator.vibrate?.(8)
  }
  say()
}

/** Little stamps fly out of `from`. */
function burst(from, its, many) {
  if (still || !from) return
  const box = from.getBoundingClientRect(), stage = fan.getBoundingClientRect(), big = many > 10
  for (let n = 0; n < many; n++) {
    const size = (big ? 20 : 13) + Math.random() * (big ? 20 : 9), way = Math.PI * 2 * (n + Math.random() * .6) / many, far = (big ? 170 : 58) * (.6 + Math.random() * .7)
    const bit = h('i', {className: 'bit', 'aria-hidden': 'true'}, mark(n % 4 ? its.mark : 'gift'))
    Object.assign(bit.style, {width: `${size}px`, height: `${size}px`, color: big ? SHOPS[n % SHOPS.length].color : its.accent})
    fan.append(bit)
    const x = box.left - stage.left + box.width / 2 - size / 2, y = box.top - stage.top + box.height / 2 - size / 2
    const to = (part, drop, turn, scale) => `translate(${x + Math.cos(way) * far * part}px, ${y + Math.sin(way) * far * part + drop}px) rotate(${turn}deg) scale(${scale})`
    bit.animate([{transform: to(.2, 0, 0, .4)}, {transform: to(1, 0, 90 * Math.cos(way), 1), offset: .45, easing: 'ease-in'}, {transform: to(1.15, big ? 190 : 34, 200 * Math.cos(way), big ? .9 : 0), opacity: 0}],
      {duration: big ? 1500 : 720, easing: 'cubic-bezier(.1, .8, .3, 1)'}).onfinish = () => bit.remove()
  }
}

seats.forEach(seat => draw(seat))
fan.append(...seats.map(seat => seat.node))
fan.classList.add('shut')
bring(front)
requestAnimationFrame(async () => {
  await wait(120)
  fan.classList.remove('shut')
  await wait(1100)
  // One stamp by itself, so it's clear the card is there to be tapped.
  if (!touched) stamp()
})

// --- two scans ------------------------------------------------------------------

const sample = SHOPS[2]
$('[data-scene=stamped]').append(cardView(sample, {stamps: 5, rewards: 0}), h('p', {className: 'said'}, h('i', {}, icon('tick')), 'Stamp added'))
$('[data-scene=ready]').append(cardView(sample, {stamps: 0, rewards: 1}))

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

const COLORS = [['Green and white', '#1c7c54', '#ffffff'], ['Blue and white', '#1f5eff', '#ffffff'], ['Yellow and ink', '#ffd23f', '#1d1d1f'], ['Pink and wine', '#ff9dc1', '#5b1231'],
  ['Violet and white', '#6b46e5', '#ffffff'], ...PALETTES.filter(([name]) => !/Plum|Cobalt|Butter|Midnight|Sand/.test(name))]
const [, color, accent] = COLORS[1]
const draft = {name: '', reward: '', goal: 8, color, accent, mark: 'pizza', kind: 'punch', logo_tag: ''}
const proof = tilt($('.proof'))
function show() {
  const goal = Number(draft.goal)
  proof.replaceChildren(cardView({...draft, goal, name: draft.name.trim() || 'Your shop', reward: draft.reward.trim() || 'Free slice'}, {stamps: Math.ceil(goal / 2)}))
}

const swatches = COLORS.map(([name, color, accent]) => {
  const button = h('button', {type: 'button', 'aria-label': name, title: name, 'aria-pressed': String(color === draft.color), onclick: () => {
    Object.assign(draft, {color, accent})
    swatches.forEach(other => other.setAttribute('aria-pressed', String(other === button)))
    show()
  }})
  button.style.setProperty('--a', color)
  button.style.setProperty('--b', accent)
  return button
})
const shapes = Object.entries(MARKS).filter(([id]) => id !== 'gift').flatMap(([id, {label}]) => [
  h('input', {type: 'radio', name: 'mark', value: id, id: `m-${id}`, className: 'hidden', checked: id === draft.mark}),
  h('label', {for: `m-${id}`, title: label}, mark(id), h('span', {className: 'hidden'}, label))])
const node = form([
  h('div', {className: 'row'}, field('Shop name', 'name', {required: true, maxlength: '60', placeholder: 'Your shop', autocomplete: 'organization'}),
    field('Reward', 'reward', {required: true, maxlength: '60', placeholder: 'Free slice', autocomplete: 'off'}),
    field('Visits', 'goal', {options: [5, 6, 8, 10, 12].map(n => [String(n), String(n)])})),
  h('fieldset', {}, h('legend', {}, 'Color'), h('div', {className: 'swatches'}, swatches)),
  h('fieldset', {}, h('legend', {}, 'Stamp'), h('div', {className: 'shapes'}, shapes)),
  h('div', {className: 'post'}, h('div', {className: 'ends'}, field('Your email or phone', 'contact', {required: true, maxlength: '254', autocomplete: 'email'}),
    h('button', {type: 'submit', className: 'send'}, 'Send us this card')),
    h('p', {}, 'We’ll get back to you about setting it up. ', h('a', {href: '/privacy'}, 'What we store'))),
], async ({contact}) => {
  await api('/api/leads', {contact, name: draft.name, reward: draft.reward, goal: Number(draft.goal), color: draft.color, accent: draft.accent, mark: draft.mark})
  const title = h('h3', {tabindex: '-1'}, 'Got it!')
  node.replaceWith(h('div', {className: 'sent'}, title, h('p', {}, `Your card for ${draft.name.trim()} is with us. We’ll be in touch at ${contact.trim()}.`)))
  title.focus()
})
node.elements.goal.value = String(draft.goal)
node.addEventListener('input', event => {
  if (event.target.name in draft) {
    draft[event.target.name] = event.target.value
    show()
  }
})
$('.bench').replaceChildren(node)
show()
