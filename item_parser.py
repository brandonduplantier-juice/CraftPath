"""Parse English clipboard and trade text without silently discarding uncertain affixes."""
import re
from collections import defaultdict
from dataclasses import asdict

from catalog import bases, pool, table
from item_state import ItemState, RolledAffix

_NUMBER = r"\d+(?:\.\d+)?"
_SPEC = re.compile(rf"\(({_NUMBER})[-–—]({_NUMBER})\)|({_NUMBER})")
_SUFFIX = re.compile(r"\s*\((crafted|fractured|desecrated|forgemark(?:ed)?|implicit|rune|enchant|augmented)\)$", re.I)
_META = re.compile(
    r"^(?:item class|rarity|item level|requires? level|requirements?|requires?|level|str|dex|int|"
    r"quality|sockets|physical damage|elemental damage|chaos damage|critical (?:hit|strike) chance|"
    r"attacks per second|weapon range|reload time|armour|energy shield|evasion(?: rating)?|"
    r"block chance|spirit|note|price|asking price|buyout|(?:physical |elemental |total )?dps)\s*:"
    r"|^(?:~price|~b/o|listed |verified$|requires level |online$|offline$)", re.I)
_FLAGS = ("crafted", "fractured", "desecrated", "forgemark")


def _clean(text):
    return re.sub(r"(?<=\d)\(\d+(?:\.\d+)?[-–—]\d+(?:\.\d+)?\)", "", text)


def _norm(text):
    return " ".join(_SPEC.sub("#", _clean(text)).replace("+#", "#").strip(" .").casefold().split())


def limits(text):
    return [(float(a or c), float(b or c)) for a, b, c in _SPEC.findall(text)]


def rolls(line):
    return tuple(float(x) for x in re.findall(_NUMBER, _clean(line)))


def _fits(line, canonical):
    values, pairs = rolls(line), limits(canonical)
    return (_norm(line) == _norm(canonical) and len(values) == len(pairs)
            and all(lo <= v <= hi and (v.is_integer() or not lo.is_integer() or not hi.is_integer())
                    for v, (lo, hi) in zip(values, pairs)))


def _field(raw, key, pattern=r"[^\n]+"):
    found = re.search(rf"^{key}:[ \t]*({pattern})", raw, re.M | re.I)
    return found[1].strip() if found else ""


def _dps(raw):
    aps = _field(raw, "Attacks per Second", _NUMBER)
    if not aps or not 0 < float(aps) < 1000:
        return None
    result = {"aps": float(aps)}
    for tag in ("Physical", "Elemental", "Chaos"):
        line = _field(raw, tag + " Damage")
        pairs = re.findall(r"(\d+)\s*(?:[-–—]|to)\s*(\d+)", line)
        if line and (not pairs or any(len(b) > 10 or int(a) > int(b) for a, b in pairs)):
            return None
        result[tag.lower()] = round(sum((int(a) + int(b)) / 2 for a, b in pairs) * result["aps"], 2)
    result["total"] = round(sum(result[k] for k in ("physical", "elemental", "chaos")), 2)
    return result if result["total"] else None


def _header(raw):
    head = re.split(r"^-{3,}|^Item Level:", raw, flags=re.M | re.I)[0]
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
    section = annotation = ""
    block = 0
    for line in raw.splitlines():
        low = line.casefold()
        if not line or (block == 0 and line in header) or _META.search(line):
            continue
        if set(line) == {"-"}:
            section = annotation = ""
            block += 1
            continue
        if low in ("corrupted", "duplicated", "unidentified", "mirrored", "split", "sanctified"):
            locks.append(line)
            continue
        if low.rstrip(":") in ("implicit", "implicits", "prefixes", "suffixes", "explicit", "explicits"):
            section = low.rstrip(":")
            annotation = ""
            block += 1
            continue
        if low.startswith("{") and low.endswith("}") and "modifier" in low:
            annotation = low
            block += 1
            continue
        basic = line.removeprefix("- ").strip(" .")
        tags = set()
        while suffix := _SUFFIX.search(basic):
            tags.add(suffix[1].lower().replace("forgemarked", "forgemark"))
            basic = basic[:suffix.start()].strip()
        tags.update(flag for flag in _FLAGS if flag in annotation)
        if tags & {"rune", "enchant"} or "enchant" in annotation:
            runes.append(line)
            continue
        if ("implicit" in tags or section.startswith("implicit") or "implicit" in annotation
                or (not tags and not annotation and not section and
                    any(_fits(basic, t) for t in innate) and not explicit and
                    any(x.startswith("---") for x in raw.split(line, 1)[-1].splitlines()))):
            implicit.append(basic)
            continue
        side = "Prefix" if "prefix" in section + annotation else "Suffix" if "suffix" in section + annotation else None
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
        options = []
        for m in by_text[_norm(basic)]:
            if m.get("source") == "desecrated" and "desecrated" not in tags:
                continue
            if m.get("source") == "essence" and "crafted" not in tags:
                continue
            texts = m["text"]
            chunk = lines[i:i + len(texts)]
            if annotation and (i + len(texts) < len(lines)
                               and lines[i + len(texts)][3] == block):
                continue
            if side and side != m["affix_type"]:
                continue
            if len(chunk) == len(texts) and all(
                    row[3] == block and _fits(row[0], spec) for row, spec in zip(chunk, texts)):
                options.append((m, chunk))
        if len(options) > 1:
            # Advanced clipboard ranges can distinguish overlapping damage tiers.
            def consistent(option):
                mod, chunk = option
                for row, spec in zip(chunk, mod["text"]):
                    hints = re.findall(r"(?<=\d)\(([\d.]+)[-–—]([\d.]+)\)", row[0])
                    if hints and [(float(a), float(b)) for a, b in hints] != [
                            (a, b) for a, b in limits(spec) if a != b]:
                        return False
                quoted = re.search(r'["“]([^"”]+)["”]', annotation)
                return not quoted or quoted[1] == mod.get("affix_name", "").casefold()
            options = [option for option in options if consistent(option)]
        # Never guess between a hybrid and two plausible independent affixes.
        if len(options) > 1:
            viable = [(m, chunk) for m, chunk in options if len(chunk) > 1 or
                      i + 1 == len(lines) or any(len(n["text"]) == 1 and _fits(lines[i+1][0], n["text"][0])
                                                 for n in by_text[_norm(lines[i+1][0])])]
            if viable:
                options = viable
        if len(options) != 1:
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
    raw = "\n".join(s.strip() for s in raw.splitlines())
    head = _header(raw)
    # Only the actual name and base may be ignored. Unknown text before
    # the first divider must not turn into free slots.
    name_lines = []
    if base_name:
        pos = next((i for i, line in enumerate(head)
                    if base_name.casefold() in line.casefold()), None)
        if pos is not None:
            name_lines = head[max(0, pos-1):pos+1]
    head = name_lines
    innate = info.get("implicit", "").splitlines()
    lines, implicit, runes, locks = _lines(raw, head, innate)
    level = int(_field(raw, "Item Level", r"\d+") or 0)
    mods = [m if isinstance(m, dict) else vars(m) for m in pool_mods]
    matched, unknown = _match(lines, mods, level or 100)
    warnings = []
    rarity = _field(raw, "Rarity").capitalize()
    inferred = not rarity
    if inferred:
        if len(matched) > 2 or any(sum(a.affix_type == side for a in matched) > 1 for side in ("Prefix", "Suffix")):
            rarity = "Rare"
        else:
            rarity = "Magic" if matched else "Normal"
            warnings.append("Add a Rarity line to confirm the item's crafting limits.")
    if source == "clipboard" and info and any(not any(_fits(line, t) for t in innate) for line in implicit):
        warnings.append("An implicit is outside this base's recorded values. Check the item text.")
    if info.get("availability") == "unconfirmed":
        warnings.append("This base is not confirmed available in this league.")
    if "{variant:" in info.get("implicit", ""):
        warnings.append("This base has variant-dependent implicits. Confirm the variant.")
    item_class = _field(raw, "Item Class").casefold()
    cls = info.get("class_name", "").casefold()
    aliases = {"warstaff": "quarterstaves", "staff": "staves", "focus": "foci",
               "traptool": "traps", "crestshield": "shields", "towershield": "shields",
               "targe": "shields"}
    if cls and item_class and item_class not in (cls, cls + "s", aliases.get(cls)):
        warnings.append("The copied item class and exact base do not agree.")
    if len(re.findall(r"^item level:", raw, re.M | re.I)) > 1 or len(re.findall(r"^rarity:", raw, re.M | re.I)) > 1:
        warnings.append("Paste only one item at a time.")
    if info.get("ambiguous"):
        warnings.append("Multiple base variants share this name. Verify the exact variant.")
    if unknown:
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
    response = {**params, "matched": [dict(asdict(a), text=a.line, hybrid=" / " in a.line,
                                            ambiguous=False) for a in matched],
                "unmatched": unknown, "implicits": [{"line": s} for s in implicit],
                "n_matched": len(matched), "n_implicit": len(implicit), "n_unmatched": len(unknown),
                "safe": safe, "warnings": warnings, "ok": True, "note": " ".join(warnings),
                "rarity_inferred": inferred, "detected_base": base_token, "used_base": base_token,
                "confidence": "matched" if safe else "review", "dps": _dps(raw),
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
    if "crafted" in text.lower():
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
    if not result["safe"]:
        return result, None
    affixes = tuple(RolledAffix.from_row(m) for m in result["matched"])
    props = {key: result[key] for key in ItemState.__dataclass_fields__ if key in result}
    props.update(affixes=affixes, implicits=tuple(i["line"] for i in result["implicits"]))
    return result, ItemState(**props)
