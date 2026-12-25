"""Public equipment, goal and method library backed by the pinned game export.

Browsing a record does not authorize a craft. Exact-item eligibility remains in
crafting_rules and guided. The 0.5 guide corpus is preserved as historical text.
"""
from collections import defaultdict
from copy import deepcopy
from functools import lru_cache
import json
from urllib.parse import quote, urlencode

from catalog import bases, pool, table
from crafting_rules import (FORGEMARK_MAX_ITEM_LEVEL, UNCONFIRMED_CAP, GOLD, HIDE,
                            IRON, OMENS, ORB, PATCH, WHITTLING, BONES, LORDS, NECROMANCY, methods)
from prices import LEAGUE


FAMILIES = (("weapons", "Weapons"), ("armour", "Armour"),
            ("offhands", "Shields, foci and quivers"), ("jewellery", "Jewellery"))
SHIELDS = {"Buckler", "CrestShield", "TowerShield", "Targe"}
ARMOUR = {"Body Armour", "Boots", "Gloves", "Helmet"}
REFERENCE_TABLES = {
    "currencies": ("Currencies and materials", "currency_names", "CurrencyNames.lua"),
    "essences": ("Essence effects by equipment class", "essences_by_class", "Essence.lua"),
    "desecrated": ("Desecrated modifiers", "desecrated_mods", "ModVeiled.lua"),
    "runes": ("Runes and augments", "runes", "ModRunes.lua"),
    "verisium": ("Verisium transformation targets", "verisium", "VerisiumCrafts.lua"),
    "corruption": ("Corruption modifiers", "corruption_reference", "ModCorrupted.lua"),
    "crafted": ("Special crafted modifiers", "crafted_reference", "ModItem.lua"),
    "coins": ("Coin modifiers", "coin_reference", "ModAssassinCoin.lua"),
    "excluded-bases": ("Other and unresolved equipment records", "reference_bases", "Bases"),
}


def source(file="ModItem.lua"):
    revision = table("provenance")["revision"]
    return {"label": "PoB2 pinned game export", "url":
            f"https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/tree/{revision}/src/Data/{file}"}


def family_for(item_class):
    if item_class in ARMOUR:
        return "armour"
    if item_class in SHIELDS | {"Focus", "Quiver"}:
        return "offhands"
    if item_class in {"Amulet", "Ring", "Belt"}:
        return "jewellery"
    return "weapons"


def availability(info):
    if info.get("availability") == "unconfirmed":
        return "unconfirmed"
    if info.get("ambiguous"):
        return "ambiguous"
    if "{variant:" in info.get("implicit", ""):
        return "variant_dependent"
    return "available"


def trade_url(base_name, item_level=82, rarity="normal"):
    """Open an official public search; never fetch listings or handle credentials."""
    if base_name not in bases():
        raise ValueError("Choose an exact equipment base from the catalog.")
    if item_level is not None and (type(item_level) is not int or not 1 <= item_level <= 100):
        raise ValueError("Use an item level from 1 to 100.")
    if rarity not in (None, "normal", "magic", "rare"):
        raise ValueError("Choose normal, magic or rare equipment.")
    filters = {}
    if rarity:
        filters["type_filters"] = {"filters": {"rarity": {"option": rarity}}}
    if item_level is not None:
        filters["misc_filters"] = {"filters": {"ilvl": {"min": item_level}}}
    query = {"query": {"status": {"option": "online"}, "type": base_name,
                       "filters": filters}, "sort": {"price": "asc"}}
    return ("https://www.pathofexile.com/trade2/search/poe2/" + quote(LEAGUE, safe="")
            + "?" + urlencode({"q": json.dumps(query, separators=(",", ":"))}))


def _base_record(name, row):
    state = availability(row)
    return dict(name=name, id=row["id"], implicit=row.get("implicit", ""),
                prefix_delta=row.get("prefix_delta", 0), suffix_delta=row.get("suffix_delta", 0),
                availability=state, craftable=state == "available", requirements=row.get("req", {}),
                weapon=row.get("weapon"), armour=row.get("armour"),
                transformed=_transformed(row))


@lru_cache(maxsize=1)
def _transformation_ids():
    return {target["id"] for targets in table("verisium").values() for target in targets}


def _transformed(row):
    return "runeforged" in row["tags"] or row["id"] in _transformation_ids()


@lru_cache(maxsize=1)
def equipment_catalog():
    grouped = defaultdict(list)
    for name, row in bases().items():
        grouped[row["token"]].append(_base_record(name, row))
    families = {key: dict(id=key, family=key, label=label, classes=[]) for key, label in FAMILIES}
    for row in table("bases_index"):
        token = row["token"]
        family = family_for(row["class_name"])
        families[family]["classes"].append(dict(
            token=token, label=row["label"], class_name=row["class_name"],
            availability=row.get("availability", "available"), ordinary_count=row["count"],
            desecrated_count=row["desecrated"],
            bases=sorted(grouped[token], key=lambda b: (not b["craftable"], b["name"])),
            modifiers_url="/api/mods/" + token, desecrated_url="/api/desecrated/" + token,
            essences_url="/api/essences/" + quote(row["class_name"], safe="")))
    return [families[key] for key, _ in FAMILIES]


def _profile(index):
    cls, token = index["class_name"], index["token"]
    if cls in ("Staff", "Wand"):
        element = token.split("_", 1)[1].title() if "_" in token else ""
        skill = "GlobalIncrease" + element + "SpellSkillGemLevelWeapon"
        return "Spell power and cast speed", [cls + "MoreSpellDamage", skill, "IncreasedCastSpeed"]
    if cls == "Sceptre":
        return "Minion skills and Spirit", ["GlobalIncreaseMinionSpellSkillGemLevelWeapon",
                                            "LocalIncreasedSpiritPercent", "AlliesInPresenceAllDamage"]
    if cls == "TrapTool":
        return "Trap levels and physical damage", ["LocalPhysicalDamagePercent",
                                                   "GlobalIncreaseTrapSkillGemLevelWeapon",
                                                   "TrapCooldownRecoveryWeapon"]
    if cls == "Quiver":
        return "Bow damage and attack speed", ["DamageWithBowSkills", "PhysicalDamage", "IncreasedAttackSpeed"]
    if cls == "Focus":
        return "Spell power and energy shield", ["FocusMoreSpellDamage", "LocalEnergyShield", "IncreasedCastSpeed"]
    if cls in SHIELDS:
        return "Life, block and resistance", ["IncreasedLife", "LocalIncreasedBlockPercentage", "FireResistance"]
    if cls == "Boots":
        return "Movement, life and resistance", ["MovementVelocity", "IncreasedLife", "FireResistance"]
    if cls in ARMOUR:
        if token.endswith("_int") and not any(t in index["tags"] for t in ("str_int_armour", "dex_int_armour", "str_dex_int_armour")):
            return "Energy shield and resistance", ["LocalEnergyShield", "LocalEnergyShieldPercent", "FireResistance"]
        return "Life and elemental resistances", ["IncreasedLife", "FireResistance", "ColdResistance"]
    if cls in {"Ring", "Amulet", "Belt"}:
        return "Life and elemental resistances", ["IncreasedLife", "FireResistance", "ColdResistance"]
    return "Physical damage and attack speed", ["LocalPhysicalDamage", "LocalPhysicalDamagePercent", "LocalIncreasedAttackSpeed"]


def _representative(token):
    choices = [(name, row) for name, row in bases().items()
               if row["token"] == token and availability(row) == "available"
               and not row.get("prefix_delta") and not row.get("suffix_delta")]
    if not choices:
        choices = [(name, row) for name, row in bases().items()
                   if row["token"] == token and availability(row) == "available"]
    # Prefer ordinary bases, then an endgame equipment requirement below 70.
    # This is a convenient example, not a claim that it is the best base.
    def order(pair):
        name, row = pair
        level = row.get("req", {}).get("level", 0)
        return (_transformed(row), level > 70, -level, name)
    return min(choices, key=order)[0]


@lru_cache(maxsize=1)
def current_templates():
    """Editable goals for every supported pool; no prices or crafting recipe."""
    result = []
    for index in table("bases_index"):
        if index.get("availability") == "unconfirmed":
            continue
        token = index["token"]
        title, groups = _profile(index)
        rows, selected = pool(token), []
        for group in groups:
            options = [m for m in rows.values() if m["group"] == group and m["level"] <= 82]
            if not options:
                raise ValueError(f"Review current goal profile {token}: {group} is unavailable.")
            # T3, or the weakest available tier when the group has fewer than
            # three tiers. Users can strengthen or replace it in the planner.
            selected.append(min(options, key=lambda m: (abs(m["tier"] - 3), m["level"], m["mod_id"])))
        name = _representative(token)
        goals = [dict(id=m["mod_id"], status="required") for m in selected]
        result.append(dict(id=token + "-starter-goals", title=index["label"] + " · " + title,
                           description="An editable starting point using three compatible ordinary modifier groups. "
                                       "Adjust the tiers and stats for your build; no budget or completed-item price is implied.",
                           family=family_for(index["class_name"]), token=token, class_name=index["class_name"],
                           base_name=name, item_level=82, goals=goals,
                           goal_details=[dict(id=m["mod_id"], text=m["text"], side=m["affix_type"],
                                              tier=m["tier"], level=m["level"]) for m in selected],
                           status="current", patch=PATCH, sources=[source()], trade_url=trade_url(name)))
    return result


@lru_cache(maxsize=1)
def historical_guides():
    archive = deepcopy(table("build_guides"))
    patch = archive["_meta"]["patch"]
    recipes = []
    groups = [(key, cls["label"], slot, rows) for key, cls in archive["classes"].items()
              for slot, rows in cls["slots"].items()]
    groups.extend(("shared", "All classes", slot, rows) for slot, rows in archive["shared_slots"].items()
                  if isinstance(rows, dict))
    for cls, label, slot, rows in groups:
        for budget in ("low", "med", "high"):
            if budget not in rows:
                continue
            recipe = rows[budget]
            wording = json.dumps(recipe).casefold()
            notes = ["These are 0.5 instructions; item names, tiers and modifier eligibility need current-patch review.",
                     "The recorded budget is a historical estimate, not a current trade price or finishing-cost prediction."]
            if "essence" in wording:
                notes.append("The current planner applies ordinary Essences to eligible Magic items and Perfect Essences "
                             "to eligible Rare items. Recheck the starting rarity, grade and forced effect in this guide.")
            if any(word in wording for word in ("desecr", "putrefaction", "well of souls")):
                notes.append("Current desecrated pools are browsable, but reveal and Putrefaction outcomes are not simulated.")
            if any(word in wording for word in ("rune-forg", "runeforg", "verisium")):
                notes.append("Known transformation targets are reference data. Conversion materials, sequence and cost "
                             "are not an executable current recipe.")
            if any(word in wording for word in ("fractur", "whittl")):
                notes.append("Verify current fracturable modifiers and removal restrictions; never infer a protected "
                             "modifier or deterministic loss from this old sequence.")
            recipes.append(dict(recipe, id=f"{cls}-{slot}-{budget}", class_id=cls,
                                class_label=label, slot=slot, budget=budget,
                                title=f"{label} · {slot.title()} · { {'low': 'Low', 'med': 'Mid', 'high': 'High'}[budget]} budget",
                                status="historical", patch=patch, executable=False,
                                cost_status="historical_estimate", review_notes=notes))
    archive.update(status="historical", patch=patch, recipe_count=len(recipes), recipes=recipes,
                   description="Preserved 0.5 guides. Steps, prices, item names and mechanics require current-patch review. "
                               "Use the current equipment catalog and editable goals to plan a new item.",
                   executable=False, cost_status="historical_estimate")
    return archive


@lru_cache(maxsize=1)
def method_catalog():
    result = []
    official = {"label": "Official reviewed patch", "url": table("provenance")["patch_notes"]}
    def add(name, family, summary, requirements, *, status="executable", limitations=None, sources=None):
        result.append(dict(id=name, name=name, family=family, status=status, summary=summary,
                           requirements=requirements, limitations=limitations or [
                               "The planner checks the exact item, protections, available slots and prices.",
                               "Actual random modifier probabilities are unknown."],
                           probabilities="unknown", patch=PATCH, sources=sources or [official, source()]))
    descriptions = {
        "Transmutation": ("Upgrade a Normal item to Magic and add one random modifier.", ["Normal item."]),
        "Augmentation": ("Add a random modifier to a Magic item.", ["Magic item with an eligible open slot."]),
        "Regal": ("Upgrade a Magic item to Rare and add one random modifier.", ["Magic item; resulting Rare capacity must permit the addition."]),
        "Exalted": ("Add one random modifier to a Rare item.", ["Rare item with an eligible open slot."]),
        "Chaos": ("Remove one random eligible modifier and add a random replacement.", ["Rare item with a removable modifier.", "Protected modifiers can be lost unless the action is withheld."]),
    }
    for name, (family, floor) in ORB.items():
        summary, requirements = descriptions[family]
        needs = list(requirements)
        if floor:
            needs.append(f"Minimum modifier level {floor}, with the supported last-tier exception; item level must permit it.")
        add(name, "Orbs", summary, needs)
    add("Orb of Alchemy", "Orbs", "Turn a Normal item into a Rare item with four random modifiers.",
        ["Fresh Normal item; special slot layouts and Magic-item retention are restricted."])
    add("Orb of Annulment", "Orbs", "Remove one random eligible modifier.",
        ["At least one removable modifier.", "Fractured modifiers are not removable."])
    add("Divine Orb", "Orbs", "Reroll numeric values within the existing modifier tiers.",
        ["Eligible numeric rolls.", "Other good mutable rolls can decrease."])
    add("Fracturing Orb", "Fracturing", "Permanently lock a random eligible modifier.",
        ["Rare item with at least four fracturable modifiers and no existing fracture.",
         "Desecrated modifiers cannot be fractured."],
        limitations=["Full routes can use it when locking a wanted line lowers the rough total.",
                     "Locking a modifier alone does not complete an ordinary goal.",
                     "The planner cannot guarantee which modifier is locked."])
    for name, (family, side) in OMENS.items():
        verb = "removal" if family in ("Chaos", "Annulment", "Perfect Essence") else "addition"
        add(name, "Omens", f"Steer the next supported {family} {verb} to a {side.lower()}.",
            ["Activate before the paired currency.", "Requires an eligible modifier or slot on that side."],
            limitations=["The cost includes both materials when both rates are known.",
                         "A selected side does not choose an exact modifier; replacement rules depend on the paired orb."])
    add(WHITTLING, "Omens", "Make the next Chaos Orb remove the lowest level modifier.",
        ["Activate before the Chaos Orb.", "Rare item with a removable modifier."],
        limitations=["Level is not the same as tier. Check which line the item marks before clicking.",
                     "Ties are not documented, so every tied line counts as at risk.",
                     "It is offered for the next step only. Full routes do not use it."])
    for name, (floor, cap) in BONES.items():
        kind = {"Jawbone": "Weapon or quiver", "Rib": "Armour", "Collarbone": "Amulet, ring or belt"}[name.split()[1]]
        add(name, "Well of Souls", "Add one hidden modifier, then reveal it at the Well of Souls and keep one of three.",
            [kind + ".", "Rare item with no desecrated modifier."]
            + ([f"Maximum item level {cap}."] if cap else []) + ([f"Minimum modifier level {floor}."] if floor else []),
            limitations=["No reveal odds are published, so no chance or cost per hit is shown.",
                         "A full item loses one random modifier of the same side.", "Full routes do not use it."])
    for name, effect in {**{omen: f"add only a {side.lower()}" for omen, side in NECROMANCY.items()},
                         **{omen: f"guarantee a random {lord.title()} modifier" for omen, lord in LORDS.items()}}.items():
        add(name, "Omens", f"Make the next bone {effect}.",
            ["Activate before the bone."] + (["Weapon, ring or amulet."] if name in LORDS else []),
            limitations=["Only one Omen per bone is planned."])
    forge_source = {"label": "GGG item tooltips under Reforge Your Items", "url": "https://pathofexile2.com/fullrelease#conquerors"}
    for family, label in ((IRON, "Weapon or quiver"), (HIDE, "Armour or belt"), (GOLD, "Ring or amulet")):
        for name in family:
            cap = FORGEMARK_MAX_ITEM_LEVEL.get(name)
            add(name, "Forgemarks", "Replace a selected eligible modifier with a mark; reforging locks the random replacement.",
                [label + ".", "Rare item with no existing fracture."] + ([f"Maximum item level {cap}."] if cap else []),
                status="executable",
                limitations=(["Choose only an expendable modifier; the new result becomes permanently fractured.",
                              "Crafted and desecrated targets, multiple pending marks and rare interactions are restricted."]
                             + ([] if cap else [UNCONFIRMED_CAP])),
                sources=[forge_source])
    add("Essences", "Essences", "Force the class-specific effect of an eligible Essence.",
        ["Inspect the exact class, grade and forced modifier in the Essence reference.",
         "Ordinary upgrades and Perfect replacements require different item states.",
         "A crafted modifier occupies a real slot."],
        limitations=["Only resolved effects with verified item-state transitions are executable.",
                     "Special, display-only and unresolved effects remain visible as reference."])
    for name, summary in (
        ("Other desecration methods", "Omen of Putrefaction, Omen of Abyssal Echoes, Omen of Light, Altered Collarbones and Essence of the Abyss are not planned."),
        ("Runes and augments", "Inspect socket effects, requirements and bonded text from the pinned export."),
        ("Verisium", "Inspect known transformation targets and compare already transformed bases."),
        ("Fluxes and Alloys", "Material names are retained; complete transformation and replacement rules are not modeled."),
        ("Bloodmarks and upgrading Forgemarks", "Special marks are retained for reference; their full execution rules are unverified."),
        ("Corruption and special crafted effects", "Inspect separate effect pools without treating them as ordinary rollable modifiers."),
    ):
        add(name, "Special methods", summary, ["Consult the linked reference and source before acting."],
            status="reference_only", limitations=["No guaranteed result, cost, probability or executable recipe is supplied."])
    return result


def _reference_record(mid, row):
    text = row.get("text", [])
    lines = [text] if isinstance(text, str) else text
    return dict(id=mid, name=row.get("affix_name") or mid, text=lines,
                description=" / ".join(lines), side=row.get("affix_type"),
                group=row.get("group"), minimum_level=row.get("level"),
                status="reference_only", details=row)


def _essence_supported(cls, entry):
    pools = [row for row in table("bases_index") if row["class_name"] == cls
             and row.get("availability") != "unconfirmed"]
    mid, name = entry.get("mod"), entry["name"]
    if (not pools or not mid or mid not in table("essence_mods") or "Display" in mid
            or name not in methods(cls) or entry["lvl"] == 1 and name != "Essence of the Breach"):
        return False
    if name.startswith("Perfect ") or name == "Essence of the Breach":
        return True
    return any(mid in pool(row["token"]) for row in pools)


@lru_cache(maxsize=12)
def reference_data(kind):
    if kind not in REFERENCE_TABLES:
        raise ValueError("Unknown library reference.")
    label, filename, upstream = REFERENCE_TABLES[kind]
    data = table(filename)
    records = []
    if kind == "currencies":
        descriptions = {m["name"]: m for m in method_catalog()}
        executable = {m["name"] for m in descriptions.values() if m["status"] == "executable"}
        executable.update(entry["name"] for cls, entries in table("essences_by_class").items()
                          for entry in entries if _essence_supported(cls, entry))
        essence_names = {entry["name"] for entries in table("essences_by_class").values() for entry in entries}
        for key, name in data.items():
            record = dict(id=key, name=name, status="executable" if name in executable else "reference_only")
            if name in descriptions:
                method = descriptions[name]
                record.update(description=method["summary"], effect_status="documented",
                              requirements=method["requirements"], limitations=method["limitations"],
                              sources=method["sources"])
            elif name in essence_names:
                record.update(description="Class-dependent forced modifier. Inspect the Essence effects reference "
                                          "for this exact material and equipment class before use.",
                              effect_status="class_specific", reference_id="essences",
                              reference_url="/methods?reference=essences")
            else:
                record.update(description="Name retained from the pinned export; a verified effect tooltip and "
                                          "usage restrictions are not available here. This record does not establish "
                                          "current-league availability or authorize crafting.",
                              effect_status="unresolved")
            records.append(record)
    elif kind == "essences":
        forced = table("essence_mods")
        for cls, entries in data.items():
            for entry in entries:
                row = forced.get(entry.get("mod"))
                known = _essence_supported(cls, entry)
                records.append(dict(id=cls + "/" + entry["name"], name=entry["name"], class_name=cls,
                                    status="executable" if known else "reference_only", forced_mod=entry.get("mod"),
                                    text=row["text"] if row else [],
                                    description=" / ".join(row["text"]) if row else "Forced effect is unresolved in this export.",
                                    minimum_level=row.get("level") if row else None,
                                    requirements="The exact-item planner still checks rarity, level, flags and slots."))
    elif kind == "desecrated":
        records = [_reference_record(row["mod_id"], row) for row in data["mods"]]
    elif kind == "runes":
        for name, contexts in data.items():
            records.append(dict(id=name, name=name, status="reference_only",
                                description="Effects vary by socket and equipment context.", details=contexts,
                                text=[context + ": " + " / ".join(row.get("text", []))
                                      for context, row in contexts.items() if isinstance(row, dict)]))
    elif kind == "verisium":
        records = [dict(id=name, name=name, status="reference_only", targets=targets,
                        text=sorted({t["name"] for t in targets}),
                        description="Known transformation targets, not a priced conversion recipe.")
                   for name, targets in data.items()]
    elif kind == "excluded-bases":
        records = [dict(id=key, name=row["name"], class_name=row["type"], status="reference_only",
                        text=[row.get("implicit", "")], details=row,
                        description="Excluded, hidden, unique, event or unresolved equipment. Not an ordinary planner base.")
                   for key, row in data.items()]
    else:
        records = [_reference_record(key, row) for key, row in data.items()]
    description = "Browse the pinned game data. Visibility is not proof of league availability or crafting legality."
    if kind in ("desecrated", "corruption", "crafted", "coins"):
        description += " Exported weight and tag values indicate eligibility, not verified outcome probabilities."
    return dict(id=kind, label=label, status="reference_only", patch=PATCH,
                description=description,
                count=len(records), records=sorted(records, key=lambda r: (r["name"], r["id"])),
                sources=[source(upstream)])


@lru_cache(maxsize=1)
def library_data():
    references = [{k: v for k, v in reference_data(kind).items() if k != "records"}
                  | {"endpoint": "/api/library/references/" + kind} for kind in REFERENCE_TABLES]
    return dict(patch=PATCH, revision=table("provenance")["revision"], league=LEAGUE,
                description="Equipment, modifiers, materials and reusable goals for every supported item family.",
                equipment=equipment_catalog(), templates=current_templates(), guides=historical_guides(),
                methods=method_catalog(), references=references, sources=[source(),
                    {"label": "Game-data provenance", "url": "https://github.com/brandonduplantier-juice/CraftPath/blob/main/data/provenance.json"}])
