"""Pictures for Wallet passes: the stamp strip, the shop's logo and the icon.

Everything is drawn from the shop's settings and a progress count, so the same
picture is only ever drawn once per process. Nothing here is personal.
"""
import hashlib
import io
from functools import lru_cache
from math import ceil, cos, sin, tau
from typing import NamedTuple

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .config import ROOT
from .sign import contrast, rings, text_on

STRIP = (1125, 432)  # Apple, at three pixels to the point.
HERO = (1032, 812)  # Google.
STEPS = 40  # How finely a points bar moves. It bounds how many pictures a shop can have.
SHARP = 2  # Drawn this much larger, then reduced, for smooth edges.


class Look(NamedTuple):
    """What decides a shop's pictures."""
    slug: str
    color: str
    accent: str
    marks: tuple  # Punch: (goal,). Points: each reward's place along the bar, from 0 to 1.
    points: bool


def look(shop: dict, prizes: list) -> Look:
    points = shop["kind"] == "points"
    top = prizes[-1]["cost"] if prizes else 1
    ink = text_on(shop["color"])
    accent = shop["accent"] if contrast(shop["accent"], shop["color"]) >= 3 else ink
    marks = tuple(round(p["cost"] / top, 3) for p in prizes) if points else (shop["goal"],)
    return Look(shop["slug"], shop["color"], accent, marks, points)


def progress(shop: dict, prizes: list, card: dict) -> tuple[int, int]:
    """How far the strip is filled, and for points how many rewards are within reach."""
    if shop["kind"] != "points":
        return card["stamps"], 0
    top = prizes[-1]["cost"] if prizes else 1
    return min(STEPS, card["points"] * STEPS // top), sum(p["cost"] <= card["points"] for p in prizes)


def pairs(shop: dict, prizes: list) -> set[tuple[int, int]]:
    """Every (filled, reached) a card of this shop can have, so nobody can ask us to draw anything else."""
    if shop["kind"] != "points":
        return {(stamps, 0) for stamps in range(shop["goal"] + 1)}
    top = prizes[-1]["cost"] if prizes else 1
    turns = {prize["cost"] for prize in prizes} | {-(-step * top // STEPS) for step in range(STEPS + 1)}
    return {progress(shop, prizes, {"points": points}) for points in turns}


def tag(shop: dict, prizes: list) -> str:
    """Changes whenever the pictures do, so saved copies can be kept forever."""
    seed = repr((look(shop, prizes), shop["name"], shop["logo_tag"], 1))
    return hashlib.sha256(seed.encode()).hexdigest()[:12]


def _png(image: Image.Image, colors: int = 0) -> bytes:
    out = io.BytesIO()
    if colors:
        image = image.convert("RGB").quantize(colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


def _mix(color: str, other: str, share: float) -> tuple:
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (color, other))
    return tuple(round(x + (y - x) * share) for x, y in zip(a, b))


@lru_cache(maxsize=32)
def _ground(slug: str, color: str, size: tuple) -> Image.Image:
    """The shop's color with its woven pattern, as on the web card."""
    width, height = (side * SHARP for side in size)
    image = Image.new("RGB", (width, height), color)
    draw = ImageDraw.Draw(image)
    scale, x, y = width * .0092, width * .86, height * .3
    line = _mix(color, text_on(color), .2)
    for steps, radius in rings(slug):
        points = [(x + radius(tau * n / steps) * scale * cos(tau * n / steps),
                   y + radius(tau * n / steps) * scale * sin(tau * n / steps)) for n in range(steps + 1)]
        draw.line(points, fill=line, width=round(1.1 * SHARP), joint="curve")
    return image


def _font(text: str, size: float):
    face = ImageFont.truetype(str(ROOT / "service" / "fonts" / "TaptSign-Display.ttf"), round(size))
    known = _known()
    return face if all(ord(c) in known for c in text) else ImageFont.truetype(
        str(ROOT / "service" / "fonts" / "DejaVuSans-Bold.ttf"), round(size))


@lru_cache(maxsize=1)
def _known():
    from reportlab.pdfbase import pdfmetrics
    return frozenset(pdfmetrics.getFont("TaptSign-Display").face.charToGlyph)


def _seal(draw, x, y, r, fill, ink):
    """A pressed stamp: a scalloped edge and a tick."""
    draw.polygon([(x + r * (.93 + .067 * cos(12 * a)) * cos(a), y + r * (.93 + .067 * cos(12 * a)) * sin(a))
                  for a in (tau * n / 180 for n in range(180))], fill=fill)
    draw.line([(x - .36 * r, y + .03 * r), (x - .11 * r, y + .28 * r), (x + .38 * r, y - .26 * r)], fill=ink,
              width=round(.17 * r), joint="curve")


def _gift(draw, x, y, r, ink):
    line = max(2, round(.11 * r))
    box = lambda left, top, right, bottom: draw.rounded_rectangle(
        (x + left * r, y + top * r, x + right * r, y + bottom * r), radius=.06 * r, outline=ink, width=line)
    box(-.5, -.18, .5, .1)
    box(-.42, .06, .42, .54)
    draw.line([(x, y - .18 * r), (x, y + .5 * r)], fill=ink, width=line)
    for side in (-1, 1):
        draw.ellipse((min(x, x + side * .34 * r), y - .5 * r, max(x, x + side * .34 * r), y - .16 * r), outline=ink, width=line)


def _stamps(image, look: Look, filled: int, size: tuple):
    goal, = look.marks
    width, height = size[0] * SHARP, size[1] * SHARP
    wide = width / height > 2
    def room(rows):
        return min(width * .92 / ceil(goal / rows), height * (.9 if wide else .86) / rows, width * .2)

    # As few rows as keep each stamp close to its largest size.
    rows = next(n for n in range(1, 5) if room(n) >= .85 * max(map(room, range(1, 5))))
    columns, cell = ceil(goal / rows), room(rows)
    r = cell * .43
    ink, on = text_on(look.color), text_on(look.accent)
    empty = _mix(look.color, ink, .1)
    draw = ImageDraw.Draw(image)
    for n in range(goal):
        row = n // columns
        across = min(columns, goal - row * columns)
        x = width / 2 + (n % columns - (across - 1) / 2) * cell
        y = height / 2 + (row - (rows - 1) / 2) * cell
        if n < filled:
            _seal(draw, x, y, r, look.accent, on)
            continue
        draw.ellipse((x - r * .94, y - r * .94, x + r * .94, y + r * .94), fill=empty,
                     outline=_mix(look.color, ink, .62), width=max(2, round(.045 * r)))
        if n == goal - 1:
            _gift(draw, x, y, r * .82, look.accent)
        else:
            draw.text((x, y), str(n + 1), font=_font("0", r * .8), fill=_mix(look.color, ink, .85), anchor="mm")


def _bar(image, look: Look, filled: int, reached: int, size: tuple):
    """A points bar with a gift at each reward."""
    width, height = size[0] * SHARP, size[1] * SHARP
    ink, on = text_on(look.color), text_on(look.accent)
    draw = ImageDraw.Draw(image)
    r = min(height * .2, width * .07)
    left, right, y, half = width * .06, width * .94 - r, height / 2, r * .3
    draw.rounded_rectangle((left, y - half, right, y + half), radius=half, fill=_mix(look.color, ink, .28))
    if filled:
        draw.rounded_rectangle((left, y - half, max(left + 2 * half, left + (right - left) * filled / STEPS), y + half),
                               radius=half, fill=look.accent)
    placed = right + 9 * r
    for n in reversed(range(len(look.marks))):
        x = left + (right - left) * look.marks[n]
        if placed - x < 2.15 * r:  # No room beside the next one. The back of the pass lists every reward.
            continue
        placed = x
        got = n < reached
        draw.ellipse((x - r, y - r, x + r, y + r), fill=look.accent if got else _mix(look.color, ink, .12),
                     outline=look.accent if got else _mix(look.color, ink, .62), width=max(2, round(.06 * r)))
        _gift(draw, x, y, r * .85, on if got else look.accent)


@lru_cache(maxsize=256)
def strip(look: Look, filled: int, reached: int, size: tuple = STRIP, scale: float = 1) -> bytes:
    image = _ground(look.slug, look.color, size).copy()
    if look.points:
        _bar(image, look, filled, reached, size)
    else:
        _stamps(image, look, filled, size)
    return _png(image.resize((round(size[0] * scale), round(size[1] * scale)), Image.Resampling.LANCZOS), 128)


def _monogram(name: str) -> str:
    return next((c.upper() for c in name if c.isalnum()), "•")[:1]


@lru_cache(maxsize=128)
def square(name: str, color: str, logo: bytes | None, side: int, inset: float) -> bytes:
    """The logo, or the shop's initial, on its color. The inset leaves room for a round crop."""
    image = Image.new("RGB", (side, side), color)
    if logo:
        room = round(side * (1 - 2 * inset))
        mark = ImageOps.contain(Image.open(io.BytesIO(logo)).convert("RGBA"), (room, room), Image.Resampling.LANCZOS)
        image.paste(mark, ((side - mark.width) // 2, (side - mark.height) // 2), mark)
    else:
        letter = _monogram(name)
        ImageDraw.Draw(image).text((side / 2, side / 2), letter, font=_font(letter, side * .56), fill=text_on(color), anchor="mm")
    return _png(image)


@lru_cache(maxsize=64)
def wordmark(logo: bytes, scale: int) -> bytes:
    """The logo at the top of an Apple pass, on no background."""
    mark = ImageOps.contain(Image.open(io.BytesIO(logo)).convert("RGBA"), (160 * scale, 50 * scale), Image.Resampling.LANCZOS)
    return _png(mark)
