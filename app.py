"""CraftPath web, desktop and public WSGI entry routes."""
from __future__ import annotations
import json, os
from decimal import Decimal, InvalidOperation
from flask import Flask, jsonify, request, send_from_directory

import solver as solver_mod
from solver import Solver, State
import math
import threading
import prices
from catalog import table, pool
from crafting_rules import FLOORS, methods
from item_parser import _norm, import_item
from types import SimpleNamespace

from respath import resource_root, resource_path

HERE = resource_root()
DATA = resource_path("data")

# --- Optional error tracking (Sentry) -------------------------------------
# Only activates if a SENTRY_DSN env var is set (on the hosted instance).
# Local/desktop runs without it are completely unaffected. Captures unhandled
# exceptions with full context so real user-hit bugs surface automatically.
def _init_sentry():
    dsn = os.environ.get("SENTRY_DSN", "").strip()
    if not dsn:
        return
    try:
        import sentry_sdk
        from sentry_sdk.integrations.flask import FlaskIntegration
        sentry_sdk.init(
            dsn=dsn,
            integrations=[FlaskIntegration()],
            traces_sample_rate=0.0,          # errors only, no perf overhead
            max_request_body_size="never",
            send_default_pii=False,          # never send user IP / cookies
            release=os.environ.get("RENDER_GIT_COMMIT", "craftpath@dev"),
        )
    except Exception:
        pass  # tracking must never break the app

_init_sentry()

app = Flask(__name__,
            template_folder=resource_path("templates"),
            static_folder=resource_path("static"))


app.config["MAX_CONTENT_LENGTH"] = 65536
_solver_slot = threading.BoundedSemaphore(1)


@app.before_request
def validate_request():
    if request.method == "POST":
        try:
            valid = request.is_json and isinstance(request.get_json(silent=True), dict)
        except RecursionError:
            valid = False
        if not valid:
            return jsonify(error="Send a JSON object."), 400


@app.after_request
def security(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if request.path in ("/", "/legacy"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'; "
            "form-action 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'")
    return response


@app.errorhandler(500)
@app.errorhandler(Exception)
def _handle_unexpected(err):
    # Return clean JSON for API routes so the frontend never tries to parse an
    # HTML error page (that caused the 'Unexpected token <' failures). Sentry,
    # if configured, has already captured the exception with full context.
    from werkzeug.exceptions import HTTPException
    if isinstance(err, HTTPException) and err.code != 500:
        return (jsonify(error=err.name), err.code) if request.path.startswith("/api/") else err
    if request.path.startswith("/api/"):
        return jsonify({
            "error": "Something went wrong on our end.",
            "report": "If this keeps happening, please report it: "
                      "https://github.com/brandonduplantier-juice/CraftPath/issues",
        }), 500
    return "CraftPath unavailable", 500

# ---------------------------------------------------------------------------
# MARKET ACCESS GATE (premium features: price-check + profit scanners)
#
# Why this exists: the market features hit PoE's trade API. GGG's Terms allow
# trade data only for "personal and non-commercial" use, and their API requires
# OAuth (not POESESSID) for any distributed app. So a PAID gate is only lawful
# AFTER (a) GGG approves commercial use via oauth@grindinggear.com, and (b) auth
# is migrated to OAuth on a registered HTTPS domain. Until then this gate is
# STRUCTURE ONLY. No payment processor is wired.
#
# MARKET_ACCESS_MODE (env var, default 'open'):
#   'open'  - everyone gets market features, no key (CURRENT DEFAULT, assumes
#             GGG's non-commercial terms apply, so the tool is free for all)
#   'gated' - requires a valid license key (X-License-Key header or ?key=)
#   'off'   - market features disabled for everyone
#
# If GGG ever approves commercial use: set MARKET_ACCESS_MODE=gated, add keys to
# market_keys.json, migrate auth to OAuth. The gate machinery below stays ready.
# ---------------------------------------------------------------------------
from functools import wraps

MARKET_ACCESS_MODE = os.environ.get("MARKET_ACCESS_MODE", "open").lower()


def _valid_keys():
    p = os.path.join(HERE, "market_keys.json")
    try:
        return set(json.load(open(p)).get("keys", []))
    except Exception:
        return set()


def requires_market_access(fn):
    """Gate a premium (market) endpoint per MARKET_ACCESS_MODE."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        # DEPLOY_MODE=public hard-disables market features regardless of anything
        # else: for hosting the free optimizer where no one's POESESSID belongs.
        if os.environ.get("DEPLOY_MODE", "").lower() == "public":
            return jsonify({
                "error": "Market features are local-only. This hosted instance "
                         "runs the free crafting optimizer; run the app locally "
                         "with your own POESESSID to use price-check / profit tools.",
                "access_mode": "local_only",
            }), 503
        mode = os.environ.get("MARKET_ACCESS_MODE", MARKET_ACCESS_MODE).lower() or "open"
        if mode == "open":
            return fn(*args, **kwargs)
        if mode == "off":
            return jsonify({"error": "Market features are currently disabled.",
                            "access_mode": "off"}), 503
        # gated: require a valid license key
        key = request.headers.get("X-License-Key") or request.args.get("key", "")
        if key and key in _valid_keys():
            return fn(*args, **kwargs)
        return jsonify({
            "error": "Premium feature. Market/profit tools require access.",
            "access_mode": "gated",
            "how": "Provide a valid license key via the X-License-Key header or ?key=. "
                   "Crafting-path optimization remains free.",
        }), 402   # 402 Payment Required
    return wrapper

# ---------------------------------------------------------------------------
# data loading (cached in memory)
# ---------------------------------------------------------------------------
class Mod(SimpleNamespace):
    def weight_for(self, _): return self.weight
    def weight_for_tags(self, _): return self.weight


def _load_mod_pool(base):
    try:
        return [Mod(**m) for m in pool(base).values()], "eligibility_only"
    except ValueError as exc:
        raise FileNotFoundError("Unknown equipment pool.") from exc


def _essences_by_class():
    return table("essences_by_class")


def _class_for_token(token):
    return next((b["class_name"] for b in table("bases_index") if token == b["token"]), "")


def _prices():
    return prices.load_prices()


@app.route("/")
def index():
    return send_from_directory(resource_path("templates"), "workspace.html")


@app.route("/legacy")
def sandbox():
    return send_from_directory(resource_path("templates"), "sandbox.html")


@app.route("/api/bases")
def api_bases():
    return jsonify(sorted(table("bases_index"), key=lambda b: b["label"]))


@app.route("/api/market", methods=["GET", "POST"])
def api_market():
    snap = prices.refresh() if request.method == "POST" else _prices()
    return jsonify(**snap, quotes=prices.quotes(set(snap["prices"]) | set(prices.UNITS), snapshot=snap))


@app.route("/api/workspace")
def workspace():
    from guided import workspace_data
    return jsonify(workspace_data())


def _checked(fn, *, money_fields=()):
    try:
        body = request.get_json()
        if money_fields:
            # Read amount tokens before float conversion can erase a positive
            # sub-tick payment or hide unsupported extra fractional digits.
            raw = json.loads(request.get_data(), parse_float=Decimal)
            body = {**body, **{key: raw[key] for key in money_fields if key in raw}}
        return jsonify(fn(body))
    except ValueError as exc:
        return jsonify(error=str(exc), status="invalid", msg=str(exc)), 400
    except (TypeError, KeyError, AttributeError, OverflowError, InvalidOperation):
        return jsonify(error="Check field types and numerical inputs.", status="invalid"), 400


@app.route("/api/plan", methods=["POST"])
def plan():
    from guided import plan_item
    return _checked(plan_item, money_fields=("budget", "spent", "max_attempt", "base_price",
                                             "partial_price", "finished_price"))


@app.route("/api/item-art")
def api_item_art():
    """Serve harvested base->art-url map (data/item_art.json) if present.
    Populated by running harvest_item_art.py locally. Empty {} otherwise."""
    p = os.path.join(DATA, "item_art.json")
    if os.path.exists(p):
        try:
            return jsonify(json.load(open(p)))
        except Exception:
            pass
    return jsonify({})


@app.route("/api/mods/<base>")
def api_mods(base):
    try:
        mods, wsource = _load_mod_pool(base)
    except FileNotFoundError as e:
        return jsonify({"error": str(e)}), 404
    # Only supported sources forcing an ordinary row in this pool can meet
    # an ordinary goal. A stronger grade cannot raise another source's ceiling.
    item_class = _class_for_token(base)
    md = {m.mod_id: m for m in mods}
    allowed = set(methods(item_class))
    sources = {}

    def effect(mod):
        return mod.affix_type, mod.group, tuple(_norm(line) for line in mod.text)

    for e in _essences_by_class().get(item_class, []):
        forced = md.get(e["mod"])
        name = e["name"]
        if not forced or name not in allowed or "Display" in e["mod"]:
            continue
        tier = ("greater" if name.startswith("Greater ") else
                "perfect" if name.startswith("Perfect ") else "normal")
        sources.setdefault(effect(forced), []).append((name, tier, forced.level))

    def row(m):
        eligible = {name: tier for name, tier, level in sources.get(effect(m), ()) if level >= m.level}
        return {"id": m.mod_id, "type": m.affix_type, "group": m.group,
                "level": m.level, "weight": m.weight,
                "text": " / ".join(m.text) or m.mod_id, "tier": m.tier, "ranges": m.ranges,
                "source": getattr(m, "source", "base"),
                "essence_ok": bool(eligible), "essence_sources": sorted(eligible),
                "essence_tiers": sorted(set(eligible.values()))}
    pre = [row(m) for m in mods if m.affix_type == "Prefix"]
    suf = [row(m) for m in mods if m.affix_type == "Suffix"]
    return jsonify({"base": base, "weights_source": wsource,
                    "tier_floor": FLOORS,
                    "prefixes": sorted(pre, key=lambda r: r["text"]),
                    "suffixes": sorted(suf, key=lambda r: r["text"])})


@app.route("/api/essences/<cls>")
def api_essences(cls):
    return jsonify(_essences_by_class().get(cls, []))


@app.route("/api/desecrated/<base>")
def api_desecrated(base):
    from build_weights import weight_for_base
    if not _class_for_token(base):
        return jsonify(error="Unknown class."), 404
    mods = [dict(m, id=m["mod_id"], type=m["affix_type"])
            for m in table("desecrated_mods")["mods"] if (weight_for_base(m["tags"], base) or 0) > 0]
    return jsonify(base=base, available=bool(mods), weights_note="Eligibility only. Reveal odds unknown.",
                   prefixes=[m for m in mods if m["type"] == "Prefix"],
                   suffixes=[m for m in mods if m["type"] == "Suffix"])


@app.route("/api/set-session", methods=["POST"])
def api_set_session():
    """Accept the user's POESESSID from the UI (desktop edition only).
    HARD-BLOCKED when hosted: a public server must never receive cookies."""
    if os.environ.get("DEPLOY_MODE", "").lower() == "public":
        return jsonify({"ok": False, "error": "Disabled on the hosted version. "
                        "Market features run locally only; download CraftPath Desktop."}), 403
    import trade_client as TC
    body = request.get_json(silent=True) or {}
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify(error="Local requests only."), 403
    sid = body.get("poesessid", "")
    if not isinstance(sid, str) or len(sid) > 512 or any(c in sid for c in "\r\n;"):
        return jsonify(error="Invalid session format."), 400
    sid = sid.strip()
    TC.set_runtime_session(sid)
    return jsonify({"ok": True, "market_live": bool(sid)})


@app.route("/api/config")
def api_config():
    """Tells the UI which version it's running so it can present itself correctly."""
    is_hosted = os.environ.get("DEPLOY_MODE", "").lower() == "public"
    return jsonify({
        "edition": "online" if is_hosted else "desktop",
        "market_available": not is_hosted,
        "market_live": (not is_hosted) and __import__("trade_client").has_session(),
        "download_url": "https://github.com/brandonduplantier-juice/CraftPath/releases",
        # league used to build official trade2 prefilled-search links. Leagues
        # rotate, so this is env-overridable without a code change.
        "trade_league": os.environ.get("TRADE_LEAGUE", prices.LEAGUE),
    })


@app.route("/api/prices")
def api_prices():
    return jsonify(_prices())


@app.route("/api/putrefaction/<base>")
@app.route("/api/build-guides")
def historical_guides(base=None):
    return jsonify(status="unsupported", error="Archived 0.5 recipes cannot establish current outcomes."), 422


@app.route("/api/profit-scan/<base>")
@app.route("/api/profit-putrefaction/<base>")
@requires_market_access
def historical_scans(base):
    return jsonify(status="unsupported", error="Profit needs supported prices and spawn weights."), 422



@app.route("/api/price-check/<base>", methods=["POST"])
@requires_market_access
def api_price_check(base):
    """ACCURATE price lookup. The caller supplies the ACTUAL mods on a finished
    item (the ones they hit), and gets the live market price for that exact spec.
    No guessing of combos; this sidesteps the profit-scanner's accuracy gaps by
    letting you price what you really have.

    POST JSON: {
      "mod_ids": ["MovementVelocity3", "IncreasedLife9", ...],   # required
      "min_values": {"MovementVelocity3": 30, ...},               # optional, per mod
      "item_level_min": 80                                        # optional
    }
    Returns the normalized-to-Exalted low-percentile listing price + spread.
    """
    if not __import__("trade_client").has_session():
        return jsonify({"base": base, "market_wired": False,
                        "error": "Set POESESSID locally to enable live price lookup."}), 400
    body = request.get_json(silent=True) or {}
    mod_ids = body.get("mod_ids", [])
    if (not isinstance(mod_ids, list) or len(mod_ids) > 6 or
            not all(isinstance(key, str) for key in mod_ids) or not _class_for_token(base)):
        return jsonify(error="Select a valid base and at most six modifiers."), 400
    if not mod_ids:
        return jsonify({"error": "provide mod_ids (a list of mod identifiers)"}), 400
    min_values = body.get("min_values", {})
    ilvl_min = body.get("item_level_min")
    if (not isinstance(min_values, dict) or not all(type(x) in (int, float) and -1e7 < x < 1e7
                                                   for x in min_values.values()) or
            ilvl_min is not None and (type(ilvl_min) is not int or not 1 <= ilvl_min <= 100)):
        return jsonify(error="Check the item level and roll limits."), 400

    import json as _json, trade_client as TC
    sp = os.path.join(DATA, "trade_stat_ids.json")
    stat_ids = _json.load(open(sp)) if os.path.exists(sp) else {}

    # resolve mod_ids -> trade stat hashes; build value-bound filters where asked
    resolved, missing, filters = [], [], []
    for mid in mod_ids:
        sid = stat_ids.get(mid)
        if not sid:
            missing.append(mid); continue
        resolved.append(mid)
        f = {"id": sid, "disabled": False}
        if mid in min_values:
            f["value"] = {"min": float(min_values[mid])}
        filters.append(f)
    if missing or not filters:
        return jsonify({"base": base, "error": "Cannot map all modifiers to current trade stats",
                        "unmapped": missing}), 404

    league = _prices().get("league", prices.LEAGUE)
    cat = TC.category_for_base(base)
    # build a query with explicit value filters (more accurate than presence-only)
    q = {"query": {"status": {"option": "online"},
                   "stats": [{"type": "and", "filters": filters}]},
         "sort": {"price": "asc"}}
    qf = {}
    if cat:
        qf["type_filters"] = {"filters": {"category": {"option": cat}}}
    if ilvl_min is not None:
        qf["misc_filters"] = {"filters": {"ilvl": {"min": ilvl_min}}}
    if qf:
        q["query"]["filters"] = qf

    try:
        import urllib.parse
        league_enc = urllib.parse.quote(league)
        search, _ = TC._req(f"{TC.TRADE2}/search/poe2/{league_enc}", method="POST", body=q)
        ids = search.get("result", [])[:20]
        total = search.get("total", 0)
        if not ids:
            return jsonify({"base": base, "market_wired": True, "n_comps": 0,
                            "matched_mods": resolved, "unmapped": missing,
                            "total_listings": total,
                            "note": "no live listings match that exact spec; loosen "
                                    "min_values or drop a mod to find comps."})
        # fetch + normalize prices
        import time
        rates = TC._load_ex_rates()
        ex = []
        qid = search.get("id")
        for i in range(0, len(ids), 10):
            time.sleep(6.0)
            fetched, _ = TC._req(f"{TC.TRADE2}/fetch/{','.join(ids[i:i+10])}?query={qid}")
            for r in fetched.get("result", []):
                p = (r or {}).get("listing", {}).get("price")
                if p and p.get("amount"):
                    v = TC._to_exalted(p["amount"], p.get("currency", ""), rates)
                    if v is not None:
                        ex.append(v)
        if not ex:
            return jsonify({"base": base, "market_wired": True, "n_comps": 0,
                            "note": "listings found but prices in unconvertible currency."})
        ex.sort()
        lo = ex[max(0, int(len(ex) * 0.25) - 1)]
        return jsonify({
            "base": base, "market_wired": True, "currency": "exalted",
            "price_estimate": round(lo, 2), "low": round(ex[0], 2),
            "high": round(ex[-1], 2), "n_comps": len(ex), "total_listings": total,
            "matched_mods": resolved, "unmapped": missing,
            "note": "low-percentile of online listings matching your spec, "
                    "normalized to Exalted. An estimate from real comps, not a quote."})
    except TC.TradeError as e:
        return jsonify({"base": base, "market_wired": True, "error": str(e)}), 502


@app.route("/api/parse-item", methods=["POST"])
def api_parse_item():
    return _checked(lambda body: import_item(body)[0])


@app.route("/api/data-summary")
def api_data_summary():
    """Refinement dashboard: most-requested missing mods, unsupported bases,
    and match-rate health over time. Read-only, aggregate, privacy-safe."""
    import datastore
    if os.environ.get("DEPLOY_MODE") == "public":
        return jsonify(ok=False, error="Private diagnostics are unavailable on this server."), 403
    return jsonify(datastore.summary())


@app.route("/data")
def data_dashboard():
    """Visual refinement dashboard: renders the collected aggregate data."""
    return send_from_directory(resource_path("templates"), "data.html")


@app.route("/api/solve", methods=["POST"])
def api_solve():
    if not _solver_slot.acquire(blocking=False):
        return jsonify(status="limited", error="Another solve is running. Retry shortly."), 429
    try:
        return _checked(experiment, money_fields=("budget",))
    finally:
        _solver_slot.release()


class Essence(SimpleNamespace):
    def forced_mod(self, cls):
        return self.mod


def experiment(body):
    if body.get("experimental") is not True:
        return dict(status="unsupported", expected_cost=None,
                    msg="Request experimental uniform weights explicitly or use the guided planner.")
    base, ilvl = body["base"], body["item_level"]
    info = next((b for b in table("bases_index") if b["token"] == base), None)
    if not info or type(ilvl) is not int:
        raise ValueError("Unknown pool or item level.")
    if info.get("availability") == "unconfirmed":
        return dict(status="unsupported", expected_cost=None,
                    msg="Availability of this pool is unconfirmed in the current league.")
    budget = prices.amount(body.get("budget"), "budget")
    mods, _ = _load_mod_pool(base)
    targets = []
    for side in ("prefixes", "suffixes"):
        ids = body.get(side, [])
        if not isinstance(ids, list) or len(ids) > 3:
            raise ValueError("Select up to three targets per side.")
        for mid in ids:
            if mid.startswith("AbyssMod"):
                return dict(status="unsupported", expected_cost=None, msg="Unknown reveal weights.")
            if mid not in pool(base) or pool(base)[mid]["affix_type"].lower() != side[:-2]:
                raise ValueError("Target is not on that side of this equipment pool.")
        targets.extend(ids)
    if any(body.get(k) for k in ("have_prefixes", "have_suffixes", "junk_prefixes", "junk_suffixes", "text")):
        raise ValueError("Use the guided planner for an existing item.")
    if len(targets) > 3:
        return dict(status="unsupported", not_viable_by_slamming=True,
                    msg="The experimental search supports at most three targets.")
    cls = info["class_name"]
    # A supplied scenario must be reproducible independent of worker market state.
    rates = prices.validated(body["prices"]) if "prices" in body else _prices()["prices"]
    sv = Solver(mods, base, ilvl, targets, rates, item_class=cls,
                essences=[Essence(**e) for e in _essences_by_class().get(cls, [])],
                essence_prices=prices.validated(body.get("essence_prices", {})),
                enabled_methods=body.get("methods"))
    start = State(body.get("start_rarity", "Normal"), frozenset())
    try:
        values, policy = sv.solve(start)
    except solver_mod.SearchLimit as exc:
        return dict(status="limited", msg=str(exc))
    total = values.get(start, math.inf)
    if not math.isfinite(total):
        return dict(status="unreachable", bricked=True, expected_cost=None,
                    msg="No proper policy with these prices and limits. Include White Base for restarts.")
    distribution = {}
    steps, seen, current = [], set(), start
    while current in policy and current not in seen and len(steps) < 16:
        seen.add(current)
        label = policy[current]
        _, cost, outs = next(a for a in sv.actions(current) if a[0] == label)
        def progress(ns):
            return len(ns.secured - current.secured)
        _, nxt = max(outs, key=lambda pair: (progress(pair[1]), -values.get(pair[1], math.inf)))
        # Exact repeat-until-hit distribution only if every failure buys
        # another fresh base under the selected policy.
        if current == solver_mod.FRESH and len(targets) == 1 and sv.base_cost:
            hit = math.fsum(p for p, ns in outs if sv.is_goal(ns))
            if 0 < hit <= 1 and all(sv.is_goal(ns) or policy.get(ns) == solver_mod.RESTART for _, ns in outs):
                first_cost = Decimal(str(cost))
                cycle = first_cost + Decimal(str(sv.base_cost))
                def percentile(q):
                    attempts = 1 if hit == 1 else math.ceil(math.log1p(-q) / math.log1p(-hit))
                    return float(first_cost + (attempts - 1) * cycle)
                distribution = dict(median=percentile(.5), p90=percentile(.9), per_attempt=hit)
                if budget is not None:
                    n = 0 if first_cost > budget else 1 + int((budget - first_cost) // cycle)
                    distribution["within_budget"] = (float(n > 0) if hit == 1 else
                                                     -math.expm1(n * math.log1p(-hit)))
        steps.append(dict(action=label, cost=cost,
                          p=sum(p for p, ns in outs if progress(ns)),
                          secures=[dict(mod=goal, group=sv.mods[goal].group) for goal in targets
                                   if any(sv.mods[goal].group == sv.mods[mid].group
                                          for mid in nxt.secured - current.secured)]))
        current = nxt
    return dict(status="ok", steps=steps, expected_cost=total, restricted=sv.restricted,
                weights_source="assumed_uniform", unit=prices.EX, distribution=distribution,
                msg="Experimental model. Example branch only. Initial base excluded.")


if __name__ == "__main__":
    import os as _os
    _wired = __import__("trade_client").has_session()
    _mode = _os.environ.get("MARKET_ACCESS_MODE", "open").lower()
    print("CraftPath (for Divine Intent) · http://127.0.0.1:5000")
    print("  guided planner with optional experimental probability lab")
    print(f"  market access mode: {_mode}")
    print(f"  trade market: {'LIVE (POESESSID detected; sell prices on)' if _wired else 'OFF (set POESESSID locally to enable live sell prices)'}")
    # use_reloader=False so this single process keeps the POESESSID from the shell
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
