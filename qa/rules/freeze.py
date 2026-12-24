"""Reproduce the independent, compact, pinned PoB oracle. Review changes manually.

Usage: python -m qa.rules.freeze <PoB-root> > candidate.json
Reads source data directly. No CraftPath generation or eligibility functions.
Item data (c) Grinding Gear Games. See data/POB_LICENSE.txt.
"""
import hashlib
import json
from pathlib import Path
import re
import sys

src = Path(sys.argv[1])
manifest = json.loads(Path("data/provenance.json").read_text())
assert manifest["revision"] == "e149e23ace8f0af29a50b385d0703c28b3b74701"


def load(name):
    path = "src/Data/" + name
    raw = (src / path).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(raw).hexdigest() == manifest["input_sha256_lf"][path]
    return raw.decode()


# The app inventory specifies what to test, never which affixes should be eligible.
catalog = json.loads(Path("data/item_bases.json").read_text(encoding="utf8"))
bases, caps = {}, {}
for rel in manifest["input_sha256_lf"]:
    if "/Bases/" not in rel:
        continue
    for block in load(rel.split("Data/")[1]).split("itemBases[")[1:]:
        name = re.search(r'\bname = "([^"]+)"', block)[1]
        if name not in catalog or not block.startswith('"' + catalog[name]["id"] + '"'):
            continue
        tags = re.findall(r'(\w+) = true', re.search(r'tags = \{([^}]+)', block)[1])
        deltas = {side: int(n) for n, side in re.findall(r'([+-]\d) (Prefix|Suffix) Modifiers? allowed', block)}
        if deltas:
            caps[name] = [deltas.get("Prefix", 0), deltas.get("Suffix", 0), "{variant:" in block]
        if deltas or catalog[name].get("ambiguous") or "{variant:" in block:
            continue
        cls = re.search(r'\btype = "([^"]+)"', block)[1]
        cls = {"Tower Shield": "Shield", "Buckler": "Shield", "Targe": "Shield",
               "Crest Shield": "Shield", "Quarterstaff": "Staff"}.get(cls, cls)
        lvl = re.search(r'req = \{ level = (\d+)', block)
        bases[name] = (tags, cls, int(lvl[1]) if lvl else 0)

essences, forced = {}, set()
for line in load("Essence.lua").splitlines():
    if "tierLevel" not in line:
        continue
    name = re.search(r'name = "([^"]+)"', line)[1]
    tier = int(re.search(r'tierLevel = (\d+)', line)[1])
    for cls, mid in re.findall(r'\["([^"]+)"\] = "([^"]+)"', line):
        essences.setdefault(cls, {})[name] = [mid, tier]
        forced.add(mid)

mods, table = {}, {}
for line in load("ModItem.lua").splitlines():
    match = re.search(r'\["([^"]+)"\] = \{ type = "(Prefix|Suffix)".*?level = (\d+), group = "([^"]+)"', line)
    if not match:
        continue
    mid, side, level, group = match.groups()
    tags = re.findall(r'"([^"]+)"', re.search(r'weightKey = \{([^}]*)', line)[1])
    weights = re.findall(r'-?\d+', re.search(r'weightVal = \{([^}]*)', line)[1])
    mods[mid] = [side, int(level), group, bool(re.search(r'\(\d+[-]\d+\)', line))]
    table[mid] = list(zip(tags, map(int, weights), strict=True))

pools, seen = {}, set(forced)
for token in sorted({v["token"] for v in catalog.values()}):
    options = [n for n in bases if catalog[n]["token"] == token]
    name = min(options, key=lambda n: (bases[n][2], n))
    tags, cls, _ = bases[name]
    # First matching key wins, including an explicit zero.
    ids = sorted(mid for mid, entries in table.items()
                 if next((w for t, w in entries if t in tags), 0) > 0)
    pools[token] = dict(base=name, cls=cls, ids=ids)
    # The editor's Genesis Tree tags cover grown items, not ordinary rolls.
    # PoE2DB lists the same rows apart from the normal ring and belt pools.
    if cls in ("Ring", "Belt"):
        ordinary = [t for t in tags if "genesis_tree" not in t]
        pools[token]["grown"] = [mid for mid in ids if not
                                 next((w for t, w in table[mid] if t in ordinary), 0) > 0]
    seen.update(ids)
# Compact sorted indices avoid repeating long identifiers for every pool.
selected = {mid: mods[mid] for mid in sorted(seen) if mid in mods}
indices = {mid: i for i, mid in enumerate(selected)}
for v in pools.values():
    for key in ("ids", "grown"):
        if key in v:
            v[key] = [indices[mid] for mid in v[key]]
print(json.dumps(dict(revision=manifest["revision"], mods=selected, pools=pools,
                      essences=essences, caps=caps), separators=(",", ":")))
