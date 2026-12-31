// The colors a card is drawn in, always readable whatever a shop picks. service/look.py works them out the same way.
const rgb = color => [1, 3, 5].map(at => parseInt(color.slice(at, at + 2), 16))

/** `share` of the way from one color to the other. */
export const mix = (a, b, share) => {
  const to = rgb(b)
  return '#' + rgb(a).map((part, n) => Math.floor(part + (to[n] - part) * share + .5).toString(16).padStart(2, '0')).join('')
}
const luminance = color => rgb(color).map(part => part / 255).map(part => part <= .04045 ? part / 12.92 : ((part + .055) / 1.055) ** 2.4)
  .reduce((sum, part, n) => sum + part * [.2126, .7152, .0722][n], 0)
export function contrast(a, b) {
  const [dark, light] = [luminance(a), luminance(b)].sort((x, y) => x - y)
  return (light + .05) / (dark + .05)
}
/** White wherever it reads well, otherwise black. One of them always reaches 4.5:1. */
export const textOn = color => contrast('#ffffff', color) >= 4.5 ? '#ffffff' : '#000000'

/** Background, where its gradient ends, words, smaller words, anything earned, and the shop's name. */
export function shades({color: ground, color2, fill, accent}) {
  let ink = textOn(ground), end = ground
  const least = (color, far) => Math.min(...Array.from({length: 9}, (_, n) => contrast(color, mix(ground, far, n / 8))))
  // Stop short of the second color if words would get lost on the way.
  if (fill === 'gradient') end = Array.from({length: 11}, (_, n) => mix(ground, color2, (10 - n) / 10)).find(far => least(ink, far) >= 4.5)
  // On a light card a dark stamp color suits the words too.
  if (ink === '#000000') ink = least(accent, end) >= 7 ? accent : least('#1d1d1f', end) >= 4.5 ? '#1d1d1f' : ink
  const soft = mix(ground, ink, .8)
  const clear = least(accent, end)
  return {ground, end, ink, soft: least(soft, end) >= 4.5 ? soft : ink, stamp: clear >= 3 ? accent : ink, name: clear >= 4.5 ? accent : ink}
}
