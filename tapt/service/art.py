"""Pictures for Wallet passes: the stamp strip, the shop's logo and the icon.

Everything is drawn from the shop's settings and a progress count, so the same
picture is only ever drawn once per process. Nothing here is personal.
"""
import hashlib
import io
from functools import lru_cache
from math import ceil
from typing import NamedTuple

from PIL import Image, ImageOps

from . import marks, scene
from .sign import GLASS, body, colors, glyph, text_on

STRIP = (1125, 432)  # Apple, at three pixels to the point.
HERO = (1032, 812)  # Google.
STEPS = 40  # How finely a points bar moves. It bounds how many pictures a shop can have.
WIDE = 375  # Pictures are laid out this wide, like the card on a phone.
SHARP = 3  # Shapes are drawn this much larger, then reduced, for smooth edges.


class Look(NamedTuple):
    """What decides a shop's pictures."""
    mark: str
    scene: str
    seed: int
    colors: tuple
    body: str  # The flat color around the picture.
    glass: str
    accent: str  # The glass's own color, when it has one.
    shape: str
    ink: str  # Text and shapes on the card itself.
    glyph: str  # Shapes on the glass.
    places: tuple  # Punch: (goal,). Points: each reward's place along the bar, from 0 to 1.
    points: bool


def look(shop: dict, prizes: list) -> Look:
    points = shop["kind"] == "points"
    top = prizes[-1]["cost"] if prizes else 1
    places = tuple(round(p["cost"] / top, 3) for p in prizes) if points else (shop["goal"],)
    return Look(shop["mark"], shop["scene"], shop["seed"], colors(shop), body(shop), shop["glass"], shop["accent"], shop["shape"],
                text_on(shop["color"]), glyph(shop), places, points)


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
    seed = repr((look(shop, prizes), shop["name"], shop["logo_tag"], 5))
    return hashlib.sha256(seed.encode()).hexdigest()[:12]


def _png(image: Image.Image, colors: int = 0) -> bytes:
    out = io.BytesIO()
    if colors:
        image = image.convert("RGB")  # Pillow only dithers toward a palette it's handed, and gradients show bands without it.
        image = image.quantize(palette=image.quantize(colors, method=Image.Quantize.MEDIANCUT), dither=Image.Dither.FLOYDSTEINBERG)
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


def _press(image, name: str, x: float, y: float, side: float, fill):
    """Draw a shape centered on a point."""
    side = round(side)
    shape = marks.mask(name, side * SHARP).resize((side, side), Image.Resampling.LANCZOS)
    image.paste(fill, (round(x - shape.width / 2), round(y - shape.height / 2)), shape)


class _Picture:
    """Glass and shapes placed on a scene, in the web card's CSS pixels, then drawn together."""

    def __init__(self, look: Look, size: tuple):
        self.look, self.size, self.width, self.height = look, size, WIDE, WIDE * size[1] / size[0]
        self.pieces, self.shapes = [], []

    def coin(self, x, y, r, name: str, on: bool, prize: bool = False):
        """One place on the card: a disc of the shop's glass once it's earned, and a hollow in the card before that."""
        square = self.look.shape == "square"
        self.pieces.append(((x, y, r, r, r * .64 if square else r), GLASS[self.look.glass] if on else scene.EMPTY, square))
        if on or prize:
            self.shapes.append((name, x, y, r * 1.1, self.look.glyph if on else self.look.ink))

    def draw(self) -> Image.Image:
        look, wide = self.look, self.size[0]
        painted, ground = _ground(look.scene, look.seed, look.colors, look.body, look.ink == "#ffffff", look.accent, self.size)
        image = Image.fromarray(painted.paint(ground, self.pieces))
        for name, x, y, side, color in self.shapes:
            _press(image, name, x * wide / WIDE, y * wide / WIDE, side * wide / WIDE, color)
        return image


@lru_cache(maxsize=8)
def _ground(kind: str, seed: int, colors: tuple, body: str, white: bool, tint: str, size: tuple) -> tuple:
    """A shop's bare background, which every picture of its cards shares. Each takes about ten megabytes."""
    painted = scene.Scene(kind, seed, colors, white, tint, WIDE, WIDE * size[1] / size[0])
    return painted, painted.ground(size[0], body, "both" if size == STRIP else "top")


def _stamps(picture, look: Look, filled: int):
    goal, = look.places
    width, height = picture.width, picture.height
    wide = width / height > 2
    def room(rows):
        return min(width * .92 / ceil(goal / rows), height * (.9 if wide else .86) / rows, width * .2)

    # As few rows as keep each stamp close to its largest size.
    rows = next(n for n in range(1, 5) if room(n) >= .85 * max(map(room, range(1, 5))))
    columns, cell = ceil(goal / rows), room(rows)
    r = cell * .42
    for n in range(goal):
        row = n // columns
        across = min(columns, goal - row * columns)
        x = width / 2 + (n % columns - (across - 1) / 2) * cell
        y = height / 2 + (row - (rows - 1) / 2) * cell
        last = n == goal - 1
        picture.coin(x, y, r, "gift" if last else look.mark, n < filled, last)


def _bar(picture, look: Look, filled: int, reached: int):
    """A points bar with a gift at each reward."""
    width, height = picture.width, picture.height
    r = min(height * .2, width * .07)
    left, right, y, half = width * .06, width * .94 - r, height / 2, r * .2
    track = (left + right) / 2, y, (right - left) / 2, half, half
    picture.pieces.append((track, scene.EMPTY, False))
    if filled:
        reach = max(half, (right - left) * filled / STEPS / 2)
        picture.pieces.append(((left + reach, y, reach, half, half), max(scene.FROST, GLASS[look.glass]), False))
    placed = right + 9 * r
    for n in reversed(range(len(look.places))):
        x = left + (right - left) * look.places[n]
        if placed - x < 2.15 * r:  # No room beside the next one. The back of the pass lists every reward.
            continue
        placed = x
        picture.coin(x, y, r, "gift", n < reached, True)


@lru_cache(maxsize=16)
def _strip(look: Look, filled: int, reached: int, size: tuple) -> Image.Image:
    picture = _Picture(look, size)
    if look.points:
        _bar(picture, look, filled, reached)
    else:
        _stamps(picture, look, filled)
    return picture.draw()


@lru_cache(maxsize=256)
def strip(look: Look, filled: int, reached: int, size: tuple = STRIP, scale: float = 1) -> bytes:
    """The band across a pass. Wallet only allows one flat color around it, so its edges melt into that color."""
    image = _strip(look, filled, reached, size)
    if scale < 1:
        image = image.resize((round(size[0] * scale), round(size[1] * scale)), Image.Resampling.LANCZOS)
    return _png(image, 256)


@lru_cache(maxsize=128)
def square(look: Look, logo: bytes | None, side: int, inset: float) -> bytes:
    """The logo on the shop's color, or its stamp on the shop's scene. The inset leaves room for a round crop."""
    if logo:
        image, room = Image.new("RGB", (side, side), look.body), round(side * (1 - 2 * inset))
        mark = ImageOps.contain(Image.open(io.BytesIO(logo)).convert("RGBA"), (room, room), Image.Resampling.LANCZOS)
        image.paste(mark, ((side - mark.width) // 2, (side - mark.height) // 2), mark)
    else:
        painted = scene.Scene(look.scene, look.seed, look.colors, look.ink == "#ffffff", look.accent, 100, 100)
        image = Image.fromarray(painted.paint(painted.ground(side)))
        _press(image, look.mark, side / 2, side / 2, side * .6 * (1 - inset), look.ink)
    return _png(image)


@lru_cache(maxsize=64)
def badge(look: Look, scale: int) -> bytes:
    """What stands in for a logo at the top of an Apple pass: the shop's stamp on its glass."""
    side = 44
    painted = scene.Scene(look.scene, look.seed, look.colors, look.ink == "#ffffff", look.accent, side, side)
    square, r = look.shape == "square", 18
    image = Image.fromarray(painted.paint(painted.ground(side * scale, look.body, "all"),
                                          [((side / 2, side / 2, r, r, r * .64 if square else r), GLASS[look.glass], square)]))
    _press(image, look.mark, side * scale / 2, side * scale / 2, r * 1.1 * scale, look.glyph)
    return _png(image)


@lru_cache(maxsize=64)
def wordmark(logo: bytes, scale: int) -> bytes:
    """The logo at the top of an Apple pass, on no background."""
    mark = ImageOps.contain(Image.open(io.BytesIO(logo)).convert("RGBA"), (160 * scale, 50 * scale), Image.Resampling.LANCZOS)
    return _png(mark)
