"""Offline regression checks for the pinned data and ingestion pipeline."""
import json
from pathlib import Path
import tempfile
import unittest

import build_pools
from build_weights import BASE_TAGS, weight_for_base
from catalog import bases, pool
from pob_loader import parse_modfile
from putrefaction import plan_putrefaction


def read(name):
    return json.loads((build_pools.DATA / name).read_text(encoding="utf-8"))


def ordinary(token):
    return {m["mod_id"]: m for m in read(token + "_mods.json")["mods"]}


class DataTests(unittest.TestCase):
    def test_order_and_denials(self):
        self.assertEqual(weight_for_base({"ranged": 0, "two_hand_weapon": 1}, "bow"), 0)
        self.assertEqual(weight_for_base({"bow": 1, "two_hand_weapon": 0}, "bow"), 1)
        self.assertEqual(weight_for_base({"default": 0, "bow": 1}, "bow"), 0)
        self.assertIsNone(weight_for_base({"default": 1}, "missing"))
        self.assertFalse(any("MeleeSkillGemLevel" in mid for mid in ordinary("bow")))

    def test_primed_quiver(self):
        bases = read("item_bases.json")
        self.assertEqual(bases["Primed Quiver"]["implicit"], "(7-10)% increased Attack Speed")
        self.assertEqual(bases["Serrated Quiver"]["implicit"], "Attacks have (15-20)% chance to Maim on Hit")
        mods = ordinary("quiver")
        for mid, side, level, ranges in (
                ("AddedColdDamage8", "Prefix", 65, [[16, 20], [25, 31]]),
                ("DamageWithBows6", "Prefix", 81, [[41, 45]]),
                ("ProjectileSpeed5", "Prefix", 82, [[36, 40]]),
                ("IncreasedAttackSpeed4", "Suffix", 60, [[14, 16]]),
                ("GlobalProjectileSkillGemLevel1", "Suffix", 5, [])):
            m = mods[mid]
            self.assertEqual((m["affix_type"], m["level"], m["ranges"], m["tier"]),
                             (side, level, ranges, 1), mid)
        self.assertNotIn("AddedColdDamage9", mods)
        self.assertNotIn("GlobalProjectileSkillGemLevel2", mods)
        self.assertIn("AddedColdDamage9", ordinary("ring"))

    def test_bow_tiers_and_hybrids(self):
        mods = ordinary("bow")
        self.assertEqual(mods["LocalIncreasedPhysicalDamagePercent8"]["level"], 82)
        hybrid = mods["LocalIncreasedPhysicalDamagePercentAndAccuracyRating8"]
        self.assertEqual(hybrid["ranges"], [[75, 79], [175, 200]])
        self.assertEqual(len(hybrid["text"]), 2)
        self.assertEqual(mods["LifeLeechLocal5"]["ranges"], [[9, 9.9]])
        self.assertIn("Surpassing", mods["AdditionalArrowChance4"]["text"][0])
        self.assertNotIn("EssenceDamageasExtraCold1", mods)
        self.assertEqual(read("essence_mods.json")["EssenceDamageasExtraCold1"]["weight"], 0)

    def test_base_specific_rules(self):
        bases = read("item_bases.json")
        self.assertEqual(bases["Trarthan Cannon"]["token"], "crossbow_cannon")
        self.assertEqual(bases["Ashen Staff"]["token"], "staff_fire")
        self.assertNotEqual(set(ordinary("staff_fire")), set(ordinary("staff_cold")))
        self.assertEqual(bases["Tenebrous Amulet"]["prefix_delta"], -2)
        self.assertEqual(bases["Tenebrous Amulet"]["suffix_delta"], 2)
        self.assertTrue(bases["Runeforged Shortbow"]["ambiguous"])
        self.assertEqual(bases["Dualstring Bow"]["weapon"]["PhysicalMin"], 19)
        self.assertEqual(bases["Runeforged Dualstring Bow"]["weapon"]["PhysicalMin"], 45)
        self.assertEqual(bases["Basket Trap"]["class_name"], "TrapTool")
        self.assertNotIn("shield_int", BASE_TAGS)
        self.assertNotIn("shield_dex_int", BASE_TAGS)

    def test_1_0_1_jewellery_values(self):
        # Official 1.0.1 notes, Item Changes: https://pathofexile2.com/community/post/24252
        ring, amulet = pool("ring"), pool("amulet")
        for kind in ("Fire", "Cold", "Lightning", "Chaos"):
            for i, span in enumerate(((12, 14), (15, 18), (19, 23), (24, 28)), 1):
                self.assertEqual([tuple(r) for r in ring[f"{kind}DamagePercent{i}"]["ranges"]], [span])
        for i, span in enumerate(((14, 18), (19, 23), (24, 28), (29, 34), (35, 41), (42, 48)), 1):
            self.assertEqual([tuple(r) for r in amulet[f"SpellDamage{i}"]["ranges"]], [span])
        self.assertEqual(bases()["Runeforged Exquisite Vest"]["armour"]["Evasion"], 340)
        self.assertNotIn("EnergyShield", bases()["Runeforged Exquisite Vest"]["armour"])
        for name in ("Enriched Crimson Amulet", "Enriched Bloodstone Amulet"):
            self.assertEqual(bases()[name]["token"], "amulet")

    def test_currency_mapping(self):
        names = read("currency_names.json")
        for key, name in (("CurrencyAddModToRare3", "Perfect Exalted Orb"),
                          ("CurrencyUpgradeToMagic2", "Greater Orb of Transmutation"),
                          ("ConquerorsReforgeWeaponLow", "Crimson Iron"),
                          ("ConquerorsReforgeWeaponHigh", "Sovereign Iron"),
                          ("ConquerorsReforgeWeaponModTier", "Sanguar Resin"),
                          ("CurrencyArcaneFluxCold", "Chilling Flux"),
                          ("CurrencyVerisiumAlloy10", "Celestial Alloy")):
            self.assertEqual(names["Metadata/Items/Currency/" + key], name)
        self.assertEqual(read("essence_mods.json")["EssenceBreach"]["group"], "LocalMaximumQuality")

    def test_all_advertised_pools(self):
        index = read("bases_index.json")
        bases = read("item_bases.json")
        veiled = read("desecrated_mods.json")["mods"]
        self.assertEqual({b["token"] for b in bases.values()}, set(BASE_TAGS))
        self.assertEqual(len(index), len(BASE_TAGS))
        for b in bases.values():
            self.assertTrue(BASE_TAGS[b["token"]].issubset(b["tags"]))
        for entry in index:
            token = entry["token"]
            with self.subTest(token=token):
                blob = read(token + "_mods.json")
                self.assertEqual(blob["weights_source"], "eligibility_only")
                self.assertEqual(len(blob["mods"]), entry["count"])
                self.assertEqual(len({m["mod_id"] for m in blob["mods"]}), entry["count"])
                self.assertGreater(entry["count"], 0)
                for m in blob["mods"]:
                    self.assertTrue(m["text"] and m["group"] and m["level"] > 0 and m["tier"] > 0)
                    self.assertIn(m["affix_type"], ("Prefix", "Suffix"))
                    self.assertEqual((m["weight"], m["source"]), (1, "base"))
                eligible = [m for m in veiled if weight_for_base(m["tags"], token)]
                self.assertEqual(len(eligible), entry["desecrated"])

    def test_no_substitution_of_reveal_pools_or_costs(self):
        self.assertIsNone(plan_putrefaction("unknown", "Suffix"))
        self.assertIsNone(plan_putrefaction("boots_str", "Prefix"))
        self.assertIsNone(plan_putrefaction("quiver", "Suffix", lord="unknown"))
        sample = plan_putrefaction("boots_str", "Suffix")
        self.assertEqual(sample.pool_size, 15)
        self.assertIsNone(sample.expected_cost)
        self.assertIn("Experimental", sample.note)

    def test_generated_files_round_trip(self):
        for token in BASE_TAGS:
            name = token + "_mods.json"
            pool = read(name)
            build_pools.rank_tiers(pool["mods"])
            self.assertEqual(build_pools.encode(name, pool),
                             (build_pools.DATA / name).read_text(encoding="utf-8"))
        manifest = read("provenance.json")
        self.assertEqual(set(manifest["input_sha256_lf"]), set(build_pools.SOURCES))
        self.assertEqual(manifest["revision"], build_pools.REVISION)
        self.assertEqual(manifest["patch"], build_pools.PATCH)

    def test_malformed_weights_are_rejected(self):
        text = ('["X"] = { type = "Prefix", affix = "A", "(1-3) Life", statOrder = {1}, '
                'level = 1, group = "Life", weightKey = {"bow","default"}, weightVal = {1} },')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ModItem.lua"
            path.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Malformed eligibility"):
                parse_modfile(path)


if __name__ == "__main__":
    unittest.main()
