# Web release and rollback

**Approval gate**. Render's existing CraftPath web service follows GitHub `main` with automatic deployment enabled when inspected on December 15, 2026. A merge can publish immediately. Wait for successful checks and owner approval of the exact candidate before merging or deploying.

## Prepare

1. Review the PR head, checks, data manifest, attribution, screenshots and [remaining limits](MECHANICS.md). Run [the full checks](DEV_NOTES.md).
2. Record the current successful Render deploy ID and SHA privately. Recheck the connected repo and branch, runtime, build command, automatic deployment and health checks. Install with `python -m pip install -r requirements.txt`. Keep the configured `gunicorn wsgi:app` start command and public WSGI gate. Never add a game session to hosting.
3. Run a public-mode preview with `python -m waitress --listen=127.0.0.1:5068 wsgi:app`. Visit [the preview](http://127.0.0.1:5068/). The POSIX equivalent is `gunicorn wsgi:app --bind 127.0.0.1:5068`.
4. Verify the acceptance checklist below. Confirm approval before publication.

## Migration

Deploy code, static files, templates and schema 2 data from the same commit. No database migration or new secrets are required. Restart workers and reload old browser tabs after exporting any plans. Unversioned bundled quotes are ignored. A validated versioned exchange snapshot can be shared by workers and `python prices.py`; it retains its original expiry. `CRAFTPATH_PRICE_CACHE` can select a writable shared path. A cache write failure preserves the in-memory observation and reports that it was not shared.

Move pasted-item clients to `/api/parse-item` and `/api/plan`. Anonymous junk counts are rejected. POST requests require JSON. The solver requires explicit model consent and validates exact owned-item state. The 0.5 guide corpus is available again as historical reference through `/api/build-guides` and `/guides`; its prices and steps are not current executable advice. Current goal templates and reference catalogs are exposed through `/api/library`. Unverified reveal estimates and profit scans remain withheld. Prior plans do not import automatically. Rebuild desktop separately after packaging verification. The older release binary does not contain this web update.

## After approval only

Merge through GitHub. Watch the existing Render automatic deploy and confirm the deployed SHA matches the merge. If auto-deploy has been disabled, confirm the intended commit before using the existing service's manual deploy control. Avoid duplicate builds. Check [the hosted application](https://craftpath.onrender.com).

- Verify `/`, `/equipment`, `/guides`, `/methods`, `/lab`, `/legacy`, `/api/workspace` and `/api/library` return 200. Check navigation, assets, patch, league and revision.
- Verify `/api/config` reports online mode with authenticated market off. POST empty JSON objects to `/api/set-session` and `/api/price-check/bow` and expect 403 and 503. Never use a real session.
- Follow non-bow templates into the planner, including armour, a ring, a caster weapon and an offhand. Verify that each retains its own base and goals. Open ordinary and desecrated modifiers, class/slot/budget guides and method/material references. Confirm archived guides are labeled historical and unavailable bases are not offered as executable crafts.
- Import the regression samples. Verify zero slots on Demon Needle and no removal under default protection. Compare a partial item, paste a synthetic result, check spending and export. Verify complete and partial weapon DPS handling.
- Run a fresh probability scenario and an owned-item scenario. Check model consent, starting state, selected goals, failed-roll branches and search-scope disclosure. A conditional estimate is not a verified in-game price or probability.
- Refresh currency once. Confirm missing rates remain unavailable. Review errors, response times and worker memory without recording clipboard data.

## Roll back

If a production release fails, use Render's rollback control for the recorded successful deploy, verify its commit and repeat the appropriate smoke checks. Review auto-deploy state before further pushes. Submit a reviewed revert of the merge to bring source and hosting back into agreement. Do not rewrite history or delete the service. The prior build contains older game data and needs an accuracy warning.
