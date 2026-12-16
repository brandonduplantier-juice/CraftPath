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
PIN = "3d6df1a6600976d50131baa5698e606f31e51db5"


# Reviewed immutable inputs at QA commit 462a975. Normalize Git checkout newlines only.
FROZEN = {
    "qa/inventory/expected.json": "11b15556f94aee245d5fc8159639b390453d4078ac8a5f938788c14d2db11553",
    "qa/rules/pob.json": "304250aa3da1957b5ce2174d359c0caf112f633c2d383f7de82d982cb345de03",
    "data/provenance.json": "f6166dad6a23feb5ad7dba30039ced7fe818c6d24384ed49f2600f89ced58d86",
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
