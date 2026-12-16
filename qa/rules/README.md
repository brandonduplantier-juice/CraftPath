# Phase C • Crafting rules

**Hold** for incorrect Magic affix limits, unsafe modifier imports and contradictory physical damage annotations. Tested application `caa8c5d50ffc9f620da6b043db386de955ae73e7`. Every item, price, sacrifice and outcome here is a synthetic test or copied example. Nothing was spent. No game client, gameplay automation or authenticated trade was used.

## Reproduction

From the repository root in the audit environment, run `python -m qa.rules.run` for a summary and one JSON line per failure. Use `python -m qa.rules.run --output local-rules.json` to generate a fresh matrix. Both exit 1 while a case fails. The [recorded operation matrix](results.json) has pool, base, class and registry inventory under `pools`, then the individual results in `cases`. Empty pool fields denote standalone edge cases with their fixtures in [run.py](run.py). The summary describes this release candidate. A rerun on a different application revision requires relabeling the application field.

See [mechanics and evidence](mechanics.md). `python -m qa.rules.verify_ggg` independently reopens the three live GGG item tooltips and checks six launch statements using an anonymous, isolated browser. On 2026-12-15 that returned all three caps at 64, six matching changes and Hotfix 3 (10735). During harness development a direct forum navigation picked a pinned article or old hotfix during initial loading. The final probe follows the Patch Notes tab and waits for the reviewed update before reading the list. This affected only patch-list discovery. No application assertions were relaxed. This live check is separate from deterministic CI.

The independent [PoB extraction](freeze.py) reads LF-normalized, hash-checked Lua from [PoB2 v0.26.0](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/tree/3d6df1a6600976d50131baa5698e606f31e51db5). To reproduce, run `python -m qa.rules.freeze /path/to/pinned/PoB` and compare the emitted JSON structurally with [pob.json](pob.json). Its data credits and permission notice are in [POB_LICENSE.txt](../../data/POB_LICENSE.txt). Inventory names, token assignments and ambiguity flags specify the sampling frame. Actual class tags, weights, sides, group IDs, levels, changed-slot implicits and Essence mappings come independently from upstream files. The compact pool indices address the sorted modifier keys. The extractor does not run the product generator. These cases would not independently detect an omitted entire class from the sampling frame. See the separate inventory audit for base-name coverage.

## Results

| Case type | Discovered | Attempted | Passed | Failed | Blocked | Not run |
|---|---:|---:|---:|---:|---:|---:|
| Positive behavior, including structural checks | 4,193 | 4,193 | 4,180 | 13 | 0 | 0 |
| Restrictions | 1,159 | 1,159 | 1,150 | 9 | 0 | 0 |
| Total | 5,352 | 5,352 | 5,330 | 22 | 0 | 0 |

The unit here is a named case. One complete level sweep counts once. These totals describe deterministic rule checks, including responses from the public WSGI test client. They exclude browser workflows, unsupported live-game validation and the optional online source probe.

- Discovered 67 pools and 10,279 pool/modifier pairs. The suite checked exact candidate membership across levels 1–100 for all 9,695 pairs on 63 confirmed pools, using synthetic states independently of the base's drop or equip requirements. The other 584 pairs on Claw, Flail and One/Two Hand Axe were excluded from positive testing. All four unconfirmed imports were restricted. Their 201 listed material combinations were not executed.
- Exercised 3,104 listed pool/material combinations on confirmed families. Of 106 distinct listed materials, 100 had at least one affirmative check. Six higher Forgemarks had only restriction tests. Specific unresolved class/Essence pairs remain withheld. Reference-only operations, candidate generation and recommendations are distinguished in code. A positive candidate check does not prove a goal-reaching workflow.
- Ordinary and tiered pools matched the independent model, including both removal sides and multi-branch unions. Omen direction worked for all eight supported variants. For Perfect Essence, the bow cases enumerate target occupancy, opposite-side occupancy and permanent locks, then check every possible modeled loss. Unsupported specialty interactions remain unverified. Fracture is a reference, never a step satisfying a goal by itself.
- All basic Forgemark 63/64/65 boundary controls passed. No mark was executable in eight direct API attempts on level-82 Demon Needle, including a conflicting level-63 JSON field, cheap manual rate, experimental odds, sacrifice and risk consent. A full quiver cannot gain a seventh modifier. Dextral Erasure puts all three removable suffixes at risk, including +1 projectile skills. The tests provide no evidence for paying for that gamble. A Magic quiver has a supported Greater Battle accuracy row, with no verified Haste Essence path to attack speed.
- A 100-Divine plan can compare first commitments. This suite does not validate a 100-Divine completion chance. Contradictory advanced physical bow text may be accepted at the wrong tier. Check pasted ranges manually until C-05 is fixed.

## Findings and regression inputs

The common reproduction command above reruns every finding. Search `cases` for the finding ID. API examples use POST /api/plan, a JSON `text` field with the newline-separated input shown, and `goals: [{"id": "...", "status": "required"}]`. The source line references below refer to the tested revision.

### C-01 • High • Blocks publication • 14 failures

**A Magic Dusk Ring gets an impossible Dexterity Augmentation and loses a valid Mana route.** Submit `Rarity: Magic\nDusk Ring\nItem Level: 82\n+10 to maximum Life`, allow only Orb of Augmentation and try Dexterity1 then IncreasedMana1. Expected no suffix option and one prefix option. The API returns the reverse. A second prefix (+10 to maximum Mana) fails import while a lone +5 Dexterity passes. All ten supported special bases report ordinary Magic limits. Dusk, Gloam, Penumbra and Tenebrous Rings and Amulets plus Distorted and Twisted Amulets are affected. Rare controls passed. Three variant-dependent amulets stayed blocked. An additional direct API probe outside the case totals confirmed that creating a Normal level-82 Dusk Ring with only Orb of Transmutation allowed also offered that action toward Dexterity1, so both entry into Magic and augmentation need a regression check.

[Changed-cap keyword](https://poe2db.tw/us/Changes_to_Allowed_Modifier_Count) and [Dusk Ring](https://poe2db.tw/us/Dusk_Ring) give strong extracted evidence for 2/0 Magic and 4/2 Rare. The precise saturation rule for ±2 is inferred and needs confirmation. Root cause is high confidence in [item_state.py lines 66–70](../../item_state.py#L66). Both deltas are conditional on Rare. Apply deltas when becoming Magic, account for them in augmentation and import, keep Normal empty, and withhold any unresolved extreme layouts. Regress `special()` on all 13 bases, including both Dusk goal requests.

### C-02 • High • Blocks publication • 2 failures

**Unsupported origins are treated as ordinary mutable rolls.** Use `Rarity: Rare\nIron Ring\nItem Level: 82\n+5 to Dexterity (desecrated)\n+5 to Strength (desecrated)` or replace the two affixes with `+5 to Dexterity (crafted) (desecrated)`. Set IncreasedLife1 and risk true. Both imports report safe and expose Exalted and Chaos instructions. Expect an explicit review warning and no modify action. The one-desecrated limit on ordinary equipment has [archived patch evidence](https://poe2db.tw/us/Version_0.5.0) and [current keyword corroboration](https://poe2db.tw/us/Desecrated_Modifiers). The dual-origin case is an unsupported combination, with no claim that all legacy variants are impossible.

High confidence in [item_state.py lines 50–64](../../item_state.py#L50). It limits crafted count and fractured/desecrated overlap while missing these combinations. Enforce the ordinary-equipment limit and reject ambiguous line origins until resolved. Keep independent crafted and desecrated lines distinct. Regress the `locked import` cases in `special()` along with the existing crafted/fractured control.

### C-03 • High safety gap • Blocks ambiguous Breach instructions • 1 failure

**A current Breach roll missing a fracture marker can be targeted for removal.** Use `Rarity: Rare\nIron Ring\nItem Level: 82\n+20% to Maximum Quality (crafted)`, IncreasedLife1, only Chaos Orb, risk true. The API lists this modifier as the only removal target. Adding ` (fractured)` blocks the move. The [launch change](https://pathofexile2.com/en/community/post/683/comment/1569) and [Breach tooltip](https://poe2db.tw/us/Essence) establish that a newly crafted version is fractured. Whether a pre-change item or clipboard can lack this marker is unresolved. The defect is offering destructive advice in that ambiguous state.

High confidence in the code path, medium confidence in real paste prevalence. [item_parser.py lines 184–187](../../item_parser.py#L184) uses only supplied flags and [crafting_rules.py line 97](../../crafting_rules.py#L97) treats unflagged lines as removable. Recognize the forced ID, require complete state or block and request a fresh advanced paste. Do not silently rewrite old items. Regress both tag combinations in `special()`.

### C-05 • High • Blocks publication • 4 failures

**Contradictory flat-damage hints silently change tier.** POST /api/parse-item with `Rarity: Rare\nCrude Bow\nItem Level: 82\nAdds 32(21-31) to 45(36-53) Physical Damage`. The low roll exceeds 31. The parser accepts LocalAddedPhysicalDamage9, a stronger group member, instead of flagging the contradiction. The other failures in `interactions()` use (20,40), (21,35) and (31,54) with the same hints. All four valid endpoint combinations passed. A manual public-WSGI replay also returned HTTP 200, safe=true and LocalAddedPhysicalDamage9. Sending that paste to /api/plan with LocalAddedPhysicalDamage9 required returned “Required goals met. Stop before risking a useful item.” These corroborating requests are outside the case totals.

High confidence in [item_parser.py lines 159–172](../../item_parser.py#L159). Hints are tested only when more than one candidate survives value matching. Always validate every supplied range and endpoint against the same pinned row before resolving even a sole candidate. Preserve legitimate overlap resolution. Regress the ten synthetic endpoint cases.

### C-04 • Low • Does not block alone • 1 failure

**The mark instructions name the previous station.** Submit `Rarity: Rare\nCrude Bow\nItem Level: 64\n+5 to Dexterity`, LocalAddedPhysicalDamage1, only Crimson Iron, risk true. The result says Reforging Bench. [GGG launch notes](https://pathofexile2.com/en/community/post/683/comment/1569) call it Forgemaster's Bench. High confidence, literal text in [crafting_rules.py line 152](../../crafting_rules.py#L152). Update the station name and regress the `current bench` case without changing target eligibility.
