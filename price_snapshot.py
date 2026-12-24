"""Portable exchange observations shared by local CLI and web workers.

Only this versioned observation format is accepted. Historical bundled prices,
manual overrides and inferred Essence/tier prices are never promoted to quotes.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile

from prices_ninja import BASE, LEAGUE, valid

SCHEMA = 2
SOURCE = "poe.ninja Currency Exchange"
BACKUP = "Path of Exile hourly trade history"
SOURCES = (SOURCE, BACKUP, SOURCE + " and " + BACKUP)
UNIT = "Exalted Orb"
MAX_BYTES = 200_000


def read_snapshot(path, now):
    """Return a validated observation, preserving its original retrieval time."""
    try:
        with open(path, "rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return None
        row = json.loads(raw)
        if (not isinstance(row, dict) or row.get("schema") != SCHEMA
                or row.get("league") != LEAGUE or row.get("provider_league") not in (None, LEAGUE)
                or row.get("source") not in SOURCES or row.get("url") != BASE
                or row.get("unit") != UNIT):
            return None
        stamp = datetime.fromisoformat(row["retrieved_at"])
        if stamp.tzinfo is None or not 0 <= stamp.timestamp() <= now:
            return None
        values = row["prices"]
        if (not isinstance(values, dict) or not 1 < len(values) <= 512
                or values.get(UNIT) != 1
                or any(not isinstance(k, str) or not 1 <= len(k) <= 120 or not valid(v)
                       for k, v in values.items())):
            return None
        return values, stamp.timestamp(), row.get("provider_league"), row["source"]
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return None


def write_snapshot(path, observation):
    """Atomically replace the cache; callers keep serving an in-memory quote on IO failure."""
    values, fetched, identity, *source = observation
    row = dict(schema=SCHEMA, league=LEAGUE, provider_league=identity, source=source[0] if source else SOURCE,
               url=BASE, unit=UNIT, retrieved_at=datetime.fromtimestamp(fetched, timezone.utc).isoformat(),
               prices=values)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=target.parent,
                                         prefix=".craftpath-prices-", suffix=".tmp", delete=False) as stream:
            temporary = stream.name
            json.dump(row, stream, allow_nan=False, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        temporary = None
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
