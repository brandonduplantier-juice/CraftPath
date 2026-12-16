"""Public feature contracts that the earlier mechanical audit did not cover."""
import unittest
from urllib.parse import parse_qs, urlparse
import json

from wsgi import app


class PublicFeatureParity(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_every_primary_tool_is_reachable_and_interconnected(self):
        paths = ("/", "/equipment", "/guides", "/methods", "/lab", "/legacy")
        for path in paths:
            with self.subTest(page=path):
                with self.client.get(path) as response:
                    self.assertEqual(response.status_code, 200)
                    self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
                    html = response.get_data(as_text=True)
                for destination in paths[:-1]:
                    self.assertIn('href="' + destination + '"', html)

    def test_public_guide_api_preserves_full_archive_and_current_equipment_choices(self):
        response = self.client.get("/api/build-guides")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        data = response.json
        self.assertEqual(data["status"], "historical")
        self.assertFalse(data["executable"])
        self.assertEqual(len(data["recipes"]), 39)
        self.assertEqual(len(data["current_templates"]), 63)
        self.assertEqual(set(data["classes"]), {"monk", "ranger", "sorceress", "mercenary", "warrior", "witch"})

    def test_public_templates_enter_planning_for_all_supported_equipment_pools(self):
        response = self.client.get("/api/library")
        self.assertEqual(response.status_code, 200)
        library = response.json
        templates = library["templates"]
        self.assertEqual(len({t["token"] for t in templates}), 63)
        for template in templates:
            with self.subTest(pool=template["token"]):
                body = {key: template[key] for key in ("base_name", "item_level", "goals")}
                body.update(budget=100, unit="Exalted Orb", base_price=1,
                            allowed=["Orb of Transmutation"], overrides={"Orb of Transmutation": 1})
                plan = self.client.post("/api/plan", json=body)
                self.assertEqual(plan.status_code, 200, plan.json)
                self.assertEqual(plan.json["starts"]["scratch"]["base_name"], template["base_name"])
                self.assertTrue(any(s["strategy"] == "scratch" for s in plan.json["steps"]))
                self.assertTrue(all(s["probability"] is None for s in plan.json["steps"]))

    def test_all_material_references_are_readable_without_market_credentials(self):
        library = self.client.get("/api/library").json
        self.assertEqual(len(library["references"]), 9)
        for ref in library["references"]:
            with self.subTest(reference=ref["id"]):
                response = self.client.get(ref["endpoint"])
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.json["records"]), ref["count"])
                self.assertEqual(response.json["patch"], library["patch"])
        self.assertEqual(self.client.get("/api/library/references/not-a-catalog").status_code, 404)
        self.assertFalse(self.client.get("/api/config").json["market_available"])

    def test_trade_search_keeps_equipment_level_and_rarity(self):
        result = self.client.get("/api/library/trade", query_string={
            "base_name": "Topaz Ring", "item_level": 70, "rarity": "rare"})
        self.assertEqual(result.status_code, 200)
        query = json.loads(parse_qs(urlparse(result.json["url"]).query)["q"][0])["query"]
        self.assertEqual(query["type"], "Topaz Ring")
        self.assertEqual(query["filters"]["misc_filters"]["filters"]["ilvl"]["min"], 70)
        self.assertEqual(query["filters"]["type_filters"]["filters"]["rarity"]["option"], "rare")
        for params in ({"base_name": "Topaz Ring", "item_level": "70.5"},
                       {"base_name": "Topaz Ring", "rarity": "unique"},
                       {"base_name": "not a base"}):
            self.assertEqual(self.client.get("/api/library/trade", query_string=params).status_code, 400)

