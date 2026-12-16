"""Single-roll model arithmetic. Repetition assumes independent identical trials."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import expm1, fsum, isfinite, log1p


class Provenance(str, Enum):
    VERIFIED = "verified"
    EMPIRICAL = "empirically_estimated"
    USER_SUPPLIED = "user_supplied"
    ASSUMED_UNIFORM = "assumed_uniform"
    ELIGIBILITY_ONLY = "eligibility_only"
    UNKNOWN = "unknown"


def addable_pool(state, mods):
    return [m for m in mods if state.can_add(m) and m.weight_for(state.base_token) > 0]


def hit_probability(state, mods, target_mod_id, *, provenance=Provenance.ELIGIBILITY_ONLY):
    """Unknown odds return None. Unavailable targets have zero probability."""
    pool = addable_pool(state, mods)
    tgt = next((m for m in pool if m.mod_id == target_mod_id), None)
    if tgt is None:
        return 0.
    provenance = Provenance(provenance)
    if provenance == Provenance.ASSUMED_UNIFORM:
        return 1. / len(pool)
    if provenance not in (Provenance.USER_SUPPLIED, Provenance.VERIFIED):
        return None
    weights = [m.weight_for(state.base_token) for m in pool]
    if any(not isfinite(w) for w in weights):
        raise ValueError("Invalid weight.")
    return tgt.weight_for(state.base_token) / fsum(weights)


def expected_attempts(p):
    if p is None:
        return None
    if not 0 <= p <= 1:
        raise ValueError("Probability outside [0, 1].")
    return float("inf") if p == 0 else 1. / p


def prob_within(p, n: int):
    if p is None:
        return None
    if type(n) is not int or n < 0 or not 0 <= p <= 1:
        raise ValueError("Invalid trial count or probability.")
    if n == 0 or p == 0:
        return 0.
    return 1. if p == 1 else -expm1(n * log1p(-p))


@dataclass(frozen=True)
class StepEstimate:
    target: str
    p: float | None
    exp_attempts: float | None
    p_in_10: float | None
    reachable: bool
    provenance: Provenance

    def __str__(self):
        if not self.reachable:
            return f"{self.target}: unavailable on this roll"
        if self.p is None:
            return f"{self.target}: eligible, probability unknown"
        return (f"{self.target} ({self.provenance.value}): p={self.p:.4f}, "
                f"{self.exp_attempts:.1f} independent trials on average")


def estimate_step(state, mods, target_mod_id, *, provenance=Provenance.ELIGIBILITY_ONLY):
    p = hit_probability(state, mods, target_mod_id, provenance=provenance)
    return StepEstimate(target_mod_id, p, expected_attempts(p), prob_within(p, 10),
                        p != 0., Provenance(provenance))
