"""The shapes shops punch their cards with, read from the same file the browser uses."""
import json
import re
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw

from .config import ROOT

BOX = 256
MARKS = {name: mark["path"] for name, mark in json.loads(
    (ROOT / "static" / "marks.js").read_text("utf-8").split("export default", 1)[1]).items()}
CHOICES = frozenset(MARKS) - {"gift"}  # The gift always means the reward.


@lru_cache
def steps(name: str) -> tuple:
    """The outline as (command, numbers) pairs."""
    found = []
    for command, text in re.findall(r"([MLCZ])([^MLCZ]*)", MARKS[name]):
        numbers = tuple(map(float, re.findall(r"-?\d*\.?\d+", text)))
        size = 6 if command == "C" else 2  # A letter can be followed by several sets of numbers.
        found += [(command, numbers[at:at + size]) for at in range(0, len(numbers) or 1, size)]
    return tuple(found)


@lru_cache
def _shapes(name: str) -> tuple:
    """The outline as closed polygons, with each curve cut into short lines."""
    shapes, points = [], []
    for command, n in steps(name):
        if command == "M":
            points = [n]
            shapes.append(points)
        elif command == "L":
            points.append(n)
        elif command == "C":
            (x, y), cut = points[-1], 10
            for t in (k / cut for k in range(1, cut + 1)):
                a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
                points.append((a * x + b * n[0] + c * n[2] + d * n[4], a * y + b * n[1] + c * n[3] + d * n[5]))
    return tuple(map(tuple, shapes))


@lru_cache(maxsize=256)
def mask(name: str, side: int) -> Image.Image:
    """The shape in white on black, with its holes left open."""
    whole = Image.new("1", (side, side))
    for shape in _shapes(name):
        part = Image.new("1", (side, side))
        ImageDraw.Draw(part).polygon([(x * side / BOX, y * side / BOX) for x, y in shape], fill=1)
        whole = ImageChops.logical_xor(whole, part)
    return whole.convert("L")
