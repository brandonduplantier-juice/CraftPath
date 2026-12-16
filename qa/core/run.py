"""Run from repo root. Only fixtures and in-process public WSGI clients."""
import argparse
import json
import math
import statistics
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from qa.provenance import output_file, record
from wsgi import app
from examples import BOW, QUIVER, PARTIAL, PRESETS
from . import model, mutations, rates

RARE = "Rarity: Rare\nQA\nSerrated Quiver\n--------\nItem Level: 64\n--------\n5% increased Attack Speed"
BASIC = dict(text=RARE, goals=[dict(id="DamageWithBows1", status="required")])
DEMON = dict(text=QUIVER, goals=PRESETS["quiver"], alternative="Primed Quiver",
             partial_text=PARTIAL, budget=100)
BOW_PLAN = dict(text=BOW, goals=PRESETS["bow"], budget=100)
LAB = dict(experimental=True, base="quiver", item_level=82, suffixes=["IncreasedAttackSpeed4"],
           prices={"Orb of Transmutation": 1, "White Base": 2}, budget=7)
DIFFICULT = dict(LAB, prefixes=["AddedColdDamage7", "ProjectileSpeed5"],
                 prices={**LAB["prices"], "Orb of Augmentation": 1, "Regal Orb": 2,
                         "Exalted Orb": 1, "Chaos Orb": .2, "Orb of Annulment": .2})


def api(check):
    c = app.test_client()
    marker = "QA_DUMMY_712"
    for path, body, status, fields in [
        ("config", None, 200, "edition market_live market_available"),
        ("workspace", None, 200, "patch revision bases currencies methods presets examples"),
        ("mods/quiver", None, 200, "base weights_source prefixes suffixes tier_floor"), ("prices", None, 200, "unit prices stale"),
        ("market", None, 200, "league quotes stale retrieved_at"),
        ("data-summary", None, 403, "error"), ("set-session", {"poesessid": marker}, 403, "error"),
        ("price-check/bow", {}, 503, "error"), ("profit-scan/quiver", None, 503, "error"),
        ("profit-putrefaction/bow", None, 503, "error"),
        ("build-guides", None, 200, "status executable recipes current_templates"),
        ("parse-item", {"text": QUIVER}, 200, "matched safe warnings open_suffixes"),
        ("plan", DEMON, 200, "remaining quotes steps strategies warnings blocked provenance"),
        ("solve", LAB, 200, "restricted weights_source expected_cost distribution"),
        ("solve", {}, 200, "status msg"), ("plan", {"goals": []}, 400, "error"),
        ("missing", None, 404, "error"), ("plan", None, 405, "error")]:
        url = "/api/"+path
        r = c.get(url) if body is None else c.post(url, json=body)
        data = r.get_json(silent=True)
        valid = isinstance(data, dict) and all(k in data for k in fields.split())
        valid &= "no-store" in r.headers.get("Cache-Control", "") and r.headers.get("X-Frame-Options") == "DENY"
        valid &= all(token not in r.text for token in (marker, "Traceback (", "SENTRY_DSN", "DATABASE_URL"))
        if path == "config":
            valid &= data["edition"] == "online" and not (data["market_live"] or data["market_available"])
        if path == "build-guides":
            valid &= (data["status"] == "historical" and data["executable"] is False
                      and len(data["recipes"]) == 39 and len(data["current_templates"]) == 63
                      and all(r["status"] == "historical" and r["executable"] is False
                              and r["cost_status"] == "historical_estimate" for r in data["recipes"]))
        if body is LAB:
            valid &= data["restricted"] and data["weights_source"] == "assumed_uniform"
        if status >= 400:
            valid &= bool(data.get("error"))
        check("api", path+"-"+str(status)+("-lab" if body is LAB else ""), [status, True], [r.status_code, valid], evidence=fields)
    for key, raw, code in [("syntax", "{", 400), ("shape", "[]", 400),
                           ("at-limit", json.dumps(BASIC).ljust(65536), 200),
                           ("over-limit", json.dumps(BASIC).ljust(65537), 413)]:
        r = c.post("/api/plan", data=raw, content_type="application/json")
        check("api", key, [code, True], [r.status_code, r.is_json and (code == 200 or bool(r.json.get("error")))])
    for key, body in [("budget", dict(BASIC, budget=-1)), ("spent", dict(BASIC, spent=True)),
                      ("cap", dict(BASIC, max_attempt=math.inf)), ("goal-shape", dict(BASIC, goals=["x"])),
                      ("over", dict(BASIC, budget=1e10+1)), ("nan", dict(BASIC, budget=math.nan)),
                      ("partial-base", dict(BASIC, partial_text=BOW)),
                      ("wrong-level", dict(base_name="Warmonger Bow", item_level=True))]:
        r = c.post("/api/plan", json=body)
        check("api", key, [400, True], [r.status_code, bool(r.json.get("error"))])
    # Pinned upstream quiver contains 97 eligible rows, one qualifying top attack-speed tier.
    result = c.post("/api/solve", json=LAB).json
    distribution = result["distribution"]
    check("api", "geometric", [289, 199, 667, round(1/97, 10), round(1-(96/97)**3, 10)],
          [round(result["expected_cost"], 8), distribution["median"], distribution["p90"],
           round(distribution["per_attempt"], 10), round(distribution["within_budget"], 10)])
    for key, body in [("demon", DEMON), ("bow", BOW_PLAN)]:
        r = c.post("/api/plan", json=body).json
        steps = [s for s in r["steps"] if s["strategy"] == "modify"]
        check("api", key, True, r["remaining"] == 100 and r["unit"] == "Divine Orb"
              and r["provenance"] == "eligibility_only" and all(s["probability"] is None for s in steps)
              and (not steps if key == "demon" else "Required goals met" in r["summary"]),
              evidence=dict(summary=r["summary"], warnings=r["warnings"], blocked=r["blocked"],
                            strategies=r["strategies"], modify=[s["currency"] for s in steps]))


def imports(check):
    c = app.test_client()
    advanced = RARE.replace("5%", '{ Suffix Modifier "of Skill" }\n5(5–7)%')
    named = RARE.replace("\nQA\n", "\nWarmonger Bow\n")
    for case, text, n, safe in [
        ("lf", QUIVER, 6, True), ("crlf", QUIVER.replace("\n", "\r\n"), 6, True),
        ("unicode", BOW.replace("-", "–").replace("––––––––", "--------"), 4, True),
        ("advanced", advanced, 1, True),
        ("hybrid", BOW.split("Adds 25")[0]+'{ Prefix Modifier }\n17% increased Physical Damage\n+18 to Accuracy Rating', 1, True),
        ("blank", "   ", 0, False), ("truncated", "Rarity: Rare\nSerrated Quiver", 0, False),
        ("duplicate", RARE+"\n5% increased Attack Speed", 0, False), ("two", BOW+"\n"+QUIVER, 0, False),
        ("class", QUIVER.replace("Quivers", "Bows"), 0, False),
        ("unknown", BOW+"\n+50 to Invisible", 0, False), ("foreign", "Rareté : Rare\nArc inconnu", 0, False),
        ("long", RARE+"x"*12000, 0, False), ("lines", RARE+"\n"*141+"abc", 0, False),
        ("script", RARE+"\n<script>window.qa=1</script>", 0, False),
        ("orphan", RARE+'\n{ Fractured Prefix Modifier "Frosted" }', 0, False),
        ("ambiguous-base", named, 0, False),
        ("named-rare", "Item Class: Quivers\n" + named, 1, True),
        ("conflicting-class", "Item Class: Bows\n" + named, 0, False),
        ("malformed-level", RARE.replace("64", "64.9x"), 0, False),
        ("unknown-annotation", RARE.replace("5%", "{ Unknown Locked Suffix Modifier }\n5%"), 0, False),
        ("conditional", BOW+"\n20% increased Attack Speed while moving", 0, False)]:
        r = c.post("/api/parse-item", json=dict(text=text))
        data = r.json
        expected = [200, True, n] if safe else [True, True]
        actual = ([r.status_code, data.get("safe"), data.get("n_matched")] if safe else
                  [r.status_code == 400 or data.get("safe") is False, bool(data.get("warnings") or data.get("error"))])
        if case == "named-rare":
            expected.extend(["Warmonger Bow", "Serrated Quiver", "quiver"])
            actual.extend(data.get(k) for k in ("name", "base_name", "used_base"))
        proof = dict(status=r.status_code, matched=data.get("n_matched"), warnings=data.get("warnings"),
                     error=data.get("error"), level=data.get("item_level"), dps=data.get("dps"))
        if actual != expected:
            test = c.post("/api/plan", json=dict(BASIC, text=text, allowed=["Exalted Orb"]))
            proof.update(input=text, modify=[s["currency"] for s in test.json.get("steps", []) if s["strategy"] == "modify"])
        check("paste", case, expected, actual, evidence=proof)

    # Pure damage types and ranges are in the pinned PoB base records.
    pure = "Rarity: Normal\n{}\n--------\n{} Damage: {}\nAttacks per Second: {}\n--------\nItem Level: 82"
    no_phys = ["partial", None, 77.28, 0, None]
    unavailable = ["unavailable", None, None, None, None]
    for case, text, expected in [
        ("complete", BOW, ["complete", 367.08, 77.28, 0, 444.36]),
        ("missing-aps", BOW.replace("1.38", "?"), unavailable),
        ("inverted", BOW.replace("206-326", "326-206"), no_phys),
        ("mixed", BOW.replace("44-68", "44-68, 10-"), ["partial", 367.08, None, 0, None]),
        ("partial-phys", BOW.replace("206-326", "206-"), no_phys),
        ("empty-phys", BOW.replace("206-326 (augmented)", ""), no_phys),
        ("missing-phys", BOW.replace("Physical Damage: 206-326 (augmented)\n", ""), no_phys),
        ("conditional-aps", BOW.replace("1.38 (augmented)", "1.38 while focused"), unavailable),
        ("pure-chaos", pure.format("Runeforged Crude Bow", "Chaos", "42-62", "1.2"),
         ["complete", 0, 0, 62.4, 62.4]),
        ("pure-elemental", pure.format("Runeforged Gothic Quarterstaff", "Elemental", "72-120", "1.4"),
         ["complete", 0, 134.4, 0, 134.4])]:
        parsed = c.post("/api/parse-item", json={"text": text}).json
        dps = parsed.get("dps") or {}
        actual = [parsed.get("dps_status"), *(dps.get(k) for k in ("physical", "elemental", "chaos", "total"))]
        check("dps", case, expected, actual,
              evidence=dict(properties=text.split("--------")[1], dps=parsed.get("dps"), warnings=parsed.get("warnings")))


def timing(check):
    def send(pair):
        path, body = pair
        start = time.perf_counter()
        r = app.test_client().post("/api/"+path, json=body)
        return [round(1000*(time.perf_counter()-start), 3), r.status_code, r.json.get("status", "plan")]
    for name, tasks, workers in [
        ("owned", [("plan", DEMON)]*20, 1), ("bow", [("plan", BOW_PLAN)]*20, 1),
        ("large", [("plan", dict(DEMON, overrides={f"qa-{i}": 1 for i in range(512)}))]*6, 1),
        ("solver", [("solve", DIFFICULT)]*6, 1),
        ("mixed", [("solve", DIFFICULT), ("plan", DEMON), ("solve", DIFFICULT), ("plan", BOW_PLAN)]*4, 4)]:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            runs = list(executor.map(send, tasks, timeout=65))
        times = sorted(v[0] for v in runs)
        ok = all(ms < 10000 and ((code == 200 and result in ["ok", "plan", "limited", "unreachable"]) or
                 (path == "solve" and workers > 1 and code == 429 and result == "limited"))
                 for (path, _), (ms, code, result) in zip(tasks, runs))
        check("performance", name, True, ok, evidence=dict(workers=workers, runs=runs,
              median_ms=statistics.median(times), p95_ms=times[math.ceil(.95*len(times))-1], max_ms=max(times)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--case", help="Group or group/id. Runs group, reports requested rows.")
    args = parser.parse_args()
    args.output = output_file("core", args.output)
    audit = record("core", args.output.parent)
    rows = []
    def check(group, name, expected, actual, **kw):
        case = group+"/"+name
        if not args.case or args.case in (group, case):
            rows.append(dict(id=case, expected=expected, actual=actual,
                             status="pass" if expected == actual else "fail", **kw))

    for groups, suite in [(("api",), api), (("paste", "dps"), imports),
                          (("price", "budget"), lambda c: rates.run(c, app, BASIC)),
                          (("model",), model.run), (("mutation",), mutations.run), (("performance",), timing)]:
        if not args.case or args.case.split("/")[0] in groups:
            suite(check)
    assert rows and len(set(row["id"] for row in rows)) == len(rows)
    stats = Counter(row["status"] for row in rows)
    if not args.case:
        args.output.write_text(json.dumps(dict(provenance=audit, cases=rows, summary=stats), indent=2, allow_nan=False)+"\n", encoding="utf8")
    for row in rows:
        if args.case or row["status"] == "fail":
            print(json.dumps(row))
    print(dict(stats))
    raise SystemExit(int(stats["fail"] > 0))


if __name__ == "__main__":
    main()
