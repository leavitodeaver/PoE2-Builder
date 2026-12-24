"""MISSING7 (24 Dec 2026): what INVENTORY1's list of the whole game showed the tool counts too high, or not at all.

Each section names its lines (their game stat ids, game 27643583), what was read before, the build-side sources that change
the number ("Caveats checked"), and how sure it is. Texts come from the build's own source lines; nothing here is a flat
rate: a mechanic the build doesn't feed counts 0, with a note that says so.
"""
from __future__ import annotations

import math
import re
from typing import Iterable

from builder.search.models import line, number, raw_mod

RECENTLY = 4.0  # s (KeywordPopups Recently: the past 4 seconds)

# ---------------------------------------------------------------------------------------------------------------------
# 1. "... if you've consumed a Power / Frenzy Charge Recently", and the Endurance lines "in the past 8 seconds" that had no
# window (an OVERCOUNT; POBA4 ranks 124, 286, 683, routed and never built). PoB reads "if you've consumed a <Kind> Charge
# Recently" as Multiplier:Removable<Kind>Charge, limit 1 (ModParser 1462): on while you only HOLD a charge you could spend.
# The lines (checked: every Stats id of game 27643583 with if_consumed_<kind>_charge, their users in Mods, PassiveSkills,
# SoulCoreStats and GrantedEffectStatSets as INVENTORY1's everything.tsv lists them; PoB's ModCache by text):
# - Frenzy: Evasion Rating (Idol of Kraityn, evasion_rating_+%_if_consumed_frenzy_charge_recently), amount of Life Leeched
#   (Grip of Kulemak, life_leech_amount_+%_...), Skill Speed and Magnitude of Shock (desecrated, "of Ulaman" / "Ulaman's"),
#   Damage (0.5's tree);
# - Power: maximum Energy Shield (Idol of Alira; the Lich's small passive), Cost Efficiency of Skills (Grip of Kulemak),
#   Critical Damage Bonus (a Vaal outcome, -60 to +60), Freeze Buildup (desecrated, "an Power Charge" in the game's words);
# - Endurance, "in the past 8 seconds": Fire Damage (three small passives, 18% each) and Flare's Damage as Extra Fire (15%),
#   which the ledger hands PoB in its "Recently" form (tree10-d-endurance-consumed-*): no window was read for them.
# Elsewhere, not read twice here: Endurance "Recently" (models.endurance_recent_model), the 8 s Armour / Critical Damage
# Bonus / Skill Speed lines (r10_tread_b.charge_8s_model), the 8 s Frenzy Damage and Poison Duration lines (models.
# frenzy_consumed_10_mods / frenzy_poison_duration_mods), Blood Rage's quality (r10_gemr1), Short Temper's Rage (conditions).
# Now: each counts for the share of the time a charge of its kind was consumed within its window, less what PoB's on / off
# already gives.
# Caveats checked: the consumption is the build's own (build.charge_flow: every consumer, charges kept but "consumed"
# included); a skill that spends every charge at once (build.consume_all: Falling Thunder, Slicing Winds, ...) is ONE event a
# press, however many it spends; no consumer or no source: 0, said. Gap left: a charge spent just before the fight starts
# isn't counted (it would cover the first 4 to 8 s: LOW, an undercount).
CHARGE_WINDOW_ENTRY = "model-missing7-charge-consumed-window"
_WINDOW_STATS = ("Evasion Rating", "maximum Energy Shield", "amount of Life Leeched", "Cost Efficiency of Skills",
                 "Critical Damage Bonus", "Skill Speed", "Magnitude of Shock", "Freeze Buildup", "Damage")
CHARGE_RECENT = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) (" + "|".join(_WINDOW_STATS) + r") if you've consumed "
                           r"an? (Power|Frenzy) Charge Recently$", re.I)
ENDURANCE_FIRE_8S = re.compile(r"^(?:(\d+(?:\.\d+)?)% (increased|reduced) Fire Damage|Gain (\d+(?:\.\d+)?)% of Damage as "
                               r"Extra Fire Damage) if you've consumed an Endurance Charge in the past 8 seconds$", re.I)
_STAT_WORDS = {s.lower(): s for s in _WINDOW_STATS}


def charge_window_lines(texts: Iterable[str]) -> list[tuple[str, float, str, str, float]]:
    """[(the line, its signed value, PoB's text for 1 of it, charge kind, window in s)] of the lines above."""
    found = []
    for t in texts or ():
        t = str(t).strip()
        if m := CHARGE_RECENT.match(t):
            value = float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
            found.append((t, value, f"1% increased {_STAT_WORDS[m.group(3).lower()]}", m.group(4).title(), RECENTLY))
        elif m := ENDURANCE_FIRE_8S.match(t):
            if m.group(3) is not None:
                found.append((t, float(m.group(3)), "Gain 1% of Damage as Extra Fire Damage", "Endurance", 8.0))
            else:
                value = float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                found.append((t, value, "1% increased Fire Damage", "Endurance", 8.0))
    return found


def consumed_share(consumed: float, wanted: float, consume_all: dict | None, window: float) -> tuple[float, str]:
    """(share of the time a charge was consumed in the past `window` s, how). `consumed`: charges consumed a second;
    `wanted`: charges every consumer asks a second (0: unknown); `consume_all`: {skill: (charges asked a second, presses a
    second, how)} of the skills that spend all their charges at once, each press one event. The uses are evenly spaced,
    each finding a charge with the share the supply allows (fight_ramp.window_share, as models.endurance_recent_model)."""
    from builder.search import fight_ramp

    consumed = max(0.0, number(consumed))
    if consumed <= 0:
        return 0.0, "nothing consumes it"
    all_in = consume_all or {}
    asked_all = sum(max(number(v[0]), 0.0) for v in all_in.values())
    asked = max(number(wanted), asked_all)
    if asked <= 0:
        return 1.0 - math.exp(-consumed * window), f"{consumed:.3f} consumed a second, random in time (MEDIUM-LOW)"
    found = min(1.0, consumed / max(asked, consumed))
    tries = [fight_ramp.Events(max(number(v[1]), 0.0), True, chance=found) for v in all_in.values()]
    tries.append(fight_ramp.Events(max(asked - asked_all, 0.0), True, chance=found))
    how = f"{consumed:.3f} consumed a second, {found:.0%} of the uses finding a charge, evenly spaced"
    if all_in:
        how += (f"; {', '.join(all_in)}: every charge at once, "
                f"{sum(number(v[1]) for v in all_in.values()):.3f} times a second")
    return fight_ramp.window_share(tries, window), how + " (MEDIUM)"


def consuming_uses(consumed: float, wanted: float, consume_all: dict | None) -> float:
    """Uses a second that consume a charge: a spend-all press is one use, however many charges it takes."""
    consumed, all_in = max(0.0, number(consumed)), consume_all or {}
    asked_all = sum(max(number(v[0]), 0.0) for v in all_in.values())
    if consumed <= 0 or asked_all <= 0:
        return consumed
    found = min(1.0, consumed / max(number(wanted), asked_all, consumed))
    return max(consumed - asked_all * found, 0.0) + sum(max(number(v[1]), 0.0) for v in all_in.values()) * found


def spend_of(build, kind: str) -> tuple[float, dict]:
    """(charges of `kind` every consumer asks a second, the spend-all skills' {name: (charges, presses, how)})."""
    asked = (getattr(build, "charge_wanted", None) or {}).get(kind) or {}
    return sum(number(u) for u in asked.values()), (getattr(build, "consume_all", None) or {}).get(kind) or {}


def charge_window_model(texts: Iterable[str], flows: dict, removable: dict, wanted: dict | None = None,
                        consume_all: dict | None = None,
                        forbidden: set[str] = frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of the lines above: each at its window's share, less what PoB's "holds a charge" already applies.
    `flows`: build.charge_flow; `removable`: {kind: PoB's Removable<Kind>Charges}; `wanted`: {kind: charges asked a
    second}; `consume_all`: build.consume_all."""
    if CHARGE_WINDOW_ENTRY in forbidden:
        return [], []
    mods, notes = [], []
    for text, value, pob_text, kind, window in charge_window_lines(texts):
        flow = (flows or {}).get(kind) or (0.0, "")
        share, how = consumed_share(number(flow[0]), number((wanted or {}).get(kind)), (consume_all or {}).get(kind), window)
        held = number((removable or {}).get(kind))
        on = 1.0 if math.floor(held + 1e-4) >= 1 else 0.0
        if abs(share - on) > 1e-6:
            mods.append(line(pob_text, value * (share - on)))
        source = flow[1] or f"no skill of the build consumes {kind} Charges (or none are made)"
        notes.append({
            "label": f"{text[:70]}*", "entry": CHARGE_WINDOW_ENTRY,
            "value": f"{share:.0%} of the fight (PoB: {on:.0%})",
            "basis": (f"a {kind} Charge consumed in the past {window:g} s {share:.0%} of the fight ({how}; {source}); PoB "
                      f"turns the line on while you only hold a charge ({held:.2f} held: {'on' if on else 'off'}), corrected "
                      f"by {value * (share - on):+.1f}%"),
            "confidence": "MEDIUM (the charge model's rate and the uses' even spacing)",
            "play": (f"Consume a {kind} Charge at least every {window:g} s: without it 0, with it the whole {abs(value):g}%"
                     if share > 0 else f"Nothing in the build consumes {kind} Charges: this line is off")})
    return mods, notes


# ---------------------------------------------------------------------------------------------------------------------
# 2. "Cannot Block" (stat cannot_block; Saffell's Frame, a shield that also grants Raise Shield) and the Blocks made with the
# shield raised (POBA4 rank 536, an OVERCOUNT: PoB zeroes its own Block chance, but our raised-shield readers still Blocked
# every Blockable hit). Does it stop them? Yes, MEDIUM: Active Block IS Blocking (KeywordPopups Active Block: "you will
# Block all incoming Blockable hits"), and the community wiki's page on the unique says a player can't Block "even while
# using the Raise Shield skill granted by the shield" (as a web search quotes it; the page itself not read; archive R104-38
# LOW-MEDIUM the same way). So under the line: no charge from Magma Barrier, no Cast on Block Energy, no Dazing Blocks, no
# "Blocked with a Blocking Skill Recently", no Guard of The Celestial Brace, no Shield Bash after a Block, and also no Heavy
# Stun buildup from Blocked hits (a gain). Lines that ask only that the shield is RAISED (Bastion of Light, Window to
# Paradise, the lightning of COV77's line) stay.
# Caveats checked: cannot_block in game 27643583's Mods: UniqueCannotBlock1 (Saffell's Frame), CannotBlockAttacks (an old
# unique row PoB's list doesn't use) and a monster row (checked: everything.tsv, all 3 rows). Passive Block is PoB's (0
# already, CalcDefence 1072).
_CANNOT_BLOCK = re.compile(r"^Cannot Block$", re.I)
CANNOT_BLOCK_HOW = "your gear says you Cannot Block, raised shield included (MEDIUM), so no Blocked hit"


def cannot_block(texts: Iterable[str]) -> bool:
    return any(_CANNOT_BLOCK.match(str(t).strip()) for t in texts or ())


def raised_block_share(main, presses: dict | None, texts: Iterable[str] = ()) -> float:
    """The share of the fight your shield is raised AND Blocks: 1 for a main skill that holds it raised (recovery.
    ACTIVE_BLOCK_CHANNELS), else Raise Shield's taps a second x their length, else 0; 0 under "Cannot Block".
    `main`: the main skill or its name; `presses`: models.ITEM_PRESSES as the build carries it."""
    from builder.search import models, recovery

    if cannot_block(texts):
        return 0.0
    if getattr(main, "name", main) in recovery.ACTIVE_BLOCK_CHANNELS:
        return 1.0
    tap = (presses or {}).get(models.RAISE_SHIELD)
    return min(1.0, number(tap[0]) * recovery.RAISED_TAP_SECONDS) if tap else 0.0
