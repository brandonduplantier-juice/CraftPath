"""Each mutation exists only in an isolated child's module dictionary."""
import json
import subprocess
import sys
from pathlib import Path

CHANGES = {
    "ceiling": ("crafting_rules", "maximum is None or item.item_level > maximum", "maximum is None"),
    "side": ("crafting_rules", 'free[m["affix_type"]] > 0', 'free[m["affix_type"]] >= 0'),
    "mass": ("solver", "if group in blocked:\n                continue",
             'if group in blocked or mid == "low":\n                continue'),
}


def exercise(key, change):
    name, old, new = CHANGES[key]
    if change:
        import importlib.util
        spec = importlib.util.find_spec(name)
        module = importlib.util.module_from_spec(spec)
        src = Path(spec.origin).read_text(encoding="utf-8")
        assert src.count(old) == 1
        sys.modules[name] = module
        exec(compile(src.replace(old, new), spec.origin, "exec"), module.__dict__)

    if key == "mass":
        from .model import draws
        value = draws()["hit"]
        return value, abs(value - 0.2) < 1e-12
    from item_parser import import_item
    from crafting_rules import candidates
    from examples import QUIVER
    if key == "ceiling":
        observations = []
        for level in (63, 64, 65):
            _, item = import_item({"text": "Rarity: Rare\nQA\nSerrated Quiver\n--------\n"
                                   f"Item Level: {level}\n--------\n5% increased Attack Speed"})
            assert item
            observations.append(any(a.currency == "Crimson Iron" for a in candidates(item)))
        return observations, observations == [True, True, False]
    # Two prefixes, three suffixes. Exalting may add only a prefix.
    _, item = import_item({"text": QUIVER.replace("38% increased Projectile Speed\n", "")})
    assert item
    sides = sorted({row["affix_type"] for a in candidates(item) if a.currency == "Exalted Orb"
                    and not a.omen for row in a.rolls})
    return sides, sides == ["Prefix"]


def run(check):
    for key in CHANGES:
        receipt = []
        for mode in ("control", "mutant"):
            p = subprocess.run([sys.executable, "-m", "qa.core.mutations", key, mode],
                               timeout=30, capture_output=True, text=True)
            if p.returncode not in (0, 7):
                raise RuntimeError(p.stderr)
            receipt.append(dict(mode=mode, actual=json.loads(p.stdout), exit=p.returncode))
        check("mutation", key, [0, 7], [r["exit"] for r in receipt], evidence=receipt)


if __name__ == "__main__":
    observed, passed = exercise(sys.argv[1], sys.argv[2] == "mutant")
    print(json.dumps(observed))
    sys.exit(0 if passed else 7)
