"""Pictures for Wallet passes: the stamp strip, the shop's logo and the icon.

Everything is drawn from the shop's settings and a progress count, so the same
picture is only ever drawn once per process. Nothing here is personal.
"""
import hashlib
import io
from functools import lru_cache
from math import ceil
from typing import NamedTuple

from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import letters, marks
from .config import ROOT
from .look import mix, shades

STRIP = (1125, 432)  # Apple, at three pixels to the point.
HERO = (1032, 812)  # Google.
STEPS = 40  # How finely a points bar moves. It bounds how many pictures a shop can have.
SHARP = 3  # Drawn this much larger, then reduced, for smooth edges.


class Look(NamedTuple):
    """What decides a shop's pictures."""
    style: str
    mark: str
    shape: str
    name: str
    lettering: str
    ground: str
    end: str
    ink: str
    stamp: str
    title: str  # The color of the name.
    places: tuple  # Punch: (goal,). Points: each reward's place along the bar, from 0 to 1.
    points: bool


def look(shop: dict, prizes: list) -> Look:
    points = shop["kind"] == "points"
    top = prizes[-1]["cost"] if prizes else 1
    ground, end, ink, _, stamp, title = shades(shop)
    places = tuple(round(p["cost"] / top, 3) for p in prizes) if points else (shop["goal"],)
    return Look(shop["style"], shop["mark"], shop["shape"], shop["name"], shop["lettering"], ground, end, ink, stamp, title, places, points)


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
    seed = repr((look(shop, prizes), shop["logo_tag"], 7))
    return hashlib.sha256(seed.encode()).hexdigest()[:12]


def _png(image: Image.Image, colors: int = 0) -> bytes:
    out = io.BytesIO()
    if colors:
        image = image.convert("RGB").quantize(colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


def _press(image, name: str, x: float, y: float, side: float, fill):
    """Draw a shape centered on a point."""
    shape = marks.mask(name, round(side))
    image.paste(fill, (round(x - shape.width / 2), round(y - shape.height / 2)), shape)


def _stamp(image, look: Look, x: float, y: float, side: float, name: str, on: bool, prize: bool = False):
    """One place on the card, in the shop's style: solid once it's earned, and a quiet spot before that."""
    if look.style != "dots":
        return _press(image, name, x, y, side, look.stamp if on else mix(look.ground, look.stamp, .6 if prize else .3))
    box = tuple(round(v) for v in (x - side / 2, y - side / 2, x + side / 2, y + side / 2))
    ImageDraw.Draw(image).rounded_rectangle(box, side * (.3 if look.shape == "square" else .5), fill=look.stamp if on else mix(look.ground, look.stamp, .18))
    if on or prize:
        _press(image, name, x, y, side * .54, look.ground if on else look.stamp)


def _stamps(image, look: Look, filled: int, width: float, height: float):
    """Rows that start at the card's edge and spread across it. stampsIn in static/ui.js does the same."""
    goal, = look.places

    def room(rows):
        return min(width * .92 / ceil(goal / rows), height * .9 / rows, width * .2)

    # As few rows as keep each stamp close to its largest size.
    rows = next(n for n in range(1, 5) if room(n) >= .85 * max(map(room, range(1, 5))))
    columns, side = ceil(goal / rows), room(rows) * (.86 if look.style == "dots" else .8)
    across = min((width * .92 - side) / max(1, columns - 1), side * 2.25)
    for n in range(goal):
        x = width * .04 + side / 2 + n % columns * across
        y = height / 2 + (n // columns - (rows - 1) / 2) * room(rows)
        _stamp(image, look, x, y, side, "gift" if n == goal - 1 else look.mark, n < filled, n == goal - 1)


def _number(image, look: Look, filled: int, width: float, height: float):
    """The count in large figures, over one short bar for each visit."""
    goal, = look.places
    draw, u = ImageDraw.Draw(image), width / 375
    left, top = 15 * u, height / 2 - 42 * u
    figures, words = (ImageFont.truetype(str(ROOT / "service" / "fonts" / "PunchPass-Number.ttf"), round(size * u)) for size in (76, 22))
    draw.text((left - 3 * u, top + 55 * u), str(filled), font=figures, fill=look.ink, anchor="ls")
    draw.text((left + 7 * u + draw.textlength(str(filled), font=figures), top + 55 * u), f"of {goal} visits", font=words, fill=mix(look.ground, look.ink, .8), anchor="ls")
    gap = min(6, 60 / goal) * u
    wide = (345 * u - gap * (goal - 1)) / goal
    for n in range(goal):
        x = left + n * (wide + gap)
        draw.rounded_rectangle((x, top + 75 * u, x + wide, top + 84 * u), 4.5 * u, fill=look.stamp if n < filled else mix(look.ground, look.stamp, .26))


def _bar(image, look: Look, filled: int, reached: int, width: float, height: float):
    """Points along a line. Dots sit on it at each reward, icons stand over it, and the number style is the line alone."""
    draw, u = ImageDraw.Draw(image), width / 375
    side = 46 * u
    left, right, half = 15 * u, width - 15 * u, (5 if look.style == "dots" else 6) * u
    y = height / 2 + (24 * u if look.style == "icons" else 0)
    draw.rounded_rectangle((left, y - half, right, y + half), half, fill=mix(look.ground, look.stamp, .26))
    if filled:
        draw.rounded_rectangle((left, y - half, max(left + 2 * half, left + (right - left) * filled / STEPS), y + half), half, fill=look.stamp)
    if look.style == "number":
        return
    placed = right + 9 * side
    for n in reversed(range(len(look.places))):
        x = max(left, left + (right - left) * look.places[n] - side) + side / 2
        if placed - x < 1.1 * side:  # No room beside the next one. The back of the pass lists every reward.
            continue
        placed = x
        if look.style == "dots":  # A clear edge around the dot.
            edge = side / 2 + 5 * u
            draw.rounded_rectangle((x - edge, y - edge, x + edge, y + edge), edge * (.62 if look.shape == "square" else 1), fill=look.ground)
        _stamp(image, look, x, y - (38 * u if look.style == "icons" else 0), side, "gift", n < reached, True)


@lru_cache(maxsize=256)
def strip(look: Look, filled: int, reached: int, size: tuple = STRIP, scale: float = 1) -> bytes:
    # One flat color, so the picture runs straight into the rest of the pass. Wallet allows nothing else around it.
    width, height = size[0] * SHARP, size[1] * SHARP
    image = Image.new("RGB", (width, height), look.ground)
    if look.points:
        _bar(image, look, filled, reached, width, height)
    else:
        (_number if look.style == "number" else _stamps)(image, look, filled, width, height)
    return _png(image.resize((round(size[0] * scale), round(size[1] * scale)), Image.Resampling.LANCZOS), 256)


@lru_cache(maxsize=128)
def square(look: Look, logo: bytes | None, side: int, inset: float) -> bytes:
    """The logo, or the shop's icon when there's none or it's too small for one, on its background. The inset leaves room for a round crop."""
    if logo:
        image, room = Image.new("RGB", (side, side), look.ground), round(side * (1 - 2 * inset))
        mark = ImageOps.contain(Image.open(io.BytesIO(logo)).convert("RGBA"), (room, room), Image.Resampling.LANCZOS)
        image.paste(mark, ((side - mark.width) // 2, (side - mark.height) // 2), mark)
        return _png(image)
    big = side * SHARP
    image = Image.composite(Image.new("RGB", (big, big), look.end), Image.new("RGB", (big, big), look.ground), Image.linear_gradient("L").resize((big, big)))
    _press(image, look.mark, big / 2, big / 2, big * .64 * (1 - inset), look.ink)
    return _png(image.resize((side, side), Image.Resampling.LANCZOS))


def _splits(name: str) -> list:
    """The name on one line, then every way to set it on two."""
    words = name.split()
    return [[" ".join(words)]] + [[" ".join(words[:n]), " ".join(words[n:])] for n in range(1, len(words))]


@lru_cache(maxsize=64)
def title(look: Look, scale: int) -> bytes:
    """What stands in for a logo at the top of an Apple pass: the name in the shop's lettering. fitName in static/ui.js does the same."""
    wide, tall, most = 160 * scale * SHARP, 46 * scale * SHARP, 30 * scale * SHARP
    face = letters.face(look.lettering, look.name)
    trial = ImageFont.truetype(face, 200)

    def fits(lines):
        return min(most, 200 * wide / max(trial.getlength(line) for line in lines), tall / len(lines) / 1.02)

    choices = _splits(look.name)
    best = max(choices, key=lambda lines: (fits(lines), -max(trial.getlength(line) for line in lines)))  # The most even of equals.
    lines = choices[0] if fits(choices[0]) >= .8 * fits(best) else best
    size = fits(lines) * .97  # Slanted letters can lean past their own width.
    font = ImageFont.truetype(face, max(1, round(size)))
    mask = Image.new("L", (wide, 50 * scale * SHARP))
    draw, lead = ImageDraw.Draw(mask), size * 1.02
    for n, line in enumerate(lines):
        draw.text((2 * scale, mask.height / 2 + size * .35 + (n - (len(lines) - 1) / 2) * lead), line, font=font, fill=255, anchor="ls")
    mask = mask.crop((0, 0, min(wide, mask.getbbox()[2] + 2 * scale), mask.height))
    image = Image.new("RGBA", mask.size, look.title)
    image.putalpha(mask)
    return _png(image.resize((ceil(mask.width / SHARP), 50 * scale), Image.Resampling.LANCZOS))


@lru_cache(maxsize=64)
def wordmark(logo: bytes, scale: int) -> bytes:
    """The logo at the top of an Apple pass, on no background."""
    mark = ImageOps.contain(Image.open(io.BytesIO(logo)).convert("RGBA"), (160 * scale, 50 * scale), Image.Resampling.LANCZOS)
    return _png(mark)
