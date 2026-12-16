"""Legacy ordinary-affix, single-step example. See the guided planner for real imports."""
from __future__ import annotations
from dataclasses import dataclass, replace
from item_state import ItemState
from probability import addable_pool
import methods as MX
from prices import load_prices

def cost_of(method_name: str):
    price = load_prices().get("prices", {}).get(method_name)
    return price, "observed" if price is not None else "unavailable"


@dataclass
class Target:
    """Desired final mods, by exact mod_id, each tied to its group + slot."""
    wanted_ids: set[str]
    by_id: dict          # mod_id -> Mod object (for group/type lookup)

    def groups(self) -> dict:
        return {self.by_id[i].group: i for i in self.wanted_ids}


def _missing(state: ItemState, target: Target) -> set[str]:
    have = {a.mod_id for a in state.affixes}
    return target.wanted_ids - have


def _wrong_mod_in_wanted_group(state: ItemState, target: Target):
    """A filled slot whose group we want, but holding the wrong tier/mod."""
    wanted_by_group = target.groups()
    for a in state.affixes:
        if a.group in wanted_by_group and a.mod_id != wanted_by_group[a.group]:
            return a
    return None


def recommend(state: ItemState, target: Target, mods) -> dict:
    """Return the next recommended step and its scoring, or a terminal verdict."""
    if not state.editable() or any(a.fractured or a.desecrated or a.crafted for a in state.affixes):
        return {"unsupported": True, "msg": "Use the guided planner to review item restrictions."}
    missing = _missing(state, target)
    if not missing:
        return {"done": True, "msg": "Target met. Stop and review the actual rolls."}

    # is a slot we need occupied by the wrong mod? that requires risky removal
    blocker = _wrong_mod_in_wanted_group(state, target)
    if blocker:
        return {"unsupported": True, "msg": "Occupied group. Review removal risk in the guided planner."}

    # otherwise we need to ADD a missing mod -> pick the right adder for rarity
    if state.rarity == "Normal":
        method = MX.TRANSMUTE
    elif state.rarity == "Magic" and state.open_slots() > 0 and len(state.affixes) < 2:
        method = MX.AUGMENT
    elif state.rarity == "Magic":
        method = MX.REGAL
    elif state.rarity == "Rare" and state.open_slots() > 0:
        method = MX.EXALT
    else:
        return {"bricked": True,
                "msg": "No open slot of the needed type and no safe recovery. Bricked."}

    # score against the state AS IT WILL BE after this method: a rarity upgrade
    # (Transmute->Magic, Regal->Rare) opens new slots, so the add must be scored
    # at the resulting rarity, not the current one.
    scoring_rarity = method.sets_rarity or state.rarity
    pool = addable_pool(replace(state, rarity=scoring_rarity), mods)
    candidates = [m.mod_id for m in pool if m.mod_id in missing]
    cost, src = cost_of(method.name)
    return {
        "method": method,
        "kind": "add",
        "msg": f"{method.name} can add a modifier. Inspect the result before continuing.",
        "p_useful": None,
        "per_target_p": dict.fromkeys(candidates),
        "exp_attempts_for_any": None,
        "p_within_10": None,
        "eligible_pool_size": len(pool),
        "cost_each": cost, "price_source": src,
        "confidence": method.confidence,
    }


if __name__ == "__main__":
    from app import _load_mod_pool
    mods, _ = _load_mod_pool("bow")
    goal = Target({mods[0].mod_id}, {m.mod_id: m for m in mods})
    print(recommend(ItemState("bow", 82), goal, mods))
