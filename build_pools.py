"""Generate the complete CraftPath dataset from a pinned PoB2 release.

No Lua code is executed. A changed upstream layout should fail validation.
See DATA_UPDATE.md for the refresh and comparison workflow.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.request import urlopen

from essences import parse_essences
from pob_loader import parse_modfile, resolve_weight

RELEASE = "v0.28.0"
REVISION = "e149e23ace8f0af29a50b385d0703c28b3b74701"
PATCH = "1.0.1"
RETRIEVED = "2026-12-24"
URL = f"https://raw.githubusercontent.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/{REVISION}/"
DATA = Path(__file__).resolve().parent / "data"
BASE_FILES = """
amulet axe belt body boots bow buckler claw coin crestshield crossbow dagger fishing flail flask
focus gloves helmet incursionlimb jewel mace quarterstaff quiver ring sceptre spear
staff sword talisman targe towershield traptool wand
""".split()
SOURCES = ["LICENSE.md", *(f"src/Data/Bases/{base}.lua" for base in BASE_FILES),
           *(f"src/Data/{name}.lua" for name in (
               "CurrencyNames", "Essence", "ModItem", "ModVeiled", "ModRunes",
               "VerisiumCrafts", "RenamedBases_1_0", "ModCorrupted", "ModAssassinCoin"))]
ARMOUR = {"Body Armour": "body", "Boots": "boots", "Gloves": "gloves",
          "Helmet": "helmet", "Shield": "shield"}
# PoB 0.27+ names each shield family. Pools, tokens and saved goals keep one Shield type.
TYPE_ALIASES = {"Buckler": "Shield", "Crest Shield": "Shield", "Targe": "Shield",
                "Tower Shield": "Shield", "Quarterstaff": "Staff"}
REFERENCE_ONLY = {"Prospero's Coin", "Charm", "Flask", "Jewel", "Transcendent Limb",
                  "Fishing Rod"}
LORDS = ("amanamu", "kurgal", "ulaman")
UNCONFIRMED = {"claw", "one_hand_axe", "two_hand_axe", "flail"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def inputs(root, download):
    hashes = {}
    for relative in SOURCES:
        path = root / relative
        if download:
            path.parent.mkdir(parents=True, exist_ok=True)
            with urlopen(URL + relative, timeout=30) as response:
                path.write_bytes(response.read())
        hashes[relative] = sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    return hashes


def pool_type(item_type, tags):
    """Map exact PoB base tags to one homogeneous set of eligible rolls."""
    token, label, cls = item_type.lower().replace(" ", "_"), item_type, item_type
    if "warstaff" in tags:
        return "quarterstaff", "Quarterstaff", "Warstaff"
    if item_type == "Trap":
        cls = "TrapTool"
    if item_type in ARMOUR:
        attr = next(t.removesuffix("_armour") for t in tags
                    if t.endswith("_armour") and t != "body_armour")
        attr_label = attr.upper().replace("_", "/")
        token, label = f"{ARMOUR[item_type]}_{attr}", f"{item_type} ({attr_label})"
        if item_type == "Shield":
            cls = {"str": "TowerShield", "dex": "Buckler",
                   "str_dex": "Targe", "str_int": "CrestShield"}[attr]
        if "ring" in tags:
            token += "_ring"
            label += " with ring modifiers"
    if "cannon" in tags:
        token, label = "crossbow_cannon", "Crossbow (cannon)"
    if item_type in ("Staff", "Wand"):
        for t in tags:
            if t.endswith("_implicit_skill"):
                element = t.removesuffix("_implicit_skill")
                token += "_" + element
                label += f" ({element})"
    return token, label, cls


def read_bases(src):
    bases, other, categories = {}, {}, {}
    for stem in BASE_FILES:
        raw = (src / "Bases" / f"{stem}.lua").read_text(encoding="utf-8")
        rows = re.findall(r'itemBases\["(.*?)"\] = \{(.*?)\n}', raw, re.S)
        require(rows and len(rows) == raw.count('itemBases["'), f"Malformed {stem} records")
        for key, body in rows:
            fields = dict(re.findall(r'^\s*(\w+) = (.*),$', body, re.M))
            row = {"id": key}
            for name in ("name", "type", "subType", "quality", "socketLimit", "spirit",
                         "charmLimit", "implicit", "hidden", "grantedSkillsHaveNoReservation"):
                if name in fields:
                    row[name] = json.loads(fields[name])
            for name in ("tags", "req", "weapon", "armour"):
                if name in fields:
                    pairs = re.findall(r'(\w+) = ([^,]+),', fields[name])
                    require(len(pairs) == fields[name].count(" = "), f"Malformed {name} in {key}")
                    row[name] = {k: json.loads(v) for k, v in pairs}
            row["tags"] = tags = sorted(k for k, v in row["tags"].items() if v)
            name = row.pop("name")
            item_type = row["type"] = TYPE_ALIASES.get(row["type"], row["type"])
            if (row.get("hidden") or item_type in REFERENCE_ONLY or "Unique" in key
                    or "not_for_sale" in tags or "Demigod" in key or "Wreath1" in key):
                other[key] = {"name": name, **row}
                continue
            token, label, cls = pool_type(item_type, tags)
            row.update(token=token, class_name=cls)
            implicit = row.setdefault("implicit", "")
            for side in ("Prefix", "Suffix"):
                delta = re.search(rf'([+-]\d+) {side} Modifiers? allowed', implicit)
                row[side.lower() + "_delta"] = int(delta[1]) if delta else 0
            group = categories.setdefault(token, {"label": label, "class_name": cls, "sets": set()})
            if token in UNCONFIRMED:
                group["availability"] = row["availability"] = "unconfirmed"
            group["sets"].add(tuple(tags))
            if name in bases:
                bases[name]["ambiguous"] = True
                bases[name].setdefault("variants", []).append(row)
            else:
                bases[name] = row
    return bases, other, categories


def record(m, source):
    return {"mod_id": m.mod_id, "affix_type": m.affix_type, "group": m.group,
            "level": m.level, "text": m.text, "weight": int(source == "base"),
            "source": source, "affix_name": m.affix_name, "tier": None,
            "ranges": m.ranges, "mod_tags": m.mod_tags}


def family(row):
    # The group controls mutual exclusion. Distinct effects in that group
    # must not be ranked against each other (e.g. elemental skill levels).
    effect = re.sub(r"\(-?\d+(?:\.\d+)?--?\d+(?:\.\d+)?\)|\d+(?:\.\d+)?", "#",
                    " / ".join(row["text"])).casefold()
    return row["affix_type"], row["group"], effect


def rank_tiers(rows):
    families = defaultdict(set)
    for row in rows:
        families[family(row)].add(row["level"])
    for row in rows:
        row["tier"] = 1 + sum(level > row["level"] for level in families[family(row)])


def parse_veiled(path):
    rows = []
    for m in parse_modfile(path):
        lord = next((name for name in LORDS if name + "_mod" in m.weights), None)
        if not lord or not m.mod_id.startswith("AbyssMod"):
            continue
        row = record(m, "desecrated")
        row.update(lord=lord, ilvl=m.level, text=" ".join(m.text), lines=m.text,
                   weight=1, tags={k: v for k, v in m.weights.items() if not k.endswith("_mod")})
        rows.append(row)
    return rows


def desecrated_summary(eligible):
    split = {lord: [sum(r["affix_type"] == side and r["lord"] == lord for r in eligible)
                    for side in ("Prefix", "Suffix")] for lord in LORDS}
    return {"prefix": sum(v[0] for v in split.values()),
            "suffix": sum(v[1] for v in split.values()),
            "source": "PoB ModVeiled eligibility only", "lord_split": split}


def essence_data(path, mods):
    classes, forced, display = defaultdict(list), {}, set()
    for essence in parse_essences(path):
        require(essence.mods or essence.key == "CurrencyCorruptedEssenceAbyss", f"Missing effects for {essence.key}")
        for cls, mid in essence.mods.items():
            classes[cls].append({"name": essence.name, "lvl": essence.tier_level, "mod": mid})
            if mid in mods:
                forced[mid] = record(mods[mid], "essence")
            else:
                display.add(mid)
    return classes, forced, sorted(display)


def runes(path):
    raw = path.read_text(encoding="utf-8")
    result = {}
    for name, body in re.findall(r'^\t\["(.*?)"\] = \{(.*?)^\t},', raw, re.S | re.M):
        slots = {}
        for slot, effect in re.findall(r'^\t\t\["(.*?)"\] = \{(.*?)^\t\t},', body, re.S | re.M):
            row = {key: json.loads(value) for key, value in
                   re.findall(r'^\t{4}(\w+) = ([^{}\n]+),$', effect, re.M)}
            row["text"] = re.findall(r'^\t{4}"(.*)",$', effect, re.M)
            row["bonded"] = re.findall(r'^\t{5}"(.*)",$', effect, re.M)
            require((row["text"] or row["bonded"]) and row["type"], f"Incomplete rune {name}/{slot}")
            slots[slot] = row
        require(slots, f"Missing rune slots for {name}")
        result[name] = slots
    require(sum(map(len, result.values())) == raw.count("levelReq = "), "Incomplete rune export")
    return result


def verisium(path):
    raw = path.read_text(encoding="utf-8")
    result = {}
    for name, body in re.findall(r'^\t\["(.*?)"\] = \{(.*?)^\t},', raw, re.S | re.M):
        targets = re.findall(r'\["baseTypeId"\] = "(.*?)",\s*\["name"\] = "(.*?)"', body)
        require(targets, f"Missing Verisium targets for {name}")
        result[name] = [{"id": mid, "name": target} for mid, target in targets]
    require(sum(map(len, result.values())) == raw.count('["baseTypeId"]'), "Incomplete Verisium export")
    return result


def string_map(path):
    return dict(re.findall(r'^\s*\["([^"]+)"\] = "([^"]+)"', path.read_text(encoding="utf-8"), re.M))


def generate(root, hashes):
    src = root / "src" / "Data"
    bases, other, categories = read_bases(src)
    mods = parse_modfile(src / "ModItem.lua")
    by_id = {m.mod_id: m for m in mods}
    require(len(by_id) == len(mods) and len(mods) == (src / "ModItem.lua").read_text(
        encoding="utf-8").count('["'), "Duplicate IDs or skipped ordinary modifiers")
    require(all(m.affix_type in ("Prefix", "Suffix") and m.level > 0 and m.group for m in mods),
            "Invalid ordinary modifiers")
    require(not any("weightMultiplier" in (src / name).read_text(encoding="utf-8")
                    for name in ("ModItem.lua", "ModVeiled.lua")), "Review weight multipliers")
    require(all(v in (0, 1) for m in mods for v in m.weights.values()),
            "Eligibility encoding changed, review before updating")
    classes, forced, display = essence_data(src / "Essence.lua", by_id)
    veiled = parse_veiled(src / "ModVeiled.lua")
    license_text = (root / "LICENSE.md").read_text(encoding="utf-8").split("PUC-Rio Lua")[0].strip()
    require("David Gowor" in license_text, "Check changed upstream license")
    files = {
        "POB_LICENSE.txt": "Game and item data (c) Grinding Gear Games.\n\n" + license_text,
        "item_bases.json": bases,
        "reference_bases.json": other,
        "essences_by_class.json": classes,
        "essence_mods.json": forced,
        "coin_reference.json": {m.mod_id: record(m, "coin")
                                for m in parse_modfile(src / "ModAssassinCoin.lua")},
        "crafted_reference.json": {m.mod_id: record(m, "crafted") for m in mods if "Crafted" in m.mod_id},
        "corruption_reference.json": {
            m.mod_id: {**record(m, "corrupted"), "tags": m.weights}
            for m in parse_modfile(src / "ModCorrupted.lua")
        },
        "desecrated_mods.json": {"count": len(veiled), "source": "pob_modveiled",
                                 "weights_source": "eligibility_only", "mods": veiled},
        "currency_names.json": string_map(src / "CurrencyNames.lua"),
        "base_renames.json": string_map(src / "RenamedBases_1_0.lua"),
        "runes.json": runes(src / "ModRunes.lua"),
        "verisium.json": verisium(src / "VerisiumCrafts.lua"),
    }
    index = []
    summaries = {}
    genesis = {}
    for token, category in sorted(categories.items()):
        tagsets = category.pop("sets")
        tags = sorted(set.intersection(*map(set, tagsets)))
        rows = [record(m, "base") for m in mods if m.weight_for_tags(tags)]
        eligible = [r for r in veiled if resolve_weight(r["tags"].items(), tags)]
        for specific in tagsets:
            require([m.mod_id for m in mods if m.weight_for_tags(specific)] == [r["mod_id"] for r in rows],
                    f"Ordinary pool mismatch, split {token} by tags")
            require([r for r in veiled if resolve_weight(r["tags"].items(), specific)] == eligible,
                    f"Desecrated pool mismatch, split {token} by tags")
        require(rows, f"Empty pool for {token}")
        # PoB gives rings and belts the Genesis Tree tags so its editor can build
        # grown items. Those stats are not in the ordinary pool of either slot.
        if token in ("ring", "belt"):
            ordinary = [t for t in tags if not t.startswith("genesis_tree_")]
            genesis[token] = [m.mod_id for m in mods if m.weight_for_tags(tags) and not m.weight_for_tags(ordinary)]
        rank_tiers(rows)
        files[f"{token}_mods.json"] = {
            "base": token, "token": token, "count": len(rows), "weights_source": "eligibility_only",
            "weights_note": "PoB per-base eligibility flags. Relative spawn rates are unknown.",
            "mods": rows,
        }
        index.append({"token": token, **category, "tags": tags, "count": len(rows),
                      "desecrated": len(eligible)})
        summaries[token] = desecrated_summary(eligible)
    # Keep old file paths readable without exposing phantom base classes.
    for token in ("shield_dex_int", "shield_int"):
        require(token not in categories, f"Restore {token}, exact bases now exist")
        files[f"{token}_mods.json"] = {
            "base": token, "token": token, "count": 0, "weights_source": "eligibility_only",
            "weights_note": "No corresponding shield base in this export.", "mods": [],
        }
    files["bases_index.json"] = index
    files["genesis_only.json"] = genesis
    files["desecrated_per_base.json"] = {"bases": summaries}
    results = validate(files)
    files["provenance.json"] = {
        "schema_version": 2, "patch": PATCH, "game_data": "PoE2 1.0 export",
        "patch_notes": "https://pathofexile2.com/en/community/post/24252",
        "release": RELEASE, "revision": REVISION, "retrieved": RETRIEVED, "source": URL,
        "license": "POB_LICENSE.txt", "command": "python build_pools.py",
        "weights_source": "eligibility_only", "input_sha256_lf": hashes,
        "unconfirmed_availability": sorted(UNCONFIRMED),
        "validation": results, "unresolved_essence_ids": display,
        "no_forced_mod": ["Essence of the Abyss"],
    }
    return files


def validate(files):
    bases = files["item_bases.json"]
    require(bases["Primed Quiver"]["implicit"] == "(7-10)% increased Attack Speed",
            "Primed Quiver implicit changed")
    quiver = {r["mod_id"]: r for r in files["quiver_mods.json"]["mods"]}
    require(quiver["AddedColdDamage8"]["tier"] == 1 and "AddedColdDamage9" not in quiver,
            "Quiver cold damage ceiling changed")
    bow = files["bow_mods.json"]["mods"]
    require(not any("MeleeSkillGemLevel" in m["mod_id"] for m in bow), "Melee skills leaked into bows")
    for entry in files["bases_index.json"]:
        rows = files[entry["token"] + "_mods.json"]["mods"]
        require(len(rows) == len({r["mod_id"] for r in rows}), "Duplicate pool IDs")
        require(all(a <= b for row in rows for a, b in row["ranges"]), "Inverted stat range")
    return {"base_names": len(bases), "ambiguous": sum("ambiguous" in b for b in bases.values()),
            "pools": len(files["bases_index.json"]), "bow": len(bow), "quiver": len(quiver),
            "desecrated": files["desecrated_mods.json"]["count"], "forced": len(files["essence_mods.json"]),
            "runes": len(files["runes.json"]), "currencies": len(files["currency_names.json"]),
            "checks": "Exact tag set equivalence, unique IDs, ranges, quiver ceiling, bow melee exclusion passed"}


def encode(name, value):
    """One record per line for compact and easily reviewed diffs."""
    if isinstance(value, str):
        return value + "\n"
    if name == "provenance.json":
        return json.dumps(value, indent=2) + "\n"
    if isinstance(value, dict) and "mods" in value:
        header = json.dumps({k: v for k, v in value.items() if k != "mods"}, indent=1)
        if not value["mods"]:
            return json.dumps(value, indent=1) + "\n"
        return header[:-2] + ',\n "mods": [\n  ' + ',\n  '.join(map(json.dumps, value["mods"])) + '\n ]\n}\n'
    if isinstance(value, list):
        return "[\n " + ",\n ".join(map(json.dumps, value)) + "\n]\n"
    return "{\n " + ",\n ".join(json.dumps(k) + ": " + json.dumps(v)
                                for k, v in sorted(value.items())) + "\n}\n"


def compare(files, ref):
    """Compare regenerated pools against immutable committed data, including removals."""
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=DATA.parent)

    sha = git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
    old_files = set(git("ls-tree", "-r", "--name-only", sha, "data").decode().splitlines())

    def previous(name, default):
        if "data/" + name not in old_files:
            return default
        return json.loads(git("show", f"{sha}:data/{name}"))

    old_index = previous("bases_index.json", [])
    require(old_index, "Missing comparison baseline")
    old_tokens = {r["token"] for r in old_index}
    tokens = {r["token"] for r in files["bases_index.json"]}
    lines = ["# Game data comparison", "", f"Baseline \x60{sha}\x60. Source {RELEASE} at \x60{REVISION}\x60.", "",
             "Counts compare ordinary modifier IDs within each pool. Added and removed IDs include",
             "eligibility changes. Changed counts cover retained IDs with a different level, stat text,",
             "group or affix side. Tier ranks are derived from eligible levels within one stat family.", "",
             "New pools include " + (", ".join(sorted(tokens - old_tokens)) or "none") + ".",
             "Retired pools include " + (", ".join(sorted(old_tokens - tokens)) or "none") + ".", "",
             "| Pool | Before | After | Added | Removed | Changed | Rank changes |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    detail = []
    for token in sorted(tokens | old_tokens):
        name = token + "_mods.json"
        rows = previous(name, {"mods": []})["mods"]
        rank_tiers(rows)
        old = {r["mod_id"]: r for r in rows}
        new = {r["mod_id"]: r for r in files.get(name, {"mods": []})["mods"]}
        common = old.keys() & new.keys()
        added, removed = new.keys() - old.keys(), old.keys() - new.keys()
        changed = {k for k in common if any(old[k][f] != new[k][f]
                                           for f in ("level", "text", "group", "affix_type"))}
        ranks = {k for k in common if old[k]["tier"] != new[k]["tier"]}
        lines.append(f"| {token} | {len(old)} | {len(new)} | {len(added)} | {len(removed)} | "
                     f"{len(changed)} | {len(ranks)} |")
        if token in ("bow", "quiver"):
            detail.extend(["", "## " + token.title(), ""])
            for label, values in (("Newly eligible", added), ("Removed", removed), ("Changed", changed),
                                  ("Re-ranked", ranks)):
                detail.extend([label + " IDs include " + (", ".join(sorted(values)) or "none") + ".", ""])
    detail.extend(["## Additional catalogs", ""])
    for name in ("item_bases.json", "essences_by_class.json", "currency_names.json", "runes.json",
                 "verisium.json", "desecrated_mods.json"):
        before, after = previous(name, {}), files[name]
        if name == "desecrated_mods.json":
            before, after = before["mods"], after["mods"]
        detail.append(f"- {name} changed from {len(before)} to {len(after)} entries.")
    return "\n".join(lines + detail) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Local PoB root at the pinned revision")
    parser.add_argument("--output", type=Path, default=DATA)
    parser.add_argument("--compare-ref", help="Git commit against which to write DATA_DIFF.md")
    parser.add_argument("--check", action="store_true", help="Verify outputs without rewriting")
    parser.add_argument("--dry", action="store_true", help="Validate inputs without rewriting")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = args.source or Path(tmp)
        hashes = inputs(root, args.source is None)
        manifest = DATA / "provenance.json"
        if manifest.is_file():
            previous = json.loads(manifest.read_text(encoding="utf-8"))
            if previous["revision"] == REVISION:
                require(previous["input_sha256_lf"] == hashes, "Source hash mismatch")
        files = generate(root, hashes)
    output = {name: encode(name, value) for name, value in files.items()}
    if args.compare_ref:
        output["DATA_DIFF.md"] = compare(files, args.compare_ref)
    print(files["provenance.json"]["validation"])
    if args.check:
        changed = [name for name, content in output.items()
                   if (args.output / name).read_text(encoding="utf-8") != content]
        require(not changed, f"Out-of-date datasets: {changed}")
    elif not args.dry:
        args.output.mkdir(parents=True, exist_ok=True)
        for name, content in output.items():
            (args.output / name).write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
