"""Shops that ask for a card from the home page."""
import re

from . import shops
from .auth import clean_email
from .db import Refused, one, rows

CARD = ("name", "reward", "goal", "scene", "seed", "color", "color2", "color3", "glass", "accent", "shape", "mark")


def reach(text: str) -> str:
    """An email address or a phone number, whichever they gave."""
    text = " ".join(text.split())
    if "@" in text:
        return clean_email(text)
    if not re.fullmatch(r"\+?[0-9()][0-9 ().-]{5,24}", text) or len(re.sub(r"\D", "", text)) < 7:
        raise Refused(422, "bad_contact", "Enter an email address or a phone number.")
    return text


def add(db, data: dict):
    contact, card = reach(data["contact"]), shops.clean(db, {key: data[key] for key in CARD})
    # Sending again replaces the earlier card instead of filling the list.
    db.execute("DELETE FROM leads WHERE contact=%s AND lower(name)=lower(%s)", (contact, card["name"]))
    db.execute(f"INSERT INTO leads(contact, {', '.join(CARD)}) VALUES (%s{', %s' * len(CARD)})",
               [contact] + [card[key] for key in CARD])


def waiting(db) -> list:
    return rows(db, "SELECT * FROM leads ORDER BY id DESC LIMIT 200")


def close(db, lead_id: int):
    if not one(db, "DELETE FROM leads WHERE id=%s RETURNING id", (lead_id,)):
        raise Refused(404, "no_lead", "Someone already took that request off the list.")
