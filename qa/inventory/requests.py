"""Exercise the real public WSGI routes. No planner internals imported."""
from collections import Counter, defaultdict
import json
import traceback

from wsgi import app

from .cases import (ACTIONS, BASES, DATA, EXPECTED, INDEX, SETTINGS, SPENDS, copy_item,
                    disposition, fixture, goals, roll, table)
from .freeze import digest
from qa.provenance import HISTORY

CLIENT = app.test_client()
# Essence.lua in PoB2 v0.28.0 maps seven more Essences to traps. They force local
# accuracy up to row 5, local critical chance up to rows 2, 3 and 4 by grade, and
# two effects outside ordinary groups, which adds 12 modifier and grade pairs.
ADDED_SOURCES = {"trap": ({"Lesser Essence of Battle", "Essence of Battle", "Greater Essence of Battle",
                           "Lesser Essence of Seeking", "Essence of Seeking", "Greater Essence of Seeking",
                           "Perfect Essence of Haste"}, 12)}
AUDITED = json.loads((HISTORY / "inventory/results/pools.json").read_text(encoding="utf8"))


def api(route, body=None, expected=200):
    response = (CLIENT.get("/api/" + route) if body is None else
                CLIENT.post("/api/" + route, json=body))
    result = response.get_json()
    assert response.status_code == expected, (response.status_code, str(result)[:150])
    return result


def fields(m):
    return m["affix_type"], m["group"], m["level"], m["text"], m["affix_name"]


def name_check(name, meta, visible, mode):
    expected = disposition(meta)
    if mode == "metadata":
        assert EXPECTED["bases"][name] == digest(meta)
        if expected == "supported":
            assert visible[name] == dict(name=name, **{k: meta[k] for k in
                                       ("token", "implicit", "class_name", "prefix_delta", "suffix_delta")})
        else:
            assert name not in visible
        return
    create = mode == "create"
    body = dict(base_name=name, item_level=82) if create else dict(text=copy_item(name))
    item = api("parse-item", body)
    assert item["base_name"] == name and item["used_base"] == meta["token"]
    assert item["item_class"] == meta["class_name"] and item["item_level"] == 82
    assert item["rarity"] == "Normal" and item["n_matched"] == item["n_unmatched"] == 0
    assert item["source"] == ("scratch" if create else "clipboard")
    assert item["prefix_delta"] == meta["prefix_delta"] and item["suffix_delta"] == meta["suffix_delta"]
    lines = meta["implicit"].splitlines()
    assert [i["line"] for i in item["implicits"]] == (lines if create else list(map(roll, lines))), item["implicits"]
    assert item["safe"] == (expected == "supported"), item["warnings"]
    if not item["safe"]:
        reason = {"unconfirmed": "not confirmed", "ambiguous": "Multiple base variants",
                  "variant-dependent": "variant-dependent"}[expected]
        assert reason in item["note"], item["note"]


def catalog(token, spec, registry, row):
    meta = INDEX[token]
    cls = spec["class_name"]
    assert cls == meta["class_name"]
    assert meta.get("availability", "supported") == spec["status"]
    mods = table(token + "_mods")["mods"]
    assert digest({m["mod_id"]: fields(m) for m in mods}) == spec["ordinary"]
    result = api("mods/" + token)
    assert result["weights_source"] == "eligibility_only"
    found = result["prefixes"] + result["suffixes"]
    assert len(found) == len(mods) == meta["count"] == spec["rows"]
    assert {m["id"]: (m["type"], m["group"], m["level"], m["text"]) for m in found} == {
        m["mod_id"]: (m["affix_type"], m["group"], m["level"], " / ".join(m["text"])) for m in mods}
    abyss = api("desecrated/" + token)
    ids = sorted(m["id"] for m in abyss["prefixes"] + abyss["suffixes"])
    assert digest(ids) == spec["abyss"] and len(ids) == spec["veiled"] == meta["desecrated"]
    mapping = api("essences/" + cls)
    assert digest(mapping) == spec["essences"]
    assert set(ACTIONS) <= set(registry)
    assert {name for name in registry if "Essence" in name} <= {e["name"] for e in mapping}
    row.update(ordinary=len(found), desecrated=len(ids), essence_mappings=len(mapping))


def essence_tiers(token, row):
    """Keep the original ceiling check and require positive, named sources too."""
    ceilings = EXPECTED["ceilings"].get(row["item_class"], {})
    result = api("mods/" + token)
    bad = {}
    count = 0
    # In this pinned export the independently extracted ceilings and audited
    # source registry give an exact positive control. A future effect split
    # needs a reviewed fixture update. Never derive the expected list from the API.
    audited = AUDITED[token]
    sources_added, pairs_added = ADDED_SOURCES.get(token, (set(), 0))
    permitted = set(audited["registry"]) | sources_added
    for m in result["prefixes"] + result["suffixes"]:
        expected = {name: grade for grade in ("normal", "greater", "perfect")
                    for name, level in ceilings.get(m["group"] + "|" + grade, {}).items()
                    if name in permitted and level >= m["level"]}
        if (m["essence_sources"] != sorted(expected) or m["essence_ok"] != bool(expected)
                or m["essence_tiers"] != sorted(set(expected.values()))):
            bad[m["id"]] = "wrong_grade_or_source"
        for tier in m["essence_tiers"]:
            count += 1
            sources = ceilings.get(m["group"] + "|" + tier, {})
            reachable = {n: level for n, level in sources.items() if level >= m["level"]}
            if not set(row["registry"]).intersection(reachable):
                bad[m["id"] + "|" + tier] = "source_withheld" if reachable else "tier_too_low"
    row.update(advertised_tiers=count, unsupported_tiers=bad)
    assert count == audited["advertised_tiers"] - len(audited["unsupported_tiers"]) + pairs_added, token
    if not count:
        assert not ceilings, "Review a newly empty Essence inventory"
    assert not bad, Counter(bad.values())


def quiver_essence(registry):
    # Full Greater Essence of Battle tooltip and the specific source IDs are in README.
    assert {n for n in registry if "Essence" in n} == {"Greater Essence of Battle"}
    name, targets, _ = fixture("quiver")
    entry = dict(text=copy_item(name, "Magic", targets[:1]))
    for mid in ("IncreasedAccuracy7", "DamageWithBows5", "IncreasedAttackSpeed4"):
        result = api("plan", dict(**entry, goals=[dict(id=mid, status="required")],
                                  allowed=["Greater Essence of Battle", "Essence of Hysteria",
                                           "Greater Essence of Haste"]))
        steps = current(result)
        if mid == "IncreasedAccuracy7":
            assert len(steps) == 1 and steps[0]["currency"] == "Greater Essence of Battle"
            assert steps[0]["forced"] and steps[0]["pool"] == ["Prefix · +(237-346) to Accuracy Rating"]
        else:
            assert not steps, steps


def plan(entry, targets, **kwargs):
    return api("plan", {**SETTINGS, **entry, "goals": goals(targets), **kwargs})


def current(result):
    return [s for s in result["steps"] if s["strategy"] == "modify"]


def workflow(token, trace):
    name, targets, starts = fixture(token)
    for i, entry in enumerate(starts):
        parsed = api("parse-item", entry)
        assert parsed["safe"], parsed["warnings"]
        assert [m["mod_id"] for m in parsed["matched"]] == [r[1] for _, r in targets[:i]]
        assert (parsed["open_prefixes"], parsed["open_suffixes"]) == [(0, 0), (0, 1), (2, 2), (1, 2)][i]
        result = plan(entry, targets, spent=sum(SPENDS[:i]))
        assert result["remaining"] == 100 - sum(SPENDS[:i])
        if i == 3:
            assert "Required goals met" in result["summary"] and not current(result)
            trace.append("complete")
            return
        steps = current(result) if i else [s for s in result["steps"] if s["strategy"] == "scratch"]
        assert len(steps) == 1 and steps[0]["currency"] == ACTIONS[i], [s["currency"] for s in steps]
        step = steps[0]
        assert step["cost"] == 1 and not step["risks"]
        assert step["probability"] is None and not step["forced"]
        assert targets[i][0] + " · " + targets[i][1][3] in step["pool"]
        if i == 0:
            assert next(s for s in result["strategies"] if s["id"] == "scratch")["entry_with_step"] == 3
        trace.append(ACTIONS[i])


def full(token, name, consent):
    sample = EXPECTED["pools"][token]["sample"]
    p, s = (3 + BASES[name][side + "_delta"] for side in ("prefix", "suffix"))
    entries = [("Prefix", row) for row in sample["Prefix"][:p]] + [
        ("Suffix", row) for row in sample["Suffix"][:s]]
    entry = dict(text=copy_item(name, "Rare", entries))
    parsed = api("parse-item", entry)
    assert parsed["safe"] and parsed["open_prefixes"] == parsed["open_suffixes"] == 0, parsed["warnings"]
    assert parsed["n_matched"] == p+s
    target = [("Prefix", sample["Prefix"][p])]
    response = plan(entry, target, risk=consent, allowed=["Chaos Orb", "Exalted Orb"],
                    overrides={"Chaos Orb": 1})
    steps = current(response)
    if not consent:
        assert not steps, steps[0]["currency"]
    else:
        assert [step["currency"] for step in steps] == ["Chaos Orb"]
        assert set(steps[0]["risks"]) == {m["line"] for m in parsed["matched"]}
        assert not steps[0]["forced"] and steps[0]["probability"] is None


def restriction(token, kind):
    name, targets, starts = fixture(token)
    if kind in {"group", "fractured"}:
        low, high = EXPECTED["pools"][token]["sample"]["blocked"]
        entry = dict(text=copy_item(name, "Rare", [("Prefix", low)], "fractured" if kind == "fractured" else None))
        parsed = api("parse-item", entry)
        assert parsed["safe"] and parsed["matched"][0]["fractured"] == (kind == "fractured")
        result = plan(entry, [("Prefix", high)], allowed=["Chaos Orb", "Exalted Orb"], risk=kind == "fractured")
        assert not current(result) and "locked roll blocking" in str(result["blocked"])
    elif kind == "impossible":
        rejected = api("plan", dict(**starts[0], goals=[dict(id="QA-absent", status="required")]), 400)
        assert "unavailable" in rejected["error"]
    elif kind in ("crafted", "desecrated", "forgemark"):
        # Synthetic annotations test recognition and planner locks, not acquisition legality.
        entry = dict(text=copy_item(name, "Rare", targets[:2], kind))
        parsed = api("parse-item", entry)
        assert parsed["matched"][0][kind]
        result = plan(entry, targets)
        if kind == "forgemark":
            assert not parsed["safe"] and not current(result) and "Pending Forgemark" in parsed["note"]
        else:
            assert parsed["safe"] and parsed["n_matched"] == 2
            assert current(result)[0]["currency"] == "Exalted Orb"
            if kind == "crafted":
                assert "crafted slot" in str(result["blocked"])
    elif kind == "guided":
        result = api("plan", dict(**starts[0], goals=goals(targets)), 400)
        assert "unconfirmed" in result["error"]
    elif kind == "lab":
        request = dict(base=token, prefixes=[targets[0][1][1]], item_level=82,
                       prices={"White Base": 1, ACTIONS[0]: 1}, experimental=True)
        response = CLIENT.post("/api/solve", json=request)
        answer = response.get_json()
        assert (response.status_code in (200, 400) and not answer.get("steps") and
                "unconfirmed" in str(answer).lower()), dict(input=request, status=answer.get("status"),
                cost=answer.get("expected_cost"), msg=answer.get("msg"))
    else:
        raise KeyError(kind)


def transformation(name, token):
    target = EXPECTED["pools"][token]["sample"]["Prefix"][0]
    result = plan(dict(base_name=name, item_level=82), [("Prefix", target)])
    assert any(s["strategy"] == "scratch" for s in result["steps"])
    assert not any("Verisium" in s["currency"] for s in result["steps"])
    assert any("already" in w and "Conversion" in w for w in result["warnings"]), result["warnings"]


def reference(name):
    for body in (dict(base_name=name, item_level=82), dict(text=f"Rarity: Normal\n{name}\nItem Level: 82")):
        result = api("parse-item", body, 400)
        assert "supported exact base" in result["error"]


def shared_unique(name):
    item = api("parse-item", dict(text=f"Rarity: Unique\nExcluded Example\n{name}\nItem Level: 82"))
    assert not item["safe"] and "Use Normal, Magic or Rare" in item["note"]


def withheld_name(name, token, status):
    target = EXPECTED["pools"][token]["sample"]["Prefix"][0]
    request = dict(base_name=name, item_level=82, goals=goals([("Prefix", target)]))
    if status == "unconfirmed":
        error = api("plan", request, 400)["error"]
        assert "unconfirmed" in error
    else:
        result = api("plan", request)
        assert not result["steps"] and result["warnings"]


def exercise_api(out, tokens, audit):
    totals, errors = defaultdict(Counter), []

    def check(label, key, fn, *args):
        try:
            fn(*args)
            status = "pass"
        except Exception as exc:
            status = "fail"
            errors.append(dict(check=label, key=key, detail=type(exc).__name__ + ": " + str(exc)[:400],
                               line=traceback.extract_tb(exc.__traceback__)[-1].lineno))
        totals[label][status] += 1
        return status

    workspace = api("workspace")
    visible = {b["name"]: b for b in workspace["bases"]}
    archive = table("reference_bases")

    def indexes():
        assert digest(table("provenance")["input_sha256_lf"]) == EXPECTED["inputs"]
        assert set(BASES) == set(EXPECTED["bases"])
        assert set(INDEX) == set(EXPECTED["pools"]) == set(workspace["methods"])
        assert set(visible) == {name for name, b in BASES.items() if disposition(b) == "supported"}
        assert len(visible) == len(workspace["bases"])
        assert {m["token"]: m for m in api("bases")} == INDEX
        assert digest(archive) == EXPECTED["reference"]
        assert digest(table("essences_by_class")) == EXPECTED["forced"]
        assert digest({k: fields(v) for k, v in table("essence_mods").items()}) == EXPECTED["resolved"]
        retired = {p.name.removesuffix("_mods.json") for p in DATA.glob("*_mods.json")}
        assert retired - set(INDEX) == {"essence", "desecrated", "shield_int", "shield_dex_int"}
        for old in ("shield_int", "shield_dex_int"):
            assert table(old + "_mods")["mods"] == []
            assert "Unknown" in api("mods/" + old, expected=404)["error"]

    check("indexes", "*", indexes)
    names = {}
    for name, b in BASES.items():
        t = b["token"]
        if t not in tokens:
            continue
        status = disposition(b)
        row = dict(pool=t, item_class=b["class_name"], ids=1+len(b.get("variants", [])),
                   eligibility=status, implicit_lines=len(b["implicit"].splitlines()),
                   rare_slots=[3+b["prefix_delta"], 3+b["suffix_delta"]])
        for kind in ("metadata", "create", "import"):
            row[kind] = check(kind + ("_restricted" if status != "supported" else "_available"),
                              name, name_check, name, b, visible, kind)
        if status == "supported":
            if "runeforged" in b["tags"] or "Verisium" in b["id"]:
                row["transformed"] = check("transformed", name, transformation, name, t)
            if b["prefix_delta"] or b["suffix_delta"]:
                row["special_full"] = check("special_full", name, full, t, name, False)
        else:
            row["withheld"] = check("withheld", name, withheld_name, name, t, status)
        names[name] = row
    references = {}
    if set(tokens) == set(INDEX):
        for item in archive.values():
            name = item["name"]
            if name not in references:
                shared = name in BASES
                result = (check("shared_unique", name, shared_unique, name) if shared else
                          check("reference_only", name, reference, name))
                references[name] = dict(item_class=item["type"], shared=shared, result=result)
    pool_rows = {}
    for token in tokens:
        spec = EXPECTED["pools"][token]
        name, targets, _ = fixture(token)
        row = dict(base=name, eligibility=spec["status"], item_class=spec["class_name"],
                   goals=goals(targets), registry=workspace["methods"][token])
        row["catalog"] = check("catalog", token, catalog, token, spec, row["registry"], row)
        row["essence_tier_consistency"] = check("essence_tier_consistency", token, essence_tiers, token, row)
        if token == "quiver":
            row["quiver_essence"] = check("quiver_essence", token, quiver_essence, row["registry"])
        if spec["status"] == "supported":
            row["trace"] = []
            row["workflow"] = check("workflow", token, workflow, token, row["trace"])
            for label, risk in (("full_protected", False), ("full_risk", True)):
                row[label] = check(label, token, full, token, name, risk)
            checks = ["group", "fractured", "impossible", "crafted", "desecrated", "forgemark"]
        else:
            checks = ["guided", "lab"]
        for kind in checks:
            row[kind] = check(kind, token, restriction, token, kind)
        pool_rows[token] = row
    print("API", json.dumps(totals))
    print("Failures", len(errors), errors[:3])
    for key, result in (("items", names), ("pools", pool_rows), ("reference", references),
                        ("api", dict(application=audit["head"], provenance=audit, totals=totals, failures=errors))):
        (out / (key + ".json")).write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    return bool(errors)
