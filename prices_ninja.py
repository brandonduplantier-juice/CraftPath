"""Currency Exchange overview. Keep the provider's primary currency explicit."""
import json
import math
from urllib.parse import urlencode
from urllib.request import Request, urlopen

LEAGUE = "Conquerors of Wraeclast"
BASE = "https://poe.ninja/poe2/api/economy/exchange/current/overview"


def _fetch(type_, league):
    url = BASE + "?" + urlencode({"league": league, "type": type_})
    req = Request(url, headers={"User-Agent": "CraftPath/1.0 (+https://github.com/brandonduplantier-juice/CraftPath)"})
    with urlopen(req, timeout=6) as response:
        return json.loads(response.read(2_000_000))


def valid(value):
    return type(value) in (float, int) and 1e-10 <= value <= 1e12 and math.isfinite(value)


def normalize(data):
    core = data["core"]
    names = {i["id"]: i["name"] for i in core["items"] + data.get("items", [])}
    primary = core["primary"]
    rates = core["rates"]
    ex_per_primary = 1 if primary == "exalted" else rates.get("exalted")
    if not valid(ex_per_primary) or primary not in names:
        raise ValueError("Missing Exalted conversion.")
    values = {i["id"]: i["primaryValue"] for i in data["lines"] if valid(i.get("primaryValue"))}
    for key, rate in rates.items():
        if valid(rate):
            values[key] = 1 / rate
    values[primary] = 1
    if len(values) <= 1:
        raise ValueError("Empty exchange response.")
    return {names[k]: v * ex_per_primary for k, v in values.items()
            if k in names and valid(v * ex_per_primary)} | {"Exalted Orb": 1.0}
