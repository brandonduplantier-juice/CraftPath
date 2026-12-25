"""Public quantitative scenarios over validated items and an explicit model.

No network requests or application globals are used here. Currency values are
positive Exalted-unit scenario inputs; random additions and removals are model
assumptions, not measured game probabilities.
"""
from dataclasses import replace
from decimal import Decimal
from math import ceil, expm1, fsum, inf, isfinite, log1p
from time import monotonic
from types import SimpleNamespace

from catalog import bases, genesis_only, goal_pool, table
from crafting_rules import ORB, OMENS
from item_parser import import_item
from item_state import ItemState, capacity
from prices import EX, LEAGUE, amount, load_prices, validated
from solver import FRESH, RESTART, SearchLimit, Solver, State


class Mod(SimpleNamespace):
    def weight_for(self, _):
        return self.weight


class Essence(SimpleNamespace):
    def forced_mod(self, _):
        return self.mod


def _list(body, key):
    value = body.get(key, [])
    if not isinstance(value, list) or len(value) > 6 or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{key} must be a list of up to six modifier IDs.")
    return value


def _starting_item(body):
    """Never infer occupied groups from the former anonymous-junk interface."""
    if any(body.get(k) for k in ("have_prefixes", "have_suffixes", "junk_prefixes", "junk_suffixes")):
        raise ValueError("Paste the complete item. Anonymous occupied-slot counts cannot establish its rules.")
    if body.get("text") or body.get("base_name"):
        item, state = import_item(body)
        if body.get("text"):
            if body.get("base") not in (None, "", item["used_base"]):
                raise ValueError("The selected pool conflicts with the pasted item.")
            if body.get("item_level") not in (None, item["item_level"]):
                raise ValueError("The selected item level conflicts with the pasted item.")
        elif state and body.get("start_rarity"):
            state = replace(state, rarity=body["start_rarity"])
            item = dict(item, rarity=state.rarity, open_prefixes=state.open_pre(),
                        open_suffixes=state.open_suf())
        return item, state
    token, level = body.get("base"), body.get("item_level")
    info = next((b for b in table("bases_index") if b["token"] == token), None)
    if not info or type(level) is not int or not 1 <= level <= 100:
        raise ValueError("Choose a supported pool and item level from 1 to 100.")
    if info.get("availability") == "unconfirmed":
        return dict(used_base=token, safe=False, warnings=["Availability of this pool is unconfirmed in the current league."]), None
    state = ItemState(token, level, body.get("start_rarity", "Normal"), item_class=info["class_name"])
    return dict(used_base=token, item_level=level, rarity=state.rarity, base_name="",
                item_class=state.item_class, safe=True, warnings=[]), state


def _rows(state):
    rows = goal_pool(state.base_token).copy()
    for mid in genesis_only(state.base_token):
        rows[mid] = dict(rows[mid], weight=0)
    special = table("essence_mods")
    desecrated = {m["mod_id"]: dict(m, text=m["lines"])
                  for m in table("desecrated_mods")["mods"]}
    for affix in state.affixes:
        if affix.mod_id not in rows:
            row = special.get(affix.mod_id) or desecrated.get(affix.mod_id)
            if not row:
                raise ValueError("An imported modifier has no supported model identity.")
            rows[affix.mod_id] = dict(row, weight=0)
    return rows


def _protection(body, state):
    present = {a.mod_id for a in state.affixes}
    sacrificed = set(_list(body, "sacrificable"))
    protected = set(_list(body, "protected")) if "protected" in body else present - sacrificed
    if not (protected | sacrificed) <= present or protected & sacrificed:
        raise ValueError("Check the selected protected and sacrificial modifiers.")
    return frozenset(protected)


def _state(state, solver, protected):
    present = {a.mod_id for a in state.affixes}
    good = present & solver.acceptable
    junk = present - good
    jp = sum(solver._prefix(i) for i in junk)
    return State(state.rarity, frozenset(good), jp, len(junk) - jp, frozenset(junk),
                 frozenset(a.mod_id for a in state.affixes if a.crafted),
                 frozenset(a.mod_id for a in state.affixes if a.fractured), protected,
                 frozenset(a.mod_id for a in state.affixes if a.desecrated))


def _describe(s, solver, *, initial=False):
    op, os, _, _ = solver._slots(s)
    def representation(mid):
        if initial or not solver.restricted or mid not in solver.weights or mid in (s.crafted | s.fractured | s.desecrated):
            return dict(representative=False, representation="exact_id")
        row = solver.mods[mid]
        count = sum(solver.mods[i].group == row.group and solver.mods[i].affix_type == row.affix_type
                    and (i in solver.acceptable) == (mid in solver.acceptable)
                    for i in solver.weights)
        collapsed = count > 1 and (mid in solver.acceptable or solver.policy_mode != "restart")
        # The number of tiers in the equivalence class is not the number a
        # particular currency can roll. Do not publish a count without its floor.
        return dict(representative=collapsed,
                    representation=("goal_equivalent" if mid in solver.acceptable else "non_goal_equivalent")
                    if collapsed else "exact_id")
    return dict(rarity=s.rarity, open_prefixes=op, open_suffixes=os,
                affixes=[dict(id=i, group=solver.mods[i].group,
                              side=solver.mods[i].affix_type,
                              text=(solver.initial_lines.get(i) if initial else None)
                                   or " / ".join(getattr(solver.mods[i], "text", [i])),
                              goal=i in solver.acceptable, crafted=i in s.crafted,
                              fractured=i in s.fractured, protected=i in s.protected,
                              desecrated=i in s.desecrated, **representation(i))
                         for i in sorted(s.present)])


def _route(solver, start, values, policy):
    steps, seen, current = [], set(), start
    while current in policy and current not in seen and len(steps) < 16:
        seen.add(current)
        label = policy[current]
        # Raw modeled outcomes preserve the specific occupied groups even when
        # a restart-only fallback coalesces equivalent matrix rows internally.
        action = next(a for a in solver.actions(current) if a[0] == label)
        _, cost, outs = action
        def gained(s):
            return {solver.mods[i].group for i in s.secured} - {solver.mods[i].group for i in current.secured}
        p_useful = fsum(p for p, ns in outs if gained(ns))
        # This is one explicitly labeled policy branch, not a guaranteed route.
        _, nxt = max(outs, key=lambda pair: (len(gained(pair[1])),
                         -values.get(pair[1], inf), pair[0]))
        rendered = []
        for p, ns in sorted(outs, key=lambda pair: -pair[0])[:32]:
            value = values.get(ns, inf)
            rendered.append(dict(p=p, state=_describe(ns, solver), goal=solver.is_goal(ns),
                                 progress=bool(gained(ns)), lost=sorted(current.present - ns.present),
                                 next_action=policy.get(ns), expected_remaining=value if isfinite(value) else None))
        def failed(ns):
            if solver.is_goal(ns) or label == RESTART:
                return False
            if label == "Fracturing Orb":
                return not ns.fractured <= ns.secured
            if label.startswith("Orb of Annulment"):
                return bool(current.secured - ns.secured) or len(ns.junk) >= len(current.junk)
            return not gained(ns)
        failures = [(p, ns) for p, ns in outs if failed(ns)]
        failure_mass = fsum(p for p, _ in failures)
        on_fail = None
        if failures:
            recovery = {policy.get(ns) for _, ns in failures}
            finite = [values[ns] for _, ns in failures if isfinite(values.get(ns, inf))]
            on_fail = dict(p=failure_mass, outcome="recoverable" if len(finite) == len(failures) else "unreachable_in_model",
                           next_action=next(iter(recovery)) if len(recovery) == 1 else None,
                           next_actions=sorted(r for r in recovery if r),
                           recovery_cost=max(finite) if finite else None,
                           bricked_p=fsum(p for p, ns in failures if not isfinite(values.get(ns, inf))),
                           advice="Paste the actual result. Recovery depends on its occupied groups and protected modifiers.")
        secured = [dict(mod=mid, group=solver.mods[mid].group, or_better=True,
                        text=" / ".join(getattr(solver.mods[mid], "text", [mid])))
                   for mid in solver.wanted if solver.mods[mid].group in gained(nxt)]
        steps.append(dict(n=len(steps) + 1, action=label, rarity=current.rarity,
                          cost=cost, cost_each=cost, p=p_useful, p_useful=p_useful,
                          expected_remaining=values[current], expected_attempts=None,
                          secures=secured, is_essence=label.startswith("Essence: "),
                          setup_note=("Rarity upgrade or recovery step; no target group secured on this branch."
                                      if not secured else None), on_fail=on_fail,
                          outcomes=rendered, outcomes_count=len(outs),
                          shown_probability=fsum(o["p"] for o in rendered),
                          state=_describe(current, solver, initial=not steps), result_state=_describe(nxt, solver)))
        current = nxt
    return steps, solver.is_goal(current)


def _distribution(solver, start, policy, budget):
    if start != FRESH or len(solver.wanted) != 1 or not solver.base_cost or start not in policy:
        return {}
    _, cost, outs = next(a for a in solver.actions(start) if a[0] == policy[start])
    hit = fsum(p for p, ns in outs if solver.is_goal(ns))
    if not 0 < hit <= 1 or not all(solver.is_goal(ns) or policy.get(ns) == RESTART for _, ns in outs):
        return {}
    first = Decimal(str(cost))
    cycle = first + Decimal(str(solver.base_cost))
    def percentile(q):
        attempts = 1 if hit == 1 else ceil(log1p(-q) / log1p(-hit))
        return float(first + (attempts - 1) * cycle)
    result = dict(median=percentile(.5), p90=percentile(.9), per_attempt=hit)
    if budget is not None:
        n = 0 if first > budget else 1 + int((budget - first) // cycle)
        result["within_budget"] = float(n > 0) if hit == 1 else -expm1(n * log1p(-hit))
    return result


def solve_scenario(body, *, snapshot=None, search_seconds=2.0, weights=None):
    """Return a JSON-ready result; ValueError denotes invalid user input.

    ``weights`` maps every ordinary modifier ID that can roll to its estimated
    weight. Without it, every eligible modifier has equal weight.
    """
    if body.get("experimental") is not True:
        return dict(status="unsupported", expected_cost=None, steps=[],
                    msg="Choose the assumed-uniform scenario explicitly. Game spawn weights are not verified.")
    model = dict(name="assumed_uniform", verified=False,
                 additions="Equal mass per eligible ordinary modifier ID, including losing tiers.",
                 removals="Uniform among all eligible removable affixes; never conditioned on a favorable removal.",
                 numerical_rolls="Not simulated. Future states describe modifier groups and target-tier thresholds.")
    if weights is not None:
        model.update(name="empirically_estimated", additions="Estimated weight per eligible ordinary modifier ID.")
    item, owned = _starting_item(body)
    if owned is None:
        return dict(status="unsupported", expected_cost=None, steps=[], item=item, model=model,
                    msg=" ".join(item.get("warnings", [])), limitations=item.get("warnings", []))
    rows = _rows(owned)
    if weights is not None:
        rows = {mid: dict(row, weight=weights.get(mid, 0) if row["weight"] else 0) for mid, row in rows.items()}
    targets = []
    for key, side, maximum in zip(("prefixes", "suffixes"), ("Prefix", "Suffix"),
                                  capacity(owned.base_name, "Rare")):
        ids = _list(body, key)
        if len(ids) > maximum:
            raise ValueError(f"This base allows at most {maximum} {key}.")
        for mid in ids:
            # A reveal that is already on the item can be kept. A new one has no published odds.
            if isinstance(mid, str) and mid.startswith("AbyssMod") and mid not in {a.mod_id for a in owned.affixes}:
                return dict(status="unsupported", expected_cost=None, steps=[], model=model,
                            msg="Reveal generation and its probabilities are not modeled.")
            if mid not in rows or rows[mid]["affix_type"] != side:
                raise ValueError("A selected modifier is not on that side of this item pool.")
        targets.extend(ids)
    if not targets:
        raise ValueError("Choose at least one target modifier.")
    protected = _protection(body, owned)
    budget = amount(body.get("budget"), "budget")
    spent = amount(body.get("spent"), "spending", Decimal(0))
    remaining = max(Decimal(0), budget - spent) if budget is not None else None
    snap = snapshot if snapshot is not None else (load_prices() if "prices" not in body else None)
    if "prices" in body:
        rates = validated(body["prices"])
    else:
        if not isinstance(snap, dict) or snap.get("league", LEAGUE) != LEAGUE or snap.get("provider_league") not in (None, LEAGUE):
            raise ValueError("Currency snapshot contradicts the configured league.")
        rates = validated({EX: 1} if snap.get("stale") else snap.get("prices", {}))
    ess_rates = validated(body.get("essence_prices", {}))
    allowed = body.get("allowed")
    methods = body.get("methods")
    if methods is not None and (not isinstance(methods, list) or
                               not set(methods) <= {"essence", "tiered", "omens"}):
        raise ValueError("Select supported method categories: essence, tiered and omens.")
    essences = [Essence(**e) for e in table("essences_by_class").get(owned.item_class, [])]
    mods = [Mod(**row) for row in rows.values()]
    def make(mode):
        result = Solver(mods, owned.base_token, owned.item_level, targets, rates,
                        item_class=owned.item_class, essences=essences, essence_prices=ess_rates,
                        enabled_methods=methods, base_name=owned.base_name, allowed=allowed,
                        policy_mode=mode, provenance=model["name"])
        result.leave_item = body.get("leave_item") is True
        result.initial_lines = {a.mod_id: a.line for a in owned.affixes}
        return result
    solver = make("recovery")
    start = _state(owned, solver, protected)
    solver._slots(start)
    categories = set(methods) if methods is not None else {"tiered", "omens", "essence"}
    relevant = {name for name, (_, floor) in ORB.items()
                if not floor or "tiered" in categories} | {"Orb of Annulment"}
    if not protected or body.get("leave_item") is True:
        relevant.add("White Base")
    if not solver.restricted:
        relevant.add("Orb of Alchemy")
    if "omens" in categories:
        relevant.update(OMENS)
    if "essence" in categories:
        relevant.update(e.name for e in essences if e.mod in solver.acceptable)
    missing_prices = sorted(n for n in relevant if n not in rates and n not in ess_rates
                            and (allowed is None or n in allowed))
    common = dict(base=owned.base_token, base_name=owned.base_name, item_level=owned.item_level,
                  item=item, model=model, weights_source=model["name"], unit=EX,
                  budget=float(budget) if budget is not None else None, spent=float(spent),
                  remaining=float(remaining) if remaining is not None else None,
                  initial_base_included=False, missing_prices=missing_prices,
                  start_state=_describe(start, solver, initial=True), distribution={}, steps=[],
                  expected_cost=None, approximate=False)
    limitations = ["These are scenario calculations, not verified game odds or a promised completion price.",
                   "Numeric roll minima, new fractures, Forgemarks, reveals, Fluxes and conversions are outside this probability model.",
                   "An existing base is already owned; a White Base price pays only for an allowed restart."]
    if body.get("fracturing") is True:
        limitations[1] = limitations[1].replace("new fractures, ", "")
    if solver.restricted:
        limitations.append("Bounded recovery keeps at most one mutable missed affix, or does not increase an imported higher count. It can miss a cheaper policy.")
        limitations.append("Large-pool Alchemy and double-add Exaltation probabilities remain outside this search.")
    began = monotonic()
    scope = "bounded_recovery" if solver.restricted else "exhaustive_within_model"
    try:
        values, policy = solver.solve(start, time_budget=search_seconds, max_states=2500, max_transitions=600000)
    except SearchLimit as exc:
        first_limit = str(exc)
        if owned.affixes:
            return dict(common, status="limited", restricted=True, policy_scope=scope,
                        search=solver.search_stats, limitations=limitations,
                        msg="Owned-item search reached its bound: " + first_limit)
        # A fallback is a disclosed smaller policy, never a substitute fresh
        # item for an imported owned item. Prices and target predicates stay fixed.
        solver = make("restart")
        start = _state(owned, solver, protected)
        scope = "restart_fallback"
        limitations.append("Broader search reached its bound (" + first_limit + "). This result uses the smaller restart-after-miss policy.")
        try:
            values, policy = solver.solve(start, time_budget=3.0)
        except SearchLimit as final:
            return dict(common, status="limited", restricted=True, policy_scope=scope,
                        search=solver.search_stats, limitations=limitations, msg=str(final))
    total = values.get(start, inf)
    if body.get("fracturing") is True and scope != "restart_fallback":
        searched = solver.search_stats
        locked = solver.solve_lock(start, total, search_seconds - (monotonic() - began), values, policy,
                                   max_states=2500, max_transitions=600000)
        solver.search_stats = searched
        if locked:
            values, policy = locked
            total = values[start]
    if not isfinite(total):
        return dict(common, status="unreachable", bricked=False, restricted=solver.restricted,
                    policy_scope=scope, search=solver.search_stats, limitations=limitations,
                    msg="No completing policy in this model with the selected protections, prices and methods. This does not prove the item cannot be crafted.")
    steps, reaches_goal = _route(solver, start, values, policy)
    return dict(common, status="ok", expected_cost=total, steps=steps,
                restricted=solver.restricted, policy_scope=scope, search=solver.search_stats,
                limitations=limitations, example_reaches_goal=reaches_goal,
                over_budget=remaining is not None and Decimal(str(total)) > remaining,
                distribution=_distribution(solver, start, policy, remaining),
                msg="Expected additional cost under the explicit model. The displayed route is one policy branch; paste each actual result to replan.")
