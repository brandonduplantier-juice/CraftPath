"""Offline, independent expectation builder for the pinned PoB2 Lua export.

Reads source text and verifies its hash. Does not run Lua, the app, or its generator.
The default test run consumes only the reviewed, frozen digest/fixture file.
"""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import json
import re
import sys

HERE = Path(__file__).parent
DATA = HERE.parents[1] / "data"
PIN = "e149e23ace8f0af29a50b385d0703c28b3b74701"
UNCONFIRMED = {"One Hand Axe", "Two Hand Axe", "Flail", "Claw"}
# v0.27+ exports name the shield families and quarterstaves as separate types.
RENAMED = {"Tower Shield": "Shield", "Buckler": "Shield", "Targe": "Shield",
           "Crest Shield": "Shield", "Quarterstaff": "Staff"}
ARCHIVE = {"Fishing Rod", "Prospero's Coin", "Transcendent Limb", "Flask", "Charm", "Jewel"}


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def classify(row):
    tags, kind = set(row["tags"]), row["type"]
    token = kind.lower().replace(" ", "_")
    cls = {"Trap": "TrapTool"}.get(kind, kind)
    if "warstaff" in tags:
        return "quarterstaff", "Warstaff"
    if "cannon" in tags:
        return "crossbow_cannon", "Crossbow"
    if kind in {"Body Armour", "Shield", "Gloves", "Boots", "Helmet"}:
        attr, = [k[:-7] for k in tags if k.endswith("_armour") and k != "body_armour"]
        token = ("body" if kind == "Body Armour" else token) + "_" + attr
        if "ring" in tags:
            token += "_ring"
        if kind == "Shield":
            cls = {"Armour": "TowerShield", "Evasion": "Buckler",
                   "Armour/Evasion": "Targe", "Armour/Energy Shield": "CrestShield"}[row["subType"]]
    if kind in {"Staff", "Wand"}:
        for element in ("fire", "cold", "lightning", "chaos", "physical"):
            if element + "_implicit_skill" in tags:
                token += "_" + element
    return token, cls


def read_bases(text):
    for block in text.split('itemBases["')[1:]:
        key, body = block.split('"] = {', 1)
        row = {"id": key}
        for line in body.split("\n}")[0].strip().splitlines():
            name, sep, raw = line.strip().rstrip(",").partition(" = ")
            if sep and name in {"name", "type", "subType", "quality", "socketLimit", "implicit",
                                "hidden", "grantedSkillsHaveNoReservation", "spirit", "charmLimit"}:
                row[name] = json.loads(raw)
            if name in {"tags", "req", "armour", "weapon"}:
                entries = [pair.strip().split(" = ") for pair in raw.strip("{} ").split(",") if pair.strip()]
                row[name] = {k: json.loads(v) for k, v in entries}
        row["type"] = RENAMED.get(row["type"], row["type"])
        row["tags"] = sorted(k for k, v in row["tags"].items() if v)
        yield row


def mods(text, veiled=False):
    assert "weightMultiplier" not in text
    for line in text.splitlines():
        if not line.lstrip().startswith('["'):
            continue
        mid = line.split('"')[1]
        keys = re.findall(r'"(.*?)"', line.split("weightKey = {")[1].split("}")[0])
        vals = [int(v) for v in line.split("weightVal = {")[1].split("}")[0].split(",") if v.strip()]
        assert set(vals) <= {0, 1}
        if veiled and not (mid.startswith("AbyssMod") and
                           {"amanamu_mod", "kurgal_mod", "ulaman_mod"}.intersection(keys)):
            continue
        side = re.search('type = "([^"]+)"', line)[1]
        group = re.search('group = "([^"]+)"', line)[1]
        lvl = int(re.search(r"level = (\d+)", line)[1])
        words = re.findall(r'"([^"]*)"', line.split("affix = ")[1].split("statOrder")[0])
        yield mid, (side, group, lvl, words[1:], words[0]), list(zip(keys, vals, strict=True))


def eligible(tags, rows):
    # Item.lua:1940-1956. The first matching tag wins, even for weight 0.
    return {mid: fields for mid, fields, rules in rows
            if next((bit for tag, bit in rules if tag in tags), 0)}


def samples(pool, token):
    # Canonical minimal advanced copies. Choose one independent line per group.
    choice = defaultdict(list)
    for mid, (side, group, level, lines, title) in pool.items():
        if len(lines) == 1 and level <= 82 and title and re.search(r"\d", lines[0]):
            choice[side, group].append([level, mid, title, lines[0]])
    picks = {}
    for side in ("Prefix", "Suffix"):
        groups = [(g, sorted(v)) for (s, g), v in choice.items() if side == s]
        # Prioritize pool distinctions, then physical damage/defence and speed.
        def priority(pair):
            group, rows = pair
            interest = ["GrenadeSkillCooldownSpeed" if token == "crossbow_cannon" else "",
                        "AllAttributes" if token.endswith("_ring") else "",
                        "GlobalIncrease" + token.split("_")[-1].title() + "SpellSkillGemLevelWeapon",
                        "LocalPhysicalDamagePercent", "IncreasedLife", "DamageWithBowSkills",
                        "LocalIncreasedAttackSpeed", "IncreasedAttackSpeed", "IncreasedCastSpeed",
                        "FireResistance", "LocalPhysicalDamage", "LocalEnergyShield", "IncreasedMana"]
            return (interest.index(group) if group in interest else len(interest), rows[0][0], group)
        selected = sorted(groups, key=priority)
        picks[side] = [rows[0] for _, rows in selected[:6]]
        if side == "Prefix":
            low, high = next((r[0], r[-1]) for _, r in selected if r[0][0] < r[-1][0])
            picks["blocked"] = [low, high]
    return picks


def ceilings(entries, mods):
    """Upper bounds only. In particular, a mapping does not prove legal use."""
    result = defaultdict(dict)
    for e in entries:
        if e["mod"] not in mods:
            continue
        name = e["name"]
        tier = "greater" if name.startswith("Greater ") else "perfect" if name.startswith("Perfect ") else "normal"
        _, group, level, _, _ = mods[e["mod"]]
        key = group + "|" + tier
        result[key][name] = level
    return result


def freeze(root):
    prov = json.loads((DATA / "provenance.json").read_text())
    assert prov["revision"] == PIN
    files = {}
    for name, sha in prov["input_sha256_lf"].items():
        raw = (root / name).read_bytes().replace(b"\r\n", b"\n")
        assert sha256(raw).hexdigest() == sha, name
        files[name] = raw.decode("utf8")
    ordinary = list(mods(files["src/Data/ModItem.lua"]))
    veiled = list(mods(files["src/Data/ModVeiled.lua"], True))
    assert len(ordinary) == files["src/Data/ModItem.lua"].count('["')
    forced = defaultdict(list)
    for line in files["src/Data/Essence.lua"].splitlines():
        if "tierLevel = " in line:
            name = re.search('name = "([^"]+)"', line)[1]
            level = int(re.search(r"tierLevel = (\d+)", line)[1])
            for cls, mid in re.findall(r'\["([^"]+)"\] = "([^"]+)"', line):
                forced[cls].append(dict(name=name, lvl=level, mod=mid))
    bases, reference, pools, seen = {}, {}, {}, set()
    for path, text in sorted(files.items()):
        if not path.startswith("src/Data/Bases/"):
            continue
        for row in read_bases(text):
            key, kind = row["id"], row["type"]
            if (kind in ARCHIVE or row.get("hidden") or "not_for_sale" in row["tags"]
                    or any(x in key for x in ("Unique", "Demigod", "Wreath1"))):
                reference[key] = row
                continue
            name = row.pop("name")
            row["token"], row["class_name"] = token, cls = classify(row)
            row.setdefault("implicit", "")
            if kind in UNCONFIRMED:
                row["availability"] = "unconfirmed"
            for side in ("Prefix", "Suffix"):
                row[side.lower() + "_delta"] = sum(int(s.split()[0]) for s in row["implicit"].splitlines()
                                                    if f" {side} Modifier" in s and "allowed" in s)
            if name in bases:
                bases[name]["ambiguous"] = True
                bases[name].setdefault("variants", []).append(row)
            else:
                bases[name] = row
            tags = frozenset(row["tags"])
            if (token, tags) in seen:
                continue
            seen.add((token, tags))
            pool, abyss = eligible(tags, ordinary), eligible(tags, veiled)
            info = dict(ordinary=digest(pool), abyss=digest(sorted(abyss)), class_name=cls,
                        rows=len(pool), veiled=len(abyss), sample=samples(pool, token),
                        essences=digest(forced.get(cls, [])), status="unconfirmed" if kind in UNCONFIRMED else "supported")
            assert pools.setdefault(token, info) == info, token
    all_mods = {mid: row for mid, row, _ in ordinary}
    resolved = {e["mod"]: all_mods[e["mod"]] for family in forced.values()
                for e in family if e["mod"] in all_mods}
    return dict(revision=PIN, inputs=digest(prov["input_sha256_lf"]), pools=pools,
                ceilings={cls: ceilings(entries, all_mods) for cls, entries in forced.items()},
                bases={k: digest(v) for k, v in bases.items()}, reference=digest(reference),
                forced=digest(forced), resolved=digest(resolved))


if __name__ == "__main__":
    result = freeze(Path(sys.argv[1]))
    output = Path(sys.argv[2])
    output.write_text(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf8")
    print("Frozen", len(result["bases"]), "names,", len(result["pools"]), "pools")
