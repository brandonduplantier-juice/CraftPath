# What a modifier weight means

The [PoB2 modifier export](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/3d6df1a6600976d50131baa5698e606f31e51db5/src/Data/ModItem.lua) contains only 0 and 1 for the pinned ordinary item weights. Read them as eligibility flags. The first matching tag in the modifier definition decides whether a row belongs in a base pool. This tells us which rolls to consider. Their relative frequencies remain unknown.

[Craft of Exile](https://www.craftofexile.com/weightings?game=poe2) describes extrapolation, including observations from recombinators and trade listings. These samples can reflect crafting choices, selection bias and older patches. [PoE2 Forge](https://www.poe2forge.com/tools/crafting-simulator/) uses user inputs for modifier weights. Neither reference establishes a verified 1.0 distribution for our pools. The guided planner uses values from Craft of Exile and PoE2DB as labeled estimates; the eligibility catalog itself is unchanged. `weight_prior.py` no longer rewrites catalog data.

## Probability provenance

| State | Interpretation |
| --- | --- |
| Verified | Supported by an independently established rule or complete distribution for the stated patch and action. |
| Empirically estimated | Estimated from observations with documented sampling, sample size, interval and patch. Craft of Exile's and PoE2DB's weights are the only ones here, and they come without sample sizes. |
| User-supplied | A scenario based on explicit user inputs. |
| Assumed uniform | Experimental model giving each legal row equal probability. This includes losing tiers. |
| Eligibility only | Legal pool available. Relative spawn probabilities unavailable. |
| Unknown | Insufficient evidence even for a modeled distribution. |

A dependable future weight source needs terms that allow its use (see [MECHANICS.md](MECHANICS.md) for the decision on Craft of Exile), a patch and operation, applicable base tags, a mapping to all eligible IDs, and evidence for any excluded rows. Preserve uncertainty and sample counts with each empirical estimate. Validate normalization, item-level floors, occupied groups, lower-tier misses and protected modifiers. Never turn a missing value into a zero-weight outcome or overwrite the reference pools with assumptions.

## Updating the estimates

1. `data/coe_snapshot.txt` is a compact copy of the `tiers` weights in the site's `poec_data.json`, read 2026-12-24 (its patch 1.0.0 data). The first block names groups of base IDs. Each later line is `wording|side|weights@bases`, with weights from the lowest tier up and `1000*8` meaning eight tiers of 1000. Its placeholder weights of 0 and 1, and jewels, are left out.
2. `data/poe2db_snapshot.txt` has the same format, copied from `ModsView` on the PoE2DB item pages (`DropChance`, patch 1.0.1). It holds daggers and the skill-level suffixes that differ. It wins where both files have a value.
3. After replacing either, run `python build_coe_weights.py`. It writes `data/coe_weights.json` and lists every modifier it could not match. It matches pool, side, wording and tier count. Only the pools in `BORROWED` take values from similar items. Hiding each known weapon and predicting it that way was exactly right for 151 of 178 families; misses were attributes, elemental damage and skill levels.
4. Update the date and patch in `SOURCES`, the checksums in `test_odds.py`, and run the tests.

For update and reproduction commands see [Game data updates](DATA_UPDATE.md).
