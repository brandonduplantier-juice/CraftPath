# Experimental expected costs

Use the guided planner for an owned or purchased item. The separate
`POST /api/solve` experiment requires `experimental: true`. It accepts a class
pool, item level, empty starting rarity, up to three ordinary modifier IDs,
and positive Exalted-unit prices. Results exclude the initial item. Include a
`White Base` price if buying a replacement of the same level is an option.
An unavailable quote disables the corresponding action. Never read an
unreachable result as a verdict on the item itself.

## What the odds mean

[Craft of Exile](https://www.craftofexile.com/weightings?game=poe2) describes
inference from recombination and, for certain classes, listings.
[PoE2 Forge](https://www.poe2forge.com/tools/crafting-simulator/) lets users
supply weights. Neither source provided a validated full table with sample
sizes and uncertainty for these 1.0 pools in the review on December 15, 2026.
CraftPath uses PoB's positive entries for eligibility only.

`probability.Provenance` distinguishes verified, empirically estimated,
user-supplied, assumed uniform, eligibility only and unknown evidence.
Empirical estimates are reserved for future use. No samples or uncertainty
intervals are inferred. The browser experiment assigns the same mass to
each eligible ordinary modifier ID, including every losing tier, and uses
uniform random removal among removable affixes. The Python solver also
accepts explicit synthetic weights for testing via `provenance="user_supplied"`.
Neither experiment predicts the game's true selection distribution.

A step's progress probability is the chance of adding any acceptable target.
It does not describe the probability of the entire example route. Inverse
probabilities and geometric budget formulas apply only to independent
identical repeated trials. A real craft often changes the next pool. The lab reports median, 90th percentile and chance within budget only when
a single-target fresh policy restarts after every miss. With action cost C,
restart price R and success probability p, n attempts cost nC + (n−1)R.
For the largest affordable n, the chance of finishing is 1 − (1−p)^n.
The initial base is already owned. Other policies withhold these metrics.

## State and scope

The model supports ordinary 1/1 Magic and 3/3 Rare equipment with standard
slots. It tracks occupied IDs and sides, group exclusions, qualifying
tiers, crafted and fractured flags and user protection. It rejects anonymous
counts. No step may risk a protected modifier. Fractured modifiers are
excluded from random removals. Special bases, numeric roll goals, locks and
existing items belong in the guided planner.

- [Core currencies](https://poe2db.tw/us/Currency) include Transmutation,
  Augmentation, Regal, Exalted, Chaos and Annulment with applicable tiers.
  [Minimum levels](https://poe2db.tw/Minimum_Modifier_Level) come from
  `crafting_rules.FLOORS`. Items below the floor cannot use the currency.
  The experimental exception treats a group as a modifier type and keeps
  its highest eligible level if the floor would exclude the entire group.
- [Steering omens](https://poe2db.tw/us/Omen) constrain the appropriate
  Regal or Exalted addition, or the Annulment or Chaos removal. Chaos then
  draws an ordinary addition from the recomputed pool.
- [Essences](https://poe2db.tw/us/Essence) require a priced fixed mapping
  for the class and an eligible target. Ordinary upgrades start on Magic.
  Perfect replacements start on Rare and require a valid addition after
  **every** possible removal. The model abstains if the target group is
  blocked, the item already has a [crafted affix](https://poe2db.tw/us/Crafted_Modifiers),
  or any removal would leave the forced side full. Special essences and
  unverified reveals are excluded. Exceptional forced IDs outside the
  ordinary class pool are unavailable to this experiment.

The full small-pool test model enumerates exact identities and can compose
four Normal-to-Rare Alchemy draws or two Greater Exaltation draws. Sequential
draws are a modeling assumption. With more than eight eligible IDs,
`restricted=true` limits the policy to single additions, removals, replacement
and restart. A non-goal miss requires a priced restart, except for a guaranteed
single-target Magic essence finish. This can overstate costs or miss a viable
recovery path. Two reductions are valid within this restricted policy class.

1. Qualifying ordinary tiers of a single group and side share blockers,
   occupied slots, removal behavior and all goal predicates. Their combined
   mass goes to one eligible representative. Its ID describes a group hit,
   without guaranteeing that specific tier.
2. Failed states with the same available guaranteed finishes have identical
   future choices and costs. They share a matrix row. Each exact missed ID
   remains available in the transition outcomes. The solver checks the
   occupied group before allowing an essence finish.

## Cost validation

The earlier solver could choose a cheap closed cycle as its initial policy.
Leaving each individual state did not imply reaching the goal. The resulting
singular system could produce a negative cost. A least-squares fit could also
assign a spurious finite value to indefinite retries.

The solver now finds the largest region admitting almost-sure completion.
It repeatedly removes states without a path to a goal through actions whose
entire support stays in that region. The first selected action for each
remaining state has a positive-probability path to a goal. This rules out
closed non-goal classes in the initial policy. Positive action costs and
strict improvement preserve this property.

Policy evaluation solves `(I − P)V = c` on transient states. The diagonal
uses directly summed escape mass to avoid subtractive cancellation.
A second right-hand side computes expected steps to absorption. Excessive
hitting time, singular systems, invalid probability mass, nonpositive or
nonfinite costs, or a failed residual check prevent publication of a cost.
Absorbing goals cost zero. Unreachable states have infinite completion cost.
Paid restart includes the new base, with no presumed sale proceeds.

The search defaults to five seconds, 512 non-goal rows, 60,000 transitions
and 200 policy iterations. `solve` supports a cancellation predicate and
a progress callback. Checks happen between expansions and matrix solves.
Timeout, cancellation and numerical failures raise `SearchLimit`.

Run `python -m unittest test_solver_math -v` for synthetic fixtures, including
a rational three-outcome calculation, weighted path enumeration and 40,000 simulated
trials with a fixed seed. Run `python test_crafts.py` for the Flask regression
suite. It supplies explicit synthetic prices and verifies that unmodeled
reveal odds remain withheld.
