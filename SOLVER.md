# Quantitative crafting scenarios

The probability workspace and `POST /api/solve` require `experimental: true`.
`scenario.solve_scenario` accepts a class pool and level, an exact normal base,
or a complete pasted owned item. It resolves owned equipment with the same
validated importer as the guided planner. Unsafe or unresolved copies do not
receive a numerical recommendation. The guided planner remains useful when
only verified eligibility, materials and the next action are wanted.

Choose target IDs in `prefixes` and `suffixes`. The adapter accepts up to six
total targets and applies the exact base's Rare limits; Dusk Ring can therefore
have four prefix targets and two suffix targets. A target means the selected
tier or a qualifying better tier with the same effect. Numeric roll minima
are not simulated. Old anonymous `have_*` and `junk_*` counts are rejected:
they do not identify the occupied groups that change subsequent rolls.

Imported affixes are protected by default. `sacrificable` lists explicit
exceptions; if `protected` is supplied, it is the complete selected set instead.
Unknown IDs and contradictory selections are invalid. Protection prohibits any
action that could remove a protected affix, not merely the unwanted branches
of that action. Known crafted, fractured and desecrated existing origins remain
in the state. New reveal generation is not enabled by recognizing an old line.
With `leave_item: true` (the guided planner) a paid restart is still allowed from
a protected item, because it sets the item aside and removes nothing from it.

Prices are positive Exalted-unit scenario inputs. A supplied `prices` object is
reproducible independently of worker market state. Otherwise the adapter uses
the current snapshot, rejects contradictory league identity and excludes stale
provider rates. Missing prices disable the affected actions and are reported.
`methods` selects optional `essence`, `tiered` and `omens` categories. `allowed`
can further restrict exact materials, including `White Base` for paid restarts.
Allowed Essences are filtered before choosing the cheapest equivalent forcer.

Results exclude the initial item: it is already owned. A `White Base` price buys
another normal base of the same type and level when a restart is allowed.
`budget` and optional `spent` determine the remaining budget; `over_budget`
compares expected additional model cost with that remainder. It is not a
probability of success or a promise to finish within the budget.

## What the odds mean

[Craft of Exile](https://www.craftofexile.com/weightings?game=poe2) describes
inference from recombination and, for certain classes, listings.
[PoE2 Forge](https://www.poe2forge.com/tools/crafting-simulator/) lets users
supply weights. Neither source provided a validated full table with sample
sizes and uncertainty for these 1.0 pools in the review on December 15, 2026.
CraftPath uses PoB's positive entries for eligibility only. The guided planner
adds Craft of Exile's and PoE2DB's weights as estimates; the lab on this page does not.

`probability.Provenance` distinguishes verified, empirically estimated,
user-supplied, assumed uniform, eligibility only and unknown evidence.
Empirical estimates apply only to the guided planner's full routes. No samples or uncertainty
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

The model tracks occupied IDs and sides, group exclusions, qualifying tiers,
crafted, fractured and desecrated flags, and user protection. Exact base
capacities are shared with `item_state.capacity`. Supported special Magic and
Rare layouts are therefore available. Unverified extreme Magic layouts remain
unavailable, and Transmutation into those states is not offered. Special-base
Alchemy is withheld under the same unresolved-layout boundary as guided rules.
Fractured modifiers are excluded from random removals. Numeric rolls and
unresolved locks are not represented by invented probabilities.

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

## Search policies and exact state reductions

`policy_scope` states what was actually searched. A finite cost is optimal
inside that stated policy class under the supplied model; it is not a global
claim about all game mechanics.

- **`exhaustive_within_model`** applies to small ordinary pools. The complete
  selected action graph is searched within resource limits. It can compose
  four Normal-to-Rare Alchemy draws or two Greater Exaltation draws; sequential
  draws remain an explicit modeling assumption.
- **`bounded_recovery`** is the public default for real-size pools (more than
  eight eligible IDs). It includes legal single additions, Annulment, Chaos,
  steering, ordinary/Perfect Essence operations and paid restarts. It permits
  recovery after a miss. It keeps at most one mutable non-goal affix; if an
  imported item already has more, an action may not increase that count. All
  branches must satisfy the bound, so the search never assumes a favorable
  removal or addition. Protected and fractured non-target affixes are fixed
  blockers and do not count against the mutable-miss bound. Large-pool Alchemy
  and double-add Exaltation remain excluded. This policy can miss a cheaper
  route that retains several misses or uses a multi-add operation.
  Callers that pass `fracturing: true` (the guided planner's full route) also
  compare using a Fracturing Orb on the starting item now. It needs at least four
  eligible lines and one goal line. Each line is equally likely to be locked, and
  each lock is solved as its own search. The cheaper total is kept. Locking at a
  later step is not searched, so replan after each result. Costs after
  a restart are reused from the first answer. If a search after a wrong lock reaches
  a bound, that lock is priced as starting over, or the first answer stands when no
  base price is known. If a search after a useful lock reaches a bound, the first
  answer stands.
- **`restart_fallback`** is available only for an empty starting item when the
  broader search reaches a resource bound. It retains the same base, rarity,
  target predicates and prices. After a non-goal miss it allows a priced
  restart or a guaranteed single-target Magic Essence finish. The response
  includes the broader search's limitation. An owned item is never silently
  replaced by a fresh scenario; its bounded failure returns `status: limited`
  with no expected cost.

Ordinary tiers of one group and side may be coalesced only when they have the
same goal predicate and identical future blockers, occupancy and removal
behavior. Accepted tiers and losing tiers stay separate, and every original
row contributes its mass before normalization. Distinct occupied groups are
never replaced by anonymous junk counts. Crafted, fractured, desecrated and
protected flags remain in the state; forced additions carry their own flags.

An internal representative ID describes an equivalence class, not the exact
tier rolled. Future outcome records disclose `representative` and
`representation`; selected goals use `or_better`. They do not publish a tier
count that ignores the applied currency floor. The initial imported state
preserves its actual pasted lines and exact identities. Numeric values of
future rolls are not simulated.

The compatibility `Solver` constructor retains `policy_mode="restart"` by
default for existing direct callers and independent baseline tests. The public
scenario adapter explicitly selects `policy_mode="recovery"`. The old
restart-only model may also coalesce failed matrix rows having identical
restart cost and guaranteed finishes. Reported outcome groups still come from
the original modeled transitions, rather than pretending that every miss
rolled the representative row.

### Response and example route

Responses preserve `status`, `steps`, `expected_cost`, `weights_source`, `unit`
and `distribution`, and add model disclosure, the exact starting item,
`policy_scope`, limitations, missing prices, search counts and budget fields.
Steps retain `action`, `cost`, `p` and `secures`, with aliases and explanations
for cost per action, target-hit probability, expected remaining cost, setup
actions, failure recovery, lost modifiers and alternative outcome states.

The displayed route follows one progress branch of the computed policy. It is
not a guaranteed sequence. Each step shows at most 32 outcome states and
reports the full outcome count and displayed probability mass without
renormalizing a truncated list. An intentional removal of a missed affix is
a setup/recovery action, not incorrectly labeled as a failed target roll.
Other outcomes require pasting the actual item and replanning.

`unreachable` means no almost-sure completing policy exists inside the selected
model with the supplied prices, methods and protection. It does not establish
that the real item is bricked. Missing prices and smaller policy classes can
make an otherwise possible craft unavailable to the calculation.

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

The public broader search requests two seconds, 2,500 non-goal rows and
600,000 transitions. An eligible empty-item fallback requests another three seconds.
The underlying solver's hard caps are 2,500 non-goal rows, 600,000 transitions
and 200 policy iterations. `solve` supports a cancellation predicate and
a progress callback. Checks happen between expansions and matrix solves;
an individual numerical-library call is not preempted. The matrix
library is limited to one thread, because extra threads stall on a small server. Timeout, cancellation
and numerical failures raise `SearchLimit`, not a fabricated cost.

Run `python -m unittest test_scenario test_solver_math -v` for scenario and synthetic fixtures, including
a rational three-outcome calculation, weighted path enumeration and 40,000 simulated
trials with a fixed seed. Run `python test_crafts.py` for the Flask regression
suite. It supplies explicit synthetic prices and verifies that unmodeled
reveal odds remain withheld.

The restoration tests independently consult the frozen PoB oracle under
`qa/rules/pob.json`. They retain the 97-row quiver geometric baseline (289 Ex
expected additional cost at the supplied synthetic prices), and verify a
protected Magic quiver can recover with Dextral Annulment and Augmentation
without a restart. Its 44-row suffix pool gives an independent 132 Ex model
cost. A fully occupied Rare Dusk Ring with six target groups preserves four
protected prefixes and fractured Strength while replacing an expendable suffix;
8 qualifying Fire Resistance rows among 138 yield 51.75 Ex at the fixture's
prices. These are mathematical regression examples, not current market costs
or observed in-game success rates.
