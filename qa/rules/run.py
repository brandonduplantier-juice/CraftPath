"""Release QA, synthetic outcomes only. Run from the repository root."""
import argparse
from collections import Counter, defaultdict
from dataclasses import replace
from itertools import product
import json
from pathlib import Path

from qa.provenance import output_file, record
from wsgi import app
from crafting_rules import candidates, additions, utility
from item_parser import import_item
from item_state import ItemState, RolledAffix

# Independent expectations from mechanics.md and freeze.py, never the product registry.
P = json.loads(Path(__file__).with_name("pob.json").read_text())
MOD = P["mods"]
KEYS = list(MOD)
POOLS = P["pools"]
UNCONFIRMED = {"Claw", "Flail", "One Hand Axe", "Two Hand Axe"}
ALIASES = {"quarterstaff": "Warstaff", "trap": "TrapTool", "shield_str": "TowerShield",
           "shield_dex": "Buckler", "shield_str_dex": "Targe", "shield_str_int": "CrestShield"}
IRON = "Crimson Iron"
HIDE = "Scarlet Hide"
GOLD = "Vermilion Gold"
METALS = {IRON, GOLD, HIDE}
HIGH = {"Sanguine Iron", "Sovereign Iron", "Incurable Hide", "Undying Hide", "Auric Gold", "Eternal Gold"}
ARMOUR = {"Helmet", "Body Armour", "Gloves", "Boots", "Focus", "TowerShield", "Buckler", "Targe", "CrestShield"}
CASTERS = {"Staff", "Wand", "Sceptre"}
JEWELS = {"Amulet", "Ring"}
BREACH = "Essence of the Breach"
EXCLUDED = {"Essence of Delirium", "Essence of Insanity", "Essence of Hysteria", "Essence of Horror"}
TIERS = {"Orb of Transmutation": ("Normal", 44, 70), "Orb of Augmentation": ("Magic", 44, 70),
         "Regal Orb": ("Magic", 35, 50), "Exalted Orb": ("Rare", 35, 50), "Chaos Orb": ("Rare", 35, 50)}
STEER = {"Coronation": "Regal Orb", "Exaltation": "Exalted Orb", "Erasure": "Chaos Orb",
         "Annulment": "Orb of Annulment"}
BONES = [("Gnawed ", 0, 64), ("Preserved ", 0, 100), ("Ancient ", 40, 100)]  # Modifier floor, item level cap.
LORDS = {"Omen of the Sovereign": "ulaman", "Omen of the Liege": "amanamu", "Omen of the Blackblooded": "kurgal"}
WHITTLING = "Omen of Whittling"  # Lowest level, not lowest tier.
client = app.test_client()
results = []
covered = defaultdict(set)


def check(op, case, ok, actual=None, *, kind="positive", token="", issue="investigate"):
    outcome = dict(operation=op, case=case, pool=token, kind=kind, passed=bool(ok))
    if not ok:
        outcome.update(finding=issue, observed=actual)
    results.append(outcome)
    if token:
        covered[token].add(op)


def api(text, goal, **kw):
    goals = goal if isinstance(goal, list) else [dict(id=goal, status="required")]
    response = client.post("/api/plan", json=dict(text=text, goals=goals, **kw))
    if response.status_code != 200:
        raise ValueError(response.get_json())
    return response.get_json()


def steps(plan):
    return [s for s in plan["steps"] if s["strategy"] == "modify"]


def line(mid, **kw):
    side, level, group, _ = MOD[mid]
    return RolledAffix(mid, side, group, level=level, line=mid, **kw)


def options(state):
    return {(op.currency, op.omen): op for op in candidates(state)}


def ids(rows):
    return {r["mod_id"] for r in rows}


def groups(rows, side, count, level=100, ignore=()):
    chosen = {}
    for mid in sorted(rows, key=lambda x: (MOD[x][1], not MOD[x][3], x)):
        s, n, group, _ = MOD[mid]
        if s == side and n <= level and group not in ignore:
            chosen.setdefault(group, mid)
    return tuple(line(m) for m in list(chosen.values())[:count])


def pool_test(token, rec, registry):
    cls, base = ALIASES.get(token, rec["cls"]), rec["base"]
    rows = [KEYS[i] for i in rec["ids"] if i not in rec.get("grown", ())]

    def record(op, case, ok, actual=None, **kw):
        check(op, case, ok, actual, token=token, **kw)

    if cls in UNCONFIRMED:
        data, state = import_item(dict(base_name=base, item_level=85))
        record("unconfirmed", "no state", state is None and "not confirmed" in data["note"],
               data["note"], kind="restriction")
        return
    normal = ItemState(token, 85, base_name=base, item_class=cls)
    pre, suf = (groups(rows, side, 3) for side in ("Prefix", "Suffix"))
    magic = replace(normal, rarity="Magic", affixes=pre[:1])
    rare = replace(normal, rarity="Rare", affixes=pre[:2] + suf[:2])
    full = replace(rare, affixes=pre + suf)
    # Membership across the legal level domain subsumes every modifier threshold +/-1.
    errors = {}
    for lvl in range(1, 101):
        expected = {m for m in rows if MOD[m][1] <= lvl}
        diff = ids(additions(replace(rare, affixes=(), item_level=lvl))) ^ expected
        if diff:
            errors[lvl] = sorted(diff)
    record("ordinary modifiers", "complete level sweep 1..100", not errors, errors)
    # Include all outcome tiers, independently unioning each possible removal.
    def expected_rolls(state, floor=0, side=None, losses=(None,)):
        union = set()
        for loss in losses:
            keep = [a for a in state.affixes if a != loss]
            limit = 1 if state.rarity == "Normal" else 3
            eligible = defaultdict(set)
            for mid in rows:
                s, n, g, _ = MOD[mid]
                if n > state.item_level or (side and s != side) or any(a.group == g for a in keep):
                    continue
                if sum(a.affix_type == s for a in keep) < limit:
                    eligible[g].add(mid)
            for choices in eligible.values():
                above = {m for m in choices if MOD[m][1] >= floor}
                if not above:
                    best = max(MOD[m][1] for m in choices)
                    above = {m for m in choices if MOD[m][1] == best}
                union.update(above)
        return union

    states = {"Normal": normal, "Magic": magic, "Rare": rare}
    opmap = {key: options(s) for key, s in states.items()}
    for orb, (rarity, greater, perfect) in TIERS.items():
        state = states[rarity]
        for tier, floor in [("", 0), ("Greater ", greater), ("Perfect ", perfect)]:
            name = tier + orb
            op = opmap[rarity][name, ""]
            losses = rare.affixes if orb == "Chaos Orb" else (None,)
            side = "Suffix" if orb == "Orb of Augmentation" else None
            diff = ids(op.rolls) ^ expected_rolls(state, floor, side, losses)
            correct = all((name, "") not in options_ for k, options_ in opmap.items() if k != rarity)
            record(name, "rarity and full candidate set at 85", not diff and correct,
                   dict(wrongIDs=sorted(diff), correctRarity=correct))
    for steering, orb in STEER.items():
        state = magic if orb == "Regal Orb" else rare
        for hand, side in [("Sinistral", "Prefix"), ("Dextral", "Suffix")]:
            omen = "Omen of " + hand + " " + steering
            for tier in ([""] if steering == "Annulment" else ["", "Greater ", "Perfect "]):
                op = opmap[state.rarity][tier + orb, omen]
                add = steering in ("Coronation", "Exaltation")
                losses = tuple(a for a in state.affixes if a.affix_type == side)
                floor = {"": 0, "Greater ": 35, "Perfect ": 50}[tier]
                wanted = set() if steering == "Annulment" else expected_rolls(
                    state, floor, side if add else None, (None,) if add else losses)
                record(omen, tier + orb, ids(op.rolls) == wanted and op.at_risk == (() if add else losses),
                       sorted(wanted ^ ids(op.rolls)))
    least = min(a.level for a in rare.affixes)
    lowest = tuple(a for a in rare.affixes if a.level == least)
    for tier in ("", "Greater ", "Perfect "):
        op = opmap["Rare"].get((tier + "Chaos Orb", WHITTLING))
        floor = {"": 0, "Greater ": 35, "Perfect ": 50}[tier]
        record(WHITTLING, tier + "Chaos Orb", op and op.at_risk == lowest and
               ids(op.rolls) == expected_rolls(rare, floor, None, lowest))
    record(WHITTLING, "locked line is lowest", (("Chaos Orb", WHITTLING)) not in options(replace(
        rare, affixes=tuple(replace(a, fractured=a is lowest[0]) for a in rare.affixes))), kind="restriction")
    kind = "Collarbone" if cls in JEWELS | {"Belt"} else "Rib" if cls in ARMOUR else "Jawbone"
    lords = [m for side in ("prefixes", "suffixes") for m in client.get("/api/desecrated/" + token).get_json()[side]]
    open_groups = {a.group for a in rare.affixes}
    for grade, floor, cap in BONES:
        bone = grade + kind
        for level in (64, 85):
            state = replace(rare, item_level=level)
            found = options(state)
            if level > cap:
                record(bone, f"item level {level}", (bone, "") not in found, kind="restriction")
                continue
            hidden = {m["id"]: m for m in lords if m["level"] <= level and m["group"] not in open_groups}
            wanted = expected_rolls(state, floor) | set(hidden)
            op = found.get((bone, ""))
            record(bone, f"ordinary and lord stats at {level}", op and ids(op.rolls) == wanted and not op.at_risk,
                   op and sorted(ids(op.rolls) ^ wanted))
            for hand, side in [("Sinistral", "Prefix"), ("Dextral", "Suffix")]:
                omen = f"Omen of {hand} Necromancy"
                op = found.get((bone, omen))
                wanted = expected_rolls(state, floor, side) | {k for k, m in hidden.items() if m["type"] == side}
                record(omen, f"{bone} at {level}", op and ids(op.rolls) == wanted)
            for omen, lord in LORDS.items():
                op = found.get((bone, omen))
                wanted = {k for k, m in hidden.items() if m["lord"] == lord}
                steer = cls not in ARMOUR | {"Belt", "Quiver", "TrapTool"} and wanted
                record(omen, f"{bone} at {level}", op and ids(op.rolls) == wanted if steer else not op,
                       kind="positive" if steer else "restriction")
        if cap == 100:
            op = options(full).get((bone, ""))
            record(bone, "full item risks every line", op and op.at_risk == full.affixes and op.irreversible)
            used = replace(rare, affixes=rare.affixes[:-1] + (replace(rare.affixes[-1], desecrated=True),))
            record(bone, "one revealed stat per item", (bone, "") not in options(used), kind="restriction")
            record(bone, "Rare only", (bone, "") not in opmap["Magic"], kind="restriction")
    magic2 = replace(magic, affixes=pre[:1] + suf[:1])
    full_ops, two_ops = options(full), options(magic2)
    for orb, illegal in [("Exalted Orb", full_ops), ("Orb of Augmentation", two_ops)]:
        record(orb, "full side limits including variants", not any(k.endswith(orb) for k, _ in illegal),
               kind="restriction")
    for side, affixes in [("Prefix", suf + pre[:2]), ("Suffix", pre + suf[:2])]:
        left = options(replace(full, affixes=affixes))
        record("Exalted Orb", "only " + side, {m["affix_type"] for m in left["Exalted Orb", ""].rolls} == {side})
    alchemy = opmap["Normal"]["Orb of Alchemy", ""]
    record("Orb of Alchemy", "four, first pool only", alchemy.repeat == 4 and alchemy.uncertain and
           ids(alchemy.rolls) == {m for m in rows if MOD[m][1] <= 85} and ("Orb of Alchemy", "") not in two_ops)
    for orb in ("Orb of Annulment", "Divine Orb", "Fracturing Orb"):
        op = opmap["Rare"].get((orb, ""))
        record(orb, "four ordinary affixes", op and op.irreversible and op.at_risk == rare.affixes)
    short = replace(rare, affixes=(replace(pre[0], desecrated=True),) + rare.affixes[1:])
    record("Fracturing Orb", "three eligible and one desecrated",
           ("Fracturing Orb", "") not in options(short), kind="restriction")
    wanted = GOLD if cls in JEWELS else HIDE if cls in ARMOUR | {"Belt"} else IRON
    for lvl in (63, 64, 65, 82):
        subject = replace(rare, item_level=lvl)
        marks = [o for o in candidates(subject) if o.currency in METALS]
        targets = {o.at_risk[0] for o in marks if o.currency == wanted and o.irreversible and len(o.at_risk) == 1}
        ok = len(marks) == len(targets) and targets == (set(subject.affixes) if lvl <= 64 else set())
        record(wanted, f"each target at {lvl}", ok, [o.currency for o in marks],
               kind="positive" if lvl <= 64 else "restriction", issue="C-CAP")
    for metal in HIGH & set(registry):
        # Offered since the 2026-12-24 review; the frozen case name keeps coverage lineage.
        op = opmap["Rare"].get((metal, ""))
        floor = 50 if metal in ("Sovereign Iron", "Undying Hide", "Eternal Gold") else 35
        record(metal, "reference only at 85", op and op.irreversible and op.uncertain and len(op.at_risk) == 1
               and "tooltip" in op.reason and f"level {floor} or higher" in op.reason, kind="restriction")
    consumable = ("Armourer's Scrap" if cls in ARMOUR else "Arcanist's Etcher" if cls in CASTERS else
                  None if cls in JEWELS | {"Quiver", "Belt"} else "Blacksmith's Whetstone")
    if consumable:
        record(consumable, "quality 19 and 20", consumable in utility(replace(rare, quality=19))
               and consumable not in utility(replace(rare, quality=20)), utility(rare))
        record("Artificer's Orb", "existing socket", "Artificer's Orb" not in utility(replace(rare, sockets="S")),
               kind="restriction")
    # A high-level control for each mapped class and forced row. Any mismatch
    # between ordinary eligibility and the forced ID stays withheld for review.
    mapping = P["essences"].get(cls, {})
    unresolved = set()
    for name, (mid, tier) in mapping.items():
        special = name.startswith("Perfect ") or name == BREACH
        excluded = mid not in MOD or "Display" in mid or name in EXCLUDED or (not special and mid not in rows)
        if excluded:
            unresolved.add(name)
            record(name, f"unresolved or excluded {mid}", not any(
                (name, "") in ops for ops in opmap.values()), kind="restriction")
            continue
        group = MOD[mid][2]
        clean = tuple(a for a in rare.affixes if a.group != group)
        owned = clean if special else clean[:1]
        sample = replace(rare if special else magic, affixes=owned)
        op = options(sample).get((name, ""))
        ok = (op and op.forced and ids(op.rolls) == {mid} and
              op.at_risk == (owned if special else ()) and name in registry)
        record(name, f"{sample.rarity} -> {mid}", ok, str(op))
        if name.startswith("Perfect "):
            for hand, side in (("Sinistral", "Prefix"), ("Dextral", "Suffix")):
                omen = f"Omen of {hand} Crystallisation"
                op = options(sample).get((name, omen))
                record(omen, name, op and op.forced and op.at_risk == tuple(a for a in owned if a.affix_type == side))
    for rarity, ops in opmap.items():
        rogue = [k for k, _ in ops if "Essence" in k and (k not in mapping or
                 rarity != ("Rare" if k.startswith("Perfect ") or k == BREACH else "Magic"))]
        record("Essence availability", rarity, not rogue, rogue, kind="restriction")
    dropped = sorted(set(registry) - covered[token])
    record("registry", "every advertised material tested", not dropped, dropped)


BOW = "Rarity: Rare\nCrude Bow\nItem Level: 82\n"
RING = "Rarity: Rare\nIron Ring\nItem Level: 82\n"
DEX = "+5 to Dexterity"
LIFE = "+10 to maximum Life"
MANA = "+10 to maximum Mana"
DEMON = """Item Class: Quivers
Rarity: Rare
Demon Needle
Serrated Quiver
--------
Requires Level: 65
Item Level: 82
--------
Attacks have 17% chance to Maim on Hit (implicit)
--------
Adds 15 to 22 Cold Damage to Attacks
39% increased Damage with Bow Skills
38% increased Projectile Speed
33% increased Critical Hit Chance for Attacks
Gain 25 Mana per Enemy Killed
+1 to Level of all Projectile Skills"""


def boundaries():
    # A mark is only suggested where the new line, on the same side, can be a goal.
    # All mark categories, both members of each pair, independently chosen low-level bases.
    for base, currency, rolled, goal in [
            ("Crude Bow", IRON, DEX, "LocalIncreasedAttackSpeed1"),
            ("Broadhead Quiver", IRON, DEX, "IncreasedAttackSpeed1"),
            ("Rawhide Belt", HIDE, "+5 to Strength", "FireResist1"),
            ("Rawhide Boots", HIDE, DEX, "FireResist1"),
            ("Iron Ring", GOLD, DEX, "FireResist1"),
            ("Amber Amulet", GOLD, DEX, "FireResist1")]:
        for n, risk in product([63, 64, 65], [False, True]):
            text = f"Rarity: Rare\n{base}\nRequires Level: 1\nItem Level: {n}\n{rolled}"
            plan = api(text, goal, allowed=sorted(METALS), risk=risk,
                       experimental=True, overrides={currency: .000001, "Divine Orb": 150})
            moves = steps(plan)
            expect = risk and n <= 64
            ok = (len(moves) == 1 and moves[0]["currency"] == currency and moves[0]["risks"] == [rolled]
                  and moves[0]["probability"] is None) if expect else not moves
            check(currency, f"API {base} {n} risk {risk}", ok, [s["currency"] for s in moves],
                  issue="C-CAP", kind="positive" if expect else "restriction")
    for risk, odds, sacrifice in product([True, False], repeat=3):
        plan = api(DEMON, "IncreasedAttackSpeed4", allowed=sorted(METALS),
                   risk=risk, experimental=odds, overrides={IRON: .000001, "Divine Orb": 150},
                   sacrificable=["ManaGainedFromEnemyDeath6"] if sacrifice else [],
                   base_name="Iron Ring", item_level=63)
        check(IRON, f"Demon Needle 82, risk={risk} odds={odds} sacrifice={sacrifice}",
              not plan["steps"] and not plan["reference"] and any(
                  "64" in r and "82" in r for r in plan["blocked"]), plan["blocked"],
              kind="restriction", issue="C-CAP")
    for orb, (rarity, greater, perfect) in TIERS.items():
        for prefix, floor in [("Greater ", greater), ("Perfect ", perfect)]:
            for n in (floor - 1, floor, floor + 1):
                subject = ItemState("quiver", n, rarity, () if rarity == "Normal" else (line("AddedFireDamage1"),),
                                    base_name="Broadhead Quiver", item_class="Quiver")
                name = prefix + orb
                op = options(subject).get((name, ""))
                # +1 projectile is the lone family member, Dexterity1 has stronger tiers.
                ok = not op if n < floor else (op and "GlobalProjectileSkillGemLevel1" in ids(op.rolls)
                                              and "Dexterity1" not in ids(op.rolls))
                check(name, f"floor {floor} at {n}, lone eligible projectile type", ok,
                      bool(op), kind="restriction" if n < floor else "positive")
    for name, mid, threshold, rarity in [("Greater Essence of Abrasion", "LocalAddedPhysicalDamage7", 60, "Magic"),
                                         ("Perfect Essence of Haste", "EssenceOnslaughtonKill1", 72, "Rare")]:
        for n in (threshold-1, threshold, threshold+1):
            state = ItemState("bow", n, rarity, (line("Dexterity1"),), base_name="Crude Bow", item_class="Bow")
            op = options(state).get((name, ""))
            check(name, f"forced row {mid} at level {n}", not op if n < threshold else op and ids(op.rolls) == {mid},
                  kind="restriction" if n < threshold else "positive")
    for n in (34, 35, 36, 39, 40, 41, 63, 64, 65, 82):
        plan = api(BOW.replace("82", str(n)) + DEX, "LocalAddedPhysicalDamage1", risk=True,
                   allowed=["Bloodmark", "Flux", "Chilling Flux", "Celestial Alloy", "Verisium",
                            "Upgrading Forgemark", "Desecration", "Preserved Cranium", "Altered Collarbone",
                            "Rune", "Artificer's Orb", "Reveal", "Omen of Putrefaction", "Essence of the Abyss"])
        check("restricted systems", f"no execution {n}", not plan["steps"] and not plan["reference"],
              kind="restriction")


def special():
    for base, (p, s, variant) in P["caps"].items():
        for rarity, slots in [("Magic", 1), ("Rare", 3)]:
            raw = f"Rarity: {rarity}\n{base}\nItem Level: 82"
            item, state = import_item(dict(text=raw))
            if variant:
                check("variant", raw, state is None and "variant" in item["note"], kind="restriction")
                continue
            if rarity == "Magic" and min(p, s) < -1:
                # The keyword confirms ±1. No independent evidence says to
                # saturate the negative side at zero for these four bases.
                check("special capacity", raw, state is None and not item["safe"] and
                      "Magic" in item["note"] and "unverified" in item["note"] and
                      item["open_prefixes"] is item["open_suffixes"] is None,
                      item["note"], issue="C-01", kind="restriction")
                normal, fresh = import_item(dict(base_name=base, item_level=82))
                plan = api(raw.replace("Magic", "Normal"), "IncreasedLife1", allowed=["Orb of Transmutation"])
                check("Orb of Transmutation", base + " unresolved layout",
                      normal["safe"] and fresh.open_slots() == 0 and not plan["steps"]
                      and not any("Transmutation" in op.currency for op in candidates(fresh))
                      and "Magic" in str(plan["blocked"]), plan["blocked"], issue="C-01", kind="restriction")
                continue
            expected = [slots + p, slots + s]
            actual = [item["open_prefixes"], item["open_suffixes"]]
            check("special capacity", raw, state and item["safe"] and expected == actual,
                  dict(expected=expected, actual=actual),
                  issue="C-01")
    dusk = "Rarity: Magic\nDusk Ring\nItem Level: 82\n"
    for rolled, permitted in [(LIFE + "\n" + MANA, True), (DEX, False)]:
        row, state = import_item(dict(text=dusk + rolled))
        check("Dusk Ring", rolled, row["safe"] == permitted, row["note"], issue="C-01",
              kind="positive" if permitted else "restriction")
    for goal, legal in [("Dexterity1", False), ("IncreasedMana1", True)]:
        moves = steps(api(dusk + LIFE, goal, allowed=["Orb of Augmentation"]))
        check("Orb of Augmentation", "Dusk Ring " + goal, bool(moves) == legal, [m["currency"] for m in moves],
              issue="C-01", kind="positive" if legal else "restriction")
        moves = api(dusk.replace("Magic", "Normal"), goal, allowed=["Orb of Transmutation"])["steps"]
        check("Orb of Transmutation", "Dusk Ring " + goal,
              {m["strategy"] for m in moves} == ({"modify", "scratch"} if legal else set()),
              [m["currency"] for m in moves], issue="C-01", kind="positive" if legal else "restriction")
    regal = steps(api(dusk + LIFE + "\n" + MANA, "Dexterity1", allowed=["Regal Orb"]))
    check("Regal Orb", "Dusk Ring two prefixes into Rare", regal and regal[0]["currency"] == "Regal Orb",
          issue="C-01")
    separate, state = import_item(dict(text=RING + DEX + " (crafted)\n+5 to Strength (desecrated)"))
    check("modifier origins", "independent crafted and desecrated lines",
          state and [(a.crafted, a.desecrated) for a in state.affixes] == [(True, False), (False, True)],
          separate["note"], issue="C-02")
    for label, text, issue in [
            ("two desecrated", DEX + " (desecrated)\n+5 to Strength (desecrated)", "C-02"),
            ("one line with both origins", DEX + " (crafted) (desecrated)", "C-02"),
            ("two crafted", DEX + " (crafted)\n+5 to Strength (crafted)", "C-02"),
            ("desecrated fracture", DEX + " (desecrated) (fractured)", "C-02"),
            ("pending mark", DEX + " (forgemarked)", "C-02"),
            ("two same group", DEX + "\n+12 to Dexterity", "C-02"),
            ("unknown", DEX + "\nunknown affix", "C-02"),
            *[(tag, DEX + "\n" + tag, "C-02") for tag in ("Corrupted", "Mirrored", "Unidentified", "Split")]]:
        raw = RING + text
        item, _ = import_item(dict(text=raw))
        moves = steps(api(raw, "IncreasedLife1", risk=True))
        check("locked import", label, not item["safe"] and item["warnings"] and not moves,
              [o["currency"] for o in moves], issue=issue, kind="restriction")
    unique = RING.replace("Rare", "Unique") + DEX
    check("locked import", "unique", not steps(api(unique, "IncreasedLife1", risk=True)), kind="restriction")
    for tag in (" (crafted)", " (crafted) (fractured)"):
        text = RING + "+20% to Maximum Quality" + tag
        data, st = import_item(dict(text=text))
        moves = steps(api(text, "IncreasedLife1", allowed=["Chaos Orb"], risk=True))
        verified = "fractured" in tag
        check(BREACH, tag, not moves and data["safe"] == verified and bool(st) == verified
              and data["matched"][0]["fractured"] == verified
              and (verified or "advanced" in data["note"] and "Breach" in data["note"]),
              [s["risks"] for s in moves], kind="restriction", issue="C-03")
    mark = steps(api(BOW.replace("82", "64") + DEX, "LocalIncreasedAttackSpeed1", allowed=[IRON], risk=True))
    # The Act 3 station was renamed. Forgemark instructions specifically
    # refer to the Reforging Bench (https://poe2db.tw/us/Forgemarks).
    check(IRON, "current bench", mark and "Reforging Bench" in mark[0]["reason"]
          and "Forgemaster" not in mark[0]["reason"] and "permanently fractured" in mark[0]["reason"]
          and mark[0]["risks"] == [DEX] and mark[0]["irreversible"],
          [s["reason"] for s in mark], issue="C-04")
    for tag in ["crafted", "desecrated", "fractured"]:
        raw = BOW.replace("82", "64") + DEX + f" ({tag})"
        item, st = import_item(dict(text=raw))
        check(IRON, f"no {tag} target", st and (IRON, "") not in options(st), item["note"], kind="restriction")
    for k in ("bow", "crossbow", "crossbow_cannon", "trap"):
        state = ItemState(k, 82, "Rare")
        check("ordered tags", k, not any(m["mod_id"].startswith("GlobalMeleeSkillGemLevelTwoHandWeapon")
                                        for m in additions(state)), kind="restriction")
    state = ItemState("quiver", 82, "Rare")
    rolls = additions(state)
    check("Quiver", "removed high elemental affixes",
          not {"Cremating", "Entombing", "Electrocuting"} & {m["affix_name"] for m in rolls}, kind="restriction")
    for name, values in [("ProjectileSpeed", [36, 40]), ("DamageWithBows", [41, 45])]:
        check("Quiver", name, any(m["mod_id"].startswith(name) and m["tier"] == 1 and values in m["ranges"]
                                   for m in rolls))


def interactions():
    for x, y in [(21, 36), (21, 53), (31, 36), (31, 53), (20, 40), (32, 45), (25, 35), (25, 54),
                 (21, 35), (31, 54)]:
        t = BOW + f"Adds {x}(21-31) to {y}(36-53) Physical Damage"
        item, state = import_item(dict(text=t))
        valid = 21 <= x <= 31 and 36 <= y <= 53
        ok = (state and state.affixes[0].mod_id == "LocalAddedPhysicalDamage8") if valid else not state
        check("advanced physical damage", t, ok, [a["mod_id"] for a in item["matched"]],
              issue="C-05", kind="positive" if valid else "restriction")
    raw = BOW + """Sockets: S
10% increased Attack Speed (rune)
20% increased Physical Damage (enchant)
--------
{ Prefix Modifier }
76% increased Physical Damage
+190 to Accuracy Rating"""
    data, st = import_item(dict(text=raw))
    check("hybrid", "rune and enchant separate", st and st.open_pre() == 2 and st.open_suf() == 3 and
          len(st.runes) == 2 and len(st.affixes) == 1 and st.affixes[0].values == (76, 190), data["note"])
    q = "Rarity: Rare\nPrimed Quiver\nItem Level: 82\n9% increased Attack Speed (implicit)\n"
    for val in (14, 15, 16):
        result = api(q + f"{val}% increased Attack Speed",
                     [dict(id="IncreasedAttackSpeed3", status="required", min_roll=15)],
                     allowed=["Divine Orb"], risk=True)
        check("Divine Orb", f"explicit {val} implicit 9 minimum 15", bool(steps(result)) == (val == 14)
              and ("Required goals met" in result["summary"]) == (val >= 15), result["summary"])
    check("Quiver", "implicit alone", bool(steps(api(q + DEX, "IncreasedAttackSpeed4", allowed=["Exalted Orb"]))))
    magic = q.replace("Rare", "Magic") + DEX
    ess = ["Lesser Essence of Haste", "Essence of Haste", "Greater Essence of Haste", "Greater Essence of Battle"]
    check("Quiver", "no Essence attack speed", not steps(api(magic, "IncreasedAttackSpeed4", allowed=ess)),
          kind="restriction")
    check("Quiver", "accuracy supported", any(o["forced"] and o["currency"] == "Greater Essence of Battle"
                                             for o in steps(api(magic, "IncreasedAccuracy7", allowed=ess))))
    try:
        api(q + DEX, [dict(id="IncreasedAttackSpeed4", status="required"),
                      dict(id="IncreasedAttackSpeed3", status="preferred")])
        conflicted = False
    except ValueError as exc:
        conflicted = "conflict" in str(exc)
    check("goals", "same group preferred", conflicted, kind="restriction")
    for tag, consent in product(["", " (fractured)"], [False, True]):
        item = q + "5% increased Attack Speed" + tag
        r = api(item, "IncreasedAttackSpeed4", risk=consent, allowed=["Exalted Orb", "Chaos Orb", "Orb of Annulment"])
        check("goals", f"weak tier {tag} risk={consent}",
              {s["currency"] for s in steps(r)} == ({"Chaos Orb", "Orb of Annulment"} if consent and not tag else set()),
              [s["currency"] for s in steps(r)], kind="restriction" if tag or not consent else "positive")
    for hand, loss in [("Sinistral", "Prefix"), ("Dextral", "Suffix")]:
        name = "Omen of " + hand + " Erasure"
        r = api(DEMON, "IncreasedAttackSpeed4", allowed=["Chaos Orb", name], risk=True)
        steered = [s for s in steps(r) if name in s["materials"]]
        ok = not steered if loss == "Prefix" else (len(steered) == 1 and steered[0]["materials"] == [name, "Chaos Orb"]
             and len(steered[0]["risks"]) == 3 and "Activate " + name + " first" in steered[0]["reason"])
        check(name, "full quiver order and removal side", ok, steered, kind="restriction" if loss == "Prefix" else "positive")
    check("seventh", "Demon Needle + speed", not import_item(dict(text=DEMON + "\n16% increased Attack Speed"))[1],
          kind="restriction")
    # Force every removal branch on legal Rare states. Perfect Abrasion forces
    # a prefix, Haste forces a suffix. A full target side requires losing that side.
    pre = ["LocalAddedPhysicalDamage7", "LocalIncreasedPhysicalDamagePercent6", "LocalAddedColdDamage8"]
    suf = ["Dexterity1", "LocalIncreasedAttackSpeed4", "LifeGainedFromEnemyDeath1"]
    for name, forced, targets, others in [
            ("Perfect Essence of Abrasion", "EssenceDamageasExtraPhysical1", pre, suf),
            ("Perfect Essence of Haste", "EssenceOnslaughtonKill1", suf, pre)]:
        for count, opposite, lock in product([2, 3], [0, 1, 2], [False, True]):
            active = [line(m) for m in targets[:count]] + [line(m, fractured=lock) for m in others[:opposite]]
            rare = ItemState("bow", 82, "Rare", tuple(active), item_class="Bow", base_name="Crude Bow")
            possible = [a for a in active if not a.fractured]
            branches = [sum(a.mod_id in targets for a in active if a != victim) < 3 for victim in possible]
            op = options(rare).get((name, ""))
            # A full target side gives up one of its own lines.
            victims = tuple(a for a in possible if count < 3 or a.mod_id in targets)
            ok = op and op.at_risk == victims and ids(op.rolls) == {forced} and op.forced
            check(name, f"target {count} opposite {opposite} locked={lock}", ok, branches,
                  kind="positive")
    for lock in ("", " (fractured)"):
        raw = BOW + "155% increased Physical Damage" + lock + "\n" + DEX
        name = "Perfect Essence of Haste"
        r = api(raw, "LocalAddedPhysicalDamage7", allowed=[name], sacrificable=["Dexterity1"])
        check(name, "protected percentage" + lock, bool(r["reference"]) == bool(lock) and not steps(r),
              r["reference"], kind="restriction" if not lock else "positive")
    for raw in [BOW + DEX, BOW.replace("Rare", "Magic") + DEX + " (crafted)"]:
        check("Essence order", raw, not steps(api(raw, "LocalAddedPhysicalDamage7",
              allowed=["Greater Essence of Abrasion"])), kind="restriction")
    for crafted in (False, True):
        rare = ItemState("bow", 82, "Rare", tuple(line(m, crafted=crafted and i == 0)
                         for i, m in enumerate(pre[:2] + suf[:2])), item_class="Bow")
        fracture = options(rare)["Fracturing Orb", ""]
        ok = fracture.at_risk == rare.affixes
        for target in fracture.at_risk:
            fixed = replace(rare, affixes=tuple(replace(a, fractured=a == target) for a in rare.affixes))
            ok &= not any(any(a.mod_id == target.mod_id for a in op.at_risk) or
                          op.currency in METALS | HIGH | {"Fracturing Orb"} for op in candidates(fixed))
        check("Fracturing Orb", f"all four resulting locks, crafted={crafted}", ok)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    args.output = output_file("rules", args.output)
    audit = record("rules", args.output.parent)
    registry = client.get("/api/workspace").get_json()["methods"]
    check("inventory", "pinned pool names", set(registry) == set(POOLS), sorted(set(registry) ^ set(POOLS)))
    for token, rec in POOLS.items():
        pool_test(token, rec, registry[token])
    boundaries()
    special()
    interactions()
    failed = [r for r in results if not r["passed"]]
    totals = dict(discovered=len(results), attempted=len(results), passed=len(results)-len(failed),
                  failed=len(failed), blocked=0, not_run=0,
                  byKind=Counter(r["kind"] + ("_pass" if r["passed"] else "_fail") for r in results),
                  failures=Counter(r["finding"] for r in failed))
    print(json.dumps(totals))
    for row in failed:
        print(json.dumps(row))
    if args.output:
        summary = {t: dict(base=v["base"], item_class=ALIASES.get(t, v["cls"]),
                           advertised=registry[t], tested=sorted(covered[t])) for t, v in POOLS.items()}
        header = dict(application=audit["head"], provenance=audit, upstream=P["revision"],
                      synthetic=True, totals=totals, pools=summary)
        args.output.write_text(json.dumps(header, indent=2)[:-2] + ',\n  "cases": [\n    ' +
                               ",\n    ".join(map(json.dumps, results)) + "\n  ]\n}\n", encoding="utf8")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
