"""Backup rates from the game's public Currency Exchange history.

Documented at https://www.pathofexile.com/developer/docs/reference. The feed is
one digest per completed hour, so these rates are up to two hours old.
"""
import json
import time
from decimal import Decimal
from urllib.request import Request, urlopen

from catalog import table
from crafting_rules import methods
from prices_ninja import LEAGUE, valid

URL = "https://web.poecdn.com/api/currency-exchange/poe2/"
MAX_BYTES = 12_000_000
EX, DIV, CHAOS = "Exalted Orb", "Divine Orb", "Chaos Orb"
# The item name export has no Omens. These ids were matched by effect and price.
OMEN_IDS = {f"Metadata/Items/Currency/OmenOn{action}": name for action, name in {
    "ExaltAddPrefixes": "Omen of Sinistral Exaltation", "ExaltAddSuffixes": "Omen of Dextral Exaltation",
    "AnnulRemovePrefixes": "Omen of Sinistral Annulment", "AnnulRemoveSuffixes": "Omen of Dextral Annulment",
    "ChaosPrefix": "Omen of Sinistral Erasure", "ChaosSuffix": "Omen of Dextral Erasure",
    "AbyssAddPrefixes": "Omen of Sinistral Necromancy", "AbyssAddSuffixes": "Omen of Dextral Necromancy",
    "AbyssGuarenteeLichTypeMod1": "Omen of the Sovereign", "AbyssGuarenteeLichTypeMod2": "Omen of the Liege",
    "AbyssGuarenteeLichTypeMod3": "Omen of the Blackblooded"}.items()}


def fetch(now=None):
    hour = int(time.time() if now is None else now) // 3600 * 3600 - 3600
    request = Request(URL + str(hour), headers={
        "User-Agent": "CraftPath/1.0 (+https://github.com/brandonduplantier-juice/CraftPath)"})
    with urlopen(request, timeout=15) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Trade history is larger than expected.")
    return json.loads(raw)


def crafting_names():
    return {EX, DIV, CHAOS} | {name for row in table("bases_index")
                               for name in methods(row["class_name"])}


def normalize(data):
    """Exalted rates from traded volume, using each item's most traded pairing."""
    wanted = crafting_names()
    names = {key: name for key, name in (table("currency_names") | OMEN_IDS).items() if name in wanted}
    pairs = {}
    for market in data["markets"]:
        if market["league"] != LEAGUE:
            continue
        left, right = market["market_pair"]
        volume = market["volume_traded"]
        if left in names and right in names and volume.get(left) and volume.get(right):
            a, b = names[left], names[right]
            pairs[a, b] = Decimal(volume[right]) / Decimal(volume[left]), volume[right]
            pairs[b, a] = Decimal(volume[left]) / Decimal(volume[right]), volume[left]
    units = {EX: Decimal(1)}
    for unit in (DIV, CHAOS):
        if (unit, EX) in pairs:
            units[unit] = pairs[unit, EX][0]
    if DIV not in units:
        raise ValueError("Missing Exalted conversion.")
    prices = {EX: 1.0}
    for name in wanted - {EX}:
        found = [(pairs[name, unit][1] * rate, pairs[name, unit][0] * rate)
                 for unit, rate in units.items() if (name, unit) in pairs]
        if found:
            value = float(max(found)[1])
            if valid(value):
                prices[name] = value
    return prices


def backup():
    return normalize(fetch())
