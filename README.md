# CraftPath

CraftPath helps Path of Exile 2 players decide whether to keep an item, buy a finished one, finish a partial base or craft from scratch. It works one step at a time. Paste the actual result to recheck occupied slots, protected modifiers, spending and the next decision. You perform every trade and in-game action yourself.

**Review build for Conquerors of Wraeclast.** Rules reviewed through [1.0.0b Hotfix 2](https://pathofexile2.com/en/community/post/9380) on December 15, 2026. The [PoB2 v0.26.0 export](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/tree/3d6df1a6600976d50131baa5698e606f31e51db5/src/Data) is from December 14. A later hotfix may precede a corresponding data update. Catalog membership indicates eligibility. Actual spawn weights remain unknown.

![CraftPath guided workspace](docs/screenshots/item-1440.png)

## Run locally

Use Python 3.11 or later in an isolated environment. From the project root, run the following commands.

```sh
python -m venv .venv
# Activate on Windows PowerShell with .\.venv\Scripts\Activate.ps1
# On macOS or Linux use source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open [the planner](http://127.0.0.1:5000/). No login, game credentials or network refresh is needed for guided planning. The [probability lab](http://127.0.0.1:5000/legacy) is an optional experiment with hypothetical uniform weights. Its results depend on the model, allowed methods and prices you enter.

## Using CraftPath

1. **Item**. Paste one English game or trade item, choose an exact normal base, or use one of the Ice Shot examples. Check rarity, item level, implicits and every rolled value. If a line is unresolved, choose **Edit item** and correct the paste. Advanced copies with affix headers and ranges can separate overlapping tiers. Never erase an unknown modifier to open a slot.
2. **Goal**. Select the weakest acceptable tier for each required stat. T1 is strongest within the full pool. Minimum roll applies to the first number. Preferred goals become candidates once required goals are met. Optional goals describe acceptable results without triggering another roll. Existing modifiers start protected. Uncheck only those you would sacrifice.
3. **Constraints**. Enter your budget, the maximum cost of an action, allowed currencies, and current asks in one unit. Paste a partial listing to evaluate its actual slots. Use **Prices** to refresh the exchange or enter Exalted Orbs per currency. Changing units before any spending keeps the entered amounts. Review them again. After recording a payment the unit is fixed.
4. **Plan**. Compare the current ask with the initial commitment for each route. A low opening spend says nothing about total completion cost. Unpriced steps are conditional. Check them before spending. Expanding the risk setting allows protected losses, so leave it off unless you have weighed those consequences.
5. **Execute**. Select one alternative action. Check the order, materials, affected lines, stopping conditions and pool. Record actual spending including any new base. Paste the entire updated item. The next plan uses the new state. Choose **Export plan** before reloading or closing the tab. JSON exports include your pasted text and history. Keep them private.

Amounts accept up to eight decimal places, including payments in the selected unit. Exchange quotes that rely on a provider rate expire after 15 minutes. A manual rate for one currency can still require a provider rate for another. Refresh before comparing costs. You can record an action you already took after its estimate expires.

If a result fails to save, retry in the same item, strategy, action and currency. Switching context clears the draft. A successful entry is a separate payment even if it looks identical to the last one. Changing settings invalidates the recommendation. The export keeps current spending and remaining budget together and labels an older calculation separately as historical.

### Ice Shot quiver

Choose **Ice Shot quiver** to load Demon Needle, a level 82 Serrated Quiver. Three prefixes and three suffixes are occupied. Keep +1 Projectile Skills protected. Mana on kill, critical chance and projectile levels are all suffixes. Only mark mana expendable if its loss is acceptable. Crimson Iron cannot be used above item level 64. Higher-tier Forgemark execution is withheld until complete usage restrictions are verified. Compare keeping this item with finishing a partial Primed Quiver. There is no guaranteed attack speed recipe.

For a replacement, compare an ilvl 82+ Primed Quiver with a 7–10% attack speed implicit. Look for +1 Projectile Skills and a 14–16% attack speed suffix already present. Paste the partial listing to see whether it still has room for cold damage, bow damage and projectile speed. The example budget is 100 Divine. The historical 20 Divine ask for Demon Needle is not a current quote or a sale.

### Ice Shot and Snipe bow

Choose **Physical bow** or paste your own. The example uses synthetic displayed properties. Start with flat physical, increased physical and attack speed. Adjust the minimums to fit available listings. Cold and projectile levels are preferred, and extra projectile chance is optional. The historical 495, 584 and 666 physical DPS examples at 300, 300 and 1,680 Divine are outside a 100 Divine budget. Look for a lower-tier partial within your limit and leave room for the first step. No live listing is implied. Compare actual build performance separately in Path of Building.

## Maintainers

- [Repair report, release limits and screenshots](qa/remediation/REPORT.md) · [Original audit](qa/REPORT.md)
- [Mechanics, price provider and limits](MECHANICS.md) · [Probability model and safeguards](SOLVER.md)
- [Rebuild the data](DATA_UPDATE.md) · [Manifest](data/provenance.json) · [Data comparison](data/DATA_DIFF.md) · [PoB license and credits](data/POB_LICENSE.txt)
- [Architecture and tests](DEV_NOTES.md) · [Release and rollback](DEPLOY.md) · [Release notes](RELEASE_NOTES.md) · [Implementation record](PROGRESS.md)
- [Engineering guide](ENGINEERING.md) · [Documentation index](DOCUMENTATION.md) · [Release policy](RELEASE_POLICY.md)

Independent fan project. Path of Exile and associated game data belong to Grinding Gear Games. CraftPath is unaffiliated with Grinding Gear Games.
