# What a modifier weight means

The [PoB2 modifier export](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/3d6df1a6600976d50131baa5698e606f31e51db5/src/Data/ModItem.lua) contains only 0 and 1 for the pinned ordinary item weights. Read them as eligibility flags. The first matching tag in the modifier definition decides whether a row belongs in a base pool. This tells us which rolls to consider. Their relative frequencies remain unknown.

[Craft of Exile](https://www.craftofexile.com/weightings?game=poe2) describes extrapolation, including observations from recombinators and trade listings. These samples can reflect crafting choices, selection bias and older patches. [PoE2 Forge](https://www.poe2forge.com/tools/crafting-simulator/) uses user inputs for modifier weights. Neither reference establishes a verified 1.0 distribution for our pools. The archived dagger values in `data/coe_weights.json` are excluded from the current loader. `weight_prior.py` no longer rewrites catalog data.

## Probability provenance

| State | Interpretation |
| --- | --- |
| Verified | Supported by an independently established rule or complete distribution for the stated patch and action. |
| Empirically estimated | Estimated from observations with documented sampling, sample size, interval and patch. No such dataset ships here. |
| User-supplied | A scenario based on explicit user inputs. |
| Assumed uniform | Experimental model giving each legal row equal probability. This includes losing tiers. |
| Eligibility only | Legal pool available. Relative spawn probabilities unavailable. |
| Unknown | Insufficient evidence even for a modeled distribution. |

A dependable future weight source needs permission to use the data, a patch and operation, applicable base tags, a mapping to all eligible IDs, and evidence for any excluded rows. Preserve uncertainty and sample counts with each empirical estimate. Validate normalization, item-level floors, occupied groups, lower-tier misses and protected modifiers. Never turn a missing value into a zero-weight outcome or overwrite the reference pools with assumptions.

For update and reproduction commands see [Game data updates](DATA_UPDATE.md).
