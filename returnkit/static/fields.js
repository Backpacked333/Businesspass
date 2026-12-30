// Pieces shared by the "add a shop" form and shop settings.
import {cardView, contrast, field, h} from './ui.js'

export const number = value => value.toLocaleString()
export const percent = (part, whole) => whole ? `${Math.round(100 * part / whole)}%` : '–'

export const brandFields = shop => h('fieldset', {}, h('legend', {}, 'Card'),
  field('Shop name', 'name', {value: shop.name, required: true, maxlength: '60'}),
  field('Reward', 'reward', {value: shop.reward, required: true, maxlength: '60', placeholder: 'Free coffee'}),
  field('Stamps needed', 'goal', {type: 'number', value: String(shop.goal), required: true, min: '2', max: '20', inputmode: 'numeric'}),
  h('div', {className: 'pair'}, field('Card color', 'color', {type: 'color', value: shop.color}),
    field('Stamp color', 'accent', {type: 'color', value: shop.accent})))

export function timezones(current) {
  const names = Intl.supportedValuesOf?.('timeZone') ?? []
  const all = names.includes(current) ? names : [current, ...names]
  const node = field('Time zone', 'timezone', {options: all.map(name => [name, name.replaceAll('_', ' ')])}, 'Used for daily totals')
  node.querySelector('select').value = current
  return node
}

/** A sample card that follows the form as it's filled in. */
export function preview(form, shop) {
  const holder = h('aside', {className: 'preview', 'aria-label': 'Card preview'})
  const draw = () => {
    const get = name => form.elements[name].value
    const goal = Math.min(20, Math.max(2, Number(get('goal')) || 8))
    const draft = {...shop, name: get('name') || 'Shop name', reward: get('reward') || 'Reward', goal, color: get('color'), accent: get('accent')}
    holder.replaceChildren(cardView(draft, {stamps: Math.min(3, goal - 1), rewards: 0}),
      contrast(draft.color, draft.accent) < 3 ? h('p', {className: 'fine'},
        'These two colors are too close to read, so the card uses black or white for the stamps.') : '')
  }
  form.addEventListener('input', draw)
  draw()
  return holder
}
