// Draws a card's surface: the shop's background, and real glass on it that bends what's behind.
// It is one shader, shared by every card on the page, so it looks the same in every browser. service/scene.py
// draws the same picture for Wallet and the printed sign. Change both together.

export const SCENES = {solid: 'Solid', fade: 'Fade', aurora: 'Aurora', silk: 'Silk', halo: 'Halo'}
export const GLASSES = {clear: 'Clear', frost: 'Frosted', color: 'Colored'}
const MOST = 26  // Pieces of glass on one card: twenty stamps, the badge, the reward and some to spare.

const VERTEX = 'attribute vec2 at; void main() { gl_Position = vec4(at, 0., 1.); }'
const FRAGMENT = `
precision highp float;
uniform vec2 size;          // The card, in CSS pixels.
uniform float ratio;        // Device pixels to a CSS pixel.
uniform vec3 colors[3];     // In OKLab, so blends stay rich.
uniform int scene;
uniform float seed;
uniform float ink;          // 1 for white text, 0 for black.
uniform vec2 light;         // Where the light comes from.
uniform int count;
uniform vec4 boxes[${MOST}];   // Center and half size.
uniform vec4 looks[${MOST}];   // Corner radius, kind (0 empty, 1 clear, 2 frosted, 3 colored), how far it has arrived, squareness.
uniform vec3 tint;          // Colored glass, in linear light.
uniform vec3 body_;         // The one flat color Wallet puts around the picture.
uniform int melt;           // 1 to fade the top and bottom into that color, 2 for nothing but that color.

vec3 linear(vec3 lab) {
  float l = lab.x + .3963377774 * lab.y + .2158037573 * lab.z, m = lab.x - .1055613458 * lab.y - .0638541728 * lab.z, s = lab.x - .0894841775 * lab.y - 1.2914855480 * lab.z;
  l = l * l * l; m = m * m * m; s = s * s * s;
  return max(vec3(4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s, -.0041960863 * l - .7034186147 * m + 1.7076147010 * s), 0.);
}
vec3 encode(vec3 c) { c = clamp(c, 0., 1.); return mix(12.92 * c, 1.055 * pow(c, vec3(1. / 2.4)) - .055, step(.0031308, c)); }
float bright(vec3 c) { return dot(c, vec3(.2126, .7152, .0722)); }
vec2 spot(float n) { return fract(vec2(n * .7549 + seed * .3819, n * .5698 + seed * .6180)); }

vec3 surface(vec2 p) {
  float h = size.y / size.x;
  vec2 q = p / size.x;
  vec3 a = colors[0], b = colors[1], c = colors[2], lab = a;
  if (scene == 0) {
    float glow = exp(-2.6 * dot(q - vec2(.86, .02), q - vec2(.86, .02)));
    lab = a + vec3(.075 * glow - .05 * smoothstep(.2, 1.2, q.y + .35 * (1. - q.x)), 0., 0.);
  } else if (scene == 1) {
    float turn = .785398 * (1. + mod(seed, 8.));
    vec2 way = vec2(cos(turn), sin(turn));
    float reach = abs(way.x) + abs(way.y) * h, t = clamp(dot(q - vec2(.5, .5 * h), way) / reach + .5, 0., 1.);
    lab = t < .5 ? mix(a, b, smoothstep(0., 1., t * 2.)) : mix(b, c, smoothstep(0., 1., t * 2. - 1.));
  } else if (scene == 2) {
    vec2 w = q + .10 * sin(q.yx * 4.2 + seed * 1.7 + vec2(0., 1.3)) + .05 * sin(q.yx * 8.3 + seed * 2.9);
    vec2 one = vec2(.95, .12 * h) + .5 * (spot(1.) - .5), two = vec2(.35, .95 * h) + .6 * (spot(2.) - .5), three = vec2(.98, .85 * h) + .4 * (spot(3.) - .5);
    lab = mix(lab, b, 1. - smoothstep(.02, .85, length(w - one)));
    lab = mix(lab, c, .92 * (1. - smoothstep(.0, .62, length(w - three))));
    lab = mix(lab, mix(b, c, .35), .8 * (1. - smoothstep(.0, .55, length((w - two) * vec2(.75, 1.2)))));
    lab.x += .05 * sin(5. * (w.x + w.y) + seed);
  } else if (scene == 3) {
    float s = seed * 2.399;
    float line = q.y - .5 * q.x + .16 * sin(q.x * 3.1 + s) + .05 * sin(q.x * 7.3 - s * 1.7) + .5 + fract(seed * .37);
    float k = line * 2.7, n = floor(k), f = k - n;
    float t = clamp((line - .1) / (1.2 * h + .5), 0., 1.);
    vec3 low = t < .5 ? mix(a, b, t * 2.) : mix(b, c, t * 2. - 1.);
    float fold = pow(1. - f, 2.4), soft = smoothstep(0., .03, f);
    lab = mix(low, mix(b, c, .5 + .5 * sin(n * 2.1 + seed)), .55 * fold * soft);
    lab.x += .11 * fold * soft - .09 * smoothstep(.45, 1., f);
    lab.x -= .10 * (1. - soft);
  } else {
    vec2 at = vec2(mod(seed, 2.) < 1. ? 1.02 : .06, h * (1.12 + .1 * sin(seed * 3.)));
    float r = .86 * min(1., h * 1.1 + .22), d = length(q - at) - r;
    float inside = smoothstep(.006, -.006, d);
    vec3 orb = mix(b, mix(a, b, .25), smoothstep(0., .62, -d));
    lab = mix(mix(a, b, .55 * exp(-5.5 * max(d, 0.))), orb, inside);
    lab = mix(lab, c, .95 * exp(-26. * abs(d)) * (d < 0. ? 1. : .55) + .32 * exp(-7. * abs(d)));
    lab.x += .05 * exp(-60. * abs(d));
  }
  vec3 color = linear(lab);
  // Text has to read anywhere on the card, whatever colors the shop picks, so brightness eases off toward a limit.
  float now = bright(color);
  if (ink > .5 && now > .09) {
    float goal = .172 - .082 * exp(-(now - .09) / .082), over = 1. - goal / now;
    color = linear(vec3(lab.x, mix(lab.yz, b.yz, .75 * over * over)));  // Lean toward the middle color, or orange turns to mud.
    color *= goal / max(bright(color), .001);
  } else if (ink < .5 && now < .36) color = mix(color, vec3(1.), (.24 + .12 * exp((now - .36) / .12) - now) / (1. - now));
  return color;
}

float edge(vec2 p, vec4 box, vec4 look) {
  vec2 far = abs(p - box.xy) - box.zw + look.x;
  vec2 q = max(far, 0.);
  float corner = look.w > .5 ? pow(pow(q.x, 3.4) + pow(q.y, 3.4), 1. / 3.4) : length(q);
  return corner + min(max(far.x, far.y), 0.) - look.x;
}

void main() {
  vec2 p = vec2(gl_FragCoord.x, size.y * ratio - gl_FragCoord.y) / ratio;
  vec3 color = surface(p);
  if (melt > 0) color = mix(color, body_, melt > 1 ? 1. : 1. - smoothstep(0., size.y * .22, min(p.y, size.y - p.y)));
  float px = 1. / ratio;
  vec2 toward = normalize(light);
  vec3 lift = mix(vec3(1.), min(vec3(1.), linear(vec3(.86, mix(colors[1].yz, colors[2].yz, .5)))), .55);  // What clear glass picks up from the card.
  for (int i = 0; i < ${MOST}; i++) {
    if (i >= count) break;
    vec4 box = boxes[i], look = looks[i];
    float reach = min(box.z, box.w), d = edge(p, box, look), here = look.z;
    if (d > reach * 1.6) continue;
    float solid = look.y < .5 ? 0. : here;
    // The shadow it drops, and the light it gathers under its far side.
    if (d > -px) {
      float under = edge(p + toward * reach * .30, box, look);
      float shade = .30 * solid * exp(-max(under, 0.) / (reach * .30)) * smoothstep(-px, px, d) + .16 * solid * exp(-max(d, 0.) / 1.6);
      color *= 1. - shade * (ink > .5 ? 1. : .62);
    }
    if (d < px) {
      vec2 n = normalize(vec2(edge(p + vec2(.5, 0.), box, look) - edge(p - vec2(.5, 0.), box, look), edge(p + vec2(0., .5), box, look) - edge(p - vec2(0., .5), box, look)) + 1e-5);
      float deep = clamp(-d / reach, 0., 1.), bezel = min(1., deep / (look.y < .5 ? .30 : .62));
      float slope = (1. - bezel) * (1. - bezel);
      float bend = reach * (look.y < .5 ? .28 : mix(.3, .72, solid)) * slope;
      vec2 way = -n * bend;
      vec3 through = vec3(surface(p + way * .90).r, surface(p + way).g, surface(p + way * 1.12).b);  // Colors part a little at the rim.
      if (look.y > 1.5) {
        float o = reach * .34;
        through = (through + surface(p + way + vec2(o, 0.)) + surface(p + way - vec2(o, 0.)) + surface(p + way + vec2(0., o)) + surface(p + way - vec2(0., o))) / 5.;
      }
      float facing = dot(n, toward);
      vec3 body;
      if (look.y < .5) body = ink > .5 ? through * .72 + lift * .022 : through * .91;
      else if (look.y < 1.5) body = mix(through, lift, mix(.08, ink > .5 ? .20 : .42, .5 + .5 * facing * (1. - deep)));
      else if (look.y < 2.5) body = mix(through, vec3(1.), .80 + .10 * facing * (1. - deep));
      else body = mix(through * .5 + tint * .5, tint, .90) * (1. + .30 * facing * (1. - deep)) + .02 * lift * (1. - deep);
      body = mix(ink > .5 ? through * .72 + lift * .022 : through * .91, body, look.y < .5 ? 1. : solid);
      float strength = look.y < .5 ? .30 : mix(.3, 1., solid);
      // Light catches the near edge, and comes out again on the far one.
      float rim = smoothstep(1.5, .25, abs(-d - .8));
      body += strength * rim * (.10 + .95 * pow(max(facing, 0.), 1.6) + .55 * pow(max(-facing, 0.), 2.4));
      float hoop = smoothstep(.0, .10, deep) * smoothstep(.42, .10, deep);
      body += strength * hoop * (.20 * pow(max(facing, 0.), 3.) + .16 * pow(max(-facing, 0.), 2.)) * (look.y > 1.5 ? .6 : 1.);
      color = mix(color, body, smoothstep(px * .5, -px * .5, d));
    }
  }
  float grain = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - .5;
  gl_FragColor = vec4(encode(color) + grain / 160., 1.);
}`

// --- colors ---------------------------------------------------------------------

const channel = c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4
export const linear = hex => [1, 3, 5].map(at => channel(parseInt(hex.slice(at, at + 2), 16) / 255))
function lab(hex) {
  const [r, g, b] = linear(hex)
  const [l, m, s] = [.4122214708 * r + .5363325363 * g + .0514459929 * b, .2119034982 * r + .6806995451 * g + .1073969566 * b, .0883024619 * r + .2817188376 * g + .6299787005 * b].map(Math.cbrt)
  return [.2104542553 * l + .7936177850 * m - .0040720468 * s, 1.9779984951 * l - 2.4285922050 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .8086757660 * s]
}

export const luminance = color => linear(color).reduce((sum, part, n) => sum + part * [.2126, .7152, .0722][n], 0)
export function contrast(a, b) {
  const [dark, light] = [luminance(a), luminance(b)].sort((x, y) => x - y)
  return (light + .05) / (dark + .05)
}
/** White wherever it reads well, otherwise black. One of them always reaches 4.5:1. */
export const textOn = color => contrast('#ffffff', color) >= 4.5 ? '#ffffff' : '#000000'

const solid = matchMedia('(prefers-reduced-transparency: reduce)').matches
const glassOf = shop => solid && shop.glass === 'clear' ? 'frost' : shop.glass ?? 'color'
const colorsOf = shop => (shop.scene ?? 'solid') === 'solid' ? [shop.color, shop.color, shop.color] : [shop.color, shop.color2, shop.color3]

/** The flat color of a Wallet pass: halfway between the first two colors, kept clear of its text. body() in service/sign.py does the same. */
export function bodyOf(shop) {
  const [a, b] = colorsOf(shop).map(lab), [x, y, z] = a.map((part, n) => (part + b[n]) / 2)
  const [l, m, s] = [x + .3963377774 * y + .2158037573 * z, x - .1055613458 * y - .0638541728 * z, x - .0894841775 * y - 1.2914855480 * z].map(part => part ** 3)
  let color = [4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s, -.0041960863 * l - .7034186147 * m + 1.7076147010 * s].map(part => Math.min(1, Math.max(0, part)))
  if (colorsOf(shop)[0] === colorsOf(shop)[1]) return shop.color
  const now = color[0] * .2126 + color[1] * .7152 + color[2] * .0722
  if (textOn(shop.color) === '#ffffff') color = color.map(part => part * Math.min(1, .16 / now))
  else if (now < .26) color = color.map(part => part + (1 - part) * (.26 - now) / (1 - now))
  return '#' + color.map(part => Math.round(255 * (part <= .0031308 ? 12.92 * part : 1.055 * part ** (1 / 2.4) - .055)).toString(16).padStart(2, '0')).join('')
}

/** What the glass looks like without the drawing, and the color of a shape on it. glyph() in service/art.py does the same. */
export function discOf(shop) {
  const glass = glassOf(shop), ink = textOn(shop.color)
  if (glass === 'clear') return [ink === '#ffffff' ? '#ffffff38' : '#ffffff73', ink]
  const ground = glass === 'color' ? shop.accent : '#dcdcdc'
  return [glass === 'color' ? shop.accent : '#f0f0f0', colorsOf(shop).find(color => contrast(color, ground) >= 4.5) ?? textOn(ground)]
}

// --- drawing --------------------------------------------------------------------

let engine
function start() {
  const canvas = document.createElement('canvas'), gl = canvas.getContext('webgl', {alpha: false, antialias: false, preserveDrawingBuffer: false})
  // Without a graphics chip one card holds the page up for over a second, so those devices keep the plain card.
  const chip = gl?.getExtension('WEBGL_debug_renderer_info')
  if (!gl || chip && /swiftshader|llvmpipe|softpipe|basic render/i.test(gl.getParameter(chip.UNMASKED_RENDERER_WEBGL))) return null
  const program = gl.createProgram()
  for (const [type, text] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
    const shader = gl.createShader(type)
    gl.shaderSource(shader, text)
    gl.compileShader(shader)
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      console.warn(gl.getShaderInfoLog(shader))
      return null
    }
    gl.attachShader(program, shader)
  }
  gl.linkProgram(program)
  gl.useProgram(program)
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
  gl.enableVertexAttribArray(gl.getAttribLocation(program, 'at'))
  gl.vertexAttribPointer(gl.getAttribLocation(program, 'at'), 2, gl.FLOAT, false, 0, 0)
  const names = {}
  const at = name => names[name] ??= gl.getUniformLocation(program, name)
  canvas.addEventListener('webglcontextlost', () => { engine = undefined })
  return {canvas, gl, at}
}

/** Draw onto a canvas. Each piece of glass is {x, y, w, h, radius, kind, here, square}, in CSS pixels. False means this device can't. */
export function draw(target, {width, height, colors, scene, seed, white, tint, body = colors[0], melt = 0, pieces = [], light = [-.55, -.85]}) {
  if (engine === undefined) engine = start()
  if (!engine) return false
  const {canvas, gl, at} = engine, ratio = Math.min(3, Math.max(2, devicePixelRatio || 1))
  const [w, h] = [Math.round(width * ratio), Math.round(height * ratio)]
  if (canvas.width < w) canvas.width = w
  if (canvas.height < h) canvas.height = h
  gl.viewport(0, 0, w, h)
  gl.uniform2f(at('size'), width, height)
  gl.uniform1f(at('ratio'), ratio)
  gl.uniform3fv(at('colors'), colors.flatMap(lab))
  gl.uniform1i(at('scene'), Math.max(0, Object.keys(SCENES).indexOf(scene)))
  gl.uniform1f(at('seed'), seed)
  gl.uniform1f(at('ink'), white ? 1 : 0)
  gl.uniform2f(at('light'), ...light)
  gl.uniform3fv(at('tint'), linear(tint))
  gl.uniform3fv(at('body_'), linear(body))
  gl.uniform1i(at('melt'), melt)
  const some = pieces.slice(0, MOST)
  gl.uniform1i(at('count'), some.length)
  if (some.length) {
    gl.uniform4fv(at('boxes'), some.flatMap(p => [p.x + p.w / 2, p.y + p.h / 2, p.w / 2, p.h / 2]))
    gl.uniform4fv(at('looks'), some.flatMap(p => [Math.min(p.radius, p.w / 2, p.h / 2), p.kind, p.here ?? 1, p.square ? 1 : 0]))
  }
  gl.drawArrays(gl.TRIANGLES, 0, 3)
  if (target.width !== w || target.height !== h) Object.assign(target, {width: w, height: h})
  target.getContext('2d').drawImage(canvas, 0, canvas.height - h, w, h, 0, 0, w, h)
  return true
}

// --- on the page ----------------------------------------------------------------

const held = new WeakMap()
const WAIT = 220, LAND = 520  // When a new stamp starts to land, and how long it takes, in milliseconds.
const still = matchMedia('(prefers-reduced-motion: reduce)')

/** Put a shop's background on `node`, with glass under every .coin and .ready inside it. Call again when the shop's look changes. */
export function surface(node, shop, melt = 0) {
  let its = held.get(node)
  if (!its) {
    its = {canvas: document.createElement('canvas')}
    its.canvas.setAttribute('aria-hidden', 'true')
    node.classList.add('scene-on')
    node.prepend(its.canvas)
    held.set(node, its)
    new ResizeObserver(() => redraw(node)).observe(node)
  }
  Object.assign(its, {shop, melt})
  if (node.isConnected) redraw(node)
  return node
}

/** Move the light, as if the card were being turned in the hand. */
export function relight(node, x = 0, y = 0) {
  const its = held.get(node)
  if (!its) return
  its.light = [-.55 + 1.5 * x, -.85 + .9 * y]
  its.frame ??= requestAnimationFrame(() => redraw(node))
}

function redraw(node) {
  const its = held.get(node), {shop} = its, width = node.offsetWidth, height = node.offsetHeight
  cancelAnimationFrame(its.frame)
  its.frame = undefined
  if (!width || !height) return
  const kind = {clear: 1, frost: 2, color: 3}[glassOf(shop)], square = shop.shape === 'square', now = performance.now()
  its.since ??= now
  const past = still.matches ? 1 : Math.min(1, Math.max(0, (now - its.since - WAIT) / LAND)), ease = 1 - (1 - past) ** 3
  let landing = false
  const pieces = [...node.querySelectorAll('.coin, .ready')].map(part => {
    let x = 0, y = 0
    for (let at = part; at && at !== node; at = at.offsetParent) [x, y] = [x + at.offsetLeft, y + at.offsetTop]
    let w = part.offsetWidth, h = part.offsetHeight, here = 1
    const on = part.matches('.on, .ready'), coin = part.matches('.coin')
    if (on && part.matches('.fresh')) {
      landing ||= past < 1
      here = Math.min(1, ease * 1.6)
      const grow = (1 - ease) * .55  // It drops onto the card from above.
      ;[x, y, w, h] = [x - w * grow / 2, y - h * grow / 2, w * (1 + grow), h * (1 + grow)]
    }
    return {x, y, w, h, radius: coin && square ? w * .32 : 999, kind: on ? kind : 0, here, square: coin && square}
  })
  const drawn = draw(its.canvas, {width, height, colors: colorsOf(shop), scene: shop.scene ?? 'solid', seed: shop.seed ?? 0, white: textOn(shop.color) === '#ffffff',
    tint: shop.accent, body: bodyOf(shop), melt: its.melt, light: its.light, pieces})
  node.classList.toggle('drawn', drawn)
  if (landing) its.frame = requestAnimationFrame(() => redraw(node))
}
