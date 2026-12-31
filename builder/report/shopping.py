"""The shopping list (PLAN.md §1, §7): every item a result uses, what to look for, what it should
cost, and an official trade-site search for each, made only when the user clicks.

A rare's affixes are identified exactly: the optimizer writes each affix at a fixed roll for the
gear tier (builder/search/rares.py), so a mod whose rolled lines appear on the item is the one it
chose, and its rank in its group on that base is the tier. Each affix maps to trade stat ids
through the trade hashes PoB exports with every mod.

A rare's trade search starts strict and loosens only when nothing is listed: the exact base with
the modeled rolls, then any base of the item class at each affix's tier floor (weapons and jewels
keep their base: a weapon's damage and a jewel's mod pool depend on it), then all but one affix.

A unique whose variants the search chose (Megalomaniac's notables, From Nothing's keystone,
Controlled Metamorphosis's ring) is searched with a stat filter for each line those variants add,
matched to the trade site's stat list by text; its listings price that exact version
(builder/data/unique_versions.py keeps the price per version), where poe.ninja's price is for any.
"""

from __future__ import annotations

import re
import statistics
import time
from collections import Counter
from collections.abc import Callable
from types import SimpleNamespace

from builder.data import GameData, liveness, rare_prices, unique_versions
from builder.data.trade import TradeClient, TradeStopped, ready_url
from builder.search.radius import TAG, variants_of
from builder.search import anoints, granted_rolls, models, rares
from builder.report import bonded
from builder.search.rares import ANCIENT_CRAFTS, EFFECT, JEWEL_CRAFTS, MELANCHOLY_CRAFTS, RANGE, TIER_RULES, boosted, rare_rules_tier, conflicts, mod_lines, pool_tags, roll

# (SEARCHC1; THE USER 23 Nov: never an empty rune socket, "quality of life runes (reduced curse duration, item rarity, cost
# efficiency, the 'emergent' augments, etc.)") a socket nothing scored for holds a filler the player may swap
def filler_note(why: str) -> str:
    """What the shopping list says of a socket filler (Gear.fill_sockets' class)."""
    return (f"Socket filler ({why or 'quality of life'}): no rune raised the build's score in this socket, so this pick "
            "is the player's choice; swap it freely for any augment you prefer")


NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
SLOT_ORDER = ["Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Ring 1", "Ring 2", "Ring 3", "Belt"]
LINK_STATUS = "available"  # instant buyout and in-person sellers who are online
WEAPON_CATEGORY = {
    "Bow": "weapon.bow", "Crossbow": "weapon.crossbow", "Talisman": "weapon.talisman", "Wand": "weapon.wand",
    "Sceptre": "weapon.sceptre", "Dagger": "weapon.dagger", "Claw": "weapon.claw", "Spear": "weapon.spear",
    "Flail": "weapon.flail", "One Hand Sword": "weapon.onesword", "One Hand Axe": "weapon.oneaxe",
    "One Hand Mace": "weapon.onemace", "Two Hand Sword": "weapon.twosword", "Two Hand Axe": "weapon.twoaxe",
    "Two Hand Mace": "weapon.twomace", "Fishing Rod": "weapon.rod",
}
OTHER_CATEGORY = {
    "Shield": "armour.shield", "Focus": "armour.focus", "Buckler": "armour.buckler", "Quiver": "armour.quiver",
    "Helmet": "armour.helmet", "Body Armour": "armour.chest", "Gloves": "armour.gloves", "Boots": "armour.boots",
    "Amulet": "accessory.amulet", "Ring": "accessory.ring", "Belt": "accessory.belt", "Jewel": "jewel",
}
KEEP_BASE = {"weapon", "jewel"}  # categories whose searches always name the base
MAGIC_TYPES = {"Flask", "Charm"}  # magic items with their own affix pools, priced flat (not the rare model)
POOLS = {"Jewel": "Jewel", "Flask": "Flask", "Charm": "Charm"}  # affix pool by item type; "Item" otherwise


def trade_category(base: dict) -> str | None:
    kind = base["type"]
    if kind == "Staff":
        return "weapon.warstaff" if base.get("subType") == "Warstaff" else "weapon.staff"
    return WEAPON_CATEGORY.get(kind) or OTHER_CATEGORY.get(kind)


def slot_key(slot: str) -> tuple:
    if slot in SLOT_ORDER:
        return (SLOT_ORDER.index(slot), slot)
    return (len(SLOT_ORDER), slot)


# Affixes -------------------------------------------------------------------------------------

_RANKED: dict[tuple, list[tuple[dict, int]]] = {}
_ODDS: dict[tuple, dict[str, tuple[float, float]]] = {}


def mod_odds(data: GameData, base_name: str, pool: str, item_level: int) -> dict[str, tuple[float, float]]:
    """Mod id -> (share of the spawn weight among all the base's affixes, share among its kind's),
    as builder.search.rares.AffixPools computes them for the crafting estimate."""
    key = (id(data), base_name, pool, item_level)
    if key not in _ODDS:
        base = next(b for b in data.bases if b["name"] == base_name)
        tags = pool_tags(base)  # with an implicit's pool tags (Grasping Mail's ring mods, rares.IMPLICIT_POOL_TAGS)
        weights, totals = {}, {"Prefix": 0, "Suffix": 0}
        for mod in data.mods.get(pool, []):
            if mod.get("type") not in ("Prefix", "Suffix") or mod.get("level", 0) > item_level:
                continue
            weight = next((v for k, v in zip(mod.get("weightKey") or [], mod.get("weightVal") or []) if k in tags), 0)
            if weight > 0:
                weights[mod["id"]] = (weight, mod["type"])
                totals[mod["type"]] += weight
        _ODDS[key] = {i: (w / max(1, sum(totals.values())), w / max(1, totals[t])) for i, (w, t) in weights.items()}
    return _ODDS[key]


def ranked_affixes(data: GameData, base_name: str, pool: str) -> list[tuple[dict, int]]:
    """(mod, tier) for every affix the base can roll; tier 1 is its group's best for this base
    (the ranking builder.search.rares.AffixPools uses)."""
    key = (id(data), base_name, pool)
    if key in _RANKED:
        return _RANKED[key]
    base = next(b for b in data.bases if b["name"] == base_name)
    tags = pool_tags(base)
    groups: dict[tuple[str, str], list[dict]] = {}
    for mod in data.mods.get(pool, []):
        if mod.get("type") not in ("Prefix", "Suffix"):
            continue
        weight = 0
        for tag, value in zip(mod.get("weightKey") or [], mod.get("weightVal") or []):
            if tag in tags:
                weight = value
                break
        if weight > 0:
            groups.setdefault((mod["group"], mod["type"]), []).append(mod)
    ranked = [(mod, tier) for mods in groups.values()
              for tier, mod in enumerate(sorted(mods, key=lambda m: -m.get("level", 0)), start=1)]
    _RANKED[key] = ranked
    return ranked


def identify(item: dict, data: GameData, fraction: float) -> list[tuple[dict | None, int | None, list[str]]]:
    """(mod, tier, its lines) for each affix on an optimizer rare, in the item's order; lines no
    mod accounts for come back with mod None."""
    pool = POOLS.get(item["type"], "Item")
    if not any(b["name"] == item["base"] for b in data.bases):
        return [(None, None, [line]) for line in item["affixes"]]
    # A crafted 0.5 jewel (builder/search/rares.py JEWEL_CRAFTS): its effect line boosts one kind
    effect = next(((float(m.group(1)), m.group(2)[:-2]) for line in item["affixes"] if (m := EFFECT.search(line))), None)
    crafts = {mod_id for ids in JEWEL_CRAFTS.values() for mod_id in ids} | set(MELANCHOLY_CRAFTS) | ANCIENT_CRAFTS
    candidates = list(ranked_affixes(data, item["base"], pool))
    if pool == "Jewel":
        candidates += [(m, 1) for m in data.mods.get("Jewel", []) if m["id"] in crafts]
    by_line: dict[str, list[tuple[dict, int, list[str]]]] = {}
    for mod, tier in candidates:
        lines = [roll(line, fraction) for line in mod_lines(mod)]
        if effect and mod["type"] == effect[1] and mod["id"] not in crafts:
            lines = [boosted(line, effect[0]) for line in lines]
        if lines:
            by_line.setdefault(lines[0], []).append((mod, tier, lines))
    remaining = list(item["affixes"])
    found = []
    while remaining:
        line = remaining[0]
        options = [o for o in by_line.get(line, []) if all(remaining.count(l) >= o[2].count(l) for l in o[2])]
        if not options:
            found.append((None, None, [remaining.pop(0)]))
            continue
        mod, tier, lines = max(options, key=lambda o: (len(o[2]), -o[1]))
        for l in lines:
            remaining.remove(l)
        found.append((mod, tier, lines))
    return found


def stat_value(text: str, trade_text: str) -> float | None:
    """The number the trade site filters on: the single value, or the average of a '# to #'."""
    numbers = [float(n) for n in NUMBER.findall(text)]
    holes = trade_text.count("#")
    if not numbers or not holes:
        return None
    value = (numbers[0] + numbers[1]) / 2 if holes >= 2 and len(numbers) >= 2 else numbers[0]
    return round(value, 1) if value % 1 else int(value)


def trade_filters(mod: dict, fraction: float, stats: dict[str, dict]) -> list[dict]:
    """One trade filter per stat the mod grants: id, the modeled roll and the tier's floor."""
    filters = []
    for trade_hash, lines in (mod.get("tradeHashes") or {}).items():
        stat_id = f"explicit.stat_{trade_hash}"
        stat = stats.get(stat_id)
        if stat is None:
            continue
        text = " ".join(lines)
        invert = (" reduced " in f" {text} " and "increased" in stat["text"]) or (" less " in f" {text} " and "more" in stat["text"])
        modeled, floor = stat_value(roll(text, fraction), stat["text"]), stat_value(roll(text, 0.0), stat["text"])
        filters.append({"id": stat_id, "text": stat["text"], "roll": modeled, "floor": floor, "invert": invert})
    return filters


# Unique versions -------------------------------------------------------------------------------

VALUE = re.compile(r"[+-]?(?:\(\s*-?\d+(?:\.\d+)?\s*-\s*-?\d+(?:\.\d+)?\s*\)|\d+(?:\.\d+)?)")
MARKUP = re.compile(r"\[(?:[^|\]]*\|)?([^\]]*)\]")  # the trade site's "[Resistances|Chaos Resistance]"
POB_TAG = re.compile(r"\{[^}]*\}")


def stat_key(text: str) -> str:
    """What a unique's line and its trade stat have in common: values become #, and signs, case
    and line breaks don't count ("+(2-3)% to Chaos Resistance" ~ "#% to Chaos Resistance")."""
    text = MARKUP.sub(r"\1", POB_TAG.sub("", text))
    return " ".join(VALUE.sub("#", text).replace("+#", "#").lower().split())


class StatIndex(dict):
    """(stat kind, stat_key of its text) -> the first trade stat id with it; `ids` gives them all.
    Several stats can share a text: "Grants Skill: Level # Lightning Bolt" is skill.lightning_bolt
    (Earthbound) and skill.unique_breach_lightning_bolt (Choir of the Storm), and a search by the
    wrong one finds none of the other's 2,627 listings (trade, 11 Nov 2026)."""

    def __init__(self) -> None:
        super().__init__()
        self.all: dict[tuple[str, str], list[str]] = {}

    def ids(self, key: tuple[str, str]) -> list[str]:
        return self.all.get(key, [])


def stat_index(stats: dict[str, dict]) -> StatIndex:
    """(stat kind, stat_key of its text) -> trade stat id. Stats with options (a notable, a
    keystone, a ring size) carry the option in the id: "enchant.stat_2954116742|34473" is
    "Allocates Spaghettification"."""
    index = StatIndex()
    for stat_id, stat in stats.items():
        key = (stat_id.split(".", 1)[0], stat_key(stat["text"]))
        index.setdefault(key, stat_id)
        index.all.setdefault(key, []).append(stat_id)
    return index


def granted_group(ids: list[str], minimum: int) -> dict:
    """The trade stat group for a granted skill at `minimum` or higher: its one stat, or any of the
    stats that share its text (each unique carries only one of them)."""
    filters = [{"id": stat_id, "value": {"min": minimum}} for stat_id in ids]
    return {"type": "and", "filters": filters} if len(ids) == 1 else {"type": "count", "value": {"min": 1}, "filters": filters}


def version_lines(raw: str, chosen) -> list[tuple[str, str]] | None:
    """(line, kind) for each line the chosen variants add to a unique; kind is the trade site's:
    "enchant" for {enchant} lines (Megalomaniac's notables are listed as enchantments), "implicit"
    or "explicit". None when the text doesn't have these variants."""
    variants = variants_of(raw)
    if variants is None or not chosen or any(name not in variants.names for name in chosen):
        return None
    picked = {variants.names.index(name) + 1 for name in chosen}
    found, implicits_left = [], 0
    for line in raw.split("\n"):
        if line.startswith("Implicits:"):
            implicits_left = int(line.split(":", 1)[1].strip() or 0)
            continue
        implicit = implicits_left > 0
        implicits_left -= 1 if implicit else 0
        match = TAG.search(line)
        if match and picked & {int(i) for i in match.group(1).split(",")}:
            text = line[:match.start()] + line[match.end():]
            kind = "enchant" if "{enchant}" in text else "implicit" if implicit else "explicit"
            found.append((POB_TAG.sub("", text).strip(), kind))
    return found


def version_filters(raw: str, chosen, index: dict[tuple[str, str], str]) -> list[dict]:
    """{text, id} for each line the chosen variants add: the trade stat to search it by, of the
    line's own kind, or None (the page says to check it by eye)."""
    return [{"text": text, "id": index.get((kind, stat_key(text)))} for text, kind in version_lines(raw, chosen) or []]


def granted_filters(level: int, skill: str, index: dict[tuple[str, str], str]) -> list[dict]:
    """The trade filter for a unique's granted skill at `level` or higher (granted_rolls.py): its
    "Grants Skill: Level # <skill>" stat with that minimum, or no id when the site has no such stat."""
    key = ("skill", stat_key(f"Grants Skill: Level # {skill}"))
    ids = index.ids(key) if isinstance(index, StatIndex) else [index[key]] if key in index else []
    return [{"text": granted_rolls.label(level, skill), "value": {"min": level}, "id": ids[0] if ids else None,
             **({"any_of": ids} if len(ids) > 1 else {})}]


def timeless_filter(gear: dict) -> dict | None:
    """The trade filter for a Timeless jewel's seed and conqueror; None: another item, or one with no seed chosen."""
    from builder.data.trade_links import OPTIONS, seed_filter

    seed, name = gear.get("seed"), next((v for v in gear.get("variants") or () if v in OPTIONS), None)
    return {"text": f"seed {seed}, {name}", **seed_filter(name, seed)} if seed and name else None


def version_entry(entry: dict, gear: dict, data: GameData, versions: dict | None, index: dict) -> None:
    """A unique whose variants the search chose: the lines to search it by, and the trade price of
    this exact version once a Trade click priced it (else the feed's, which is for any version)."""
    chosen = list(gear["variants"])
    entry["variant"] = ", ".join(chosen)
    entry["variants"] = chosen
    if granted := granted_rolls.parse_label(chosen):
        entry["version_lines"] = granted_filters(*granted, index)
    else:
        raw = next((u["raw"] for u in data.uniques if u["name"] == gear["name"] and version_lines(u["raw"], chosen)), None)
        entry["version_lines"] = version_filters(raw, chosen, index) if raw else []
        if asked := timeless_filter(gear):  # (SEEDS1 part D: this very seed, not any one of that conqueror's)
            entry.update(version_lines=[asked], seed=asked["value"]["min"])
    known = unique_versions.lookup(versions, gear["name"], chosen)
    feed = entry["feed_price"] = entry["price"]
    if entry.get("seed") is not None:
        entry["note"] = (f"Buy seed {entry['seed']} by {chosen[0]}, if you find it: another seed changes other passives. The price is "
                         "for any seed; what this one costs, or whether anybody sells it, isn't known")
        return
    if known is None:
        entry["note"] = ("buy this version: the price shown is poe.ninja's for the cheapest copy of any version, and "
                         "this one can cost far more; Trade prices this exact version")
        return
    entry["version_price"] = known
    day = time.strftime("%Y-%m-%d", time.localtime(known["priced_at"]))
    if known.get("price") is not None:
        entry["price"] = known["price"]
        exact = "this version" if known.get("complete", True) else "this version's searchable lines"
        entry["confidence"] = f"trade, {exact} ({known['listed']} listed, {day})"
        entry["note"] = (f"Priced from the trade site's listings of {exact} on {day} (median of the "
                         f"{min(5, known.get('asks') or 5)} cheapest asks)"
                         + (f"; poe.ninja's {feed:.3g} div is for any version." if feed is not None else "."))
        return
    entry["confidence"] = "low: this version isn't listed"
    partial = ""
    if known.get("partial_listed"):
        asking = (f", asking from {known['partial_cheapest']:.3g} div" if known.get("partial_cheapest") is not None else "")
        partial = f"; {known['partial_listed']} listed with {known['partial']}{asking}"
    entry["note"] = (f"No listing of this exact version on {day}{partial}. The price shown is poe.ninja's for any "
                     "version: this one may cost far more, or not be for sale.")


# Shopping list ---------------------------------------------------------------------------------

def granted_roll_note(raw: str, chosen=None, assumed: int | None = None) -> str | None:
    """Which level of a unique's 'Grants Skill: Level (a-b)' line the build assumes (models.granted_level_notes): the
    level the search bought (granted_rolls.py, priced from trade listings of it), else an endgame copy, assumed until
    priced (`assumed`, ItemOption.describe's granted_level), else (SSF) PoB's middle roll."""
    if granted := granted_rolls.parse_label(chosen):
        level, skill = granted
        return (f"Buy a copy granting {skill} at level {level} or higher: the build assumes {level}, priced from the "
                "trade site's listings of that level (the item's level sets it; level 20 is usually a corrupted copy).")
    if assumed:
        raw = granted_rolls.with_level(raw, assumed)
    matches = [m for m in models.GRANTED_RANGE.finditer(raw) if m.group(2) != m.group(3)]
    if not matches:
        return None
    parts = ", ".join(f"{skill} at level {level} of {low}-{high}"
                      for level, low, high, skill in map(models.granted_level, matches))
    if assumed:  # (COV75, the manager 09 Dec 00:16: the level-20 roll, granted_rolls.TOP_LEVEL)
        return (f"* The build assumes {parts}: the level-20 roll, the top every item-granted skill can reach; lower "
                "copies grant less (MEDIUM confidence; its levels aren't priced yet, the Price unique versions job "
                "prices them). The price shown is poe.ninja's for the cheapest copy of any level: look for a level-20 "
                "copy before you buy.")
    return (f"The build assumes {parts} (PoB's middle roll: the level of a copy you find isn't known). The item's "
            "level sets it, loosely: endgame copies (item level ~80) grant 18-19.")


def shopping_list(result: dict, data: GameData, prices: dict, stats: dict[str, dict] | None = None,
                  variants: Callable[[str], str | None] | None = None) -> dict:
    """`prices`: {"augments": {name: divine}, "gems": {name: divine}, "league", "rare_model", "exchange_from" (in words),
    "exchange_quiet" ({name: in words} for goods nobody traded lately),
    "unique_versions" (builder/data/unique_versions.py)}; `stats`: trade stat ids
    (TradeClient.stats) for the trade filters."""
    request = result.get("request") or {}
    budget = request.get("budget") or {}
    item_level, _, fraction = TIER_RULES[rare_rules_tier(budget)]  # (the search's own row: THE USER 22 Nov, no tier caps)
    model = rare_prices.RarePriceModel.from_payload(prices.get("rare_model"))
    model.materials = dict(prices.get("materials") or {})
    augments = prices.get("augments") or {}
    exchanged = prices.get("exchange_from") or "poe.ninja exchange"  # (PRICE1) where a rune's or a gem's price is from
    quiet = prices.get("exchange_quiet") or {}  # (PRICE1) the goods nobody traded lately say so in their own line
    # (UI5; THE USER 10 Dec: an 'owned' entry frees ONE copy) the user's own augments and gems (request.owned_*): the
    # search priced an owned augment at 0 for the owned copies only (RuneCatalog.price), the market price for the rest,
    # inside each item's price; the list nets each rune out at that per-copy price and shows the first copies as owned
    from builder.search import missing9  # (O10: what is dearer than the whole budget counts as owned too)
    from builder.search.context import NOBODY_OFFERS, unlisted

    dearer = {row["name"]: row for row in (result.get("beyond_budget") or {}).get("items") or []}
    owned_augments = missing9.owned_of(result, "augments")
    owned_gems = missing9.owned_of(result, "gems")
    searched = augments
    owned_left = Counter(owned_augments)
    emotions = prices.get("emotions") or {}
    recipes = {}
    if any(g.get("anoints") for g in (result.get("gear") or {}).values()):
        names = {n["id"]: n["name"] for n in data.tree["nodes"]}
        recipes = {names[i]: r for i, r in anoints.recipes(str(data.tree.get("treeVersion", ""))).items() if i in names}
    stats = stats or {}
    index = None  # trade stats by text, for uniques' chosen variants
    bases = {b["name"]: b for b in data.bases}
    bonded_unlocked = bonded.result_unlocks(result, data)
    items = []
    # (SQUIRE2) what your Squire wears is bought too: his items after yours, each under "Squire's <slot>"
    worn = [(slot, gear, False) for slot, gear in sorted((result.get("gear") or {}).items(), key=lambda kv: slot_key(kv[0]))]
    worn += [(slot, gear, True) for slot, gear in sorted((result.get("squire_gear") or {}).items(),
                                                         key=lambda kv: slot_key(kv[0]))]
    for slot, gear, his in worn:
        base = bases.get(gear["base"]) or {"type": gear["type"], "name": gear["base"]}
        runes = [{"name": name, "price": searched.get(name), "confidence": quiet.get(name, exchanged)}
                 for name in gear.get("runes") or []]
        if gear.get("masterwork_prices"):  # (SEARCHB23: the search priced these runes the Masterwork way: say how)
            for rune in runes:
                upgraded, steps = rares.upgrade_price(rune["name"], searched)
                if steps:
                    rune.update(price=upgraded, confidence=f"{exchanged} (Masterwork upgrade)",
                                route=rares.upgrade_note(rune["name"], steps))
        # (SEARCHC1) each augment's own lines and its Bonded lines, each marked active or "(inactive: no Bonded source)"
        # (bonded.py: the build's Wisdom of the Maji, a Fox Idol in the item); a filler the score didn't choose is the
        # player's to swap (Gear.socketed's quality-of-life fill)
        fillers = {f["name"]: f.get("why") or "" for f in gear.get("filler_runes") or []}
        for rune, effects in zip(runes, bonded.rune_effects([r["name"] for r in runes], bases.get(gear["base"]),
                                                            bonded_unlocked)):
            rune["lines"] = effects["lines"]
            rune["bonded"] = [{**b, "text": b["line"] + ("" if b["active"] else bonded.INACTIVE)} for b in effects["bonded"]]
            if rune["name"] in fillers:
                rune["choice"] = filler_note(fillers[rune["name"]])
        # Each anoint: its three Liquid Emotions (builder/search/anoints.py), bought on the currency exchange
        instilled = [{"name": name, "emotions": [anoints.EMOTIONS[e] for e in recipes.get(name, ())],
                      "price": anoints.cost(recipes[name], emotions) if name in recipes else None,
                      "confidence": f"{next((quiet[anoints.EMOTIONS[e]] for e in recipes.get(name, ()) if anoints.EMOTIONS[e] in quiet), exchanged)}"
                                    " (Liquid Emotions)"}
                     for name in gear.get("anoints") or []]
        for rune in runes:  # (UI5) one copy free per owned entry; a copy beyond them at its market price
            if rune["name"] in owned_augments:
                if owned_left[rune["name"]] > 0:
                    owned_left[rune["name"]] -= 1
                    rune.update(price=0.0, confidence="owned", owned=True, market_price=augments.get(rune["name"]))
                else:
                    rune.update(price=augments.get(rune["name"]), confidence=(
                        f"{quiet.get(rune['name'], exchanged)} (a copy beyond the {owned_augments[rune['name']]} you own)"))
        rune_cost = sum(r["price"] or 0.0 for r in runes) + sum(a["price"] or 0.0 for a in instilled)
        price = gear.get("price")
        if price is not None:
            price = max(price - rune_cost, rare_prices.MIN_PRICE if gear.get("rare") else 0.0)
        magic_jewel = gear["type"] == "Jewel" and not gear.get("rare") and bool(gear.get("affixes"))  # (JEWEL3: The Adorned's)
        kind = ("unique" if gear.get("unique") else "magic" if (gear["type"] in MAGIC_TYPES or magic_jewel) and gear.get("affixes")
                else "rare" if gear.get("rare") else "normal")
        entry = {"slot": f"Squire's {slot}" if his else slot, "kind": kind, "name": gear["name"], "base": gear["base"],
                 "type": gear["type"], "category": trade_category(base), "price": price, "confidence": gear.get("confidence"),
                 "runes": runes, "anoints": instilled, "affixes": []}
        if ward := (base.get("armour") or {}).get("Ward"):  # (WIN1) no affix makes up for it: a price check names the base
            entry["ward"] = ward
        if his:
            entry["wearer"] = "squire"
            if gear.get("copy_of_yours"):
                entry["note"] = "A second copy of your own weapon, for your Squire to hold"
        if gear.get("owned") or gear.get("confidence") == "owned":
            # (SEARCHB3, the user 22 Nov) the user's own item: nothing to buy, never counted in the budget; its market
            # price only for information (run.py), and the oils / runes the search adds to it are still bought
            market = gear.get("market_price")
            entry.update(kind="owned", owned=True, price=0.0, confidence="owned", market_price=market,
                         note=("Your Squire's" if his else "Yours") + ": owned, not counted in the budget" + (
                             f" (market price about {market} divine, for information)" if market is not None
                             else " (not priced)" if not gear.get("unique") else ""))
            if gear["name"] in dearer:  # (MISSING9 O10: the user may still have to buy it, so it says what that costs)
                price = dearer[gear["name"]]["price"]
                entry.update(on_top=price, note=f"Dearer than your whole budget, so it counts as already yours: about {price:g} "
                                                "divine on top if you still have to buy it")
            items.append(entry)
            continue
        if kind == "unique":
            entry["variant"] = variants(gear["name"]) if variants else None
            if gear.get("variants"):
                # The search chose these (builder/search/jewels.py); the feed's price is for any version
                index = index if index is not None else stat_index(stats)
                version_entry(entry, gear, data, prices.get("unique_versions"), index)
            if gear.get("version"):  # (SEARCH25) a Runeforged / Runemastered copy: which one, and how it was priced
                entry["version"] = gear["version"]
                how = f"Buy the {gear['version']} version on {gear['base']}: {gear.get('price_note') or ''}".rstrip(": ")
                entry["note"] = f"{entry['note']} {how}" if entry.get("note") else how
            raw = gear.get("raw") or next((u["raw"] for u in data.uniques if u["name"] == gear["name"]), "")
            if granted := granted_roll_note(raw, gear.get("variants"), gear.get("granted_level")):
                entry["note"] = f"{entry['note']} {granted}" if entry.get("note") else granted

        elif kind in ("rare", "magic"):
            if kind == "rare":
                entry["model_category"] = rare_prices.category(slot)
                if gear.get("price") is not None:
                    entry["confidence"] = model.confidence(slot, price)
            crafted_ids = {mod_id for ids in JEWEL_CRAFTS.values() for mod_id in ids} | set(MELANCHOLY_CRAFTS) | ANCIENT_CRAFTS
            effect = next(((m.group(1), m.group(2)) for line in gear["affixes"] if (m := EFFECT.search(line))), None)
            mods = []  # (affix entry, mod) for the crafting estimate
            # (WIN1) for the price check: what each line is worth to the build, or at least which only fill a free place
            worth = (result.get("line_worth") or {}).get(slot, {}) if not his else {}
            if gear.get("utility_affixes"):
                entry["utility"] = list(gear["utility_affixes"])
            for mod, tier, lines in identify(gear, data, fraction):
                affix = {"text": " / ".join(lines), "tier": tier, "searchable": False}
                if any(line in worth for line in lines):
                    affix["worth"] = round(sum(worth.get(line, 0.0) for line in lines), 6)
                if mod is not None:
                    mods.append((affix, mod))
                if mod is not None and mod["id"] in crafted_ids:
                    # A finished jewel's search asks for the effect line too
                    affix.update(mod=mod["id"], type=mod["type"], crafted=True, tier=None,
                                 trade=trade_filters(mod, fraction, stats))
                    affix["searchable"] = bool(affix["trade"])
                elif mod is not None:
                    affix.update(mod=mod["id"], type=mod["type"], level=mod.get("level", 0),
                                 range=" / ".join(mod_lines(mod)), trade=trade_filters(mod, fraction, stats))
                    affix["searchable"] = bool(affix["trade"])
                    if effect and mod["type"] == effect[1][:-2]:
                        affix["boosted"] = effect[0]  # values shown include it; the search uses the unboosted ones
                entry["affixes"].append(affix)
            if kind == "rare" and gear.get("price") is not None:  # (REL6, A67-337) a rare beyond the samples says so
                entry["confidence"] = model.confidence(slot, price, tiers=[a["tier"] for a in entry["affixes"]
                                                                           if a.get("tier")])
            if effect:
                kind_name = effect[1][:-2].lower()
                entry["note"] = (f"Crafted (0.5): craft \"+1 {effect[1][:-2]} Modifier allowed\", add a third {kind_name}, then "
                                 f"replace the +1 with \"{effect[0]}% increased Effect of {effect[1]}\". The values shown "
                                 f"include that boost.")
            clashes = conflicts([mod for _, mod in mods])
            if clashes:
                # Built before the rare builder respected these tags: no such item exists
                blocked, blocker = clashes[0]
                entry["impossible"] = (f"This combination can't exist: \"{mod_lines(blocker)[0]}\" stops "
                                       f"\"{mod_lines(blocked)[0]}\" from rolling on the same item. Rerun the "
                                       "optimizer; it now keeps such mods apart.")
            if gear["type"] == "Jewel" and kind == "rare" and gear.get("price") is not None:
                jewel_prices(entry, slot, mods, model, data, item_level, fraction, route=gear.get("craft_route"))
        else:
            entry["note"] = "a white base: any copy from drops or a vendor works" + (
                " (for your Squire)" if his else "")
        items.append(entry)
    gems, nobody = [], unlisted()
    copies = Counter(gem["name"] for group in result.get("groups") or [] for gem in group.get("gems") or []
                     if gem.get("support"))
    for group in result.get("groups") or []:
        for gem in group.get("gems") or []:
            price = (prices.get("gems") or {}).get(gem["name"])
            if gem.get("support") and price is not None and all(g["name"] != gem["name"] for g in gems):
                entry = {"slot": "Gem", "kind": "gem", "name": gem["name"], "price": price,
                         "confidence": quiet.get(gem["name"], exchanged), "runes": [], "affixes": []}
                if (site := next((n for n in prices["gems"] if not n.isascii() and liveness.plain(n) == gem["name"]), None)):
                    entry["listed_as"] = site  # (FIX1, U331: the game writes "Mórrigan's Insight", Path of Building doesn't)
                have = owned_gems[gem["name"]]
                if have:  # (UI5) one copy free per owned entry; the copies beyond them at the market price each
                    beyond = max(copies[gem["name"]] - have, 0)
                    entry.update(price=round(price * beyond, 4), market_price=price, owned=not beyond,
                                 confidence="owned" if not beyond else f"{quiet.get(gem['name'], exchanged)} ({beyond} beyond the {have} you own)")
                if gem["name"] in dearer:  # (MISSING9 O10)
                    entry["on_top"] = round(price * dearer[gem["name"]]["copies"], 4)
                gems.append(entry)
            elif gem.get("support") and price is None and gem["name"] in nobody and all(g["name"] != gem["name"] for g in gems):
                # (MISSING10) named by the request or worn by an imported build: the search itself offers none of these
                mine = owned_gems[gem["name"]] >= copies[gem["name"]]
                gems.append({"slot": "Gem", "kind": "gem", "name": gem["name"], "price": 0.0 if mine else None, "owned": mine, "runes": [],
                             "affixes": [], "confidence": "owned" if mine else NOBODY_OFFERS,
                             **({} if mine else {"note": f"{nobody[gem['name']]}: you may have no way to get one"})})
    total = sum((i["price"] or 0.0) + sum(r["price"] or 0.0 for r in i["runes"])
                + sum(a["price"] or 0.0 for a in i.get("anoints") or []) for i in items)
    total += sum(g["price"] or 0.0 for g in gems)
    return {"league": prices.get("league"), "items": items + gems, "total": round(total, 4),
            "budget": budget.get("divines"), "ssf": bool(budget.get("ssf")),
            **({"on_top": result["beyond_budget"]} if dearer else {}),  # (MISSING9 O10: beside the total, not in it)
            "rare_prices": model.describe()}


# Trade searches ---------------------------------------------------------------------------------

def _query(stats: list[dict] | None = None, status: str = LINK_STATUS, **fields) -> dict:
    query = {"status": {"option": status}, "stats": stats or [{"type": "and", "filters": []}], **fields}
    return {"query": query, "sort": {"price": "asc"}}


def _type_filters(category: str | None, rarity: str) -> dict:
    filters = {"rarity": {"option": rarity}}
    if category:
        filters["category"] = {"option": category}
    return {"type_filters": {"filters": filters}}


def rare_stats(affixes: list[dict], level: str, slack: int = 0) -> list[dict]:
    filters = []
    for affix in affixes:
        for f in affix.get("trade") or []:
            value = f[level]
            if value is None:
                filters.append({"id": f["id"]})
            else:
                filters.append({"id": f["id"], "value": {"max": -value} if f.get("invert") else {"min": value}})
    if slack and len(filters) > slack:
        return [{"type": "count", "value": {"min": len(filters) - slack}, "filters": filters}]
    return [{"type": "and", "filters": filters}]


# (JEWEL2 / COV54, POE2T8021) What a finished crafted jewel (4 mods + the effect line) asks on trade: 6 searched mod
# packages, 36 listings, 23 Nov 2026, Forbidden Rites; asking prices, not sales (COV54's jewel_samples.json)
CRAFTED_JEWEL_ASK = {"median": 375.0, "low": 160.0, "high": 800.0, "packages": 6, "date": "23 Nov 2026",
                     "kind": "asking prices, not sales; nearly every listing also had a Desecrated mod"}


def jewel_prices(entry: dict, slot: str, mods: list[tuple[dict, dict]], model, data: GameData, item_level: int,
                 fraction: float, route: list | tuple | None = None) -> None:
    """A rare jewel's two prices: the market model's, and crafting it from a bought jewel (base
    plus materials, as a range), and which one the budget uses."""
    if any(mod["id"] in MELANCHOLY_CRAFTS for _, mod in mods):
        # (JEWEL3) A Potent Liquid Melancholy jewel (jewels.exposure_rare): the search priced its own route (the jewel +
        # the emotion, about two tries); the 0.5 effect-craft estimate below doesn't apply to it, so its price stands
        entry["basis"] = "crafting"
        entry["confidence"] = "crafting estimate (LOW: about two tries of Potent Liquid Melancholy)"
        if route:
            entry["note"] = " ".join(route)
        return
    odds = mod_odds(data, entry["base"], "Jewel", item_level)
    affixes = [SimpleNamespace(type=mod["type"], crafted=bool(affix.get("crafted")),
                               lines=[roll(line, fraction) for line in mod_lines(mod)],
                               ranged=any(RANGE.search(line) for line in mod_lines(mod)),
                               odds=odds.get(mod["id"], (0.0, 0.0))[0], side_odds=odds.get(mod["id"], (0.0, 0.0))[1],
                               tier=affix.get("tier") or 1, top=False, index=i)
               for i, (affix, mod) in enumerate(mods)]
    searched = entry["price"]  # (JEWEL3) the search's own price, before the model's
    priced = model.jewel(slot, affixes, fraction)
    entry["market_estimate"] = priced["market"]
    entry["basis"] = priced["basis"]
    entry["price"] = priced["price"]
    if priced["basis"] == "crafting":
        entry["confidence"] = "crafting estimate (rough: chaos spam and 50/50s vary)"
    from builder.search.jewels import effect_craft_open
    if any(a.crafted for a in affixes) and not effect_craft_open():
        # (REL6, step 4) the 23 Nov ask was sampled on the 0.5 shape (4 mods + the effect line), a craft 1.0 closed
        # (1.0.0 lines 1521 / 1551; jewels.PLAIN_CONTEMPT_FRACTURED_10): a 1.0 crafted jewel (the "+1 modifier
        # allowed" or emotion shapes) has no sampled ask, so none is shown as if it were this shape's
        entry["note"] = (entry.get("note", "") + " " if entry.get("note") else "") + (
            "No finished-jewel ask has been sampled for this 1.0 crafted shape (the 23 Nov sample was of the 0.5 "
            "4-mod + effect jewel, which 1.0 removed); Trade shows today's asks.")
    elif any(a.crafted for a in affixes):  # (JEWEL2, the manager's 19:12 ruling: the market ask as a labelled row)
        # (JEWEL3; THE USER 24 Nov 00:45: the crafting cost is the budget price, the market ask shown beside it with a
        # trade link) the ask as its own field, so the craft block shows it in place of the market model's number (the
        # model has no term for this shape: ~0.7 div against asks of hundreds); the Trade button gives today's asks
        entry["market_ask"] = dict(CRAFTED_JEWEL_ASK)
        entry["note"] = (entry.get("note", "") + " " if entry.get("note") else "") + ("Bought finished, this crafted shape asks far more: a median 375 div (160-800) across 6 "
                                "searched mod packages on 23 Nov 2026 (asking prices, not sales; nearly every listing "
                                "also had a Desecrated mod). The budget uses " + ("the craft route" if priced["basis"] == "crafting" else "the market model (no material prices to cost the craft)") + "; Trade shows today's asks.")
    craft = priced["craft"]
    if craft:
        keep = [a for a in affixes if " / ".join(a.lines) in craft["base"]["mods"]]
        craft["base"]["affixes"] = [mods[a.index][0] for a in keep]
        entry["craft"] = craft
    if route and searched is not None:
        # (JEWEL3) the search priced this jewel by a route of its own on top (catalysts, Jewels.catalysed_jewel; a Preserved
        # Cranium's Desecration): its price stands, the route shown
        entry["price"] = searched
        entry["note"] = (entry.get("note", "") + " " if entry.get("note") else "") + " ".join(route)


def ladder(entry: dict, part: str = "item", status: str = LINK_STATUS) -> list[tuple[str, dict]]:
    """Searches to try in order, each (what it matches, trade query)."""
    if part == "base":  # the jewel to craft from: its two hardest mods, any roll within their tiers
        affixes = [a for a in entry["craft"]["base"]["affixes"] if a.get("searchable")]
        return [("a jewel to craft from", _query(rare_stats(affixes, "floor"), status, type=entry["base"],
                                                 filters=_type_filters(entry.get("category"), "nonunique")))]
    if part != "item":
        name = part.split(":", 1)[1]
        return [(f"{name}", _query(status=status, type=name))]
    kind, category = entry["kind"], entry.get("category")
    if kind == "unique":
        return unique_ladder(entry, status)
    if kind == "normal":
        return [("this base", _query(status=status, type=entry["base"], filters=_type_filters(None, "normal")))]
    if kind == "gem":
        return [("this gem", _query(status=status, type=entry.get("listed_as") or entry["name"]))]
    affixes = [a for a in entry.get("affixes") or [] if a.get("searchable")]
    keep_base = entry.get("model_category") in KEEP_BASE or category == "jewel" or kind == "magic"
    loose = {"type": entry["base"]} if keep_base else {}
    steps = [("exact base, modeled rolls",
              _query(rare_stats(affixes, "roll"), status, type=entry["base"], filters=_type_filters(category, "nonunique"))),
             ("same tiers, any roll" + ("" if keep_base else ", any base"),
              _query(rare_stats(affixes, "floor"), status, filters=_type_filters(category, "nonunique"), **loose))]
    if len(affixes) > 2:
        steps.append(("all but one affix, any roll in tier",
                      _query(rare_stats(affixes, "floor", slack=1), status, filters=_type_filters(category, "nonunique"),
                             **loose)))
    return steps


def unique_ladder(entry: dict, status: str = LINK_STATUS) -> list[tuple[str, dict]]:
    """A unique by name; with chosen variants, every line they add (any roll), then, for versions
    of several lines (Megalomaniac's three notables), all but one of them: shown, but never this
    version's price."""
    plain = {"name": entry["name"], "type": entry["base"], "filters": _type_filters(None, "unique")}
    lines = entry.get("version_lines") or []
    filters = [{"id": line["id"], **({"value": line["value"]} if line.get("value") else {})}
               for line in lines if line.get("id") and not line.get("any_of")]
    either = [granted_group(line["any_of"], line["value"]["min"]) for line in lines if line.get("any_of")]
    if either:  # a granted level whose text several stats share: any of them (no partial step)
        groups = ([{"type": "and", "filters": filters}] if filters else []) + either
        return [("this version", _query(groups, status, **plain))]
    if not filters:
        label = "this unique, any version (its chosen lines aren't searchable: check them by eye)" if lines else "this unique"
        return [(label, _query(status=status, **plain))]
    exact = "this version" if len(filters) == len(lines) else f"this version's {len(filters)} searchable lines of {len(lines)}"
    steps = [(exact, _query([{"type": "and", "filters": filters}], status, **plain))]
    if len(filters) > 1:
        steps.append((f"{len(filters) - 1} of its {len(filters)} chosen lines",
                      _query([{"type": "count", "value": {"min": len(filters) - 1}, "filters": filters}], status, **plain)))
    return steps


def trade_link(client: TradeClient, league: str, entry: dict, part: str = "item", max_wait: float = 20.0,
               rates: dict[str, float] | None = None) -> dict:
    """Run the searches for one shopping-list line until one finds listings; the trade-site URL, and
    (with currency rates) what the cheapest listings ask, from one fetch of the first ten. A unique
    with chosen variants also gets `version`: what this exact version costs (unique_versions). (FIX1, U323) Where the site only
    answers a browser: the first search ready to open (trade.ready_url), `total` None and `unasked` saying why."""
    try:
        return _asked_link(client, league, entry, part, max_wait, rates)
    except TradeStopped as stop:
        if stop.kind != "check":
            raise
    return ready_link(client, league, entry, part)


def ready_link(client: TradeClient, league: str, entry: dict, part: str = "item") -> dict:
    """The first search for one shopping-list line, ready to open: the trade site isn't asked."""
    if entry.get("kind") == "unique" and part == "item":
        entry = {**entry, "name": client.site_unique_name(entry["name"], offline=True)}
    label, query = ladder(entry, part)[0]
    return {"url": ready_url(league, query), "total": None, "matches": label, "tried": [], "cached": False,
            "unasked": "The trade site wants to see a browser first (Cloudflare's check), so the tool can't count the "
                       "listings: the search opens in yours instead"}


def _asked_link(client: TradeClient, league: str, entry: dict, part: str, max_wait: float,
                rates: dict[str, float] | None) -> dict:
    tried = []
    answer = None
    if entry.get("kind") == "unique" and part == "item":
        entry = {**entry, "name": client.site_unique_name(entry["name"])}
    for label, query in ladder(entry, part):
        answer = client.search(league, query, max_wait=max_wait)
        tried.append({"matches": label, "total": answer["total"], "url": answer["url"]})
        if answer["total"] > 0:
            break
    link = {"url": answer["url"], "total": answer["total"], "matches": tried[-1]["matches"], "tried": tried,
            "cached": answer.get("cached", False)}
    if rates and (asked := asking_prices(client, answer, rates, max_wait=max_wait)):
        link["asking"] = asked
    lines = entry.get("version_lines") or []
    # (a Timeless jewel's seed isn't one of the versions unique_versions keeps a price of)
    if part == "item" and entry.get("kind") == "unique" and any(line.get("id") for line in lines) and entry.get("seed") is None:
        link["version"] = version_priced(tried, link, all(line.get("id") for line in lines))
    return link


def version_priced(tried: list[dict], link: dict, complete: bool = True) -> dict:
    """What a Trade click found for a unique's chosen version, as unique_versions keeps it: a price
    only from listings of the exact version (the first search), with what looser searches found.
    `complete`: every line the version adds was searched."""
    exact = tried[0]
    priced = {"listed": exact["total"], "price": None, "url": exact["url"], "matches": exact["matches"],
              "complete": complete}
    if exact["total"] and link.get("asking"):
        priced.update(price=link["asking"]["typical"], cheapest=link["asking"]["cheapest"],
                      asks=link["asking"]["listings"])
    elif not exact["total"] and len(tried) > 1:
        priced.update(partial=tried[-1]["matches"], partial_listed=tried[-1]["total"], partial_url=tried[-1]["url"])
        if tried[-1]["total"] and link.get("asking"):
            priced.update(partial_cheapest=link["asking"]["cheapest"], partial_typical=link["asking"]["typical"])
    return priced


def asking_prices(client: TradeClient, answer: dict, rates: dict[str, float], **wait) -> dict | None:
    """What a search's ten cheapest listings ask (one fetch): {cheapest, typical (the median of the
    five cheapest), listings}, or None when none are listed or priced."""
    if not answer["total"] or not answer.get("result"):
        return None
    listings = client.fetch(answer["result"][:10], answer["id"], **wait)
    asked = sorted(x for x in (listing_divines(l, rates) for l in listings) if x)
    return {"cheapest": asked[0], "typical": statistics.median(asked[:5]), "listings": len(asked)} if asked else None


def listing_divines(listing: dict, rates: dict[str, float]) -> float | None:
    price = (listing.get("listing") or {}).get("price") or {}
    rate = rates.get(price.get("currency"))
    return float(price["amount"]) * rate if rate is not None and price.get("amount") else None
