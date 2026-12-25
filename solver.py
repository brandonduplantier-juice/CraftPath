"""Bounded stochastic shortest-path experiments on exact equipment states.

The input weights are a model, never evidence of in-game odds. See SOLVER.md for
the restricted policy class used on large pools and the termination criteria.
"""
from __future__ import annotations

import os
from collections import defaultdict, deque
from dataclasses import dataclass, replace
from functools import cached_property
from math import fsum, inf, isclose, isfinite
from time import monotonic

# One request runs on one small server share. More math threads only wait on each
# other there, and slowed small systems many times over. Set before numpy loads.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np

from crafting_rules import FLOORS
from item_state import SLOTS as CAPS, capacity as item_capacity
from probability import Provenance


class SearchLimit(RuntimeError):
    """Incomplete search or unreliable numerical result. No cost is available."""


@dataclass(frozen=True)
class State:
    rarity: str
    secured: frozenset[str]
    junk_pre: int = 0
    junk_suf: int = 0
    junk: frozenset[str] = frozenset()
    crafted: frozenset[str] = frozenset()
    fractured: frozenset[str] = frozenset()
    protected: frozenset[str] = frozenset()
    desecrated: frozenset[str] = frozenset()

    # States are looked up millions of times in one search, so derived values
    # are kept on the instance. Every field is immutable.
    @cached_property
    def present(self):
        return self.secured | self.junk

    @cached_property
    def _hash(self):
        return hash((self.rarity, self.secured, self.junk, self.crafted, self.fractured,
                     self.protected, self.desecrated))

    def __hash__(self):
        return self._hash


FRESH = State("Normal", frozenset())
RESTART = "Restart (fresh base)"
FLOOR_LEVELS = sorted({0, *(floor for pair in FLOORS.values() for floor in pair)})
SIDES = (("Prefix", "Sinistral"), ("Suffix", "Dextral"))


def _price(value):
    if value is None:
        return None
    if type(value) not in (float, int) or not 0 < value <= 1e12:
        raise ValueError("Expected a finite positive price in Exalted Orbs.")
    return float(value)


def _distribution(masses):
    total = fsum(masses.values())
    if not total:
        return []
    return [(w / total, state) for state, w in masses.items()]


class Solver:
    def __init__(self, mods, base_token, item_level, wanted_ids, prices,
                 essences=None, item_class=None, essence_prices=None,
                 desecrated=None, bone_cost=None, sinistral_omen_cost=None,
                 exalt_omen_cost=None, annul_omen_cost=None,
                 coronation_omen_cost=None, erasure_omen_cost=None,
                 greater_exalt_omen_cost=None,
                 enabled_methods=None, *, provenance=Provenance.ASSUMED_UNIFORM,
                 base_name="", allowed=None, policy_mode="restart", max_mutable_junk=1):
        self.base = base_token
        self.base_name = base_name
        self.capacities = {rarity: item_capacity(base_name, rarity)
                           for rarity in ("Normal", "Rare")}
        try:
            self.capacities["Magic"] = item_capacity(base_name, "Magic")
        except ValueError:
            self.capacities["Magic"] = None
        if policy_mode not in ("restart", "recovery", "full"):
            raise ValueError("Unknown search policy.")
        if type(max_mutable_junk) is not int or not 0 <= max_mutable_junk <= 6:
            raise ValueError("Invalid recovery bound.")
        if allowed is not None and (not isinstance(allowed, (list, set, tuple)) or
                                    not all(isinstance(n, str) for n in allowed)):
            raise ValueError("Allowed materials must be names.")
        self.allowed = set(allowed) if allowed is not None else None
        self.policy_mode = policy_mode
        self.max_mutable_junk = max_mutable_junk
        self.ilvl = item_level
        self.mods = {m.mod_id: m for m in mods}
        self.wanted = frozenset(wanted_ids)
        self.provenance = Provenance(provenance)
        if self.provenance not in (Provenance.ASSUMED_UNIFORM, Provenance.USER_SUPPLIED, Provenance.EMPIRICAL):
            raise ValueError("Choose an explicit experimental weighting model.")
        if type(self.ilvl) is not int or not 1 <= self.ilvl <= 100 or not 1 <= len(self.wanted) <= 6:
            raise ValueError("Check item level and requested modifiers.")
        if not self.wanted <= self.mods.keys():
            raise ValueError("Only modifiers in this equipment pool can be modeled.")
        self.wanted_groups = {self.mods[mid].group for mid in self.wanted}
        if len(self.wanted_groups) != len(wanted_ids):
            raise ValueError("Targets cannot share a modifier group.")
        self.wanted_pre = {mid for mid in self.wanted if self._prefix(mid)}
        self.wanted_suf = self.wanted - self.wanted_pre
        if any(n > cap for n, cap in zip((len(self.wanted_pre), len(self.wanted_suf)),
                                        self.capacities["Rare"])):
            raise ValueError("Too many targets on one side.")
        # Legacy readers use these fields. Reveal mechanics have no verified
        # distribution and cannot be folded into ordinary additions.
        self.desec_wanted_pre_ids, self.desec_wanted_suf_ids = set(), set()
        self.wanted_group_members = {}
        def effect(mod):
            if not hasattr(mod, "text"):
                return None
            from item_parser import _norm
            return tuple(_norm(t) for t in mod.text)
        for mid in self.wanted:
            goal = self.mods[mid]
            if goal.level > self.ilvl:
                raise ValueError("A target exceeds the item level.")
            self.wanted_group_members[goal.group] = {
                m.mod_id for m in self.mods.values()
                if m.group == goal.group and m.affix_type == goal.affix_type
                and goal.level <= m.level <= self.ilvl
                and effect(m) == effect(goal)
            }
        self.acceptable = set().union(*self.wanted_group_members.values())
        self._methods = set(enabled_methods) if enabled_methods is not None else None
        self.prices = dict(prices)
        for family in ("Transmutation", "Augmentation"):
            if f"{family} Orb" in prices:
                self.prices.setdefault(f"Orb of {family}", prices[f"{family} Orb"])
        self.base_cost = _price(prices.get("White Base"))
        self.omens = {
            "Coronation": coronation_omen_cost, "Erasure": erasure_omen_cost,
            "Exaltation": exalt_omen_cost, "Annulment": annul_omen_cost,
            "Greater Exaltation": greater_exalt_omen_cost, "Crystallisation": None,
        }
        self.forcers = []
        if item_class and self._on("essence"):
            for e in essences or ():
                mid = e.forced_mod(item_class)
                if mid not in self.acceptable or getattr(e, "lvl", 0) > self.ilvl:
                    continue
                if self.allowed is not None and e.name not in self.allowed:
                    continue  # Filter before cheapest-equivalent-action reduction.
                price = _price((essence_prices or {}).get(e.name, prices.get(e.name)))
                if price is None:
                    continue
                # Exceptional corrupted essences have separate rules.
                if e.name in {"Essence of Hysteria", "Essence of Delirium",
                              "Essence of Horror", "Essence of Insanity",
                              "Essence of the Breach", "Essence of the Abyss"}:
                    continue
                self.forcers.append((e.name, price, mid))
        self.lock_first = None  # The one state solve_lock found worth a Fracturing Orb.
        self.leave_item = False  # Setting the item aside for a new base loses nothing on it.
        self._action_cache = {}
        self._slot_cache = {}
        self._states = {}
        self._add_cache = {}
        self._pools = {}
        self._merged = {}
        self._prep_pool()
        self.restricted = len(self.weights) > 8
        if self.restricted:
            # Same forced group, rarity transition, crafted flag and target
            # predicate. The cheaper action dominates for a threshold goal.
            cheapest = {}
            for name, price, mid in self.forcers:
                key = (self.mods[mid].group, name.startswith("Perfect "))
                if key not in cheapest or price < cheapest[key][1]:
                    cheapest[key] = (name, price, mid)
            self.forcers = list(cheapest.values())
        self.converged = False
        self.search_stats = {}
        self.search_graph = {}

    def _may_leave(self, s):
        return self.leave_item or not s.protected

    def _on(self, method):
        return self._methods is None or method in self._methods

    def _prefix(self, mid):
        return self.mods[mid].affix_type == "Prefix"

    def _prep_pool(self):
        self.weights = {}
        self.highest = {}
        for mid, mod in self.mods.items():
            if mod.affix_type not in ("Prefix", "Suffix") or not mod.group:
                raise ValueError("Unknown affix side or group.")
            if mod.level > self.ilvl or getattr(mod, "source", "base") not in ("base", "ordinary"):
                continue
            w = mod.weight_for(self.base)
            if not isfinite(w) or w < 0:
                raise ValueError("Invalid model weight.")
            if w > 0:
                self.weights[mid] = 1 if self.provenance == Provenance.ASSUMED_UNIFORM else w
                self.highest[mod.group] = max(self.highest.get(mod.group, 0), mod.level)

    def _pool(self, floor):
        if floor not in self._pools:
            self._pools[floor] = [
                # Reuse the same eligible representative across all floors.
                # This order does not change any outcome's weight.
                (i, w) for i, w in sorted(self.weights.items(),
                                           key=lambda pair: -self.mods[pair[0]].level)
                if self.mods[i].level >= min(floor, self.highest[self.mods[i].group])
            ]
        return self._pools[floor]

    def _classes(self):
        """What an unwanted group can change later: its side and the weight it blocks at each floor."""
        rows = defaultdict(lambda: defaultdict(float))
        for floor in FLOOR_LEVELS:
            for mid, w in self._pool(floor):
                rows[self.mods[mid].group][floor, self._prefix(mid)] += w
        return {group: tuple(sorted(row.items())) for group, row in rows.items()}

    def _rolls(self, floor):
        """(group, prefix?, representative, signature, weight) for every distinct result at one floor.

        Ordinary tiers in one group and side with the same goal predicate have
        identical blockers, occupancy and removal behavior. In a bounded
        recovery search, unwanted groups that block the same weight at every
        floor are interchangeable too: swapping one for another changes no
        later cost or chance. Each roll keeps a real identity, so blocked
        groups and occupied slots stay exact.
        """
        if floor not in self._merged:
            merge = self.restricted and self.policy_mode != "restart"
            classes = self._classes() if merge else {}
            rows = {}
            for mid, w in self._pool(floor):
                group, side, wanted = self.mods[mid].group, self._prefix(mid), mid in self.acceptable
                key = (group, side, wanted) if merge or (self.restricted and wanted) else mid
                if key in rows:
                    rows[key][-1] += w
                else:
                    signature = (side, classes[group]) if merge and group not in self.wanted_groups else key
                    rows[key] = [group, side, mid, signature, w]
            self._merged[floor] = list(rows.values())
        return self._merged[floor]

    def _slots(self, s):
        """Open and secured slots per side. Raises when the state is impossible."""
        if s not in self._slot_cache:
            self._slot_cache[s] = self._count_slots(s)
        return self._slot_cache[s]

    def _count_slots(self, s):
        if s.rarity not in CAPS or not s.present <= self.mods.keys():
            raise ValueError("Unknown rarity or modifier.")
        if (s.secured & s.junk or len(s.crafted) > 1 or len(s.desecrated) > 1 or
                s.desecrated & (s.crafted | s.fractured) or
                not (s.fractured | s.crafted | s.protected | s.desecrated) <= s.present):
            raise ValueError("Inconsistent affix state.")
        jp = sum(map(self._prefix, s.junk))
        if (s.junk_pre, s.junk_suf) != (jp, len(s.junk) - jp):
            raise ValueError("Exact modifier identities required for occupied slots.")
        if len({self.mods[i].group for i in s.present}) != len(s.present):
            raise ValueError("Duplicate modifier group.")
        if any(self.mods[i].level > self.ilvl for i in s.present):
            raise ValueError("Modifier exceeds item level.")
        sec_pre = sum(map(self._prefix, s.secured))
        sec_suf = len(s.secured) - sec_pre
        limits = self.capacities[s.rarity]
        if limits is None:
            raise ValueError("This base has unverified Magic affix limits.")
        mp, ms = limits
        op, os = mp - sec_pre - s.junk_pre, ms - sec_suf - s.junk_suf
        if op < 0 or os < 0:
            raise ValueError("Affix count exceeds rarity limits.")
        return op, os, sec_pre, sec_suf

    def is_goal(self, s):
        self._slots(s)
        return all(members & s.present for members in self.wanted_group_members.values())

    def _add(self, s, mid):
        secured, junk, jp, js = s.secured, s.junk, s.junk_pre, s.junk_suf
        if mid in self.acceptable:
            secured |= {mid}
        else:
            pre = self._prefix(mid)
            junk, jp, js = junk | {mid}, jp + pre, js + (not pre)
        return self._shared(State(s.rarity, secured, jp, js, junk, s.crafted,
                                  s.fractured, s.protected, s.desecrated))

    def _shared(self, s):
        """One instance per state, so later lookups match by identity."""
        return self._states.setdefault(s, s)

    def _add_outcomes(self, s, open_pre, open_suf, min_level=0, limit=None):
        op, os, _, _ = self._slots(s)
        if min_level > self.ilvl:
            return []
        pre, suf = min(op, open_pre) > 0, min(os, open_suf) > 0
        full = limit is not None and self._mutable_junk(s) >= limit
        key = s, pre, suf, min_level, full
        if key in self._add_cache:
            return self._add_cache[key]
        blocked = {self.mods[i].group for i in s.present}
        # Only occupied groups block a roll. A losing tier in an unoccupied
        # target group both contributes weight and blocks that group on a miss.
        masses = defaultdict(float)
        representatives = {}
        for group, is_prefix, mid, signature, w in self._rolls(min_level):
            if group not in blocked and (pre if is_prefix else suf):
                masses[representatives.setdefault(signature, mid)] += w
        if full and not masses.keys() <= self.acceptable:
            masses = {}  # A miss would break the junk limit, so the action is not allowed.
        self._add_cache[key] = _distribution({self._add(s, mid): w for mid, w in masses.items()})
        return self._add_cache[key]

    def _annul_outcomes(self, s, sec_pre=None, sec_suf=None, side=None):
        self._slots(s)
        candidates = sorted(i for i in s.present - s.fractured
                            if not side or self.mods[i].affix_type == side)
        if s.protected.intersection(candidates):
            return []  # Never condition the roll on the user's preferred result.
        outcomes = []
        for i in candidates:
            junk = s.junk - {i}
            jp = sum(map(self._prefix, junk))
            ns = self._shared(State(s.rarity, s.secured - {i}, jp, len(junk) - jp, junk,
                                    s.crafted - {i}, s.fractured, s.protected, s.desecrated - {i}))
            outcomes.append((1 / len(candidates), ns))
        return outcomes

    @staticmethod
    def _mutable_junk(s):
        return len(s.junk - s.protected - s.fractured)

    def _compose(self, initial, n, floor=0, limit=None):
        """Outcomes of n random additions, or none when one would exceed the junk limit."""
        outcomes = initial
        if limit is not None:  # Check the likeliest rejection first.
            outcomes = sorted(outcomes, key=lambda pair: -self._mutable_junk(pair[1]))
        for _ in range(n):
            masses = defaultdict(float)
            for p, state in outcomes:
                op, os, _, _ = self._slots(state)
                adds = self._add_outcomes(state, op, os, floor, limit)
                if not adds:
                    return []
                for q, ns in adds:
                    masses[ns] += p * q
            outcomes = [(p, s) for s, p in masses.items()]
        return outcomes

    def _essence_actions(self, s):
        if s.crafted:
            return
        blocked = {self.mods[i].group for i in s.present}
        for name, cost, mid in self.forcers:
            if self.mods[mid].group in blocked:
                continue
            if name.startswith("Perfect "):
                if s.rarity == "Rare":
                    yield from self._perfect_actions(s, name, cost, mid)
                continue
            if s.rarity == "Magic":
                initial = [(1., replace(s, rarity="Rare"))]
            else:
                continue
            outcomes = []
            for p, ns in initial:
                if self._slots(ns)[0 if self._prefix(mid) else 1] <= 0:
                    # A forced affix may not land on a full opposite side.
                    # Without a verified conditional removal rule, abstain.
                    break
                outcomes.append((p, replace(self._add(ns, mid), crafted=frozenset({mid}))))
            else:
                if outcomes:
                    yield f"Essence: {name}", cost, outcomes

    def _perfect_actions(self, s, name, cost, mid):
        """Remove one line and add the forced one. A full side gives up one of its own lines."""
        own = "Prefix" if self._prefix(mid) else "Suffix"
        full = self._slots(s)[0 if own == "Prefix" else 1] <= 0
        sides = {self.mods[i].affix_type for i in s.present - s.fractured}
        for side, extra, price in self._steering("Crystallisation"):
            if side and (full or sides != {"Prefix", "Suffix"}):
                continue  # The removal side is already settled without the Omen.
            removed = self._annul_outcomes(s, side=own if full else side)
            if removed:
                yield f"Essence: {name}{extra}", cost + price, [
                    (p, replace(self._add(ns, mid), crafted=frozenset({mid}))) for p, ns in removed]

    def _fracture_outcomes(self, s):
        """Lock one eligible line, each equally likely. A wrong lock is permanent."""
        eligible = sorted(s.present - s.desecrated)
        if s.rarity != "Rare" or s.fractured or len(eligible) < 4 or not s.secured.intersection(eligible):
            return []
        return [(1 / len(eligible), self._shared(replace(s, fractured=frozenset({i})))) for i in eligible]

    def _finishers(self, s):
        # On a single-target Magic miss an essence may guarantee completion.
        # Its forced group must still be free (lower tiers block it).
        if self.forcers and len(self.wanted) == 1 and s.rarity == "Magic":
            return list(self._essence_actions(s))
        return []

    def _variants(self, family):
        orb = (f"Orb of {family}" if family in ("Augmentation", "Transmutation")
               else f"{family} Orb")
        variants = [(orb, 0)]
        if self._on("tiered"):
            variants.extend((f"{tier} {orb}", floor)
                            for tier, floor in zip(("Greater", "Perfect"), FLOORS[family]))
        for label, floor in variants:
            cost = _price(self.prices.get(label))
            if cost and floor <= self.ilvl:
                yield label, cost, floor

    def _steering(self, family):
        yield None, "", 0
        if not family or not self._on("omens"):
            return
        for side, direction in SIDES:
            name = f"Omen of {direction} {family}"
            cost = _price(self.prices.get(name, self.omens[family]))
            if cost:
                yield side, " + " + name, cost

    def _compute_actions(self, s, limit=None):
        if s != FRESH and self.base_cost and self._may_leave(s):
            yield RESTART, self.base_cost, [(1., FRESH)]
        yield from self._essence_actions(s)
        if s.rarity == "Normal":
            families = [("Transmutation", "Magic", None)] if self.capacities["Magic"] else []
            cost = _price(self.prices.get("Orb of Alchemy"))
            if (cost and not self.restricted and self.capacities["Rare"] == CAPS["Rare"]):
                yield "Orb of Alchemy", cost, self._compose([(1., replace(s, rarity="Rare"))], 4)
        elif s.rarity == "Magic":
            families = [("Augmentation", "Magic", None), ("Regal", "Rare", "Coronation")]
        else:
            families = [("Exalted", "Rare", "Exaltation")]
        for family, rarity, steering in families:
            upgraded = replace(s, rarity=rarity)
            op, os, _, _ = self._slots(upgraded)
            if not (op or os):
                continue
            for label, cost, floor in self._variants(family):
                for side, extra, price in self._steering(steering):
                    if side and not (op and os):
                        continue  # Only one side available without an omen.
                    outs = self._add_outcomes(upgraded, op if side != "Suffix" else 0,
                                              os if side != "Prefix" else 0, floor, limit)
                    yield label + extra, cost + price, outs
                if (family == "Exalted" and not self.restricted and op + os >= 2
                        and self._on("omens")):
                    extra = "Omen of Greater Exaltation"
                    price = _price(self.prices.get(extra, self.omens["Greater Exaltation"]))
                    if price:
                        yield f"{label} + {extra}", cost + price, self._compose([(1., s)], 2, floor)
        if s.present:
            removable = s.present - s.fractured
            steer = len({self._prefix(i) for i in removable}) == 2
            cost = _price(self.prices.get("Orb of Annulment"))
            if cost:
                for side, extra, price in self._steering("Annulment" if steer else None):
                    yield "Orb of Annulment" + extra, cost + price, self._annul_outcomes(s, side=side)
            if s == self.lock_first:
                yield "Fracturing Orb", _price(self.prices["Fracturing Orb"]), self._fracture_outcomes(s)
            if s.rarity == "Rare":
                for label, cost, floor in self._variants("Chaos"):
                    for side, extra, price in self._steering("Erasure" if steer else None):
                        removed = self._annul_outcomes(s, side=side)
                        yield label + extra, cost + price, self._compose(removed, 1, floor, limit)

    def actions(self, s, limit=None):
        """Legal actions. With a junk limit, skip additions that could exceed it."""
        key = s, limit
        if key not in self._action_cache:
            self._slots(s)
            def permitted(label):
                if self.allowed is None:
                    return True
                materials = label.removeprefix("Essence: ").split(" + ")
                if label == RESTART:
                    materials = ["White Base"]
                return all(m in self.allowed for m in materials)
            self._action_cache[key] = [a for a in self._compute_actions(s, limit) if a[2] and permitted(a[0])]
        return self._action_cache[key]

    def _recovery_options(self, state):
        """A bounded, legal policy class, with exact group identities retained.

        At most one (by default) mutable missed affix may be kept. An imported
        item already above the bound can use removals or replacements that do
        not increase that count. Every outcome must fit: no conditioning on a
        lucky result, and no invented restart when a price is missing.
        """
        junk = self._mutable_junk
        limit = max(self.max_mutable_junk, junk(state))
        return [a for a in self.actions(state, limit)
                if all(junk(ns) <= limit for _, ns in a[2])]

    def solve(self, start: State, max_iter=200, tol=1e-10, time_budget=5.0,
              *, max_states=512, max_transitions=60000, cancelled=None, progress=None, fresh_cost=None):
        """Return model costs and a stationary policy, or raise SearchLimit.

        Infinity means no policy in this search can reach the goal almost
        surely. Search and numerical failures are deliberately distinct.
        A known ``fresh_cost`` stands in for everything after a restart, so
        those states are not searched again.
        """
        self.converged = False
        self.search_stats = {"policy_mode": self.policy_mode, "states": 0, "transitions": 0}
        if not isfinite(time_budget) or not 0 < tol < 1:
            raise ValueError("Invalid search bounds.")
        deadline = monotonic() + min(time_budget, 20)
        max_states = min(max_states, 2500)
        max_transitions = min(max_transitions, 600000)

        def check():
            if cancelled and cancelled():
                raise SearchLimit("Search cancelled.")
            if monotonic() >= deadline:
                raise SearchLimit("Search exceeded time budget.")

        graph, goals, aliases = {}, set(), {}
        queue = deque([start])
        seen = {start}
        transitions = 0
        misses = {}
        while queue:
            check()
            s = queue.popleft()
            if progress:
                progress("states", len(graph))
            if self.is_goal(s):
                goals.add(s)
                continue
            if len(graph) >= max_states:
                raise SearchLimit("State limit reached.")
            graph[s] = []
            if self.restricted and self.policy_mode == "restart" and s.junk:
                # Retain the deterministic finish if one is actually legal.
                options = ([(RESTART, self.base_cost, [(1., FRESH)])]
                           if self.base_cost and self._may_leave(s) else [])
                options.extend(self._finishers(s))
                if self.allowed is not None:
                    labels = {a[0] for a in self.actions(s)}
                    options = [a for a in options if a[0] in labels]
            elif self.restricted and self.policy_mode == "recovery":
                options = self._recovery_options(s)
            else:
                options = self.actions(s)
            for label, cost, outs in options:
                check()
                if label == RESTART and fresh_cost is not None:
                    goals.add(RESTART)
                    graph[s].append((label, cost + fresh_cost, [(1., RESTART)]))
                    continue
                transitions += len(outs)
                self.search_stats.update(states=len(graph), transitions=transitions)
                if transitions > max_transitions:
                    raise SearchLimit("Transition limit reached.")
                if (not isfinite(cost) or cost <= 0 or
                        not isclose(fsum(p for p, _ in outs), 1., rel_tol=1e-12) or
                        any(not isfinite(p) or p <= 0 for p, _ in outs)):
                    raise ValueError("Invalid cost or transition distribution.")
                masses = defaultdict(float)
                for p, ns in outs:
                    if self.restricted and self.policy_mode == "restart" and ns in aliases:
                        ns = aliases[ns]
                    elif (self.restricted and self.policy_mode == "restart" and ns.junk
                          and not ns.protected and not self.is_goal(ns)):
                        # Same restart cost and same available guaranteed finishes.
                        signature = tuple(a[0] for a in self._finishers(ns))
                        aliases[ns] = misses.setdefault(signature, ns)
                        ns = aliases[ns]
                    masses[ns] += p
                    if ns not in seen:
                        queue.append(ns)
                        seen.add(ns)
                graph[s].append((label, cost, [(p, ns) for ns, p in masses.items()]))
        self.search_graph = graph
        self.search_stats.update(states=len(graph), transitions=transitions,
                                 goals=len(goals))
        values, policy = _policy_iteration(graph, goals, max_iter, tol, check, progress)
        for alias, representative in aliases.items():
            values[alias] = values[representative]
            if representative in policy:
                policy[alias] = policy[representative]
        self.converged = True
        return values, policy


    def solve_lock(self, start, below, time_budget, known, plans, **bounds):
        """Values and policy when a Fracturing Orb is used on ``start`` now, if that costs less than ``below``.

        An item can be locked once, so each possible lock is its own smaller
        search. Locking later is not searched. When time runs out on a wrong lock,
        its cost is that of starting over, which is a real way to go on. ``known``
        and ``plans`` are the answer without a lock. Returns
        None when a lock does not pay or could leave no way to finish.
        """
        price = _price(self.prices.get("Fracturing Orb"))
        outcomes = self._fracture_outcomes(start)
        # With every line protected nothing can remove one, so a lock adds nothing.
        if not price or not outcomes or price >= below or start.present <= start.protected:
            return None
        deadline = monotonic() + time_budget
        values, policy, total = dict(known), dict(plans), price
        fresh = known.get(FRESH, inf)
        fresh = fresh if isfinite(fresh) else None
        for p, locked in sorted(outcomes, key=lambda pair: not pair[1].fractured <= pair[1].secured):
            try:
                found, plan = self.solve(locked, time_budget=max(0, deadline - monotonic()),
                                         fresh_cost=fresh, **bounds)
            except SearchLimit:
                if locked.fractured <= locked.secured or fresh is None or not self.base_cost:
                    return None
                found, plan = {locked: self.base_cost + fresh}, {locked: RESTART}
            total += p * found.get(locked, inf)
            if total >= below:
                return None
            found.pop(RESTART, None)
            values.update(found)
            policy.update(plan)
        self.lock_first = start
        self._action_cache.pop((start, None), None)
        values[start], policy[start] = total, "Fracturing Orb"
        return values, policy


def _proper_policy(graph, goals, check):
    """Greatest set admitting a policy that reaches the goal almost surely.

    Grow an attractor via actions with a positive chance of progress and no
    chance of leaving the candidate region. Shrink that region to the attractor
    until stable. Every chosen action then has a path down to an absorbing goal,
    so the initial policy cannot contain a closed non-goal class.
    """
    region = set(graph) | goals
    while True:
        check()
        reverse = defaultdict(list)
        for s, actions in graph.items():
            if s in region:
                for a in actions:
                    if all(ns in region for _, ns in a[2]):
                        for _, ns in a[2]:
                            reverse[ns].append((s, a))
        reached = set(goals)
        policy = {}
        fringe = deque(s for s in reverse if s in goals)
        while fringe:
            for s, action in reverse[fringe.popleft()]:
                if s not in reached:
                    reached.add(s)
                    policy[s] = action
                    fringe.append(s)
        if reached == region:
            return policy
        region = reached


def _policy_iteration(graph, goals, max_iter, tol, check, progress):
    policy = _proper_policy(graph, goals, check)
    values = {s: inf for s in graph}
    values.update(dict.fromkeys(goals, 0.))
    if not policy:
        return values, {}
    states = [s for s in graph if s in policy]
    idx = {s: i for i, s in enumerate(states)}
    n = len(states)
    allowed = {s: [a for a in graph[s]
                   if all(ns in idx or ns in goals for _, ns in a[2])]
               for s in states}
    # One row per action and one entry per outcome, to price every action at once.
    order = {**idx, **{s: n + i for i, s in enumerate(goals)}}
    rows = [(i, a) for i, s in enumerate(states) for a in allowed[s]]
    owner = np.array([i for i, _ in rows])
    costs = np.array([a[1] for _, a in rows])
    entries = [(r, order[ns], p) for r, (_, a) in enumerate(rows) for p, ns in a[2]]
    entry_row, entry_to, entry_p = (np.array(column) for column in zip(*entries))
    known = np.zeros(len(order))
    for iteration in range(min(max_iter, 200)):
        check()
        if progress:
            progress("iterations", iteration + 1)
        A = np.zeros((n, n))
        b = np.zeros((n, 2))
        for i, s in enumerate(states):
            _, cost, outs = policy[s]
            # Sum escape mass directly. Computing 1 - P(self) loses precision
            # on a rare hit, even when the small escape mass is representable.
            A[i, i] = fsum(p for p, ns in outs if ns != s)
            b[i] = (cost, 1.)
            for p, ns in outs:
                if ns != s and ns in idx:
                    A[i, idx[ns]] -= p
        try:
            solution = np.linalg.solve(A, b)
        except np.linalg.LinAlgError as exc:
            raise SearchLimit("Singular policy evaluation.") from exc
        check()
        for s, (value, steps) in zip(states, solution):
            # Expected hitting time bounds the infinity norm of the inverse
            # transient matrix. Reject severe round-off amplification.
            if not (isfinite(value) and 0 < value and 0 < steps < 1e10):
                raise SearchLimit("Numerically unstable policy.")
            values[s] = float(value)
            known[idx[s]] = value
        estimates = costs + np.bincount(entry_row, entry_p * known[entry_to], len(rows))
        # The exact sums below decide. This only skips states with nothing better.
        better = set(owner[estimates < known[owner] * (1 - tol / 2)].tolist())
        stable = True
        for i, s in enumerate(states):
            _, cost, outs = policy[s]
            residual = fsum([cost] + [p * (values[ns] - values[s]) for p, ns in outs])
            if abs(residual) > max(1e-7 * cost, 1e-13 * values[s]):
                raise SearchLimit("Policy residual exceeds tolerance.")
            if i not in better:
                continue
            best = values[s]
            for action in allowed[s]:
                _, cost, outs = action
                q = cost + fsum(p * values[ns] for p, ns in outs)
                # Preserve the incumbent on ties. Strict improvement of a
                # positive-cost proper policy cannot create a closed cycle.
                if q < best * (1 - tol):
                    best = q
                    policy[s] = action
                    stable = False
        if stable:
            return values, {s: action[0] for s, action in policy.items()}
    raise SearchLimit("Policy iteration did not converge.")


def _load_prices():
    """Compatibility hook for the legacy CLI. No fallback prices."""
    from prices import load_prices
    meta = load_prices() or {}
    return meta.get("prices", {}), meta.get("league", "unavailable")
