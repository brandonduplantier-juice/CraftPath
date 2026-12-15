"""
pob_loader.py
Parse Path of Building (PoE2) ModItem.lua into structured mod records.

Source of truth: PathOfBuildingCommunity/PathOfBuilding-PoE2,
  src/Data/ModItem.lua  (one mod per line, pinned by build_pools.py).

Each mod line looks like:
  ["Strength1"] = { type = "Suffix", affix = "of the Brute", "+(5-8) to Strength",
     statOrder = {991}, level = 1, group = "Strength",
     weightKey = {"ring","amulet",...}, weightVal = {1,1,...}, ... },

The same fields exist (under different names) in the RePoE poe2 JSON export
(spawn_weights / groups / required_level / stats), so the rest of the engine
consumes the normalized Mod dataclass below and is source-agnostic.
"""
from __future__ import annotations
import re, json
from dataclasses import dataclass, field, asdict

_KEY      = re.compile(r'^\s*\["(.+?)"\]\s*=\s*\{')
_TYPE     = re.compile(r'\btype\s*=\s*"(\w+)"')
_AFFIX    = re.compile(r'\baffix\s*=\s*"(.*?)"')
_LEVEL    = re.compile(r'\blevel\s*=\s*(\d+)')
_GROUP    = re.compile(r'\bgroup\s*=\s*"(.+?)"')
_WKEY     = re.compile(r'weightKey\s*=\s*\{(.*?)\}')
_WVAL     = re.compile(r'weightVal\s*=\s*\{(.*?)\}')
# stat lines sit between the affix field and statOrder, as bare quoted strings
_STATBLK  = re.compile(r'affix\s*=\s*"[^"]*"\s*,\s*(.*?)\s*,?\s*statOrder')
_QUOTED   = re.compile(r'"([^"]*)"')
_RANGE    = re.compile(r'\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)')
_TAGS     = re.compile(r'modTags\s*=\s*\{(.*?)\}')


def resolve_weight(pairs, tags):
    """First matching key in the modifier definition wins, including zero."""
    for key, value in pairs:
        if key == "default" or key in tags:
            return value
    return None


@dataclass
class Mod:
    mod_id: str
    affix_type: str                 # "Prefix" | "Suffix"
    affix_name: str                 # e.g. "of the Brute"
    text: list[str]                 # raw stat lines, e.g. ["+(5-8) to Strength"]
    ranges: list[tuple[float, float]]   # numeric (min,max) pairs pulled from text
    level: int                      # item level required for this tier
    group: str                      # mods sharing a group are mutually exclusive
    weights: dict[str, int] = field(default_factory=dict)  # base_token -> weight
    _ordered_weights: list = field(default_factory=list)   # [(tag, weight)] in PoB order
    source: str = "base"                                   # base | desecrated | essence
    mod_tags: list[str] = field(default_factory=list)

    def weight_for(self, base_token: str) -> int:
        """Raw eligibility value for a single tag, not a probability."""
        return self.weights.get(base_token, 0)

    def weight_for_tags(self, tags: list[str]) -> int:
        """Resolved weight for a base described by an ordered tag list.

        PoB stores weights per TAG (e.g. 'weapon', 'one_hand_weapon', 'dagger'),
        not per base. A mod's weightKey lists tags in priority order; the FIRST
        tag that the base possesses determines the weight (this is how the game
        resolves it). 'default' is the catch-all fallback. We honor that order:
        walk this mod's weight keys in their stored order and return the weight
        of the first key the base's tag set contains.
        """
        return resolve_weight(self._ordered_weights, set(tags)) or 0


def _detect_source(mod_id: str) -> str:
    """Classify a mod by its crafting source from its id.
    Desecrated (Well of Souls / Abyssal) mods carry 'Abyss' + a lord name."""
    mid = mod_id.lower()
    if "abyss" in mid or "ulaman" in mid or "amanamu" in mid or "kurgal" in mid:
        return "desecrated"
    return "base"


def parse_modfile(path: str) -> list[Mod]:
    mods: list[Mod] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            km = _KEY.search(line)
            tm = _TYPE.search(line)
            if km and not tm and str(path).endswith("ModItem.lua"):
                raise ValueError(f"Missing modifier type for {km.group(1)}")
            if not km or not tm:
                continue
            wk = _WKEY.search(line)
            wv = _WVAL.search(line)
            weights: dict[str, int] = {}
            ordered: list = []
            if wk and wv:
                keys = _QUOTED.findall(wk.group(1))
                vals = [int(x) for x in re.findall(r"-?\d+", wv.group(1))]
                if len(keys) != len(vals) or len(keys) != len(set(keys)):
                    raise ValueError(f"Malformed eligibility for {km.group(1)}")
                weights = dict(zip(keys, vals))
                ordered = list(zip(keys, vals))

            text: list[str] = []
            sb = _STATBLK.search(line)
            if sb:
                text = [t for t in _QUOTED.findall(sb.group(1)) if t]
            ranges = [(json.loads(a), json.loads(b)) for blk in text for a, b in _RANGE.findall(blk)]
            mt = _TAGS.search(line)

            am = _AFFIX.search(line)
            lm = _LEVEL.search(line)
            gm = _GROUP.search(line)
            if not (am and lm and gm and wk and wv and text):
                raise ValueError(f"Incomplete modifier {km.group(1)}")
            mods.append(Mod(
                mod_id=km.group(1),
                affix_type=tm.group(1),
                affix_name=am.group(1),
                text=text,
                ranges=ranges,
                level=int(lm.group(1)),
                group=gm.group(1),
                weights=weights,
                _ordered_weights=ordered,
                source=_detect_source(km.group(1)),
                mod_tags=_QUOTED.findall(mt.group(1)) if mt else [],
            ))
    return mods


# tag sets per base type, read from PoB Bases/*.lua (type -> sorted tag list).
_TAGS_RE = re.compile(r"tags\s*=\s*\{([^}]*)\}")
_TYPE_RE = re.compile(r'type\s*=\s*"([^"]+)"')

def base_tag_sets(bases_dir: str) -> dict:
    """Map item 'type' (e.g. 'Dagger') -> set of tags it carries."""
    import os
    out: dict[str, set] = {}
    for fn in os.listdir(bases_dir):
        if not fn.endswith(".lua"):
            continue
        with open(os.path.join(bases_dir, fn), encoding="utf-8") as fh:
            cur_type = None
            for line in fh:
                tm = _TYPE_RE.search(line)
                if tm and "itemBases" in line or (tm and line.strip().startswith("type")):
                    cur_type = tm.group(1)
                gm = _TAGS_RE.search(line)
                if gm and cur_type:
                    tags = {t.strip() for t in gm.group(1).split(",")
                            if "=" in t and t.split("=")[1].strip() == "true"
                            for t in [t.split("=")[0]]}
                    out.setdefault(cur_type, set()).update(tags)
    return out


def pool_for_base(mods: list[Mod], base_tags) -> list[Mod]:
    """All mods that can roll on a base, given its TAG set (list/iterable).

    Accepts either a tag iterable (preferred) or a single token string (legacy).
    """
    if isinstance(base_tags, str):
        tags = [base_tags]
    else:
        tags = list(base_tags)
    return [m for m in mods if m.weight_for_tags(tags) > 0]


def dump_pool(mods: list[Mod], base_tags, out_path: str, base_label: str = None) -> int:
    if isinstance(base_tags, str):
        tags = [base_tags]
    else:
        tags = list(base_tags)
    pool = pool_for_base(mods, tags)
    rows = []
    for m in pool:
        d = asdict(m)
        d["weight"] = m.weight_for_tags(tags)    # resolved weight for this base
        d.pop("weights"); d.pop("_ordered_weights", None)
        d["source"] = m.source
        rows.append(d)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"base": base_label or (tags[0] if tags else "?"),
                   "tags": tags, "weights_source": "eligibility_only",
                   "count": len(rows), "mods": rows}, fh, indent=2)
    return len(rows)


if __name__ == "__main__":
    # Preserve the single-pool command for inspection. Resolve the current
    # tag set explicitly instead of conflating, for example, all staff types.
    import argparse
    from pathlib import Path
    from build_pools import DATA, read_bases, record, rank_tiers, encode

    parser = argparse.ArgumentParser()
    parser.add_argument("mods", type=Path)
    parser.add_argument("bases", type=Path)
    parser.add_argument("item_type", help="Exact pool token or unambiguous class")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if DATA in args.output.resolve().parents:
        parser.error("Use python build_pools.py to update all shipped catalogs together.")
    if args.bases.name != "Bases":
        parser.error("Expected a Path of Building src/Data/Bases directory.")
    _, _, categories = read_bases(args.bases.parent)
    choices = [token for token, group in categories.items() if group["class_name"] == args.item_type]
    if args.item_type in categories:
        choices = [args.item_type]
    if len(choices) != 1:
        parser.error("Specify one exact pool token. Available: " + ", ".join(choices or categories))
    token = choices[0]
    tags = set.intersection(*map(set, categories[token]["sets"]))
    rows = [record(m, "base") for m in pool_for_base(parse_modfile(args.mods), tags)]
    rank_tiers(rows)
    blob = {"base": token, "token": token, "count": len(rows),
            "weights_source": "eligibility_only", "mods": rows}
    args.output.write_text(encode(args.output.name, blob), encoding="utf-8")
