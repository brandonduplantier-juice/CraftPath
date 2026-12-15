# Architecture and verification

The Flask application in `app.py` serves the same Python decisions to the desktop launcher and public WSGI build. The active UI is `templates/workspace.html` plus `static/workspace.*`. The opt-in probability lab at `/legacy` uses `templates/sandbox.html` and `static/sandbox.js`. The old forge template is historical.

## Data flow

1. `build_pools.py` reads pinned Path of Building inputs. `catalog.py` caches immutable schema 2 files and restricts pool lookups to the index. See [regeneration](DATA_UPDATE.md).
2. `item_parser.py` matches English copies using exact base names, normalized text, numeric bounds, annotations and advanced range hints. `item_state.py` validates groups, locks and affix limits on imported and generated states. An unsafe import may be inspected but produces no actionable state.
3. `crafting_rules.py` generates alternative actions from an exact item. `guided.py` checks active goals, risk, remaining budget and prices, then returns one-step options for each start.
4. `prices.py` owns the worker-local cache. `prices_ninja.py` normalizes observed rates. Overrides travel with the plan request. The server keeps no player craft history. Requests and JSON exports can contain clipboard text. Do not log them.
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
python build_pools.py --check --compare-ref 113e9d2
git diff --check
```

Install Playwright for testing only. Browser tests start a temporary public WSGI loopback server and use synthetic price inputs.

```sh
python -m pip install "playwright>=1.50,<2"
python -m playwright install chromium
python browser_acceptance.py
```

For a system browser skip the browser download and set `CRAFTPATH_BROWSER` to `msedge` or `chrome`. Set `CRAFTPATH_SHOTS` to an output directory to capture screenshots. CI uses Chrome on Ubuntu. Checks include keyboard navigation, invalid and hostile clipboard text, selection, partial comparison, manual prices, history, export, replanning, bow and quiver examples, scratch starts and the lab. Mobile is emulated.
