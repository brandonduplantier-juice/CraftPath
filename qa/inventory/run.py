"""Run from repository root with python -m qa.inventory.run."""
import argparse
import collections
import json
import os
import sys

from qa.provenance import output_dir, record

from .cases import INDEX, EXPECTED, representative


def main():
    if not __debug__:
        raise SystemExit("Run without -O to enable assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=["browser", "api"])
    parser.add_argument("--pool", choices=sorted(INDEX), help="Limit workflow tests to one token")
    args = parser.parse_args()
    out = output_dir("inventory", os.getenv("QA_INVENTORY_OUT"))
    audit = record("inventory", out)
    revision = audit["head"]
    tokens = [args.pool] if args.pool else sorted(INDEX)
    failed = False
    if args.only != "browser":
        from .requests import exercise_api
        failed |= exercise_api(out, tokens, audit)
    if args.only != "api":
        from .journey import browser_cases
        matrix, totals = {}, collections.Counter()
        try:
            for row in browser_cases(tokens, out, revision):
                token = row.pop("token")
                kind = ("workflow" if EXPECTED["pools"][token]["status"] == "supported" else "restriction")
                matrix[token] = dict(**row, kind=kind, base=representative(token))
                print(token, kind, row["status"], row["detail"], flush=True)
        except Exception as exc:
            print("Browser runner unavailable:", type(exc).__name__)
        for token in tokens:
            row = matrix.setdefault(token, dict(status="blocked", kind="unexecuted"))
            totals[row["kind"] + "_" + row["status"]] += 1
            failed |= row["status"] != "pass"
        report = dict(application=revision, provenance=audit, viewport=[1440, 960], channel=os.getenv("CRAFTPATH_BROWSER", "chromium"),
                      totals=totals, pools=matrix)
        (out / "browser.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
        print("Browser", dict(totals))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
