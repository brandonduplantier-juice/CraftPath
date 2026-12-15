# CraftPath 1.0 release work

Branch `feature/poe2-1.0-crafting-engine-ui` from clean origin/main 113e9d2, December 15, 2026.
The baseline passed `python test_crafts.py 1` (27 crafts) and `python test_crafts.py` (108 crafts), all method probes green. These probes alone do not validate physical transitions or the probability denominator.
Three open dependency PRs (#2, #3, #4), no open issues found. No separate handoff artifacts located.
Preserve Flask, Python, static assets, WSGI public gate and desktop resource paths.
Render CraftPath tracks main with automatic deploy enabled and start command `gunicorn wsgi:app`.
Do not merge or deploy without owner approval.

## Work in progress

- Regenerate PoB v0.26.0 data, verify source fingerprints and compare eligibility.
- Preserve complete pasted items. Reject uncertainty and impossible states.
- Fix MDP transitions, costs and reachability. Restrict stochastic claims to explicit models.
- Add rules, market quotes, guided planning, history and responsive workspace.
- Verify both acceptance cases, browser flows, bounded and full regression suites and CI.
- Document unsupported combinations, update and rollback before review.
