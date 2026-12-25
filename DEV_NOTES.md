# Architecture and verification

The Flask application in `app.py` serves the same Python decisions to the desktop launcher and public WSGI build. The active UI is `templates/workspace.html` plus `static/workspace.*`, with the look shared by every page in `static/planner.css`. Pictures and the nested equipment menu are in `static/ui-common.js`. Pictures come from `static/game/art.json`, which `build_game_art.py` rebuilds; a missing picture falls back to a drawn icon. The opt-in probability lab at `/legacy` uses `templates/sandbox.html` and `static/sandbox.js`. The old forge template is historical.

## Data flow

1. `build_pools.py` reads pinned Path of Building inputs. `catalog.py` caches immutable schema 2 files and restricts pool lookups to the index. See [regeneration](DATA_UPDATE.md).
2. `item_parser.py` matches English copies using exact base names, normalized text, numeric bounds, annotations and advanced range hints. `item_state.py` validates groups, locks and affix limits on imported and generated states. An unsafe import may be inspected but produces no actionable state.
3. `crafting_rules.py` generates alternative actions from an exact item. `guided.py` checks active goals, risk, remaining budget and prices, then returns one-step options for each start.
4. `prices.py` owns the worker-local cache. `prices_ninja.py` normalizes observed rates. Overrides travel with the plan request. The server keeps no player craft history. The browser keeps the newest 10 crafts in `localStorage` under `craftpath.crafts.v1`, and every saved item is parsed and planned again when reopened. Requests and JSON exports can contain clipboard text. Do not log them.
5. `solver.py` separately computes bounded conditional expected costs. [SOLVER.md](SOLVER.md) documents compression, reachable states and numerical safeguards. The HTTP endpoint allows one concurrent experiment per process. Browser cancellation aborts the request. A started server search may continue until its own limit.
6. Public `wsgi.py` forces the hosted gate. Responses use same-origin scripts, anti-framing headers, a no-store policy for JSON and a 64 KiB request cap. The importer limits copies to 12,000 characters and 140 lines. Unmatched clipboard content is no longer sent to Sentry or the refinement database.

## HTTP contract

- `GET /api/workspace` supplies patch, revision, league, bases, examples and methods. `GET /api/mods/<token>`, `/api/desecrated/<token>` and `/api/essences/<class>` provide catalogs.
- `POST /api/parse-item` accepts JSON with `text` or `base_name` and integer `item_level`. Check `safe`, `warnings` and `unmatched`.
- `POST /api/plan` reparses the original paste. Unspecified affixes default to protected. Costs and asks use the selected unit. Overrides are Exalted per unit.
- `GET /api/market` is cache-only. `POST /api/market` with an empty JSON object requests a bounded refresh. `/api/prices` exposes the snapshot.
- `POST /api/solve` requires explicit model consent and a fresh standard start.

Example guided request

```json
{
  "base_name": "Primed Quiver",
  "item_level": 82,
  "goals": [{"id":"IncreasedAttackSpeed4","status":"required","min_roll":15}],
  "unit": "Divine Orb",
  "budget": 100,
  "spent": 0,
  "allowed": ["Orb of Transmutation", "Orb of Augmentation", "Regal Orb", "Exalted Orb"]
}
```

## Run checks

After [setup](README.md), run these from the repository root. The first harness command matches the bounded CI check. The second exercises the default workload.

```sh
python -m pip check
python -m unittest discover -v
python test_crafts.py 1
python test_crafts.py
python build_pools.py --check --compare-ref 96b938e
git diff --check
```

Install Playwright for testing only. Browser tests start a temporary public WSGI loopback server and use synthetic price inputs.

```sh
python -m pip install "playwright>=1.50,<2"
python -m playwright install chromium
python browser_acceptance.py
```

For a system browser skip the browser download and set `CRAFTPATH_BROWSER` to `msedge` or `chrome`. Set `CRAFTPATH_SHOTS` to an output directory to capture screenshots. CI uses Chrome on Ubuntu. Checks include keyboard navigation, invalid and hostile clipboard text, selection, partial comparison, manual prices, history, export, replanning, bow and quiver examples, scratch starts and the lab. Mobile is emulated.

## Candidate validation

The original [audit](qa/REPORT.md) applies to its named commit. Its application equality command is historical. Run the following on the candidate from a clean checkout. Use Python 3.11 or 3.13, Playwright 1.60.0, Chrome or Edge and the hash-verified axe-core 4.14.0 script. See [the matrix](.github/workflows/qa-candidate.yml) for installation and checksum. Set `CRAFTPATH_AXE` to the local script path and `CRAFTPATH_BROWSER` to `chrome` or `msedge`. Leave output overrides unset for these paths. Use a fresh directory per run when archiving. Run all suites even if one fails.

```sh
python -m qa.inventory.run
python -m qa.inventory.warning
python -m qa.rules.run
python -m qa.core.run
python -m qa.journey.run
python -m qa.journey.pointer
python -m qa.reconcile inventory qa-runs/inventory
python -m qa.reconcile rules qa-runs/rules
python -m qa.reconcile core qa-runs/core
python -m qa.reconcile journey qa-runs/journey
```

Outputs default to ignored `qa-runs/<suite>`. The runners reject paths under `qa/`. Each run records checkout and PR identity, normalized application SHA-256, pinned data revision, UTC time, environment and dirty state. Core output wraps rows in `cases`. Reconciliation requires a clean checkout, all original case identities or inventory totals and traces, passing supplements and explicit accounting for any additions. CI runs on PRs into the feature branch and main, with separate artifacts for the four jobs. For an offline rebuild add `--source <pinned-source-directory>` to the build command. The independent inventory and rules extraction procedures remain in their original READMEs. Compare fresh extraction files outside the repository against the committed inputs.

### Session contract

- API amounts are JSON numbers with up to eight decimal places from 0 through 10,000,000. Prices use decimal arithmetic in Python. Check original JSON digits before float conversion. Browser payments and sums use integer multiples of 0.00000001. The input ceiling keeps ticks within the safe integer range. Exchange ratios accept 1e-10 through 1e12. See [conversion rules](MECHANICS.md#price-provider).
- Validate parse responses and nested plan data before replacing session state. Keep the draft when the context matches. A new intentional submission is independent. Current exports include `input`, `item`, `remaining`, `history` and `plan`. A changed request makes `plan` null. A saved `historicalPlan` holds the earlier request and calculation. Expired costs are unknown and the original quote may be inspected in the historical copy.
- Use `dps_status` to distinguish complete, partial and unavailable weapon values. A partial result has a null total. Use `essence_sources` for exact grade reach. A provider-confirmed league is separate from the configured request league.
