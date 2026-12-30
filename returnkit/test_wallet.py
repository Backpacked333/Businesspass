"""Local fixtures only. Tests neither require nor contact a real issuer."""
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import wallet

if wallet.x509 and wallet.jwt and wallet.Image:
    from wallet import NameOID, hashes, jwt, pkcs12, pkcs7, rsa, serialization, x509, Image

CARD = dict(slug="juniper", name="Juniper Coffee", member="P2C3ABCDEF64",
            stamps=3, goal=8, rewards=1, reward="Free coffee", visits=11)


class TestNoCredentials(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_disabled(self):
        self.assertEqual(wallet.available(), {"apple": False, "google": False})
        for fn in (wallet.issue_apple, wallet.issue_google):
            with self.assertRaises(wallet.WalletError):
                fn(CARD)


@unittest.skipUnless(wallet.x509 and wallet.jwt and wallet.Image, "Install requirements-wallet.txt")
class TestSigning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.key = rsa.generate_private_key(65537, 2048)
        ca_key = rsa.generate_private_key(65537, 2048)
        ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Offline test CA")])
        cls.pass_id = "pass.test.juniper"
        subject = x509.Name([x509.NameAttribute(NameOID.USER_ID, cls.pass_id),
                             x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "TESTTEAM00")])
        now = dt.datetime.now(dt.timezone.utc)

        def cert(name, key, ca):
            return (x509.CertificateBuilder().subject_name(name).issuer_name(ca_name)
                    .public_key(key.public_key()).serial_number(x509.random_serial_number())
                    .not_valid_before(now - dt.timedelta(minutes=1))
                    .not_valid_after(now + dt.timedelta(days=1))
                    .add_extension(x509.BasicConstraints(ca=ca, path_length=None), True)
                    .sign(ca_key, hashes.SHA256()))

        cls.ca = cert(ca_name, ca_key, True)
        cls.leaf = cert(subject, cls.key, False)
        pwd = secrets.token_hex(16).encode()
        (cls.root / "pw").write_bytes(pwd + b"\n")
        (cls.root / "ca.cer").write_bytes(cls.ca.public_bytes(serialization.Encoding.DER))
        (cls.root / "sign.p12").write_bytes(pkcs12.serialize_key_and_certificates(
            b"pilot", cls.key, cls.leaf, [], serialization.BestAvailableEncryption(pwd)))
        cls.email = "pilot@example.iam.gserviceaccount.com"
        (cls.root / "test.json").write_text(json.dumps({
            "type": "service_account", "client_email": cls.email,
            "private_key": cls.key.private_bytes(serialization.Encoding.PEM,
                                                serialization.PrivateFormat.PKCS8,
                                                serialization.NoEncryption()).decode()
        }))
        cls.env = {
            "RETURNKIT_JUNIPER_APPLE_P12": str(cls.root / "sign.p12"),
            "RETURNKIT_JUNIPER_APPLE_PASSWORD_FILE": str(cls.root / "pw"),
            "RETURNKIT_JUNIPER_APPLE_WWDR": str(cls.root / "ca.cer"),
            "RETURNKIT_JUNIPER_APPLE_PASS_ID": cls.pass_id,
            "RETURNKIT_JUNIPER_GOOGLE_SERVICE_ACCOUNT": str(cls.root / "test.json"),
            "RETURNKIT_JUNIPER_GOOGLE_CLASS_ID": "1234556677.juniper",
        }

    def setUp(self):
        overrides = patch.dict(os.environ, self.env, clear=True)
        overrides.start()
        self.addCleanup(overrides.stop)

    def test_isolation(self):
        self.assertEqual(wallet.available(), dict(apple=True, google=True))
        self.assertEqual(wallet.available("forma"), dict(apple=False, google=False))
        for fn in (wallet.issue_apple, wallet.issue_google):
            with self.assertRaises(wallet.WalletError):
                fn(dict(CARD, slug="forma"))
            with self.assertRaises(wallet.WalletError):
                fn(dict(CARD, member="invalid member"))

    def test_incorrect_configuration(self):
        os.environ["RETURNKIT_JUNIPER_APPLE_PASS_ID"] = "pass.test.forma"
        os.environ["RETURNKIT_JUNIPER_GOOGLE_CLASS_ID"] = "bad"
        self.assertFalse(any(wallet.available("juniper").values()))
        for fn in (wallet.issue_apple, wallet.issue_google):
            with self.assertRaises(wallet.WalletError):
                fn(CARD)

    def test_google(self):
        url = wallet.issue_google(CARD)
        self.assertTrue(url.startswith("https://pay.google.com/gp/v/save/"))
        token = url.split("/")[-1]
        self.assertLess(len(token), 1800)
        claims = jwt.decode(token, self.key.public_key(), algorithms=["RS256"],
                            audience="google", issuer=self.email)
        self.assertEqual(claims["typ"], "savetowallet")
        obj, = claims["payload"]["loyaltyObjects"]
        self.assertEqual(obj["id"], "1234556677.returnkit_juniper_" + CARD["member"])
        self.assertEqual(obj["classId"], "1234556677.juniper")
        self.assertEqual(obj["barcode"]["value"], CARD["member"])
        self.assertEqual(obj["loyaltyPoints"]["balance"]["string"], "3/8")

    def test_apple(self):
        with ZipFile(io.BytesIO(wallet.issue_apple(CARD))) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            self.assertEqual(set(bundle.namelist()), set(manifest) | {"signature", "manifest.json"})
            for name, digest in manifest.items():
                self.assertEqual(hashlib.sha1(bundle.read(name)).hexdigest(), digest)
            for name, px in (("icon.png", 29), ("icon@2x.png", 58), ("icon@3x.png", 87)):
                with Image.open(io.BytesIO(bundle.read(name))) as icon:
                    self.assertEqual(icon.size, (px, px))
            data = json.loads(bundle.read("pass.json"))
            self.assertNotIn("locations", data)
            self.assertEqual(data["passTypeIdentifier"], self.pass_id)
            self.assertEqual(data["teamIdentifier"], "TESTTEAM00")
            self.assertEqual(data["barcodes"][0]["message"], CARD["member"])
            self.assertEqual(data["serialNumber"], "juniper-" + CARD["member"])
            self.assertCountEqual(pkcs7.load_der_pkcs7_certificates(bundle.read("signature")),
                                  [self.ca, self.leaf])

    def test_optional_location(self):
        os.environ["RETURNKIT_JUNIPER_APPLE_LOCATION"] = "40.81,-73.96"
        with ZipFile(io.BytesIO(wallet.issue_apple(CARD))) as bundle:
            self.assertEqual(json.loads(bundle.read("pass.json"))["locations"][0]["longitude"], -73.96)
        os.environ["RETURNKIT_JUNIPER_APPLE_LOCATION"] = "91,180"
        self.assertFalse(wallet.available("juniper")["apple"])

    @unittest.skipUnless(shutil.which("openssl"), "Install OpenSSL to verify detached signature")
    def test_cms_signature_against_fixture_ca(self):
        with ZipFile(io.BytesIO(wallet.issue_apple(CARD))) as bundle:
            for name in ("signature", "manifest.json"):
                (self.root / name).write_bytes(bundle.read(name))
        (self.root / "ca.pem").write_bytes(self.ca.public_bytes(serialization.Encoding.PEM))
        subprocess.run([shutil.which("openssl"), "cms", "-verify", "-binary", "-inform", "DER",
                        "-in", "signature", "-content", "manifest.json", "-CAfile", "ca.pem",
                        "-purpose", "any"], cwd=self.root, check=True, capture_output=True)


if __name__ == "__main__":
    unittest.main()
