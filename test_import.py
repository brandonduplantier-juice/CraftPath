import unittest
from dataclasses import replace
from catalog import pool, table
from examples import QUIVER, PARTIAL, BOW
from item_state import RolledAffix
from item_parser import import_item, parse_item


class PasteTest(unittest.TestCase):
    def test_fixture(self):
        row, state = import_item(dict(text=QUIVER))
        self.assertEqual(state.base_name, "Serrated Quiver")
        self.assertEqual((state.n_pre(), state.n_suf(), state.open_slots()), (3, 3, 0))
        self.assertEqual(state.affixes[0].values, (15, 22))
        self.assertEqual(state.implicits, ("Attacks have 17% chance to Maim on Hit",))
        self.assertEqual(state.affixes[2].tier, 1)
        self.assertTrue(row["safe"])
        trade = QUIVER.replace("Rarity: Rare", "") + "\n~price 20 divine"
        self.assertTrue(import_item(dict(text=trade))[0]["safe"])

    def test_crafted_and_fractured(self):
        row, state = import_item(dict(text=PARTIAL.replace("15% increased", "15(14-16)% increased")
                                     .replace("Speed\n38", "Speed (crafted) (fractured)\n38")))
        self.assertTrue(state.has_crafted())
        self.assertEqual(state.open_suf(), 1)
        self.assertEqual(state.affixes[1].values, (15,))
        self.assertTrue(row["matched"][1]["fractured"])
        with self.assertRaises(ValueError):
            state.without(state.affixes[1])
        with self.assertRaises(ValueError):
            state.with_added(RolledAffix.from_row(pool("quiver")["AddedColdDamage7"]), crafted=True)

    def test_unknown_ambiguous_and_locks(self):
        for suffix in ("\nCorrupted", "\nUnidentified", "\nMirrored", "\nUnrecognized modifier",
                       " (forgemarked)", "\n+50 to an unknown stat"):
            row, state = import_item(dict(text=PARTIAL + suffix))
            self.assertIsNone(state)
            self.assertTrue(row["warnings"])
        self.assertTrue(import_item(dict(text=PARTIAL + " (forgemark)"))[0]["matched"][-1]["forgemark"])
        row = import_item(dict(text=PARTIAL + "\nUnrecognized modifier"))[0]
        self.assertEqual(row["unmatched"], ["Unrecognized modifier"])
        self.assertIsNone(row["open_prefixes"])
        mod = pool("quiver")["ProjectileSpeed5"]
        row = parse_item("Rarity: Rare\nItem Level: 82\n38% increased Projectile Speed",
                         [mod, dict(mod, mod_id="another")])
        self.assertFalse(row["safe"])

    def test_hybrid(self):
        raw = """Rarity: Rare
Winter Flight
Warmonger Bow
--------
Item Level: 82
--------
{ Prefix Modifier }
76% increased Physical Damage
+190 to Accuracy Rating"""
        row, state = import_item(dict(text=raw))
        self.assertEqual(state.n_pre(), 1)
        self.assertTrue(row["matched"][0]["hybrid"])
        self.assertEqual(state.affixes[0].values, (76, 190))

    def test_dps(self):
        row, state = import_item(dict(text=BOW))
        self.assertEqual(row["dps"], dict(aps=1.38, total=444.36, physical=367.08, elemental=77.28, chaos=0))
        self.assertEqual(state.open_suf(), 2)

    def test_illegal_states(self):
        for text in (QUIVER.replace("Rare", "Magic"), QUIVER.replace("22 Cold", "58 Cold"),
                     QUIVER.replace("82", "60"), QUIVER.replace("Quivers", "Bows"),
                     QUIVER + "\n16% increased Attack Speed", PARTIAL + "\n37% increased Projectile Speed"):
            self.assertIsNone(import_item(dict(text=text))[1])
        _, item = import_item(dict(text=QUIVER))
        with self.assertRaises(ValueError):
            replace(item, rarity="Magic")
        with self.assertRaises(ValueError):
            item.with_added(RolledAffix.from_row(pool("quiver")["IncreasedAttackSpeed4"]))

    def test_special(self):
        raw = PARTIAL.replace("38% increased", "{ Desecrated Prefix Modifier }\n38% increased")
        self.assertTrue(import_item(dict(text=raw))[1].affixes[-1].desecrated)
        self.assertIsNone(import_item(dict(text=raw + " (fractured)"))[1])
        row, state = import_item(dict(text="Rarity: Rare\nDusk Ring\nItem Level: 82"))
        self.assertEqual((state.open_pre(), state.open_suf()), (4, 2))
        self.assertIsNone(import_item(dict(base_name="Absent Amulet", item_level=82))[1])
