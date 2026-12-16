# Phase B · Catalog and complete guided workflows

Tested application `caa8c5d50ffc9f620da6b043db386de955ae73e7` on 2026-12-15 with the public `wsgi:app` entry, Windows, Python 3.13, Playwright and headless Edge 159.0.4402.55 at 1440 × 960 CSS pixels. The harness checks the tracked application tree against the candidate when run from a QA commit. No game interaction, real purchases, live listings or account data were used.

**Every supported pool completed a simulated guided craft.** This does not validate live league availability for every catalog record, the likelihood of these outcomes or the cost of achieving them. Three additional checks identified API consistency and warning issues. The two endpoint issues affect clients consuming API results directly. Neither appeared as a bad action in the tested guided browser workflows.

## Reproduce

From the repository root, install the project requirements and Playwright with an available Chromium channel. Use `CRAFTPATH_BROWSER=msedge` locally on this Windows host or `chrome` in the CI environment. Set `QA_INVENTORY_OUT` to a fresh output directory for each run to avoid replacing the saved matrices. Python assertions must be enabled.

```sh
python -m qa.inventory.run
python -m qa.inventory.run --only api --pool bow
python -m qa.inventory.run --only browser --pool crossbow_cannon
python -m qa.inventory.warning
```

The first command runs the API and browser tests, continuing after individual failures. The scoped examples run only that pool and its names plus shared index checks. The last command captures the supplemental B3 visual regression against the candidate. Both the combined audit and the supplemental regression return exit 1 when the recorded defects recur. The supplemental screenshot is outside the per-pool browser count.

## Coverage

All listed rows were attempted with zero blocked or skipped within their own scope. The same item can appear in several rows. The machine-readable [API summary](results/api.json) contains 6,163 parameterized checks, 6,092 passes and 71 failures, including the three repeated issue patterns below. Count each pool once for workflow coverage.

| Scope | Attempted / discovered | Pass | Fail | Evidence |
|---|---:|---:|---:|---|
| Metadata, class, assignment and workspace visibility per exact name | 1,510 / 1,510 | 1,510 | 0 | [Items](results/items.json), 1,539 distinct source IDs including variant rows |
| Create and import separately for available names, including implicit lines and slot deltas | 1,438 / 1,438 each | 1,438 each | 0 | Synthetic Normal, item level 82 |
| Create, import and withholding of plans for restricted names | 72 / 72 each | 72 each | 0 | 17 ambiguous, three variant-dependent amulets, 52 unconfirmed |
| Excluded reference names | 334 / 334 | 334 | 0 | [Reference](results/reference.json), 332 exact names rejected for create and import, two shared names tested with Unique rarity, 371 total source IDs |
| Catalog IDs and pool metadata through API | 67 / 67 | 67 | 0 | [Pools](results/pools.json), 10,279 ordinary and 960 lord-specific pool memberships |
| Positive workflows over API | 63 / 63 | 63 | 0 | [Pools](results/pools.json) |
| Positive workflows in real browser through exported JSON | 63 / 63 | 63 | 0 | [Browser](results/browser.json), [bow](results/bow.png), [Cannon](results/crossbow_cannon.png) |
| Full protected, full with risk, blocked group, fractured, impossible, crafted, desecrated and pending mark | 63 / 63 each | 63 each | 0 | Eight separate probes per supported pool |
| Guided unconfirmed pool restriction over API and in browser | 4 / 4 each | 4 each | 0 | Claw, flail, one-hand axe and two-hand axe. No positive craft credited |
| Full items on supported nonstandard slot bases | 10 / 10 | 10 | 0 | Dusk, Gloam, Penumbra, Tenebrous rings and amulets, Distorted and Twisted amulets |
| Transformed-base acquisition warning | 506 / 506 | 505 | 1 | B3. Nine additional transformed names are ambiguous and deliberately blocked |
| Per-pool Essence metadata consistency | 67 / 67 | 1 | 66 | B1. Claw correctly lists zero tiers. Every one of the 66 pools listing tiers has at least one discrepancy |
| Direct lab restriction on unconfirmed pools | 4 / 4 | 0 | 4 | B2 |
| Quiver Essence positive and negative controls as one case | 1 / 1 | 1 | 0 | Accuracy, attack speed and bow damage controls |
| Combined inventory and retired-token guards | 1 / 1 | 1 | 0 | Empty legacy shield_int and shield_dex_int files have no supported base and correctly return 404 |

No supported pool missed the guided journey. All seven attribute combinations appeared for each of boots, gloves, helmets and body armour. Ring-compatible body armour has a separate pool. Checks include all four shield classes, foci, trap tools, the separate ordinary and Cannon crossbows and all six pools each for wands and staves. The exact names, class, goals, method registry and per-scenario statuses are in the linked matrices. Full browser workflows used one exact representative per pool. The remaining exact names went through the API inventory tests only.

## Fixture provenance and limits

[freeze.py](freeze.py) independently parses the raw, pinned [PoB2 v0.26.0 export](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/tree/3d6df1a6600976d50131baa5698e606f31e51db5/src/Data). It checks each input against the LF-normalized SHA-256 manifest, without importing project extractors or executing Lua. It projects metadata, resolves ordered base tags for each distinct set and verifies that each set assigned to the same token yields identical ordinary and lord-specific memberships. Frozen hashes cover equipment records, excluded IDs, ordinary row identities, sides, groups, minimum levels, affix names and lines, lord-specific IDs, 762 Essence class mappings and 121 resolved effect definitions. The fixtures additionally retain scenario lines and per-class forced ceilings. The underlying game data and [upstream credits](../../data/POB_LICENSE.txt) apply. To independently regenerate a comparison file, supply the pinned checkout containing `src/Data` and `LICENSE.md`.

```sh
python -m qa.inventory.freeze /path/to/pinned-pob comparison.json
```

Compare decoded JSON to [expected.json](expected.json). UI labels, class aliases, availability policy, exclusion categories and tier naming are application contracts inferred from the documented scope. The claims below about extracted eligibility use upstream evidence. Catalog visibility does not establish current drop availability.

| Rule checked on 2026-12-15 | Source observation | Expectation and confidence |
|---|---|---|
| Ordered eligibility | [Item.lua lines 1940–1956](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/3d6df1a6600976d50131baa5698e606f31e51db5/src/Classes/Item.lua#L1940-L1956) assigns `weight = mod.weightVal[i]` and then `break` | First matching tag wins even for zero. High for this export, no measured spawn probabilities |
| Bow flat physical Essence tiers | [Essence.lua](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/3d6df1a6600976d50131baa5698e606f31e51db5/src/Data/Essence.lua) maps ordinary Abrasion on Bow to `LocalAddedPhysicalDamage5`, Greater to `LocalAddedPhysicalDamage7` | Ordinary cannot guarantee the higher row. High for extracted ID mappings |
| Quiver accuracy | [Greater Essence of Battle tooltip](https://poe2db.tw/us/Greater_Essence_of_Battle) reads “Martial Weapon, Gloves or Quiver: +(237—346) to Accuracy Rating” and [Essence.lua](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/3d6df1a6600976d50131baa5698e606f31e51db5/src/Data/Essence.lua) supplies `IncreasedAccuracy7` | Consistent secondary tooltip and extracted mapping for this Magic quiver. No general Essence or attack-speed inference |
| Special slot deltas and transformation | [Ring](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/3d6df1a6600976d50131baa5698e606f31e51db5/src/Data/Bases/ring.lua), [amulet](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/3d6df1a6600976d50131baa5698e606f31e51db5/src/Data/Bases/amulet.lua) and [body](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/3d6df1a6600976d50131baa5698e606f31e51db5/src/Data/Bases/body.lua) show Dusk's `+1 Prefix Modifier allowed`, `-1 Suffix Modifier allowed` and the Runefather's record has `runeforged = true` | Apply signed Rare deltas to normal Rare capacity. Use transformed metadata for acquisition warnings. Extracted data plus application contract |

[cases.py](cases.py) constructs minimal English synthetic copies from the frozen scenario rows and the independently hash-checked base implicit text. The three required goals are attainable on the class under the export. The test uses one specific hit branch per action. It buys a Normal base for 2 Ex, then submits a Magic prefix after Transmutation, a Rare with an added suffix after Regal, and a third explicit after Exalted. Each step costs a synthetic 1 Ex. The UI records 3, 1 and 1 Ex, leaves 95 of 100 Ex, preserves the exact before/after copies and protections, and exports three history entries. The stateless API exercises the same spends and pasted replans. History download is a browser feature. No special odds, live prices or currency refresh were used.

The separate flag probes attach crafted, fractured, desecrated or pending-mark labels to controlled ordinary lines to test recognition, locks and occupancy. They establish no live acquisition path for that combination. The pinned equipment requirement is separate from synthetic item level 82, currency usage limits, modifier minimum level and drop level. Special-effect legality and currency interactions need the mechanics suite.

## Findings in suggested implementation order

### B1 · Medium · Public API advertises unavailable Essence tiers

**Impact.** A client filtering goals by `essence_tiers` can choose a currency grade that cannot deliver the target. Across 4,428 advertised pool/modifier/tier combinations, 604 exceeded the highest resolved forced level of that grade and 124 depended solely on a source missing from the guided registry. This affects 728 claims in 66 pools, including 695 of 4,179 claims across the 63 supported pools. The remaining claims cleared this necessary check only. Guided execution of an incorrect Essence was not observed. This is a release blocker for clients relying on these fields, a nonblocking API correction for the scoped guided journey.

**Reproduce.** Run `python -m qa.inventory.run --only api --pool bow` and inspect `GET /api/mods/bow`. The prefix `LocalAddedPhysicalDamage7` at modifier level 60 advertises both normal and greater. The normal category reaches only row 5, level 46, so only greater should qualify. For `--pool quiver`, inspect the five normal-tier `DamageWithBows` entries. The source is Hysteria, excluded from the guided registry. The separate Magic quiver test correctly exposes only Greater Essence of Battle for accuracy. [Pool evidence](results/pools.json) lists every discrepant ID and tier.

**Cause and fix.** High confidence. [app.py lines 252–273](../../app.py#L252-L273) computes a group-wide maximum then emits every category in the group, including withheld sources. Match side, group and effect first, then filter by supported source and compute reach per category. Keep the grade ceiling regression and Magic quiver controls. Recheck aliases, corruption-only and display-only sources.

### B2 · Medium · Experimental endpoint bypasses league availability

**Impact.** A direct caller gets numeric estimates and action instructions for all four unconfirmed pools. The browser and guided planner correctly withhold them. Treat as a blocker for advertising the endpoint as league-filtered. No block specific to the tested guided interface.

**Reproduce.** Run `python -m qa.inventory.run --only api --pool claw`. POST this JSON to `/api/solve`, substituting `flail`, `one_hand_axe` or `two_hand_axe` for the other cases.

```json
{"base":"claw","prefixes":["LocalIncreasedPhysicalDamagePercent1"],"item_level":82,"prices":{"White Base":1,"Orb of Transmutation":1},"experimental":true}
```

Expected an explicit unconfirmed-availability rejection without steps. The [actual responses](results/api.json) report success and a cost near 35 Ex for claw and the axes, 37 Ex for flail, under a hypothetical model. These are diagnostic outputs only.

**Cause and fix.** High confidence. [app.py lines 495–504](../../app.py#L495-L504) validates class existence while the [lab UI](../../static/sandbox.js#L104) and [guided planner](../../guided.py#L182) also check availability. Apply that check server-side before invoking the solver and retain all four direct API regressions.

### B3 · Low · Missing transformed-base warning

**Impact.** One of 506 eligible transformed names silently omits the acquisition and conversion-cost boundary. The app still shows base-only pricing and gives no conversion recipe. This is a nonblocking usability issue.

**Reproduce.** Run `python -m qa.inventory.warning`. Create Runefather's Grasping Mail at item level 82, choose `IncreasedLife1`, set a base price of 2 Ex and Transmutation to 1 Ex, and compare. Expected a warning to acquire the already transformed base with conversion excluded. The [rendered comparison](results/transformed-warning.png) has no such warning. The API equivalent is in `python -m qa.inventory.run --only api --pool body_str_dex_int_ring`.

**Cause and fix.** High confidence. [guided.py line 199](../../guided.py#L199) checks an English name prefix. Use verified Verisium target IDs and transformation tags. Maintain coverage for Runeforged Morning Star, whose ID indicates a Verisium base even though its tag list lacks `runeforged`. Keep the 506-name regression and the annotated comparison.

## Harness corrections

An initial harness assumption excluded all quiver Essences. The full Battle tooltip and pinned mapping disproved it. The harness now requires the specific supported accuracy action and rejects the unverified attack-speed and withheld Hysteria routes. The independent extraction also stopped creating synthetic empty mapping keys for classes without an Essence. The audit added separate direct-solver, forced-tier, shared-Unique, transformed-warning and per-restricted-name probes. No application behavior changed. Delete only these QA additions to roll back this audit coverage.
