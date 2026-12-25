# Mechanics and evidence

Reviewed December 15, 2026 against the [official launch notes](https://pathofexile2.com/community/post/683/comment/1569), [live updates](https://pathofexile2.com/en/news/1758), [1.0.0b](https://pathofexile2.com/en/community/post/8442), [Hotfix 1](https://pathofexile2.com/en/community/post/8957) and [Hotfix 2](https://pathofexile2.com/en/community/post/9380). The [schema manifest](data/provenance.json) pins the underlying export separately. All examples and screenshot prices are illustrative.

The [1.0.1 notes](https://pathofexile2.com/community/post/24252) were reviewed on December 24, 2026. They raise ring elemental and chaos damage and amulet spell damage. Earlier items keep their old rolls until a Divine Orb updates them, so the importer accepts both ranges for those 22 modifiers. A plain copy that fits a current tier uses that tier. Advanced copies identify the tier by name. The notes change no currency floor, Forgemark cap or slot rule used here. Essence of the Sanguar and Bloodbound Essence have no published effect in the export and stay reference names.

## Supported decisions

The planner filters the next action against rarity, the exact base pool, level, blocked groups, protected lines, budget and permitted materials. It prefers fewer protected and total losses, then guaranteed hits, then known first-step prices. Prices break ties within these priorities. Choices are alternatives. After acting, always paste the result. No global minimum or independent repeatability follows from this ordering.

| Family | Inputs and effects | Greater / Perfect level |
| --- | --- | --- |
| Transmutation | Normal to Magic with one random modifier | 44 / 70 |
| Augmentation | Magic with an open side, add one | 44 / 70 |
| Regal | Magic to Rare, keep existing lines and add one | 35 / 50 |
| Exalted | Rare with an open side, add one | 35 / 50 |
| Chaos | Rare, remove one eligible line then add one. Pools depend on the removal | 35 / 50 |
| Ordinary Forgemark | Replace a selected eligible line and reforge into a permanent random fracture | 35 / 50 |

[Currency descriptions](https://poe2db.tw/us/Currency) and [minimum level exception](https://poe2db.tw/Minimum_Modifier_Level) apply. Items below the floor cannot use that variant. If a group would disappear, CraftPath retains its highest level available on the item. This interprets modifier type as a PoB group. The exact handling of groups spanning multiple types is uncertain. Never infer measured odds from these lists.

- An ordinary Magic item has one prefix and one suffix slot. A Rare normally has three of each, adjusted for explicit base-specific deltas. One modifier can occupy each group. Unknown explicit text, unsafe overrides, unsupported rarities, unresolved variants, pending marks, missing level, corruption and other locks block modification.
- Annulment removes an eligible line. Selected [Sinistral and Dextral Omens](https://poe2db.tw/us/Omens) steer Regal and Exalted additions or Annulment and Chaos removals. Use the Omen first. A steered Chaos removal does not guarantee the side added. No combined Omen stacking is assumed.
- Alchemy shows the first pool for a fresh normal base and warns that four results follow. Magic Alchemy is withheld because retention interactions are unresolved. Divine can reroll values within tiers. Using it to improve one numeric minimum exposes other mutable rolls.
- [Essences](https://poe2db.tw/us/Essence) with resolved forced rows can upgrade Magic to Rare. [One crafted modifier](https://poe2db.tw/us/Crafted_Modifiers) occupies a real slot. Ordinary and Perfect methods refuse an existing crafted modifier. A Perfect Essence removes one random modifier and adds its own. When that side is already full, the removed line comes from the same side ([guide](https://mobalytics.gg/poe-2/guides/essences), last updated September 2025; not confirmed by an official 1.0 source). The [Sinistral](https://poe2db.tw/us/Omen_of_Sinistral_Crystallisation) and [Dextral](https://poe2db.tw/us/Omen_of_Dextral_Crystallisation) Omens of Crystallisation limit the removal to prefixes or suffixes, and are suggested only when they narrow what can be lost. Using one against a full opposite side is not modeled. Stats that only a Perfect Essence adds can be chosen as goals, one per item. The Breach maximum-quality effect is both crafted and fractured. Unresolved, corrupted or display-only combinations fail closed. Specialty outcomes outside ordinary goal groups are reference-only.
- [Fracturing](https://poe2db.tw/us/Fractured_Modifiers) needs at least four fracturable modifiers on a Rare. A desecrated line cannot be fractured and fractures cannot be changed. The planner conservatively excludes another fracture on already fractured items. Locking a random modifier alone never counts as meeting a goal.
- [Forgemarks](https://poe2db.tw/us/Forgemarks) use Iron for weapons and quivers, Hide for armour and belts, and Gold for rings and amulets. The live item tooltips under **Reforge Your Items** on [GGG's Full Release page](https://pathofexile2.com/fullrelease#conquerors), checked December 15, 2026, limit **Crimson Iron, Scarlet Hide and Vermilion Gold to item level 64 or below**. This is a maximum item level, not a minimum modifier level or currency drop level. Mark suggestions require a Rare with no prior fracture. No limit was found for Greater and Perfect materials on December 24, 2026: that page shows no tooltip for them, several guides list a cap for the basic materials only, and [one guide](https://conquestcapped.com/guides/path-of-exile-2/fractured-reforging/) applies them to item level 82 gear. They are offered with a warning to read the tooltip first. Crafted and desecrated targets are excluded. The projected ordinary pool after freeing the selected slot is a reference. Replacement probabilities and rare interactions are unknown. Paste after reforging.
- Weapon DPS sums displayed average damage across all ranges of each type times displayed attacks per second. Total includes Chaos. Do not apply local rolls or quality twice. Character damage, skills, conversion and build-specific benefits require separate evaluation.

### Special cases verified during remediation

- The [modifier count keyword](https://poe2db.tw/us/Changes_to_Allowed_Modifier_Count) applies to the resulting rarity. A [Dusk Ring](https://poe2db.tw/us/Dusk_Ring) supports two prefixes and no suffixes when Magic, then four and two when Rare. A Normal item remains empty. Magic Penumbra and Tenebrous rings and amulets and transitions to those Magic states are withheld until evidence resolves the negative nominal limit. Their Rare layouts remain supported.
- Only one ordinary desecrated line is supported. Keep desecrated lines separate from crafted and fractured origins. A crafted fracture is legal. A recognized Breach line without an explicit fracture needs advanced text and review. Never infer permission to change the line.
- The [Act 3 rename](https://pathofexile2.com/en/community/post/683/comment/1569) concerns the old campaign station. The [Forgemark instruction](https://poe2db.tw/us/Forgemarks) uses the Reforging Bench. See the [workflow with Varric](https://games.gg/path-of-exile-2/guides/path-of-exile-2-reforging-guide/).
- A displayed total requires verified attack speed and complete applicable damage fields. Valid pure elemental or chaos bases can have zero physical damage. Incomplete inputs retain verified subtotals as partial. A conditional line does not establish an unconditional value.
- Each Essence grade needs a matching effect, group, side and reachable row. Greater Battle can force accuracy on eligible quivers. A transformed starting price assumes the target base has already been obtained and excludes conversion.

## Price provider

The current league is pinned in `prices_ninja.py`. The browser requests the [poe.ninja exchange overview](https://poe.ninja/poe2/economy/conquerors-of-wraeclast/currency) through the server only on refresh. A successful observation remains usable for 15 minutes from its original retrieval. Each worker has a single in-flight refresh and backs off on network failure or HTTP 429. A versioned snapshot is atomically saved to the configured shared cache; other workers and the CLI can read the same dated observation. Old unversioned, malformed, future-dated and wrong-league files are ignored. A failed cache write leaves the successful process-local observation available and reports the sharing failure. The client has a six-second read timeout and bounded payload. Recheck the step's source. PoE2 Scout returned non-JSON during validation and is not a runtime fallback.

Currency lines are measured in the provider's primary unit. Multiply by Exalted per primary and divide by Exalted per selected unit. Core cross rates use the reciprocal when appropriate. Every plan includes currency identifiers, league, per-rate sources, provider retrieval time when used, conversion rates, denomination, availability and provenance. Manual entries are private scenario inputs. One unit equals itself even offline. Missing conversions and stale feed data are excluded. Greater and Perfect variants require their own prices.

A listing price is a manually supplied ask in the selected unit. A partial item's cost excludes finishing, and a normal base price excludes all rolls. The combined opening spend includes the first displayed action when both prices exist. No automated purchases, account scraping or completed-sale claims. An existing local-only price-check API is retained for compatibility, outside the guided workflow and untested with credentials. The public server blocks session submission and authenticated trade.

The server rejects an explicit conflicting league before updating its cache. Missing provider identity is labeled as configured only. A conversion depends on both component rates. Once a provider input expires, the route needs fresh prices for its cost and affordability. Identity and independent manual conversions remain usable.

Amounts in the selected currency use a step of 0.00000001. Inputs and cumulative spending run from zero through 10,000,000. Exchange rates are separate positive ratios. Convert each unit cost once with decimal half-up rounding. A conversion below one step or above the amount ceiling is unavailable. Add the resulting costs, asks and payments exactly. An opening commitment is the ask plus one action. It gives no bound on finishing cost.

## Deliberately unsupported or incomplete

- Exact live spawn weights, calibrated empirical intervals, complete-cost percentiles for general strategies and unbounded optimization. See [the lab](SOLVER.md) for supported synthetic distributions.
- Unknown or ambiguous modifiers, incomplete clipboard exports, non-English text, certain advanced layout variants, unidentified, mirrored, corrupted and unique equipment. The exact game copy may omit annotations. Review each match. Manual correction means editing and rechecking the paste.
- Full Well of Souls reveals, Putrefaction probabilities, Abyssal outcomes, rarer Omens, multiple pending marks, Bloodmarks and upgrading Forgemarks. Upgrading marks are campaign-limited to Acts 1 and 2 and item level 35 or lower. A paste cannot establish campaign context.
- Fluxes now transform a single random modifier. The replacement mapping is unverified. Celestial Alloy on martial weapons now gives critical chance. Alloy combinations, rune changes, socket-cap exceptions, corruption methods, Verisium upgrade recipes and conversions have no execution plan. The UI lists conservative quality and socket references. Use an already transformed Runeforged base.
- Nineteen ambiguous names, variant-dependent amulets, four unconfirmed class pools, eight unresolved Essence IDs and the other [catalog exclusions](DATA_UPDATE.md) require additional evidence. They can be browsed with availability labels. Historical guides are accessible with patch and review notices; their old recipes and costs are not current executable recommendations. Profit estimates with unknown weights remain unsupported. No character-specific PoB integration or native desktop update is included.

## Plan priority

`POST /api/plan` accepts an optional `priority` of `safest`, `cheapest` or `route`. Without it the previous order applies. Lines the user protected always rank first.

- `safest` orders by guaranteed result, number of lines at risk, whether the price is known, share of the eligible pool that meets a goal, then price. Steps without a price are ordered by fewest materials instead.
- `cheapest` orders by `estimate`: step price divided by that share. On an open Rare, each expected miss also adds one Orb of Annulment. This is a lower bound because the Annulment is itself random. Steps with an unknown price, or no way to hit a goal, come last.

- `route` orders steps like `cheapest` and adds a `route` object from the scenario solver: the lowest modeled cost to reach every required goal, from the owned item, from a normal base when its price is entered, or by buying. The solver first keeps every protected line. If no route exists that way, it allows losses and sets `risks_protected`. Forgemarks and minimum rolls are outside the model. `direct` is the plain sum of the listed steps, as if each one worked the first time. `total` is the expected cost including misses.
- Forgemarks: an item can be reforged once, so one step marks every unprotected line that is not already a goal and whose side still needs one. Its cost is one mark per line and `estimate` is null because a miss cannot be retried. [Several marks before one reforge](https://gamerblurb.com/articles/poe-2-forgemark-guide-how-to-use-forgemarks-10) and [no second Forgemark reforge](https://www.u4gm.com/path-of-exile-2/blog-poe-2-forgemark-crafting-how-reforging-works-in-1.0) appear in several player guides. That a replaced prefix stays a prefix comes from [one guide](https://poe2crafting.com/guides/poe2-reforging-bench-forgemarks) and is unconfirmed, so marks are suggested only where that rule still allows a goal.

The share uses estimated modifier weights and is used for ordering and cost only. It is never returned as a chance. Real modifier weights are not published. The response's `odds` object names the source:

- `community`: weights from Craft of Exile and PoE2DB for 62 of the 67 equipment pools. PoE2DB's 1.0.1 values are used for daggers, cannons and the weapon skill-level suffixes, where it differs. With `borrowed` true, nobody has published numbers for the item type (swords, traps, all-attribute armour) and each stat takes the most common weights on similar items.
- `equal`: every eligible modifier counts the same. Used for the whole plan when the pool or any wanted stat has no estimate. That covers Grasping Mail. Claws, flails and axes also have none, but they are not craftable here because their availability is unconfirmed.

## Genesis Tree stats

79 ring and 78 belt modifiers can only appear on items grown at the Genesis Tree. The tree's own passives say grown items "can roll additional" minion and caster modifiers, and [PoE2DB](https://poe2db.tw/us/Rings) and Craft of Exile leave them out of the normal ring and belt pools. The PoB export tags every ring and belt base for them so its editor can build grown items. CraftPath still reads them on a pasted item but never offers an orb to add one (`data/genesis_only.json`). Whether an orb can add one to an item that was grown is not confirmed. Grasping Mail keeps them, because PoE2DB lists them in its normal pool.

## Work benches

| Bench | Used for | Limits |
| --- | --- | --- |
| Varric's Reforging Bench | Marking every line to change, then reforging once | Basic marks stop at item level 64. Greater and Perfect marks carry a warning because their item level limits are unconfirmed. |
| Forgemaster's Bench | 3 Lesser Essences into 1 Essence, and 3 Essences into 1 Greater Essence, for 19 families | No recipe makes a Perfect Essence. Combining three equipment items is not planned because the result is a random item. |

Recipes come from the [poe2db Reforging Bench page](https://poe2db.tw/us/Reforging_Bench), read 2026-12-24. No bench fee is listed in the sources checked, so only materials are priced. A recipe replaces the direct price only when it costs less or no direct price is known.

## Price sources

poe.ninja supplies live prices. Its [API notes](https://poe.ninja/docs/api) allow economy requests with caching. When one of its feeds fails, `prices_official.py` fills the missing names from the game's public [Currency Exchange endpoint](https://www.pathofexile.com/developer/docs/reference), which needs no sign-in and reports completed hours only. The price label names each source used. The trade website itself is not read: the [terms of use](https://www.pathofexile.com/legal/terms-of-use-and-privacy-policy) prohibit automated extraction.

[Craft of Exile](https://www.craftofexile.com/weightings?game=poe2) publishes estimated modifier weights from recombinator results and trade listings. It says they may contain errors and may change with patches. [PoE2DB](https://poe2db.tw/us/Modifiers) shows 1.0.1 modifier values with weights; on the pools compared, 499 of 506 weighted families match Craft of Exile exactly and the other seven are weapon skill levels. It does not say how the weights were measured. The 1.0.1 patch notes do not mention weights.

No license or reuse terms were found on Craft of Exile. PoE2DB marks its wiki content CC BY-NC-SA 3.0, so this use must stay non-commercial. The project owner decided on 2026-12-24 to use the numbers with credit and to remove them if either site objects. To remove them, delete `data/coe_weights.json` and both snapshot files, or set `CRAFTPATH_COE_ODDS=off`. Plans then use equal odds.
