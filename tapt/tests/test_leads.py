"""Cards sent in from the home page."""
from .base import Case

CARD = {"contact": "ana@example.com", "name": "Ana’s Pizza", "reward": "Free slice", "goal": 8, "style": "dots", "lettering": "script", "fill": "gradient",
        "color": "#2f5bff", "color2": "#6a3df5", "accent": "#ffd23f", "shape": "square", "mark": "pizza"}


class Leads(Case):
    def test_a_card_reaches_operators_only(self):
        self.client().post("/api/leads", CARD)
        self.client().post("/api/leads", {**CARD, "contact": " (201) 555-0123 ", "name": "Bo’s"})
        web, owner = self.operator(), self.owner(self.shop())
        self.assertNotIn("leads", owner.get("/api/home"))
        first, second = web.get("/api/home")["leads"]
        self.assertEqual((first["contact"], second["contact"]), ("(201) 555-0123", "ana@example.com"))
        self.assertEqual({key: second[key] for key in CARD}, CARD)
        owner.post(f"/api/admin/leads/{first['id']}/close", {}, 403)
        web.post(f"/api/admin/leads/{first['id']}/close")
        web.post(f"/api/admin/leads/{first['id']}/close", {}, 404)
        self.assertEqual([lead["name"] for lead in web.get("/api/home")["leads"]], ["Ana’s Pizza"])

    def test_sending_again_replaces_the_card(self):
        self.client().post("/api/leads", CARD)
        self.client().post("/api/leads", {**CARD, "name": "ANA’S PIZZA", "goal": 10})
        self.assertEqual(self.sql("SELECT goal FROM leads"), [{"goal": 10}])

    def test_bad_requests_are_refused(self):
        web = self.client()
        for contact in ("call me", "12345", "+1 555 <script>"):
            self.sql("TRUNCATE throttles")
            self.assertEqual(web.post("/api/leads", {**CARD, "contact": contact}, 422)["code"], "bad_contact")
        for wrong in ({"contact": "ana@"}, {"name": " "}, {"color": "red"}, {"color2": "red"}, {"style": "disco"}, {"lettering": "comic"}, {"fill": "none"}, {"shape": "oval"}, {"mark": "gift"}, {"mark": "nope"}, {"goal": 1}, {"extra": 1}):
            self.sql("TRUNCATE throttles")
            web.post("/api/leads", {**CARD, **wrong}, 422)
        self.assertEqual(self.sql("SELECT 1 FROM leads"), [])

    def test_one_visitor_cannot_flood_the_list(self):
        web = self.client()
        for n in range(6):
            web.post("/api/leads", {**CARD, "name": f"Shop {n}"})
        web.post("/api/leads", CARD, 429)
