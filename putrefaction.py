"""Legacy, experimental reveal model. No game probability is established.

This calculation assumes the target is in a supplied named-lord pool, uniform
draws without replacement within one reveal, and independent repeated reveals.
It cannot infer the chance of an ordinary modifier or an unknown reveal mix.
"""
from __future__ import annotations
import json
import math
import os
from dataclasses import dataclass

from respath import resource_path
DATA = resource_path("data")

# Experimental input only, not a verified reveal count.
DEFAULT_OPTIONS_PER_REVEAL = 3


def _per_base_pool_size(base_token: str, affix_type: str, lord=None):
    """Return only a known token's exclusive pool. Never substitute another base."""
    if affix_type not in ("Prefix", "Suffix"):
        return None, None
    try:
        with open(os.path.join(DATA, "desecrated_per_base.json"), encoding="utf-8") as fh:
            entry = json.load(fh)["bases"][base_token]
        if lord:
            size = entry["lord_split"][lord][int(affix_type == "Suffix")]
        else:
            size = entry[affix_type.lower()]
        return size, entry["source"]
    except (OSError, KeyError, ValueError, TypeError):
        return None, None


def p_hit_one_target(pool_size: int, slots: int, options_per_reveal: int,
                     n_targets: int = 1) -> float:
    """P(reveal at least one of n_targets desirable mods) over `slots` reveals,
    each showing `options_per_reveal` distinct options from a pool of pool_size,
    choosing the best. Uniform pool (reveal weights unpublished).

    Per reveal, P(a target appears among the shown options) =
       1 - C(pool_size - n_targets, k) / C(pool_size, k)
    Under independence, P(>=1 hit) = 1 - (1 - p_one)^slots.
    """
    from math import comb
    if min(pool_size, n_targets, slots, options_per_reveal) <= 0:
        return 0.0
    k = min(options_per_reveal, pool_size)
    nt = min(n_targets, pool_size)
    p_one = 1.0 - (comb(pool_size - nt, k) / comb(pool_size, k) if pool_size - nt >= k else 0.0)
    return 1.0 - (1.0 - p_one) ** slots


@dataclass
class PutrefactionPlan:
    base: str
    affix_type: str            # which side the target sits on
    target_count: int          # how many desirable mods qualify as a "hit"
    lord: str | None
    pool_size: int
    slots: int
    options_per_reveal: int
    p_hit: float
    attempt_cost: float | None
    expected_attempts: float
    expected_cost: float | None
    note: str


def plan_putrefaction(base: str, affix_type: str, *, target_count=1, lord=None,
                      slots=3, options_per_reveal=DEFAULT_OPTIONS_PER_REVEAL,
                      attempt_cost=None, fractured=False):
    """Conditional trial for a known exclusive pool. No live cost fallback."""
    if fractured or not (1 <= slots <= 3 and 1 <= options_per_reveal <= 6):
        return None  # an unspecified fractured side cannot be accounted for
    if attempt_cost is not None and (not math.isfinite(attempt_cost) or attempt_cost < 0):
        return None
    size, source = _per_base_pool_size(base, affix_type, lord)
    if not size or not 1 <= target_count <= size:
        return None
    p = p_hit_one_target(size, slots, options_per_reveal, target_count)
    return PutrefactionPlan(
        base=base, affix_type=affix_type, target_count=target_count, lord=lord,
        pool_size=size, slots=slots, options_per_reveal=options_per_reveal,
        p_hit=p, attempt_cost=attempt_cost, expected_attempts=1 / p,
        expected_cost=attempt_cost / p if attempt_cost is not None else None,
        note=f"Experimental uniform model conditional on exclusive reveals. {source}. "
             "Ordinary rolls, group blocking and actual reveal rates unknown.",
    )
