# Restoring CraftPath's general-purpose product

## Why this correction exists

The application is for Path of Exile 2 players of any class and supported equipment type. The original bow and quiver requests were examples used to investigate crafting, not a change to the product's audience.

The update published at `24426b08c644c9e8ed98d0838d2c577ef037d17c` preserved broad underlying modifier pools and repaired important correctness defects, but removed public guide and reference entry points and materially narrowed the optimizer. Its homepage also centered one Ice Shot build. Passing the mechanical and transaction tests did not establish feature parity with the prior public site at `113e9d2070eb41be56647fdaad7da322c04c585c`.

This correction restores useful capabilities on top of the repaired engine. The old data remains preserved; outdated recipes do not become verified current instructions merely because they are accessible again.

## Public feature inventory

| Capability | Published regression | Correction |
| --- | --- | --- |
| General entry and equipment selection | Personal-build examples and a default Primed Quiver; flat base list | Neutral starting state, equipment families, item-class selection, exact bases, and broad optional goal templates |
| Main navigation | Only the guided flow with a secondary lab link | Planner, equipment/modifiers, guides, methods/materials, and probability lab are connected main tools |
| Equipment reference | Ordinary pools usable in the planner but no general browser | All 67 pools and 1,510 exact names discoverable; unavailable, ambiguous and variant-dependent records labeled rather than silently erased |
| Current starting guidance | Two bow/quiver presets | Editable current goals for all 63 supported pools, using distinct armour, spell, minion, trap, melee, ranged, jewellery and offhand profiles |
| Original class/slot/budget guides | `/api/build-guides` returned 422 | All 39 recipes preserved and readable; six class categories, seven shared slots, three budget tiers, original patch and per-recipe review notes |
| Desecrated modifier discovery | Existing API had no public browser | Searchable ordinary/desecrated views; desecrated rows remain references with unknown reveal probabilities |
| Method discovery | Compatibility controls and articles removed | Ordinary goal filtering, Essence-source information, tier-floor exceptions, method references, and retained historical articles |
| Materials and effects | New datasets largely unreachable | Nine searchable catalogs; known effects shown, missing tooltips and unsupported mechanisms explicitly identified |
| Trade-base search | Generic league link | Exact base, minimum item level and rarity carried into an official public search |
| Complete policy modelling | Fresh-only, at most three targets, usually restart after a miss | Exact owned-item adapter, base-specific affix capacities, full compatible target sets, legal bounded recovery, and disclosed fallback scope |
| Policy explanation | Reduced example steps | Per-step cost, model probability, expected remaining cost, individual outcomes and recovery alternatives |
| Shared price refresh | `python prices.py` no longer fed web workers | Versioned, dated cache shared by CLI and workers; invalid or expired observations stay out of calculations |

The 63 supported pools and four unconfirmed pools are dataset classifications, not claims that every conceivable item is supported. The guide archive's original class names do not restrict the current equipment-based tools.

## Accuracy repairs retained

- Exact base identity, occupied groups, rarity-specific prefix/suffix limits and advanced modifier origins.
- The maximum item level of 64 for the verified basic Forgemarks; higher materials remain references until usage rules are established.
- Unknown or ambiguous item text blocks executable changes instead of silently opening a slot.
- Full and partial weapon-property calculations, without applying local damage twice or treating conditional properties as unconditional.
- Atomic spending updates, draft scoping, exact decimal amounts, current/history export separation and dependent quote expiry.
- Explicit hypothetical probabilities, positive scenario prices, complete losing-tier denominators, proper-policy checks and bounded solver execution.
- Hosted session-cookie and authenticated-trade restrictions. Those restrictions predate the narrowed update.

## Intentional limits

The guided planner recommends legal next actions and compares opening commitments. It does not claim those commitments are total completion costs.

The probability lab calculates conditional policies under equal weights for eligible modifier IDs. Its real-pool search has explicit bounds, and a disclosed restart-policy fallback may be used for fresh scenarios. An owned item is never silently replaced by a different fresh scenario. See [SOLVER.md](SOLVER.md) for the actual state limits, equivalent-tier compression, supported recovery and statistical reporting.

The 39 older recipes and their original price estimates are historical. Current goal templates establish compatible targets and hand them to the current planner; they do not establish a fixed-cost recipe or best-in-slot claim.

Reveal/Putrefaction probabilities, unresolved advanced Forgemark rules, Flux and Verisium execution, authenticated hosted markets and probability-based profit rankings are not restored by copying the old assumptions. Their reference information remains accessible where available. The current currency snapshot contains names without verified tooltips; those records say so. Desktop binary packaging remains separate.

## Feature-parity verification

The restored capabilities have checks in addition to the earlier mechanical audit:

- `test_library.py`: every pool and exact name, all supported templates entering the current planner, full archive preservation, diverse equipment goals, reference content and public trade query construction.
- `test_general_site.py`: every public tool and navigation entry, public archive access, all 63 template API handoffs, all nine reference routes, hosted-market separation and contextual search validation.
- `general_browser_acceptance.py`: general equipment selection, non-bow crafts, goal handoff, selected item-level preservation, ordinary and desecrated browsing, class/slot/budget guide filters, materials and three viewport widths.
- `test_price_snapshot.py`: independent readers, original-time expiry, newer/older observations, malformed/wrong-league/future files, failed writes and atomic replacement.
- Existing unit, crafting, inventory, transaction, pricing, mutation and browser suites remain applicable. New scenario tests cover owned-item recovery and special-base capacities.

The frozen QA guide-availability case deliberately changes from a 422 response to a 200 response with stronger assertions for all 39 historical records and their non-executable status. `qa/reconcile.py` records this explicit identifier migration instead of dropping the prior case. The unconfirmed-pool guard mock follows the solver's new module location. These are contract migrations, not removed regression coverage.

Run the normal CI plus the Candidate audit on the final integrated commit. Record actual results in the pull request; this document defines acceptance and does not itself certify an untested revision.

## Deployment and rollback

No database migration or new account credentials are required. The versioned public price cache is optional; failures to read or save it leave the planner usable with manual prices. Deploy code, templates and assets together. Existing browser sessions should export before reloading.

Follow [DEPLOY.md](DEPLOY.md). Keep the published revision and successful Render deployment recorded so the correction can be rolled back without rewriting Git history. A rollback to pre-1.0 production would also reintroduce older mechanics and is not a substitute for preserving the current correctness repairs.
