# Unreleased · One look on every page

- Equipment, guides, methods and the lab share the planner's dark and gold look, header and footer.
- Equipment is chosen from the planner's nested menu, with a picture of each base. This replaces the three dropdowns.
- Guides, methods and material references show item pictures where one exists.

# Unreleased · Fixes from the full build check

- When a craft needs a Perfect Essence, the page now shows the step that sets it up, such as adding a line for the Essence to remove. Before, that step was named but missing.
- Safest and Cheapest step no longer use a Perfect Essence early and then say to start over. They add the other stats first.
- Well of Souls crafts can now say to start on a new base, after a missed reveal or when going on costs more than a new item.
- A craft whose only goal comes from the Well of Souls or a Perfect Essence now has steps from a normal or magic base.
- With no price entered, a normal base counts as 1 Exalted Orb, and the page says so. Before, full routes assumed you never start over, which made totals far too high.
- When the server runs out of time on an item in hand, the page no longer tells you to start over. A step that is certain to finish the item is found without that search.
- When the only way on could remove a stat you want to keep, the page names that step, and the button and checkbox that allow it.
- Cheapest step no longer asks for missing prices when a Fracturing Orb with a known price comes first.

# Unreleased · Well of Souls

- Stats that only the Well of Souls can reveal can be chosen as goals, one per item.
- Bones and their Omens are planned as steps, with live prices. The page changes colour and says to go to the Well of Souls.
- The last open slot on that side is kept for the bone.
- No reveal odds are published, so these steps show no chance, and a full route has no total while such a stat is still missing.

# Unreleased · Lock a stat, then reroll

- Full routes can use a Fracturing Orb to lock a line when that lowers the rough total. The step says how many lines would be a wrong lock.
- Omen of Whittling is offered with Chaos Orbs. Only the lowest level line counts as at risk, or every tied line.
- The lock search has a time limit. On a small server a hard item can run out of time, and the route is then shown without a lock.
- After a Fracturing Orb, the result says which line was locked and whether it is one you want.

# Unreleased · Perfect Essence stats

- Stats that only a Perfect Essence can add, such as +2 to Level of all Attack Skills, can be chosen as goals.
- Omens of Crystallisation are suggested when they keep your good lines safe from a Perfect Essence.
- Perfect Essences now work on an item whose matching side is full. One line on that side is removed.

# Unreleased · Keep a good item, leave a bad one

- Cheapest finished item no longer says to start on a new base right after a hit. Lines set to Keep used to rule out ever starting over later, which made the item in hand look far too dear.
- An item with a line it can lose is also planned by working around that line, so part-made items are not given up too early.
- Safest step compares cost between steps that risk the same, and puts one-try Forgemarks last.
- Safest step and Cheapest step suggest a new base when finishing this item is likely to cost more. This needs a normal base price. Without one, the page asks for it when the next step looks too dear.
- When every line is set to Keep, the page names the lines to set to Can lose.

# Unreleased · Full routes and Forgemark advice

- Full routes no longer give up early on ordinary items such as boots with movement speed and three resistances.
- The route search is several times faster, so more items get a full answer on a small server.
- Totals warn when no normal base price was entered, because the route then never starts over.
- The full route also shows what it costs if every step works the first time, next to the average that includes misses.
- Forgemark steps now mark every bad line before the single reforge, price one mark per line, and say that a miss is permanent.
- Forgemarks are no longer suggested where they could not produce a wanted stat.

# Unreleased · New planner pages

- Setup is one page: your item on the left, up to 3 prefixes and 3 suffixes in the middle, the finished item on the right. Bases are picked from nested menus.
- Start crafting opens the step page: your item, what to do and where to paste the result, then the updated item with Continue, Go back and Bricked. A pasted result is recorded only after one of those is pressed.
- Bricked keeps the spending total and offers a new base with the same goals, or the same item with new goals.
- Bench steps name the bench and change the look of the page. Well of Souls steps are still not planned.
- Compare keeps the earlier list of options. Budget is now optional and amounts start in Exalted Orbs.
- Item and currency pictures from the game, belonging to Grinding Gear Games. See [how to swap or remove them](static/game/README.md).

# Unreleased · Step back, other routes and saved crafts

- Step back and Step forward move between recorded results. Item, goals, protection and spending return to that point. Nothing is undone in the game.
- Recording a different result from an earlier point starts another route. The old one is kept, and History lists them all.
- The newest 10 crafts are saved in this browser and can be continued or deleted from the first page. They do not follow you to another device or browser.
- Removed the donation link from every page.

# Unreleased · Cheapest or safest plans, and work benches

- Choose the safest next step, the cheapest next step or the cheapest finished item before planning. Safest puts guaranteed steps first, then the fewest lines at risk. Cheapest orders steps by a rough cost to get the next stat, counting likely misses. Protected lines come first in both.
- Cheapest finished item shows a full route and compares finishing your item, starting from a normal base and buying.
- Each step says whether it can miss and what it puts at risk.
- Bench steps appear where they apply: Varric's Reforging Bench for Forgemarks, and the Forgemaster's Bench when three lower Essences cost less than buying the higher one.
- Live prices now also cover Essences, Omens and Forgemarks. If poe.ninja fails, the game's own hourly trade history fills the gap.
- Greater and Perfect Forgemarks are offered, with a warning to read the tooltip because no item level limit is confirmed.
- Rough costs and full routes use players' estimated odds from [Craft of Exile](https://www.craftofexile.com/weightings?game=poe2) and [PoE2DB](https://poe2db.tw/us/Modifiers). Swords, traps and all-attribute armour borrow from similar items. Each estimate says which. The game does not publish real odds.
- Fixed: picking a base in the odds lab before its goals finished loading left the goal list empty.
- Rings and belts no longer offer orbs for stats that only grow on the Genesis Tree. Pasted items that have them still import.

# Unreleased · Patch 1.0.1 data

Reviewed through 1.0.1 on 2026-12-24. PoB2 v0.28.0 at e149e23ace8f0af29a50b385d0703c28b3b74701 supplies the eligibility catalog. See the [comparison](data/DATA_DIFF.md).

- New values for 16 ring and 6 amulet modifiers, eight new base names, lower attribute requirements on some body armours and the Sanguar material names.
- Items rolled before 1.0.1 still import. Their old ring and amulet values resolve to the same tier.
- Shield and quarterstaff pools keep their existing names although the export now splits them into separate types. Saved goals and archived guides are unaffected.
- The two Puppet Master sceptre modifiers enabled in 1.0.1 are not in the export yet.

# Guided CraftPath for PoE2 1.0

Reviewed through 1.0.0b Hotfix 2 on 2026-12-15. PoB2 v0.26.0 at 3d6df1a6600976d50131baa5698e606f31e51db5 supplies the eligibility catalog. See the [comparison](data/DATA_DIFF.md).

- A guided workspace replaces the old web entry. Protect rolls, compare a purchase, partial, owned or normal start, record costs, replan from a fresh paste and export JSON. Two Ice Shot examples are included.
- Corrected ordered tag exclusions, crafted affix loss, losing tiers in denominators, accepted-tier occupancy, forced removal/addition legality and improper cyclic policies.
- Independent release review corrected basic Forgemark eligibility: Crimson Iron, Scarlet Hide and Vermilion Gold are capped at item level 64. Higher-tier mark execution is withheld pending full restriction verification. Acceptance tests now reject the illegal level-82 Crimson route and use Exalted on a partial Primed Quiver for spending/replanning.
- New price snapshots expire. Unavailable rates stay unknown. Hypothetical odds and expected costs require explicit consent.
- API migration required. Older automatic profit recommendations and unverified guides are disabled. No database migration. The desktop binary is unchanged.
- See [mechanics and limits](MECHANICS.md), [checks](PROGRESS.md) and [release instructions](DEPLOY.md). No production publication is implied.

### Release audit follow-up

- Prevent duplicate spending on a failed result. Scope unfinished payments to their action. Export current and historical plans separately.
- Validate quote identity, expire dependent conversions and keep commitments and history consistent to eight decimal places.
- Reject contradictory clipboard text and unsupported modifier origins. Show partial weapon damage when totals are unknown. Check special item capacities at the resulting rarity.
- Correct Essence reach, transformed-base notices and laboratory availability. Improve field boundaries, phone pricing and preset feedback.
- See the [remediation report](qa/remediation/REPORT.md) for the supported scope, revised assertions and retained restrictions.

## Historical release below

The following notes describe the earlier game data and desktop package.

# CraftPath v1.0.0; first release

A Path of Exile 2 crafting cost & path optimizer for the Runes of Aldur league (patch 0.5).

## What it does
- Cheapest expected crafting path to your target mods, with per-step odds and cost
- Full 0.5 system: currency, essences, omens, desecration, putrefaction (with lord-forcing)
- "Craft it or buy it" budget verdict
- Desktop version adds live market price-check and profit scanning (your own PoE session)

## Two editions
- **Online:** free crafting optimizer, no install, no login. Live at https://craftpath.onrender.com
- **Desktop (download below):** optimizer + live market features, runs locally with your POESESSID like Path of Building

## Install (Desktop)
1. Download CraftPath-Desktop.zip below and unzip
2. Install Python 3.12+ (add to PATH)
3. pip install -r requirements.txt
4. Copy RUN_DESKTOP.bat.template to RUN_DESKTOP.bat, then double-click it
5. Open http://127.0.0.1:5000; enter your POESESSID in the app's settings to enable live market pricing

Your session cookie stays on your machine, like Path of Building.

## Accuracy
Desecrated pools and omen modeling are verified against PoE2DB; solver math matches Monte Carlo. Mod weights for non-dagger bases are flat-uniform estimates (real weights aren't in game files). The app labels its confidence throughout. Alloy crafting mechanics are documented but odds are not yet modeled (per-alloy mods not yet datamined; see ALLOY_NOTES.md).

Not affiliated with GGG. Trade API used for personal, non-commercial use only.
