"""Resolve PoB eligibility using the modifier's tag order, never base order."""
from __future__ import annotations

import json
from pathlib import Path

from pob_loader import parse_modfile, resolve_weight
from respath import resource_path


def parse_pob_weights(path: str) -> dict:
    return {m.mod_id: m.weights for m in parse_modfile(path)}


def _load_tags():
    index = Path(resource_path("data", "bases_index.json"))
    return {row["token"]: frozenset(row["tags"])
            for row in json.loads(index.read_text(encoding="utf-8"))}


BASE_TAGS = _load_tags()


def weight_for_base(tagweights: dict, base_token: str) -> int | None:
    tags = BASE_TAGS.get(base_token)
    return resolve_weight(tagweights.items(), tags) if tags else None


if __name__ == "__main__":
    from build_pools import main
    main()
