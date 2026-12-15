"""Exact item state shared by clipboard imports and guided transitions."""
from __future__ import annotations
from dataclasses import dataclass, replace

SLOTS = {"Normal": (0, 0), "Magic": (1, 1), "Rare": (3, 3)}


@dataclass(frozen=True)
class RolledAffix:
    mod_id: str
    affix_type: str
    group: str
    crafted: bool = False
    fractured: bool = False
    desecrated: bool = False
    forgemark: bool = False
    tier: int | None = None
    values: tuple[float, ...] = ()
    line: str = ""
    source: str = "base"
    confidence: str = "matched"
    level: int = 0

    @classmethod
    def from_row(cls, row, **flags):
        data = {k: row[k] for k in cls.__dataclass_fields__ if k in row}
        return cls(**(data | flags))


@dataclass(frozen=True)
class ItemState:
    base_token: str
    item_level: int
    rarity: str = "Normal"
    affixes: tuple[RolledAffix, ...] = ()
    base_name: str = ""
    item_class: str = ""
    name: str = ""
    quality: int = 0
    implicits: tuple[str, ...] = ()
    sockets: str = ""
    runes: tuple[str, ...] = ()
    corrupted: bool = False
    locks: tuple[str, ...] = ()
    unknown: tuple[str, ...] = ()
    source: str = "scratch"
    prefix_delta: int = 0
    suffix_delta: int = 0

    def __post_init__(self):
        object.__setattr__(self, "affixes", tuple(self.affixes))
        if self.rarity not in SLOTS or type(self.item_level) is not int or not 1 <= self.item_level <= 100:
            raise ValueError("Use Normal, Magic or Rare equipment with item level 1 to 100.")
        if any(a.affix_type not in ("Prefix", "Suffix") or not a.group or not a.mod_id
               or a.level > self.item_level for a in self.affixes):
            raise ValueError("Check affix sides, groups and minimum item levels.")
        if self.open_pre() < 0 or self.open_suf() < 0:
            raise ValueError("Too many affixes for this base and rarity.")
        if len(self.filled_groups()) != len(self.affixes):
            raise ValueError("Two affixes share a modifier group.")
        if sum(a.crafted for a in self.affixes) > 1:
            raise ValueError("Only one crafted modifier is allowed.")
        if any(a.fractured and a.desecrated for a in self.affixes):
            raise ValueError("Desecrated modifiers cannot be fractured.")

    def max_pre(self):
        return SLOTS[self.rarity][0] + (self.prefix_delta if self.rarity == "Rare" else 0)

    def max_suf(self):
        return SLOTS[self.rarity][1] + (self.suffix_delta if self.rarity == "Rare" else 0)

    def n_pre(self): return sum(a.affix_type == "Prefix" for a in self.affixes)
    def n_suf(self): return sum(a.affix_type == "Suffix" for a in self.affixes)
    def open_pre(self): return self.max_pre() - self.n_pre()
    def open_suf(self): return self.max_suf() - self.n_suf()
    def open_slots(self): return self.open_pre() + self.open_suf()
    def filled_groups(self): return {a.group for a in self.affixes}
    def has_crafted(self): return any(a.crafted for a in self.affixes)

    def editable(self):
        return not (self.corrupted or self.unknown or self.locks or any(a.forgemark for a in self.affixes))

    def can_add(self, mod):
        return (self.editable() and mod.level <= self.item_level and mod.group not in self.filled_groups()
                and {"Prefix": self.open_pre(), "Suffix": self.open_suf()}.get(mod.affix_type, 0) > 0)

    def with_added(self, mod, crafted=False):
        if not self.can_add(mod):
            raise ValueError("Cannot add this modifier to the current item.")
        new = (mod if isinstance(mod, RolledAffix) else
               RolledAffix(mod.mod_id, mod.affix_type, mod.group, level=mod.level))
        return replace(self, affixes=self.affixes + (replace(new, crafted=crafted or new.crafted),))

    def without(self, affix):
        if not self.editable() or affix not in self.affixes or affix.fractured:
            raise ValueError("Cannot remove this modifier.")
        return replace(self, affixes=tuple(a for a in self.affixes if a != affix))
