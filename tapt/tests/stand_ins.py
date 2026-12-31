"""Stand-ins for Apple and Google, so the whole Wallet journey runs without an account.

Apple's push service is a real HTTP/2 server that demands the pass's own
certificate. Google's checks the signed sign-in and keeps classes and objects.
"""
import base64
import datetime as dt
import hashlib
import io
import json
import re
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

import h2.config
import h2.connection
import h2.events
import jwt
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from service import courier, issuers

DAY = dt.timedelta(days=1)
PEM, DER = serialization.Encoding.PEM, serialization.Encoding.DER


def _name(*parts):
    return x509.Name([x509.NameAttribute(oid, value) for oid, value in parts])


class Authority:
    """Issues certificates the way Apple's website does."""

    def __init__(self):
        self.key = rsa.generate_private_key(65537, 2048)
        self.name = _name((NameOID.COMMON_NAME, "Test authority"))
        self.certificate = self._sign(self.name, self.key.public_key(), 30 * DAY, authority=True)

    def _sign(self, subject, key, life, authority=False, host=None):
        now = dt.datetime.now(dt.timezone.utc)
        build = (x509.CertificateBuilder().subject_name(subject).issuer_name(self.name).public_key(key)
                 .serial_number(x509.random_serial_number()).not_valid_before(min(now, now + life) - DAY)
                 .not_valid_after(now + life).add_extension(x509.BasicConstraints(ca=authority, path_length=None), True)
                 .add_extension(x509.SubjectKeyIdentifier.from_public_key(key), False)
                 .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(self.key.public_key()), False)
                 .add_extension(x509.KeyUsage(True, False, False, False, False, authority, authority, False, False), True))
        if host:
            import ipaddress
            build = build.add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(host))]), False)
        return build.sign(self.key, hashes.SHA256())

    def pass_certificate(self, request: str, identifier="pass.com.example.cards", team="TESTTEAM00", life=365 * DAY) -> bytes:
        """What Apple returns for an uploaded request."""
        asked = x509.load_pem_x509_csr(request.encode())
        assert asked.is_signature_valid
        return self._sign(_name((NameOID.USER_ID, identifier), (NameOID.COMMON_NAME, f"Pass Type ID: {identifier}"),
                                (NameOID.ORGANIZATIONAL_UNIT_NAME, team)), asked.public_key(), life).public_bytes(DER)


class Apns:
    """One push service on a local port. `answers` maps a push token to (status, reason)."""

    def __init__(self, authority: Authority):
        self.pushes, self.answers, self.hook = [], {}, None
        self.folder = tempfile.TemporaryDirectory()
        key = rsa.generate_private_key(65537, 2048)
        certificate = authority._sign(_name((NameOID.COMMON_NAME, "127.0.0.1")), key.public_key(), DAY, host="127.0.0.1")
        root = Path(self.folder.name)
        (root / "server.pem").write_bytes(certificate.public_bytes(PEM) + key.private_bytes(
            PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        (root / "ca.pem").write_bytes(authority.certificate.public_bytes(PEM))
        self.ca = str(root / "ca.pem")
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(root / "server.pem")
        self.context.load_verify_locations(self.ca)
        self.context.verify_mode = ssl.CERT_REQUIRED
        self.context.set_alpn_protocols(["h2"])
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.url = f"https://127.0.0.1:{self.listener.getsockname()[1]}"
        threading.Thread(target=self._accept, daemon=True).start()

    def close(self):
        self.listener.close()
        self.folder.cleanup()

    def trust(self) -> ssl.SSLContext:
        return ssl.create_default_context(cafile=self.ca)

    def _accept(self):
        while True:
            try:
                raw, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(raw,), daemon=True).start()

    def _serve(self, raw):
        try:
            with self.context.wrap_socket(raw, server_side=True) as sock:
                subject = dict(part[0] for part in sock.getpeercert()["subject"])
                wire = h2.connection.H2Connection(h2.config.H2Configuration(client_side=False, header_encoding="utf-8"))
                wire.initiate_connection()
                sock.sendall(wire.data_to_send())
                waiting = {}
                while data := sock.recv(65536):
                    for event in wire.receive_data(data):
                        if isinstance(event, h2.events.RequestReceived):
                            waiting[event.stream_id] = [dict(event.headers), b""]
                        elif isinstance(event, h2.events.DataReceived):
                            waiting[event.stream_id][1] += event.data
                            wire.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
                        elif isinstance(event, h2.events.StreamEnded):
                            self._answer(wire, event.stream_id, *waiting.pop(event.stream_id), subject)
                    sock.sendall(wire.data_to_send())
        except (OSError, ssl.SSLError):
            pass

    def _answer(self, wire, stream, headers, body, subject):
        token = headers[":path"].removeprefix("/3/device/")
        status, reason = self.answers.get(token, (200, ""))
        if headers["apns-topic"] != subject["userId"]:
            status, reason = 400, "TopicDisallowed"
        self.pushes.append({"token": token, "body": body, **headers})
        if self.hook:
            self.hook(token)
        reply = json.dumps({"reason": reason}).encode() if reason else b""
        wire.send_headers(stream, [(":status", str(status))], end_stream=not reply)
        if reply:
            wire.send_data(stream, reply, end_stream=True)


class Google:
    """The parts of Google's sign-in and Wallet service that we call."""

    def __init__(self, email="tapt@example.iam.gserviceaccount.com", issuer="3388000000012345678"):
        self.key, self.email, self.issuer = rsa.generate_private_key(65537, 2048), email, issuer
        self.reset()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _any(self):
                raw = self.rfile.read(int(self.headers.get("content-length", 0)))
                status, body = outer.answer(self.command, urlsplit(self.path), raw, self.headers.get("authorization", ""))
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = _any

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def reset(self):
        self.classes, self.objects, self.messages, self.calls = {}, {}, [], []
        self.saved, self.fail, self.quota, self.hook = set(), {}, 3, None

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    @property
    def file(self) -> str:
        return json.dumps({"type": "service_account", "client_email": self.email, "token_uri": "https://elsewhere.example/",
                           "private_key": self.key.private_bytes(PEM, serialization.PrivateFormat.PKCS8,
                                                                 serialization.NoEncryption()).decode()})

    def answer(self, method, url, raw, authorization):
        if url.path == "/token":
            claims = jwt.decode(parse_qs(raw.decode())["assertion"][0], self.key.public_key(), algorithms=["RS256"],
                                audience=courier.GOOGLE_TOKEN)
            assert claims["iss"] == self.email and claims["scope"] == courier.SCOPE
            return (self.fail["token"], {}) if "token" in self.fail else (200, {"access_token": "good", "expires_in": 3600})
        if authorization != "Bearer good":
            return 401, {}
        kind, _, rest = url.path.removeprefix("/v1/").partition("/")
        self.calls.append((method, kind, rest))
        if kind in self.fail:
            return self.fail[kind], {}
        if self.hook:
            self.hook(method, kind)
        if method == "GET":
            return (200 if parse_qs(url.query)["issuerId"] == [self.issuer] else 403), {}
        body, store = json.loads(raw), self.classes if kind == "loyaltyClass" else self.objects
        if rest.endswith("/addMessage"):
            name = rest.removesuffix("/addMessage")
            if sum(told == name for told, _ in self.messages) >= self.quota:
                return 429, {"error": {"message": "QuotaExceededException"}}
            self.messages.append((name, body["message"]))
            return 200, {}
        if not re.fullmatch(rf"{self.issuer}\.[A-Za-z0-9._-]+", body["id"]):
            return 400, {}
        if kind == "loyaltyObject" and body["classId"] not in self.classes:
            return 400, {}
        if method == "PUT" and rest not in store:
            return 404, {}
        if method == "POST" and body["id"] in store:
            return 409, {}
        store[body["id"]] = body
        return 200, body | ({"hasUsers": True} if body["id"] in self.saved else {})


class Phone:
    """An iPhone holding one pass. It checks each download as Wallet would."""

    def __init__(self, web, authority: Authority, push_token: str, device="d1e2v3"):
        self.http, self.authority, self.push_token, self.device = web.http, authority, push_token, device
        self.tag, self.modified = "", None

    def add(self, path):
        response = self.http.get(path)
        assert response.status_code == 200, (response.status_code, response.headers)
        assert response.headers["content-type"] == "application/vnd.apple.pkpass"
        self.open(response.content)
        return self

    def open(self, raw: bytes):
        with ZipFile(io.BytesIO(raw)) as package:
            self.files = {name: package.read(name) for name in package.namelist()}
        listed = json.loads(self.files["manifest.json"])
        assert set(self.files) == set(listed) | {"manifest.json", "signature"}
        for name, digest in listed.items():
            assert hashlib.sha1(self.files[name]).hexdigest() == digest
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("manifest.json", "signature"):
                (root / name).write_bytes(self.files[name])
            (root / "ca.pem").write_bytes(self.authority.certificate.public_bytes(PEM))
            subprocess.run([shutil.which("openssl"), "cms", "-verify", "-binary", "-inform", "DER", "-in", "signature",
                            "-content", "manifest.json", "-CAfile", "ca.pem", "-purpose", "any"], cwd=root, check=True,
                           capture_output=True)
        self.data = json.loads(self.files["pass.json"])

    @property
    def headers(self):
        return {"Authorization": f"ApplePass {self.data['authenticationToken']}"}

    @property
    def base(self):
        return urlsplit(self.data["webServiceURL"]).path + "/v1"

    @property
    def place(self):
        return f"{self.base}/devices/{self.device}/registrations/{self.data['passTypeIdentifier']}"

    def register(self, **headers):
        return self.http.post(f"{self.place}/{self.data['serialNumber']}", json={"pushToken": self.push_token},
                              headers=self.headers | headers).status_code

    def unregister(self):
        return self.http.delete(f"{self.place}/{self.data['serialNumber']}", headers=self.headers).status_code

    def ask(self):
        """Which passes changed since we last asked?"""
        response = self.http.get(self.place, params={"passesUpdatedSince": self.tag} if self.tag else None)
        if response.status_code == 204:
            return []
        assert response.status_code == 200
        self.tag = response.json()["lastUpdated"]
        return response.json()["serialNumbers"]

    def fetch(self):
        """Download the pass again. Returns False when nothing changed."""
        response = self.http.get(f"{self.base}/passes/{self.data['passTypeIdentifier']}/{self.data['serialNumber']}",
                                 headers=self.headers | ({"If-Modified-Since": self.modified} if self.modified else {}))
        if response.status_code == 304:
            return False
        assert response.status_code == 200, response.text
        self.modified = response.headers["last-modified"]
        self.open(response.content)
        return True

    def pushed(self):
        """React to a push as iOS does."""
        return self.data["serialNumber"] in self.ask() and self.fetch()

    def says(self, key="status"):
        card = self.data["storeCard"]
        return next(f["value"] for group in card.values() for f in group if f["key"] == key)


class World:
    """Both stand-ins, wired in place of the real services."""

    def __init__(self):
        self.authority = Authority()
        self.apns, self.google = Apns(self.authority), Google()
        self.patches = [patch.object(issuers, "authorities", lambda: [self.authority.certificate]),
                        patch.object(courier, "trust", self.apns.trust), patch.object(courier, "APNS", self.apns.url),
                        patch.object(courier, "GOOGLE", f"{self.google.url}/v1"),
                        patch.object(courier, "GOOGLE_TOKEN", f"{self.google.url}/token")]

    def start(self):
        for each in self.patches:
            each.start()
        return self

    def reset(self):
        self.apns.pushes, self.apns.answers, self.apns.hook = [], {}, None
        self.google.reset()
        courier._tokens.clear()

    def stop(self):
        for each in self.patches:
            each.stop()
        self.apns.close()
        self.google.close()

    def connect_apple(self, web, shop=None, **certificate):
        where = {"shop": shop} if shop else {}
        request = web.post("/api/admin/wallet/apple/request", where)["file"]
        made = self.authority.pass_certificate(request, **certificate)
        return web.post("/api/admin/wallet/apple/certificate", {**where, "file": base64.b64encode(made).decode()})

    def connect_google(self, web, shop=None, status=200):
        return web.post("/api/admin/wallet/google", {**({"shop": shop} if shop else {}), "issuer": self.google.issuer,
                                                     "file": self.google.file}, status)
