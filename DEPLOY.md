# Web release and rollback

**Approval gate**. Render's existing CraftPath web service follows GitHub `main` with automatic deployment enabled when inspected on December 15, 2026. A merge can publish immediately. Wait for successful checks and owner approval of the exact candidate before merging or deploying.

## Prepare

1. Review the PR head, checks, data manifest, attribution, screenshots and [remaining limits](MECHANICS.md). Run [the full checks](DEV_NOTES.md).
2. Record the current successful Render deploy ID and SHA privately. Recheck the connected repo and branch, runtime, build command, automatic deployment and health checks. Install with `python -m pip install -r requirements.txt`. Keep the configured `gunicorn wsgi:app` start command and public WSGI gate. Never add a game session to hosting.
3. Run a public-mode preview with `python -m waitress --listen=127.0.0.1:5068 wsgi:app`. Visit [the preview](http://127.0.0.1:5068/). The POSIX equivalent is `gunicorn wsgi:app --bind 127.0.0.1:5068`.
4. Verify the acceptance checklist below. Confirm approval before publication.

## Migration

Deploy code, static files, templates and schema 2 data from the same commit. No database migration or new secrets are required. Restart workers and reload old browser tabs after exporting any plans. Bundled quotes are ignored. Each worker refreshes on request.

Move pasted-item clients to `/api/parse-item` and `/api/plan`. Anonymous junk counts are rejected. POST requests require JSON. The solver requires explicit model consent. The 0.5 recipes, reveal estimates and unsupported profit scans are gated off. Prior plans do not import automatically. Rebuild desktop separately after packaging verification. The older release binary does not contain this web update.

## After approval only

Merge through GitHub. Watch the existing Render automatic deploy and confirm the deployed SHA matches the merge. If auto-deploy has been disabled, confirm the intended commit before using the existing service's manual deploy control. Avoid duplicate builds. Check [the hosted application](https://craftpath.onrender.com).

- Verify `/`, `/legacy` and `/api/workspace` return 200. Check assets, patch, league and revision.
- Verify `/api/config` reports online mode with authenticated market off. POST empty JSON objects to `/api/set-session` and `/api/price-check/bow` and expect 403 and 503. Never use a real session.
- Import both samples. Verify zero slots on Demon Needle and no removal under default protection. Compare a partial Primed Quiver, paste a synthetic result, check spending and export. Verify the bow DPS display.
- Refresh currency once. Confirm missing rates remain unavailable. Review errors, response times and worker memory without recording clipboard data.

## Roll back

If a production release fails, use Render's rollback control for the recorded successful deploy, verify its commit and repeat the appropriate smoke checks. Review auto-deploy state before further pushes. Submit a reviewed revert of the merge to bring source and hosting back into agreement. Do not rewrite history or delete the service. The prior build contains older game data and needs an accuracy warning.
