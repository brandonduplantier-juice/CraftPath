"""Legacy experimental fresh-item session. All random roll weights are assumed uniform."""
from __future__ import annotations
from solver import Solver, FRESH


class Session:
    def __init__(self, mods, base_token, item_level, wanted_ids, prices,
                 budget=None, essences=None, item_class=None, essence_prices=None):
        self.solver = Solver(mods, base_token, item_level, wanted_ids, prices,
                             essences=essences, item_class=item_class,
                             essence_prices=essence_prices)
        self.by_id = {m.mod_id: m for m in mods}
        self.budget = budget
        self.E, self.policy = self.solver.solve(FRESH)
        self.state = FRESH
        self.spent = 0.0

    # ---- core API (UI-agnostic) ----------------------------------------
    def next_step(self) -> dict:
        sv, s = self.solver, self.state
        if sv.is_goal(s):
            return {"status": "done",
                    "msg": "Target met. Review the rolled values before continuing.",
                    "spent": round(self.spent, 2)}
        exp_remaining = self.E.get(s, float("inf"))
        if exp_remaining == float("inf"):
            return {"status": "bricked",
                    "msg": "No path to target from the current state under the "
                           "modeled methods. Review missing prices or alternative strategies.",
                    "spent": round(self.spent, 2)}
        if self.budget is not None and self.spent + exp_remaining > self.budget:
            return {"status": "over_budget",
                    "msg": (f"Expected remaining cost {exp_remaining:.1f} ex pushes "
                            f"total past your {self.budget} ex budget. Consider "
                            f"buying the finished item instead."),
                    "spent": round(self.spent, 2),
                    "expected_remaining": round(exp_remaining, 1)}

        action = self.policy.get(s)
        outs = next(o for n, c, o in sv.actions(s) if n == action)
        cost = next(c for n, c, o in sv.actions(s) if n == action)
        # describe the useful (goal-advancing) outcomes
        useful = []
        for p, ns in outs:
            new = ns.secured - s.secured
            for mid in new:
                target = next(i for i in sv.wanted if sv.mods[i].group == sv.mods[mid].group)
                text = self.by_id[target].text
                useful.append({"mod": target, "text": text[0] if text else "",
                               "or_better": True, "p": round(p, 4)})
        p_useful = sum(p for p, ns in outs if ns.secured - s.secured)
        return {
            "status": "step",
            "probability_source": sv.provenance.value,
            "restricted_policy": sv.restricted,
            "action": action,
            "cost_each": round(cost, 4),
            "p_useful": round(p_useful, 4),
            "expected_attempts": None,
            "useful_outcomes": useful,
            "expected_remaining_cost": round(exp_remaining, 2),
            "within_budget": (self.budget is None or
                              self.spent + exp_remaining <= self.budget),
            "state": {"rarity": s.rarity, "secured": sorted(s.secured),
                      "junk": [s.junk_pre, s.junk_suf]},
        }

    def apply_outcome(self, *, secured_add=None, secured_remove=None,
                      junk_pre_delta=0, junk_suf_delta=0,
                      new_rarity=None, paid=None, result=None):
        """Only advance through a modeled outcome. A full State disambiguates misses."""
        s = self.state
        action = self.policy.get(s)
        if action is None:
            raise ValueError("No current step.")
        _, cost, outcomes = next(a for a in self.solver.actions(s) if a[0] == action)
        if result is None:
            sec = set(s.secured)
            for delta, update in ((secured_add, sec.update), (secured_remove, sec.difference_update)):
                if delta:
                    update([delta] if isinstance(delta, str) else delta)
            matches = [ns for _, ns in outcomes if ns.rarity == (new_rarity or s.rarity)
                       and ns.secured == sec and ns.junk_pre == s.junk_pre + junk_pre_delta
                       and ns.junk_suf == s.junk_suf + junk_suf_delta]
            if len(matches) != 1:
                raise ValueError("Supply an exact modeled result State.")
            result = matches[0]
        if not any(ns == result for _, ns in outcomes):
            raise ValueError("Result does not match this operation.")
        if paid is not None and not 0 <= paid <= 1e12:
            raise ValueError("Invalid expenditure.")
        self.spent += cost if paid is None else paid
        self.state = result


if __name__ == "__main__":
    from app import _load_mod_pool
    mods, _ = _load_mod_pool("bow")
    print("Example only. Synthetic costs and uniform roll weights.")
    session = Session(mods, "bow", 82, [mods[0].mod_id],
                      {"Orb of Transmutation": 1, "White Base": 1})
    print(session.next_step())
