"""Versioned operations for exact item states. Evidence and boundaries in MECHANICS.md."""
from dataclasses import dataclass, replace

from catalog import bases, genesis_only, pool, table, well_goals
from item_state import ItemState, RolledAffix, magic_restriction

PATCH = "1.0.1"
FLOORS = {
    "Transmutation": (44, 70), "Augmentation": (44, 70),
    "Regal": (35, 50), "Exalted": (35, 50),
    "Chaos": (35, 50), "Forgemark": (35, 50),
}
UPGRADES = {
    "Transmutation": ("Normal", "Magic"), "Augmentation": ("Magic", "Magic"),
    "Regal": ("Magic", "Rare"), "Exalted": ("Rare", "Rare"), "Chaos": ("Rare", "Rare"),
}
ORB = {}
for family in UPGRADES:
    name = "Orb of " + family if family in ("Transmutation", "Augmentation") else family + " Orb"
    for prefix, floor in zip(("", "Greater ", "Perfect "), (0, *FLOORS[family])):
        ORB[prefix + name] = (family, floor)

IRON = ("Crimson Iron", "Sanguine Iron", "Sovereign Iron")
HIDE = ("Scarlet Hide", "Incurable Hide", "Undying Hide")
GOLD = ("Vermilion Gold", "Auric Gold", "Eternal Gold")
# GGG's Full Release page exposes these limits in the item tooltips under
# "Reforge Your Items". A maximum ITEM level is separate from a minimum
# MODIFIER level. Abbreviated currency descriptions omit the former.
# No source checked on 2026-12-24 lists a cap for the higher tiers, and one guide
# applies them to item level 82 gear, so they are offered with a tooltip warning.
FORGEMARK_MAX_ITEM_LEVEL = {IRON[0]: 64, HIDE[0]: 64, GOLD[0]: 64}
UNCONFIRMED_CAP = "No item level limit is listed for this mark, but the game maker has not confirmed that. Read its tooltip before using it."
OMENS = {"Omen of " + hand + " " + kind: (family, side)
         for hand, side in (("Sinistral", "Prefix"), ("Dextral", "Suffix"))
         for kind, family in (("Coronation", "Regal"), ("Exaltation", "Exalted"),
                              ("Erasure", "Chaos"), ("Annulment", "Annulment"),
                              ("Crystallisation", "Perfect Essence"))}
# This one steers by modifier level, not by side.
WHITTLING = "Omen of Whittling"
UNSUPPORTED = {
    "Flux": "One random modifier transforms. Compatible replacement sets and protections are unresolved.",
    "Verisium": "Import the resulting Runeforged base. Conversion recipes are not modeled.",
    "Celestial Alloy": "Martial effect is now critical chance. Alloy combinations are not verified.",
    "Upgrading Forgemark": "Acts 1 and 2 only, item level at most 35. Campaign context is unknown.",
    "Bloodmark": "Exclusive Bloodforged pool unavailable.",
}
# Bone tooltips: a maximum ITEM level for Gnawed and a minimum MODIFIER level for Ancient.
BONES = {f"{grade} {kind}": (floor, cap) for kind in ("Jawbone", "Rib", "Collarbone")
         for grade, floor, cap in (("Gnawed", 0, 64), ("Preserved", 0, None), ("Ancient", 40, None))}
NECROMANCY = {"Omen of Sinistral Necromancy": "Prefix", "Omen of Dextral Necromancy": "Suffix"}
LORDS = {"Omen of the Sovereign": "ulaman", "Omen of the Liege": "amanamu", "Omen of the Blackblooded": "kurgal"}
EXTRAS = ("Orb of Annulment", "Orb of Alchemy", "Divine Orb", "Fracturing Orb")


def marks(cls):
    if cls in ("Ring", "Amulet"):
        return GOLD
    if cls in ("Body Armour", "Boots", "Gloves", "Helmet", "Belt", "Focus",
               "Buckler", "CrestShield", "TowerShield", "Targe"):
        return HIDE
    return IRON


def bones(cls):
    armour = marks(cls) == HIDE and cls != "Belt"
    kind = "Rib" if armour else "Collarbone" if cls in ("Ring", "Amulet", "Belt") else "Jawbone"
    return [name for name in BONES if name.endswith(" " + kind)]


def lord_omens(cls):
    """The tooltip says Weapon or Jewellery. Quivers, traps and belts are left out because that is not clear."""
    return [] if marks(cls) == HIDE or cls in ("Quiver", "TrapTool") else list(LORDS)


def methods(cls):
    essences = [e["name"] for e in table("essences_by_class").get(cls, [])
                if e["mod"] and e["mod"] in table("essence_mods") and e["name"] not in (
                    "Essence of Delirium", "Essence of Insanity", "Essence of Hysteria", "Essence of Horror")]
    perfect = any(name.startswith("Perfect ") for name in essences)
    omens = [name for name, (family, _) in OMENS.items() if perfect or family != "Perfect Essence"]
    return [*ORB, *EXTRAS, *marks(cls), *omens, WHITTLING, *bones(cls), *NECROMANCY, *lord_omens(cls), *essences]


def additions(state, floor=0, side=None):
    """All legal ordinary rolls, including tiers that miss a goal."""
    if not state.editable() or state.item_level < floor:
        return ()
    groups = state.filled_groups()
    free = {"Prefix": state.open_pre(), "Suffix": state.open_suf()}
    excluded = genesis_only(state.base_token)
    candidates = [m for m in pool(state.base_token).values() if m["level"] <= state.item_level
                  and m["mod_id"] not in excluded
                  and m["group"] not in groups and free[m["affix_type"]] > 0
                  and (not side or m["affix_type"] == side)]
    highest = {}
    for row in candidates:
        highest[row["group"]] = max(row["level"], highest.get(row["group"], 0))
    return tuple(m for m in candidates if m["level"] >= min(floor, highest[m["group"]]))


@dataclass(frozen=True)
class Option:
    currency: str
    reason: str
    rolls: tuple[dict, ...] = ()
    at_risk: tuple[RolledAffix, ...] = ()
    irreversible: bool = False
    omen: str = ""
    forced: bool = False
    repeat: int = 1
    uncertain: bool = False


def lowest_level(item):
    """Removable lines an Omen of Whittling could take. Empty when that is not certain.

    It removes the lowest level modifier, which is not the same as the lowest
    tier. No source settles a tie or a lower locked line, so a tie puts every
    tied line at risk and a lower locked line rules the Omen out.
    """
    if not item.affixes or any(a.level < 1 for a in item.affixes):
        return ()
    least = min(a.level for a in item.affixes)
    lowest = tuple(a for a in item.affixes if a.level == least)
    return () if any(a.fractured for a in lowest) else lowest


def candidates(item: ItemState):
    """Enumerate actions without scoring them. Do not commit a random result."""
    if not item.editable():
        return
    removable = tuple(a for a in item.affixes if not a.fractured)
    for name, (family, floor) in ORB.items():
        required, result = UPGRADES[family]
        if required != item.rarity or floor > item.item_level:
            continue
        if result == "Magic" and magic_restriction(item.base_name):
            continue
        after = replace(item, rarity=result)
        steering = [(None, "")] + [(side, omen) for omen, (kind, side) in OMENS.items() if kind == family]
        if family == "Chaos":
            steering.append((None, WHITTLING))
        for side, omen in steering:
            if family == "Chaos":
                risk = (lowest_level(item) if omen == WHITTLING else
                        tuple(a for a in removable if not side or a.affix_type == side))
                if not risk:
                    continue
                pools = [additions(item.without(a), floor) for a in risk]
                if not all(pools):
                    continue
                rows = {m["mod_id"]: m for entries in pools for m in entries}
                text = ("Remove the lowest level modifier, then roll a replacement. Level is not the same as tier. "
                        "Hover the item with the Omen active and check which line is marked before you click."
                        if omen == WHITTLING else
                        "Remove one random eligible modifier, then roll a replacement. "
                        "The pool shown is the union across removals.")
                yield Option(name, text, tuple(rows.values()),
                             risk, True, omen, uncertain=True)
            else:
                rows = additions(after, floor, side)
                if rows:
                    desc = f"Add one random {side.lower() if side else 'modifier'}."
                    if result != required:
                        desc += f" The item becomes {result}."
                    if floor:
                        desc += f" Level {floor} floor, with the last-tier exception."
                    yield Option(name, desc, rows, omen=omen)
    if item.rarity == "Normal" and not item.affixes and not (item.prefix_delta or item.suffix_delta):
        yield Option("Orb of Alchemy", "Upgrade to Rare with four random modifiers. "
                     "The pool shows first-roll eligibility.", additions(replace(item, rarity="Rare")),
                     irreversible=True, repeat=4, uncertain=True)
    if removable and any("(" in t for a in removable for t in pool(item.base_token).get(a.mod_id, {}).get("text", [])):
        yield Option("Divine Orb", "Reroll numeric values within their tiers. Good rolls can decrease.",
                     at_risk=removable, irreversible=True, uncertain=True)
    if removable:
        for omen, side in [("", None)] + [(o, s) for o, (f, s) in OMENS.items() if f == "Annulment"]:
            risk = tuple(a for a in removable if not side or a.affix_type == side)
            if risk:
                yield Option("Orb of Annulment", "Remove one eligible modifier. Adding a new one costs extra.",
                             at_risk=risk, irreversible=True, omen=omen)
    if item.rarity == "Rare" and not any(a.fractured for a in item.affixes):
        eligible = tuple(a for a in removable if not a.desecrated)
        if len(eligible) >= 4:
            yield Option("Fracturing Orb", "Permanently lock one eligible modifier at random.",
                         at_risk=eligible, irreversible=True, uncertain=True)
        for target in eligible:
            if target.crafted:
                continue
            for mark, floor in zip(marks(item.item_class), (0, *FLOORS["Forgemark"])):
                maximum = FORGEMARK_MAX_ITEM_LEVEL.get(mark)
                if item.item_level < floor or maximum is not None and item.item_level > maximum:
                    continue
                rows = additions(item.without(target), floor, target.affix_type)
                if rows:
                    yield Option(mark, f"Put one mark on “{target.line}”. Then use Varric’s Reforging Bench. "
                                 "The new random modifier becomes permanently fractured. "
                                 "Ordinary pool shown for reference. No guaranteed replacement."
                                 + (f" New modifiers are level {floor} or higher. {UNCONFIRMED_CAP}" if floor else ""),
                                 rows, (target,), True, uncertain=True)
    yield from _desecrate(item, removable)
    if not item.has_crafted():
        ordinary = pool(item.base_token)
        for entry in table("essences_by_class").get(item.item_class, []):
            name, mid = entry["name"], entry["mod"]
            row = ordinary.get(mid) or table("essence_mods").get(mid)
            if not row or max(entry["lvl"], row["level"]) > item.item_level:
                continue
            if row["group"] in item.filled_groups() or "Display" in mid:
                continue
            breach = name == "Essence of the Breach"
            special = name.startswith("Perfect ") or breach
            if name not in methods(item.item_class) or (entry["lvl"] == 1 and not breach):
                continue
            if name.startswith("Perfect "):
                if item.rarity == "Rare":
                    yield from _perfect_essence(item, name, row, removable)
                continue
            if special:
                if item.rarity != "Rare" or not removable or (breach and len(removable) < len(item.affixes)):
                    continue
                outcomes = [item.without(a) for a in removable]
            elif item.rarity == "Magic" and mid in ordinary:
                outcomes = [replace(item, rarity="Rare")]
            else:
                continue
            forced = RolledAffix.from_row(row, crafted=True, fractured=breach)
            if not all(s.can_add(forced) for s in outcomes):
                continue
            for s in outcomes:
                s.with_added(forced)  # validate every branch before exposing this action
            yield Option(name, ("Remove one random modifier and add " if special else
                                "Upgrade Magic to Rare and add ") + " / ".join(row["text"]) +
                         (" as a fractured crafted modifier." if breach else " as a crafted modifier."),
                         (row,), removable if special else (), special, forced=True)


def _revealable(item, floor, side=None, lord=None):
    """Everything the Well of Souls could offer: that side's ordinary rolls and the lords' own stats."""
    groups = item.filled_groups()
    free = {"Prefix": item.open_pre(), "Suffix": item.open_suf()}
    special = tuple(m for m in well_goals(item.base_token).values()
                    if m["level"] <= item.item_level and m["group"] not in groups and free[m["affix_type"]] > 0
                    and (not side or m["affix_type"] == side) and (not lord or m["lord"] == lord))
    return special if lord else special + additions(item, floor, side)


def _desecrate(item, removable):
    """Add one hidden modifier with a bone, then choose one of three at the Well of Souls.

    A full item loses a random modifier of the same side. What an Omen does when
    only the other side is open is not documented, so that case is not offered.
    """
    if item.rarity != "Rare" or any(a.desecrated for a in item.affixes):
        return
    steering = [("", None, None), *((omen, side, None) for omen, side in NECROMANCY.items()),
                *((omen, None, LORDS[omen]) for omen in lord_omens(item.item_class))]
    for bone in bones(item.item_class):
        floor, cap = BONES[bone]
        if floor > item.item_level or cap is not None and item.item_level > cap:
            continue
        for omen, side, lord in steering:
            if item.open_slots():
                risk, pools = (), [_revealable(item, floor, side, lord)]
            else:
                risk = tuple(a for a in removable if not side or a.affix_type == side)
                pools = [_revealable(item.without(a), floor, a.affix_type, lord) for a in risk]
            if not pools or not all(pools):
                continue
            rows = {m["mod_id"]: m for entries in pools for m in entries}
            text = f"Add one hidden {side.lower() if side else 'modifier'}, then reveal it at the Well of Souls and keep one of three."
            if risk:
                text += " The item is full, so one random modifier is removed first."
            if lord:
                text += f" The Omen guarantees a {lord.title()} modifier."
            yield Option(bone, text, tuple(rows.values()), risk, bool(risk), omen, uncertain=True)


def _perfect_essence(item, name, row, removable):
    """Remove one modifier, then add the Essence's own. A full side gives up one of its lines."""
    side = row["affix_type"]
    full = not (item.open_pre() if side == "Prefix" else item.open_suf())
    forced = RolledAffix.from_row(row, crafted=True)
    plain = tuple(a for a in removable if not full or a.affix_type == side)
    steered = [(omen, tuple(a for a in plain if a.affix_type == s))
               for omen, (family, s) in OMENS.items() if family == "Perfect Essence"]
    # An Omen is only worth paying for when it narrows what can be lost.
    for omen, risk in [("", plain)] + [(o, r) for o, r in steered if r != plain]:
        if not risk or not all(item.without(a).can_add(forced) for a in risk):
            continue
        lost = f" The {side.lower()} side is full, so a {side.lower()} is removed." if full else ""
        yield Option(name, "Remove one random modifier and add " + " / ".join(row["text"]) +
                     " as a crafted modifier." + lost, (row,), risk, True, omen=omen, forced=True)


def utility(item):
    """Separate non-affix operations. Never infer a rune or a quality roll."""
    if not item.editable():
        return []
    base = bases()[item.base_name]
    result = []
    caster = item.item_class in ("Wand", "Staff", "Sceptre")
    if item.quality < 20 and "quality" in base:
        if caster:
            result.append("Arcanist's Etcher")
        elif "weapon" in base:
            result.append("Blacksmith's Whetstone")
        elif "armour" in base:
            result.append("Armourer's Scrap")
    if not item.sockets and not item.runes and base.get("socketLimit", 0) and (
            "armour" in base or "weapon" in base or item.item_class in ("Wand", "Staff")):
        result.append("Artificer's Orb")
    return result
