"""Parse English clipboard and trade text without silently discarding uncertain affixes."""
import re
from collections import defaultdict
from dataclasses import asdict

from catalog import bases, pool, table
from item_state import ItemState, RolledAffix, capacity

_NUMBER = r"\d+(?:\.\d+)?"
_SPEC = re.compile(rf"\(({_NUMBER})[-–—]({_NUMBER})\)|({_NUMBER})")
_ROLL = re.compile(rf"({_NUMBER})(?:\(({_NUMBER})[-–—]({_NUMBER})\))?")
_SUFFIX = re.compile(r"\s*\((crafted|fractured|desecrated|forgemark(?:ed)?|implicit|rune|enchant|augmented)\)$", re.I)
_META = re.compile(
    r"^(?:item class|rarity|item level|requires? level|requirements?|requires?|level|str|dex|int|"
    r"quality|sockets|physical damage|elemental damage|chaos damage|critical (?:hit|strike) chance|"
    r"attacks per second|weapon range|reload time|armour|energy shield|evasion(?: rating)?|"
    r"block chance|spirit|note|price|asking price|buyout|(?:physical |elemental |total )?dps)\s*:"
    r"|^(?:~price|~b/o|listed |verified$|requires level |online$|offline$)", re.I)
_FLAGS = ("crafted", "fractured", "desecrated", "forgemark")
_ANNOTATION = re.compile(
    r'\{\s*(?P<flags>(?:(?:crafted|fractured|desecrated|forgemark(?:ed)?)\s+)*)'
    r'(?P<kind>prefix|suffix|implicit|enchant|rune)\s+modifier'
    r'(?:\s+["“](?P<name>[^"”]+)["”])?(?:\s+\(tier:\s*(?P<tier>[1-9]\d?)\))?'
    r'(?:\s+[-–—]\s+(?P<tags>[a-z_]+(?:[ ,]+[a-z_]+)*))?\s*\}', re.I)


# Patch 1.0.1 raised these ranges. Items found earlier keep the old roll until a
# Divine Orb updates them, so their copies must still resolve to the same tier.
# https://pathofexile2.com/community/post/24252 (Item Changes)
_PRE_1_0_1 = {
    **{f"{kind}DamagePercent{i}": span for kind in ("Fire", "Cold", "Lightning", "Chaos")
       for i, span in enumerate(((8, 12), (13, 17), (18, 22), (23, 28)), 1)},
    **{f"SpellDamage{i}": span for i, span in enumerate(
        ((9, 14), (15, 20), (21, 26), (27, 32), (33, 38), (39, 45)), 1)},
}


def _clean(text):
    return re.sub(r"(?<=\d)\(\d+(?:\.\d+)?[-–—]\d+(?:\.\d+)?\)", "", text)


def _norm(text):
    return " ".join(_SPEC.sub("#", _clean(text)).replace("+#", "#").strip(" .").casefold().split())


def limits(text):
    return [(float(a or c), float(b or c)) for a, b, c in _SPEC.findall(text)]


def rolls(line):
    return tuple(float(x) for x in re.findall(_NUMBER, _clean(line)))


def _fits(line, canonical):
    # Bind each hint to its actual roll, including beside fixed values. A sole
    # value-compatible row can still contradict the supplied endpoints.
    values, pairs = _ROLL.findall(line), limits(canonical)
    if _norm(line) != _norm(canonical) or len(values) != len(pairs):
        return False
    for (number, a, b), (lo, hi) in zip(values, pairs):
        value = float(number)
        if a and (float(a), float(b)) != (lo, hi):
            return False
        if not lo <= value <= hi or (lo.is_integer() and hi.is_integer() and not value.is_integer()):
            return False
    return True


def _fits_before_1_0_1(line, mod):
    """Old roll of a retuned tier. Advanced copies may show either range."""
    span = _PRE_1_0_1.get(mod["mod_id"])
    if not span or len(mod["text"]) != 1:
        return False
    current = mod["text"][0]
    if _norm(line) != _norm(current):
        return False
    hints = [(float(a), float(b)) for _, a, b in _ROLL.findall(line) if a]
    return (all(hint in (span, limits(current)[0]) for hint in hints)
            and _fits(_clean(line), _SPEC.sub("({}-{})".format(*span), current, count=1)))


def _field(raw, key, pattern=r"[^\n]+"):
    found = re.search(rf"^{key}[ \t]*:[ \t]*({pattern})", raw, re.M | re.I)
    return found[1].strip() if found else ""


def _fields(raw, key):
    return re.findall(rf"^{key}[ \t]*:[ \t]*(.*)$", raw, re.M | re.I)


def _property(raw, key):
    fields = _fields(raw, key)
    if not fields:
        return None  # Distinct from a present but blank or duplicated property.
    return re.sub(r"\s*\(augmented\)$", "", fields[0], flags=re.I) if len(fields) == 1 else ""


def _dps(raw, info):
    weapon = info.get("weapon")
    rate = _property(raw, "Attacks per Second")
    if not weapon or not rate or not re.fullmatch(_NUMBER, rate) or not 0 < float(rate) < 1000:
        return None, "unavailable"

    # Base damage types and flat additions tell us which properties cannot
    # safely be omitted. Never reconstruct their values from modifiers.
    required = {key[:-3].lower() for key in weapon if key.endswith("Max")}
    required.update(re.findall(r"\badds? [^\n]*?\b(physical|fire|cold|lightning|chaos) damage\b",
                               raw.casefold()))
    elemental = {"fire", "cold", "lightning"}
    result = {"aps": float(rate), "total": None}
    for key, types in (("physical", {"physical"}), ("elemental", elemental), ("chaos", {"chaos"})):
        line = _property(raw, key + " Damage")
        expected = len(required & types)
        if line is None and not expected:
            result[key] = 0
            continue
        result[key] = None
        if not line:
            continue
        parts = line.split(",")
        if not max(1, expected) <= len(parts) <= len(types):
            continue
        pairs = [re.fullmatch(r"(\d{1,10})\s*(?:[-–—]|to)\s*(\d{1,10})", part.strip(), re.I)
                 for part in parts]
        if all(m and int(m[1]) <= int(m[2]) for m in pairs):
            result[key] = round(sum(int(m[1]) + int(m[2]) for m in pairs) * result["aps"] / 2, 2)
    values = [result[k] for k in ("physical", "elemental", "chaos")]
    if None in values:
        return (result, "partial") if any(values) else (None, "unavailable")
    result["total"] = round(sum(values), 2)
    return result, "complete"


def _header(raw):
    head = re.split(r"^-{3,}|^Item Level[ \t]*:", raw, flags=re.M | re.I)[0]
    return [s for s in head.splitlines() if s and not _META.match(s)]


def exact_base(raw):
    header = _header(raw)
    index = {name.casefold(): name for name in bases()}
    for line in reversed(header):
        if line.casefold() in index:
            return index[line.casefold()]
    if _field(raw, "Rarity").lower() == "magic" and header:
        # Magic items often put the prefix and suffix around the base name.
        padded = " " + header[-1].casefold() + " "
        matches = [n for n in index if " " + n + " " in padded]
        if matches:
            longest = max(matches, key=len)
            if all(x in longest for x in matches):
                return index[longest]
    return None


def detect_base(raw, valid_tokens):
    name = exact_base(raw)
    token = bases()[name]["token"] if name else None
    return token if token in valid_tokens else None


def _lines(raw, header, innate):
    explicit, implicit, runes, locks = [], [], [], []
    section = ""
    annotation = None
    attached = False
    block = 0
    for line in [*raw.splitlines(), "---"]:
        low = line.casefold()
        if not line:
            continue
        if block == 0 and header and line == header[0] and not line.startswith("{"):
            header = header[1:]
            continue
        if not annotation and _META.search(line):
            continue
        category = low.rstrip(":")
        divider = set(line) == {"-"}
        locked = low in ("corrupted", "duplicated", "unidentified", "mirrored", "split", "sanctified")
        heading = category in ("implicit", "implicits", "prefixes", "suffixes", "explicit", "explicits")
        # Pinned variant-dependent implicit rows begin with "{variant:N}".
        # Keep them visible even though a variant is required for planning.
        advanced = line.endswith("}") or (line.startswith("{") and not low.startswith("{variant:"))
        if divider or locked or heading or advanced or _META.search(line):
            if annotation and not attached:
                locks.append("Missing modifier after " + annotation[0])
            annotation = None
            attached = False
            block += 1
            if divider:
                section = ""
            elif locked:
                locks.append(line)
            elif heading:
                section = category
            elif advanced:
                annotation = _ANNOTATION.fullmatch(line)
                if not annotation:
                    locks.append("Unsupported modifier annotation " + line)
            continue
        basic = line.removeprefix("- ").strip(" .")
        tags = set()
        while suffix := _SUFFIX.search(basic):
            tags.add(suffix[1].lower().replace("forgemarked", "forgemark"))
            basic = basic[:suffix.start()].strip()
        kind = annotation["kind"].casefold() if annotation else ""
        if annotation:
            attached = True
            tags.update(annotation["flags"].casefold().replace("forgemarked", "forgemark").split())
            if kind in ("rune", "enchant", "implicit"):
                tags.add(kind)
        if tags & {"rune", "enchant", "implicit"} and (
                kind in ("prefix", "suffix") or tags.intersection(_FLAGS)):
            locks.append("Conflicting modifier annotations on " + line)
        if tags & {"rune", "enchant"}:
            runes.append(line)
            continue
        if ("implicit" in tags or section.startswith("implicit") and not annotation
                or (not tags and not annotation and not section and
                    any(_fits(basic, t) for t in innate) and not explicit and
                    any(x.startswith("---") for x in raw.split(line, 1)[-1].splitlines()))):
            implicit.append(basic)
            continue
        side = {"prefix": "Prefix", "suffix": "Suffix"}.get(kind or section.removesuffix("es"))
        explicit.append((basic, line, tags, block, side, annotation))
    return explicit, implicit, runes, locks


def _match(lines, mods, level):
    by_text = defaultdict(list)
    for mod in mods:
        if mod.get("text") and mod.get("level", 0) <= level:
            by_text[_norm(mod["text"][0])].append(mod)
    matched, unknown = [], []
    i = 0
    while i < len(lines):
        basic, original, tags, block, side, annotation = lines[i]
        options, older = [], []
        for m in by_text[_norm(basic)]:
            if m.get("source") == "desecrated" and "desecrated" not in tags:
                continue
            if m.get("source") == "essence" and "crafted" not in tags and m["mod_id"] != "EssenceBreach":
                continue
            texts = m["text"]
            chunk = lines[i:i + len(texts)]
            if annotation and (i + len(texts) < len(lines)
                               and lines[i + len(texts)][3] == block):
                continue
            if side and side != m["affix_type"]:
                continue
            if annotation:
                if annotation["name"] and annotation["name"].casefold() != m.get("affix_name", "").casefold():
                    continue
                if annotation["tier"] and int(annotation["tier"]) != m.get("tier"):
                    continue
                if annotation["tags"] and any(
                        tag.strip().casefold().replace(" ", "_") not in m.get("mod_tags", [])
                        for tag in annotation["tags"].split(",")):
                    continue
            if len(chunk) == len(texts) and all(
                    row[3] == block and _fits(row[0], spec) for row, spec in zip(chunk, texts)):
                options.append((m, chunk))
            elif len(chunk) == len(texts) == 1 and _fits_before_1_0_1(basic, m):
                older.append((m, chunk))
        # A current tier always wins over a pre-1.0.1 reading of the same number.
        options = options or older
        # Never guess between a hybrid and two plausible independent affixes.
        if len(options) > 1:
            viable = [(m, chunk) for m, chunk in options if len(chunk) > 1 or
                      i + 1 == len(lines) or any(len(n["text"]) == 1 and _fits(lines[i+1][0], n["text"][0])
                                                 for n in by_text[_norm(lines[i+1][0])])]
            if viable:
                options = viable
        if len(options) != 1:
            if annotation:
                unknown.append(annotation[0])
                while i < len(lines) and lines[i][3] == block:
                    unknown.append(lines[i][1])
                    i += 1
                continue
            unknown.append(original)
            i += 1
            continue
        m, chunk = options[0]
        flags = {k: any(k in row[2] for row in chunk) for k in _FLAGS}
        affix = RolledAffix.from_row(m, **flags, line=" / ".join(row[1] for row in chunk),
                                     values=tuple(v for row in chunk for v in rolls(row[0])))
        matched.append(affix)
        i += len(chunk)
    return matched, unknown


def parse_item(raw, pool_mods, base_token=None, *, base_name="", info=None, source="clipboard"):
    info = info or {}
    original = raw
    raw = "\n".join(s.strip() for s in raw.splitlines())
    head = _header(raw)
    # Only the actual name and base may be ignored. Unknown text before
    # the first divider must not turn into free slots.
    warnings = []
    rarity = _field(raw, "Rarity").capitalize()
    classes = _fields(raw, "Item Class")
    if len(classes) > 1 or classes and not classes[0]:
        warnings.append("Confirm a single Item Class for the copied base.")
    if len(head) > 1 and base_name:
        prior = next((n for n in bases() if n.casefold() == head[-2].casefold()), None)
        if head[-1].casefold() != base_name.casefold() or len(head) > 2 or rarity in ("Normal", "Magic"):
            warnings.append("Check the item name and base in the copied header.")
        elif prior and not classes and bases()[prior]["class_name"] != info.get("class_name"):
            warnings.append("The name and base match different equipment classes. Copy the Item Class line.")
    head = head[-2:] if base_name else []
    innate = info.get("implicit", "").splitlines()
    lines, implicit, runes, locks = _lines(raw, head, innate)
    levels = _fields(raw, "Item Level")
    level = int(levels[0]) if len(levels) == 1 and re.fullmatch(r"[0-9]{1,3}", levels[0]) else 0
    if not 1 <= level <= 100:
        warnings.append("Supply one complete Item Level field with a whole number from 1 to 100.")
    mods = [m if isinstance(m, dict) else vars(m) for m in pool_mods]
    matched, unknown = _match(lines, mods, level or 100)
    inferred = not rarity
    if inferred:
        # A two-prefix Dusk could still be Magic. Only infer Rare when a
        # verified Magic layout rules out the observed occupancy.
        try:
            limits_by_side = capacity(base_name, "Magic")
        except ValueError as exc:
            warnings.append(str(exc))
            limits_by_side = None
        if limits_by_side and any(sum(a.affix_type == side for a in matched) > limit
                                  for side, limit in zip(("Prefix", "Suffix"), limits_by_side)):
            rarity = "Rare"
        else:
            rarity = "Magic" if matched else "Normal"
            warnings.append("Add a Rarity line to confirm the item's crafting limits.")
    if source == "clipboard" and info and any(not any(_fits(line, t) for t in innate) for line in implicit):
        warnings.append("An implicit is outside this base's recorded values. Check the item text.")
    if info.get("availability") == "unconfirmed":
        warnings.append("This base is not confirmed available in this league.")
    item_class = classes[0].casefold() if classes else ""
    cls = info.get("class_name", "").casefold()
    aliases = {"warstaff": "quarterstaves", "staff": "staves", "focus": "foci",
               "traptool": "traps", "crestshield": "shields", "towershield": "shields",
               "targe": "shields"}
    if cls and item_class and item_class not in (cls, cls + "s", aliases.get(cls)):
        warnings.append("The copied item class and exact base do not agree.")
    if len(levels) > 1 or len(_fields(raw, "Rarity")) > 1:
        warnings.append("Paste only one item at a time.")
    if unknown:
        if any(re.search(r"\d\(\d", line) for line in unknown):
            warnings.append("Check both rolled values and advanced ranges against the same tier.")
        if any(line.startswith("{") for line in unknown):
            warnings.append("Check the complete modifier block, including its name, tier and all lines.")
        warnings.append("Unresolved modifiers. Edit the paste or copy advanced item text before modifying.")
    if locks:
        warnings.append("Item locked or unsupported: " + ", ".join(locks))
    if any(a.forgemark for a in matched):
        warnings.append("Pending Forgemark. Paste the reforged result before planning.")
    if any("forgemark" in s.lower() for s in unknown):
        locks.append("Unresolved Forgemark")
    quality = int(_field(raw, "Quality", r"\+?\d+") or 0)
    name = head[0] if head else base_name
    params = dict(base_token=base_token, item_level=level, rarity=rarity, affixes=matched,
                  base_name=base_name, item_class=info.get("class_name", _field(raw, "Item Class")),
                  name=name, quality=quality, implicits=tuple(implicit), sockets=_field(raw, "Sockets"),
                  runes=tuple(runes), corrupted="corrupted" in (s.lower() for s in locks),
                  locks=tuple(locks), unknown=tuple(unknown), source=source,
                  prefix_delta=info.get("prefix_delta", 0), suffix_delta=info.get("suffix_delta", 0))
    try:
        state = ItemState(**params)
    except ValueError as exc:
        warnings.append(str(exc))
        state = None
    safe = bool(state and state.editable() and not warnings)
    dps, dps_status = _dps(raw, info)
    rare_capacity = dict(zip(("Prefix", "Suffix"), capacity(base_name, "Rare"))) if state else None
    response = {**params, "matched": [dict(asdict(a), text=a.line, hybrid=" / " in a.line,
                                            ambiguous=False) for a in matched],
                "unmatched": unknown, "implicits": [{"line": s} for s in implicit],
                "n_matched": len(matched), "n_implicit": len(implicit), "n_unmatched": len(unknown),
                "safe": safe, "warnings": warnings, "ok": True, "note": " ".join(warnings),
                "rarity_inferred": inferred, "detected_base": base_token, "used_base": base_token,
                "confidence": "matched" if safe else "review", "dps": dps, "dps_status": dps_status,
                "rare_capacity": rare_capacity, "original_text": original if source == "clipboard" else "",
                "open_prefixes": state.open_pre() if state and not unknown else None,
                "open_suffixes": state.open_suf() if state and not unknown else None}
    del response["affixes"]
    return response


def import_item(body):
    text = body.get("text", "")
    if not isinstance(text, str) or len(text) > 12000 or len(text.splitlines()) > 140:
        raise ValueError("Paste one item of up to 12,000 characters.")
    text = "\n".join(s.strip() for s in text.strip().splitlines())
    source = "clipboard" if text else "scratch"
    base = exact_base(text) if text else body.get("base_name")
    if not isinstance(base, str) or base not in bases():
        raise ValueError("Include a supported exact base name, such as Serrated Quiver.")
    info = bases()[base]
    token = info["token"]
    if not text:
        lvl = body.get("item_level")
        if type(lvl) is not int or not 1 <= lvl <= 100:
            raise ValueError("Choose an item level from 1 to 100.")
        text = f"Rarity: Normal\n{base}\nItem Level: {lvl}\n"
        text += "\n".join(f"{s} (implicit)" for s in info.get("implicit", "").splitlines())
    mods = pool(token).copy()
    if "crafted" in text.lower() or "maximum quality" in text.lower():
        special = table("essence_mods")
        for e in table("essences_by_class").get(info["class_name"], []):
            if e["mod"] in special:
                mods.setdefault(e["mod"], special[e["mod"]])
    if "desecrated" in text.lower():
        from build_weights import weight_for_base
        for m in table("desecrated_mods")["mods"]:
            if (weight_for_base(m["tags"], token) or 0) > 0:
                mods.setdefault(m["mod_id"], dict(m, text=m["lines"]))
    result = parse_item(text, mods.values(), token, base_name=base, info=info, source=source)
    if source == "clipboard":
        result["original_text"] = body["text"]
    if not result["safe"]:
        return result, None
    affixes = tuple(RolledAffix.from_row(m) for m in result["matched"])
    props = {key: result[key] for key in ItemState.__dataclass_fields__ if key in result}
    props.update(affixes=affixes, implicits=tuple(i["line"] for i in result["implicits"]))
    return result, ItemState(**props)
