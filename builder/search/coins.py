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
