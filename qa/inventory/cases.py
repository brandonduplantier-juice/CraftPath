"""Deterministic synthetic evidence for inventory and workflow tests."""
import json
import re

from .freeze import DATA, HERE

EXPECTED = json.loads((HERE / "expected.json").read_text(encoding="utf8"))
ACTIONS = ["Orb of Transmutation", "Regal Orb", "Exalted Orb"]
SPENDS = [3, 1, 1]  # 2 Ex base, then one Ex per action, including the opener.
SETTINGS = dict(base_price=2, allowed=ACTIONS, budget=100, unit="Exalted Orb",
                overrides={a: 1 for a in ACTIONS[:2]})


def table(name):
    return json.loads((DATA / (name + ".json")).read_text(encoding="utf8"))


BASES = table("item_bases")
INDEX = {i["token"]: i for i in table("bases_index")}


def disposition(item):
    if item.get("ambiguous"):
        return "ambiguous"
    if "{variant:" in item["implicit"]:
        return "variant-dependent"
    if item.get("availability") == "unconfirmed":
        return "unconfirmed"
    return "supported"


def representative(token):
    prefer = {"quiver": "Primed Quiver", "bow": "Runeforged Dualstring Bow",
              "body_str_dex_int_ring": "Grasping Mail", "ring": "Ruby Ring",
              "amulet": "Amber Amulet"}
    candidates = [k for k, v in BASES.items() if v["token"] == token
                  and disposition(v) in ("supported", "unconfirmed")
                  and not (v["prefix_delta"] or v["suffix_delta"])]
    return prefer[token] if prefer.get(token) in candidates else sorted(candidates)[0]


def roll(line, advanced=False):
    return re.sub(r"\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)",
                  lambda m: m[1] + (m[0] if advanced else ""), line)


def copy_item(name, rarity="Normal", entries=(), flag=None):
    text = [f"Rarity: {rarity}"]
    if rarity == "Rare":
        text.append("Audit Echo")
    text.extend([name, "--------", "Item Level: 82", "--------"])
    for line in BASES[name]["implicit"].splitlines():
        text.append(f"{roll(line)} (implicit)")
    if entries:
        text.append("--------")
    for i, (side, (_, _, title, line)) in enumerate(entries):
        text.append(f'{{ {side} Modifier "{title}" }}')
        text.append(roll(line, True) + (f" ({flag})" if flag and i == 0 else ""))
    return "\n".join(text)


def goals(entries):
    return [dict(id=row[1], status="required") for _, row in entries]


def fixture(token):
    name = representative(token)
    sample = EXPECTED["pools"][token]["sample"]
    rows = [("Prefix", sample["Prefix"][0]), ("Suffix", sample["Suffix"][0]),
            ("Prefix", sample["Prefix"][1])]
    starts = [dict(base_name=name, item_level=82)] + [
        dict(text=copy_item(name, rarity, rows[:i]))
        for i, rarity in enumerate(("Magic", "Rare", "Rare"), 1)]
    return name, rows, starts
