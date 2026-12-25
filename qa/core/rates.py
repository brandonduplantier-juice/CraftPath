"""Deterministic rates in Exalted units. No trades or network requests."""
from urllib.error import HTTPError
from unittest.mock import patch

from prices import Market, quotes, refresh

EX, DIV, CHAOS = "Exalted Orb", "Divine Orb", "Chaos Orb"
ORB, MARK, OMEN = "Orb of Transmutation", "Crimson Iron", "Omen of Sinistral Exaltation"
LEAGUE = "Conquerors of Wraeclast"
DATA = dict(league=LEAGUE, core=dict(primary="divine", rates={"exalted": 100, "chaos": 10},
            items=[dict(id="divine", name=DIV), dict(id="exalted", name=EX), dict(id="chaos", name=CHAOS)]),
            items=[dict(id="trans", name=ORB)], lines=[dict(id="trans", primaryValue=.05)])


def run(check, app, basic):
    c = app.test_client()

    def test(case, expected, actual, **kw):
        check("price", case, expected, actual, **kw)

    now = [1800000000]
    feed = [DATA]
    def fetch(kind, league):
        assert kind == "Currency" and league == LEAGUE
        if isinstance(feed[0], Exception):
            raise feed[0]
        return feed[0]

    market = Market(fetch, lambda: now[0])
    snap = market.read(True)
    for unit, value, kind in [(EX, 5, "observed"), (DIV, .05, "derived"), (CHAOS, .5, "derived")]:
        q = quotes([ORB, unit], unit=unit, snapshot=snap)
        test(unit, [value, kind, LEAGUE, snap["retrieved_at"], 1],
             [q[ORB]["value"], q[ORB]["provenance"], q[ORB]["league"], q[ORB]["retrieved_at"], q[unit]["value"]])
    q = quotes([ORB], {ORB: 1}, DIV, snap)[ORB]
    test("mixed", [.01, "manual", "manual", snap["source"]], [q["value"], q["provenance"],
         q["rate_sources"][ORB], q["rate_sources"][DIV]])
    try:
        with patch("prices.market", market):
            refresh("Different")
        rejected = False
    except ValueError:
        rejected = True
    test("wrong-request-league", True, rejected)
    for dt in (899, 900, 901):
        now[0] = 1800000000+dt
        s = market.read()
        test(f"age-{dt}", [dt >= 900, .05 if dt < 900 else None, .1],
             [s["stale"], quotes([ORB], unit=DIV, snapshot=s)[ORB]["value"],
              quotes([ORB], {DIV: 100, ORB: 10}, DIV, s)[ORB]["value"]])
    feed[0] = TimeoutError()
    s = market.read(True)
    test("expired-timeout", [True, True, {EX: 1}], [s["stale"], bool(s["error"]), s["prices"]])
    for case, payload in [("429", HTTPError("fixture", 429, "limited", {"Retry-After": "700"}, None)),
                          ("timeout", TimeoutError()), ("bad-json", ValueError("bad")),
                          ("bad-schema", {"core": []}), ("wrong-feed-league", dict(DATA, league="Different")),
                          ("no-conversion", dict(DATA, core=dict(DATA["core"], rates={}))),
                          ("bad-line", dict(DATA, lines=[{}, None]))]:
        feed[0] = payload
        s = Market(fetch, lambda: now[0]).read(True)
        test(case, [True, {EX: 1}, True], [bool(s["error"]), s["prices"], s["retry_after"] >= (700 if case=="429" else 300)],
             evidence=dict(league=s["league"], error=s["error"]))
    feed[0] = dict(DATA, lines=[{"id": "trans", "primaryValue": -1}])
    partial = Market(fetch).read(True)
    test("partial", [100, None], [partial["prices"].get(DIV), partial["prices"].get(ORB)])
    for value in (0, -1, float("nan"), float("inf"), 1e-11, 1e-10, 1e12, 1e13, True):
        response = c.post("/api/plan", json=dict(basic, overrides={DIV: value}))
        test("override-"+str(value), 200 if value in (1e-10, 1e12) else 400, response.status_code)
    test("fixed-unit", 400, c.post("/api/plan", json=dict(basic, overrides={EX: 3})).status_code)
    for case, rates, expected in [("missing", {}, None), ("partial-bundle", {DIV: 10}, None),
                                  ("complete-bundle", {DIV: 10, OMEN: 2}, .3)]:
        data = c.post("/api/plan", json=dict(basic, allowed=[EX, OMEN], overrides=rates)).json
        row = next(s for s in data["steps"] if s["materials"] == [OMEN, EX])
        test(case, [expected, expected is None], [round(row["cost"], 9) if row["cost"] else row["cost"], row["conditional"]])
    # Two known inputs 0.1 and 0.2, separate from acceptance at an unknown cost.
    data = c.post("/api/plan", json=dict(basic, allowed=[EX, OMEN], overrides={DIV: 10, OMEN: 2}, budget=.3)).json
    test("decimal-bundle", True, any(s["materials"] == [OMEN, EX] for s in data["steps"]), evidence=data["blocked"])
    for route, currency, threshold in [("buy", None, 3), ("keep", None, 0), ("scratch", ORB, 3),
                                       ("partial", EX, 3), ("modify", EX, 1), ("forge", MARK, 1)]:
        for variant, budget, spent, cap in [("zero", 0, 0, 1), ("exact", threshold, 0, 1),
                ("short", max(0, threshold-.01), 0, 1), ("spent", 100, 100, 1),
                ("cap", 100, 0, .99), ("room", 100, 1, 1)]:
            params = dict(basic, allowed=[currency] if currency else [], unit=EX, risk=True,
                          finished_price=3, base_price=2, partial_price=2, partial_text=basic["text"],
                          budget=budget, spent=spent, max_attempt=cap, overrides={ORB: 1, MARK: 1})
            if route == "forge":  # A mark is only offered where the same side can still meet a goal.
                params["goals"] = [dict(id="Dexterity1", status="required")]
            response = c.post("/api/plan", json=params)
            data = response.json
            row = next(s for s in data["strategies"] if s["id"] == route)
            expected = route == "keep" or (budget-spent >= threshold and (currency is None or cap >= 1))
            if currency:
                strategy = route if route != "forge" else "modify"
                available = any(s["strategy"] == strategy and s["currency"] == currency and s["cost"] == 1 for s in data["steps"])
                if route == "forge":
                    available &= row["status"] == "Irreversible" and row["cost"] == 1
                elif available:
                    available &= row["entry_with_step"] == threshold and row["cost"] == (1 if route == "modify" else 2)
            elif route == "buy":
                available = row["status"] == "Within budget" and row["cost"] == 3
            else:
                available = row["status"] == "No risk" and row["cost"] == 0
            check("budget", route+"-"+variant, [expected, budget-spent], [available, data["remaining"]],
                  evidence=dict(ask_or_cost=row["cost"], commitment=row.get("entry_with_step"), status=row["status"]))
    for case, budget, spent, ask, ok in [("exact", .3, .1, .1, True), ("short", .29999, .1, .1, False),
                                         ("exact-unspent", .3, 0, .2, True)]:
        data = c.post("/api/plan", json=dict(basic, unit=DIV, allowed=[ORB], budget=budget, spent=spent,
                      base_price=ask, overrides={DIV: 10, ORB: 1})).json
        check("budget", "decimal-"+case, ok, any(s["strategy"] == "scratch" for s in data["steps"]),
              evidence=dict(remaining=data["remaining"], ask=ask, cost=.1, blocked=data["blocked"]))
