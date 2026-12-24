"""Regression controls for exact item states, clipboard metadata and weapon properties."""
from dataclasses import replace
import unittest

from app import app
from catalog import pool, table
from crafting_rules import candidates
from examples import BOW
from item_parser import import_item
from item_state import ItemState, RolledAffix


RING = "Rarity: Rare\nIron Ring\nItem Level: 82\n"
BOW_HEADER = "Rarity: Rare\nCrude Bow\nItem Level: 82\n"


class CapacityAndOrigins(unittest.TestCase):
    def test_dusk_resulting_rarity(self):
        normal = ItemState("ring", 82, base_name="Dusk Ring", prefix_delta=9, suffix_delta=9)
        self.assertEqual(normal.open_slots(), 0)
        life = RolledAffix.from_row(pool("ring")["IncreasedLife1"])
        mana = RolledAffix.from_row(pool("ring")["IncreasedMana1"])
        dex = RolledAffix.from_row(pool("ring")["Dexterity1"])
        with self.assertRaises(ValueError):
            normal.with_added(life)
        magic = replace(normal, rarity="Magic").with_added(life)
        self.assertFalse(magic.can_add(dex))
        self.assertEqual(magic.with_added(mana).open_slots(), 0)
        rare = replace(magic.with_added(mana), rarity="Rare").with_added(dex)
        self.assertEqual((rare.open_pre(), rare.open_suf()), (2, 1))
        for item, currency in [(normal, "Transmutation"), (magic, "Augmentation")]:
            moves = [op for op in candidates(item) if currency in op.currency]
            self.assertEqual(len(moves), 3)
            for op in moves:
                self.assertEqual({r["affix_type"] for r in op.rolls}, {"Prefix"})

    def test_capacity_display_and_goal_ceiling(self):
        body = dict(text="Rarity: Magic\nDusk Ring\nItem Level: 82\n+10 to maximum Life")
        item, _ = import_item(body)
        self.assertEqual((item["open_prefixes"], item["open_suffixes"]), (1, 0))
        self.assertEqual(item["rare_capacity"], {"Prefix": 4, "Suffix": 2})
        goals = [dict(id=mid, status="required") for mid in ("Dexterity1", "Strength1", "Intelligence1")]
        c = app.test_client()
        self.assertEqual(c.post("/api/plan", json=dict(body, goals=goals[:2])).status_code, 200)
        self.assertEqual(c.post("/api/plan", json=dict(body, goals=goals)).status_code, 400)
        unlabelled = "Dusk Ring\nItem Level: 82\n+10 to maximum Life\n+10 to maximum Mana"
        self.assertIsNone(import_item(dict(text=unlabelled))[1])
        rare = import_item(dict(text=unlabelled + "\n+5 to Dexterity"))[1]
        self.assertEqual(rare.rarity, "Rare")

    def test_unverified_magic_and_variants(self):
        for base in ("Tenebrous Ring", "Penumbra Ring", "Tenebrous Amulet", "Penumbra Amulet"):
            token = base.split()[-1].lower()
            item = ItemState(token, 82, base_name=base)
            with self.assertRaisesRegex(ValueError, "unverified Magic"):
                replace(item, rarity="Magic")
            self.assertFalse(any("Transmutation" in o.currency for o in candidates(item)))
            self.assertEqual(replace(item, rarity="Rare").open_slots(), 6)
        for name in ("Lament Amulet", "Portent Amulet", "Absent Amulet"):
            with self.assertRaisesRegex(ValueError, "variant"):
                ItemState("amulet", 82, "Rare", base_name=name)

    def test_origins_on_constructor_and_addition(self):
        item = ItemState("ring", 82, "Rare")
        first = RolledAffix.from_row(pool("ring")["Dexterity1"], desecrated=True)
        second = RolledAffix.from_row(pool("ring")["Strength1"], desecrated=True)
        self.assertFalse(item.with_added(first).can_add(second))
        with self.assertRaises(ValueError):
            item.with_added(first).with_added(second)
        with self.assertRaises(ValueError):
            item.with_added(first, crafted=True)
        with self.assertRaises(ValueError):
            replace(item, affixes=(first, replace(second, crafted=True)))
        crafted = replace(second, desecrated=False, crafted=True, fractured=True)
        valid = item.with_added(first).with_added(crafted)
        self.assertTrue(valid.has_crafted())
        self.assertFalse(any(crafted in op.at_risk for op in candidates(valid)))

    def test_breach_direct_and_generated(self):
        breach = RolledAffix.from_row(table("essence_mods")["EssenceBreach"], crafted=True)
        rare = ItemState("ring", 82, "Rare", base_name="Iron Ring", item_class="Ring")
        self.assertFalse(rare.can_add(breach))
        with self.assertRaisesRegex(ValueError, "advanced"):
            replace(rare, affixes=(breach,))
        victim = RolledAffix.from_row(pool("ring")["Strength1"])
        op = next(op for op in candidates(rare.with_added(victim)) if op.currency == "Essence of the Breach")
        self.assertEqual(op.rolls[0]["mod_id"], breach.mod_id)
        self.assertIn("fractured crafted", op.reason)
        fixed = rare.with_added(replace(breach, fractured=True))
        with self.assertRaises(ValueError):
            fixed.without(fixed.affixes[0])

    def test_copy_does_not_infer_breach_locks(self):
        for marker in ("", " (crafted)", " (fractured)"):
            text = (RING + "+20% to Maximum Quality" + marker).replace("\n", "\r\n")
            data, state = import_item(dict(text=text))
            self.assertIsNone(state)
            self.assertIn("Breach", data["note"])
            self.assertEqual(data["original_text"], text)
            self.assertEqual(data["matched"][0]["fractured"], marker == " (fractured)")


class Clipboard(unittest.TestCase):
    def test_full_level_and_metadata_boundaries(self):
        for bad in ("64.9x", "64.0", "6 4", "64x", "64\nItem Level : 82", "1" * 5000):
            item, state = import_item(dict(text=RING.replace("82", bad)))
            self.assertIsNone(state)
            self.assertEqual(item["item_level"], 0)
            self.assertIn("Item Level", item["note"])

    def test_advanced_hybrid(self):
        header = "{ Fractured Prefix Modifier “Dictator's” (Tier: 1) — Damage, Physical, Attack }"
        lines = "76(75–79)% increased Physical Damage\n+190(175—200) to Accuracy Rating"
        item, state = import_item(dict(text=BOW_HEADER + header + "\n" + lines))
        self.assertTrue(item["safe"])
        self.assertEqual(state.n_pre(), 1)
        self.assertTrue(state.affixes[0].fractured)
        self.assertEqual(state.affixes[0].values, (76, 190))
        for broken in (header.replace("1)", "2)"), header.replace("Dictator", "Emperor"),
                       header.replace("Fractured", "Unknown Locked"), header[:-1]):
            self.assertIsNone(import_item(dict(text=BOW_HEADER + broken + "\n" + lines))[1])
        self.assertIsNone(import_item(dict(text=BOW_HEADER + header + "\n" + lines.splitlines()[0]))[1])

    def test_orphan_boundaries(self):
        tag = "{ Fractured Suffix Modifier }"
        for suffix in ("", "\n--------", "\n{ Suffix Modifier }\n+5 to Dexterity",
                       "\nItem Class: Rings\n+5 to Dexterity", "\n+5 to Dexterity (rune)"):
            data, state = import_item(dict(text=RING + tag + suffix))
            self.assertIsNone(state)
            self.assertIn("modifier", data["note"].lower())

    def test_advanced_roll_cannot_promote_or_complete_goal(self):
        client = app.test_client()
        goal = dict(id="LocalAddedPhysicalDamage9", status="required")
        for rolls in ("32(21-31) to 45(36-53)", "25(20-31) to 45(36-53)",
                      "25(21-31) to 45(35-53)", "25(36-53) to 45(21-31)"):
            text = BOW_HEADER + "Adds " + rolls + " Physical Damage"
            item = client.post("/api/parse-item", json=dict(text=text)).json
            self.assertFalse(item["safe"])
            self.assertFalse(item["matched"])
            self.assertIn("ranges", item["note"])
            result = client.post("/api/plan", json=dict(text=text, goals=[goal], risk=True))
            self.assertEqual(result.status_code, 200)
            self.assertNotIn("Required goals met", result.json["summary"])
            self.assertFalse(any(s["strategy"] == "modify" for s in result.json["steps"]))

    def test_rolls_from_before_1_0_1_keep_their_tier(self):
        ring = "Rarity: Rare\nIron Ring\nItem Level: 82\n"
        amulet = "Rarity: Rare\nCrimson Amulet\nItem Level: 82\n"
        searing = '{ Prefix Modifier "Searing" (Tier: 6) }\n'
        sizzling = '{ Prefix Modifier "Sizzling" (Tier: 5) }\n'
        for text, expected in (
                (ring + "8% increased Fire Damage", "FireDamagePercent1"),
                (ring + "10% increased Chaos Damage", "ChaosDamagePercent1"),
                (amulet + "9% increased Spell Damage", "SpellDamage1"),
                (ring + searing + "10(8-12)% increased Fire Damage", "FireDamagePercent1"),
                (ring + searing + "10(12-14)% increased Fire Damage", "FireDamagePercent1"),
                (ring + sizzling + "13(13-17)% increased Fire Damage", "FireDamagePercent2"),
                # Current ranges win when a plain copy fits both.
                (ring + "13% increased Fire Damage", "FireDamagePercent1"),
                (ring + "28% increased Cold Damage", "ColdDamagePercent4")):
            with self.subTest(text=text):
                result, state = import_item({"text": text})
                self.assertTrue(result["safe"], result["warnings"])
                self.assertEqual([a.mod_id for a in state.affixes], [expected])
        for text in (ring + "7% increased Fire Damage",
                     ring + searing + "13(13-17)% increased Fire Damage",
                     ring + searing + "10(9-12)% increased Fire Damage"):
            with self.subTest(text=text):
                self.assertFalse(import_item({"text": text})[0]["safe"])

    def test_header_conflicts(self):
        raw = "Item Class: Quivers\nRarity: Rare\nWarmonger Bow\nSerrated Quiver\nItem Level: 82"
        self.assertEqual(import_item(dict(text=raw))[1].base_token, "quiver")
        for case in ("Item Class: Bows\n" + raw, raw.replace("Rare", "Normal"), raw.replace("Quivers", "Bows")):
            self.assertIsNone(import_item(dict(text=case))[1])

    def test_property_completeness(self):
        for raw in (BOW.replace("44-68", "44-68 while focused"), BOW.replace("44-68", "44-68,"),
                    BOW + "\nPhysical Damage: 206-326", BOW.replace("Elemental Damage: 44-68 (augmented)\n", "")):
            item, _ = import_item(dict(text=raw))
            self.assertEqual(item["dps_status"], "partial")
            self.assertIsNone(item["dps"]["total"])
        dual = ("Rarity: Normal\nRuneforged Crescent Quarterstaff\nItem Level: 82\n"
                "Elemental Damage: 38–79, 38–79 (augmented)\nAttacks per Second: 1.4")
        item, _ = import_item(dict(text=dual))
        self.assertEqual(item["dps_status"], "complete")
        self.assertEqual(item["dps"]["total"], 163.8)
        self.assertEqual(import_item(dict(text=dual.replace("38–79, ", "")))[0]["dps_status"], "unavailable")
