# CraftPath

CraftPath is a public Path of Exile 2 crafting planner, equipment reference and probability lab for players of any class. Browse weapons, armour, jewellery and offhands; choose your own modifiers; compare buying, finishing an item and starting from a normal base. Examples are optional starting points, not restrictions to a particular build.

Use the guided planner for legal next actions, modifier protection and actual spending. Use the probability lab to compare complete policies within an explicitly selected hypothetical model. Paste the actual item after each in-game action. You perform every trade and craft yourself.

**Review build for Conquerors of Wraeclast.** Crafting-related changes reviewed through [1.0.1](https://pathofexile2.com/community/post/24252) on December 24, 2026. The [PoB2 v0.28.0 export](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/tree/e149e23ace8f0af29a50b385d0703c28b3b74701/src/Data) is from December 24. A later hotfix may precede a corresponding data update. Catalog membership indicates eligibility. Actual spawn weights remain unknown.

## Run locally

Use Python 3.11 or later in an isolated environment. From the project root, run the following commands.

```sh
python -m venv .venv
# Activate on Windows PowerShell with .\.venv\Scripts\Activate.ps1
# On macOS or Linux use source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open [the planner](http://127.0.0.1:5000/). No login, game credentials or network refresh is needed to browse the library or plan a supported craft.

## Tools for every equipment family

| Tool | What it provides |
| --- | --- |
| [Craft planner](http://127.0.0.1:5000/) | Paste an owned item or select a family, equipment class and exact base. Choose up to six compatible goals, protect existing modifiers, compare supplied asks and record actual spending. |
| [Equipment and modifiers](http://127.0.0.1:5000/equipment) | Browse all 67 catalog pools and exact bases, with availability labels. Inspect ordinary and desecrated modifiers, item-level requirements, Essence sources and contextual official trade links. |
| [Guides](http://127.0.0.1:5000/guides) | Editable current goal templates for every supported pool, plus all 39 historical class/slot/budget recipes from the previous site. Historical steps and prices remain visibly marked with their original patch. |
| [Methods and materials](http://127.0.0.1:5000/methods) | Search crafting methods, currencies, Essences, runes, desecrated modifiers and other extracted references. A reference entry does not establish that an operation is executable or an item is currently obtainable. |
| [Probability lab](http://127.0.0.1:5000/lab) | Model a fresh base or a validated owned item, with explicit hypothetical weights, entered prices, method restrictions and success/failure branches. Search bounds and any fallback policy are disclosed. `/legacy` remains an alias. |

The catalog retains unavailable and unresolved records for discovery, while executable planning still requires a supported exact base. The earlier six character-class categories help locate archived guides; the current planner and templates are equipment-based and do not require your class to appear in that archive.

## Using CraftPath

1. **Setup, your item**. Paste one English game or trade item, or pick a base from the menus. Check rarity, item level, implicits and every rolled value. If a line is unresolved, choose **Edit item** and correct the paste. Advanced copies with affix headers and ranges can separate overlapping tiers. Never erase an unknown modifier to open a slot. Existing modifiers start protected. Uncheck only those you would sacrifice.
2. **Setup, the stats you want**. Open a slot and select the weakest acceptable tier. T1 is strongest within the full pool. Lowest roll applies to the first number. Preferred goals become candidates once required goals are met. Optional goals describe acceptable results without triggering another roll. Leave a slot on **Any stat is fine** when you do not need it.
3. **Setup, options**. Choose the safest step, the cheapest step or the cheapest finished item. Budget, asking prices, allowed materials and risk are in the sections below. Use **Prices** to refresh the exchange or enter Exalted Orbs per currency. After recording a payment the unit is fixed. Expanding the risk setting allows protected losses, so leave it off unless you have weighed those consequences.
4. **Craft**. Follow the step, then paste the entire updated item and enter what you spent. A blank amount uses the cost shown. Nothing is recorded until you choose. **Continue** records the result and plans the next step. **Go back** returns to before the step and keeps the attempt in **History**. **Bricked** records it, then starts on a new base or lets you change the goals. A step at a work bench names the bench and changes the look of the page.
5. **Compare**. See the current ask and the initial commitment for each route, or open the steps of another one. A low opening spend says nothing about total completion cost. Unpriced steps are conditional. Choose **Export plan** to keep a copy elsewhere. JSON exports include your pasted text and history. Keep them private. Use **Step back** or **History** to return to an earlier result and try another route. Crafts are saved in this browser only.

Amounts accept up to eight decimal places, including payments in the selected unit. Exchange quotes that rely on a provider rate expire after 15 minutes. A manual rate for one currency can still require a provider rate for another. Refresh before comparing costs. You can record an action you already took after its estimate expires.

If a result fails to save, retry in the same item, strategy, action and currency. Switching context clears the draft. A successful entry is a separate payment even if it looks identical to the last one. Changing settings invalidates the recommendation. The export keeps current spending and remaining budget together and labels an older calculation separately as historical.

### Goals and examples

Current templates are editable goals using actual compatible modifier groups. They are not completed-item price estimates, best-in-slot promises or guaranteed recipes. Start with the equipment you need, then adjust tiers, priorities and your own budget. The original bow and full-quiver fixtures remain available for exploring occupied slots and physical weapon DPS, alongside equipment-wide templates.

### Shared exchange snapshots

`python prices.py` refreshes an observation when due, prints it and atomically saves the versioned `prices_cache.json` snapshot. Web workers in the same installation read newer observations without restarting. Set `CRAFTPATH_PRICE_CACHE` to use a different shared path. The original provider timestamp and league are retained; reading a file does not restart its 15-minute lifetime. Invalid, wrong-league, future-dated and old unversioned caches do not supply prices. Missing rates still require explicit manual scenario inputs.

## Maintainers

- [Repair report, release limits and screenshots](qa/remediation/REPORT.md) · [Original audit](qa/REPORT.md)
- [General-purpose feature restoration and parity](RESTORATION.md)
- [Mechanics, price provider and limits](MECHANICS.md) · [Probability model and safeguards](SOLVER.md)
- [Rebuild the data](DATA_UPDATE.md) · [Manifest](data/provenance.json) · [Data comparison](data/DATA_DIFF.md) · [PoB license and credits](data/POB_LICENSE.txt)
- [Architecture and tests](DEV_NOTES.md) · [Release and rollback](DEPLOY.md) · [Release notes](RELEASE_NOTES.md) · [Implementation record](PROGRESS.md)
- [Engineering guide](ENGINEERING.md) · [Documentation index](DOCUMENTATION.md) · [Release policy](RELEASE_POLICY.md)

Independent fan project. Path of Exile and associated game data belong to Grinding Gear Games. CraftPath is unaffiliated with Grinding Gear Games.
