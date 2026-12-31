// Where a shop chooses how its card looks. The app and the home page share it.
import {SCENES, GLASSES, surface} from './glass.js'
import MARKS from './marks.js'
import {field, h, mark, paint} from './ui.js'

const look = (name, scene, seed, [color, color2 = color, color3 = color2], glass = 'clear', accent = '#ffffff') => [name, {scene, seed, color, color2, color3, glass, accent}]

/** Ready-made looks, each a starting point for the controls under them. */
export const LOOKS = [
  look('Midnight', 'halo', 0, ['#050b2a', '#1238d6', '#7fd0ff']),
  look('Peach', 'aurora', 2, ['#ffd9c2', '#ff9db0', '#ffc46b']),
  look('Violet', 'aurora', 5, ['#2b0f6b', '#7a2ff0', '#ff4fa0'], 'frost'),
  look('Meadow', 'silk', 3, ['#f4faef', '#b5e3c0', '#ffe9a8']),
  look('Graphite', 'solid', 0, ['#17181c']),
  look('Lagoon', 'silk', 4, ['#021c2b', '#00667f', '#3fd8d0'], 'frost'),
  look('Haze', 'fade', 1, ['#e7e4ff', '#c9d6ff', '#ffd6ea'], 'frost'),
  look('Ember', 'halo', 1, ['#2a0508', '#b3121d', '#ff6a3c']),
  look('Espresso', 'silk', 1, ['#1c0b05', '#6e2f16', '#d98f5a']),
  look('Sunrise', 'fade', 0, ['#ffcf33', '#ff9f43', '#ff7a7a']),
  look('Forest', 'aurora', 7, ['#04211a', '#0b6b4d', '#5fe0a0'], 'color', '#def893'),
  look('Pearl', 'solid', 0, ['#f2f2f4'], 'color', '#1d1d1f'),
]
const KEYS = ['scene', 'seed', 'color', 'color2', 'color3', 'glass', 'accent', 'shape']
const SHAPES = {round: 'Round', square: 'Square'}

/** The look in a form, ready to draw or to send. */
export const readLook = form => Object.fromEntries([...KEYS, 'mark'].map(key => [key, key === 'seed' ? Number(form.elements[key].value) : form.elements[key].value]))

/** Every control over a card's look. `folded` tucks the finer ones away until they're asked for. */
export function studio(shop, folded = false) {
  const current = {...LOOKS[0][1], shape: 'round', ...Object.fromEntries(Object.entries(shop).filter(([key]) => KEYS.includes(key) || key === 'mark'))}
  const tiles = []  // Each tile, and what it shows of the look being made.
  const tile = part => {
    const node = h('span', {className: 'tile', 'aria-hidden': 'true'}, h('i', {className: 'coin on'}, mark(current.mark)))
    tiles.push([node, part])
    return node
  }
  const choice = (name, options, part) => h('div', {className: name === 'scene' ? 'tiles' : 'tiles few'}, Object.entries(options).map(([value, label]) =>
    h('label', {}, h('input', {type: 'radio', name, value, checked: value === current[name]}), tile(now => ({...now, [name]: value, ...part?.(now)})), label)))
  const color = (name, label) => field(label, name, {type: 'color', value: current[name]})
  const seed = h('input', {type: 'hidden', name: 'seed', value: String(current.seed)})
  const inks = [color('color', 'Main color'), color('color2', 'Second color'), color('color3', 'Third color')], tint = color('accent', 'Glass color')
  const shuffle = h('button', {type: 'button', className: 'shuffle', onclick: () => {
    seed.value = String((Number(seed.value) + 1 + Math.floor(Math.random() * 98)) % 100)
    changed()
  }}, 'Shuffle')

  const ready = LOOKS.map(([name, its]) => h('button', {type: 'button', onclick: () => {
    for (const [key, value] of Object.entries(its)) {
      const inputs = node.querySelectorAll(`[name=${key}]`)
      if (inputs[0].type === 'radio') inputs.forEach(input => { input.checked = input.value === value })
      else inputs[0].value = String(value)
    }
    changed()
  }}, tile(now => ({...its, shape: now.shape})), name))
  const finer = [
    h('fieldset', {}, h('legend', {}, 'Background'), choice('scene', SCENES), shuffle, seed),
    h('fieldset', {}, h('legend', {}, 'Colors'), h('div', {className: 'inks'}, inks)),
    h('fieldset', {}, h('legend', {}, 'Glass'), choice('glass', GLASSES), h('div', {className: 'inks'}, tint)),
    h('fieldset', {}, h('legend', {}, 'Stamps'), choice('shape', SHAPES)),
  ]
  const icons = h('fieldset', {}, h('legend', {}, 'Icon'), h('div', {className: 'shapes'}, Object.entries(MARKS).filter(([id]) => id !== 'gift').map(([id, {label}]) =>
    h('label', {title: label}, h('input', {type: 'radio', name: 'mark', value: id, checked: id === current.mark}), mark(id), h('span', {className: 'hidden'}, label)))))
  const node = h('div', {className: 'studio'}, h('fieldset', {}, h('legend', {}, 'Look'), h('div', {className: 'tiles'}, ready)),
    folded ? [icons, h('details', {}, h('summary', {}, 'Fine-tune it'), finer)] : [...finer, icons])

  let waiting
  const changed = () => node.dispatchEvent(new Event('input', {bubbles: true}))
  const draw = () => {
    waiting = undefined
    const pick = name => (node.querySelector(`[name=${name}]:checked`) ?? node.querySelector(`[name=${name}]`)).value
    const now = Object.fromEntries([...KEYS, 'mark'].map(key => [key, key === 'seed' ? Number(pick(key)) : pick(key)]))
    const plain = now.scene === 'solid'
    shuffle.hidden = inks[1].hidden = inks[2].hidden = plain
    tint.hidden = now.glass !== 'color'
    ready.forEach((button, n) => button.setAttribute('aria-pressed', String(Object.entries(LOOKS[n][1]).every(([key, value]) =>
      now[key] === value || plain && /seed|color[23]/.test(key) || key === 'accent' && now.glass !== 'color'))))
    for (const [tile, part] of tiles) {
      const its = part(now)
      tile.firstElementChild.matches('canvas') && tile.lastElementChild.replaceChildren(mark(now.mark))
      paint(surface(tile, its), its)
    }
  }
  node.addEventListener('input', () => { waiting ??= requestAnimationFrame(draw) })
  draw()
  return node
}
