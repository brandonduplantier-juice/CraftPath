# Browser transactions, pricing and accessibility

**Hold.** A failed plan can double-count a payment on retry. Drafts can silently change currencies and attach to a different strategy. Expired rates can remain in an active instruction. JSON downloads can disagree with the budget shown beside the export button.

Application **caa8c5d50ffc9f620da6b043db386de955ae73e7**, PoB data 3d6df1a, review label 1.0.0b Hotfix 2. The application and dataset matched the candidate outside the QA and workflow directories. All screenshots are new. All trades, payments, provider values and craft outcomes are fixtures. The exchange in these tests returns synthetic values through the real normalization code. The UI's provider label does not mean a live quote was fetched.

## Local browser results

Windows, Python 3.13.17, headless browser sessions, public `wsgi:app` bound to a temporary loopback port. The denominator is 43 distinct browser scenarios. Repeat runs on other engines are compatibility evidence. Each layout case crosses multiple views. The 24 axe scans are one composite check per full run.

| Browser and results | Playwright | Attempted / 43 | Pass | Fail | Blocked | Not run |
|---|---|---:|---:|---:|---:|---:|
| [Edge 159.0.4402.55, Chromium](results.json) | 1.60.0 | 43 | 36 | 7 | 0 | 0 |
| [Chrome 159.0.8154.59, Chromium](chrome/results.json) | 1.60.0 | 43 | 36 | 7 | 0 | 0 |
| [Firefox 159.0, Gecko](firefox/results.json) | 1.65.1 | 9 | 9 | 0 | 0 | 34 |
| [WebKit 27.2](webkit/results.json) | 1.65.1 | 9 | 9 | 0 | 0 | 34 |

Firefox and WebKit sampled the five layout journeys, two acquisition flows, protected-risk warning and irreversible-action label only. Emulation used 1440×960, 768×960, 390×844 and 320×844 CSS pixels plus 720×480 at 2× device scale to test reflow equivalent to 200% desktop zoom. The two smallest widths used touch emulation. Firefox used its standard viewport mode with touch. No physical device, native Safari, live listing, sign-in, game client, screen reader or production service was tested.

### Reproduction

Use an isolated environment with the project requirements. Set `CRAFTPATH_BROWSER` to `msedge` (default) or `chrome`. Set `CRAFTPATH_AXE` to the local unmodified **axe-core 4.14.0** `axe.min.js` checked against SHA-256 `20c09fe157a8a34a30e241aaa1fcdade657734f08ab379ecfbeb7d45cc46e878`. Without this file the axe check is omitted and labeled not run. Set `JOURNEY_OUT` to a scratch directory to preserve committed output. `JOURNEY_SHOTS=0` skips duplicate captures. Only the Edge set was retained.

```sh
python -m pip install -r requirements.txt playwright==1.60.0
python -m qa.journey.run
python -m qa.journey.run malformed pending expire stale_export tiny mixed contrast
```

For the secondary engine samples, use Playwright 1.65.1 in a separate environment and set `CRAFTPATH_BROWSER` to `firefox` or `webkit`. With the matching browsers available, run `python -m qa.journey.run layout acquire warn irreversible`. Prefix filters select cases. Every failing row in the linked JSON can be reproduced from the repository root with `python -m qa.journey.run <name>`, using the exact row name. For the composite axe case use `layout axe` together. Exit 1 denotes a failed or blocked case. No failure is marked expected to obtain a passing build.

**Shared fixture.** Choose Ice Shot quiver (Demon Needle, Serrated Quiver, level 82), preserve the six preset goals, allow mana on kill to be sacrificed and keep risk consent off. Set 100 Divine budget, 90 finished, 10 normal and 20 partial. Try the sample Primed Quiver (Frost Nock). The frozen provider clock starts at 2026-12-15 12:00 UTC. Each Divine costs 100 Exalted, Chaos 2 and Transmutation 0.5. For the partial, select Exalted Orb. The first controlled result is the exact `PARTIAL` text from [examples.py](../../examples.py) plus a newline and `Adds 15 to 22 Cold Damage to Attacks`, paid 20.01 Divine including purchase. The second adds `39% increased Damage with Bow Skills` on another line for 0.01. These outcomes are demonstrative. No claim about their likelihood follows.

## Findings in suggested implementation order

File locations below refer to [static/workspace.js](../../static/workspace.js) unless stated. Confidence is high for each root cause, based on the browser evidence and corresponding code. J06 is an injected response, J02–J04 and J01 use supported controls or elapsed time, J05 and J07 are visual checks, and J08 is a separate manual observation.

### J06 · High · Blocks publication · Rejected replan commits spending

Run `malformed`. Submit the first controlled result. After HTTP 200 parsing, return HTTP 200 JSON `{"unexpected":1}` for the plan only. A malformed contract should retain the original export and draft. The UI [reports a connection error](shots/malformed-1440.png), yet the downloaded history contains the payment and the invalid plan. A normal retry creates two entries totaling **40.02 Divine**. This demonstrates a client resilience gap. The healthy server did not emit the injected object.

Lines 71–74 accept any nonempty object. Lines 505–508 install the next state before rendering dereferences missing fields in lines 396–413. Validate the response contract and prepare the next view before committing the transaction. Regression should compare JSON, text and payment after a malformed response, followed by exactly one record on retry.

### J02 · High · Blocks publication · Draft moves across strategies and units

Run `pending`. Enter the first result and 20.01 Divine without submitting. Return to constraints, select Exalted, compare and open the scratch route. The old Rare result and 20.01 are prefilled for Transmutation on a Normal base. Submitting unchanged records **20.01 Exalted** against the wrong action. A recorded payment does lock its currency correctly.

Lines 558–562 clear the action label only. Lines 470–473 reuse the global draft and lines 493–496 assign the current unit. Scope drafts to item, route, action and denomination. Require explicit reconfirmation before reusing changed context. Regression should keep the original draft for same-context retries and leave unrelated actions empty.

### J01 · High · Blocks publication · Expired quote appears current

Run `expire`. Open the first action, expand materials and advance browser and provider time by 961 seconds without navigating. The [footer says Stale](shots/expired-1440.png) but execution still quotes **0.01 Divine**, and JSON still marks the quote available. Recomputing yields Unknown. The user can rely on a conversion that the server already excludes.

Lines 733–735 update only the footer. Lines 445–458 and 548–550 keep the old quote. Recheck each quote's own timestamp when time advances, the tab regains visibility, execution opens or a plan is exported. Invalidate dependent costs and opening commitments or label them expired at point of use. Regression should preserve manual and identity rates while withdrawing expired conversions.

### J03 · Medium · Blocks publication · History and export disagree

Run `stale_export`. Record the first payment, return to constraints, change the budget to 21 and open History before comparing again. History displays **0.99** remaining. Its export still reports **79.99** remaining and a 100 budget. A reader can mistake an older plan for current instructions.

Lines 354–371 update mutable constraints. Lines 538–550 use that state for the dialog and the last request and plan for the download. Invalidate the active plan on edits or label the exported snapshot as previous and identify which settings it used. Regression should compare visible and downloaded totals or verify an explicit prior-plan warning.

### J07 · Medium · Usability and provenance · Does not independently block

Run `mixed`. Override only Transmutation at 5 Exalted. The partial opening commitment is 20.01 Divine using a provider conversion. Scratch is 10.05 using a manual input plus conversion. Neither comparison card identifies its sources. A single Manual footer covers both. Manual and derived labels are available in execution and per-rate sources survive JSON export.

Lines 59 and 404–413 collapse per-rate provenance into global status. Display source and age next to each first action and distinguish entered asks. Regression should distinguish these two sources on the comparison itself.

### J04 · Low · Accepted payment below ledger precision · Does not independently block

Run `tiny` with the first result and a synthetic payment of 0.00000000004. JSON history records 4e-11 but total spending is zero. This extreme input demonstrates inconsistency, with negligible direct economic impact. Lines 473 and 498 accept arbitrary precision and round only the cumulative value. Choose a supported precision, reject smaller inputs or quantize once before storage. Regression should enforce equality of ledger totals and accepted payments.

### J05 · Medium · Field boundary contrast · Does not independently block

Run `contrast`. The initial textarea border #515961 against the panel #191d21 measures **2.382:1**. The fill against the panel is 1.091:1 and the edge against the fill 2.600:1. Text against the fill reaches 15.407:1. The visual boundary can be difficult to distinguish. This is a measured design concern using a 3:1 non-text contrast target, without a full conformance determination.

[static/workspace.css](../../static/workspace.css) lines 3–8, 59 and 78 use similar dark colors. Raise the edge contrast against both surfaces and repeat the computed-color and visual checks in normal and forced colors.

### J08 · Low · Manual usability observation · Does not independently block

Run `layout/768` and inspect the [goal capture](shots/goals-768.png). Import Demon Needle, select the 14–16% speed goal alone, set it to preferred, submit, then apply the Ice Shot preset. The old choose-a-required-modifier alert remains above five required goals until another submission. Lines 627–631 refresh the goals without clearing the previous validation error at line 718. Revalidate or dismiss corrected errors on edits. Add a check for an empty alert immediately after applying the valid preset. This observation is separate from the passing viewport check.

## What worked and what remains unverified

- **Atomicity.** Six prescribed cases passed in both Chromium browsers. HTTP 422 validation, 30-second virtual timeout, cancellation, connection reset and cancellation with a late response preserved the exact exported snapshot and both entered fields. A normal retry charged once. The late case changed the retry to 0.02 to distinguish responses, released the cancelled response after the retry and retained 20.03. Double submission yielded one request and one new entry. Browser cancellation can discard a late network response. This does not simulate a server-side transaction.
- **Independent changes.** All 13 cases invalidated the visible step and sent the changed input when recomputed. They changed goal priority, minimum, protection, risk consent, allowed currencies, item name, exact base, level, budget, cap, unit, rates and partial listing independently. The history download bypass in J03 and automatic expiry in J01 were tested separately. Back, forward, reload, reset, modal dismissal, initial load failure and retry passed without a promise of tab persistence.
- **Spending.** Partial purchase and initial Exalted step cost 20.01 once. The next step brought total spending to 20.02. A normal purchase plus Transmutation cost 10.005 once, followed by an owned-item Augmentation. A manually recorded finished purchase exhausted 100, met the goals and withheld further steps. Zero and negative manual rates were rejected. Refresh retained the draft override. Clearing it restored the provider rate. A partially priced Omen plus Exalted bundle displayed Unknown and warned before spending.
- **Warnings.** Risk consent on Demon Needle exposed affected suffix lines including +1 projectile skills. The separate level-64 Silent Fang fixture showed the exact mana line and permanent fracture warning. No executable Crimson Iron route appeared for level 82. The physical bow view separated 367.08 physical and 444.36 total weapon DPS from character performance. A sample first-action price establishes no completion budget.
- **Visual inspection.** [Desktop comparison](shots/compare-1440.png), [mobile execution](shots/execute-390.png), [bow](shots/bow-390.png), [tablet history](shots/history-768.png) and [narrow price dialog](shots/rates-320.png) show the current candidate. At 320 pixels long currency names split across lines. Save and export controls remain reachable by scrolling. The long synthetic name, unknown text and markup stayed contained and no injected image was created. The keyboard-only flow crossed 78 Tab stops in Edge, with visible focus styling, Escape return and successful export. Page-scale 2× was checked separately using Enter to submit. A separate Chromium pointer check also passed at that scale. No physical pinch test was performed.
- **Accessibility scope.** Axe-core 4.14.0 reported no violations across 12 rendered states at two widths per Chromium browser. Every scan included unresolved color-contrast nodes, recorded under `scans[].incomplete`. The separate boundary check found J05. Reduced motion was emulated and forced colors sampled. Native screen readers, all individual controls, a second accessibility engine and exhaustive WCAG conformance remain unverified.

**Harness corrections.** The first validation and disconnect probes inspected asynchronous parse events too early. The harness now waits for the parse response and copies its status before the retry. Early full-page captures taken while scrolled included an off-screen skip link and partial dialog headers. Captures now scroll to the top before recording. At an emulated 2× page scale Playwright's pointer click hit another element, so the zoom check now activates the submit button with Enter and still requires a successful replan. The supplemental `python -m qa.journey.pointer` uses visual viewport offsets in CSS pixels. It verified an actual pointer down on a button, then 79.99 Divine remaining on Edge and Chrome. See the [pointer log](../logs/pointer.log). No production code or data was changed.
