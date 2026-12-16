"""Demonstrate eligibility without inferring spawn odds from PoB weights."""
from app import _load_mod_pool
from item_state import ItemState
from probability import estimate_step, addable_pool


def demo():
    mods, _ = _load_mod_pool("bow")
    state = ItemState("bow", item_level=82, rarity="Rare")
    for mod in mods:
        if mod.affix_type == "Prefix" and state.can_add(mod):
            state = state.with_added(mod)
        if state.n_pre() == 2:
            break
    pool = addable_pool(state, mods)
    target = max((m for m in pool if "AttackSpeed" in m.mod_id), key=lambda m: m.level)
    print("Eligible ordinary modifiers:", len(pool))
    print(estimate_step(state, mods, target.mod_id))


if __name__ == "__main__":
    demo()
