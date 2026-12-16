# Mechanics and evidence

Reviewed December 15, 2026 against the [official launch notes](https://pathofexile2.com/community/post/683/comment/1569), [live updates](https://pathofexile2.com/en/news/1758), [1.0.0b](https://pathofexile2.com/en/community/post/8442), [Hotfix 1](https://pathofexile2.com/en/community/post/8957) and [Hotfix 2](https://pathofexile2.com/en/community/post/9380). The [schema manifest](data/provenance.json) pins the underlying export separately. All examples and screenshot prices are illustrative.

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
- [Essences](https://poe2db.tw/us/Essence) with resolved forced rows can upgrade Magic to Rare. [One crafted modifier](https://poe2db.tw/us/Crafted_Modifiers) occupies a real slot. Ordinary and Perfect methods refuse an existing crafted modifier. Perfect Essence candidates require a legal forced addition after every possible removal. The Breach maximum-quality effect is both crafted and fractured. Unresolved, corrupted or display-only combinations fail closed. Specialty outcomes outside ordinary goal groups are reference-only.
- [Fracturing](https://poe2db.tw/us/Fractured_Modifiers) needs at least four fracturable modifiers on a Rare. A desecrated line cannot be fractured and fractures cannot be changed. The planner conservatively excludes another fracture on already fractured items. Locking a random modifier alone never counts as meeting a goal.
- [Forgemarks](https://poe2db.tw/us/Forgemarks) use Iron for weapons and quivers, Hide for armour and belts, and Gold for rings and amulets. The live item tooltips under **Reforge Your Items** on [GGG's Full Release page](https://pathofexile2.com/fullrelease#conquerors), checked December 15, 2026, limit **Crimson Iron, Scarlet Hide and Vermilion Gold to item level 64 or below**. This is a maximum item level, not a minimum modifier level or currency drop level. Only these verified basic materials produce executable mark suggestions, on a Rare with no prior fracture. Greater/Perfect materials remain reference-only until their full usage restrictions are verified; abbreviated descriptions omit even the basic cap. Crafted and desecrated targets are excluded. The projected ordinary pool after freeing the selected slot is a reference. Replacement probabilities and rare interactions are unknown. Paste after reforging.
- Weapon DPS sums displayed average damage across all ranges of each type times displayed attacks per second. Total includes Chaos. Do not apply local rolls or quality twice. Character damage, skills, conversion and build-specific benefits require separate evaluation.

### Special cases verified during remediation

- The [modifier count keyword](https://poe2db.tw/us/Changes_to_Allowed_Modifier_Count) applies to the resulting rarity. A [Dusk Ring](https://poe2db.tw/us/Dusk_Ring) supports two prefixes and no suffixes when Magic, then four and two when Rare. A Normal item remains empty. Magic Penumbra and Tenebrous rings and amulets and transitions to those Magic states are withheld until evidence resolves the negative nominal limit. Their Rare layouts remain supported.
- Only one ordinary desecrated line is supported. Keep desecrated lines separate from crafted and fractured origins. A crafted fracture is legal. A recognized Breach line without an explicit fracture needs advanced text and review. Never infer permission to change the line.
- The [Act 3 rename](https://pathofexile2.com/en/community/post/683/comment/1569) concerns the old campaign station. The [Forgemark instruction](https://poe2db.tw/us/Forgemarks) uses the Reforging Bench. See the [workflow with Varric](https://games.gg/path-of-exile-2/guides/path-of-exile-2-reforging-guide/).
- A displayed total requires verified attack speed and complete applicable damage fields. Valid pure elemental or chaos bases can have zero physical damage. Incomplete inputs retain verified subtotals as partial. A conditional line does not establish an unconditional value.
- Each Essence grade needs a matching effect, group, side and reachable row. Greater Battle can force accuracy on eligible quivers. A transformed starting price assumes the target base has already been obtained and excludes conversion.

## Price provider

The current league is pinned in `prices_ninja.py`. The browser requests the [poe.ninja exchange overview](https://poe.ninja/poe2/economy/conquerors-of-wraeclast/currency) through the server only on refresh. Each worker caches a successful observation for 15 minutes, has a single in-flight refresh and backs off on network failure or HTTP 429. The client has a six-second read timeout and bounded payload. A different worker can lack a quote. Recheck the step's source. PoE2 Scout returned non-JSON during validation and is not a runtime fallback.

Currency lines are measured in the provider's primary unit. Multiply by Exalted per primary and divide by Exalted per selected unit. Core cross rates use the reciprocal when appropriate. Every plan includes currency identifiers, league, per-rate sources, provider retrieval time when used, conversion rates, denomination, availability and provenance. Manual entries are private scenario inputs. One unit equals itself even offline. Missing conversions and stale feed data are excluded. Greater and Perfect variants require their own prices.

A listing price is a manually supplied ask in the selected unit. A partial item's cost excludes finishing, and a normal base price excludes all rolls. The combined opening spend includes the first displayed action when both prices exist. No automated purchases, account scraping or completed-sale claims. An existing local-only price-check API is retained for compatibility, outside the guided workflow and untested with credentials. The public server blocks session submission and authenticated trade.

The server rejects an explicit conflicting league before updating its cache. Missing provider identity is labeled as configured only. A conversion depends on both component rates. Once a provider input expires, the route needs fresh prices for its cost and affordability. Identity and independent manual conversions remain usable.

Amounts in the selected currency use a step of 0.00000001. Inputs and cumulative spending run from zero through 10,000,000. Exchange rates are separate positive ratios. Convert each unit cost once with decimal half-up rounding. A conversion below one step or above the amount ceiling is unavailable. Add the resulting costs, asks and payments exactly. An opening commitment is the ask plus one action. It gives no bound on finishing cost.

## Deliberately unsupported or incomplete

- Exact live spawn weights, calibrated empirical intervals, complete-cost percentiles for general strategies and unbounded optimization. See [the lab](SOLVER.md) for supported synthetic distributions.
- Unknown or ambiguous modifiers, incomplete clipboard exports, non-English text, certain advanced layout variants, unidentified, mirrored, corrupted and unique equipment. The exact game copy may omit annotations. Review each match. Manual correction means editing and rechecking the paste.
- Full Well of Souls reveals, Putrefaction probabilities, Abyssal outcomes, rarer Omens, multiple pending marks, Greater/Perfect Forgemark execution, Bloodmarks and upgrading Forgemarks. Greater/Perfect modifier floors are known, but complete material usage restrictions are not verified. Upgrading marks are campaign-limited to Acts 1 and 2 and item level 35 or lower. A paste cannot establish campaign context.
- Fluxes now transform a single random modifier. The replacement mapping is unverified. Celestial Alloy on martial weapons now gives critical chance. Alloy combinations, rune changes, socket-cap exceptions, corruption methods, Verisium upgrade recipes and conversions have no execution plan. The UI lists conservative quality and socket references. Use an already transformed Runeforged base.
- Seventeen ambiguous names, variant-dependent amulets, four unconfirmed class pools, eight unresolved Essence IDs and the other [catalog exclusions](DATA_UPDATE.md) require additional evidence. Older guide and profit endpoints return explicit unsupported responses. No character-specific PoB integration or native desktop update is included.
