"""Match community weight estimates to CraftPath modifier IDs.

Input:  data/coe_snapshot.txt (Craft of Exile) and data/poe2db_snapshot.txt
        (PoE2DB, used first where both have a value). See WEIGHTS_HOWTO.md.
Output: data/coe_weights.json
Weights are matched by item pool, side, wording and tier order. Pools nobody
has numbers for borrow from similar items and are marked "borrowed".
"""
import json
import re
from collections import Counter
from pathlib import Path

from catalog import genesis_only, pool, table

DATA = Path(__file__).parent / "data"
SOURCES = [
    dict(name="Craft of Exile", url="https://www.craftofexile.com/weightings?game=poe2", patch="1.0.0", retrieved="2026-12-24"),
    dict(name="PoE2DB", url="https://poe2db.tw/us/Daggers", patch="1.0.1", retrieved="2026-12-24")]
BASES = dict(
    dagger=12, ring=1, amulet=2, belt=3, quiver=4, shield_str=5, shield_dex=6, shield_str_dex=8, shield_str_int=9,
    one_hand_mace=16, sceptre=17, wand=18, bow=20, staff=21, two_hand_mace=23, quarterstaff=25,
    gloves_str=33, gloves_dex=34, gloves_int=35, gloves_str_dex=36, gloves_str_int=37, gloves_dex_int=38,
    boots_str=39, boots_dex=40, boots_int=41, boots_str_dex=42, boots_str_int=43, boots_dex_int=44,
    body_str=45, body_dex=46, body_int=47, body_str_dex=48, body_str_int=49, body_dex_int=50,
    helmet_str=52, helmet_dex=53, helmet_int=54, helmet_str_dex=55, helmet_str_int=56, helmet_dex_int=57,
    spear=216, wand_chaos=218, wand_physical=219, wand_fire=220, wand_lightning=221, wand_cold=222,
    staff_fire=223, staff_cold=224, staff_lightning=225, staff_chaos=226, staff_physical=227,
    crossbow=228, focus=229, talisman=244)


def wording(lines):
    parts = []
    for part in ", ".join(lines).lower().split(", "):
        part = re.sub(r"\(-?[\d.]+-+[\d.]+\)|(?<![\w#])[\d.]+", "#", part)
        parts.append(re.sub(r"\s+", " ", part))
    return ", ".join(sorted(parts))


def snapshot(text):
    """{(base id, side, wording): [weight for each tier, lowest level first]}"""
    head, body = text.split("--\n", 1)
    alias = dict(line.split("=") for line in head.split())
    result = {}
    for line in body.splitlines():
        name, side, groups = line.split("|")
        for group in groups.split(";"):
            runs, ids = group.split("@")
            weights = []
            for run in runs.split():
                value, _, count = run.partition("*")
                weights += [int(value)] * int(count or 1)
            for base in alias.get(ids, ids).split(","):
                key = int(base), side, wording([name])
                if key in result and result[key] != weights:
                    result[key] = None  # Two families with one wording.
                else:
                    result[key] = weights
    return result


WEAPONS = ("one_hand_mace", "two_hand_mace", "spear", "quarterstaff", "bow", "crossbow", "talisman", "dagger")
DONORS = {
    # PoE2DB lists the cannon with the crossbow's weights.
    "crossbow_cannon": ("crossbow",),
    "one_hand_sword": WEAPONS, "two_hand_sword": WEAPONS, "trap": WEAPONS,
} | {f"{slot}_str_dex_int": tuple(f"{slot}_{kind}" for kind in ("str", "dex", "int", "str_dex", "str_int", "dex_int"))
     for slot in ("body", "boots", "gloves", "helmet")}
BORROWED = set(DONORS) - {"crossbow_cannon"}
# Stats that exist only on a borrowing pool, and the closest stat elsewhere.
SIMILAR = {
    "+# to level of all trap skills": "+# to level of all melee skills",
    "+# to trap limit": "+# to shade limit",
}
WEAPON_POOLS = {"one_hand_sword", "two_hand_sword", "trap", "crossbow_cannon"}
# Every other weapon-only suffix in both sources has this weight in each tier.
WEAPON_SUFFIX = 500


def borrow(source, token, side, words, count):
    """The most common weights for this stat on similar items."""
    choices = [source.get((BASES[d], side, words)) for d in DONORS.get(token, ())]
    # A family with one weight throughout keeps it for any number of tiers.
    choices = [(c[0],) * count if len(set(c)) == 1 else tuple(c) for c in choices if c]
    choices = [c for c in choices if len(c) == count]
    if not choices:
        return None
    top = Counter(choices).most_common()
    tied = sorted((c for c, n in top if n == top[0][1]), key=sum)
    return list(tied[(len(tied) - 1) // 2])


def build():
    source = snapshot((DATA / "coe_snapshot.txt").read_text(encoding="utf8"))
    source |= snapshot((DATA / "poe2db_snapshot.txt").read_text(encoding="utf8"))
    weights, report = {}, {}
    for token in sorted(b["token"] for b in table("bases_index")):
        families = {}
        for row in pool(token).values():
            if row["mod_id"] not in genesis_only(token):
                families.setdefault((row["affix_type"], row["group"], wording(row["text"])), []).append(row)
        found, missed = {}, []
        for (side, group, words), rows in families.items():
            key = side[0].lower(), words
            tiers = source.get((BASES.get(token), *key)) or borrow(source, token, *key, len(rows))
            if not tiers and token in BORROWED:
                other = SIMILAR.get(words, words.replace("armour, evasion and energy shield", "armour and evasion"))
                tiers = borrow(source, token, key[0], other, len(rows))
            if not tiers and token in WEAPON_POOLS and side == "Suffix":
                tiers = [WEAPON_SUFFIX] * len(rows)
            rows.sort(key=lambda r: r["level"])
            if tiers and len(tiers) == len(rows):
                found.update((r["mod_id"], w) for r, w in zip(rows, tiers))
            else:
                missed.append((side, group, words, len(rows), tiers and len(tiers)))
        weights[token], report[token] = found, missed
    return weights, report


if __name__ == "__main__":
    weights, report = build()
    for token, missed in report.items():
        print(token, len(weights[token]), "of", len(pool(token)), "matched")
        for row in missed:
            print("   ", *row)
    (DATA / "coe_weights.json").write_text(
        json.dumps(dict(sources=SOURCES, borrowed=sorted(BORROWED),
                        weights={k: v for k, v in weights.items() if v}), indent=1) + "\n",
        encoding="utf8")
