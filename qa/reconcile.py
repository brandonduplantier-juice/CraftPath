"""Validate coverage and provenance on one fresh, complete audit suite."""
from collections import Counter
import json
from pathlib import Path
import sys

from qa.provenance import HISTORY, PIN, application_digest, git, output_dir


# Upstream v0.28.0 lists a second base under each name, so planning is now withheld.
NEWLY_AMBIGUOUS = {"Runeforged Arced Blade"}
# New exact names and reference records in v0.28.0. Anything else is unreviewed.
ADDED_ITEMS = {"Enriched Bloodstone Amulet", "Enriched Crimson Amulet", "Runeforged Bloodletting Dagger",
               "Runeforged Crone Knife", "Runeforged Glass Shank", "Runeforged Piercing Crossbow",
               "Runeforged Sanctuary Sword", "Runeforged Shortsword"}
# A Demigod shield left the export and a Verisium unique now uses Reckoner Jacket.
REMOVED_REFERENCES = {"Golden Flame", "Runemastered Torment Jacket"}


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def inventory(out):
    before = HISTORY / "inventory" / "results"
    result = read(out / "api.json")
    totals = result["totals"]
    for group, counts in read(before / "api.json")["totals"].items():
        assert sum(totals[group].values()) >= sum(counts.values()), group
    for file in ("items", "pools", "reference", "browser"):
        old, new = (read(d / (file+".json")) for d in (before, out))
        if file == "browser":
            assert new["totals"] == old["totals"], new["totals"]
            old, new = old["pools"], new["pools"]
        gone = REMOVED_REFERENCES if file == "reference" else set()
        assert old.keys() - new.keys() == gone, (file, sorted(old.keys() - new.keys()))
        if file != "reference":
            assert new.keys() - old.keys() == (ADDED_ITEMS if file == "items" else set()), file
        for key, row in old.items():
            if key in gone:
                continue
            for field in ("eligibility", "kind", "completed"):
                if field == "eligibility" and key in NEWLY_AMBIGUOUS:
                    assert new[key][field] == "ambiguous", key
                elif field in row:
                    assert row[field] == new[key][field], (file, key, field)
    old_totals = read(before / "api.json")["totals"]
    extra = [group for group, counts in totals.items()
             for _ in range(sum(counts.values()) - sum(old_totals.get(group, {}).values()))]
    checks = Counter()
    for counts in totals.values():
        checks.update(counts)
    checks.update(r["status"] for r in read(out / "browser.json")["pools"].values())
    checks.update([read(out / "warning.json")["status"]])
    return checks, extra


def cases(suite, out):
    base = read(HISTORY / suite / "results.json")
    current = read(out / "results.json")["cases"]
    old = base if suite == "core" else base["cases"]
    def key(row):
        if suite == "rules":
            return (row["pool"], row["operation"], row["case"])
        identifier = row["id" if suite == "core" else "name"]
        # The restored guide API now returns a labeled historical corpus rather
        # than disabling the entire feature. The same case still runs, with
        # stronger corpus/status assertions. Keep its frozen coverage lineage.
        if suite == "core" and identifier == "api/build-guides-422":
            return "api/build-guides-200"
        return identifier
    original, new = (Counter(map(key, rows)) for rows in (old, current))
    assert not original - new, f"Missing regression cases: {original-new}"
    if suite == "journey":
        assert read(out / "pointer.json")["status"] == "pass"
    checks = Counter(("pass" if r["passed"] else "fail") if suite == "rules"
                     else r["status"] for r in current)
    return checks, sorted((new-original).elements())


def main(suite, path):
    if not __debug__:
        raise SystemExit("Assertions required")
    out = output_dir(suite, path)
    fields = {"inventory": ["inventory", "warning"], "journey": ["journey", "pointer"]}
    head = git("rev-parse", "HEAD")
    digest = application_digest()
    for name in fields.get(suite, [suite]):
        info = read(out / (name+"-run.json"))
        assert (info["head"], info["application_sha256"], info["data_revision"]) == (head, digest, PIN)
        assert not info["dirty"], "Verify the committed checkout for release evidence"
    checks, extra = inventory(out) if suite == "inventory" else cases(suite, out)
    rows = read(HISTORY / "summary.json")["primary_cases"]
    groups = {"inventory": ["inventory_api", "inventory_browser", "transformed_browser"],
              "journey": ["journey_edge"]}
    baseline = sum(rows[k]["attempted"] for k in groups.get(suite, [suite]))
    result = dict(suite=suite, head=head, application_sha256=digest, before=baseline,
                  after=checks.total(), counts=checks, added=extra)
    print(json.dumps(result))
    (out / "coverage.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf8")
    assert checks.total() == baseline+len(extra)
    assert checks["pass"] == checks.total()


if __name__ == "__main__":
    main(*sys.argv[1:])
