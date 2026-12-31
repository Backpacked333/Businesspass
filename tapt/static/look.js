// Where a shop chooses how its card looks. The app and the home page share it.
import {shades} from './color.js'
import MARKS from './marks.js'
import {field, h, LETTERING, lettered, mark, paint} from './ui.js'

const look = (name, color, accent = '#ffffff', color2 = color) => [name, {fill: color2 === color ? 'solid' : 'gradient', color, color2, accent}]
/** Ready-made colors, each a starting point for the controls under them. */
export const LOOKS = [
  look('Cream', '#fde9c4', '#d5401b'), look('Oxblood', '#5a1a1d', '#f5e6c8'), look('Volt', '#121212', '#e4ff3c'), look('Fern', '#1f4030', '#f7b9c6'),
  look('Tide', '#9ad4e6', '#12355b'), look('Cobalt', '#1c4fd8'), look('Butter', '#ffd84d', '#1d1d1f'), look('Night', '#14213d', '#f3c77b'),
  look('Violet', '#4a45f0', '#ffffff', '#8a3ff0'), look('Reef', '#0a5f8a', '#ffffff', '#0b7a68'), look('Lilac', '#e9e2ff', '#2a1a5e', '#cdbcff'), look('Brick', '#c93a22', '#ffe9d0'),
]
const COLORS = ['fill', 'color', 'color2', 'accent']
export const KEYS = ['name', 'reward', 'goal', 'style', 'lettering', ...COLORS, 'shape', 'mark']
const STYLES = {icons: 'Icons', dots: 'Dots', number: 'Number'}, FILLS = {solid: 'Solid', gradient: 'Gradient'}, SHAPES = {round: 'Round', square: 'Square'}

/** The look in a form, ready to draw or to send. */
export const readLook = form => Object.fromEntries(['style', 'lettering', ...COLORS, 'shape', 'mark'].map(key => [key, form.elements[key].value]))

/** A few stamps, enough to show what a choice does. */
function sample({style, shape, mark: name}) {
  if (style === 'number') return h('span', {className: 'mini number'}, h('b', {}, '5'), h('span', {}, h('i', {className: 'on'}), h('i', {className: 'on'}), h('i')))
  return h('span', {className: `mini stamps ${style} ${shape}`}, [1, 1, 0].map(on => h('span', {className: on ? 'coin on' : 'coin'}, mark(name))))
}

/** Every control over a card's look. `folded` tucks the finer ones away until they're asked for. */
export function studio(shop, folded = false) {
  const now = {...LOOKS[0][1], style: 'icons', lettering: 'retro', shape: 'round', mark: 'star'}
  for (const key of Object.keys(now)) now[key] = shop[key] ?? now[key]
  const tiles = []  // Each tile, and what it shows of the look being made.
  const tile = part => {
    const node = h('span', {className: 'tile', 'aria-hidden': 'true'})
    tiles.push([node, part])
    return node
  }
  const choice = (name, options, pictured) => h('div', {className: pictured ? `tiles ${name === 'lettering' ? 'faces' : 'few'}` : 'either'}, Object.entries(options).map(([value, label]) =>
    h('label', {}, h('input', {type: 'radio', name, value, checked: value === now[name]}), pictured && tile(its => ({...its, [name]: value, letters: name === 'lettering'})), h('span', {}, label))))
  const part = (title, ...inside) => h('fieldset', {}, h('legend', {}, title), inside)
  const color = (name, label) => field(label, name, {type: 'color', value: now[name]})
  const second = color('color2', 'Fades into'), shape = part('Dot shape', choice('shape', SHAPES))
  const wallet = h('p', {className: 'aside'}, 'Apple Wallet only allows one flat color, so the pass uses your main color. The gradient shows on the browser card and your sign.')
  const faint = h('p', {className: 'aside', role: 'status'})

  const ready = LOOKS.map(([name, its]) => {
    const button = h('button', {type: 'button', onclick: () => {
      node.querySelectorAll('[name=fill]').forEach(input => { input.checked = input.value === its.fill })
      for (const key of ['color', 'color2', 'accent']) node.querySelector(`[name=${key}]`).value = its[key]
      node.dispatchEvent(new Event('input', {bubbles: true}))
    }}, tile(shown => ({...shown, ...its, one: true})), name)
    return [button, its]
  })
  const finer = [
    part('Background', choice('fill', FILLS), h('div', {className: 'inks'}, color('color', 'Main color'), second, color('accent', 'Stamp color')), wallet, faint),
    shape,
  ]
  const icons = part('Icon', h('div', {className: 'shapes'}, Object.entries(MARKS).filter(([id]) => id !== 'gift').map(([id, {label}]) =>
    h('label', {title: label}, h('input', {type: 'radio', name: 'mark', value: id, checked: id === now.mark}), mark(id), h('span', {className: 'hidden'}, label)))))
  const node = h('div', {className: 'studio'}, part('Style', choice('style', STYLES, true)),
    !shop.logo_tag && part('Lettering', choice('lettering', LETTERING, true), h('p', {className: 'aside'}, 'For your name, until you add a logo.')), shop.logo_tag && h('input', {type: 'hidden', name: 'lettering', value: now.lettering}), part('Colors', h('div', {className: 'tiles'}, ready.map(([button]) => button))),
    folded ? [icons, h('details', {}, h('summary', {}, 'Mix your own colors'), finer)] : [...finer, icons])

  const draw = () => {
    for (const key of Object.keys(now)) now[key] = (node.querySelector(`[name=${key}]:checked`) ?? node.querySelector(`[name=${key}]:not([type=radio])`)).value
    second.hidden = wallet.hidden = now.fill === 'solid'
    shape.hidden = now.style !== 'dots'
    faint.textContent = shades(now).stamp === now.accent ? '' : 'That stamp color is hard to see on this background, so the card uses a clearer one.'
    for (const [tile, part] of tiles) {
      const its = part(now), called = node.closest('form')?.elements.name?.value.trim() || 'Your shop'
      tile.replaceChildren(its.letters ? lettered({...its, name: called}, 88, 30, 21) : its.one ? h('span', {className: 'one'}, mark(its.mark)) : sample(its))
      paint(tile, its)
    }
    for (const [button, its] of ready) button.setAttribute('aria-pressed', String(Object.entries(its).every(([key, value]) => now[key] === value || key === 'color2' && now.fill === 'solid')))
  }
  node.addEventListener('input', draw)
  draw()
  // The name sits outside these controls, and its lettering follows it.
  requestAnimationFrame(() => node.closest('form')?.elements.name?.addEventListener('input', draw))
  return node
}
