"""Cheapest estimated way to the finished item, for the guided planner.

This reuses the scenario solver. Its totals use estimated modifier weights when
there are any, and otherwise equal odds. The game does not publish real ones.
"""
from decimal import Decimal
from time import monotonic

from prices import EX, MAX_AMOUNT, TICK
from scenario import solve_scenario

RESTART = "Restart (fresh base)"
SECONDS = 14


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
        result = solve_scenario(dict(start, experimental=True, fracturing=True, prices=prices, essence_prices=essences,
                                     prefixes=sides["Prefix"], suffixes=sides["Suffix"],
                                     allowed=[*known, "White Base"]), search_seconds=seconds, weights=weights)
    except ValueError as exc:
        return dict(status="unsupported", total=None, steps=[], note=str(exc))
    if result["status"] != "ok":
        note = {"limited": "This item has too many possibilities to work out in time. Use the next step instead.",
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


NO_BASE = ("No price for a normal base was entered, so this route never starts over on a new one. "
           "That can make the total far too high. Enter a normal base price to compare starting over.")


def find_route(owned, fresh, goals, rates, allowed, cap, base_price, finished, weights=None):
    """Compare finishing the owned item, starting over and buying."""
    deadline = monotonic() + SECONDS
    routes = {}
    if owned:
        seconds = 6 if base_price else 10
        routes["modify"] = solve(owned, goals, rates, allowed, cap, base_price, seconds, weights)
        # A miss can fill a slot that only a random removal clears. If protection
        # rules that out, show the route anyway and name what it could cost.
        if routes["modify"]["status"] == "unreachable" and owned["protected"]:
            loose = dict(owned, protected=[], sacrificable=owned["protected"] + owned["sacrificable"])
            row = solve(loose, goals, rates, allowed, cap, base_price, max(1, min(seconds, deadline - monotonic() - 3)), weights)
            if row["total"] is not None:
                routes["modify"] = dict(row, risks_protected=True)
        # Abandoning the item at once is the same plan as starting over.
        if routes["modify"]["steps"] and not routes["modify"]["steps"][0]["materials"]:
            del routes["modify"]
    if not owned or base_price:
        left = deadline - monotonic()
        if left > 4:
            row = solve(fresh, goals, rates, allowed, cap, base_price, min(10, left - 3), weights)
            if row["total"] is not None and base_price:
                row["total"] = float((Decimal(str(row["total"])) + base_price).quantize(TICK))
                row["direct"] = float((Decimal(str(row["direct"])) + base_price).quantize(TICK))
            routes["scratch"] = row
    totals = {key: Decimal(str(row["total"])) for key, row in routes.items() if row["total"] is not None}
    if finished is not None:
        totals["buy"] = finished
    best = min(totals, key=lambda key: (totals[key], key != "buy")) if totals else None
    shown = best if best in routes else next(iter(routes), None)
    chosen = routes.get(shown) or dict(status="limited", total=None, steps=[], note="")
    if not base_price and chosen["steps"]:
        chosen = dict(chosen, note=(NO_BASE + " " + chosen["note"]).strip())
    return dict(chosen, risks_protected=chosen.get("risks_protected", False), direct=chosen.get("direct"),
                best=best, start=shown, base_included=shown == "scratch" and bool(base_price),
                compared=[dict(id=key, total=float(value)) for key, value in sorted(totals.items(), key=lambda p: p[1])])
