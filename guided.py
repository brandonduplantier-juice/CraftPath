"""One decision at a time, using real affix identities and user-entered opportunities."""
from dataclasses import replace
from decimal import Decimal
from functools import lru_cache

from benches import VARRIC, apply_recipes, with_inputs
from catalog import table, bases, genesis_only, goal_pool, well_goals
from crafting_rules import (PATCH, ORB, EXTRAS, OMENS, WHITTLING, BONES, NECROMANCY, LORDS, UNSUPPORTED, FORGEMARK_MAX_ITEM_LEVEL, IRON, HIDE, GOLD,
                            additions, bones, candidates, lord_omens, marks, methods, utility)
from examples import QUIVER, BOW, PARTIAL, PRESETS
from item_parser import import_item, limits, _norm
from item_state import capacity, magic_restriction
from odds import for_goals
from route import ASSUMED_BASE, find_route, finish, solve
from prices import LEAGUE, MAX_AMOUNT, amount, quotes


@lru_cache(maxsize=1)
def workspace_data():
    return dict(patch=PATCH, revision=table("provenance")["revision"][:7], league=LEAGUE,
                bases=[dict(name=name, **{k: info[k] for k in
                        ("token", "class_name", "implicit", "prefix_delta", "suffix_delta")})
                       for name, info in bases().items() if not info.get("ambiguous") and "{variant:" not in info["implicit"] and
                       info.get("availability") != "unconfirmed"],
                currencies=[*ORB, *EXTRAS, *OMENS, WHITTLING, *BONES, *NECROMANCY, *LORDS],
                methods={b["token"]: methods(b["class_name"]) for b in table("bases_index")},
                examples=dict(quiver=QUIVER, bow=BOW, partial=PARTIAL), presets=PRESETS)


# These names match the button, section and checkbox in static/workspace.js.
ALLOW_RISK = ('choose "Change goals or limits", open "Allowed materials and risk" '
              'and tick "Allow steps that could remove stats you want to keep"')
WELL = "Well of Souls"


def number(value, label, default=None):
    if value is None:
        return default
    if type(value) not in (int, float) or not 0 <= value <= 1e10:
        raise ValueError(f"Check {label}. Use a non-negative, finite amount.")
    return value


def read_goals(raw, item):
    mods = goal_pool(item["used_base"])
    if not isinstance(raw, list) or not 1 <= len(raw) <= 6:
        raise ValueError("Choose one to six goals.")
    result = {}
    for g in raw:
        m = mods.get(g["id"])
        if not m or m["level"] > item["item_level"]:
            raise ValueError("A goal is unavailable for this base or item level.")
        if g["status"] not in ("required", "preferred", "optional"):
            raise ValueError("Choose a valid goal priority.")
        if m["group"] in result:
            raise ValueError("Goals in the same modifier group conflict.")
        threshold = number(g.get("min_roll"), "minimum roll")
        signature = tuple(_norm(t) for t in m["text"])
        eligible = {}
        for row in mods.values():
            if (m["group"] != row["group"] or row["affix_type"] != m["affix_type"]
                    or not m["level"] <= row["level"] <= item["item_level"]
                    or tuple(_norm(t) for t in row["text"]) != signature):
                continue
            ranges = limits(" ".join(row["text"]))
            if threshold is None or (ranges and threshold <= ranges[0][1]):
                eligible[row["mod_id"]] = threshold is None or threshold <= ranges[0][0]
        if not eligible:
            raise ValueError("Minimum roll exceeds the available tiers.")
        result[m["group"]] = dict(g, row=m, eligible=eligible)
    if sum("essence" in g["row"] for g in result.values()) > 1:
        raise ValueError("An item can hold one Perfect Essence stat. Choose only one.")
    if sum("lord" in g["row"] for g in result.values()) > 1:
        raise ValueError("An item can hold one Well of Souls stat. Choose only one.")
    if not any(g["status"] == "required" for g in result.values()):
        raise ValueError("Choose at least one required modifier.")
    verify_capacity(result, item)
    return result


def verify_capacity(goals, item):
    info = bases()[item["base_name"]]
    if info.get("ambiguous") or "{variant:" in info["implicit"]:
        return  # Import already withholds the state and explains which variant is missing.
    for side, limit in zip(("Prefix", "Suffix"), capacity(item["base_name"], "Rare")):
        if sum(g["row"]["affix_type"] == side for g in goals.values()) > limit:
            raise ValueError(f"Too many {side.lower()} goals for {item['base_name']}.")


def missing(goals, state):
    result = goals.copy()
    for a in state.affixes:
        g = goals.get(a.group)
        if g and a.mod_id in g["eligible"] and (g.get("min_roll") is None or
                                                  a.values and a.values[0] >= g["min_roll"]):
            result.pop(a.group)
    return result


SHORT = {"Divine Orb": "Div", "Exalted Orb": "Ex", "Chaos Orb": "Chaos"}
PRIORITIES = ("safest", "cheapest", "route")


def _fraction(row, goal):
    """Part of a tier's own range that satisfies the goal's minimum roll."""
    exact = goal["eligible"].get(row["mod_id"])
    if exact is None:
        return 0
    if exact:
        return 1
    low, high = limits(" ".join(row["text"]))[0]
    step = 1 if low.is_integer() and high.is_integer() else 0
    return min(1, (high - goal["min_roll"] + step) / (high - low + step)) if high > low else 1


def estimated_share(state, option, needed, weights=None):
    """Estimated chance of a wanted result, from weights or equal odds.

    The game does not publish real odds. This orders choices and must never be
    shown as a real probability.
    """
    def share(rows):
        mass = [1 if weights is None or option.forced or option.currency in BONES else weights.get(r["mod_id"], 0) for r in rows]
        hit = sum(w * _fraction(r, needed[r["group"]]) for r, w in zip(rows, mass) if r["group"] in needed)
        return hit / sum(mass) if any(mass) else 0

    if not option.rolls:
        return None
    family, floor = ORB.get(option.currency, (None, 0))
    if family == "Chaos":  # One random removal decides which pool is rolled.
        return sum(share(additions(state.without(a), floor)) for a in option.at_risk) / len(option.at_risk)
    return 1 - (1 - share(option.rolls)) ** option.repeat


def cost_to_hit(state, option, share, cost, rates):
    """Lower bound under the estimated odds. A miss on a Rare also has to be removed."""
    if cost is None or not share:
        return None
    share = Decimal(str(share))
    total = cost / share
    if share < 1 and ORB.get(option.currency, ("",))[0] == "Exalted":
        removal = rates.get("Orb of Annulment", {}).get("value")
        if removal is None:
            return None
        total += Decimal(str(removal)) * (1 / share - 1)
    return total if total <= MAX_AMOUNT else None


def _bench(option, materials, rates):
    result = [rates[name]["bench"] for name in dict.fromkeys(materials) if rates[name].get("bench")]
    if option.currency in IRON + HIDE + GOLD:
        result.append(dict(station=VARRIC, how="Put a mark on every line listed, then reforge the item once. It cannot be reforged again."))
    if option.currency in BONES:
        result.append(dict(station=WELL, how="Reveal the hidden stat there and keep one of the three it offers."))
    return result


def label(materials):
    """Material names in order, with a count for repeats."""
    return " + ".join(name if materials.count(name) == 1 else f"{materials.count(name)} × {name}"
                      for name in dict.fromkeys(materials))


def one_reforge(options, need, met, protected, can_risk):
    """Replace single-line Forgemark options with one that marks every bad line.

    An item can be reforged once, so marking one line at a time would waste the
    others. A line already meeting a goal is never marked. Lines whose side has
    no wanted stat left are not worth a mark and are left to the player.
    """
    merged = {}
    for option in options:
        if option.currency not in IRON + HIDE + GOLD:
            yield option
            continue
        target = option.at_risk[0]
        useful = any(r["group"] in need and r["mod_id"] in need[r["group"]]["eligible"] for r in option.rolls)
        if target.mod_id in met or not useful:
            continue
        if target.mod_id in protected and not can_risk:
            yield option  # Reported as blocked by protection.
        else:
            merged.setdefault(option.currency, []).append(option)
    for parts in merged.values():
        lines = [o.at_risk[0] for o in parts]
        reason = parts[0].reason
        if len(parts) > 1:
            named = " and ".join(f"“{a.line}”" for a in lines)
            reason = reason.replace(f"Put one mark on “{lines[0].line}”. Then use",
                                    f"Put one mark on each of these lines: {named}. Then use").replace(
                                    "The new random modifier becomes", "Each one becomes a new random modifier,")
        rows = {r["mod_id"]: r for o in parts for r in o.rolls}
        yield replace(parts[0], reason=reason, rolls=tuple(rows.values()), at_risk=tuple(lines), repeat=len(parts))


def _lock_certainty(state, met):
    eligible = [a for a in state.affixes if not a.desecrated]
    wanted = [a.line for a in eligible if a.mod_id in met]
    return (f"Locks one of {len(eligible)} lines at random, and {len(wanted)} of them "
            f"{'is a stat' if len(wanted) == 1 else 'are stats'} you want. The others make a wrong lock. "
            "The locked line can never be changed or removed. The other lines stay as they are."
            if len(wanted) < len(eligible) else
            f"Locks one of {len(eligible)} lines at random. You want all of them, so none is a wrong lock. "
            "The locked line can never be changed or removed.")


def _certainty(step):
    if step["materials"][0] in IRON + HIDE + GOLD:
        return ("One try only. Each marked line is replaced by a random one that stays for good, "
                "and an item can be reforged once. Mark any other line you want changed first.")
    if any(name in BONES for name in step["materials"]):
        return ("Can miss. You pick one of three stats, and none of them has to be the one you want. No odds are published. "
                + ("The Omen makes sure a stat from that lord is offered, but not which one. "
                   if any(name in LORDS for name in step["materials"]) else "")
                + "An item can hold one revealed stat, so a miss has to be removed before another try."
                + (" One line listed below is also lost." if step["risks"] else ""))
    if step["forced"]:
        return ("Always adds a stat you want, but removes one of the lines listed as at risk."
                if step["risks"] else "Always adds a stat you want. Nothing on the item is at risk.")
    if not step["pool"]:
        return "Prepares the item. It does not add a stat."
    return "Can miss." + (" A listed line is also lost either way." if step["risks"] else " Nothing is lost, but a miss uses up an open slot.")


def _step(option, strategy, needed, materials, cost, experimental):
    hits = [r for r in option.rolls if r["group"] in needed
            and r["mod_id"] in needed[r["group"]]["eligible"]]
    p = None
    exact = all(needed[m["group"]]["eligible"][m["mod_id"]] for m in hits)
    if hits and exact and not option.uncertain and (option.forced or experimental):
        p = len(hits) / len(option.rolls)
    goal_text = list(dict.fromkeys(" / ".join(needed[m["group"]]["row"]["text"]) for m in hits))
    reason = option.reason
    if option.omen:
        reason = f"Activate {option.omen} first. Then use {option.currency}. " + reason
    if strategy != "modify":
        reason = "Acquire and verify the starting base first. " + reason
    return dict(strategy=strategy, currency=label(materials), cost=cost, conditional=cost is None,
                reason=reason, risks=[a.line for a in option.at_risk], irreversible=option.irreversible,
                pool=[f"{r['affix_type']} · " + " / ".join(r["text"]) for r in option.rolls],
                probability=p, forced=bool(option.forced and p == 1), materials=materials,
                success=("Check for " + " or ".join(goal_text) + " or better. " if goal_text else
                         "Confirm the intended modifier changed. ") +
                        "Check retained rolls, paste the result and stop if required goals are met.",
                alternative="Keep a useful alternative if it fits. Review remaining slots before another roll.",
                miss=("The new line cannot be removed. Finish the other slots around it, or start on a new base."
                      if option.currency in IRON + HIDE + GOLD else
                      "Keep the most useful of the three. The next try needs this one removed first."
                      if option.currency in BONES else
                      "Stop. Compare resale or a new base against the remaining budget before risking another modifier."))


def actions(state, strategy, goals, config, protected, rates, available, blocked, weights=None,
            opening=None):
    """Ranked next steps, or only the one using the ``opening`` materials.

    A full route can open with a step that adds no wanted stat by itself, such as a lock
    or a filler line for a Perfect Essence to remove. Those are only listed as an opening.
    """
    if state is None or available <= 0:
        return []
    if state.rarity == "Normal" and (reason := magic_restriction(state.base_name)):
        blocked.add(reason)
    need = missing(goals, state)
    required = {k: g for k, g in need.items() if g["status"] == "required"}
    # Even perfect future rolls cannot dislodge an immutable lower tier or
    # make room on an over-subscribed side.
    can_risk = strategy == "modify" and config.get("risk") is True
    fixed = [a for a in state.affixes if a.fractured or (a.mod_id in protected and not can_risk)]
    grown = genesis_only(state.base_token)
    for group, goal in required.items():
        if set(goal["eligible"]) <= grown:
            blocked.add(f"{goal['row']['text'][0]} only comes from the Genesis Tree. Orbs cannot add it to {state.base_name}.")
            return []
        if not any(goal_pool(state.base_token)[mid]["level"] <= state.item_level for mid in goal["eligible"]):
            blocked.add(f"{state.base_name} is too low level for {group}.")
            return []
        if any(a.group == group for a in fixed):
            blocked.add(f"{state.base_name} has a protected or locked roll blocking {group}.")
            return []
    for side, limit in zip(("Prefix", "Suffix"), capacity(state.base_name, "Rare")):
        slots = {a.group for a in fixed if a.affix_type == side}
        slots.update(k for k, g in goals.items() if g["row"]["affix_type"] == side and g["status"] == "required")
        if len(slots) > limit:
            blocked.add(f"{state.base_name} needs a free {side.lower()} slot. Review protected modifiers.")
            return []
    desired = required or {k: g for k, g in need.items() if g["status"] == "preferred"}
    if not desired:
        return []
    allowed = set(config.get("allowed", rates))
    cap = min(config["max_attempt"], available)
    if cap <= 0:
        return []
    steps, shares = [], {}
    # Bones and Perfect Essences only work on a Rare. With nothing else left to roll, just get it there.
    promote = state.rarity != "Rare" and all("lord" in g["row"] or "essence" in g["row"] for g in desired.values())
    lords = {k: g for k, g in desired.items() if "lord" in g["row"]}
    taken = next((a for a in state.affixes if a.desecrated), None)
    if lords and taken:
        blocked.add(f"The item already has a revealed stat, {taken.line}. Remove it before using another bone.")
    # Fill the other slots first, but keep the last one on that side for the bone.
    clear_first = bool(lords and taken)
    reveal_now = any((state.open_pre() if g["row"]["affix_type"] == "Prefix" else state.open_suf()) == 1
                     for g in lords.values()) and state.rarity == "Rare"
    met = {a.mod_id for a in state.affixes if a.group in goals and a.group not in need}
    for option in one_reforge(candidates(state), desired, met, protected, can_risk):
        if option.currency not in allowed or (option.omen and option.omen not in allowed):
            continue
        locking = option.currency == "Fracturing Orb"
        if locking:
            option = replace(option, at_risk=())  # Every line stays on the item.
        risk = {a.mod_id for a in option.at_risk}
        if risk & protected and (strategy != "modify" or config.get("risk") is not True):
            blocked.add(option.currency + " could change a protected modifier.")
            continue
        if locking:
            if not opening:
                continue  # permanent locks are not by themselves an improvement
        elif opening:
            pass  # The route already chose this step for what it makes possible.
        elif promote and (option.currency == "Orb of Alchemy" or ORB.get(option.currency, ("",))[0] in ("Transmutation", "Regal")):
            if option.omen:
                continue
        elif option.currency == "Divine Orb":
            if not any(a.group in desired and a.mod_id in desired[a.group]["eligible"]
                       and desired[a.group].get("min_roll") is not None for a in option.at_risk):
                continue
        elif option.currency == "Orb of Annulment":
            if not (lords and taken in option.at_risk) and not any(a.group in desired or any(a.affix_type == g["row"]["affix_type"]
                       and not (state.open_pre() if a.affix_type == "Prefix" else state.open_suf())
                       for g in desired.values()) for a in option.at_risk):
                continue
        elif not any(r["group"] in desired and r["mod_id"] in desired[r["group"]]["eligible"]
                     for r in option.rolls):
            continue
        reforge = option.currency in IRON + HIDE + GOLD
        materials = [option.omen, option.currency] if option.omen else [option.currency] * (option.repeat if reforge else 1)
        if opening and materials != opening:
            continue
        costs = [rates[name]["value"] for name in materials]
        # A partially priced bundle has a lower bound, never an affordable total.
        known = sum(Decimal(str(value)) for value in costs if value is not None)
        if known > cap:
            blocked.add(label(materials) + " exceeds the remaining budget or attempt cap.")
            continue
        cost = None if None in costs else known
        step = _step(option, strategy, desired, materials, cost, config.get("experimental") is True)
        share = estimated_share(state, option, desired, weights)
        step.update(bench=_bench(option, materials, rates), certainty=_lock_certainty(state, met) if locking else _certainty(step),
                    # A missed reforge cannot be tried again, so there is no cost per hit.
                    # Reveal odds are unknown, so neither has a bone.
                    estimate=None if reforge or option.currency in BONES else cost_to_hit(state, option, share, cost, rates))
        step["sets_up"] = bool(step["pool"]) and not locking and not any(
            r["group"] in desired and r["mod_id"] in desired[r["group"]]["eligible"] for r in option.rolls)
        step["adds"] = list(dict.fromkeys(" / ".join(desired[r["group"]]["row"]["text"]) for r in option.rolls
                                          if r["group"] in desired and r["mod_id"] in desired[r["group"]]["eligible"]))
        if step["sets_up"]:
            step["certainty"] = "Prepares the item for a later step. It cannot add a stat you still need, so any result will do."
        step["reveals"] = any(r["group"] in lords and r["mod_id"] in lords[r["group"]]["eligible"] for r in option.rolls)
        shares[id(step)] = share or 0
        steps.append(step)
    priority = config.get("priority")
    def rank(s):
        guarded = sum(a.line in s["risks"] and a.mod_id in protected for a in state.affixes)
        waits = not (reveal_now and s["materials"][-1] in BONES and s["reveals"])
        share = shares[id(s)]
        per_hit = s["estimate"] if s["estimate"] is not None else s["cost"] / Decimal(str(share)) if s["cost"] is not None and share else None
        # A missed reveal blocks the next bone, and every line added first makes it harder to remove.
        if clear_first and s["materials"][-1] == "Orb of Annulment" and taken.line in s["risks"]:
            waits, per_hit = False, None if s["cost"] is None else s["cost"] * len(s["risks"])
        elif clear_first:
            waits = True
        # A Perfect Essence removes a random line, so it goes after the stats that can miss.
        waits = waits, len(required) > 1 and s["materials"][-1].startswith("Perfect Essence")
        if priority in ("cheapest", "route"):
            return (guarded, waits, s["estimate"] is None, not s["pool"], per_hit is None, per_hit or 0,
                    s["cost"] is None, len(s["risks"]), s["cost"] or 0, len(s["materials"]))
        if priority == "safest":
            # Between steps that put the same at stake, pay the least per likely hit.
            # A reforge cannot be undone or repeated, so it comes after the rest.
            return (guarded, waits, s["materials"][0] in IRON + HIDE + GOLD, not s["forced"], len(s["risks"]), not s["pool"],
                    per_hit is None, per_hit or 0, s["cost"] or 0, len(s["materials"]))
        return (guarded, waits, len(s["risks"]), not s["forced"], s["cost"] is None, s["cost"] or 0,
                s["irreversible"], len(s["materials"]))
    return sorted(steps, key=rank)


def advise(priority, existing, finished, unit):
    """One sentence for the owned item. Compare only amounts that are known."""
    if not existing:
        return "Keep this item. No allowed step improves it, so compare a replacement."
    first = existing[0]
    if priority == "safest" and first["materials"][-1] != "Orb of Annulment" and not first["sets_up"]:
        if first["forced"] and not first["risks"]:
            return f"Use {first['currency']}. It always adds a stat you want and risks nothing on the item."
        if finished is not None:
            return "Buy the finished item. Every crafting step here can miss or remove something."
        if first["forced"]:
            return f"Use {first['currency']}. It always adds a stat you want, but one listed line is removed."
        return f"No step here is guaranteed. {first['currency']} is the lowest risk."
    if first["sets_up"]:
        return f"Use {first['currency']}. It prepares the item for the last stat, which can only be added at the end."
    if first["estimate"] is None and first["cost"] is not None and first["materials"][0] in IRON + HIDE + GOLD:
        return f"Use {first['currency']}. This item can only be reforged once, so there is no cost for repeat tries."
    if first["estimate"] is None and first["cost"] is not None and first["materials"][-1] in BONES:
        return f"Use {first['currency']}, then reveal the stat at the {WELL}. No odds are published, so its cost per hit is unknown."
    if first["cost"] is not None and first["materials"][-1] == "Orb of Annulment":
        return f"Use {first['currency']}. It makes room for a stat you still need."
    if first["cost"] is not None and first["materials"] == ["Fracturing Orb"]:
        return "Use Fracturing Orb. Locking a stat you want makes the rest cheaper to reroll."
    if first["estimate"] is None:
        return "Enter the missing prices. The cheapest step cannot be worked out yet."
    if finished is not None and finished <= first["estimate"]:
        return "Buy the finished item. It costs no more than the next crafting step is likely to."
    return f"Use {first['currency']}. It has the lowest rough cost for your next stat."


def advise_route(route, base, remaining):
    """One sentence for the finished item, using only totals that are known."""
    if route["best"] == "buy":
        return "Buy the finished item. Its price is below the rough cost of every route found."
    if route["total"] is None:
        return "No full route could be worked out. Use the next step below, or see the note."
    start = f"Keep crafting this {base}" if route["start"] == "modify" else "Start with a normal base"
    text = f"{start}. First use {route['steps'][0]['action']}."
    return text + (" The rough total is over your budget." if route["total"] > remaining else "")


def rough(value):
    """Three significant digits, because these totals are estimates."""
    value = float(f"{value:.3g}")
    return f"{value:,g}" if value < 1000 else f"{value:,.0f}"


def restart_check(step, base_price, fresh, owned):
    """Whether the step modes should stop on this item and start a new one.

    ``fresh`` and ``owned`` solve full routes. A step that costs less than a quarter
    of a whole new item is not questioned, which keeps the slower owned search rare. The
    owned route may also start over, so it says so only when no further try on
    this item pays.
    """
    spend = step["estimate"] if step["estimate"] is not None else step["cost"]
    if spend is None:
        return None, None
    total = fresh()["total"]
    if total is None:
        return None, None
    whole = Decimal(str(total)) + base_price
    if spend <= whole / 4:
        return None, None
    first = next(iter(owned()["steps"]), None)
    # An item full of misses can be too much to search. Then compare the step alone.
    if not first["materials"] if first else spend > whole:
        return dict(total=float(whole), step=float(spend)), None
    return None, first and first["materials"]


def retry_cost(state, goals, config, rates, allowed, weights):
    """Rough cost of getting ready for another reveal on an item that already holds a missed one.

    Each Annulment removes one of the lines at risk at random. A wanted stat that goes
    first has to be added back, so it counts that stat's next step again. Returns None when
    no priced Annulment can reach the missed stat. Protection is checked by the caller.
    """
    missed = next(a for a in state.affixes if a.desecrated)
    def redo(item):
        steps = actions(item, "modify", goals, dict(config, risk=True, priority="cheapest"), set(), rates, MAX_AMOUNT, set(), weights)
        count = sum(g["status"] == "required" for g in missing(goals, item).values())
        return count * next((s["estimate"] for s in steps if s["estimate"] is not None), Decimal(0))
    now, totals = redo(state) if goals else Decimal(0), []
    for option in candidates(state):
        names = [option.omen, option.currency] if option.omen else [option.currency]
        if option.currency != "Orb of Annulment" or missed not in option.at_risk or not set(names) <= allowed \
                or any(rates[n]["value"] is None for n in names):
            continue
        cost = sum(Decimal(str(rates[n]["value"])) for n in names)
        lost = sum(max(Decimal(0), redo(state.without(a)) - now) for a in option.at_risk if a != missed) if goals else 0
        totals.append(len(option.at_risk) * cost + lost + now)
    return min(totals, default=None)


def reveal_tries(token, item_class, level, goal, rates, allowed):
    """Assumed tries to reveal a Well of Souls stat, and the price of one, or None.

    No odds are published. This counts every kind of stat on offer as equally likely: one of
    that lord's own with an Omen for the lord, otherwise three picks from the whole pool. It is
    only used to judge whether a revealed stat is worth keeping, never shown as a chance.
    """
    own = {m["group"] for m in well_goals(token).values() if m["lord"] == goal["row"]["lord"] and m["level"] <= level}
    every = {m["group"] for m in goal_pool(token).values() if m["level"] <= level}
    names = [n for n in bones(item_class) if BONES[n][0] <= level and (BONES[n][1] is None or level <= BONES[n][1])]
    omens = [n for n in lord_omens(item_class) if LORDS[n] == goal["row"]["lord"]]
    ways = [(len(own), [b, o]) for b in names for o in omens] + [(max(1, len(every) / 3), [b]) for b in names]
    priced = [(Decimal(str(tries)), sum(Decimal(str(rates[n]["value"])) for n in way)) for tries, way in ways
              if all(n in allowed and rates[n]["value"] is not None for n in way)]
    return min(priced, key=lambda row: row[0] * row[1], default=None)


def rare_cost(rates, allowed):
    """Cheapest priced way to turn a normal base into any Rare."""
    ways = (["Orb of Alchemy"], ["Orb of Transmutation", "Regal Orb"])
    return min((sum(Decimal(str(rates[n]["value"])) for n in way) for way in ways
                if all(n in allowed and rates[n]["value"] is not None for n in way)), default=None)


@lru_cache(maxsize=1)
def transformed_ids():
    return {row["id"] for rows in table("verisium").values() for row in rows}


def plan_item(body):
    item, state = import_item(body)
    goals = read_goals(body["goals"], item)
    token, lvl = item["used_base"], item["item_level"]
    if not 1 <= lvl <= 100:
        raise ValueError("Supply a valid Item Level before planning.")
    target = body.get("alternative") or item["base_name"]
    if target not in bases() or bases()[target]["token"] != token:
        raise ValueError("Choose an alternative with the same modifier pool.")
    if bases()[target].get("availability") == "unconfirmed":
        raise ValueError("Availability of this base is unconfirmed in the current league.")
    scratch, fresh = import_item(dict(base_name=target, item_level=lvl))
    verify_capacity(goals, scratch)
    budget = amount(body.get("budget"), "budget", Decimal(100))
    spent = amount(body.get("spent"), "spending", Decimal(0))
    body = dict(body, max_attempt=amount(body.get("max_attempt"), "cost per step", MAX_AMOUNT))
    remaining = max(0, budget - spent)
    unit = body.get("unit", "Divine Orb")
    names = methods(item["item_class"])
    allowed = body.get("allowed", names)
    if not isinstance(allowed, list) or not all(isinstance(n, str) for n in allowed):
        raise ValueError("Check your allowed currencies.")
    if body.get("priority") not in (None, *PRIORITIES):
        raise ValueError("Choose safest, cheapest or route.")
    weights, odds = for_goals(token, goals)
    rates = apply_recipes(quotes(with_inputs(names), body.get("overrides"), unit))
    warnings = list(item["warnings"])
    blocked, steps, strategies = set(), [], []
    if remaining <= 0:
        warnings.append("No budget remains. Stop and review the item.")
    info = bases()[target]
    if "runeforged" in info["tags"] or info["id"] in transformed_ids():
        warnings.append(f"Acquire {target} already transformed. Conversion costs and recipes are excluded.")
    if state and state.item_level and state.rarity == "Rare" and not state.open_slots():
        warnings.append("Full item. No seventh explicit modifier can be added.")
        blocked.add("Exalted Orb requires an open slot.")
    if state and any(a.fractured for a in state.affixes):
        blocked.add("An existing fracture prevents ordinary Forgemarks.")
    if state:
        for mark in marks(state.item_class):
            maximum = FORGEMARK_MAX_ITEM_LEVEL.get(mark)
            if mark not in allowed:
                continue
            if maximum is not None and state.item_level > maximum:
                blocked.add(f"{mark} supports item level {maximum} or below; this item is level {state.item_level}.")
    if state and state.has_crafted():
        blocked.add("A crafted modifier already occupies the crafted slot.")
    if not state:
        blocked.add("Resolve the imported item's warnings before modifying it.")
    supplied = set(body.get("sacrificable", []))
    protected = set(body.get("protected", []))
    if state:
        present = {a.mod_id for a in state.affixes}
        if not (protected | supplied) <= present or protected & supplied:
            raise ValueError("Review protected and sacrificial modifiers.")
        protected |= present - supplied
        required_lines = [a.line for a in state.affixes if not a.fractured
                          and a.mod_id in protected and a.group in goals
                          and goals[a.group]["status"] == "required"
                          and a.mod_id in goals[a.group]["eligible"]]
        if required_lines:
            warnings.append("Random removal can lose required modifiers if you allow protected losses: "
                            + "; ".join(required_lines) + ".")
    finished, partial, blank = (amount(body.get(k + "_price"), k + " price")
                                for k in ("finished", "partial", "base"))
    def add(key, title, detail, cost, status):
        if cost is not None and cost > remaining:
            status = "Over budget"
        strategies.append(dict(id=key, title=title, detail=detail, cost=cost, status=status))

    add("buy", "Buy finished", f"Verify every required tier on {target} before paying. "
        "An asking price does not establish a sale.", finished,
        "Enter asking price" if finished is None else "Within budget")
    partial_hint = "Look for the hardest required rolls with open slots for your remaining goals."
    partial_item = None
    partial_status = "Paste partial item"
    if body.get("partial_text"):
        partial_item, part = import_item({"text": body["partial_text"]})
        if partial_item["base_name"] != target:
            raise ValueError(f"The partial listing must match {target}.")
        if not part:
            partial_status = "Check import"
            partial_hint = " ".join(partial_item["warnings"])
        else:
            missing_here = missing(goals, part)
            done = not any(g["status"] == "required" for g in missing_here.values())
            partial_status = "Meets requirements" if done else "Verify slots"
            partial_hint = f"{part.open_pre()} prefix and {part.open_suf()} suffix slots open. All present modifiers protected."
            options = actions(part, "partial", goals, body, {a.mod_id for a in part.affixes},
                              rates, remaining - (partial or 0), blocked, weights)
            steps.extend(options)
            if not done:
                partial_status = "Conditional" if options else "No eligible improvement"
    add("partial", "Finish a partial " + target, partial_hint + " Price excludes finishing.", partial, partial_status)
    current = state and state.source != "scratch"
    done = bool(current and not any(g["status"] == "required" for g in missing(goals, state).values()))
    existing = actions(state, "modify", goals, body, protected, rates, remaining, blocked, weights) if current else []
    scratch_steps = actions(fresh, "scratch", goals, body, set(), rates, remaining - (blank or 0), blocked, weights)
    route = None
    # Neither a full route nor a restart total can include a reveal without its odds.
    # A base that cannot be planned yet, such as Absent Amulet, has no starting item to compare with.
    start = state or fresh
    hidden = [g["row"] for g in missing(goals, start).values() if g["status"] == "required" and "lord" in g["row"]] if start else []
    # Every total that can start over needs a base price. Without one, count a base at 1 Exalted Orb and say so.
    one_ex = rates["Exalted Orb"]["value"]
    price = blank or (Decimal(str(one_ex)) if one_ex else None)
    owned = dict(text=body["text"], protected=sorted(protected),
                 sacrificable=sorted(present - protected)) if current else None

    def lead(first, start, strategy):
        """Put a route's own first step at the top, adding it if it has no use by itself."""
        offered, held, left = ((existing, protected, remaining) if strategy == "modify" else
                               (scratch_steps, set(), remaining - (blank or 0)))
        if not any(s["materials"] == first for s in offered):
            offered.extend(actions(start, strategy, goals, body, held, rates, left, set(), weights, opening=first))
        offered.sort(key=lambda s: s["materials"] != first)
        return any(s["materials"] == first for s in offered)

    lacking = [g for g in missing(goals, state).values() if g["status"] == "required"] if current else []
    met = {a.line for a in state.affixes if a.group in goals and a.mod_id in goals[a.group]["eligible"]} if current else set()
    sure = min((s for s in existing if len(lacking) == 1 and s["forced"] and s["cost"] is not None and not met & set(s["risks"])),
               key=lambda s: s["cost"], default=None)

    unmet = missing(goals, state) if current else {}
    kept = [a.line for a in state.affixes if a.mod_id in protected and not a.fractured
            and (a.group not in goals or a.group in unmet)] if current else []

    spare = ("Nothing useful can be done while these lines are set to Keep: " + "; ".join(kept)
             + ". Set the ones you do not need to Can lose, then plan again.")

    def risky():
        """Steps that open up when a stat set to Keep may be lost."""
        return actions(state, "modify", goals, dict(body, risk=True), protected, rates, remaining, set(), weights)

    def likely():
        """Rough cost of going on with this item: its cheapest next hit, once for every stat still missing."""
        hits = [s["estimate"] for s in existing or risky() if s["estimate"] is not None]
        return min(hits) * len(lacking) if hits else None

    def held(path):
        """What to say when the only way on could remove a stat set to Keep, or nothing."""
        if kept and not existing and path["status"] == "limited":
            return spare  # Freeing the lines nobody asked for is safer than risking all of them.
        options = risky() if current and not existing and path["status"] == "limited" and body.get("risk") is not True else []
        return (f"Keep this item for now. The next step, {options[0]['currency']}, can remove a stat you set to Keep. "
                f"To see it, {ALLOW_RISK}.") if options else ""

    if body.get("priority") == "route" and remaining and not done and hidden:
        route = dict(status="unsupported", total=None, steps=[], direct=None, risks_protected=False, start="modify" if current else "scratch",
                     note=f"{' / '.join(hidden[0]['text'])} only comes from the {WELL}. Its odds are not published, so a full route "
                          "and its total cannot be worked out. The steps below still go one at a time.",
                     best="buy" if finished is not None else None, base_included=False,
                     compared=[] if finished is None else [dict(id="buy", total=float(finished))])
    elif body.get("priority") == "route" and remaining and not done:
        route = find_route(owned, dict(base_name=target, item_level=lvl), goals, rates, set(allowed),
                           body["max_attempt"], price, finished, weights, assumed=not blank, sure=sure, likely=likely)
        if route["total"] is None and any("lord" in g["row"] and g["status"] == "required" for g in goals.values()):
            route["note"] = (f"A miss here could cost you the {WELL} stat you already have. The odds of getting it back are not "
                             "published, so a full route and its total cannot be worked out.")
        if route["steps"]:
            own = route["start"] == "modify"
            if not lead(route["steps"][0]["materials"], state if own else fresh, route["start"]) and own:
                route["note"] = (route["note"] + " The first action can remove a protected line. "
                                 f"To record it as a step, {ALLOW_RISK}.").strip()
    # The step modes look one step ahead, so check that step against a new item.
    restart = None
    stuck, why = "", "Going on with this item is likely to cost more than a whole new one, which"
    if body.get("priority") and price and remaining and not done and start:
        others = {k: g for k, g in goals.items() if "lord" not in g["row"]}
        waiting = any(g["status"] == "required" and "essence" in g["row"] for g in missing(goals, start).values())
        def whole(item, seconds):
            return solve(item, goals if "text" in item and not hidden else others, rates, set(allowed), body["max_attempt"], price, seconds, weights)
        def anew():
            if len(others) < len(goals) and not any(g["status"] == "required" for g in others.values()):
                cost = rare_cost(rates, set(allowed))
                return dict(total=None if cost is None else float(cost))
            return whole(dict(base_name=target, item_level=lvl), 3)
        # A missed reforge or lock stays for good and can take the slot a goal needs.
        jammed = current and not existing and not waiting and any(
            a.fractured and not (a.group in goals and a.mod_id in goals[a.group]["eligible"]) for a in state.affixes)
        missed = hidden and current and next((a for a in state.affixes if a.desecrated and not a.fractured), None)
        # A reveal can also land on another wanted stat. It still takes the only revealed slot.
        wanted = missed and missed.group in goals and missed.mod_id in goals[missed.group]["eligible"]
        if missed and (wanted or missed.mod_id not in protected or body.get("risk") is True):
            again, total = retry_cost(state, others, body, rates, set(allowed), weights), anew()["total"]
            total = None if total is None else Decimal(str(total)) + price
            if total is not None and (again is None or again > total):
                restart = dict(total=float(total), step=None if again is None else float(again))
                why = "Getting this item ready for another reveal is likely to cost more than a new one, which"
            elif not existing:
                stuck = (f"Removing the missed {WELL} stat could take a line you set to Keep. "
                         f"To allow that, {ALLOW_RISK}. Or start again on a normal base.")
        elif hidden:
            if existing and existing[0]["materials"][-1] not in BONES and any(g["status"] == "required" for g in others.values()):
                restart, _ = restart_check(existing[0], price, anew, lambda: finish(owned, 6, whole, sure))
        elif jammed and not (route and route["steps"]) and (total := anew()["total"]) is not None:
            restart = dict(total=float(Decimal(str(total)) + price), step=None)
            why = "No allowed step can finish this item. A new one"
        elif body["priority"] == "route" and len(others) == len(goals):
            stuck = held(route)  # The route already compared starting over.
        elif waiting:
            # The Essence needs a line to remove, which no single step can see. Follow the full route.
            path = find_route(owned, dict(base_name=target, item_level=lvl), goals, rates, set(allowed), body["max_attempt"], price, None, weights, sure=sure, likely=likely)
            if current and path["start"] == "scratch" and path["total"] is not None:
                restart = dict(total=path["total"], step=None)
            elif not (path["steps"] and lead(path["steps"][0]["materials"], start, path["start"])) and current and not existing:
                stuck = held(path) or "Keep this item for now. " + (path["note"] or f"The next step can remove a line you set to Keep. To see it, {ALLOW_RISK}.")
        elif existing and scratch_steps and len(others) == len(goals):
            restart, better = restart_check(existing[0], price, anew, lambda: finish(owned, 6, whole, sure))
            if better and body["priority"] == "cheapest":
                existing.sort(key=lambda s: s["materials"] != better)
        elif existing and scratch_steps and len(others) < len(goals):
            # The item holds its revealed stat. Compare one more likely hit with revealing it again on new items.
            spend = (Decimal(str(route["total"])) if route and route["total"] is not None else
                     existing[0]["estimate"] if existing[0]["estimate"] is not None else existing[0]["cost"])
            lord = next(g for g in goals.values() if "lord" in g["row"])
            tries = reveal_tries(token, item["item_class"], lvl, lord, rates, set(allowed))
            if spend is not None and tries and (total := anew()["total"]) is not None:
                total = Decimal(str(total)) + price
                if spend > tries[0] * (total + tries[1]):
                    restart = dict(total=float(total), step=float(spend))
                    why = (f"Going on is likely to cost {rough(spend)} {SHORT[unit]}, more than a new item with a new reveal. This assumes each stat "
                           "on offer there is equally likely, because no odds are published. A new item")
        if restart:
            restart["base_known"] = bool(blank)
            if route:
                # Its own steps are for the item being given up.
                route.update(start="scratch", steps=[], total=None, direct=None, risks_protected=False, best=None, base_included=False, compared=[])
    steps.extend(existing)
    suffixes = [a.line for a in state.affixes if a.affix_type == "Suffix" and not a.fractured] if current else []
    modify = "Paste the item you own." if not current else "Recheck every roll after one action."
    if suffixes and not state.open_suf():
        modify += " Occupied suffixes: " + " / ".join(suffixes) + "."
    if current and not existing and not done:
        modify += " No permitted improvement. Keep it or compare a replacement."
    add("modify", "Modify " + item["base_name"], modify, existing[0]["cost"] if existing else None,
        "Requirements met" if done else "Next step" if existing else "On hold")
    if current:
        forge = [s for s in existing if s["materials"][0] in marks(item["item_class"])]
        add("forge", "Replace with a Forgemark",
            "Mark every line you want changed, then reforge once. The random results lock permanently. "
            + ("Review the mark under Modify." if forge else "No eligible, permitted target. Review protection and budget."),
            forge[0]["cost"] if forge else None, "Irreversible" if forge else "On hold")
        if forge:
            strategies[-1].update(next_currency=forge[0]["currency"], entry_with_step=forge[0]["cost"])
        add("keep", "Keep " + item["name"], "Preserve the current rolls while you compare listings.", 0, "No risk")
    steps.extend(scratch_steps)
    hint = bases()[target].get("implicit") or "No recorded implicit"
    add("scratch", "Start a new " + target, f"Normal, item level {lvl}. {hint}. Base price only. "
        "Restart only after pricing another base.", blank, "Conditional" if scratch_steps else "No eligible step")
    # Make the initial commitment comparable without representing it as a
    # completion cost. Stop early if buying already dominates a priced route.
    for strategy in strategies:
        key = strategy["id"]
        if key not in ("modify", "partial", "scratch"):
            continue
        options = [s for s in steps if s["strategy"] == key]
        if not options:
            continue
        first = options[0]
        initial = 0 if key == "modify" else strategy["cost"]
        combined = None if initial is None or first["cost"] is None else initial + first["cost"]
        strategy.update(next_currency=first["currency"], entry_with_step=combined)
        if combined is not None and finished is not None and combined >= finished and finished <= remaining:
            strategy["opening_advice"] = "Verify the finished listing first. Its ask is at or below this opening spend."
    reference = []
    if current:
        for op in candidates(state):
            if op.currency not in allowed or (op.omen and op.omen not in allowed):
                continue
            if not (op.forced or op.currency in ("Fracturing Orb", "Divine Orb")):
                continue
            risks = [a.line for a in op.at_risk]
            if any(a.mod_id in protected for a in op.at_risk):
                continue
            if not any(s["currency"] == op.currency for s in existing):
                reference.append(dict(currency=op.currency, reason=op.reason, risks=risks,
                                      irreversible=op.irreversible, cost=rates[op.currency]["value"]))
    if not remaining:
        summary = "Stop here. Your budget is exhausted."
    elif done:
        summary = "Required goals met. Stop before risking a useful item."
    elif current and not existing and kept:
        summary = spare
    elif current and not existing:
        summary = "Keep the current item while you compare replacements."
    elif finished is not None and finished <= remaining:
        summary = "The finished listing fits your budget. Verify it before risking a random craft."
    elif existing and existing[0]["forced"]:
        summary = "A guaranteed modifier is available. Check the cost and roll range."
    else:
        summary = "Compare the next action with a verified asking price."
    priority = body.get("priority")
    if restart:
        where = f" before the {WELL}." if len(others) < len(goals) else "."
        summary = restart["note"] = ("Start again on a normal base. " + why
                                     + f" takes about {rough(restart['total'])} {SHORT[unit]}{where}")
        if not blank:
            restart["note"] += " " + ASSUMED_BASE
    elif stuck:
        summary = stuck
    elif route:
        summary = advise_route(route, item["base_name"], remaining)
    elif priority and remaining and not done and current and (existing or not kept):
        summary = advise(priority, existing, finished if finished is not None and finished <= remaining else None, unit)
    if item["dps"] is not None:
        warnings.append("Weapon DPS uses displayed properties. Skill effects and character damage require a separate build calculation.")
    if any(s["conditional"] for s in steps):
        warnings.append("Unpriced steps require a cost check before spending."
                        + ("" if route and route["total"] is not None else " No completion price is known."))
    # Keep JSON numbers at the boundary. Arithmetic above uses integer counts or exact decimals.
    for row in steps + strategies:
        for field in ("cost", "entry_with_step", "estimate"):
            if row.get(field) is not None:
                row[field] = float(row[field])
    return dict(priority=priority, route=route, restart=restart, odds=odds, summary=summary, warnings=warnings, remaining=float(remaining), strategies=strategies,
                reference=reference, unsupported=UNSUPPORTED,
                steps=steps, starts=dict(scratch=scratch, partial=partial_item), blocked=sorted(blocked), quotes=rates, utility=utility(state) if state else [],
                dps=item["dps"], dps_status=item["dps_status"],
                unit=unit, spent=float(spent), budget=float(budget), patch=PATCH, league=LEAGUE,
                provenance="assumed_uniform" if body.get("experimental") is True else "eligibility_only")
