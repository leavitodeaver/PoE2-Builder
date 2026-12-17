"""(ITEMS24, 17 Dec 2026) Prospero's Coins: the Assassin's Prospero's Blade ("Unlocks: Soul Contracts / Unique Bosses drop
Prospero's Coins when slain / You can equip up to 2 Prospero's Coins"; the 1.0 tree, PoB tree 1_0) lets the character
equip coins whose modifiers apply to the character.

What a coin is (game-27434897, 1.0.0c; checked 17 Dec):
- BaseItemTypes Metadata/Items/AssassinCoins/AssassinCoin1 and AssassinCoin2, both "Prospero's Coin", ItemClass
  "AssassinCoin" (AlwaysAllocate, CanBeCorrupted), IsCorrupted: a coin drops corrupted, so no currency changes it (the two
  rows differ only in their art: ItemVisualIdentity; poe2db's Prosperos_Coin page lists the same).
- Its modifiers: Mods Domain 40, 353 rows: 142 prefixes and 211 suffixes, every one Level 1; 321 roll (SpawnWeight
  "default" 1), 32 suffixes have weight 0 (most only 'dummy_stat_display_nothing') and can't roll (builder/data/
  prospero_coins_10.json, "unrollable"). A suffix is named after a passive and carries its effect ("of Gathering Winds":
  "Gain 1 Tailwind when you enter Stealth").
- Rarity: poe2db's page gives Mods.enable_rarity "magic", so a coin carries at most one prefix and one suffix (MEDIUM: no
  game table here names the rarity; RE-CHECK at 1.0 with a real coin).
- Slots: PoB 1.0 overlay Data/Misc.lua BaseAssassinCoinSlots 2, MaxAssassinCoinSlots 4; the stat
  can_equip_ascendancy_assassin_coins_+ exists, but no Mods row, passive or table field carries it (checked: Mods
  Stat1-8, every game-27434897 table field holding its index; UNVERIFIED by a second source), so 2 slots are offered.
- Obtained: dropped by Unique Bosses for a character with Prospero's Blade (the node's text; poe2db: coins "can only be
  obtained or Equipped if you have the Prospero's Blade node allocated"): league-obtainable. The trade site lists the
  base (api/trade2/data/items "accessory": "Prospero's Coin", fetched 17 Dec); poe.ninja carries no coin price.

How it's offered: each coin carries ONE wanted modifier (a prefix or a suffix): a coin with a chosen prefix AND a chosen
suffix is 1 in ~25,000 drops, so the second affix is not counted (an UNDERCOUNT at worst, said in the note). The two
coins carry different modifier groups (whether two of one stack is UNVERIFIED: the lower reading, RE-CHECK). Lines are
rolled at the search's roll fraction and applied as the build's custom modifier lines (PoB's Configuration custom mods:
the bridge's sourceLines gives them as "config:custom", so the models reading lines by their words see them). Price:
unknown (no price feed): like the Bloodforged suffixes, offered only where price doesn't decide, labelled.
POE2_SEARCH_COINS=0 switches the offer off.
"""
from __future__ import annotations

import json
import math
import os
from functools import lru_cache
from pathlib import Path
from typing import Callable

from builder import rules10
from builder.search.rares import roll

DATA = Path(__file__).resolve().parent.parent / "data" / "prospero_coins_10.json"
NODE = "Prospero's Blade"
SLOTS = 2  # (Misc.lua BaseAssassinCoinSlots; the module docstring)
PRICE_NOTE = ("price unknown: the trade site lists Prospero's Coins, no price feed carries them; a coin drops from "
              "Unique Bosses for a character with Prospero's Blade")


def enabled(allocated: set[str] | frozenset[str]) -> bool:
    """True under the 1.0 rules when Prospero's Blade is allocated (and POE2_SEARCH_COINS isn't 0)."""
    return rules10.on() and NODE in allocated and os.environ.get("POE2_SEARCH_COINS", "1") == "1"


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def pool() -> list[dict]:
    """Every rollable coin modifier: {"id", "kind" Prefix / Suffix, "name", "group", "lines"} (lines with ranges)."""
    return list(_data()["mods"])


def counts() -> dict[str, int]:
    """Rollable modifiers per kind ({"Prefix": 142, "Suffix": 179})."""
    out: dict[str, int] = {}
    for m in pool():
        out[m["kind"]] = out.get(m["kind"], 0) + 1
    return out


def rolled(mod: dict, fraction: float) -> list[str]:
    return [roll(line, fraction) for line in mod["lines"]]


def note(mod: dict) -> str:
    """The offer's label for one coin."""
    n = counts()[mod["kind"]]
    named = f" (\"{mod['name']}\")" if mod.get("name") else ""
    return (f"Prospero's Coin with the {mod['kind'].lower()} {mod['id']}{named}: 1 in {n} {mod['kind'].lower()}es a "
            f"coin can carry (weights all 1); its other affix not counted; {PRICE_NOTE}")


def choose(score: Callable[[list[str]], float], fraction: float = 0.5, slots: int = SLOTS,
           candidates: list[dict] | None = None) -> list[dict]:
    """The coins to wear: greedily, each coin the modifier that raises score(lines) most over the coins already chosen
    (score: the build's objective with those lines applied; it gets [] for the baseline). A modifier that raises
    nothing isn't worn. Each chosen: {"mod", "lines", "gain", "note"}."""
    candidates = pool() if candidates is None else candidates
    chosen: list[dict] = []
    worn: list[str] = []
    base = score([])
    for _ in range(slots):
        groups = {c["mod"]["group"] for c in chosen}
        best = None
        for mod in candidates:
            if mod["group"] in groups:
                continue
            lines = rolled(mod, fraction)
            value = score(worn + lines)
            if value > base + 1e-9 and (best is None or value > best[0]):
                best = (value, mod, lines)
        if best is None:
            break
        value, mod, lines = best
        chosen.append({"mod": mod, "lines": lines, "gain": value - base, "note": note(mod)})
        worn += lines
        base = value
    return chosen


def custom_text(chosen: list[dict]) -> str:
    """The chosen coins' lines as PoB custom modifier text (Configuration customMods)."""
    return "\n".join(line for c in chosen for line in c["lines"])


SCREEN_KEEP = 12  # (candidates kept after the first full screen; later rounds choose among them)


def allocated_names(build) -> set[str]:
    """The allocated passives' names: PoB's tree WITH its ascendancy nodes, and the virtual Assassin's nodes
    (preview/shadow.py: the 1.0 Shadow's ascendancies are VIRTUAL on the 0.5 tree, their nodes allocated by the tool).
    (ITEMS25) Read from the facts' passives (every allocated node, bridge.facts): the bridge's allocatedNodes leaves
    ascendancy nodes out on purpose (the tree search's removable list, bridge.lua allocatedNodes), so on the 1.0 tree a
    held Prospero's Blade read as missing and no search ever wore coins (POE2T31655-31657; POE2T31659: the delivered
    build held it all along)."""
    from builder.preview import shadow

    names = {str(p.get("name")) for p in build.call("facts", fields=[]).get("passives") or [] if p.get("name")}
    return names | set(shadow.nodes_of(build, "Assassin") or ())


def coin_round(gear, deadline: float) -> bool:
    """(ITEMS24; the manager 17 Dec 07:57) The Gear tail's coin step: with Prospero's Blade allocated (enabled), choose
    the coins (choose: each candidate scored by the committed objective with its lines as PoB custom modifier lines) and
    wear them (Build.set_coins); without it, coins come off. Offered only where price doesn't decide (no budget cap:
    the coins' price is unknown, as the Bloodforged suffixes'), and not on a build carrying custom lines of its own.
    The first call screens every rollable modifier PoB reads whole or a model may read (all of them); later calls
    choose among the SCREEN_KEEP best of that screen. Returns True when the coins changed."""
    from builder import clock

    build = gear.build
    if not hasattr(build, "coins") or clock.now() > deadline:
        return False
    on = enabled(allocated_names(build)) and math.isinf(gear.ctx.budget)
    own = build.call("getConfig")["input"].get("customMods")
    if own and not build.coins:  # (a pasted build's own custom lines: left alone)
        on = False
    if not on:
        if build.coins:
            build.set_coins([])
            return True
        return False
    before = [c["mod"]["id"] for c in build.coins]
    fraction = getattr(getattr(gear, "pools", None), "roll", 0.5)
    shortlist = getattr(gear, "_coin_shortlist", None)
    if not shortlist:
        base = build.set_coins([])
        gains = []
        for mod in pool():
            if clock.now() > deadline:
                break
            gains.append((build.set_coins([{"mod": mod, "lines": rolled(mod, fraction)}]) - base, mod["id"]))
        gains.sort(reverse=True)
        shortlist = [i for g, i in gains[:SCREEN_KEEP] if g > 1e-9]
        gear._coin_shortlist = shortlist
    by_id = {m["id"]: m for m in pool()}
    candidates = [by_id[i] for i in shortlist if i in by_id]
    chosen = choose(lambda lines: build.set_coins([{"mod": {"id": "?"}, "lines": lines}] if lines else []),
                    fraction, candidates=candidates)
    build.set_coins(chosen)
    return [c["mod"]["id"] for c in chosen] != before


def guide_rows(build) -> list[dict]:
    """(ITEMS24) One results / play-guide row per coin worn."""
    return [{"label": f"Prospero's Coin {i}: {' / '.join(c['lines'])}", "value": f"+{c.get('gain', 0):.4g} objective",
             "confidence": "MEDIUM", "basis": c["note"]} for i, c in enumerate(getattr(build, "coins", None) or [], 1)]
