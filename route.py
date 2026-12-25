"""Cheapest estimated way to the finished item, for the guided planner.

This reuses the scenario solver. Its totals use estimated modifier weights when
there are any, and otherwise equal odds. The game does not publish real ones.
"""
from decimal import Decimal
from math import inf
from time import monotonic

from prices import EX, MAX_AMOUNT, TICK
from scenario import solve_scenario

RESTART = "Restart (fresh base)"
SECONDS = 13


def _names(action):
    """Solver label to material names in the planner's order."""
    parts = action.removeprefix("Essence: ").split(" + ")
    return sorted(parts, key=lambda name: not name.startswith("Omen "))


def _step(row, factor, rates):
    restart = row["action"] == RESTART
    names = ["another normal base"] if restart else _names(row["action"])
    fail = row["on_fail"] or {}
    return dict(
        action="Buy another normal base" if restart else " + ".join(names),
        materials=[] if restart else names,
        cost=float((Decimal(str(row["cost"])) / factor).quantize(TICK)),
        adds=[s["text"] for s in row["secures"]],
        locks=row["action"] == "Fracturing Orb",
        certain=row["on_fail"] is None,
        bench=[rates[n]["bench"] for n in names if rates.get(n, {}).get("bench")],
        if_missed=["Buy another normal base" if a == RESTART else " + ".join(_names(a))
                   for a in fail.get("next_actions", [])])


OUT_OF_TIME = dict(status="limited", total=None, steps=[],
                   note="This item has too many possibilities to work out in time. Use the next step instead.")


def solve(start, goals, rates, allowed, cap, base_price, seconds, weights):
    """One route, or a plain reason there is none."""
    factor = Decimal(1) if rates[EX]["provenance"] == "identity" else rates[EX]["ex_per_unit"]
    if factor is None:
        return dict(status="unpriced", total=None, steps=[], note="Add currency prices to work out a full route.")
    factor = Decimal(str(factor))
    known = {name: float(Decimal(str(q["value"])) * factor) for name, q in rates.items()
             if name in allowed and q["value"] is not None and Decimal(str(q["value"])) <= cap}
    essences = {n: v for n, v in known.items() if "Essence" in n}
    prices = {n: v for n, v in known.items() if n not in essences} | {EX: 1}
    if base_price:
        prices["White Base"] = float(base_price * factor)
    sides = {side: [g["row"]["mod_id"] for g in goals.values()
                    if g["status"] == "required" and g["row"]["affix_type"] == side] for side in ("Prefix", "Suffix")}
    try:
        result = solve_scenario(dict(start, experimental=True, leave_item=True, fracturing=True, prices=prices, essence_prices=essences,
                                     prefixes=sides["Prefix"], suffixes=sides["Suffix"],
                                     allowed=[*known, "White Base"]), search_seconds=seconds, weights=weights)
    except ValueError as exc:
        return dict(status="unsupported", total=None, steps=[], note=str(exc))
    if result["status"] != "ok":
        note = {"limited": OUT_OF_TIME["note"],
                "unreachable": "No full route was found with these prices and protected lines."
                               + ("" if base_price else " Enter a normal base price to allow starting over."),
                }.get(result["status"], result["msg"])
        return dict(status=result["status"], total=None, steps=[], note=note)
    total = Decimal(str(result["expected_cost"])) / factor
    if total > MAX_AMOUNT:
        return dict(status="unreachable", total=None, steps=[], note="Every route found costs more than the site can show.")
    return dict(status="ok", total=float(total.quantize(TICK)),
                steps=(steps := [_step(row, factor, rates) for row in result["steps"]]),
                direct=float(sum((Decimal(str(s["cost"])) for s in steps), Decimal(0))),
                note="Restarts after each miss, because a wider search ran out of time."
                if result["policy_scope"] == "restart_fallback" else "")


ASSUMED_BASE = ("No price for a normal base was entered, so this counts one at 1 Exalted Orb. "
                "Enter the real price under Compare with buying or another base if yours costs more.")


def _gives_up(row):
    """True when the first action already abandons the item."""
    return bool(row["steps"]) and not row["steps"][0]["materials"]


def one_step(step):
    """The route for a single step that is certain to finish the item."""
    cost = float(Decimal(str(step["cost"])).quantize(TICK))
    return dict(status="ok", total=cost, direct=cost, note="", steps=[dict(
        action=step["currency"], materials=step["materials"], cost=cost, adds=step["adds"],
        locks=False, certain=True, bench=step["bench"], if_missed=[])])


def finish(owned, seconds, attempt, sure=None):
    """The cheapest way found to finish the item in hand.

    The search never adds a second miss next to one that can be removed, so an
    item with an expendable line looks worse than it is. Working around every
    line that is already there is also allowed, and quick to search, so try it first.
    ``sure`` is a step that finishes the item for certain. It needs no search, so it
    stands even when the search runs out of time.
    """
    known = [one_step(sure)] if sure else []
    if not owned["sacrificable"]:
        return min([*known, attempt(owned, seconds)], key=_cost)
    deadline = monotonic() + seconds
    kept = attempt(dict(owned, protected=owned["protected"] + owned["sacrificable"], sacrificable=[]), seconds * .3)
    row = attempt(owned, max(1, deadline - monotonic()))
    # Giving up only means something once the wider search had its say.
    if _gives_up(kept) and row["status"] == "limited":
        return min([*known, row], key=_cost)
    return min([*known, row, kept], key=_cost)


def _cost(row):
    return inf if row["total"] is None else row["total"]


def find_route(owned, fresh, goals, rates, allowed, cap, base_price, finished, weights=None, assumed=False,
               sure=None, likely=None):
    """Compare finishing the owned item, starting over and buying.

    ``assumed`` marks a base price the visitor did not enter. ``sure`` is a step that
    finishes the owned item for certain. ``likely`` returns a rough cost of going on with the
    owned item, or None. It is only used when the search for that item runs out of time.
    """
    deadline = monotonic() + SECONDS
    routes, undecided = {}, False

    def attempt(start, limit):
        return solve(start, goals, rates, allowed, cap, base_price, limit, weights)

    # A new item is the smaller search, so its answer is ready even when the
    # item in hand turns out to be too much to search.
    if not owned or base_price:
        row = attempt(fresh, 5 if owned else 10)
        if row["total"] is not None and base_price:
            row["total"] = float((Decimal(str(row["total"])) + base_price).quantize(TICK))
            row["direct"] = float((Decimal(str(row["direct"])) + base_price).quantize(TICK))
        routes["scratch"] = row
    if owned:
        seconds = 9
        routes["modify"] = finish(owned, seconds, attempt, sure)
        # A miss can fill a slot that only a random removal clears. If protection
        # rules that out, or a new base then looks better at once, try without
        # protection and name what that route could cost.
        if (routes["modify"]["status"] == "unreachable" or _gives_up(routes["modify"])) and owned["protected"]:
            loose = dict(owned, protected=[], sacrificable=owned["protected"] + owned["sacrificable"])
            left = deadline - monotonic()
            row = attempt(loose, min(seconds, left)) if left > 1 else routes["modify"]
            if row["status"] == "limited" or row["total"] is not None and not _gives_up(row):
                routes["modify"] = dict(row, risks_protected=row["status"] != "limited")
            elif left <= 1:
                routes["modify"] = dict(OUT_OF_TIME)
        # Running out of time says nothing about the item, so it is no reason to give it up.
        # Only a next step that already looks dearer than a whole new item is.
        if routes["modify"]["status"] == "limited" and "scratch" in routes and routes["scratch"]["total"] is not None:
            rough = likely() if likely else None
            if rough is None or rough > Decimal(str(routes["scratch"]["total"])):
                del routes["modify"]
            else:
                undecided = True
        # Abandoning the item at once is the same plan as starting over.
        if "modify" in routes and _gives_up(routes["modify"]):
            del routes["modify"]
    totals = {key: Decimal(str(row["total"])) for key, row in routes.items() if row["total"] is not None}
    if finished is not None:
        totals["buy"] = finished
    best = min(totals, key=lambda key: (totals[key], key != "buy")) if totals else None
    if undecided and best != "buy":
        best = None
    shown = best if best in routes else "modify" if "modify" in routes else next(iter(routes), None)
    chosen = routes.get(shown) or dict(status="limited", total=None, steps=[], note="")
    if assumed and chosen["steps"]:
        chosen = dict(chosen, note=(ASSUMED_BASE + " " + chosen["note"]).strip())
    return dict(chosen, risks_protected=chosen.get("risks_protected", False), direct=chosen.get("direct"),
                best=best, start=shown, base_included=shown == "scratch" and bool(base_price),
                compared=[dict(id=key, total=float(value)) for key, value in sorted(totals.items(), key=lambda p: p[1])])
