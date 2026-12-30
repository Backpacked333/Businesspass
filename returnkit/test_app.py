"""Run: python3 -m unittest -v test_app.py. Uses a temporary database and loopback."""
import http.client
import json
import socket
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import uvicorn

import app


class LocalAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.db = Path(cls.temp.name) / "test.sqlite3"
        cls.pins = {"juniper": "011111", "forma": "822222"}
        api = app.create_app(cls.db, cls.pins)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        cls.port = sock.getsockname()[1]
        cfg = uvicorn.Config(api, log_level="error", proxy_headers=False, ws="none")
        server = uvicorn.Server(cfg)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()

        def cleanup():
            server.should_exit = True
            thread.join(timeout=5)
            sock.close()

        cls.addClassCleanup(cleanup)
        for _ in range(200):
            if server.started:
                return
            time.sleep(0.025)
        raise RuntimeError("Local test server failed to start")

    def setUp(self):
        self.cookies = {}
        # Never load a user's real issuer credentials or issue passes during tests.
        stub = patch.object(app, "wallet", None)
        stub.start()
        self.addCleanup(stub.stop)
        with app.sqlite3.connect(self.db) as db:
            db.execute("DELETE FROM events")
            db.execute("DELETE FROM members")
        db.close()

    def send(self, path, payload=None, status=200, headers=None):
        h = {"Cookie": "; ".join(self.cookies.values()), "Content-Type": "application/json"}
        h.update(headers or {})
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=8)
        try:
            conn.request("GET" if payload is None else "POST", path,
                         None if payload is None else json.dumps(payload), headers=h)
            response = conn.getresponse()
            raw = response.read()
            if isinstance(status, tuple):
                self.assertIn(response.status, status, (path, raw[:256]))
            else:
                self.assertEqual(response.status, status, (path, raw[:256]))
            cookie = response.getheader("Set-Cookie")
            if cookie:
                self.cookies[cookie.split("=")[0]] = cookie.split(";")[0]
            if response.getheader("Content-Type", "").startswith("application/json"):
                body = json.loads(raw)
                if response.status >= 400:
                    self.assertIsInstance(body["detail"], str)
                return body
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            self.assertEqual(response.getheader("Referrer-Policy"), "no-referrer")
            return response, raw
        finally:
            conn.close()

    def login(self, slug):
        self.send(f"/api/{slug}/login", {"pin": self.pins[slug]})

    def event(self, slug, code, receipt, action="visit", status=200):
        return self.send(f"/api/{slug}/event", {
            "action": action, "receipt": receipt, "member": code
        }, status)

    def test_access_and_tenants(self):
        self.send("/api/nonexistent", status=404)
        self.send("/api/juniper", status=403, headers={"Host": "foreign.example"})
        self.send("/api/juniper/join", {}, 403, {"Origin": "https://foreign.example"})
        self.send("/api/juniper/join", {"name": "Do not collect"}, 422)
        self.send("/api/forma/stats", status=401)
        self.send("/api/forma/login", {"pin": self.pins["juniper"]}, 401)
        code = self.send("/api/forma/join", {})["member"]
        self.assertRegex(code, "^[A-Z0-9]{12}$")
        self.login("juniper")
        self.assertTrue(self.send("/api/juniper")["staff"])
        self.assertFalse(self.send("/api/forma")["staff"])
        self.send(f"/api/juniper/members/{code}", status=404)
        self.event("juniper", code, "T1", status=404)
        self.event("forma", code, "T1", status=401)
        self.login("forma")
        self.event("forma", code, "T1")
        jun = self.send("/api/juniper/join", {})["member"]
        self.event("juniper", jun, "T1")
        self.send("/api/forma/logout", {})
        self.send("/api/forma/stats", status=401)
        self.assertTrue(self.send("/api/juniper")["staff"])

    def test_public_routes(self):
        if (app.ROOT / "index.html").is_file():
            _, page = self.send("/")
            self.assertTrue(page)
            self.assertEqual(self.send("/join/forma")[1], page)
            self.assertEqual(self.send("/join/juniper")[1], page)
        self.send("/join/unknown", status=404)
        self.assertFalse(self.send("/api/forma")["staff"])
        self.assertFalse(self.send("/api/juniper")["staff"])

    def test_demo_assets_and_session_lifetime(self):
        for name, mime in [("styles.css", "text/css"), ("app.js", "text/javascript"),
                           ("juniper.png", "image/png")]:
            response, raw = self.send("/" + name)
            self.assertTrue(response.getheader("Content-Type").startswith(mime))
            self.assertEqual(raw, (app.ROOT / name).read_bytes())
        for path in ["/app.py", "/returnkit.sqlite3", "/.env"]:
            self.send(path, status=404)
        self.login("forma")
        self.assertEqual(self.send("/api/juniper")["staff_seconds"], 0)
        seconds = self.send("/api/forma")["staff_seconds"]
        self.assertGreater(seconds, 0)
        self.assertLessEqual(seconds, app.SESSION_SECONDS)
        self.send("/api/forma/logout", {})
        self.assertEqual(self.send("/api/forma")["staff_seconds"], 0)

    def test_rollover_and_redemption(self):
        for slug, goal in [("juniper", 8), ("forma", 4)]:
            self.login(slug)
            code = self.send(f"/api/{slug}/join", {})["member"]
            self.event(slug, code, " ", status=422)
            self.event(slug, code, "A0", "redeem", 409)
            for n in range(goal):
                state = self.event(slug, code, f"A{n}")
                self.assertEqual(state["stamps"], (n+1) % goal)
            self.assertEqual(state, {"member": code, "stamps": 0, "goal": goal,
                                     "rewards": 1, "visits": goal})
            self.event(slug, code, " a0 ", status=409)
            self.event(slug, code, "B", "redeem")
            self.event(slug, code, "C", "redeem", 409)
            self.assertEqual(self.send(f"/api/{slug}/members/{code}")["rewards"], 0)
            self.assertEqual(self.send(f"/api/{slug}/stats"),
                             {"members": 1, "visits": goal, "redemptions": 1, "repeaters": 1})

    def test_saved_rewards_and_progress_survive_redemption(self):
        for slug, goal in [("forma", 4), ("juniper", 8)]:
            with self.subTest(store=slug):
                self.login(slug)
                code = self.send(f"/api/{slug}/join", {})["member"]
                visits = 2 * goal + 1
                for n in range(visits):
                    self.event(slug, code, f"V{n}")
                card = self.send(f"/api/{slug}/members/{code}")
                self.assertEqual(card, {"member": code, "goal": goal, "visits": visits,
                                        "stamps": 1, "rewards": 2})
                for receipt, remaining in [("R1", 1), ("R2", 0)]:
                    result = self.event(slug, code, receipt, "redeem")
                    self.assertEqual(result, {**card, "rewards": remaining})
                self.assertEqual(self.send(f"/api/{slug}/stats"),
                                 {"members": 1, "visits": visits, "repeaters": 1, "redemptions": 2})

    def test_duplicate_receipt_cannot_spend_a_reward(self):
        self.login("forma")
        code = self.send("/api/forma/join", {})["member"]
        for n in range(1, 9):
            self.event("forma", code, f"T{n:03d}")
        card_url = f"/api/forma/members/{code}"
        self.event("forma", code, " t008 ", "redeem", 409)
        self.assertEqual(self.send(card_url)["rewards"], 2)
        redeemed = self.event("forma", code, "T009", "redeem")
        self.assertEqual(redeemed["rewards"], 1)
        self.event("forma", code, "t009", "redeem", 409)
        self.assertEqual(self.send(card_url), redeemed)
        self.assertEqual(self.send("/api/forma/stats")["redemptions"], 1)

    def test_concurrent_receipts_and_redemptions(self):
        self.login("forma")
        code = self.send("/api/forma/join", {})["member"]
        with ThreadPoolExecutor(max_workers=6) as pool:
            def attempt(i):
                result = self.event("forma", code, "duplicate" if i < 6 else f"redeem-{i}",
                                    "visit" if i < 6 else "redeem", (200, 409))
                return int("member" in result)

            self.assertEqual(sum(pool.map(attempt, range(6))), 1)
            list(pool.map(lambda i: self.event("forma", code, f"earn-{i}"), range(3)))
            self.assertEqual(sum(pool.map(attempt, range(6, 12))), 1)
        self.assertEqual(self.send("/api/forma/stats"),
                         {"members": 1, "visits": 4, "redemptions": 1, "repeaters": 1})

    def test_qr_and_optional_wallet(self):
        code = self.send("/api/juniper/join", {})["member"]
        url = f"/api/juniper/members/{code}"
        with patch.object(app, "qr_svg", wraps=app.qr_svg) as qr:
            for path, value in [("/api/juniper/join.svg", f"http://127.0.0.1:{self.port}/join/juniper"),
                                (url+"/qr.svg", code)]:
                resp, svg = self.send(path)
                self.assertTrue(resp.getheader("Content-Type").startswith("image/svg+xml"))
                self.assertTrue(ET.fromstring(svg).tag.endswith("svg"))
                qr.assert_called_with(value)
        self.assertEqual(self.send("/api/juniper")["wallet"], {"apple": False, "google": False})
        self.send(url+"/apple.pkpass", status=503)
        self.send(url+"/google", status=503)

        class Fake:
            WalletError = ValueError

            @staticmethod
            def available(slug):
                return {"apple": True, "google": True}

            @staticmethod
            def issue_apple(card):
                assert card["member"] == code and card["slug"] == "juniper"
                return b"example"

            @staticmethod
            def issue_google(card):
                return "https://example.org/demo"

        with patch.object(app, "wallet", Fake):
            self.assertEqual(self.send(url+"/apple.pkpass")[1], b"example")
            self.assertEqual(self.send(url+"/google", status=303)[0].getheader("Location"),
                             "https://example.org/demo")
            with patch.object(Fake, "issue_apple", side_effect=ValueError("secret")):
                self.assertNotIn("secret", self.send(url+"/apple.pkpass", status=503)["detail"])


if __name__ == "__main__":
    unittest.main()
