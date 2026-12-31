"""The colors a card is drawn in, always readable whatever a shop picks. static/color.js works them out the same way."""
from typing import NamedTuple


def rgb(color: str) -> tuple:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def mix(a: str, b: str, share: float) -> str:
    """`share` of the way from one color to the other."""
    return "#" + "".join(f"{int(x + (y - x) * share + .5):02x}" for x, y in zip(rgb(a), rgb(b)))


def _luminance(color: str) -> float:
    r, g, b = (c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in (part / 255 for part in rgb(color)))
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a: str, b: str) -> float:
    dark, light = sorted((_luminance(a), _luminance(b)))
    return (light + .05) / (dark + .05)


def text_on(color: str) -> str:
    """White wherever it reads well, otherwise black. One of them always reaches 4.5:1."""
    return "#ffffff" if contrast("#ffffff", color) >= 4.5 else "#000000"


class Shades(NamedTuple):
    ground: str  # The background, or where its gradient starts.
    end: str  # Where the gradient ends. The same as the ground when there isn't one.
    ink: str  # Words.
    soft: str  # Smaller words above others.
    stamp: str  # Anything earned.
    name: str  # The shop's name.


def shades(shop: dict) -> Shades:
    ground = shop["color"]
    ink = text_on(ground)

    def least(color, end):
        """How well a color reads at its worst point along the background."""
        return min(contrast(color, mix(ground, end, n / 8)) for n in range(9))

    end = ground
    if shop["fill"] == "gradient":  # Stop short of the second color if words would get lost on the way.
        end = next(far for far in (mix(ground, shop["color2"], n / 10) for n in range(10, -1, -1)) if least(ink, far) >= 4.5)
    accent = shop["accent"]
    if ink == "#000000":  # On a light card a dark stamp color suits the words too.
        ink = accent if least(accent, end) >= 7 else "#1d1d1f" if least("#1d1d1f", end) >= 4.5 else ink
    soft = mix(ground, ink, .8)
    clear = least(accent, end)
    return Shades(ground, end, ink, soft if least(soft, end) >= 4.5 else ink, accent if clear >= 3 else ink, accent if clear >= 4.5 else ink)
