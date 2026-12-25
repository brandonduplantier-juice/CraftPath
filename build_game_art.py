"""Fetch item pictures for every base and material the planner can name.

Pictures land in static/game/ with one index, static/game/art.json (name -> file).
The site shows a drawn icon for any name that is not in the index, so to take
the game's art down, delete the pictures and set the index to {}. To replace it,
point the names at other files.

Run after a data update:  python build_game_art.py
Only missing pictures are downloaded. Source: poe2db.tw (see static/game/README.md).
"""
from concurrent.futures import ThreadPoolExecutor
import html
import json
from pathlib import Path
import re
from urllib.parse import quote, unquote
from urllib.request import Request, urlopen

OUT = Path(__file__).parent / "static" / "game"
PAGES = """Body_Armours Helmets Gloves Boots Bows Crossbows Quivers Wands Staves Sceptres Quarterstaves Spears
One_Hand_Maces Two_Hand_Maces One_Hand_Swords Two_Hand_Swords Daggers Talismans Shields Tower_Shields Crest_Shields
Targes Bucklers Foci Rings Amulets Belts Traps Stackable_Currency Essence Omen""".split()
LINK = re.compile(r'<a [^>]*href="([^"]+)"[^>]*>\s*<img[^>]*src="(https://cdn\.poe2db\.tw/image/Art/2DItems/[^"]+)"')


def key(name):
    return re.sub("[^a-z0-9]", "", name.lower())


def get(url):
    with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; asset-check)"}), timeout=40) as response:
        return response.read()


def listed(page):
    text = get("https://poe2db.tw/us/" + page).decode("utf8", "replace")
    return [(key(unquote(html.unescape(href)).split("/")[-1]), url) for href, url in LINK.findall(text)]


def wanted():
    from guided import workspace_data
    data = workspace_data()
    names = {b["name"] for b in data["bases"]} | set(data["currencies"]) | {"Divine Orb", "Chaos Orb", "Exalted Orb"}
    for materials in data["methods"].values():
        names.update(materials)
    return sorted(names)


def file_name(url):
    stem = unquote(url).split("/2DItems/")[1].rsplit(".", 1)[0]
    return re.sub("[^a-z0-9]+", "-", stem.lower()).strip("-") + ".webp"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    found = {}
    with ThreadPoolExecutor(4) as pool:
        for rows in pool.map(listed, PAGES):
            for name, url in rows:
                found.setdefault(name, url)
    names = wanted()
    urls = {name: found[key(name)] for name in names if key(name) in found}

    def save(url):
        path = OUT / file_name(url)
        if not path.exists():
            body = get(quote(url, safe=":/%"))
            if body[:4] != b"RIFF" or body[8:12] != b"WEBP":
                raise ValueError("Not a WebP picture: " + url)
            path.write_bytes(body)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(save, set(urls.values())))
    index = {name: file_name(url) for name, url in urls.items()}
    (OUT / "art.json").write_text(json.dumps(index, indent=0, sort_keys=True) + "\n", encoding="utf8")
    print(f"{len(index)} names, {len(set(index.values()))} pictures. Missing: {[n for n in names if n not in index]}")


if __name__ == "__main__":
    main()
