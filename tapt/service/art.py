"""Pictures for Wallet passes: the stamp strip, the shop's logo and the icon.

Everything is drawn from the shop's settings and a progress count, so the same
picture is only ever drawn once per process. Nothing here is personal.
"""
import hashlib
import io
from functools import lru_cache
from math import ceil
from typing import NamedTuple

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from . import marks
from .config import ROOT
from .sign import contrast, text_on

STRIP = (1125, 432)  # Apple, at three pixels to the point.
HERO = (1032, 812)  # Google.
STEPS = 40  # How finely a points bar moves. It bounds how many pictures a shop can have.
SHARP = 2  # Drawn this much larger, then reduced, for smooth edges.


class Look(NamedTuple):
    """What decides a shop's pictures."""
    mark: str
    color: str
    accent: str
    places: tuple  # Punch: (goal,). Points: each reward's place along the bar, from 0 to 1.
    points: bool


def look(shop: dict, prizes: list) -> Look:
    points = shop["kind"] == "points"
    top = prizes[-1]["cost"] if prizes else 1
    ink = text_on(shop["color"])
    accent = shop["accent"] if contrast(shop["accent"], shop["color"]) >= 3 else ink
    places = tuple(round(p["cost"] / top, 3) for p in prizes) if points else (shop["goal"],)
    return Look(shop["mark"], shop["color"], accent, places, points)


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
    seed = repr((look(shop, prizes), shop["name"], shop["logo_tag"], 2))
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


def _press(image, name: str, x: float, y: float, side: float, fill, turn: float = 0):
    """Draw a shape centered on a point."""
    shape = marks.mask(name, round(side))
    if turn:
        shape = shape.rotate(turn, Image.Resampling.BICUBIC, expand=True)
    image.paste(fill, (round(x - shape.width / 2), round(y - shape.height / 2)), shape)


@lru_cache(maxsize=32)
def _ground(mark: str, color: str, size: tuple) -> Image.Image:
    """The shop's color with its shape pressed into it, large and cropped, as on the web card."""
    width, height = (side * SHARP for side in size)
    image = Image.new("RGB", (width, height), color)
    shade = "#000000" if text_on(color) == "#ffffff" else "#ffffff"
    _press(image, mark, width * .86, height * .52, max(width * .52, height * 1.2), _mix(color, shade, .13), 14)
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


@lru_cache(maxsize=32)
def _foil(accent: str, side: int) -> Image.Image:
    """The accent color lit from the top left, like pressed foil."""
    light, dark = _mix(accent, "#ffffff", .42), _mix(accent, "#000000", .16)
    falling = Image.linear_gradient("L").resize((side, side))
    ramp = ImageChops.add(falling, falling.rotate(90), 2)  # Dark at the top left, white at the bottom right.
    return Image.composite(Image.new("RGB", (side, side), dark), Image.new("RGB", (side, side), light), ramp)


def _coin(image, look: "Look", x, y, r, name: str, on: bool, prize: bool = False):
    """One place on the card: a foil coin once it's earned, and an empty dent before that."""
    draw, ink = ImageDraw.Draw(image), text_on(look.color)
    box = tuple(round(v) for v in (x - r, y - r, x + r, y + r))
    if on:
        side = box[2] - box[0]
        disc = Image.new("L", (side, side))
        ImageDraw.Draw(disc).ellipse((0, 0, side - 1, side - 1), fill=255)
        image.paste(_foil(look.accent, side), box[:2], disc)
        draw.ellipse((x - r * .88, y - r * .88, x + r * .88, y + r * .88), outline=_mix(look.accent, text_on(look.accent), .22),
                     width=max(1, round(.03 * r)))
        return _press(image, name, x, y, r * 1.12, text_on(look.accent))
    draw.ellipse(box, fill=_mix(look.color, "#000000" if ink == "#ffffff" else "#ffffff", .2),
                 outline=look.accent if prize else _mix(look.color, ink, .3), width=max(2, round((.055 if prize else .035) * r)))
    _press(image, name, x, y, r * 1.06, look.accent if prize else _mix(look.color, ink, .34))


def _stamps(image, look: Look, filled: int, size: tuple):
    goal, = look.places
    width, height = size[0] * SHARP, size[1] * SHARP
    wide = width / height > 2
    def room(rows):
        return min(width * .92 / ceil(goal / rows), height * (.9 if wide else .86) / rows, width * .2)

    # As few rows as keep each stamp close to its largest size.
    rows = next(n for n in range(1, 5) if room(n) >= .85 * max(map(room, range(1, 5))))
    columns, cell = ceil(goal / rows), room(rows)
    r = cell * .43
    for n in range(goal):
        row = n // columns
        across = min(columns, goal - row * columns)
        x = width / 2 + (n % columns - (across - 1) / 2) * cell
        y = height / 2 + (row - (rows - 1) / 2) * cell
        last = n == goal - 1
        _coin(image, look, x, y, r, "gift" if last else look.mark, n < filled, last)


def _bar(image, look: Look, filled: int, reached: int, size: tuple):
    """A points bar with a gift at each reward."""
    width, height = size[0] * SHARP, size[1] * SHARP
    ink = text_on(look.color)
    draw = ImageDraw.Draw(image)
    r = min(height * .2, width * .07)
    left, right, y, half = width * .06, width * .94 - r, height / 2, r * .2
    draw.rounded_rectangle((left, y - half, right, y + half), radius=half, fill=_mix(look.color, ink, .28))
    if filled:
        draw.rounded_rectangle((left, y - half, max(left + 2 * half, left + (right - left) * filled / STEPS), y + half),
                               radius=half, fill=look.accent)
    placed = right + 9 * r
    for n in reversed(range(len(look.places))):
        x = left + (right - left) * look.places[n]
        if placed - x < 2.15 * r:  # No room beside the next one. The back of the pass lists every reward.
            continue
        placed = x
        draw.ellipse((x - r * 1.14, y - r * 1.14, x + r * 1.14, y + r * 1.14), fill=look.color)  # A clear edge around the coin.
        _coin(image, look, x, y, r, "gift", n < reached, True)


@lru_cache(maxsize=256)
def strip(look: Look, filled: int, reached: int, size: tuple = STRIP, scale: float = 1) -> bytes:
    image = _ground(look.mark, look.color, size).copy()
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
