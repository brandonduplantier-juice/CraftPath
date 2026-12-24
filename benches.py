"""Work bench steps and the materials they can make. Evidence in MECHANICS.md."""
from decimal import Decimal, ROUND_HALF_UP

from prices import MAX_AMOUNT, TICK

FORGEMASTER = "Forgemaster's Bench"
VARRIC = "Varric's Reforging Bench"
# Three of one grade make one of the next. No recipe reaches a Perfect Essence.
FAMILIES = ("the Body", "the Mind", "Enhancement", "Abrasion", "Flames", "Ice", "Electricity",
            "Ruin", "Battle", "Sorcery", "Haste", "the Infinite", "Seeking", "Insulation",
            "Thawing", "Grounding", "Alacrity", "Opulence", "Command")
RECIPES = {f"{made}Essence of {family}": f"{used}Essence of {family}" for family in FAMILIES
           for made, used in (("", "Lesser "), ("Greater ", ""))}


def with_inputs(names):
    """Add every lower grade whose price can matter to the requested names."""
    result = dict.fromkeys(names)
    for name in names:
        while name in RECIPES:
            name = RECIPES[name]
            result[name] = None
    return list(result)


def apply_recipes(rates):
    """Replace a direct quote only where three of the lower grade cost less.

    The replaced quote keeps the inputs' sources and retrieval time, so it
    expires with the prices it was built from.
    """
    result = dict(rates)

    def resolve(name):
        quote = result[name]
        source = RECIPES.get(name)
        if source not in rates or quote.get("bench") or quote["provenance"] == "identity":
            return quote
        lower = resolve(source)
        if lower["value"] is None:
            return quote
        total = (Decimal(str(lower["value"])) * 3).quantize(TICK, rounding=ROUND_HALF_UP)
        if total > MAX_AMOUNT or quote["value"] is not None and total >= Decimal(str(quote["value"])):
            return quote
        inputs = [3, source]
        how = f"Combine 3 × {source} into 1 × {name}."
        if lower.get("bench"):
            first = lower["bench"]["inputs"][1]
            inputs = [9, first]
            how = f"Combine 9 × {first} into 3 × {source}, then those into 1 × {name}."
        result[name] = dict(lower, currency=name, value=float(total),
                            ex_per_currency=None if lower["ex_per_currency"] is None
                            else float(Decimal(str(lower["ex_per_currency"])) * 3),
                            rate_sources={(name if key == source else key): origin
                                          for key, origin in lower["rate_sources"].items()},
                            bench=dict(station=FORGEMASTER, inputs=inputs, how=how, direct=quote["value"]))
        return result[name]

    for name in list(rates):
        resolve(name)
    return result
