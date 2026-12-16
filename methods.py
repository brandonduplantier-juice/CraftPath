"""Compatibility descriptors for the legacy single-step example.

Use crafting_rules for current planning and operation-specific restrictions.
"""
from __future__ import annotations
from dataclasses import dataclass

from crafting_rules import FLOORS
from item_state import ItemState

ADD = "add_random"
REROLL = "reroll_vals"
REMOVE = "remove_random"
FORCE = "force_mod"


@dataclass(frozen=True)
class Method:
    name: str
    action: str
    requires_rarity: tuple
    sets_rarity: str | None
    needs_open_slot: bool
    confidence: str = "eligibility_only"
    note: str = ""


TRANSMUTE = Method("Orb of Transmutation", ADD, ("Normal",), "Magic", True)
AUGMENT = Method("Orb of Augmentation", ADD, ("Magic",), None, True)
REGAL = Method("Regal Orb", ADD, ("Magic",), "Rare", True)
EXALT = Method("Exalted Orb", ADD, ("Rare",), None, True)
DIVINE = Method("Divine Orb", REROLL, ("Magic", "Rare"), None, False)
ANNUL = Method("Orb of Annulment", REMOVE, ("Magic", "Rare"), None, False)
CHAOS = Method("Chaos Orb", "remove_then_add", ("Rare",), None, False)
ESSENCE = Method("Essence", FORCE, ("Magic",), "Rare", True)
CORE_METHODS = [TRANSMUTE, AUGMENT, REGAL, EXALT, DIVINE, ANNUL]
CURRENCY_MIN_MOD_LEVEL = {}
for family, method in zip(("Transmutation", "Augmentation", "Regal", "Exalted", "Chaos"),
                          (TRANSMUTE, AUGMENT, REGAL, EXALT, CHAOS)):
    CURRENCY_MIN_MOD_LEVEL[method.name] = 1
    for quality, level in zip(("Greater", "Perfect"), FLOORS[family]):
        CURRENCY_MIN_MOD_LEVEL[f"{quality} {method.name}"] = level


def applicable(state: ItemState) -> list[Method]:
    """Core actions for ordinary affixes only."""
    if not state.editable() or any(a.fractured or a.desecrated for a in state.affixes):
        return []
    return [
        m for m in CORE_METHODS
        if state.rarity in m.requires_rarity
        and (m.sets_rarity or not m.needs_open_slot or state.open_slots())
        and (m.action not in (REMOVE, REROLL) or state.affixes)
    ]
