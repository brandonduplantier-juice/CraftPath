"""Estimated modifier weights from Craft of Exile and PoE2DB, for ranking and cost.

These are community estimates, not game data. Never show them as real odds.
To stop using them, delete data/coe_weights.json or set CRAFTPATH_COE_ODDS=off.
Every plan then goes back to treating eligible modifiers as equally likely.
"""
import os

from catalog import table

EQUAL = dict(source="equal", borrowed=False, sources=[])


def _data():
    if os.environ.get("CRAFTPATH_COE_ODDS", "on").lower() == "off":
        return None
    try:
        return table("coe_weights")
    except FileNotFoundError:
        return None


def for_goals(token, goals):
    """(weights by modifier ID or None, description) for one plan.

    One plan uses one model. If the pool or any wanted stat has no estimate,
    the whole plan uses equal odds instead of mixing the two.
    """
    data = _data()
    weights = data and data["weights"].get(token)
    # A Perfect Essence stat is forced and a Well of Souls stat is never rolled by an orb.
    rolled = [g for g in goals.values() if not {"essence", "lord"} & set(g.get("row", ()))]
    if not weights or not all(any(weights.get(mid) for mid in g["eligible"]) for g in rolled):
        return None, EQUAL
    return weights, dict(source="community", borrowed=token in data["borrowed"], sources=data["sources"])
