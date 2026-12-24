# Updating CraftPath game data

The [schema 2 manifest](data/provenance.json) records the retrieval date, SHA-256 of every input with LF line endings, source URLs, generation command, and validation summary. The [comparison](data/DATA_DIFF.md) reports additions, removals and tier changes against CraftPath main at `96b938e`. The [PoB license and game data credit](data/POB_LICENSE.txt) accompany the generated records.

## Reproduce this release

On December 24, 2026 the latest [Path of Building PoE2 release](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/tag/v0.28.0) and latest upstream data commit were [e149e23ace8f0af29a50b385d0703c28b3b74701](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/tree/e149e23ace8f0af29a50b385d0703c28b3b74701/src/Data). PoB v0.28.0 carries the 1.0.1 jewellery values. The patch review reaches [1.0.1](https://pathofexile2.com/community/post/24252). PoB still marks its one Puppet Master sceptre row ineligible, although 1.0.1 enabled two such modifiers. Sceptres carrying one are held for review instead of planned. The export can lag live changes. Check the official [launch notes](https://pathofexile2.com/community/post/683/comment/1569) and [live updates](https://pathofexile2.com/en/news/1758) before treating a mechanic as supported.

From the repository root, use Python 3.11 or newer. These checks download the pinned text inputs to temporary storage and leave tracked files alone. The comparison requires the baseline commit to exist locally.

```sh
python build_pools.py --check --compare-ref 96b938e
python -m unittest -v test_data
```

For a shallow checkout, omit `--compare-ref 96b938e` to check everything except the comparison. For offline validation, point `--source` to a local copy of the pinned PoB repository containing `LICENSE.md` and `src/Data`. A source hash mismatch on a pinned revision aborts generation.

```sh
python build_pools.py --source ../PathOfBuilding-PoE2 --check
```

## When a new patch lands

1. Read official patch notes, league changes and recent hotfixes. Inspect the newest upstream release and changes since its tag. Confirm the release includes the relevant game export. GitHub CLI can identify the release and recent data commits.

   ```sh
   gh api repos/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest --jq .tag_name
   gh api "repos/PathOfBuildingCommunity/PathOfBuilding-PoE2/commits?path=src/Data" --jq '.[0].sha'
   gh api repos/PathOfBuildingCommunity/PathOfBuilding-PoE2/commits/v0.28.0 --jq .sha
   ```

   Substitute the candidate tag in the last command. Pin its full commit, release, patch, review URL and retrieval date in `build_pools.py`. Compare upstream base filenames with `BASE_FILES`. Revisit excluded types, availability, modifiers and item-class aliases. Review the currency descriptions and operation registry separately. A source name alone cannot establish the behavior of a currency.
2. Work on a feature branch. Verify a clean starting state and record the pre-update commit. To compare against the current checkout before committing updates, run the following commands.

   ```sh
   git status --short
   git rev-parse HEAD
   python build_pools.py --dry
   python build_pools.py --compare-ref HEAD
   python build_pools.py --check --compare-ref HEAD
   python -m unittest -v test_data
   python test_crafts.py
   git diff --check
   git status --short
   ```

3. Inspect `data/DATA_DIFF.md`, new untracked files, removed pools, eligibility changes, tier ceilings, and the unresolved essence IDs. The generator rejects unexpected weight encodings and tag combinations. Investigate changes before updating the sentinel tests. If a class is removed, explicitly retire its old pool as an empty compatibility file and remove it from the index.
4. Review prices and league configuration independently. Run the full project checks, both Ice Shot flows and the browser checks before release. Commit the generated files and matching code together. Restart running workers to reload the immutable catalog. To roll back, use the prior application revision and its matching dataset together.

## How the catalog works

- `item_bases.json` maps 1,518 English names to 1,549 PoB metadata IDs. Nineteen names have alternatives in `variants`. Their first record is also one possible variant. Check `ambiguous` before using base stats. The `req` object is an equipment requirement. Quality and socket fields are PoB base properties. Do not substitute these values for the item's actual item level, rolls or socket count.
- `bases_index.json` contains 67 pool tokens. Each token groups bases only after checking that **every** exact tag set yields the same ordinary and lord-specific rows. The generator follows upstream [GetModSpawnWeight](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/e149e23ace8f0af29a50b385d0703c28b3b74701/src/Classes/Item.lua) key order, including explicit zero. The `ranged` exclusion takes priority over the broader `two_hand_weapon` tag. Casters with elemental restrictions, the Trarthan Cannon and armour with ring modifiers have separate pools.
- Each ordinary `<token>_mods.json` retains ID, group, side, level, display lines, numeric ranges, affix name and tags. The derived tier is the descending rank of distinct minimum levels within a matching group, side and normalized text pattern. T1 is the highest eligible tier across the base's full level span. A lower item level restricts available rows without renumbering them. Fixed numbers remain in the text. Tier ranking is a display convention and does not imply exact roll odds.
- `essences_by_class.json` uses the upstream essence class, including Warstaff and the shield subclasses. `essence_mods.json` resolves 121 forced IDs. Eight display or passive references lack an ordinary affix definition, and Essence of the Abyss has no forced row. The manifest lists these gaps. A forced row alone never establishes legal use. `desecrated_mods.json` and `desecrated_per_base.json` give exclusive lord candidates and counts. Ordinary reveals and lord selections have unresolved odds.
- `currency_names.json`, `runes.json`, `verisium.json` and `base_renames.json` are reference tables. Runeforged bases can have different stats, as in [Runeforged Dualstring Bow](https://poe2db.tw/us/Runeforged_Dualstring_Bow). Treat acquiring a transformed base separately from executing a conversion. Fracturing and ordinary [Forgemarks](https://poe2db.tw/us/Forgemarks) change item state. They do not add another ordinary modifier class.
- The PoB snapshot includes datamined rows without evidence of league availability. Axe, claw and flail records carry `availability: unconfirmed`. Legacy pure INT and DEX/INT shield pools have no matching base and are retired. Traps now have a dedicated pool. `reference_bases.json` retains excluded types and hidden, unique or event records by ID. `coin_reference.json`, `crafted_reference.json` and `corruption_reference.json` preserve separate source rows for inspection. The crafted reference covers IDs containing Crafted, which can include historical effects. Prospero's Coin, charms, flasks, fishing rods, jewels, transcendent limbs and unique items do not use ordinary equipment plans.
- `build_weights.py`, `build_desecrated.py` and `gen_all_bases.py` use the same CLI to prevent mixed revisions. The older `pob_loader.py` one-pool command supports inspection outside the shipped data folder. The prior raw desecration scrape and legacy trade/guide data are historical and outside this generated catalog. See [weight limitations](WEIGHTS_HOWTO.md).
