"""The lettering a shop without a logo can set its name in. static/card.css has the same faces."""
from functools import lru_cache

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from .config import ROOT

FACES = ("modern", "script", "retro", "classic", "poster", "vintage", "soft", "fine")
_FOLDER = ROOT / "service" / "fonts"
for _face in FACES:
    pdfmetrics.registerFont(TTFont(f"Lettering-{_face}", _FOLDER / "lettering" / f"{_face}.ttf"))


@lru_cache(maxsize=256)
def _covers(face: str, name: str) -> bool:
    known = pdfmetrics.getFont(f"Lettering-{face}").face.charToGlyph
    return all(ord(letter) in known for letter in name)


def face(lettering: str, name: str) -> str:
    """The font file for a name, or a plain one for a script the face doesn't have, such as Greek or Cyrillic."""
    return str(_FOLDER / "lettering" / f"{lettering}.ttf" if _covers(lettering, name) else _FOLDER / "DejaVuSans-Bold.ttf")


def printed(lettering: str, name: str) -> str:
    """The same choice, by the name the sign knows it by."""
    return f"Lettering-{lettering}" if _covers(lettering, name) else "DejaVuSans-Bold"
