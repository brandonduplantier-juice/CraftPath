"""Read-only access to generated, local game data."""
import json
from functools import lru_cache
from pathlib import Path

from respath import resource_path


@lru_cache(maxsize=128)
def table(name):
    return json.loads(Path(resource_path("data", name + ".json")).read_text(encoding="utf8"))


def bases():
    return table("item_bases")


@lru_cache(maxsize=96)
def pool(token):
    if token not in {b['token'] for b in table("bases_index")}:
        raise ValueError("Unsupported equipment class.")
    return {m["mod_id"]: m for m in table(token + "_mods")["mods"] if m.get("weight", 1) > 0}


@lru_cache(maxsize=96)
def essence_goals(token):
    """Stats only a Perfect Essence can add. No orb rolls them, so their weight is zero."""
    cls = next(b["class_name"] for b in table("bases_index") if b["token"] == token)
    rows = {}
    for entry in table("essences_by_class").get(cls, []):
        row = table("essence_mods").get(entry["mod"])
        if row and entry["name"].startswith("Perfect ") and entry["mod"] not in pool(token) and "Display" not in entry["mod"]:
            rows[entry["mod"]] = dict(row, weight=0, essence=entry["name"], level=max(row["level"], entry["lvl"]))
    return rows


@lru_cache(maxsize=96)
def well_goals(token):
    """Stats only the Well of Souls can reveal. No orb rolls them, so their weight is zero."""
    from build_weights import weight_for_base
    return {m["mod_id"]: dict(m, text=m["lines"], weight=0) for m in table("desecrated_mods")["mods"]
            if (weight_for_base(m["tags"], token) or 0) > 0 and m["mod_id"] not in pool(token)}


def goal_pool(token):
    """Everything that can be chosen as a goal: ordinary rolls, Perfect Essence and Well of Souls stats."""
    return {**well_goals(token), **essence_goals(token), **pool(token)}


def genesis_only(token):
    """Modifiers an ordinary ring or belt can carry but currency cannot add."""
    return frozenset(table("genesis_only").get(token, ()))
