"""Exact item state shared by clipboard imports and guided transitions."""
from __future__ import annotations
from dataclasses import dataclass, replace
from catalog import bases

SLOTS = {"Normal": (0, 0), "Magic": (1, 1), "Rare": (3, 3)}


def magic_restriction(base_name):
    """No verified rule for a delta that would give a negative Magic limit."""
    info = bases().get(base_name, {})
    if min(info.get("prefix_delta", 0), info.get("suffix_delta", 0)) < -1:
        return (f"{base_name} has unverified Magic affix limits. "
                "Magic imports and Transmutation are withheld. Check a Rare copy instead.")
    return ""


def capacity(base_name, rarity):
    """Limits at the *resulting* rarity. Unnamed pool simulations use ordinary slots."""
    info = bases()[base_name] if base_name else {}
    if info.get("ambiguous"):
        raise ValueError("Multiple base variants share this name. Verify the exact variant.")
    if "{variant:" in info.get("implicit", ""):
        raise ValueError("This base has variant-dependent implicits. Confirm the variant.")
    if rarity == "Normal":
        return SLOTS[rarity]
    if rarity == "Magic" and (reason := magic_restriction(base_name)):
        raise ValueError(reason)
    p, s = SLOTS[rarity]
    return p + info.get("prefix_delta", 0), s + info.get("suffix_delta", 0)


def validate_origins(affixes):
    if sum(a.crafted for a in affixes) > 1:
        raise ValueError("Only one crafted modifier is allowed.")
    if sum(a.desecrated for a in affixes) > 1:
        raise ValueError("Only one desecrated modifier is supported on ordinary equipment.")
    for a in affixes:
        if a.fractured and a.desecrated:
            raise ValueError("Desecrated modifiers cannot be fractured.")
        if a.crafted and a.desecrated:
            raise ValueError("Crafted and desecrated origins on one modifier are unresolved. Check advanced text.")
        if a.mod_id == "EssenceBreach" and not (a.crafted and a.fractured):
            raise ValueError("Breach requires confirmation of both crafted and fractured markers. "
                             "Paste advanced text to verify this possible legacy modifier.")
        if (a.source == "essence" and not a.crafted) or (a.source == "desecrated" and not a.desecrated):
            raise ValueError("Modifier origin does not agree with its markers. Check advanced text.")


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
        if self.base_name:
            info = bases().get(self.base_name)
            if not info or info["token"] != self.base_token:
                raise ValueError("Check the base name and equipment class.")
            # Never let callers override the catalogue by supplying their own deltas.
            object.__setattr__(self, "prefix_delta", info["prefix_delta"])
            object.__setattr__(self, "suffix_delta", info["suffix_delta"])
        elif self.prefix_delta or self.suffix_delta:
            raise ValueError("Special affix limits require an exact base name.")
        if any(a.affix_type not in ("Prefix", "Suffix") or not a.group or not a.mod_id
               or a.level > self.item_level for a in self.affixes):
            raise ValueError("Check affix sides, groups and minimum item levels.")
        if self.open_pre() < 0 or self.open_suf() < 0:
            raise ValueError("Too many affixes for this base and rarity.")
        if len(self.filled_groups()) != len(self.affixes):
            raise ValueError("Two affixes share a modifier group.")
        validate_origins(self.affixes)

    def max_pre(self):
        return capacity(self.base_name, self.rarity)[0]

    def max_suf(self):
        return capacity(self.base_name, self.rarity)[1]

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
        if isinstance(mod, RolledAffix):
            try:
                validate_origins(self.affixes + (mod,))
            except ValueError:
                return False
        return (self.editable() and mod.level <= self.item_level and mod.group not in self.filled_groups()
                and {"Prefix": self.open_pre(), "Suffix": self.open_suf()}.get(mod.affix_type, 0) > 0)

    def with_added(self, mod, crafted=False):
        new = (mod if isinstance(mod, RolledAffix) else
               RolledAffix(mod.mod_id, mod.affix_type, mod.group, level=mod.level))
        new = replace(new, crafted=crafted or new.crafted)
        if not self.can_add(new):
            raise ValueError("Cannot add this modifier to the current item.")
        return replace(self, affixes=self.affixes + (new,))

    def without(self, affix):
        if not self.editable() or affix not in self.affixes or affix.fractured:
            raise ValueError("Cannot remove this modifier.")
        return replace(self, affixes=tuple(a for a in self.affixes if a != affix))
