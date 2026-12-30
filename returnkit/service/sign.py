"""QR images and the printable counter sign."""
import io
import unicodedata

from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.lib.pagesizes import A5, letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .config import ROOT
from .db import Refused

SIZES = {"letter": letter, "a5": A5}
for _name in ("DejaVuSans", "DejaVuSans-Bold"):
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


def text_on(color: str) -> str:
    """Black or white, whichever reads better. One of them always reaches 4.5:1."""
    light = _luminance(color)
    return "#ffffff" if 1.05 / (light + .05) >= (light + .05) / .05 else "#000000"


def problem(shop: dict) -> str:
    """Why a sign can't be printed, or an empty string. The font covers Latin, Greek and Cyrillic."""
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


def sign_pdf(shop: dict, url: str, size: str = "letter") -> bytes:
    if reason := problem(shop):
        raise Refused(422, "bad_sign", reason)
    width, height = SIZES[size]
    unit = width / 100
    out = io.BytesIO()
    page = Canvas(out, pagesize=(width, height), pageCompression=1)
    page.setTitle(f"{shop['name']} loyalty sign")
    band = height * .34
    page.setFillColorRGB(*_rgb(shop["color"]))
    page.rect(0, height - band, width, band, stroke=0, fill=1)

    def centered(text, y, font, points, max_lines, color):
        points, lines = _fit(text, font, points, width - 16 * unit, max_lines)
        page.setFillColorRGB(*_rgb(color))
        page.setFont(font, points)
        for line in lines:
            y -= points
            page.drawCentredString(width / 2, y, line)
            y -= points * .22
        return y

    ink = text_on(shop["color"])
    y = height - 6 * unit
    name = (shop["name"], "DejaVuSans-Bold", 8.4 * unit)
    if shop.get("logo"):
        side = 17 * unit
        page.drawImage(ImageReader(io.BytesIO(shop["logo"])), (width - side) / 2, y - side,
                       side, side, preserveAspectRatio=True, mask="auto")
        y -= side + 2 * unit
    else:
        points, lines = _fit(*name, width - 16 * unit, 2)
        y = height - band / 2 + len(lines) * points * .61
    centered(name[0], y, name[1], name[2], 2, ink)

    y = height - band - 4 * unit
    if shop["kind"] == "points":
        first = shop["prizes"][0]
        each = f"{shop['points_per_dollar']} point{'s' if shop['points_per_dollar'] > 1 else ''} per $1"
        headline, detail = "Earn points when you buy", f"{each}. {first['name']} at {first['cost']:,} points"
    else:
        headline, detail = shop["reward"], f"after {shop['goal']} visits"
    y = centered(headline, y, "DejaVuSans-Bold", 7 * unit, 2, "#000000")
    y = centered(detail, y - unit, "DejaVuSans", 4 * unit, 2, "#000000")
    footer = 16 * unit
    modules = _matrix(url)
    # Four clear modules on every side, or some phones won't pick it up.
    cell = min(48 * unit / len(modules), (y - footer) / (len(modules) + 8))
    side = cell * len(modules)
    left, top = (width - side) / 2, (y + footer + side) / 2
    page.setFillColorRGB(0, 0, 0)
    for row_index, row in enumerate(modules):
        for column, dark in enumerate(row):
            if dark:  # The slight overlap avoids hairline gaps when printed.
                page.rect(left + column * cell, top - (row_index + 1) * cell,
                          cell * 1.02, cell * 1.02, stroke=0, fill=1)
    centered("Scan with your phone’s camera to join", footer, "DejaVuSans-Bold", 3.4 * unit, 1, "#000000")
    centered("No app to install. " + url.removeprefix("https://"), footer - 6.5 * unit,
             "DejaVuSans", 2.4 * unit, 2, "#444444")
    page.showPage()
    page.save()
    return out.getvalue()
