"""Record the checkout that actually runs each audit. Baseline files are read-only."""
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import platform
import subprocess

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / "qa"
ORIGINAL = "caa8c5d50ffc9f620da6b043db386de955ae73e7"
ORIGINAL_TREE = "9c0fd130cd371b7eb1bea3786891df08a14e8cd5"
PIN = "e149e23ace8f0af29a50b385d0703c28b3b74701"


# Reviewed immutable inputs, refrozen from PoB2 v0.28.0 for patch 1.0.1 on December 24, 2026.
# pob.json was refrozen the same day to mark Genesis Tree rows ("grown") on rings and belts. No other value changed.
# Normalize Git checkout newlines only.
FROZEN = {
    "qa/inventory/expected.json": "cb85a066464c8f6eb810d2750524874bf0b4d70129b6bc8c4f68f2af793539a1",
    "qa/rules/pob.json": "f72d4ace95f07acfe2ab2e06f62e02a5675595b4d116a4c869deb4ff09e3a132",
    "data/provenance.json": "5e057382099f63f5cde3c8bc786a64db2a70b4e7fc499c78c508d3a22ae4791f",
    "data/POB_LICENSE.txt": "57ddf1de88e87d39bf443524c88d1752943b7e6d98ef9e4cf88851287cf8b839",
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf8").strip()


def output_dir(suite, override=None):
    dest = Path(override or ROOT / "qa-runs" / suite).resolve()
    if dest.is_relative_to(HISTORY):
        raise ValueError("Choose a new results directory outside qa/ to preserve historical evidence.")
    dest.mkdir(parents=True, exist_ok=True)
    return dest


def output_file(suite, target=None):
    if not target:
        return output_dir(suite) / "results.json"
    path = Path(target).resolve()
    output_dir(suite, path.parent)
    return path


def application_digest():
    """Fingerprint actual runtime bytes including staged, unstaged and new files."""
    files = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    digest = sha256()
    for name in sorted(set(files)):
        path = ROOT / name
        if not path.is_file() or not (
                name.startswith(("data/", "templates/", "static/"))
                or name in ("requirements.txt", "runtime.txt", "Procfile", "prices_cache.json", "market_keys.json")
                or ("/" not in name and name.endswith(".py") and not name.startswith(("test_", "browser_acceptance.")))):
            continue
        data = path.read_bytes()
        if b"\0" not in data:
            data = data.replace(b"\r\n", b"\n")
        digest.update(name.encode("utf8") + b"\0" + sha256(data).digest())
    return digest.hexdigest()


def record(suite, directory):
    if not __debug__:
        raise SystemExit("Run without -O. Assertions are required for validation.")
    for file, expected in FROZEN.items():
        if sha256((ROOT / file).read_bytes().replace(b"\r\n", b"\n")).hexdigest() != expected:
            raise ValueError(f"Review changed independent audit input {file}")
    head = git("rev-parse", "HEAD")
    data = json.loads((ROOT / "data/provenance.json").read_text(encoding="utf8"))
    if data["revision"] != PIN:
        raise ValueError("Review frozen expectations for the changed data revision.")
    deps = {}
    for name in ("Flask", "Werkzeug", "numpy", "playwright"):
        try:
            deps[name] = version(name)
        except PackageNotFoundError:
            deps[name] = None
    info = dict(suite=suite, timestamp=datetime.now(timezone.utc).isoformat(),
                head=head, checkout_tree=git("rev-parse", "HEAD^{tree}"),
                pr_head=os.getenv("QA_PR_HEAD"), github_sha=os.getenv("GITHUB_SHA"),
                merge_sha=head if os.getenv("GITHUB_REF", "").endswith("/merge") else None,
                run_id=os.getenv("GITHUB_RUN_ID"), dirty=bool(git("status", "--porcelain", "--untracked-files=normal")),
                application_sha256=application_digest(), data_revision=data["revision"], patch=data["patch"],
                python=platform.python_version(), system=platform.platform(), dependencies=deps,
                browser_channel=os.getenv("CRAFTPATH_BROWSER"),
                baseline=dict(head=ORIGINAL, tree=ORIGINAL_TREE))
    (directory / (suite + "-run.json")).write_text(json.dumps(info, indent=2)+"\n", encoding="utf8")
    print("Audit", json.dumps(info, sort_keys=True))
    return info
