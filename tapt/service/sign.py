"""QR images and the printable counter sign."""
import io
import unicodedata

from PIL import Image
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.lib.pagesizes import A5, letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from . import marks, scene
from .config import ROOT
from .db import Refused

SIZES = {"letter": letter, "a5": A5}
for _name in ("TaptSign-Display", "TaptSign-Text", "DejaVuSans", "DejaVuSans-Bold"):
    pdfmetrics.registerFont(TTFont(_name, ROOT / "service" / "fonts" / f"{_name}.ttf"))


def _matrix(value: str):
    qr = QrCodeWidget(value, barLevel="M").qr
    qr.make()
    return qr.modules


def qr_svg(value: str) -> str:
    """Black on white with the four-module margin that scanners expect."""
    modules = _matrix(value)
    size = len(modules) + 8
    path = "".join(f"M{x} {y}h1v1h-1z" for y, row in enumerate(modules, 4)
                   for x, dark in enumerate(row, 4) if dark)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size * 10}" height="{size * 10}" '
            f'viewBox="0 0 {size} {size}" shape-rendering="crispEdges">'
            f'<rect width="100%" height="100%" fill="#fff"/><path d="{path}"/></svg>')


def _rgb(color: str):
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _luminance(color: str) -> float:
    r, g, b = (c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in _rgb(color))
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a: str, b: str) -> float:
    dark, light = sorted((_luminance(a), _luminance(b)))
    return (light + .05) / (dark + .05)


def text_on(color: str) -> str:
    """White wherever it reads well, otherwise black. One of them always reaches 4.5:1."""
    return "#ffffff" if contrast("#ffffff", color) >= 4.5 else "#000000"


def colors(shop: dict) -> tuple:
    """The three a scene is painted from."""
    return (shop["color"],) * 3 if shop["scene"] == "solid" else (shop["color"], shop["color2"], shop["color3"])


def glyph(shop: dict) -> str:
    """The color of a shape on the shop's glass. discOf in static/glass.js does the same."""
    if shop["glass"] == "clear":
        return text_on(shop["color"])
    ground = shop["accent"] if shop["glass"] == "color" else "#dcdcdc"
    return next((c for c in colors(shop) if contrast(c, ground) >= 4.5), text_on(ground))


def body(shop: dict) -> str:
    """The flat color Wallet puts around the picture on a pass. bodyOf in static/glass.js does the same."""
    return scene.between(*colors(shop)[:2], text_on(shop["color"]) == "#ffffff")


GLASS = {"clear": scene.CLEAR, "frost": scene.FROST, "color": scene.COLOR}
BADGE = 11  # The size of the glass badge, in hundredths of the sign's width.


def _top(shop: dict, ratio: float) -> Image.Image:
    """The shop's scene as it's printed, with a glass badge when there's no logo."""
    painted = scene.Scene(shop["scene"], shop["seed"], colors(shop), text_on(shop["color"]) == "#ffffff", shop["accent"], 375, 375 * ratio)
    r, center = 375 * BADGE / 200, 375 * (8 + BADGE / 2) / 100
    square = shop["shape"] == "square"
    pieces = [] if shop.get("logo") else [((center, center, r, r, r * .64 if square else r), GLASS[shop["glass"]], square)]
    return Image.fromarray(painted.paint(painted.ground(1500), pieces))


def problem(shop: dict) -> str:
    """Why a sign can't be printed, or an empty string. The fonts cover Latin, Greek and Cyrillic."""
    words = shop["name"] + (shop["prizes"][0]["name"] if shop["kind"] == "points" else shop["reward"])
    glyphs = pdfmetrics.getFont("DejaVuSans-Bold").face.charToGlyph
    bad = [c for c in dict.fromkeys(words)
           if ord(c) not in glyphs or unicodedata.bidirectional(c) in ("R", "AL")]
    return bad and (f"The sign can’t print these characters yet: {' '.join(bad[:5])} "
                    "Take them out of the shop name and reward to make a sign.") or ""


def _lines(text, font, size, width, split=False):
    if split:  # The smallest size still doesn't fit, so break long words.
        room = max(1, int(width / max(pdfmetrics.stringWidth(c, font, size) for c in text)))
        text = " ".join(word[i:i + room] for word in text.split() for i in range(0, len(word), room))
    lines = [""]
    for word in text.split():
        trial = f"{lines[-1]} {word}".strip()
        if lines[-1] and pdfmetrics.stringWidth(trial, font, size) > width:
            lines.append(word)
        else:
            lines[-1] = trial
    return lines


def _fit(text, font, size, width, max_lines):
    """Shrink until the text fits, so long names are never clipped."""
    while True:
        lines = _lines(text, font, size, width, split=size <= 9)
        if size <= 9 or (len(lines) <= max_lines and
                         all(pdfmetrics.stringWidth(line, font, size) <= width for line in lines)):
            return size, lines
        size -= 1


def _font(text, bold):
    """The house typeface, or DejaVu for a script it doesn't have, such as Greek or Cyrillic."""
    name = "TaptSign-Display" if bold else "TaptSign-Text"
    if all(ord(c) in pdfmetrics.getFont(name).face.charToGlyph for c in text):
        return name
    return "DejaVuSans-Bold" if bold else "DejaVuSans"


def sign_pdf(shop: dict, url: str, size: str = "letter") -> bytes:
    """A tall ticket: the shop's color and reward above, a torn edge, then the code to scan."""
    if reason := problem(shop):
        raise Refused(422, "bad_sign", reason)
    width, height = SIZES[size]
    unit = width / 100
    margin = 8 * unit
    out = io.BytesIO()
    page = Canvas(out, pagesize=(width, height), pageCompression=1)
    page.setTitle(f"{shop['name']} loyalty sign")
    seam = height * .47
    ink = text_on(shop["color"])
    page.drawImage(ImageReader(_top(shop, (height - seam) / width)), 0, seam, width, height - seam)
    page.setFillColorRGB(1, 1, 1)
    for x in (0, width):
        page.circle(x, seam, 3.2 * unit, stroke=0, fill=1)
    page.setFillColorRGB(*_rgb(shop["color"]))
    dots = 44
    for n in range(dots + 1):
        page.circle(6 * unit + n * (width - 12 * unit) / dots, seam - 1.1 * unit, .32 * unit, stroke=0, fill=1)

    def block(text, x, room, points, max_lines, color, bold=True, top=None, bottom=None, leading=1.04):
        """Set text from its top edge down, or from its bottom edge up. Returns the far edge."""
        font = _font(text, bold)
        points, lines = _fit(text, font, points, room, max_lines)
        step = points * leading
        first = top - points * .76 if top is not None else bottom + points * .22 + step * (len(lines) - 1)
        page.setFillColorRGB(*_rgb(color))
        page.setFont(font, points)
        for n, line in enumerate(lines):
            page.drawString(x, first - n * step, line)
        return first - (len(lines) - 1) * step - points * .24 if top is not None else first + points * .76

    if shop["kind"] == "points":
        prize = shop["prizes"][0]
        rate = f"{shop['points_per_dollar']} point{'s' if shop['points_per_dollar'] > 1 else ''} per $1"
        headline, detail = "Earn points", f"{rate}. {prize['name']} at {prize['cost']:,} points"
    else:
        headline, detail = shop["reward"], f"after {shop['goal']} visits"
    full = width - 2 * margin
    y = block(detail, margin, full, 4.6 * unit, 2, ink, bottom=seam + 7 * unit, leading=1.2)
    # Sized so the tallest headline still clears the shop's name.
    points, most = (14.5 * unit, 2) if len(headline) <= 30 else (10 * unit, 3)
    block(headline, margin, full, points, most, ink, bottom=y + 2.6 * unit, leading=.98)
    top = height - margin
    if shop.get("logo"):
        side = 13 * unit
        page.drawImage(ImageReader(io.BytesIO(shop["logo"])), margin, top - side, side, side,
                       preserveAspectRatio=True, mask="auto")
        block(shop["name"], margin + side + 3 * unit, full - side - 3 * unit, 4.8 * unit, 2, ink, top=top - 4 * unit)
    else:
        side = BADGE * unit
        steps, scale = marks.steps(shop["mark"]), side * .55 / marks.BOX
        shape = page.beginPath()
        for command, n in steps:
            at = [margin + side / 2 + (v - marks.BOX / 2) * scale if k % 2 == 0 else top - side / 2 - (v - marks.BOX / 2) * scale for k, v in enumerate(n)]
            {"M": shape.moveTo, "L": shape.lineTo, "C": shape.curveTo, "Z": lambda *_: shape.close()}[command](*at)
        page.setFillColorRGB(*_rgb(glyph(shop)))
        page.drawPath(shape, stroke=0, fill=1, fillMode=0)
        block(shop["name"], margin + side + 3 * unit, full - side - 3 * unit, 5.4 * unit, 2, ink, top=top - 3.4 * unit)

    modules = _matrix(url)
    # Four clear modules on every side, or some phones won't pick it up.
    foot = margin + 5 * unit
    cell = min(48 * unit / len(modules), (seam - 2 * unit - foot) / (len(modules) + 8))
    side = cell * len(modules)
    left, code_top = max(margin, 4 * cell), (seam - 2 * unit + foot + side) / 2
    page.setFillColorRGB(0, 0, 0)
    for row_index, row in enumerate(modules):
        for column, dark in enumerate(row):
            if dark:  # The slight overlap avoids hairline gaps when printed.
                page.rect(left + column * cell, code_top - (row_index + 1) * cell,
                          cell * 1.02, cell * 1.02, stroke=0, fill=1)
    x = left + side + 4 * cell + unit
    room = width - margin - x
    y = block("Scan to get your card", x, room, 6.4 * unit, 4, "#14140f", top=code_top)
    block("Point your phone’s camera at the code. It’s free, with no app to install.", x, room, 3 * unit, 7, "#4a4a44",
          bold=False, top=y - 3 * unit, leading=1.35)
    block(url.removeprefix("https://"), margin, full, 2.6 * unit, 2, "#4a4a44", bold=False, bottom=margin * .8, leading=1.3)
    page.showPage()
    page.save()
    return out.getvalue()
