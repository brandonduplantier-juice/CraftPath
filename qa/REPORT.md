# CraftPath 1.0 release audit | 15 December 2026

**Hold publication.** The level-82 quiver correction works and every available pool completed its simulated journey. A retry can still double the ledger after a malformed response. The UI can carry payments into another currency and present expired prices or an older budget as current. Incorrect Magic capacities and unsafe imports can lead to invalid actions or false completion.

[Candidate PR #5](https://github.com/brandonduplantier-juice/CraftPath/pull/5) · [Draft audit PR #6](https://github.com/brandonduplantier-juice/CraftPath/pull/6) · [CI checks](https://github.com/brandonduplantier-juice/CraftPath/pull/6/checks) · [Machine summary](summary.json) · [Mechanics and evidence](rules/mechanics.md)

## What this means for your items

**Demon Needle, Serrated Quiver, item level 82.** The example matches six explicit rolls, three per side. It is missing explicit attack speed for the Ice Shot preset. The implicit on an alternative Primed Quiver does not satisfy that explicit goal. With protection intact, the planner holds modification and offers comparison. It rejects Crimson Iron in all eight bypass scenarios. The [official item tooltips](https://pathofexile2.com/fullrelease#conquerors) set a maximum **item** level of 64 for all three basic materials. All three pass 63, 64 and 65 controls. Higher marks remain withheld. Even if mana on kill is expendable, a suffix-steered random loss could remove +1 projectile skills or critical chance. The tested Greater Essence of Battle route can give Magic quivers accuracy. It cannot force the requested speed.

**Physical bow and 100 Divine.** Winter Flight, the synthetic Warmonger Bow, meets the preset required tiers. Its complete properties give 367.08 physical and 444.36 total weapon DPS. Neither quantity predicts Ice Shot or Snipe character damage. An inconsistent advanced paste can be promoted to a stronger tier, and a missing physical property can yield a plausible-looking 77.28 total. Use the tool for provisional inspection. Check both endpoints and all displayed properties manually before relying on a comparison.

A 100-Divine budget can constrain first commitments when rates and asks are known. It cannot establish completion odds, resale value, fair purchase price or which route is cheapest. In one controlled partial example, 20 Divine for entry and 0.01 for the action became 20.01 spent once. A second action brought that to 20.02. The fixture intentionally supplied successful outcomes. **No spending recommendation follows.**

## Scope and evidence

The tested release is [`caa8c5d50ffc9f620da6b043db386de955ae73e7`](https://github.com/brandonduplantier-juice/CraftPath/commit/caa8c5d50ffc9f620da6b043db386de955ae73e7) on `feature/poe2-1.0-crafting-engine-ui`, tree `9c0fd130cd371b7eb1bea3786891df08a14e8cd5`. The QA worktree is `test/craftpath-release-validation-2026-12-15`. Only QA files and the dedicated validation workflow differ. No production edits, regenerated dataset, game interaction, authenticated trade, merge, deployment or hosting change.

- [Data](../data/provenance.json) is PoB2 v0.26.0, `3d6df1a6600976d50131baa5698e606f31e51db5`, 1.0 export, reviewed through 1.0.0b Hotfix 2. The newer [GGG Hotfix 3](https://pathofexile2.com/en/community/post/10735) concerns Burning Monolith Atlas completion. No corresponding crafting change was identified. The launch bench rename is still missing in one instruction.
- [Environment](logs/environment.log) was Windows 11 x64 build 26300, Python 3.13.17 in a clean environment, [frozen dependencies](logs/dependencies.txt) including Flask 3.1.3, NumPy 2.5.5 and Playwright 1.60.0. Public `wsgi:app` forces hosted restrictions. Browser tests use temporary loopback servers. API/performance tests use the WSGI client.
- English fixtures include a reconstructed example from the supplied quiver description and synthetic trade, clipboard and malformed texts. No raw authenticated or newly copied live items were available. Independently parsed PoB inputs establish eligibility in that export. They do not establish drop availability, real selection probabilities or item prices. See [source confidence and exact fields](rules/mechanics.md) and [extraction notes](inventory/README.md).
- [Baseline commands, exit codes and durations](logs/baseline.json) were captured before expanding coverage. All passed. Compilation covered 40 tracked Python files. [pip check](logs/pip.log), [51/51 unit tests](logs/unit.log), [27/27 bounded crafts](logs/bounded.log), [108/108 full crafts](logs/full.log), [data comparison against 113e9d2](logs/data.log) and [3/3 browser widths](logs/browser.log) each returned 0. Both craft runs sample 27 bases. Do not add those two counts as independent coverage. [pip-audit 2.10.1](logs/dependency-audit.log) reported no known vulnerabilities for the frozen environment on this date. It cannot guarantee security.

## Results

Each row counts parameterized checks in its named harness. Repeated symptoms can share a cause. These numbers are not unique defects, probabilities, or evidence of game success.

| Primary harness | Discovered | Attempted | Passed | Failed | Blocked | Not run |
|---|---:|---:|---:|---:|---:|---:|
| [Inventory API](inventory/results/api.json) | 6,163 | 6,163 | 6,092 | 71 | 0 | 0 |
| [Pool browser walks](inventory/results/browser.json) | 67 | 67 | 67 | 0 | 0 | 0 |
| [Additional transformed-base warning](inventory/results/transformed-warning.png) | 1 | 1 | 0 | 1 | 0 | 0 |
| [Operation and rule checks](rules/results.json) | 5,352 | 5,352 | 5,330 | 22 | 0 | 0 |
| [Public API, input, prices, math, mutations and timing](core/results.json) | 173 | 173 | 161 | 12 | 0 | 0 |
| [Edge UI and fault cases](journey/results.json) | 43 | 43 | 36 | 7 | 0 | 0 |
| **Primary cases** | **11,799** | **11,799** | **11,686** | **113** | **0** | **0** |

The 113 failures map to 20 tracked issues. J08 is an additional visual observation. The B3 supplemental browser failure corroborates the same API finding. Independent repeat runs are excluded from this total. Full Chrome on Windows reproduced 36 passes and seven failures. Firefox and WebKit passed nine sampled cases each, 34 of 43 not run per engine. [Separate 2× pointer checks](logs/pointer.log) passed on both Chromium channels. Baseline checks, online probes and manual observations are also outside the total.

### Item and operation coverage

- [All 1,510 exact names](inventory/results/items.json) passed metadata, create and import checks individually. 1,438 positive names and 72 withheld names (17 ambiguous, three variant-dependent, 52 unconfirmed). All 72 also withheld plans. [334 reference names](inventory/results/reference.json) had separate rejection checks.
- [All 67 pools](inventory/results/pools.json) were inspected. **63/63 supported** completed a Normal → Magic → Rare → Rare path by API and in a browser, including spending, protection and JSON history download in the UI. One representative per pool. The other exact names were checked via API. No supported pool missed its positive journey. All 63 also faced full, risk, group, impossible, crafted, fractured, desecrated and pending-mark probes. The four remaining pools, Claw, Flail, One Hand Axe and Two Hand Axe, passed guided restrictions only. Their experimental API calls failed the same restriction.
- The 10,279 ordinary pool memberships include 9,695 on supported pools swept over levels 1–100. There were 3,104 supported-pool material entries checked and 201 unconfirmed-pool entries excluded from execution. Of 106 distinct listed materials on the supported pools, 100 received affirmative checks, six higher marks only negative tests. Operation tests comprise 4,180/4,193 positive checks and 1,150/1,159 restriction checks. This counts candidate and reference behavior separately from actual workflows. [Detailed coverage and fixtures](rules/README.md).
- The [inventory findings](inventory/README.md) identify 728 unsupported claims among 4,428 Essence grade entries across 66 pools, including 695 of 4,179 on supported pools. This is API metadata. No guided instruction to use one of those invalid grades was seen.

### Failures, recovery and timing

All six requested transaction cases passed. Validation rejection, timeout, cancellation, disconnect and a late response preserved the export and draft before retry. Double submission committed once. A seventh fault, a wrong-shaped successful response, broke atomicity. All thirteen independent edits invalidated the displayed old action when recomputed. Expiry without navigation, an unsent draft and export before recomputation exposed additional problems.

The [browser report](journey/README.md) includes keyboard navigation, reduced motion, forced colors, dialogs, touch and zoom emulation. Edge and Chrome each ran 24 axe scans with zero reported violations and unresolved contrast nodes. Computed colors still revealed a 2.382:1 field edge. Visual review also found an obsolete alert. [Desktop](journey/shots/compare-1440.png) · [Tablet](journey/shots/goals-768.png) · [Mobile](journey/shots/execute-390.png) · [320 px](journey/shots/rates-320.png) · [Bow](journey/shots/bow-390.png) · [Expired quote](journey/shots/expired-1440.png) · [Malformed response](journey/shots/malformed-1440.png)

[Core tests](core/README.md) passed 33/33 API, 16/20 paste, 4/8 DPS, 29/31 price, 37/39 budget, 34/34 mathematical, 3/3 mutation and 5/5 responsiveness checks. A [live public currency feed smoke test](logs/provider.json) returned 53 rates including identity. Quote failure, staleness and league mismatch tests used isolated simulated responses. Observed market availability is time-specific.

The independent model oracle included losing tiers and exact sequential draws. The synthetic restart model cost 22 in expectation. A 100,000-trial simulation gave 21.91565, with approximate 95% interval 21.777–22.054 for the mean. Removing the ceiling, relaxing the slot check or omitting the losing tier each broke its corresponding test in an isolated process. No mutant survived. No real-game completion odds were inferred.

| Warm local WSGI batch | Requests | Median ms | p95 ms | Maximum ms |
|---|---:|---:|---:|---:|
| Quiver and partial | 20 | 7.48 | 9.17 | 14.21 |
| Bow preset | 20 | 12.20 | 15.88 | 16.90 |
| 512 overrides | 6 | 6.86 | 8.72 | 8.72 |
| Three-target solve | 6 | 14.27 | 17.51 | 17.51 |
| Mixed, four threads | 16 | 19.96 | 53.64 | 53.64 |

No hangs. Of 68 requests, 67 returned HTTP 200. One competing solve received the designed 429 limited response. The default solver budget is 5 seconds, 512 non-goal states, 60,000 transitions and 200 iterations. These are local measurements with small samples and a warm process. They provide no production capacity estimate.

## Fixes in release order

The linked dossiers give per-ID input, expected and actual outcomes, source locations, likely cause and confidence, publication impact, repair and executable regression.

| Order | Severity and scope | Change and proof required |
|---|---|---|
| 1 | High J06, J02 and medium J03 · hold | Validate the full response before committing. Bind drafts and exports to the item, action, currency and input version. [Replay malformed, pending and stale_export](journey/README.md). A retry must record exactly once and exports must match the displayed budget or identify a previous plan. |
| 2 | High J01 · hold | Expire the cost where it is used, including execution and export. Retain independent manual rates. [Replay expire](journey/README.md) past 900 seconds. |
| 3 | High C-01, C-02, C-03 and D1 · hold | Apply rarity-specific slot changes and reject ambiguous modifier origins, locks, orphan annotations and malformed item levels. [Repeat Dusk, Iron Ring and Breach cases](rules/README.md) plus [paste regressions](core/README.md). Withhold unresolved limits. |
| 4 | High C-05 and D2 · hold | Require consistent endpoints, complete properties and unconditional APS before declaring tier or total. [Replay advanced endpoints](rules/README.md) and [all eight DPS cases](core/README.md). |
| 5 | Medium B1, B2 · affected API claims blocked | Calculate reach per grade and eligible source. Gate experimental availability. [Repeat 67 metadata checks and four direct unsupported calls](inventory/README.md). |
| 6 | Medium D3, D4, J07 and low J04 | Use one decimal convention, reject explicit league contradictions, present per-route provenance. [Retest exact and just-short costs](core/README.md), [tiny payments and mixed sources](journey/README.md). |
| 7 | Medium J05 and low J08, C-04, B3, D5 | Improve [field contrast and error clearing](journey/README.md), use the [current bench name](rules/README.md), [transformed metadata](inventory/README.md) and [confirm competing base headers](core/README.md). |

### Harness corrections, exclusions and open questions

The old passing suite sampled 27 bases and did not independently establish all game rules. The previous ceiling issue was addressed on the candidate. The audit fixtures use independent tooltip limits. During test development an incorrect blanket quiver Essence expectation was corrected from the Battle tooltip and mapping. Other corrections concerned split API fields, duplicate test IDs, wait timing, screenshot position, viewport coordinates and selecting the latest patch. See the four linked dossiers. No production assertion was suppressed.

The separate [mechanics matrix](rules/mechanics.md) marks unresolved higher marks, Flux, Bloodmarks, Verisium conversions, Alloy combinations, reveals and rune changes. No execution credit was given. Before widening support, obtain full restrictions, rules for extreme Magic deltas and Perfect Essence victim selection, actual advanced pastes for legacy Breach, special items and conditional bow properties, and independently validated spawn weights. Authenticated listings, manual in-game confirmation, physical devices and screen-reader use remain outside these runs. No primary local test was environment-blocked. Optional future work includes native assistive-technology testing and a consented corpus of real clipboard samples.

## Repeat and verify

From the QA checkout in a clean virtual environment, use the frozen dependencies on matching Windows or install the project requirements and Playwright 1.60.0. Set `CRAFTPATH_BROWSER` to `msedge` or `chrome`. Use axe-core 4.14.0 with the [pinned hash and browser instructions](journey/README.md). The [workflow](../.github/workflows/qa-candidate.yml) sets isolated output locations. For an unmodified evidence folder set `QA_INVENTORY_OUT` and `JOURNEY_OUT` to fresh scratch directories. Run each independent command even after a failed assertion.

```sh
git diff --exit-code caa8c5d50ffc9f620da6b043db386de955ae73e7 HEAD -- . ':(exclude)qa/**' ':(exclude).github/workflows/qa-candidate.yml'
python -m pip check
python -m unittest discover -v
python test_crafts.py 1
python test_crafts.py
python build_pools.py --check --compare-ref 113e9d2070eb41be56647fdaad7da322c04c585c
python browser_acceptance.py
uvx pip-audit --progress-spinner off -r qa/logs/dependencies.txt
python -m qa.inventory.run
python -m qa.inventory.warning
python -m qa.rules.run --output rules-local.json
python -m qa.core.run --output core-local.json
python -m qa.journey.run
python -m qa.journey.pointer
```

The [first independent CI run](https://github.com/brandonduplantier-juice/CraftPath/actions/runs/49668416485) reproduced the principal failures. Its zoom pointer attempt was blocked and its inventory lacked 74 later checks. [Original CI](https://github.com/brandonduplantier-juice/CraftPath/actions/runs/49668417041) passed. Consult [PR #6 checks](https://github.com/brandonduplantier-juice/CraftPath/pull/6/checks) for the final rerun with the additional checks. The four expanded jobs intentionally return failure on unmet criteria. Rollback of this audit consists of closing the draft without merging. No release state needs restoration.
