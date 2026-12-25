"""Public discovery must preserve coverage without enabling historical recipes."""
import json
import unittest
from urllib.parse import parse_qs, unquote, urlparse

from catalog import bases, pool, table
from crafting_library import (REFERENCE_TABLES, current_templates, equipment_catalog,
                              historical_guides, library_data, reference_data, trade_url)
from guided import plan_item, read_goals, verify_capacity
from item_parser import import_item


class LibraryTests(unittest.TestCase):
    def test_every_pool_and_exact_name_remains_discoverable(self):
        classes = [cls for family in equipment_catalog() for cls in family["classes"]]
        self.assertEqual({c["token"] for c in classes}, {r["token"] for r in table("bases_index")})
        self.assertEqual({b["name"] for c in classes for b in c["bases"]}, set(bases()))
        self.assertEqual(sum(len(c["bases"]) for c in classes), len(bases()))
        unconfirmed = {c["token"] for c in classes if c["availability"] == "unconfirmed"}
        self.assertEqual(unconfirmed, set(table("provenance")["unconfirmed_availability"]))
        for cls in classes:
            for base in cls["bases"]:
                if base["availability"] != "available":
                    self.assertFalse(base["craftable"])
        flat = {b["name"]: b for c in classes for b in c["bases"]}
        self.assertTrue(flat["Runefather's Grasping Mail"]["transformed"])
        self.assertTrue(flat["Runeforged Morning Star"]["transformed"])
        self.assertFalse(flat["Warmonger Bow"]["transformed"])

    def test_all_current_templates_can_enter_the_exact_item_planner(self):
        templates = current_templates()
        expected = {r["token"] for r in table("bases_index") if r.get("availability") != "unconfirmed"}
        self.assertEqual({t["token"] for t in templates}, expected)
        self.assertEqual(len(templates), len(expected))
        self.assertEqual({t["family"] for t in templates}, {"weapons", "armour", "offhands", "jewellery"})
        for template in templates:
            with self.subTest(token=template["token"]):
                request = {k: template[k] for k in ("base_name", "item_level", "goals")}
                item, state = import_item(request)
                self.assertTrue(item["safe"])
                self.assertEqual(state.base_token, template["token"])
                goals = read_goals(request["goals"], item)
                verify_capacity(goals, item)
                self.assertEqual(len(goals), 3)
                self.assertTrue({g["id"] for g in template["goals"]} <= set(pool(template["token"])))
                result = plan_item(dict(request, allowed=["Orb of Transmutation"]))
                self.assertTrue(any(s["strategy"] == "scratch" for s in result["steps"]))
                self.assertTrue(all(s["probability"] is None for s in result["steps"]))
                self.assertNotIn("est_cost", template)

    def test_profiles_represent_distinct_equipment_needs(self):
        rows = {t["token"]: t for t in current_templates()}
        def groups(token):
            return {pool(token)[g["id"]]["group"] for g in rows[token]["goals"]}
        self.assertIn("IncreasedCastSpeed", groups("wand"))
        self.assertIn("GlobalIncreaseMinionSpellSkillGemLevelWeapon", groups("sceptre"))
        self.assertIn("TrapCooldownRecoveryWeapon", groups("trap"))
        self.assertIn("MovementVelocity", groups("boots_str"))
        self.assertIn("LocalEnergyShieldPercent", groups("body_int"))
        self.assertIn("LocalIncreasedBlockPercentage", groups("shield_str"))
        self.assertIn("LocalIncreasedAttackSpeed", groups("two_hand_mace"))
        self.assertIn("GlobalIncreaseFireSpellSkillGemLevelWeapon", groups("staff_fire"))

    def test_complete_historical_corpus_is_preserved_and_labeled(self):
        original = table("build_guides")
        archive = historical_guides()
        for key in original:
            self.assertEqual(archive[key], original[key])
        self.assertEqual(archive["recipe_count"], 39)
        self.assertEqual(len({r["id"] for r in archive["recipes"]}), 39)
        self.assertEqual({r["budget"] for r in archive["recipes"]}, {"low", "med", "high"})
        self.assertEqual(sum(r["class_id"] == "shared" for r in archive["recipes"]), 21)
        for recipe in archive["recipes"]:
            self.assertEqual(recipe["status"], "historical")
            self.assertEqual(recipe["cost_status"], "historical_estimate")
            self.assertFalse(recipe["executable"])
            self.assertTrue(recipe["steps"])
            self.assertTrue(recipe["review_notes"])
            self.assertNotIn("goals", recipe)

    def test_reference_catalogs_are_populated_and_keep_uncertain_entries(self):
        library = library_data()
        self.assertEqual({r["id"] for r in library["references"]}, set(REFERENCE_TABLES))
        for kind in REFERENCE_TABLES:
            ref = reference_data(kind)
            self.assertEqual(ref["count"], len(ref["records"]))
            self.assertGreater(ref["count"], 0)
            self.assertTrue(all(row["name"] for row in ref["records"]))
            self.assertTrue(ref["sources"])
        with self.assertRaises(ValueError):
            reference_data("../../market_keys")
        essences = {(e["class_name"], e["name"]): e for e in reference_data("essences")["records"]}
        self.assertEqual(essences["Quiver", "Greater Essence of Battle"]["status"], "executable")
        self.assertEqual(essences["Quiver", "Essence of Hysteria"]["status"], "reference_only")
        self.assertEqual(essences["Bow", "Greater Essence of Battle"]["status"], "reference_only")
        self.assertTrue(all(e["status"] == "reference_only" for (cls, _), e in essences.items() if cls == "Flail"))
        methods = {m["name"]: m for m in library["methods"]}
        self.assertEqual(methods["Crimson Iron"]["status"], "executable")
        self.assertIn("Maximum item level 64.", methods["Crimson Iron"]["requirements"])
        self.assertEqual(methods["Sovereign Iron"]["status"], "executable")
        self.assertEqual(methods["Other desecration methods"]["status"], "reference_only")
        self.assertIn("Maximum item level 64.", methods["Gnawed Rib"]["requirements"])

    def test_contextual_trade_link_contains_only_the_requested_public_search(self):
        url = urlparse(trade_url("Runefather's Grasping Mail", 80, "rare"))
        self.assertEqual(url.scheme, "https")
        self.assertEqual(url.hostname, "www.pathofexile.com")
        self.assertIn("Conquerors of Wraeclast", unquote(url.path))
        query = json.loads(parse_qs(url.query)["q"][0])
        self.assertEqual(query["query"]["type"], "Runefather's Grasping Mail")
        self.assertEqual(query["query"]["filters"]["misc_filters"]["filters"]["ilvl"]["min"], 80)
        self.assertEqual(query["query"]["filters"]["type_filters"]["filters"]["rarity"]["option"], "rare")
        self.assertEqual(query["sort"], {"price": "asc"})
        for name, level in (("not a base", 82), ("Warmonger Bow", True), ("Warmonger Bow", 101)):
            with self.assertRaises(ValueError):
                trade_url(name, level)

    def test_reference_effect_text_is_readable_and_unknown_tooltips_are_explicit(self):
        source_rows = {row["mod_id"]: row for row in table("desecrated_mods")["mods"]}
        for row in reference_data("desecrated")["records"]:
            original = source_rows[row["id"]]["text"]
            lines = [original] if isinstance(original, str) else original
            self.assertEqual(row["text"], lines)
            self.assertEqual(row["description"], " / ".join(lines))
            self.assertNotIn(" / i / n / c / r / e / a / s / e / d", row["description"])
        currencies = {row["name"]: row for row in reference_data("currencies")["records"]}
        self.assertEqual(currencies["Exalted Orb"]["effect_status"], "documented")
        self.assertIn("Rare item", currencies["Exalted Orb"]["description"])
        self.assertIn("Maximum item level 64.", currencies["Crimson Iron"]["requirements"])
        self.assertEqual(currencies["Sovereign Iron"]["status"], "executable")
        self.assertEqual(currencies["Greater Essence of Battle"]["reference_id"], "essences")
        unresolved = currencies["Aberrant Fossil"]
        self.assertEqual(unresolved["effect_status"], "unresolved")
        self.assertEqual(unresolved["status"], "reference_only")
        self.assertIn("not available", unresolved["description"])


if __name__ == "__main__":
    unittest.main()
