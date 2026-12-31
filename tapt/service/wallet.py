"""Wallet passes: who may have one, issuing it, and what it shows.

A pass is always drawn from the current balance. Only its identity is stored.
"""
import datetime as dt
import hashlib
import io
import json
import secrets
from html import escape
from zipfile import ZIP_DEFLATED, ZipFile

import jwt
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.serialization import pkcs7

from . import art, config, issuers, ledger
from .db import Refused, one, rows
from .look import shades

SAVE = "https://pay.google.com/gp/v/save/"
APPLE_TYPE = "application/vnd.apple.pkpass"


# --- who may have one ------------------------------------------------------------

# Apple and Google both require their own button artwork. See docs/RUNBOOK.md for where to get it.
BADGES = sorted(file.stem for file in (config.ROOT / "static" / "wallet").glob("*.svg"))


def missing(shop: dict) -> str:
    """What a shop still has to fill in. Apple requires contact details on every pass."""
    if not shop["address"]:
        return "Add the shop’s address."
    if not shop["phone"] and not shop["contact_email"]:
        return "Add a phone number or email for customers."
    return ""


def offered(db, shop: dict) -> dict:
    """Which buttons the customer's page shows."""
    ready = shop["wallet"] and shop["status"] == "active" and not missing(shop)
    return {platform: bool(ready and issuers.for_shop(db, platform, shop["id"])) for platform in ("apple", "google")}


def saved(db, shop_id: int) -> int:
    """Members with a pass on a phone."""
    return one(db, """SELECT count(DISTINCT p.member_id)::int AS n FROM wallet_passes p
        WHERE p.shop_id=%s AND p.void_at IS NULL AND (p.saved OR EXISTS (
            SELECT 1 FROM wallet_devices d WHERE d.pass_id = p.id))""", (shop_id,))["n"]


def issue(db, platform: str, shop: dict, member: dict) -> str:
    """The serial of this member's current pass, making one if needed."""
    if not offered(db, shop)[platform]:
        raise Refused(404, "no_wallet", "Wallet cards aren’t available for this shop right now.")
    # The same lock a stamp takes. If staff replaced the card while we waited, this phone holds the lost one,
    # and the pass now belongs to someone else.
    asked, member = member["code"], one(db, "SELECT * FROM members WHERE id=%s FOR UPDATE", (member["id"],))
    if member["code"] != asked:
        raise Refused(404, "no_card", "This card was replaced.")
    row = one(db, "SELECT serial FROM wallet_passes WHERE member_id=%s AND platform=%s AND void_at IS NULL",
              (member["id"], platform))
    if row:
        return row["serial"]
    issuer = issuers.for_shop(db, platform, shop["id"])
    return one(db, """INSERT INTO wallet_passes(shop_id, member_id, issuer_id, platform, serial, token)
                      VALUES (%s,%s,%s,%s,%s,%s) RETURNING serial""",
               (shop["id"], member["id"], issuer["id"], platform, secrets.token_hex(16), secrets.token_urlsafe(24)))["serial"]


def load(db, where: str, args: tuple) -> list[dict]:
    """Everything needed to draw passes: each with its shop, card, rewards and issuer.

    The passes stay locked, so replacing a card has to wait. Otherwise a pass read as current could be drawn with
    the code its member got a moment later.
    """
    found = rows(db, f"SELECT p.* FROM wallet_passes p WHERE {where} ORDER BY p.id FOR UPDATE", args)

    def fetch(table, key):
        return {row["id"]: row for row in rows(db, f"SELECT * FROM {table} WHERE id = ANY(%s)",
                                               ([row[key] for row in found],))} if found else {}

    shops, members, signers = fetch("shops", "shop_id"), fetch("members", "member_id"), fetch("wallet_issuers", "issuer_id")
    offers = {shop_id: ledger.prizes(db, shop_id) for shop_id in shops}
    return [{**row, "shop": shops[row["shop_id"]], "prizes": offers[row["shop_id"]], "issuer": signers[row["issuer_id"]],
             # A void pass must never carry the member's new code, so it isn't even loaded.
             "card": None if row["void_at"] else ledger.card(members[row["member_id"]], shops[row["shop_id"]])}
            for row in found]


# --- what it says ----------------------------------------------------------------

def _count(number: int, word: str) -> str:
    return f"{number:,} {word}{'' if number == 1 else 's'}"


def status(entry: dict) -> tuple[str, str]:
    """A small label and the line under it. The line is also what a phone shows when it changes."""
    shop, card = entry["shop"], entry["card"]
    if card is None:
        return "Card replaced", "Use your new card"
    if shop["status"] != "active":
        return shop["name"], "Paused right now"
    if shop["kind"] == "points":
        within = [prize for prize in entry["prizes"] if prize["cost"] <= card["points"]]
        if within:
            return "Show this at checkout", f"{within[-1]['name']} ready"
        following = entry["prizes"][0]
        return following["name"], f"{_count(following['cost'] - card['points'], 'point')} to go"
    if card["rewards"]:
        return "Show this at checkout", (f"{shop['reward']} ready" if card["rewards"] == 1 else
                                         f"{card['rewards']} rewards ready")
    left = shop["goal"] - card["stamps"]  # None are left if the shop just lowered its goal.
    return shop["reward"], f"{_count(left, 'stamp')} to go" if left else "Yours with your next stamp"


def _balance(entry: dict) -> tuple[str, str]:
    card = entry["card"]
    if card is None:
        return ("Points" if entry["shop"]["kind"] == "points" else "Stamps"), "–"
    if entry["shop"]["kind"] == "points":
        return "Points", f"{card['points']:,}"
    return "Stamps", f"{card['stamps']}/{card['goal']}"


def _how(entry: dict) -> str:
    shop = entry["shop"]
    if shop["kind"] == "points":
        listed = "\n".join(f"{prize['name']}: {_count(prize['cost'], 'point')}" for prize in entry["prizes"])
        return f"Earn {_count(shop['points_per_dollar'], 'point')} for each $1 you spend.\n{listed}"
    return f"Get a stamp each visit. {_count(shop['goal'], 'stamp')} earns: {shop['reward']}."


def _links(shop: dict) -> list[tuple[str, str]]:
    return [(label, shop[key]) for key, label in (("menu_url", "See the menu"), ("review_url", "Leave a Google review"),
            ("instagram_url", "Instagram"), ("link_url", shop["link_label"])) if shop[key]]


def _spaced(code: str) -> str:
    return " ".join(code[i:i + 4] for i in range(0, len(code), 4))


# --- Apple -----------------------------------------------------------------------

def _rgb(color: str) -> str:
    return "rgb({}, {}, {})".format(*(int(color[i:i + 2], 16) for i in (1, 3, 5)))


def _json(data) -> bytes:
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def apple_fields(entry: dict, site: str) -> dict:
    """pass.json"""
    shop, issuer, card = entry["shop"], entry["issuer"], entry["card"]
    colors = shades(shop)
    heading, line = status(entry)
    said = {"key": "status", "label": heading.upper(), "value": line}
    if not entry["quiet"]:
        said["changeMessage"] = "%@"  # Without this the pass updates and the phone stays silent.
    name, balance = _balance(entry)
    back = [{"key": "how", "label": "How it works", "value": _how(entry)}]
    if card:
        address = f"{site}/s/{shop['slug']}#{card['code']}"
        back.append({"key": "web", "label": "Your card on the web", "value": address,
                     "attributedValue": f'<a href="{escape(address)}">Open my card</a>. Keep this link private.'})
    else:
        back.append({"key": "replaced", "label": "This card was replaced",
                     "value": "It no longer works, and your balance is safe on your new card. You can remove this one."})
    back += [{"key": f"contact-{key}", "label": label_, "value": shop[key]} for key, label_ in
             (("address", "Address"), ("phone", "Phone"), ("contact_email", "Email")) if shop[key]]
    back += [{"key": f"link{n}", "label": label_, "value": url, "attributedValue": f'<a href="{escape(url)}">{escape(label_)}</a>'}
             for n, (label_, url) in enumerate(_links(shop))]
    back.append({"key": "by", "label": "Loyalty card by", "value": config.product()})
    result = {
        "formatVersion": 1, "passTypeIdentifier": issuer["identifier"], "teamIdentifier": issuer["team"],
        "serialNumber": entry["serial"], "authenticationToken": entry["token"], "webServiceURL": f"{site}/wallet/apple",
        "organizationName": shop["name"], "description": f"{shop['name']} loyalty card",
        # A wide logo or the shop's lettering already says the name.
        **({"logoText": shop["name"]} if shop["logo_tag"] and not shop["logo_wide"] else {}),
        "backgroundColor": _rgb(colors.ground), "foregroundColor": _rgb(colors.ink), "labelColor": _rgb(colors.soft),
        "sharingProhibited": True,
        "storeCard": {"headerFields": [{"key": "balance", "label": name.upper(), "value": balance}],
                      "secondaryFields": [said], "backFields": back}}
    if card is None:
        return result | {"voided": True}
    result["barcodes"] = [{"format": "PKBarcodeFormatQR", "message": card["code"], "messageEncoding": "iso-8859-1",
                           "altText": _spaced(card["code"])}]
    if shop["latitude"] is not None:
        result["locations"] = [{"latitude": shop["latitude"], "longitude": shop["longitude"],
                                "relevantText": f"{line} at {shop['name']}" if line.endswith("ready") else f"Your {shop['name']} card"}]
    return result


def apple_pass(entry: dict, site: str) -> bytes:
    """A signed .pkpass file."""
    shop = entry["shop"]
    logo = bytes(shop["logo"]) if shop["logo"] else None
    look = art.look(shop, entry["prizes"])
    filled = art.progress(shop, entry["prizes"], entry["card"]) if entry["card"] else (0, 0)
    files = {"pass.json": _json(apple_fields(entry, site))}
    for scale, suffix in ((1, ""), (2, "@2x"), (3, "@3x")):
        files[f"icon{suffix}.png"] = art.square(look, None if shop["logo_wide"] else logo, 29 * scale, .1)
        files[f"strip{suffix}.png"] = art.strip(look, *filled, art.STRIP, scale / 3)
        files[f"logo{suffix}.png"] = art.wordmark(logo, scale) if logo else art.title(look, scale)
    signer = issuers.apple(entry["issuer"])
    # Apple prescribes SHA-1 for this list of files. The signature over it uses SHA-256.
    manifest = _json({name: hashlib.sha1(data).hexdigest() for name, data in files.items()})
    files["manifest.json"] = manifest
    files["signature"] = (pkcs7.PKCS7SignatureBuilder().set_data(manifest)
                          .add_signer(signer.certificate, signer.key, hashes.SHA256()).add_certificate(signer.authority)
                          .sign(serialization.Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature, pkcs7.PKCS7Options.Binary]))
    result = io.BytesIO()
    with ZipFile(result, "w", ZIP_DEFLATED) as package:
        for name, contents in files.items():
            package.writestr(name, contents)
    return result.getvalue()


# --- Google ----------------------------------------------------------------------

def class_id(entry: dict) -> str:
    return f"{entry['issuer']['identifier']}.shop-{entry['shop_id']}"


def object_id(entry: dict) -> str:
    return f"{entry['issuer']['identifier']}.card-{entry['serial']}"


def _text(value: str) -> dict:
    return {"defaultValue": {"language": "en-US", "value": value}}


def google_class(entry: dict, site: str) -> dict:
    """What all of a shop's Google cards share."""
    shop = entry["shop"]
    tag = art.tag(shop, entry["prizes"])
    result = {
        "id": class_id(entry), "reviewStatus": "UNDER_REVIEW", "issuerName": shop["name"], "programName": f"{shop['name']} rewards",
        "programLogo": {"sourceUri": {"uri": f"{site}/wallet/logo/{shop['slug']}/{tag}.png"},
                        "contentDescription": _text(f"{shop['name']} logo")},
        "hexBackgroundColor": shop["color"], "countryCode": "US", "homepageUri": {"uri": f"{site}/s/{shop['slug']}", "description": shop["name"]},
        "multipleDevicesAndHoldersAllowedStatus": "ONE_USER_ALL_DEVICES",
        "textModulesData": [{"id": "how", "header": "How it works", "body": _how(entry)},
                            {"id": "contact", "header": "Contact", "body": "\n".join(filter(None, (
                                shop["address"], shop["phone"], shop["contact_email"])))}]}
    if shop["latitude"] is not None:
        result["merchantLocations"] = [{"latitude": shop["latitude"], "longitude": shop["longitude"]}]
    if links := _links(shop):
        result["linksModuleData"] = {"uris": [{"id": f"link{n}", "uri": url, "description": label}
                                              for n, (label, url) in enumerate(links)]}
    return result


def google_object(entry: dict, site: str) -> dict:
    """One member's card. It is always sent whole, so anything left out here disappears from the phone."""
    shop, card = entry["shop"], entry["card"]
    heading, line = status(entry)
    name, balance = _balance(entry)
    result = {"id": object_id(entry), "classId": class_id(entry), "state": "ACTIVE" if card else "EXPIRED",
              "loyaltyPoints": {"label": name, "balance": {"string": balance}},
              "textModulesData": [{"id": "status", "header": heading, "body": line}]}
    if not card:
        return result
    filled, reached = art.progress(shop, entry["prizes"], card)
    return result | {
        "accountId": _spaced(card["code"]),
        "barcode": {"type": "QR_CODE", "value": card["code"], "alternateText": _spaced(card["code"])},
        "heroImage": {"sourceUri": {"uri": f"{site}/wallet/art/{shop['slug']}/{art.tag(shop, entry['prizes'])}/{filled}-{reached}.png"},
                      "contentDescription": _text(f"{balance} {name.lower()}")},
        "linksModuleData": {"uris": [{"id": "web", "uri": f"{site}/s/{shop['slug']}#{card['code']}", "description": "Your card on the web"}]}}


def google_link(entry: dict) -> str:
    """Google's save page for a card it already holds."""
    signer = issuers.google(entry["issuer"])
    claims = {"iss": signer.email, "aud": "google", "typ": "savetowallet", "origins": [],
              "iat": int(dt.datetime.now(dt.timezone.utc).timestamp()),
              "payload": {"loyaltyObjects": [{"id": object_id(entry), "classId": class_id(entry)}]}}
    return SAVE + jwt.encode(claims, signer.key, algorithm="RS256")
