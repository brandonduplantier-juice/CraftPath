# CraftPath 1.0 release work

Branch `feature/poe2-1.0-crafting-engine-ui` from clean origin/main 113e9d2, December 15, 2026.
The baseline passed `python test_crafts.py 1` (27 crafts) and `python test_crafts.py` (108 crafts), all method probes green. These probes alone do not validate physical transitions or the probability denominator.
Three open dependency PRs (#2, #3, #4), no open issues found. No separate handoff artifacts located.
Preserve Flask, Python, static assets, WSGI public gate and desktop resource paths.
Render CraftPath tracks main with automatic deploy enabled and start command `gunicorn wsgi:app`.
Do not merge or deploy without owner approval.

## Implementation and evidence

Review is tracked in [PR #5](https://github.com/brandonduplantier-juice/CraftPath/pull/5). The executable revision and browser evidence at 686e59a passed [GitHub validation](https://github.com/brandonduplantier-juice/CraftPath/actions/runs/49651900691). Recheck the latest PR head before release.

| Area | Result |
| --- | --- |
| Game catalog | PoB2 v0.26.0, 3d6df1a6600976d50131baa5698e606f31e51db5. Checked online regeneration and offline source comparison to 113e9d2. 1,510 names, 67 ordinary pools, 10,279 eligible pool rows. Bow 144, quiver 97. |
| Import | Exact names, rolled values, flags, implicit separation, ambiguous and corrupted guards. Demo quiver matched 3/3 occupied with zero open. |
| Engine | Ordered tags, losing tiers, slot and removal checks, proper cyclic policies, exact synthetic cases and fixed-seed simulation. Real odds unavailable. |
| Prices | December 15 live exchange probe returned 53 normalized rates. Scout returned non-JSON. Manual rates, stale exclusion and throttling tested. |
| Guided planner | Conditional first actions, protection, constraints, comparison, paste/replan and private export. No guaranteed total-cost optimization. |
| Local checks | Python 3.13 isolated install passed dependency compatibility. pip-audit reported no known vulnerabilities in resolved requirements. 49 unit tests, bounded 27 and full 108 crafts with method probes passed. |
| Performance | Flask test client with two warmups then 30 plans per sample. Quiver median 5.32 ms and p95 6.68 ms. Bow median 8.64 ms and p95 12.19 ms. Local timings exclude browser and network. |
| UI | Edge Chromium acceptance passed at 1440, 768 and 390 CSS px. Additional visual checks at 320 and 1024. Axe default checks found no violations in six desktop and two mobile views. These checks do not establish full WCAG conformance. |
| Preview | Waitress on loopback, public WSGI mode. Home returned 200, hosted trade disabled, refresh succeeded. No production deploy, release tag or merge. |

[Desktop](docs/screenshots/item-1440.png) · [Strategy comparison](docs/screenshots/comparison-1440.png) · [Mobile execution](docs/screenshots/execute-390.png) · [Mobile bow](docs/screenshots/bow-390.png). All screenshot prices are test inputs.

## Remaining work and boundaries

### Independent release review, December 15, 2026

- Reviewed PR head `d0ed705` and independently confirmed its 49 unit tests and 108 crafting regressions. GitHub logs confirm the 49-unit/27-craft and three-width browser checks on that head.
- Found a release blocker those tests encoded: Crimson Iron was suggested for the level-82 Demon Needle fixture. GGG's live Full Release tooltips cap Crimson Iron, Scarlet Hide and Vermilion Gold at item level 64.
- Added shared basic-material caps, boundary cases at 64/65/82, an explicit rejection even with risk consent and cheap prices, and blocked-action explanations. Greater/Perfect mark execution is withheld until full usage eligibility is verified; drop levels are not usage limits.
- Reworked the browser acceptance flow to finish a partial Primed Quiver with an ordinary Exalted Orb, then account for the starting-item purchase and replan from the actual pasted result. No modifier roll is guaranteed.
- The corrected code passed 51 unit tests and all 108 crafting regressions locally, including every method-reachability probe. The updated browser flow still requires the new GitHub CI run before publication.
- Earlier comparison and mobile execution screenshots depict the pre-review Crimson route. They are historical interface evidence, not current crafting instructions. Regenerate with `CRAFTPATH_SHOTS` when reviewing the corrected build.
- Local browser replay is unavailable in this review environment: the system Chromium wrapper has no binary and the Playwright browser download was denied. Recheck the new GitHub browser job before publication. No merge or deployment was performed.

- Review [unsupported mechanics](MECHANICS.md) and [catalog limitations](DATA_UPDATE.md) before approving the scoped web build. Probabilities for real gameplay, automatic live listing discovery, full multistep optimization, all specialty interactions and character-specific DPS remain unresolved.
- Desktop packaging, signed-in trade, physical devices, assistive technology, production load and post-deploy smoke checks were not run. The active website still serves the prior build.
- Review current CI for the exact head. After explicit owner approval, follow [release and rollback](DEPLOY.md). No branch protection or hosting settings were changed.
