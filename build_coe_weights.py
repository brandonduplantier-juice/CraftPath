"""Match the Craft of Exile weight snapshot to CraftPath modifier IDs.

Input:  data/coe_snapshot.txt (community estimates, see WEIGHTS_HOWTO.md)
Output: data/coe_weights.json
Weights are matched by item pool, side, wording and tier order. A family whose
wording or tier count differs is left out; it is never guessed.
"""
import json
import re
from pathlib import Path

from catalog import pool, table

DATA = Path(__file__).parent / "data"
SOURCE = dict(name="Craft of Exile", url="https://www.craftofexile.com/weightings?game=poe2",
              retrieved="2026-12-24", patch="1.0.0")
BASES = dict(
    ring=1, amulet=2, belt=3, quiver=4, shield_str=5, shield_dex=6, shield_str_dex=8, shield_str_int=9,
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


def build():
    source = snapshot((DATA / "coe_snapshot.txt").read_text(encoding="utf8"))
    weights, report = {}, {}
    for token in sorted(b["token"] for b in table("bases_index")):
        families = {}
        for row in pool(token).values():
            families.setdefault((row["affix_type"], row["group"], wording(row["text"])), []).append(row)
        found, missed = {}, []
        for (side, group, words), rows in families.items():
            tiers = source.get((BASES.get(token), side[0].lower(), words))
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
        json.dumps(dict(source=SOURCE, weights={k: v for k, v in weights.items() if v}), indent=1) + "\n",
        encoding="utf8")
