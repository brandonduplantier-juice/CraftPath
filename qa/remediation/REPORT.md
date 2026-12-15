# CraftPath release remediation · December 15, 2026

**Recommendation — clear the original defect hold for the repaired guided planner only.** Require owner review and passing checks on the actual release integration before publication. The original release head still has the defects. Keep experimental odds opt-in and unsupported operations disabled. No merge, deployment, live trade or game action took place.

[Repair PR #7](https://github.com/brandonduplantier-juice/CraftPath/pull/7) targets [release PR #5](https://github.com/brandonduplantier-juice/CraftPath/pull/5). Its branch `fix/craftpath-audit-remediation-2026-12-15` descends from [QA PR #6](https://github.com/brandonduplantier-juice/CraftPath/pull/6), commit `462a9754cd26a42c59bc217e698aa155da268acb`, which already contains the audited release. The [original report](https://github.com/brandonduplantier-juice/CraftPath/blob/462a975/qa/REPORT.md), [counts](https://github.com/brandonduplantier-juice/CraftPath/blob/462a975/qa/summary.json), failing rows, captures, independent inputs and credits are preserved. The historical HOLD verdict applies to `caa8c5d50ffc9f620da6b043db386de955ae73e7`, tree `9c0fd130cd371b7eb1bea3786891df08a14e8cd5`.

## What changed for a 100 Divine plan

**Demon Needle.** The level-82 Serrated Quiver has three prefixes and three suffixes. A seventh explicit is invalid. Protect projectile skill levels and any other rolls you intend to keep. Making mana on kill expendable does not let you choose it as the random loss. The other suffixes include critical chance and +1 projectile skills. No tested path guarantees attack speed. Keep the item or compare a pasted partial Primed Quiver with the explicit speed and skill levels already present. Its attack-speed implicit is separate. Greater Battle targets accuracy. Basic Forgemarks stop at item level 64. All eight level-82 risk, odds and sacrifice combinations were denied.

**Physical bow.** Check the base and class, flat physical rolls, increased physical damage, speed, open slots and protected rows. The complete fixture gives 367.08 physical and 444.36 total displayed weapon DPS. Missing physical damage on this bow leaves only a verified 77.28 elemental subtotal. Compare actual Ice Shot or Snipe performance in a character model. A displayed weapon total cannot establish skill damage.

**Cost.** A synthetic 20 Divine acquisition and 0.01 Divine first action make a 20.01 opening commitment. Record both once if paid. That leaves 79.99 of 100. Reducing the budget to 21 leaves 0.99. This verifies the ledger arithmetic and what the supplied prices can cover today. It does not establish a fair ask, a guaranteed outcome, true roll weights, remaining attempts, completion probability or finishing cost. No live listings or actual payments were used.

## Findings and regressions

The evidence column describes passing assertions. The suite references below link to executable cases. A restriction is a tested refusal to issue unsupported advice. C-04 corrects an audit conclusion. C-01 combines a verified defect with a narrower unresolved rule.

| ID | Outcome | Root cause and repair | Regression and evidence |
|---|---|---|---|
| J06 | Fixed | Any JSON success could install spending before render. Validate nested item, DPS, quote, action and strategy shapes and amounts, prepare detached panels, restore old nodes on error, then commit. | `malformed` and nine injections leave the original state and retry draft intact. One retry records 20.01 once. `repeated` accepts two separate 0.1 entries. Cancel, timeout, double submit, late response and disconnect pass. |
| J02 | Fixed | One draft survived unrelated edits. Bind to item, offer, strategy, action, materials, affected lines and currency. | `pending` and six switches cover action, route, listing, item, manual recording and denomination. Same-context retry retains inputs. |
| J03 | Fixed | Export reused a previous request with stale derivatives. Invalidate the plan on changed inputs and preserve an independent historical snapshot. | `stale_export` checks item, history, full request, null current plan, historical input and calculations, 21 budget and 0.99 remaining. |
| J01 | Fixed | Provider freshness was checked at fetch only. Expire dependent costs, rate fields, status and opening commitments on timer, focus, visibility, execution and export. | `expire` and four triggers check the 900-second boundary, including mixed conversions. Historical snapshots, actual payment, manual-only and identity controls survive. |
| J07 | Fixed | A global source hid differences between offers. Each route shows the ask source, first action, timestamp and conversion inputs. | `provenance` and `mixed` check the partial and scratch offers individually, including a manual numerator and provider denominator. |
| J04 | Fixed | A positive payment could round out of cumulative spend. Validate decimal digits before conversion and sum integer ticks. | `tiny` rejects 0.00000000004 without mutation and records 0.00000001 exactly. |
| J05 | Fixed within tested scope | Weak field borders lacked contrast. Increase boundary contrast, preserve focus and distinguish disabled controls. Let long price labels span the row on small phones. | `contrast` measures 4.473 to 1 against the panel and 4.882 to 1 against the field. Focus, locked denomination, forced colors and narrow widths were inspected. |
| J08 | Fixed | A corrected preset left the required-goal alert in place. Clear only that alert when a required goal exists. | Five `layout/*` cases now verify the invalid state, preset correction, empty alert and five required goals. The original observation was manual. |
| C-01 | Fixed with limits | Generic Magic slots ignored base deltas. Centralize capacity, including resulting rarity and inference. | Dusk Magic accepts two prefixes and zero suffixes. Normal to Magic allows Mana and rejects Dexterity. Regal and Rare 4/2 work. Four extreme Magic cases and entry into them are withheld. |
| C-02 | Fixed | Origin validation differed across entry points. The state model rejects two desecrations or one line with conflicting desecrated flags. | Constructor, generated additions and plans reject conflicts while retaining crafted fractures and independent crafted and desecrated lines. |
| C-03 | Fixed by restriction | Missing fracture evidence made Breach appear mutable. Retain the raw text and request advanced evidence without inventing a lock. | Breach pairs check explicit fracture, missing marker, diagnostics and no destructive route even with risk consent. |
| C-04 | Expectation corrected | The earlier audit applied the campaign rename to a different bench. Clarify Varric’s Reforging Bench. | `current bench` verifies the correct station, selected risk, irreversible action and permanent fracture. The 63/64/65 and all eight Demon Needle controls remain. |
| C-05 | Fixed | Single candidates could bypass roll checks. Validate both actual endpoints against hints and a consistent row. | Four valid combinations and the four out-of-range directions remain covered. A lower roll of 32 with a 21–31 hint cannot promote the item or complete the goal. |
| D1 | Fixed | The parser accepted level prefixes and incomplete annotation blocks. Consume whole metadata and associate recognized blocks with modifiers. | `64.9x`, unknown qualifiers, dangling blocks and orphans are unsafe. Named tiers, Unicode ranges and multiline hybrids still import. |
| D2 | Fixed | Missing or malformed properties looked like zero. Validate whole values, recognize supported pure damage bases and propagate status through starts, comparisons and exports. | `dps/*` checks components, status and total. Truncation and conditional APS withhold totals. Pure chaos 62.4 and pure elemental 134.4 pass. |
| D3 | Fixed | Binary floating sums crossed exact budget limits. Add quantized component prices, asks and spending with decimal arithmetic. | Base plus action, bundled materials and lab restart checks include 0.1 + 0.2 fitting 0.3, rejection at 0.29999 and one-tick boundaries. |
| D4 | Fixed | Configured identity could mask a contradictory provider field. Reject conflicts before cache replacement and record provider identity separately. | Synthetic mismatch, absent identity, confirmed identity, wrong request, stale cache, timeout, rate limit and override tests. No claim of a live wrong-league incident. |
| D5 | Fixed | The last recognized header could win despite conflicting names. Resolve with item class and header structure or request clarification. | `ambiguous-base` and `conflicting-class` reject unresolved text. `named-rare` preserves Warmonger Bow as the name of a Serrated Quiver when class confirms it. |
| B1 | Fixed | A group maximum overstated reach. Match side, effect, group and grade for each advertised Essence source. | 4,428 advertised grade entries fall to 3,700. All 728 unsupported entries across 66 pools are gone. Ordinary Abrasion loses the high bow row, Greater Abrasion and Greater Battle accuracy remain. Hysteria-only claims are excluded. |
| B2 | Fixed | The direct solver skipped availability policy. Require a confirmed pool before modeling. | Four lab and four guided denials plus supported experimental controls. No actionable estimate for claw, flail, one-hand axe or two-hand axe. |
| B3 | Fixed | A name prefix missed transformed targets. Use tags with Verisium target ID fallback and explain the acquisition assumption. | 506 transformed names, Runefather’s Grasping Mail browser check, Morning Star and ordinary controls. Already transformed base required, conversion cost excluded. |

[Session cases](../journey/run.py) · [Rules cases](../rules/run.py) · [Core and mutations](../core/run.py) · [Catalog cases](../inventory/requests.py) · [Item tests](../../test_item_repairs.py) · [API tests](../../test_api_repairs.py)

## Assertion review

All original case identities remain covered. No expected failures, new skips or swallowed errors were used. Changing an expectation did not remove the negative example. The [historical cases](https://github.com/brandonduplantier-juice/CraftPath/tree/462a975/qa) remain available for comparison.

| Original case and assumption | Evidence and reason | Replacement and retained protection |
|---|---|---|
| J06 `malformed` compared whole exports | A snapshot can contain unrelated freshness data. The observed loss was duplicate spending. | Compare business fields including goals and protection in the request, current plan, item and history. Verify the same draft and a single successful retry. Inject invalid nested 200 responses, preparation and DOM failures. |
| J02 `pending` required empty fields | A changed denomination is a different payment context. This implementation clears unrelated drafts. | Retain the original empty-field requirement and add six switches. Same-context errors preserve the draft. |
| J03 `stale_export` looked for the word “previous” | A label alone did not establish which budget produced the calculations. | Assert the old 100 input and actual prior plan separately from the modified 21 request and current ledger. |
| J01 `expire` and J07 `mixed` relied on a visible source or phrase and card position | Rate provenance belongs to each route and each component. A manual 5 Ex cost still needs an Ex/Div rate. | Locate stable strategy IDs, verify specific conversions and separate dependency labels, then expire both route and export values. Preserve manual-only, identity and paid actions. |
| J04 `tiny` expected a positive sub-tick payment to be accepted | The old history and total disagreed. One tick is 0.00000001 of the budget unit. | Preserve the exact tiny input, require a precision error and unchanged state. Accept one tick and require matching spend and balance. |
| Browser acceptance submitted 20.0066666667 with approximate remaining | The decimal contract allows eight places. | The same purchase plus craft workflow pays 20.00666667. Assert exact 79.99333333 remaining and equality of history and spent. The unsupported precision path has independent negative controls. |
| C-01 `special capacity` clamped negative values | [Rarity keyword](https://poe2db.tw/us/Changes_to_Allowed_Modifier_Count) and [Dusk Ring](https://poe2db.tw/us/Dusk_Ring) establish the ordinary ±1 arithmetic. They do not establish saturation at ±2. | Four Magic cases now demand unsafe status, specific reason and unknown slot counts. Normal entry is tested separately. Keep Dusk Magic, ordinary and Rare positives. |
| C-03 Breach could pass by inferring fracture | [Launch changes](https://pathofexile2.com/en/community/post/683/comment/1569) and [Essence data](https://poe2db.tw/us/Essence) establish the new effect, not the state of an unmarked legacy item. | Require advanced text when the marker is absent, retain the missing flag, verify the explicit locked positive and block destructive advice. |
| C-04 `current bench` required “Forgemaster” | [GGG’s rename](https://pathofexile2.com/en/community/post/683/comment/1569) concerns the old Act 3 station. The [Forgemark tooltip](https://poe2db.tw/us/Forgemarks) and [Varric walkthrough](https://games.gg/path-of-exile-2/guides/path-of-exile-2-reforging-guide/) identify the Reforging Bench. | Require the specific bench and reject the other name. Check irreversible fracture and the target. Retain [GGG's basic level ceiling](https://pathofexile2.com/fullrelease#conquerors). |
| D2 `dps/*` checked only a total | The same null total can mean a partial result or no usable properties. Pinned base data includes pure types. | Check all components, status and total, with pure elemental and chaos controls plus partial export. |
| D5 `ambiguous-base` had only a competing-name negative | A Rare name can itself look like a base. Class metadata resolves the genuine example. | Keep the original negative and check both matching and contradictory class markers, including the preserved name and base. |
| B1 `essence_tier_consistency` tested advertised rows | Deleting all metadata could evade a negative-only check. The independently frozen eligibility and source ceilings establish positive coverage. | Compare the exact source set and per-pool count to the old advertised minus unsupported rows. Retain named positive and negative controls. |
| J05 border and J08 visual check | The boundary must contrast with both adjacent surfaces. A preset can correct the invalid state while leaving an obsolete message. | Keep the ratio threshold and inspect focus, disabled and forced-color states. Assert the corrected preset at all five widths. Check full-width currency labels at 320 and 390. |
| Historical SHA guard | The earlier audit deliberately prohibited runtime changes. A repair needs a new identity. | Pin the baseline and independent inputs, record actual checkout and content identity, compare coverage and require a clean verification run. Reject writes over historical QA paths. |

## Coverage reconciliation

| Primary suite | Original pass / attempted | Original failed | Repaired pass / attempted | Added cases |
|---|---:|---:|---:|---:|
| Inventory API | 6,092 / 6,163 | 71 | 6,163 / 6,163 | 0 |
| Pool browser | 67 / 67 | 0 | 67 / 67 | 0 |
| Transformed warning | 0 / 1 | 1 | 1 / 1 | 0 |
| Rules | 5,330 / 5,352 | 22 | 5,360 / 5,360 | 8 |
| Core, math and mutation | 161 / 173 | 12 | 177 / 177 | 4 |
| Journey and fault injection | 36 / 43 | 7 | 64 / 64 | 21 |
| **Total** | **11,686 / 11,799** | **113** | **11,832 / 11,832** | **33** |

Zero failed, blocked or omitted primary cases. Each platform is a repeat of the same matrix. The 113 failures included multiple symptoms of the same findings. J08 now runs inside existing layout cases. The transformed browser case separately corroborates B3.

- Inventory includes 1,510 names, with 1,438 supported and 72 restricted (17 ambiguous, three variant-dependent and 52 unconfirmed). All 67 pools were exercised. Exactly 63 positive browser workflows completed and four denials passed. Of 3,700 retained Essence grade entries, 3,484 belong to available pools. Catalog presence alone never enables an unavailable pool.
- Rules comprise 4,192 positive and 1,168 restriction passes. Additions are four withheld Magic transitions, two Dusk Transmutation goals, one two-prefix Regal and one separate-origin positive. The four existing extreme Magic checks changed expected behavior without changing count.
- Core adds two class-header and two pure-damage controls. All three independent ceiling, side and probability-mass mutations were detected.
- Journey adds nine malformed or rendering faults, six draft switches, four expiry triggers, one deliberate repeat and one incomplete bow. All prior navigation, protection, acquisition, retry and cancellation cases ran.
- Outside this total, 59 Python sources compiled, dependency checks passed and all 74 unit tests passed (51 existing, 12 item and 11 API). The 27-craft bounded and 108-craft full runs across 27 bases were clean and method checks passed. Browser acceptance passed at 1440, 768 and 390 pixels. Local offline rebuild and both independent fixture extractions matched the pin. No current answers were derived by copying application outputs.
- Windows Chrome repeated 64/64. Windows Edge, Windows Chrome and Linux Chrome each passed the separate 2× pointer case and 24 axe-core 4.14.0 scans with no reported violations. Firefox and WebKit each passed nine selected scenarios. The remaining 55 per engine were outside the sample. No physical device, native screen reader, full accessibility conformance, live provider anomaly or in-game result is claimed.

## Reproducibility and evidence

The application revision below includes the narrow-screen follow-up. The documentation and evidence commit that carries this report has its own [PR checks](https://github.com/brandonduplantier-juice/CraftPath/pull/7/checks). Its commit ID and final results are recorded in the PR description. See [machine-readable coverage and environments](reconciled.json) and [local check commands and return codes](validation.json).

| Identity | Verified value |
|---|---|
| Clean Windows HEAD | `feee07a2bc3563a87f614c3e2b38f03fde857f9b` |
| Linux PR test merge | `23b18acb2211ca6aa6e136b54fe5997895e85c1d` |
| Shared checkout tree | `0938cc113b0e72dda2d8d0ac58c670cf07a683a3` |
| Application SHA-256 | `4adb1871b53c2024cedc21b98d8c3b4e24d5355a70c1ce88db1864433119bdbf` |
| Pinned PoB2 revision | `3d6df1a6600976d50131baa5698e606f31e51db5`, reviewed through 1.0.0b Hotfix 2 |
| Windows 11 build 26300 | Python 3.13.17, NumPy 2.5.5, Edge 159.0.4402.55, Chrome 159.0.8154.59 |
| Ubuntu 24.04 | Python 3.11.18, NumPy 2.4.6, Chrome 158.0.8127.88 |
| Shared | Flask 3.1.3, Werkzeug 3.1.9, Playwright 1.60.0. Optional Firefox 159 and WebKit 27.2 samples use Playwright 1.65.1 on Windows. |
| GitHub Actions | [Existing validation](https://github.com/brandonduplantier-juice/CraftPath/actions/runs/49674305767) and [four expanded jobs](https://github.com/brandonduplantier-juice/CraftPath/actions/runs/49674305814) passed. All four artifacts downloaded and reconciled. The existing workflow emits logs. |
| First integrated run | `bd633ebca5e0f60a68cd490c49a68001c7192516` also passed [existing](https://github.com/brandonduplantier-juice/CraftPath/actions/runs/49673589450) and [expanded](https://github.com/brandonduplantier-juice/CraftPath/actions/runs/49673589476) checks before the narrow label change. |

The [commands](../../DEV_NOTES.md#candidate-validation) use a public loopback server, controlled prices and simulated game outcomes. [Provenance](../provenance.py) hashes sorted runtime paths and file digests with normalized text line endings. [Frozen source hashes](../../data/provenance.json), [eligibility and Essence inputs](../inventory/expected.json), [independent modifier data](../rules/pob.json) and [credits](../../data/POB_LICENSE.txt) were preserved. The data comparison uses `113e9d2070eb41be56647fdaad7da322c04c585c`. Each full CI audit publishes the four suites for ten days. The original evidence remains in Git.

### Captures after state checks

[Desktop comparison](shots/compare-1440.png) · [Tablet goals](shots/goals-768.png) · [Tablet ledger](shots/history-768.png) · [Phone action](shots/execute-390.png) · [Phone bow](shots/bow-390.png) · [Narrow rates](shots/rates-320.png)

[Rejected response](shots/malformed-1440.png) · [Expired estimate](shots/expired-1440.png) · [Focus](shots/field-focus-1440.png) · [Locked currency](shots/locked-1440.png) · [Forced colors](shots/forced-1440.png) · [Transformed acquisition](shots/transformed-warning.png)

## Remaining evidence and release boundary

- **Extreme Magic capacity.** Require an authoritative rarity table or reproducible advanced item observations showing both side limits and legal additions on Magic Penumbra Ring, Penumbra Amulet, Tenebrous Ring and Tenebrous Amulet. The current rule withholds these states and Transmutation into them. Their Rare cases stay available.
- **Modifier origins.** Obtain explicit advanced fracture information on the actual Breach item, or a verified legacy rule. For same-line combinations, require authoritative evidence of compatible flags, removability and interactions. Never override unknown legality with risk consent.
- **Marks and availability.** Require full material tooltips and eligibility by item level, class, rarity, existing marks and fractures before enabling higher marks. Require release-specific base availability for each unconfirmed pool and a resolved variant for ambiguous layouts. See the [source ledger](../rules/mechanics.md) with the C-04 correction above.
- **Numerical limits.** Exact spawn weights, removal selection, replacement outcomes and reroll distributions would be needed for validated probabilities and expected costs. Confirm actual trade asks and conversion rates independently. Character DPS requires the character, skills and effects. A stale feed does not invalidate an actual payment.
- **Release control.** Recheck the integrated release PR and review these limitations before approving publication. Roll back by reverting the repair integration if it later regresses. Keep publication on hold for the original candidate and for any claim of unrestricted support or guaranteed cost.
