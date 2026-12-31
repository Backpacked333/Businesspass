"""Draws every stamp shape and interface icon, and writes static/marks.js and static/icons.js.

    pip install shapely
    python tools/draw.py

The house style is restraint: one tone, precise curves and only the details that make a thing recognizable.
Stamp shapes are solid, with fine, even gaps between parts. Interface icons are single-weight lines.
Everything sits in a 256 box, counting down from the top.
"""
import json
import math
import re
import sys
from pathlib import Path

from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
GAP = 8  # Between parts.
FINE = 48  # Points in a quarter turn, before curves are fitted.


# --- parts -----------------------------------------------------------------------

def grow(shape, by):
    return shape.buffer(by, quad_segs=FINE)


def soften(shape, r=8, inside=None):
    """Round the outer corners by r and the inner ones by `inside`."""
    inside = r if inside is None else inside
    return grow(grow(grow(grow(shape, -r), r), inside), -inside)


def dot(x, y, r):
    return Point(x, y).buffer(r, quad_segs=FINE)


def oval(x, y, rx, ry, turn=0):
    return affinity.rotate(affinity.scale(dot(x, y, 100), rx / 100, ry / 100), turn, origin=(x, y))


def block(x0, y0, x1, y1, r=10):
    return grow(box(x0 + r, y0 + r, x1 - r, y1 - r), r) if r else box(x0, y0, x1, y1)


def line(*points, w=18):
    return grow(LineString(points), w / 2)


def _curve(text):
    """Sample a path of absolute M, L, C, Q and Z."""
    points, at = [], (0, 0)
    for command, numbers in re.findall(r"([MLCQZ])([^MLCQZ]*)", text):
        values = [float(v) for v in re.findall(r"-?[\d.]+", numbers)]
        pairs = list(zip(values[::2], values[1::2]))
        size = {"M": 1, "L": 1, "C": 3, "Q": 2, "Z": 1}[command]
        for n in range(0, len(pairs), size):
            part = [at, *pairs[n:n + size]]
            steps = 1 if size == 1 else 60
            for step in range(1, steps + 1):
                t, level = step / steps, part
                while len(level) > 1:
                    level = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1]) for a, b in zip(level, level[1:])]
                points.append(level[0] if size > 1 else part[-1])
            at = part[-1]
    return points


def fill(text, r=0):
    shape = Polygon(_curve(text)).buffer(0)
    return soften(shape, r) if r else shape


def stroke(text, w=18):
    return grow(LineString(_curve(text)), w / 2)


def arc(x, y, r, start, end, w=18):
    turns = [math.radians(start + (end - start) * n / 90) for n in range(91)]
    return grow(LineString([(x + r * math.cos(a), y + r * math.sin(a)) for a in turns]), w / 2)


def turn(shape, by, at=(128, 128)):
    return affinity.rotate(shape, by, origin=at)


def flip(shape):
    return affinity.scale(shape, -1, 1, origin=(128, 128))


def both(shape):
    return shape | flip(shape)


def join(*shapes):
    return unary_union(shapes)


def cut(shape, *others, gap=GAP):
    """Take the others out, leaving an even gap around them."""
    return shape - grow(join(*others), gap) if gap else shape - join(*others)


# --- the stamp shapes ----------------------------------------------------------------

THIN = 13  # Handles, stems and rims.


def rim(shape, w=THIN):
    """Only the edge of a shape."""
    return shape - grow(shape, -w)


def star():
    tips = [(128 + r * math.sin(math.pi * n / 5), 138 - r * math.cos(math.pi * n / 5)) for n in range(10) for r in [124 if n % 2 == 0 else 62]]
    return soften(Polygon(tips), 11, 5)


def heart():
    half = "C92 200 18 154 18 94 C18 58 46 32 80 32 C102 32 119 43 128 60"
    return soften(both(fill(f"M128 226 {half} Z")), 4, 3)


def coffee():
    cup = soften(fill("M36 78 L184 78 C184 138 164 182 110 182 C56 182 36 138 36 78 Z"), 8)
    handle = rim(oval(186, 114, 36, 33)) - fill("M0 0 L176 0 L176 100 L160 160 L0 200 Z")
    saucer = soften(fill("M20 196 L200 196 C196 214 180 222 156 222 L64 222 C40 222 24 214 20 196 Z"), 6)
    steam = join(*[stroke(f"M{x} 62 C{x - 13} 50 {x + 13} 38 {x} 24", 10) for x in (88, 132)])
    return join(cup, handle, saucer, steam)


def bean():
    whole = oval(128, 128, 74, 106, 38)
    seam = turn(stroke("M128 8 C84 80 172 162 128 248", GAP), 38)
    return join(*[soften(part, 4) for part in (whole - seam).geoms])


def bread():
    loaf = soften(fill("M16 146 C16 90 66 58 128 58 C190 58 240 90 240 146 C240 184 214 198 184 198 L72 198 C42 198 16 184 16 146 Z"), 10)
    return loaf - join(*[oval(x, y, 6, 30, 24) for x, y in ((76, 118), (128, 110), (180, 118))])


def cookie():
    whole = soften(dot(126, 130, 106) - join(dot(214, 52, 42), dot(246, 112, 28)), 5)
    return whole - join(dot(88, 98, 13), dot(140, 90, 9), dot(100, 160, 11), dot(152, 146, 14), dot(150, 196, 9))


def cake():
    cake = block(32, 100, 224, 222, 26)
    icing = soften(join(box(0, 0, 256, 130), *[line((x, 120), (x, y), w=34) for x, y in ((48, 146), (88, 134), (128, 150), (168, 134), (208, 146))]), 8, 8)
    flame = fill("M128 16 C139 30 143 39 143 46 C143 56 136 62 128 62 C120 62 113 56 113 46 C113 39 117 30 128 16 Z", 2)
    return join(cake & icing, soften(cake - grow(icing, GAP), 3), line((128, 76), (128, 104), w=THIN), flame)


def ice_cream():
    scoop = soften(join(dot(128, 78, 62), *[dot(x, 122, r) for x, r in ((66, 21), (107, 25), (149, 25), (190, 21))]), 6, 8)
    cone = soften(Polygon([(62, 128), (194, 128), (128, 262)]), 9)
    lines = join(*[line(a, b, w=6) for a, b in (((92, 120), (164, 236)), ((136, 120), (186, 200)), ((164, 120), (92, 236)), ((120, 120), (70, 200)))])
    return join(scoop, cut(cone, scoop) - lines)


def pizza():
    crust = arc(128, 330, 272, 249, 291, 30)
    body = cut(soften(Polygon([(44, 88), (90, 76), (128, 73), (166, 76), (212, 88), (128, 262)]), 8), crust, gap=GAP - 1)
    return join(crust, soften(body, 3) - join(dot(104, 118, 13), dot(150, 124, 13), dot(126, 168, 12)))


def burger():
    top = soften(fill("M26 106 C26 58 70 32 128 32 C186 32 230 58 230 106 Z"), 11)
    lettuce = stroke("M28 126 C44 126 46 138 62 138 C78 138 80 126 96 126 C112 126 114 138 130 138 C146 138 148 126 164 126 C180 126 182 138 198 138 C214 138 214 126 228 126", 12)
    bottom = soften(fill("M30 188 L226 188 C226 212 208 224 184 224 L72 224 C48 224 30 212 30 188 Z"), 9)
    return join(top, lettuce, line((36, 165), (220, 165), w=26), bottom)


def bowl():
    dish = soften(fill("M18 126 L238 126 C236 172 208 204 172 214 C170 224 166 226 158 226 L98 226 C90 226 86 224 84 214 C48 204 20 172 18 126 Z"), 7)
    rice = soften(fill("M36 118 C40 88 62 84 74 74 C92 58 120 58 136 74 C148 86 164 90 168 118 Z"), 6)
    sticks = join(line((172, 120), (204, 22), w=10), line((194, 120), (232, 32), w=10)) - box(0, 118, 256, 256)
    return join(dish, rice, sticks)


def beer():
    foam = join(dot(66, 66, 30), dot(106, 50, 34), dot(148, 60, 30), block(40, 60, 176, 98, 18), line((74, 90), (74, 118), w=26))
    foam = soften(foam, 3, 6)
    glass = soften(Polygon([(44, 60), (172, 60), (168, 232), (48, 232)]), 18)
    handle = rim(block(130, 104, 226, 200, 36)) - box(0, 0, 170, 256)
    slots = join(*[line((x, 142), (x, 200), w=10) for x in (90, 128)])
    return join(foam, soften(cut(glass, foam) - box(0, 0, 256, 60), 4, 1) - slots, handle)


def wine():
    glass = soften(fill("M74 20 L182 20 C192 70 198 96 188 116 C176 142 152 154 128 154 C104 154 80 142 68 116 C58 96 64 70 74 20 Z"), 9)
    level = glass & box(0, 84, 256, 256)
    return join(rim(glass, 13), level, line((128, 146), (128, 226), w=THIN), line((84, 229), (172, 229), w=THIN))


def scissors():
    blade = soften(fill("M112 152 L172 22 C188 24 196 38 190 54 L142 166 Z"), 5)
    ring = oval(80, 194, 40, 36, -30)
    front = join(blade, line((98, 170), (126, 150), w=20) - ring, rim(ring))
    front = join(front, line((100, 178), (128, 150), w=17) - grow(ring, -THIN))
    return both(front) - dot(128, 148, 7)


def dryer():
    body = soften(fill("M94 24 C136 24 160 52 212 54 L212 130 C160 132 136 160 94 160 C56 160 26 130 26 92 C26 54 56 24 94 24 Z"), 7)
    handle = soften(fill("M78 150 L128 140 C126 172 120 204 112 226 C108 238 100 240 90 238 C76 236 72 230 74 216 Z"), 8)
    return join(body - rim(dot(94, 92, 34), GAP), soften(cut(handle, body), 4), line((232, 60), (232, 124), w=THIN))


def drop():
    whole = soften(fill("M128 14 C170 68 212 112 212 158 C212 206 174 240 128 240 C82 240 44 206 44 158 C44 112 86 68 128 14 Z"), 6)
    return whole - arc(128, 156, 56, 98, 168, 11)


def sun():
    return unary_union([dot(128, 128, 46), *(turn(line((128, 56), (128, 30), w=19), by) for by in range(0, 360, 45))])


def petal(long, wide, by, x=128, y=206):
    return turn(fill(f"M{x} {y - long} C{x + wide} {y - long * .6} {x + wide * .92} {y - long * .18} {x} {y} C{x - wide * .92} {y - long * .18} {x - wide} {y - long * .6} {x} {y - long} Z", 5), by, (x, y))


def lotus():
    middle, near, far = petal(168, 62, 0), both(petal(152, 58, -36)), both(petal(130, 48, -68))
    return join(middle, soften(cut(near, middle), 4), soften(cut(far, near, middle), 4))


def flower():
    return join(*[turn(oval(128, 58, 35, 44), n * 60) for n in range(6)], dot(128, 128, 50)) - rim(dot(128, 128, 36), GAP)


def leaf():
    whole = soften(fill("M228 24 C238 128 206 216 112 216 C50 216 24 166 38 118 C58 52 134 36 228 24 Z"), 8)
    vein = stroke("M66 194 C92 152 126 116 176 78", GAP)
    side = join(stroke("M104 146 C104 130 102 114 98 100", 7), stroke("M118 132 C136 134 156 134 174 130", 7))
    return join(whole - vein - side, stroke("M28 238 C38 222 50 208 66 194", THIN) - whole)


def barbell():
    return both(join(block(62, 50, 98, 206, 14), block(26, 78, 53, 178, 11), line((90, 128), (128, 128), w=22)))


def sneaker():
    upper = fill("M24 84 C24 70 36 66 46 74 C62 86 80 82 92 62 C98 52 110 52 116 62 C134 92 158 112 198 120 C226 126 238 140 238 168 L20 168 C18 140 20 110 24 84 Z", 7)
    sole = soften(fill("M18 176 L240 176 C240 200 228 210 206 210 L50 210 C28 210 18 200 18 176 Z"), 7)
    laces = join(*[line((x, y), (x - 17, y + 14), w=GAP) for x, y in ((128, 82), (146, 99), (166, 113))])
    heel = stroke("M18 128 C44 126 62 142 66 172", GAP)
    return join(upper - laces - heel, sole)


def bicycle():
    wheels = both(join(rim(dot(62, 164, 50), 11), dot(62, 164, 9)))
    return join(wheels, *[line(*points, w=11) for points in (((62, 164), (102, 98), (166, 98), (122, 164), (62, 164)), ((93, 74), (122, 164)),
                                                              ((153, 58), (194, 164)), ((153, 58), (178, 58)), ((76, 72), (110, 72)))])


def car():
    body = join(block(18, 102, 238, 188, 32), soften(Polygon([(44, 130), (72, 38), (184, 38), (212, 130)]), 22))
    glass = soften(Polygon([(74, 98), (88, 55), (168, 55), (182, 98)]), 9)
    tires = both(soften(block(36, 150, 74, 222, 12), 1)) - grow(body, GAP)
    lamps = both(oval(58, 140, 17, 12))
    return join(body - glass - lamps - line((104, 150), (152, 150), w=GAP), soften(tires, 3))


def paw():
    pad = soften(fill("M128 122 C160 122 176 146 194 170 C212 196 194 226 164 222 C146 219 140 214 128 214 C116 214 110 219 92 222 C62 226 44 196 62 170 C80 146 96 122 128 122 Z"), 8)
    return join(pad, both(join(oval(96, 66, 24, 33, -8), oval(42, 118, 21, 30, -24))))


def tooth():
    return soften(fill("M128 50 C104 34 72 28 48 50 C22 76 32 118 46 148 C56 174 54 236 82 238 C108 240 102 178 128 178 C154 178 148 240 174 238 C202 236 200 174 210 148 C224 118 234 76 208 50 C184 28 152 34 128 50 Z"), 7)


def book():
    page = soften(fill("M124 62 C98 42 62 38 20 42 L20 186 C62 182 98 188 124 210 Z"), 7, 3)
    cover = stroke("M22 206 C62 200 96 206 128 230", 11)
    return both(join(page, cover))


def bag():
    body = soften(Polygon([(40, 88), (216, 88), (228, 234), (28, 234)]), 18)
    return join(body, rim(join(dot(128, 78, 48), box(80, 78, 176, 110))) - box(0, 96, 256, 256)) - both(dot(92, 122, 7))


def crown():
    top = soften(Polygon([(28, 88), (82, 126), (128, 50), (174, 126), (228, 88), (208, 180), (48, 180)]), 8, 5)
    gem = soften(Polygon([(128, 122), (142, 142), (128, 162), (114, 142)]), 3)
    return join(top - gem, both(dot(26, 74, 13)), dot(128, 38, 13), block(48, 180 + GAP, 208, 218, 9))


def gift():
    lid, body = block(20, 82, 236, 130, 14), block(36, 100, 220, 234, 20) - box(0, 0, 256, 130 + GAP)
    bow = both(rim(oval(88, 54, 45, 29, 24), THIN)) - box(0, 82, 256, 256)
    halves = (lid | body) - box(128 - GAP / 2, 0, 128 + GAP / 2, 256)
    return join(*[soften(part, 4) for part in halves.geoms], bow)


MARKS = {
    "star": ("Star", star), "heart": ("Heart", heart), "coffee": ("Coffee", coffee), "coffee-bean": ("Coffee bean", bean), "bread": ("Bread", bread),
    "cookie": ("Cookie", cookie), "cake": ("Cake", cake), "ice-cream": ("Ice cream", ice_cream), "pizza": ("Pizza", pizza), "hamburger": ("Burger", burger),
    "bowl-food": ("Bowl", bowl), "beer-stein": ("Beer", beer), "wine": ("Wine", wine), "scissors": ("Scissors", scissors), "hair-dryer": ("Hair dryer", dryer),
    "sun": ("Sun", sun), "drop": ("Drop", drop), "flower-lotus": ("Lotus", lotus), "flower": ("Flower", flower), "leaf": ("Leaf", leaf), "barbell": ("Barbell", barbell),
    "sneaker": ("Sneaker", sneaker), "bicycle": ("Bicycle", bicycle), "car": ("Car", car), "paw-print": ("Paw", paw), "tooth": ("Tooth", tooth),
    "book-open": ("Book", book), "shopping-bag": ("Shopping bag", bag), "crown": ("Crown", crown), "gift": ("Gift", gift),
}


# --- the interface icons ---------------------------------------------------------------

FINE_LINE = 16


def lines(*paths, w=FINE_LINE):
    return join(*[line(*points, w=w) for points in paths])


def path(text):
    return stroke(text, FINE_LINE)


def edge(shape):
    return rim(shape, FINE_LINE)


def _members():
    second = join(arc(166, 88, 38, -100, 100, FINE_LINE), path("M196 148 C220 156 236 176 240 202"))
    return join(edge(dot(98, 88, 47)), path("M20 208 C26 168 56 148 98 148 C140 148 170 168 176 208"), second)


def _counter():
    corner = path("M32 84 L32 58 C32 42 42 32 58 32 L84 32")
    middle = edge(block(84, 84, 172, 172, 16))
    return join(both(corner), both(affinity.scale(corner, 1, -1, origin=(128, 128))), middle)


def _shop():
    awning = path("M50 36 L206 36 L230 94 C230 112 216 124 198 124 C180 124 163 112 163 94 C163 112 146 124 128 124 C110 124 93 112 93 94 C93 112 76 124 58 124 C40 124 26 112 26 94 L50 36")
    return join(awning, path("M46 146 L46 200 C46 212 54 220 66 220 L190 220 C202 220 210 212 210 200 L210 146"))


def _people():
    whole = dot(128, 128, 106)
    return join(edge(whole), edge(dot(128, 106, 45)), path("M58 196 C72 172 96 162 128 162 C160 162 184 172 198 196") & whole)


def _copy():
    front = block(30, 84, 172, 226, 28)
    return join(edge(front), path("M88 52 C92 38 100 32 114 32 L196 32 C214 32 224 42 224 60 L224 142 C224 156 218 164 204 168"))


ICONS = {
    "arrow": lambda: lines([(42, 128), (212, 128)], [(146, 60), (214, 128), (146, 196)]),
    "back": lambda: flip(ICONS["arrow"]()),
    "right": lambda: lines([(96, 48), (176, 128), (96, 208)]),
    "down": lambda: lines([(48, 96), (128, 176), (208, 96)]),
    "tick": lambda: lines([(42, 138), (100, 196), (214, 70)], w=22),
    "cross": lambda: lines([(60, 60), (196, 196)], [(196, 60), (60, 196)]),
    "plus": lambda: lines([(128, 40), (128, 216)], [(40, 128), (216, 128)]),
    "up": lambda: lines([(24, 186), (94, 116), (140, 162), (230, 72)], [(164, 70), (232, 70), (232, 138)]),
    "fall": lambda: affinity.scale(ICONS["up"](), 1, -1, origin=(128, 128)),
    "swap": lambda: lines([(38, 84), (216, 84)], [(172, 40), (216, 84), (172, 128)], [(218, 172), (40, 172)], [(84, 128), (40, 172), (84, 216)]),
    "undo": lambda: join(arc(136, 138, 82, -152, 110), lines([(44, 40), (56, 104), (118, 90)])),
    "gift": lambda: join(edge(block(26, 80, 230, 130, 14)), path("M44 128 L44 200 C44 214 52 222 66 222 L190 222 C204 222 212 214 212 200 L212 128"), line((128, 80), (128, 222)), both(edge(oval(88, 54, 45, 29, 24)) - box(0, 82, 256, 256))),
    "copy": _copy,
    "erase": lambda: join(edge(turn(block(30, 72, 222, 162, 26), -42, (128, 116))), turn(line((108, 74), (108, 160)), -42, (128, 116)), line((128, 222), (222, 222))),
    "out": lambda: join(lines([(108, 128), (222, 128)], [(180, 84), (224, 128), (180, 172)]), path("M112 36 L66 36 C48 36 38 46 38 64 L38 192 C38 210 48 220 66 220 L112 220")),
    "open": lambda: join(lines([(118, 138), (216, 40)], [(148, 38), (218, 38), (218, 108)]), path("M106 54 L64 54 C46 54 36 64 36 82 L36 192 C36 210 46 220 64 220 L174 220 C192 220 202 210 202 192 L202 150")),
    "search": lambda: join(edge(dot(110, 110, 82)), line((168, 168), (222, 222))),
    "download": lambda: join(lines([(128, 32), (128, 154)], [(80, 108), (128, 156), (176, 108)]), path("M36 160 L36 192 C36 208 46 218 62 218 L194 218 C210 218 220 208 220 192 L220 160")),
    "keys": lambda: join(edge(block(16, 54, 240, 202, 32)), *[dot(x, 106, 11) for x in (68, 108, 148, 188)], line((88, 154), (168, 154))),
    "overview": lambda: join(*[edge(block(x, y, x + 54, 226, 14)) for x, y in ((24, 134), (101, 82), (178, 30))]),
    "members": _members, "counter": _counter, "shop": _shop, "people": _people,
    "shops": lambda: join(*[edge(block(x, y, x + 90, y + 90, 24)) for x in (28, 138) for y in (28, 138)]),
    "requests": lambda: join(edge(block(20, 46, 236, 210, 32)), path("M40 72 L110 130 C122 140 134 140 146 130 L216 72")),
    "wallets": lambda: join(edge(block(20, 48, 236, 208, 32)), line((34, 100), (222, 100)), line((58, 160), (98, 160))),
    "lost": lambda: join(edge(dot(128, 128, 106)), path("M98 104 C98 84 110 72 129 72 C148 72 160 84 160 101 C160 124 128 124 128 148"), dot(128, 182, 12)),
    "alert": lambda: join(edge(dot(128, 128, 106)), line((128, 76), (128, 138)), dot(128, 178, 12)),
}


# --- writing them out --------------------------------------------------------------

def _unit(a, b):
    size = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
    return (b[0] - a[0]) / size, (b[1] - a[1]) / size


def _fit(points, out, back, close=.22):
    """Cover points with as few cubic curves as stay within `close` of them (Schneider's method)."""
    first, last = points[0], points[-1]
    gone = [0]
    for a, b in zip(points, points[1:]):
        gone.append(gone[-1] + math.dist(a, b))
    u = [g / gone[-1] for g in gone]
    for _ in range(5):
        c00 = c01 = c11 = x0 = x1 = 0
        for p, t in zip(points, u):
            b0, b1, b2, b3 = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
            a1, a2 = (out[0] * b1, out[1] * b1), (back[0] * b2, back[1] * b2)
            rest = [p[k] - first[k] * (b0 + b1) - last[k] * (b2 + b3) for k in (0, 1)]
            c00, c01, c11 = c00 + a1[0] ** 2 + a1[1] ** 2, c01 + a1[0] * a2[0] + a1[1] * a2[1], c11 + a2[0] ** 2 + a2[1] ** 2
            x0, x1 = x0 + a1[0] * rest[0] + a1[1] * rest[1], x1 + a2[0] * rest[0] + a2[1] * rest[1]
        det = c00 * c11 - c01 * c01
        long = math.dist(first, last)
        l, r = ((x0 * c11 - x1 * c01) / det, (c00 * x1 - c01 * x0) / det) if abs(det) > 1e-9 else (long / 3, long / 3)
        if not (1e-3 * long < l < 9 * long + 50 and 1e-3 * long < r < 9 * long + 50):
            l = r = long / 3
        curve = [first, (first[0] + out[0] * l, first[1] + out[1] * l), (last[0] + back[0] * r, last[1] + back[1] * r), last]
        at = lambda t: tuple((1 - t) ** 3 * curve[0][k] + 3 * t * (1 - t) ** 2 * curve[1][k] + 3 * t * t * (1 - t) * curve[2][k] + t ** 3 * curve[3][k] for k in (0, 1))
        off = [math.dist(p, at(t)) for p, t in zip(points, u)]
        worst = max(off)
        if worst < close:
            return [curve]
        moved = []
        for p, t in zip(points, u):  # Slide each point along the curve to where it's nearest.
            q = at(t)
            d1 = [3 * (1 - t) ** 2 * (curve[1][k] - curve[0][k]) + 6 * t * (1 - t) * (curve[2][k] - curve[1][k]) + 3 * t * t * (curve[3][k] - curve[2][k]) for k in (0, 1)]
            size = d1[0] ** 2 + d1[1] ** 2
            moved.append(min(1, max(0, t - ((q[0] - p[0]) * d1[0] + (q[1] - p[1]) * d1[1]) / size if size else t)))
        u = moved
    if len(points) < 4:
        return [curve]
    split = min(max(off.index(worst), 2), len(points) - 2)
    way = _unit(points[split + 1], points[split - 1])
    return _fit(points[:split + 1], out, way, close) + _fit(points[split:], (-way[0], -way[1]), back, close)


def _ring(points):
    points = [p for p, q in zip(points, points[1:]) if math.dist(p, q) > .02]
    many = len(points)
    def sharp(n):
        a, b = _unit(points[n - 1], points[n]), _unit(points[n], points[(n + 1) % many])
        return a[0] * b[0] + a[1] * b[1] < math.cos(math.radians(16))
    straight = [math.dist(points[n], points[(n + 1) % many]) > 7 for n in range(many)]
    ends = [n for n in range(many) if sharp(n) or straight[n] or straight[n - 1]]
    whole = not ends
    ends = ends or [0]
    show = lambda p: " ".join(f"{v:.1f}".removesuffix(".0") for v in p)
    text = f"M{show(points[ends[0]])}"
    for n, start in enumerate(ends):
        stop = ends[(n + 1) % len(ends)]
        if straight[start]:
            text += f"L{show(points[stop])}"
            continue
        span = [points[(start + k) % many] for k in range(((stop - start) % many or many) + 1)]
        if len(span) < 3:
            text += f"L{show(span[-1])}"
            continue
        out, back = _unit(span[0], span[1]), _unit(span[-1], span[-2])
        if whole:
            out = _unit(span[-2], span[1])
            back = (-out[0], -out[1])
        else:  # Leave and arrive in line with a straight edge that isn't a corner.
            if straight[start - 1] and not sharp(start):
                out = _unit(points[start - 1], points[start])
            if straight[stop] and not sharp(stop):
                back = _unit(points[(stop + 1) % many], points[stop])
        for curve in _fit(span, out, back):
            text += "C" + " ".join(show(p) for p in curve[1:])
    return text + "Z"


def trace(shape):
    """A path of absolute M, L, C and Z. Holes run the other way round, so either fill rule works."""
    parts = shape.geoms if isinstance(shape, MultiPolygon) or hasattr(shape, "geoms") else [shape]
    return "".join(_ring(list(ring.coords)) for part in parts if isinstance(part, Polygon) and part.area > 6
                   for part in [orient(part)] for ring in [part.exterior, *part.interiors])


def main():
    drawn = {}
    for name, (label, make) in MARKS.items():
        drawn[name] = {"label": label, "path": trace(make())}
    rows = ",\n".join(f"{json.dumps(name)}: {json.dumps(mark, separators=(',', ':'))}" for name, mark in drawn.items())
    (ROOT / "static" / "marks.js").write_text(
        "// The shapes a shop can stamp its cards with, drawn by tools/draw.py. Don't edit them here.\n"
        "// ui.js draws them, and service/marks.py reads this same file for wallet cards and signs.\n"
        f"export default {{\n{rows}\n}}\n", "utf-8")
    rows = ",\n".join(f"  {name}: {json.dumps(trace(make()))}" for name, make in ICONS.items())
    (ROOT / "static" / "icons.js").write_text(
        f"// Interface icons, drawn by tools/draw.py. Don't edit them here.\nexport default {{\n{rows}\n}}\n", "utf-8")


if __name__ == "__main__":
    sys.exit(main())
