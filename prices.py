"""Dated league quotes shared by the CLI and workers. No stale rates enter calculations."""
from concurrent.futures import ThreadPoolExecutor
import os
import threading
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from urllib.error import HTTPError

from prices_ninja import LEAGUE, BASE, _fetch, normalize_feed, valid
from price_snapshot import read_snapshot, write_snapshot
from respath import writable_dir

EX = "Exalted Orb"
UNITS = (EX, "Divine Orb", "Chaos Orb")
TTL = 900
# Currency is required. The rest price Essences, Omens and Forgemarks when available.
FEEDS = ("Currency", "Essences", "Ritual", "Forgemarks")
TICK = Decimal("0.00000001")
MAX_AMOUNT = 10_000_000


def amount(value, label, default=None):
    """Validate money in the selected unit. Exchange rates have separate bounds."""
    if value is None:
        return default
    if type(value) in (int, float, Decimal):
        result = Decimal(str(value))
        if result.is_finite() and 0 <= result <= MAX_AMOUNT and result == result.quantize(TICK):
            return result
    raise ValueError(f"Check {label}. Use 0 to {MAX_AMOUNT:,} with up to eight decimal places.")


def converted(rate, factor):
    if rate is None or not factor:
        return None
    value = Decimal(str(rate)) / Decimal(str(factor))
    if not TICK <= value <= MAX_AMOUNT:
        return None
    return float(value.quantize(TICK, rounding=ROUND_HALF_UP))


def normalize_feed_from(fetch, kind):
    return normalize_feed(fetch(kind, LEAGUE))


class Market:
    def __init__(self, fetch=_fetch, clock=time.time, *, cache_path=None, kinds=("Currency",)):
        self.fetch, self.clock = fetch, clock
        self._observation = ({}, None, None)
        self.retry = 0
        self.lock = threading.Lock()
        self.error = None
        self.cache_path = cache_path
        self.kinds = kinds
        self.cache_error = None
        self._cache_signature = None

    def _shared_observation(self, now):
        if not self.cache_path or not self.lock.acquire(blocking=False):
            return
        try:
            try:
                stat = os.stat(self.cache_path)
                signature = (stat.st_mtime_ns, stat.st_size)
            except OSError:
                return
            if signature == self._cache_signature:
                return
            self._cache_signature = signature
            observed = read_snapshot(self.cache_path, now)
            if observed is not None and (self._observation[1] is None or observed[1] > self._observation[1]):
                self._observation = observed
                self.retry = max(self.retry, observed[1] + TTL)
                self.error = None
        finally:
            self.lock.release()

    def _fetch_all(self):
        """One dated observation. A missing extra feed leaves its prices unknown."""
        main, *extra = self.kinds
        if not extra:
            return normalize_feed(self.fetch(main, LEAGUE))

        def optional(kind):
            try:
                return normalize_feed(self.fetch(kind, LEAGUE))[0]
            except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError):
                return {}

        with ThreadPoolExecutor(len(self.kinds)) as pool:
            required = pool.submit(normalize_feed_from, self.fetch, main)
            others = list(pool.map(optional, extra))
            values, identity = required.result()
        for rows in others:
            values = rows | values
        return values, identity

    def read(self, refresh=False):
        now = self.clock()
        self._shared_observation(now)
        if refresh and now >= self.retry and self.lock.acquire(blocking=False):
            try:
                if now >= self.retry:
                    self.retry = now + 300
                    try:
                        values, identity = self._fetch_all()
                        fetched = self.clock()
                        # Readers must see the rates, time and league from the same refresh.
                        self._observation = (values, fetched, identity)
                        self.error = None
                        self.retry = fetched + TTL
                        if self.cache_path:
                            try:
                                write_snapshot(self.cache_path, self._observation)
                                self.cache_error = None
                            except (OSError, ValueError, TypeError):
                                self.cache_error = "Rates refreshed in this process; the shared snapshot could not be saved."
                    except HTTPError as exc:
                        if exc.code == 429:
                            delay = str((exc.headers or {}).get("Retry-After", ""))
                            self.retry = now + max(300, int(delay[:8]) if delay.isdecimal() else TTL)
                            self.error = "Provider rate limited. Wait before refreshing."
                        else:
                            self.error = "Exchange unavailable. Use manual rates."
                    except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError):
                        self.error = "No usable currency feed. Use manual rates."
            finally:
                self.lock.release()
        snapshot, fetched, identity = self._observation
        now = self.clock()
        stale = fetched is not None and not 0 <= now - fetched < TTL
        stamp = datetime.fromtimestamp(fetched, timezone.utc).isoformat() if fetched is not None else None
        return dict(league=LEAGUE, provider_league=identity, source="poe.ninja Currency Exchange", url=BASE,
                    retrieved_at=stamp, fetched_utc=stamp, stale=stale, error=self.error,
                    prices={EX: 1.0} if stale else {EX: 1.0, **snapshot}, unit=EX,
                    retry_after=max(0, int(self.retry-now)), essence_prices={},
                    cache_error=self.cache_error)


market = Market(cache_path=os.environ.get("CRAFTPATH_PRICE_CACHE")
                or os.path.join(writable_dir(), "prices_cache.json"), kinds=FEEDS)


def load_prices():
    return market.read()


def refresh(league=LEAGUE):
    if league != LEAGUE:
        raise ValueError("Only the configured league can be refreshed.")
    return market.read(True)


def validated(rows):
    if not isinstance(rows, dict) or len(rows) > 512 or any(
            not isinstance(key, str) or len(key) > 120 or not valid(value) or value < 1e-10
            for key, value in rows.items()):
        raise ValueError("Use finite, positive exchange rates.")
    if rows.get(EX, 1) != 1:
        raise ValueError("One Exalted Orb is the unit of account.")
    return rows


def quotes(names, overrides=None, unit=EX, snapshot=None):
    if unit not in UNITS:
        raise ValueError("Select Divine, Exalted or Chaos Orbs.")
    overrides = validated({} if overrides is None else overrides)
    snap = load_prices() if snapshot is None else snapshot
    if snap.get("league", LEAGUE) != LEAGUE or snap.get("provider_league") not in (None, LEAGUE):
        raise ValueError("Currency snapshot contradicts the configured league.")
    rates = ({EX: 1} if snap["stale"] else snap["prices"]) | overrides
    result = {}
    for name in names:
        factor = rates.get(unit)
        value = 1 if name == unit else converted(rates.get(name), factor)
        manual = name in overrides or unit in overrides
        kind = ("identity" if name == unit else "stale" if value is None and snap["stale"]
                else "unavailable" if value is None else "manual" if manual else
                "derived" if unit != EX else "observed")
        sources = {k: ("denomination" if name == unit or k == EX else "manual" if k in overrides else
                       snap["source"] if k in rates else "unavailable") for k in (name, unit)}
        provider = snap["source"] in sources.values()
        # Identity needs no provider rate. Avoid attaching an unrelated, expiring
        # Exalted conversion to a quote that will remain valid indefinitely.
        rate = rates.get(name)
        if name == unit and name != EX:
            factor = rate = None
        result[name] = dict(currency=name, league=LEAGUE, denomination=unit, value=value,
                            available=value is not None, provenance=kind, ex_per_unit=factor,
                            ex_per_currency=rate, retrieved_at=snap["retrieved_at"] if provider else None,
                            provider_league=snap.get("provider_league") if provider else None,
                            rate_sources=sources,
                            source=" + ".join(sorted(set(sources.values()))))
    return result


if __name__ == "__main__":
    import json
    print(json.dumps(refresh(), indent=2))
