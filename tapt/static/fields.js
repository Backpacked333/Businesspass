// Pieces shared by the "add a shop" form and shop settings.
import MARKS from './marks.js'
import {cardView, contrast, field, h, icon, link, mark, tilt} from './ui.js'

export const number = value => value.toLocaleString()
export const percent = (part, whole) => whole ? `${Math.round(100 * part / whole)}%` : '–'

const KINDS = {punch: ['Punch card', 'One stamp each visit, then a reward.'], points: ['Points', 'Points for every $1 spent, with several rewards.']}

/** Name, card type, rewards and colors. The type is fixed once a customer has joined. */
export function brandFields(shop, locked = false) {
  const kinds = {
    punch: h('fieldset', {},
      field('Reward', 'reward', {value: shop.reward ?? '', required: true, maxlength: '60', placeholder: 'Free coffee'}),
      field('Stamps needed', 'goal', {type: 'number', value: String(shop.goal ?? 8), required: true, min: '2', max: '20', inputmode: 'numeric'})),
    points: h('fieldset', {},
      field('Points per $1', 'points_per_dollar', {type: 'number', value: String(shop.points_per_dollar), required: true, min: '1', max: '100', inputmode: 'numeric'},
        'Totals round down, so $12.50 at 1 point per $1 earns 12.'),
      prizeFields(shop.prizes)),
  }
  const choose = kind => {
    for (const [name, part] of Object.entries(kinds)) part.hidden = part.disabled = name !== kind
  }
  choose(shop.kind)
  return [h('fieldset', {className: 'panel'}, h('legend', {}, 'Card'),
    field('Shop name', 'name', {value: shop.name, required: true, maxlength: '60'}),
    locked ? h('p', {}, `Card type: ${KINDS[shop.kind][0]}. It can’t change now that customers have joined.`)
      : h('div', {className: 'choices', role: 'radiogroup', 'aria-label': 'Card type'}, Object.entries(KINDS).map(([kind, [title, about]]) =>
        h('label', {}, h('input', {type: 'radio', name: 'kind', value: kind, checked: kind === shop.kind, onchange: () => choose(kind)}),
          h('span', {}, title, h('small', {}, about))))),
    kinds.punch, kinds.points), look(shop)]
}

// Pairs that look good together: the card, then its stamps.
export const PALETTES = [['Forest and lime', '#153821', '#def893'], ['Midnight and gold', '#14213d', '#f3c77b'], ['Plum and peach', '#39234e', '#ffd7ad'],
  ['Espresso and cream', '#3b2417', '#f1dcc0'], ['Ink and coral', '#17171a', '#ff8a70'], ['Brick and shell', '#a63a24', '#ffe3cf'],
  ['Ocean and mint', '#0b4650', '#a9f0d1'], ['Rose and wine', '#f7d6d9', '#7a1f3d'], ['Sand and ink', '#eadfca', '#26221c'],
  ['Cobalt and sky', '#1c3fa8', '#cfe1ff'], ['Butter and forest', '#f6d879', '#1f4a33'], ['White and black', '#ffffff', '#111110']]

/** Colors and the stamp shape. */
function look(shop) {
  const color = field('Card color', 'color', {type: 'color', value: shop.color}), accent = field('Accent color', 'accent', {type: 'color', value: shop.accent})
  const [one, two] = [color, accent].map(part => part.querySelector('input'))
  const pairs = PALETTES.map(([name, brand, stamp]) => {
    const button = h('button', {type: 'button', title: name, 'aria-label': name, onclick: () => {
      one.value = brand
      two.value = stamp
      one.dispatchEvent(new Event('input', {bubbles: true}))
    }})
    button.style.setProperty('--brand', brand)
    button.style.setProperty('--accent', stamp)
    return button
  })
  const press = () => pairs.forEach((button, n) => button.setAttribute('aria-pressed', String(PALETTES[n][1] === one.value && PALETTES[n][2] === two.value)))
  const node = h('fieldset', {className: 'panel', oninput: press}, h('legend', {}, 'Look'),
    h('div', {className: 'group', role: 'group', 'aria-label': 'Ready-made colors'}, h('div', {className: 'legend', 'aria-hidden': 'true'}, 'Colors'), h('div', {className: 'palettes'}, pairs)),
    h('div', {className: 'pair'}, color, accent),
    h('fieldset', {className: 'group'}, h('legend', {}, 'Stamp shape'), h('div', {className: 'shapes'}, Object.entries(MARKS).filter(([id]) => id !== 'gift').map(([id, {label}]) =>
      h('label', {title: label}, h('input', {type: 'radio', name: 'mark', value: id, checked: id === shop.mark}), mark(id), h('span', {className: 'hidden'}, label))))))
  press()
  return node
}

const MOST = 10

function prizeFields(prizes) {
  const list = h('div', {className: 'prize-list'})
  const more = link('Add a reward', () => {
    add()
    list.lastChild.querySelector('input').focus()
  })
  const count = () => {
    more.hidden = list.children.length >= MOST
    list.querySelectorAll('button').forEach(button => { button.hidden = list.children.length === 1 })
    list.dispatchEvent(new Event('input', {bubbles: true}))
  }
  const add = (prize = {name: '', cost: ''}) => {
    const row = h('div', {className: 'prize'},
      field('Reward', 'prize_name', {value: prize.name, required: true, maxlength: '60', placeholder: 'Free coffee'}),
      field('Points', 'prize_cost', {type: 'number', value: String(prize.cost), required: true, min: '1', max: '100000', inputmode: 'numeric', placeholder: '50'}),
      h('button', {type: 'button', className: 'remove', 'aria-label': 'Remove this reward', onclick: () => {
        row.remove()
        count()
      }}, icon('cross')))
    if (prize.id) row.dataset.id = prize.id
    list.append(row)
    count()
  }
  prizes.length ? prizes.forEach(add) : add()
  return h('div', {className: 'field'}, list, more)
}

const readPrizes = form => [...form.querySelectorAll('.prize')].map(row => ({
  ...row.dataset.id && {id: Number(row.dataset.id)},
  name: row.querySelector('[name=prize_name]').value, cost: Number(row.querySelector('[name=prize_cost]').value)}))

/** Turn the form's values into what the server expects for the chosen card type. */
export function shopValues({prize_name, prize_cost, goal, points_per_dollar, ...values}, form) {
  if (goal) values.goal = Number(goal)
  if (points_per_dollar) Object.assign(values, {points_per_dollar: Number(points_per_dollar), prizes: readPrizes(form)})
  return values
}

export function timezones(current) {
  const names = Intl.supportedValuesOf?.('timeZone') ?? []
  const all = names.includes(current) ? names : [current, ...names]
  const node = field('Time zone', 'timezone', {options: all.map(name => [name, name.replaceAll('_', ' ')])}, 'Used for daily totals')
  node.querySelector('select').value = current
  return node
}

/** A sample card that follows the form as it's filled in, with the form's own button beside it so it's always in reach. */
export function preview(form, shop) {
  const holder = h('aside', {className: 'preview', 'aria-label': 'Card preview'}), stage = tilt(h('div')), note = h('p', {className: 'fine'})
  form.id = 'card'
  form.querySelector('[type=submit]').setAttribute('form', form.id)
  holder.append(stage, note, form.querySelector('.save'))
  const draw = () => {
    const get = name => form.elements[name].value
    const goal = Math.min(20, Math.max(2, Number(get('goal')) || 8))
    const prizes = readPrizes(form).map(({name, cost}) => ({name: name || 'Reward', cost: cost || 50})).sort((a, b) => a.cost - b.cost)
    const draft = {...shop, name: get('name') || 'Shop name', reward: get('reward') || 'Reward', goal, color: get('color'), accent: get('accent'), mark: get('mark'),
      kind: form.elements.kind?.value ?? shop.kind, points_per_dollar: Number(get('points_per_dollar')) || 1, prizes}
    stage.replaceChildren(cardView(draft, {stamps: Math.min(Math.ceil(goal / 2), goal - 1), points: Math.ceil(prizes[0].cost * 1.2)}))
    note.textContent = contrast(draft.color, draft.accent) < 3 ? 'These two colors are too close to read, so the card uses black or white instead.' : ''
  }
  form.addEventListener('input', draw)
  draw()
  return holder
}
