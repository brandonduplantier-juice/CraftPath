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


def genesis_only(token):
    """Modifiers an ordinary ring or belt can carry but currency cannot add."""
    return frozenset(table("genesis_only").get(token, ()))
