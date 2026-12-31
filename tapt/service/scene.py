"""A card's background and the glass on it, for Wallet pictures and the printed sign.

This is static/glass.js written again for the server, line for line where it can be, so a card looks the same on a
web page, in Wallet and on paper. Change both together.
"""
import numpy as np

SCENES = ("solid", "fade", "aurora", "silk", "halo")
EMPTY, CLEAR, FROST, COLOR = range(4)
LIGHT = -.55 / 1.0124, -.85 / 1.0124


def linear(color: str) -> np.ndarray:
    c = np.array([int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4).astype(np.float32)


def _lab(color: str) -> np.ndarray:
    r, g, b = linear(color)
    l, m, s = np.cbrt([.4122214708 * r + .5363325363 * g + .0514459929 * b, .2119034982 * r + .6806995451 * g + .1073969566 * b,
                       .0883024619 * r + .2817188376 * g + .6299787005 * b])
    return np.array([.2104542553 * l + .7936177850 * m - .0040720468 * s, 1.9779984951 * l - 2.4285922050 * m + .4505937099 * s,
                     .0259040371 * l + .7827717662 * m - .8086757660 * s], np.float32)


def _unlab(x, a, b) -> np.ndarray:
    l, m, s = x + .3963377774 * a + .2158037573 * b, x - .1055613458 * a - .0638541728 * b, x - .0894841775 * a - 1.2914855480 * b
    l, m, s = l * l * l, m * m * m, s * s * s
    return np.maximum(np.stack([4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s,
                                -.0041960863 * l - .7034186147 * m + 1.7076147010 * s], -1), 0)


def _encode(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0, 1)
    return np.where(c < .0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - .055)


def _bright(c: np.ndarray) -> np.ndarray:
    return c @ np.array([.2126, .7152, .0722], np.float32)


def _step(low, high, x):
    t = np.clip((x - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def _mix(a, b, t):
    return a + (b - a) * t


def between(a: str, b: str, white: bool) -> str:
    """Halfway between two colors, as text on a flat ground needs it."""
    if a == b:
        return a
    color = np.minimum(1, _unlab(*((_lab(a) + _lab(b)) / 2)))
    now = float(_bright(color))
    if white:
        color = color * min(1, .16 / now)
    elif now < .26:
        color = color + (1 - color) * (.26 - now) / (1 - now)
    return "#" + "".join(f"{int(part * 255 + .5):02x}" for part in _encode(color))


class Scene:
    """One card's surface, measured in the same units as the web card's CSS pixels."""

    def __init__(self, scene: str, seed: int, colors: tuple, white: bool, tint: str, width: float, height: float):
        self.kind, self.seed, self.white, self.tint = SCENES.index(scene), seed, white, linear(tint)
        self.colors = [_lab(c) for c in colors]
        self.width, self.height = width, height
        middle = (self.colors[1] + self.colors[2]) / 2
        self.lift = _mix(np.ones(3, np.float32), np.minimum(1, _unlab(.86, middle[1], middle[2])), .55)

    def _spot(self, n):
        return (n * .7549 + self.seed * .3819) % 1, (n * .5698 + self.seed * .6180) % 1

    def surface(self, x, y) -> np.ndarray:
        """The background's color, in linear light, at each point."""
        seed, high = self.seed, self.height / self.width
        qx, qy = x / self.width, y / self.width
        a, b, c = (color.reshape(3, *[1] * np.ndim(qx)) for color in self.colors)
        lab = np.broadcast_to(a, (3, *np.shape(qx))).copy()
        if self.kind == 0:
            glow = np.exp(-2.6 * ((qx - .86) ** 2 + (qy - .02) ** 2))
            lab[0] += .075 * glow - .05 * _step(.2, 1.2, qy + .35 * (1 - qx))
        elif self.kind == 1:
            turn = .785398 * (1 + seed % 8)
            wx, wy = np.cos(turn), np.sin(turn)
            t = np.clip(((qx - .5) * wx + (qy - .5 * high) * wy) / (abs(wx) + abs(wy) * high) + .5, 0, 1)
            lab = np.where(t < .5, _mix(a, b, _step(0, 1, t * 2)), _mix(b, c, _step(0, 1, t * 2 - 1)))
        elif self.kind == 2:
            wx = qx + .10 * np.sin(qy * 4.2 + seed * 1.7) + .05 * np.sin(qy * 8.3 + seed * 2.9)
            wy = qy + .10 * np.sin(qx * 4.2 + seed * 1.7 + 1.3) + .05 * np.sin(qx * 8.3 + seed * 2.9)
            (x1, y1), (x2, y2), (x3, y3) = map(self._spot, (1, 2, 3))
            lab = _mix(lab, b, 1 - _step(.02, .85, np.hypot(wx - .70 - .5 * x1, wy - .12 * high + .25 - .5 * y1)))
            lab = _mix(lab, c, .92 * (1 - _step(0, .62, np.hypot(wx - .78 - .4 * x3, wy - .85 * high + .2 - .4 * y3))))
            lab = _mix(lab, _mix(b, c, .35), .8 * (1 - _step(0, .55, np.hypot((wx - .05 - .6 * x2) * .75, (wy - .95 * high + .3 - .6 * y2) * 1.2))))
            lab[0] += .05 * np.sin(5 * (wx + wy) + seed)
        elif self.kind == 3:
            s = seed * 2.399
            line = qy - .5 * qx + .16 * np.sin(qx * 3.1 + s) + .05 * np.sin(qx * 7.3 - s * 1.7) + .5 + seed * .37 % 1
            n = np.floor(line * 2.7)
            f = line * 2.7 - n
            t = np.clip((line - .1) / (1.2 * high + .5), 0, 1)
            fold, soft = (1 - f) ** 2.4, _step(0, .03, f)
            lab = _mix(np.where(t < .5, _mix(a, b, t * 2), _mix(b, c, t * 2 - 1)), _mix(b, c, .5 + .5 * np.sin(n * 2.1 + seed)), .55 * fold * soft)
            lab[0] += .11 * fold * soft - .09 * _step(.45, 1, f) - .10 * (1 - soft)
        else:
            r = .86 * min(1, high * 1.1 + .22)
            d = np.hypot(qx - (1.02 if seed % 2 < 1 else .06), qy - high * (1.12 + .1 * np.sin(seed * 3))) - r
            lab = _mix(_mix(a, b, .55 * np.exp(-5.5 * np.maximum(d, 0))), _mix(b, _mix(a, b, .25), _step(0, .62, -d)), 1 - _step(-.006, .006, d))
            lab = _mix(lab, c, .95 * np.exp(-26 * abs(d)) * np.where(d < 0, 1, .55) + .32 * np.exp(-7 * abs(d)))
            lab[0] += .05 * np.exp(-60 * abs(d))
        color = _unlab(*lab)
        now = np.maximum(_bright(color), 1e-4)
        if self.white:
            goal = .172 - .082 * np.exp(-(now - .09) / .082)
            lean = .75 * (1 - goal / now) ** 2
            soft = _unlab(lab[0], _mix(lab[1], b[1], lean), _mix(lab[2], b[2], lean))
            soft *= (goal / np.maximum(_bright(soft), .001))[..., None]
            return np.where((now > .09)[..., None], soft, color)
        lift = np.where(now < .36, (.24 + .12 * np.exp((np.minimum(now, .36) - .36) / .12) - now) / (1 - np.minimum(now, .36)), 0)
        return _mix(color, 1., lift[..., None])

    def _edge(self, x, y, box, square):
        cx, cy, hw, hh, radius = box
        fx, fy = abs(x - cx) - hw + radius, abs(y - cy) - hh + radius
        gx, gy = np.maximum(fx, 0), np.maximum(fy, 0)
        corner = (gx ** 3.4 + gy ** 3.4) ** (1 / 3.4) if square else np.hypot(gx, gy)
        return corner + np.minimum(np.maximum(fx, fy), 0) - radius

    def lay(self, color, x, y, px, box, kind, square=False):
        """Set one piece of glass on the picture. `box` is its center, half its size, and its corner radius."""
        reach = min(box[2], box[3])
        white, empty = self.white, kind == EMPTY

        def around(room):
            top, bottom, left, right = (round(v / px) for v in (box[1] - box[3] - room, box[1] + box[3] + room, box[0] - box[2] - room, box[0] + box[2] + room))
            part = np.s_[max(0, top):max(0, bottom), max(0, left):max(0, right)]
            return part, color[part], x[part], y[part]

        if not empty:  # The shadow it drops.
            part, here, sx, sy = around(reach * 1.6)
            d = self._edge(sx, sy, box, square)
            under = self._edge(sx + LIGHT[0] * reach * .3, sy + LIGHT[1] * reach * .3, box, square)
            shade = .30 * np.exp(-np.maximum(under, 0) / (reach * .3)) * _step(-px, px, d) + .16 * np.exp(-np.maximum(d, 0) / 1.6)
            color[part] = here * (1 - shade * (1 if white else .62))[..., None]
        part, here, x, y = around(px * 2)
        d = self._edge(x, y, box, square)
        nx = self._edge(x + .5, y, box, square) - self._edge(x - .5, y, box, square)
        ny = self._edge(x, y + .5, box, square) - self._edge(x, y - .5, box, square)
        size = np.hypot(nx, ny) + 1e-5
        nx, ny = nx / size, ny / size
        deep = np.clip(-d / reach, 0, 1)
        bezel = np.minimum(1, deep / (.30 if empty else .62))
        bend = reach * (.28 if empty else .72) * (1 - bezel) ** 2
        through = np.stack([self.surface(x - nx * bend * far, y - ny * bend * far)[..., n] for n, far in enumerate((.90, 1, 1.12))], -1)
        if kind >= FROST:
            o = reach * .34
            through = (through + sum(self.surface(x - nx * bend + dx, y - ny * bend + dy) for dx, dy in ((o, 0), (-o, 0), (0, o), (0, -o)))) / 5
        facing = nx * LIGHT[0] + ny * LIGHT[1]
        if empty:
            body = through * .72 + self.lift * .022 if white else through * .91
        elif kind == CLEAR:
            body = _mix(through, self.lift, _mix(.08, .20 if white else .42, .5 + .5 * facing * (1 - deep))[..., None])
        elif kind == FROST:
            body = _mix(through, 1., (.80 + .10 * facing * (1 - deep))[..., None])
        else:
            body = _mix(through * .5 + self.tint * .5, self.tint, .90) * (1 + .30 * facing * (1 - deep))[..., None] + .02 * self.lift * (1 - deep)[..., None]
        strength = .30 if empty else 1
        near, away = np.maximum(facing, 0), np.maximum(-facing, 0)
        rim = 1 - _step(.25, 1.5, abs(-d - .8))
        hoop = _step(0, .10, deep) * (1 - _step(.10, .42, deep)) * (.6 if kind >= FROST else 1)
        body = body + (strength * (rim * (.10 + .95 * near ** 1.6 + .55 * away ** 2.4) + hoop * (.20 * near ** 3 + .16 * away ** 2)))[..., None]
        color[part] = _mix(here, body, (1 - _step(-px * .5, px * .5, d))[..., None])

    def ground(self, wide: int, into: str | None = None, ends: str = "both") -> tuple:
        """The bare background `wide` pixels across, with its points and pixel size. With `into`, its ends melt into that color,
        or all of it does."""
        px = self.width / wide
        tall = round(self.height / px)
        y, x = np.mgrid[0:tall, 0:wide].astype(np.float32)
        x, y = (x + .5) * px, (y + .5) * px
        color = self.surface(x, y)
        if into:
            near = np.ones_like(y) if ends == "all" else 1 - _step(0, self.height * .22, np.minimum(y, self.height - y) if ends == "both" else y)
            color = _mix(color, linear(into), near[..., None])
        return color, x, y, px

    def paint(self, ground: tuple, pieces: list = ()) -> np.ndarray:
        """The finished picture: each piece is its box, its kind of glass and whether it's square."""
        color, x, y, px = ground
        color = color.copy()
        for box, kind, square in pieces:
            self.lay(color, x, y, px, box, kind, square)
        return (_encode(color) * 255 + .5).astype(np.uint8)
