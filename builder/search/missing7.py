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


# (TRAIN193A, real PoB, an OVERCOUNT) build.consume_all gives a spend-all skill's charges SPENT a second, already held to what the
# build makes, beside its presses a second. A press that finds no charge spends nothing, so its spending moments can't pass the
# charges it spends: with a Frenzy Charge every 12 s, Eviscerate's 2.57 presses a second all counted, and "Recently" read 100%
# of the time. Eviscerate's own model plays it at full charges (r10_gemr1.eviscerate_for: "waiting for the maximum"), so its uses
# are that model's (build.spend_all_uses), one per full set.
def spend_all(build) -> dict:
    """build.consume_all, each skill's presses a second replaced by its real uses where its own model knows them."""
    uses = getattr(build, "spend_all_uses", None) or {}
    return {kind: {name: ((v[0], min(number(v[1]), uses[name]), *v[2:]) if name in uses else v) for name, v in rows.items()}
            for kind, rows in (getattr(build, "consume_all", None) or {}).items()}


def real_uses(build, main, speed: float) -> float:
    """The main skill's uses a second: its own model's where it waits for its charges (Eviscerate), else `speed`."""
    known = (getattr(build, "spend_all_uses", None) or {}).get(getattr(main, "name", None))
    return min(speed, known) if known else speed


def spend_moments(entry) -> float:
    """Moments a second a spend-all skill spends charges, from its (charges spent a second, presses a second, how)."""
    return min(max(number(entry[0]), 0.0), max(number(entry[1]), 0.0))


def consumed_share(consumed: float, wanted: float, consume_all: dict | None, window: float) -> tuple[float, str]:
    """(share of the time a charge was consumed in the past `window` s, how). `consumed`: charges consumed a second;
    `wanted`: charges every consumer asks a second (0: unknown); `consume_all`: {skill: (charges spent a second, presses a
    second, how)} of the skills that spend all their charges at once, each spending press one event. The uses are evenly spaced,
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
    tries = [fight_ramp.Events(spend_moments(v), True, chance=found) for v in all_in.values()]
    tries.append(fight_ramp.Events(max(asked - asked_all, 0.0), True, chance=found))
    how = f"{consumed:.3f} consumed a second, {found:.0%} of the uses finding a charge, evenly spaced"
    if all_in:
        how += (f"; {', '.join(all_in)}: every charge at once, "
                f"{sum(spend_moments(v) for v in all_in.values()):.3f} times a second")
    return fight_ramp.window_share(tries, window), how + " (MEDIUM)"


def consuming_uses(consumed: float, wanted: float, consume_all: dict | None) -> float:
    """Uses a second that consume a charge: a spend-all press is one use, however many charges it takes."""
    consumed, all_in = max(0.0, number(consumed)), consume_all or {}
    asked_all = sum(max(number(v[0]), 0.0) for v in all_in.values())
    if consumed <= 0 or asked_all <= 0:
        return consumed
    found = min(1.0, consumed / max(number(wanted), asked_all, consumed))
    return max(consumed - asked_all * found, 0.0) + sum(spend_moments(v) for v in all_in.values()) * found


def spend_of(build, kind: str) -> tuple[float, dict]:
    """(charges of `kind` every consumer asks a second, the spend-all skills' {name: (charges, presses, how)})."""
    asked = (getattr(build, "charge_wanted", None) or {}).get(kind) or {}
    return sum(number(u) for u in asked.values()), spend_all(build).get(kind) or {}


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


# ---------------------------------------------------------------------------------------------------------------------
# 3. "Other Modifiers to Movement Speed except for Sprinting do not apply" (an OVERCOUNT: PoB reads neither the line nor
# Queen of the Forest's own bonus, so every boots prefix, Quicksilver-like buff and tree line still counted). Two carriers
# (checked: every Stats id of game 27643583 holding movement_speed_is_only, their Mods in everything.tsv):
# - Queen of the Forest (movement_speed_is_only_base_+1%_per_x_evasion_rating): "Increases Movement Speed by 25%, plus 1%
#   per 600 Evasion Rating, up to a maximum of 75%" (500 / 800 on old copies);
# - Amanamu's Gaze in boots (abyss_socketable_movement_speed_is_only_base_+%_per_15_spirit_up_to_+40%): "1% increased
#   Movement Speed per 15 Spirit, up to a maximum of 40%" (PoB reads this half, on top of everything else).
# Now PoB's whole Movement Speed is that number (its OVERRIDE, CalcDefence 1926), from the build's own Evasion Rating or
# Spirit. Everything that walks (dodges, repositioning, the walk-while-attacking skills) reads PoB's Movement Speed.
# Caveats checked: Action Speed (Chill, Slows' action part, Tailwind's action speed) still multiplies it (PoB's Effective
# MovementSpeedMod: not a Movement Speed modifier); a skill's own slower walk while used is its own multiplier and stays;
# Sprinting isn't part of a boss fight's numbers. Body armour's own Movement Speed penalty is taken as one of the "other
# modifiers" (UNVERIFIED: a few percent). Both worn: the higher (UNVERIFIED). Whether Jiquani's Thesis still turns the
# others into Recharge: left as it is (UNVERIFIED, items-jiquanis-thesis-movement-to-es-recharge says so).
MOVE_ONLY_ENTRY = "model-missing7-movement-speed-only"
_MOVE_OTHERS_OFF = re.compile(r"^Other Modifiers to Movement Speed except for Sprinting do not apply$", re.I)
_MOVE_EVASION = re.compile(r"^Increases Movement Speed by (\d+(?:\.\d+)?)%, plus (\d+(?:\.\d+)?)% per (\d+) Evasion Rating, "
                           r"up to a maximum of (\d+(?:\.\d+)?)%$", re.I)
_MOVE_SPIRIT = re.compile(r"^(\d+(?:\.\d+)?)% increased Movement Speed per (\d+) Spirit, up to a maximum of (\d+(?:\.\d+)?)%$",
                          re.I)


def moves_only(texts: Iterable[str]) -> bool:
    return any(_MOVE_OTHERS_OFF.match(str(t).strip()) for t in texts or ())


def movement_only_model(texts: Iterable[str], stats: dict,
                        forbidden: set[str] = frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of the lines above; `stats`: PoB's Evasion, Spirit, MovementSpeedMod."""
    texts = [str(t).strip() for t in texts or ()]
    if MOVE_ONLY_ENTRY in forbidden or not moves_only(texts):
        return [], []
    found = []
    for t in texts:
        if m := _MOVE_EVASION.match(t):
            base, per, div, most = (float(x) for x in m.groups())
            value = min(most, base + per * math.floor(max(number(stats.get("Evasion")), 0.0) / div))
            found.append((value, f"{base:g}% + {per:g}% per {div:g} of your {number(stats.get('Evasion')):,.0f} Evasion "
                                 f"Rating, at most {most:g}%"))
        elif m := _MOVE_SPIRIT.match(t):
            per, div, most = (float(x) for x in m.groups())
            value = min(most, per * math.floor(max(number(stats.get("Spirit")), 0.0) / div))
            found.append((value, f"{per:g}% per {div:g} of your {number(stats.get('Spirit')):,.0f} Spirit, at most {most:g}%"))
    if not found:  # (the line without a bonus we can read: leave PoB's number and say so)
        return [], [{"label": "Movement Speed: other modifiers do not apply*", "entry": MOVE_ONLY_ENTRY, "value": "not read",
                     "basis": "the item says other Movement Speed modifiers don't apply, but its own bonus wasn't recognised: "
                              "PoB's Movement Speed stands (too high)", "confidence": "LOW", "play": ""}]
    value, how = max(found)
    was = number(stats.get("MovementSpeedMod"))
    return [raw_mod("MovementSpeed", "OVERRIDE", 1 + value / 100, tag="MovementSpeedOnly")], [{
        "label": "Movement Speed: other modifiers do not apply*", "entry": MOVE_ONLY_ENTRY, "value": f"+{value:g}%",
        "basis": (f"your item sets it alone: {how} = +{value:g}%; every other Movement Speed modifier (boots, tree, buffs) "
                  f"does nothing" + (f" (PoB alone counted x{was:.2f})" if was > 0 and abs(was - 1 - value / 100) > 5e-4 else "")
                  + ("; two such items: the higher taken (UNVERIFIED)" if len(found) > 1 else "")),
        "confidence": "HIGH (the item's own words); armour's own penalty counted as one of the others (UNVERIFIED)",
        "play": "Boots without Movement Speed lose nothing on this build"}]


# ---------------------------------------------------------------------------------------------------------------------
# 4. "N% increased Stun Duration" on a WEAPON (local_base_stun_duration_+%: the "of Impact" ... "of the Concussion" suffixes
# and Nazir's Judgement; an OVERCOUNT: bosses.stun_duration_scale took it for every skill of the build, a Spell too). A
# local weapon modifier belongs to the weapon, so to the Attacks made with it (as every "local_" stat of the game: PoB reads
# local damage and Critical Hit chance the same way). The global line says who it is on: "... Stun Duration on Enemies"
# (base_stun_duration_+%: tree, jewels; "on Targets" in 1.0), and always counts.
# (checked: every Stats id of game 27643583 with stun_duration: the two above, chance_to_double_stun_duration_%, whose
# mace implicit is written without "local", and stun_duration_on_self_+%, a harm on YOU.)
# Which hand's weapon, for a dual wielder: not split (LOW: both hands' lines count for both hands' hits, as before).
_WEAPON_STUN_DURATION = re.compile(r"^\d+(?:\.\d+)?% (?:increased|reduced) Stun Duration$", re.I)


def strikes_with_weapon(stats: dict) -> bool | None:
    """Whether the skill these stats belong to hits with the weapon: from its types ("_main_types"), else from PoB's
    fields (a weapon's hits are in the MainHand. / OffHand. ones; a Spell's in the plain ones); None: can't tell."""
    types = (stats or {}).get("_main_types")
    if types:
        return "Attack" in types and "NonWeaponAttack" not in types
    kinds = ("Physical", "Fire", "Cold", "Lightning", "Chaos")
    if any(number(stats.get(f"{hand}.{t}CritAverage")) > 0 for hand in ("MainHand", "OffHand") for t in kinds):
        return True
    return False if any(number(stats.get(f"{t}CritAverage")) > 0 for t in kinds) else None


def weapon_stun_line_off(text: str, stats: dict) -> bool:
    """Whether `text` is a weapon's own Stun Duration line and the stunning skill doesn't strike with the weapon."""
    return bool(_WEAPON_STUN_DURATION.match(str(text).strip())) and strikes_with_weapon(stats or {}) is False


# ---------------------------------------------------------------------------------------------------------------------
# 5. Two penalties PoB leaves switched off because their condition is a box it can't fill (an OVERCOUNT of the defences):
# - "N% more damage taken while Cursed" (hand_wraps_damage_taken_+%_final_while_cursed, a hand wrap's downside, 15-20%), and
#   its neighbours "N% increased / reduced Movement Speed while Cursed" (movement_velocity_+%_while_cursed). PoB sets YOUR
#   Cursed for curses reflected onto you (CalcPerform 2980: then these lines are whole, PoB's); it doesn't know the curses
#   Soul Mantle puts on you when totems die (recovery.soul_mantle, read by hand). So: the share of the fight ANY of them is
#   on you, 1 - e^(-totem deaths a second x the curses' seconds).
# - "N% increased Damage taken if you've taken a Savage Hit Recently" (damage_taken_+%_if_you_have_taken_a_savage_hit_recently):
#   a Savage Hit removes 15% or more of maximum Life (KeywordPopups SavageHit). The share of the fight one landed in the past
#   4 s: 1 - (1 - p)^(4 / the boss's cadence), p the boss's landed hits of the damage types whose hit, after the build's own
#   mitigation, is that large (the same reading Carved Mischief's Guard uses: savage_hit_chance).
# Headline: at the share. Floors: a harm counts whole while it's up 7% to 99.5% of the fight (the manager's ruling (i), the
# switch Soul Mantle's curses and the boss's Shock use: PART_TIME_HARMS). No totem deaths / no hit that large: 0, said.
# Caveats checked: curse immunity and "Duration of Curses on you" (read); curses a boss or a map modifier puts on you: not
# modelled anywhere here (an undercount of the penalty, LOW; UNVERIFIED which preset bosses curse).
SELF_CURSED_ENTRY = "model-missing7-while-cursed"
SAVAGE_TAKEN_ENTRY = "model-missing7-savage-hit-recently-taken"
CURSED_FLOOR_KEY = "WhileCursedLinesInFullForTheFloors"
SAVAGE_FLOOR_KEY = "SavageHitRecentlyInFullForTheFloors"
PART_TIME_HARMS = (CURSED_FLOOR_KEY, SAVAGE_FLOOR_KEY)
_CURSED_TAKEN = re.compile(r"^(\d+(?:\.\d+)?)% (more|less|increased|reduced) damage taken while Cursed$", re.I)
_CURSED_MOVE = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Movement Speed while Cursed$", re.I)
_SAVAGE_TAKEN = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Damage taken if you've taken a Savage Hit Recently$", re.I)


def _part_time(share: float) -> bool:
    return 0.07 <= share < 0.995


def self_cursed_share(texts: Iterable[str], deaths: float) -> tuple[float, str]:
    """(the share of the fight any of the build's random curses is on you, how): Soul Mantle's, from the totems that die a second,
    and (TRAIN193A, the join with ITEMS30: an OVERCOUNT) Dreamer's Benediction's, one a skill use. `deaths`: the curses that
    land on you a second, whichever brings them (assumptions.random_curse_landings)."""
    from builder.search import recovery

    lines = [str(t).strip() for t in texts or ()]
    if any(recovery.CURSE_IMMUNE.match(t) for t in lines):
        return 0.0, "you're immune to Curses"
    item = recovery.random_curses(lines)
    if not item or number(deaths) <= 0:
        return 0.0, "nothing in the build Curses you"
    longer = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                 for t in lines if (m := recovery.CURSE_DURATION_ON_YOU.match(t)))
    seconds = recovery.SOUL_CURSE_SECONDS * max(1 + longer / 100, 0.0)
    share = 1 - math.exp(-number(deaths) * seconds)
    if item != "Soul Mantle":
        return share, f"{item}: {number(deaths):.3f} curses land on you a second, {seconds:g} s each"
    return share, f"Soul Mantle: a curse on you at each of {number(deaths):.3f} totem deaths a second, {seconds:g} s each"


def while_cursed_model(texts: Iterable[str], deaths: float, reflected: bool, full: bool = False,
                       forbidden: set[str] = frozenset()) -> tuple[list[dict], float, list[dict]]:
    """(mods, the part-time share for the floors' switch, notes) of the "while Cursed" lines above. `reflected`: the
    build's own curses are reflected onto you, so PoB has the condition on already. `full`: the floors' recalculation."""
    found = []
    for t in (str(t).strip() for t in texts or ()):
        if m := _CURSED_TAKEN.match(t):
            word = m.group(2).lower()
            value = float(m.group(1)) * (1 if word in ("more", "increased") else -1)
            found.append((t, value, "DamageTaken", "MORE" if word in ("more", "less") else "INC"))
        elif m := _CURSED_MOVE.match(t):
            found.append((t, float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1), "MovementSpeed", "INC"))
    if not found or reflected or SELF_CURSED_ENTRY in forbidden:
        return [], 0.0, []
    share, how = self_cursed_share(texts, deaths)
    whole = _part_time(share)
    mods, notes = [], []
    for t, value, name, kind in found:
        harm = value > 0 if name == "DamageTaken" else value < 0
        at = 1.0 if full and whole and harm else 0.0 if full and whole else share
        if at > 0:
            mods.append(raw_mod(name, kind, value * at, tag="WhileCursed"))
        notes.append({
            "label": f"{t[:70]}*", "entry": SELF_CURSED_ENTRY, "value": f"{share:.0%} of the fight",
            "basis": f"{how}: Cursed {share:.0%} of the fight" + ("; the defence floors count a penalty in full" if whole and harm
                                                                  else ""),
            "confidence": "MEDIUM-LOW (Soul Mantle's reading; a boss's own Curses not modelled)",
            "play": "Curse immunity switches it off" if share > 0 and harm else ""})
    return mods, (share if whole else 0.0), notes


def savage_hit_chance(stats: dict, life: float) -> tuple[float, float, str]:
    """(the chance one use of the boss's lands a Savage Hit on you, seconds between its uses, how). `stats`: PoB's
    {Type}TakenHit, evade and block fields, "_boss" and enemySkillTime."""
    from builder.search import boss_hits, recovery

    name = boss_hits.boss_name(stats)
    every = number(stats.get("enemySkillTime")) or 0.7
    land = boss_hits.land_share(stats)
    big = {t: share for t, share in boss_hits.type_shares(name).items()
           if share > 0 and life > 0 and number(stats.get(f"{t}TakenHit")) >= recovery.SAVAGE_SHARE * life}
    return land * sum(big.values()), every, (
        f"{name}'s {land / every:.2f} landed hits/s, those of a type whose hit after your mitigation removes 15%+ of "
        f"your {life:,.0f} maximum Life (KeywordPopups SavageHit): "
        + (", ".join(f"{t} {v:.0%}" for t, v in big.items()) or "none"))


def savage_taken_model(texts: Iterable[str], stats: dict, full: bool = False,
                       forbidden: set[str] = frozenset()) -> tuple[list[dict], float, list[dict]]:
    """(mods, the part-time share for the floors' switch, notes) of the Savage Hit penalty above."""
    value = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                for t in texts or () if (m := _SAVAGE_TAKEN.match(str(t).strip())))
    if not value or SAVAGE_TAKEN_ENTRY in forbidden:
        return [], 0.0, []
    chance, every, how = savage_hit_chance(stats, number(stats.get("Life")))
    share = 1 - (1 - min(max(chance, 0.0), 1.0)) ** (RECENTLY / every) if every > 0 else 0.0
    whole = _part_time(share)
    at = (1.0 if value > 0 else 0.0) if full and whole else share
    return ([raw_mod("DamageTaken", "INC", value * at, tag="SavageHitRecently")] if at > 0 else []), (
        share if whole else 0.0), [{
            "label": "Damage taken after a Savage Hit*", "entry": SAVAGE_TAKEN_ENTRY,
            "value": f"{value:+g}% for {share:.0%} of the fight",
            "basis": f"{how}; one in the past 4 s {share:.0%} of the fight"
                     + ("; the defence floors count it in full" if whole and value > 0 else ""),
            "confidence": "MEDIUM-LOW (each damage type's share of the boss's hits LOW)",
            "play": ("Take no single hit of 15% of your Life or more: without one this penalty is off" if share > 0 else "")}]


# ---------------------------------------------------------------------------------------------------------------------
# 7. "Inflict Elemental Exposure on Hit, lowering Total Elemental Resistances by N%" (all_exposure_on_hit_magnitude: The
# Whispering Ice 20-30%, its old copies 50-60%, a Vaal outcome 20-30%; Primal Strikes' own copy is read apart, pobaudit1).
# An OVERCOUNT: PoB lowers the boss's Resistances from the first second to the last, for a build whose player never hits
# too (minions, a damage-over-time main). The Exposure lasts 4 s after a hit (conditions.EXPOSURE_DURATION), so the lines
# count at the share of the fight one of your hits landed in the past 4 s: the reading the "N% chance to inflict Exposure
# on Hit" lines already have (conditions._exposure_source; the main skill's hits at its share of the fight). The rest of
# the time PoB's cut comes off again.
# Caveats checked: the boss takes half of any Exposure (PoB's preset; conditions.BOSS_EXPOSURE_EFFECT), "N% increased
# Exposure Effect" (read); side skills' hits aren't added (an undercount for a build whose main skill doesn't hit: LOW);
# another Exposure source filling the gap isn't added either (an undercount, LOW).
VALUED_EXPOSURE_ENTRY = "model-missing7-valued-exposure-on-hit"
_VALUED_EXPOSURE = re.compile(r"^Inflict Elemental Exposure on Hit, lowering Total Elemental Resistances by "
                              r"(\d+(?:\.\d+)?)%$", re.I)
_EXPOSURE_EFFECT = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) (?:Elemental )?Exposure Effect$", re.I)


def valued_exposure_shares(texts: Iterable[str], stats: dict) -> dict[str, tuple[float, str]]:
    """{line: (share of the fight the Exposure is on the boss, how)} from the conditions' own stats (their evidence)."""
    from builder.search import conditions

    out = {}
    for t in {str(t).strip() for t in texts or ()}:
        if _VALUED_EXPOSURE.match(t) and (got := conditions._exposure_source(t, "Fire", stats)) is not None:
            out[t] = got
    return out


def valued_exposure_model(texts: Iterable[str], shares: dict | None,
                          forbidden: set[str] = frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): PoB's all-fight Exposure of the strongest such line, brought down to its share. `shares`:
    valued_exposure_shares' reading (a round behind; None: not read yet, PoB's stands)."""
    lines = [str(t).strip() for t in texts or ()]
    valued = [(float(m.group(1)), t) for t in lines if (m := _VALUED_EXPOSURE.match(t))]
    if not valued or VALUED_EXPOSURE_ENTRY in forbidden or not shares:
        return [], []
    from builder.search import conditions

    value, text = max(valued)
    up, how = shares.get(text) or (1.0, "")
    if up >= 0.995 or not how:
        return [], []
    effect = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                 for t in lines if (m := _EXPOSURE_EFFECT.match(t)))
    cut = math.floor(value * max(1 + effect / 100, 0.0) * conditions.BOSS_EXPOSURE_EFFECT + 1e-6)
    back = cut * (1 - max(up, 0.0))
    return [raw_mod(f"{e}Resist", "BASE", back, tag="ValuedExposure", enemy=True) for e in ("Fire", "Cold", "Lightning")], [{
        "label": "Exposure on Hit from your item*", "entry": VALUED_EXPOSURE_ENTRY, "value": f"{up:.0%} of the fight",
        "basis": (f"{how}; PoB lowers the boss's Elemental Resistances by {cut:g}% all fight, corrected to "
                  f"{cut - back:.1f}% on average"),
        "confidence": "MEDIUM (the main skill's own hits; side skills' not added)",
        "play": "Hit the boss yourself at least every 4 s: without it no Exposure"}]


# ---------------------------------------------------------------------------------------------------------------------
# 8. What you gain while YOU are Shocked, Chilled, Poisoned or "affected by an Ailment" (UNDERCOUNTS: 0 before). PoB reads each
# line under a box of its Configuration tab ("Are you Shocked?" ...). Ours ticks the Shocked box only for Shocks a build
# reflects to itself (conditions._self_shocked), and the Chilled and Poisoned boxes for nothing (checked: grep of
# conditions.CONDITIONS), so the boss's own Shocks and Chills on you gave these lines nothing:
# - Berek's Respite "(15-25)% increased Critical Damage Bonus while Shocked" (critical_bonus_+%_final_while_shocked: the
#   game's text says "increased", its id "_final"; read as PoB reads it, increased: the lower reading, LOW);
# - Flesh Withstands "30% increased Mana Regeneration Rate while Shocked"; Flurry "10% increased Cast Speed while Chilled";
# - The Infinite Pursuit "(20-25)% increased Movement Speed while affected by an Ailment";
# - Stand Ground "Regenerate 1% of maximum Life per second while affected by any Damaging Ailment";
# - a Vaal outcome "(30-40)% increased Magnitude of Poison you inflict while Poisoned".
# Each counts at the share of the fight you have that ailment: the boss's Shocks (boss_hits.boss_ailments_on_you), its
# Chills (boss_hits.chill_and_freeze_on_you's headline share), Bleeding, Ignites and Poison on you from the boss and from
# your own items (boss_hits.pop_dot_uptimes, bleeding_on_you). Several ailments: at least one up, 1 - the product of each
# one's absence (independent: MEDIUM). A part-time benefit, so the defence floors read it off (AILING_FLOOR_KEY, the
# switch Berek's Grip uses). PoB's box on: PoB applies the line itself and this adds nothing.
# Caveats checked: immunity, avoidance, duration and effect of each ailment on you (read by the shares' own models); Frozen
# and Electrocuted aren't added to "an Ailment" (you can't act then: a small undercount, LOW); which preset bosses Poison
# you isn't known (UNVERIFIED), so Poison comes from your own items' lines there.
WHILE_AILING_ENTRY = "model-missing7-while-ailing"
AILING_FLOOR_KEY = "WhileYouHaveAnAilmentGainsForTheFloors"
CONSECRATED_CRIT_FLOOR_KEY = "EmergentVigourOnConsecratedGroundForTheFloors"
PART_TIME_KEYS = (*PART_TIME_HARMS, AILING_FLOOR_KEY)
_WHILE_AILING = re.compile(r"^(?P<n>\d+(?:\.\d+)?)% (?P<way>increased|reduced) (?P<what>.+?) while (?:you are )?"
                           r"(?P<state>Shocked|Chilled|Poisoned|affected by an Ailment)$", re.I)
_REGEN_AILING = re.compile(r"^Regenerate (?P<n>\d+(?:\.\d+)?)% of maximum Life per second while affected by any "
                           r"Damaging Ailment$", re.I)
_AILING_STATES = {"shocked": ("Shocked",), "chilled": ("Chilled",), "poisoned": ("Poisoned",),
                  "affected by an ailment": ("Shocked", "Chilled", "Poisoned", "Ignited", "Bleeding"),
                  "a damaging ailment": ("Poisoned", "Ignited", "Bleeding")}


def reads_ailing(text: str) -> bool:
    """Whether `text` gives you something while you have an ailment (the shares are worked out only for such a build)."""
    t = str(text or "").strip()
    return bool(_WHILE_AILING.match(t) or _REGEN_AILING.match(t))


def while_ailing_model(texts: Iterable[str], shares: dict[str, float], boxes: dict | None = None, floors: bool = False,
                       forbidden: set[str] = frozenset()) -> tuple[list[dict], float, list[dict]]:
    """(mods, the largest part-time share for the floors' switch, notes). `shares`: {ailment: share of the fight you have
    it}; `boxes`: PoB's Configuration inputs (a box that is on: PoB applies the line); `floors`: the floors' state."""
    mods, notes, part = [], [], 0.0
    if WHILE_AILING_ENTRY in forbidden:
        return mods, part, notes
    for raw in texts or ():
        t = str(raw).strip()
        if m := _WHILE_AILING.match(t):
            states = _AILING_STATES[m.group("state").lower()]
            plain, value = f"1% {m.group('way').lower()} {m.group('what')}", float(m.group("n"))
        elif m := _REGEN_AILING.match(t):
            states = _AILING_STATES["a damaging ailment"]
            plain, value = "Regenerate 1% of maximum Life per second", float(m.group("n"))
        else:
            continue
        if any((boxes or {}).get(f"condition{s}") for s in states):
            continue
        away = 1.0
        for s in states:
            away *= 1 - min(max(number(shares.get(s)), 0.0), 1.0)
        up = 1 - away
        if 0 < up < 0.995:
            part = max(part, up)
        if up > 0 and not (floors and up < 0.995):
            mods.append(line(plain, value * up))
        which = ", ".join(f"{s} {min(max(number(shares.get(s)), 0.0), 1.0):.0%}" for s in states)
        notes.append({
            "label": f"\"{t}\"*", "entry": WHILE_AILING_ENTRY, "value": f"{up:.0%} of the fight",
            "basis": (f"your own time with it: {which}" + (" (at least one up)" if len(states) > 1 else "")
                      + "; from the boss's hits on you and your own items; the defence floors read it off; PoB's box for "
                        "it is off, so PoB alone gives 0"),
            "confidence": "MEDIUM-LOW (how often the boss's hits put it on you)",
            "play": ("Your own items make you want this ailment on you: don't use a charm that removes it" if up > 0
                     else "Nothing puts this ailment on you in this fight: 0")})
    return mods, part, notes


# Emergent Vigour (a boot augment): "Hits against you have no Critical Damage Bonus while on Consecrated Ground". 0 before: PoB
# reads it under its Consecrated Ground box, ticked for nobody (checked: grep of the search's boxes). Now at the share of
# the fight you stand in your own Consecrated Ground (Assumptions.consecrated_ground), off in the floors. Without a source
# of that ground: 0, said.
CONSECRATED_CRIT_ENTRY = "model-missing7-consecrated-crit"
_CONSECRATED_CRIT = re.compile(r"^Hits against you have no Critical Damage Bonus while on Consecrated Ground$", re.I)


def consecrated_crit(texts: Iterable[str], up: float, boxed: bool = False, floors: bool = False,
                     forbidden: set[str] = frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) at `up`, your share of the fight in your own Consecrated Ground; `boxed`: PoB has you on it already."""
    if (not any(_CONSECRATED_CRIT.match(str(t).strip()) for t in texts or ()) or boxed
            or CONSECRATED_CRIT_ENTRY in forbidden):
        return [], []
    up = min(max(up, 0.0), 1.0)
    mods = [raw_mod("ReduceCritExtraDamage", "BASE", 100 * up, tag="ConsecratedCrit")] if (
        up > 0 and not (floors and up < 0.995)) else []
    return mods, [{
        "label": "No Critical Damage Bonus against you on Consecrated Ground*", "entry": CONSECRATED_CRIT_ENTRY,
        "value": f"{up:.0%} of the fight",
        "basis": ("the share of the fight you stand in your own Consecrated Ground" if up > 0 else
                  "nothing in this build makes Consecrated Ground: 0") + "; the defence floors read it off",
        "confidence": "LOW (the time you stand in it)",
        "play": "Stand in your own Consecrated Ground when the boss hits you" if up > 0 else ""}]


# ---------------------------------------------------------------------------------------------------------------------
# 9. Rage your own skills and weapons give on Hit (UNDERCOUNTS to 0: the Rage model read the texts of items, passives and
# gem DESCRIPTIONS only, and only the word "Gain"; PoB gives none by itself, it only opens its Rage box). Nothing read:
# - Rage I / II / III on your own melee skill: "Supported Skills grant 3 / 5 / 5 Rage on Melee Hit" (gain_x_rage_on_melee_hit;
#   models.RAGE_SUPPORT_STAT reads the same supports for minions);
# - Maul "Gain 5 Rage on Hit" and Fury of the Mountain's 3 (gain_x_rage_on_attack_hit; Maul's quality adds to it);
# - Medved's Felling "Supported Skills grant 20% of Maximum Rage on Melee hit" (support_medveds_felling_gain_x%_of_maximum_
#   rage_on_melee_hit; its 0.5 id has no prefix);
# - "Grants N Rage on Hit" on a weapon (local_gain_X_rage_on_hit: Dark Blade 2-3, Hook Axe 1, a corruption 1).
# (checked: git grep of missing-2 e2629f911's builder / engine for the stat ids and names; the bridge's sourceLines gives a
# gem's description, "causing them to grant Rage on Hit", which has no number and no "Gain".)
# Model: each row's own hits, by the Rage model's own reader (conditions._rage_gain: the skill's landing hits at its share
# of the fight, a totem's hits out, Sudden Infuriation's top-ups): the main skill's for its own stats and supports, a side
# skill's own hits for a side group. "Only one Hit every 0.5 seconds can cause you to gain Rage" (KeywordPopups Rage): the
# rows share those two gains a second (shares by their hits: MEDIUM). A weapon's line counts for the Attacks made with
# weapons (local, as strikes_with_weapon), half of them with a weapon in each hand (they alternate, and of a use that hits
# with both only one Hit gains: MEDIUM). Medved's share is cut to whole Rage (MEDIUM). A hit that also gains from a tree or
# item line pauses the loss once (the model's union rule).
# Caveats checked: a skill that "cannot gain Rage while using this Skill" (Rampage, Flame Breath: own_hits False), minion
# skills (their supports give the minion Rage, not you: left out), Rage's cooldown stats (support_rage_gain_rage_on_melee_
# hit_cooldown_ms: on none of the supports today, checked: their stat sets in game 27643583's Skills/sup_str.lua).
OWN_RAGE_ENTRY = "model-missing7-own-rage"
OWN_RAGE_KEY = "_m7_own_rage"
OWN_RAGE_TAG = "MISSING7OwnRage"
SKILL_RAGE_STATS = {"gain_x_rage_on_melee_hit": "Melee Hit", "gain_x_rage_on_attack_hit": "Hit"}
PERCENT_RAGE_STATS = ("support_medveds_felling_gain_x%_of_maximum_rage_on_melee_hit", "gain_x%_of_maximum_rage_on_melee_hit")
RAGE_STATS = (*SKILL_RAGE_STATS, *PERCENT_RAGE_STATS)  # (what the evidence asks the bridge for)
_WEAPON_RAGE = re.compile(r"^Grants (\d+) Rage on Hit$", re.I)
_MARTIAL = re.compile(r"\b(axe|mace|sword|spear|flail|dagger|claw|quarterstaff|staff|bow|crossbow|talisman)s?\b", re.I)


def own_rage_rows(main: str | None, main_entry: dict, sides: Iterable[dict], types_of, texts: Iterable[str],
                  weapon_types: Iterable[str], maximum: float) -> list[dict]:
    """[{"skill", "index" (None: the main skill), "text" (a "Gain N Rage on ..." line), "weight", "from"}]: the Rage rows of
    the note above. `main_entry` / `sides`: the bridge's activeSkills rows (levelStats, supportStats, group); `types_of`:
    skill name -> its types; `texts`: the build's lines; `maximum`: the maximum Rage."""
    out = []
    held = [t for t in weapon_types or () if _MARTIAL.search(str(t or ""))]
    blades = [int(m.group(1)) for t in texts or () if (m := _WEAPON_RAGE.match(str(t).strip()))]
    for name, entry, index in [(main, main_entry or {}, None), *((e.get("name"), e, e.get("group")) for e in sides or ())]:
        types = set(types_of(name) or ()) if name else set()
        if "Attack" not in types or types & {"CreatesMinion", "Minion"} or entry.get("disabled") or entry.get("byTotem"):
            continue
        got: dict[str, float] = {}
        for part in ("levelStats", "supportStats"):
            for stat, value in (entry.get(part) or {}).items():
                got[stat] = got.get(stat, 0.0) + number(value)
        for stat, on in SKILL_RAGE_STATS.items():
            if (n := int(got.get(stat, 0.0) + 1e-6)) > 0:
                out.append({"skill": name, "index": index, "text": f"Gain {n} Rage on {on}", "weight": 1.0,
                            "from": "its own and its supports' Rage on Hit"})
        share = max((got.get(stat, 0.0) for stat in PERCENT_RAGE_STATS), default=0.0)
        if (n := int(share / 100 * (maximum or 30.0) + 1e-6)) > 0:
            out.append({"skill": name, "index": index, "text": f"Gain {n} Rage on Melee Hit", "weight": 1.0,
                        "from": f"{share:g}% of maximum Rage on Melee Hit"})
        if "NonWeaponAttack" not in types:
            for n in blades:
                out.append({"skill": name, "index": index, "text": f"Gain {n} Rage on Hit", "weight": 1 / max(len(held), 1),
                            "from": "the weapon's \"Grants Rage on Hit\"" + (", half its hits (two weapons)"
                                                                             if len(held) > 1 else "")})
    return out


def own_rage_gain(stats: dict, own_hits: bool, rage_gain, every: float = 0.5) -> tuple[float, float, list[str]]:
    """(Rage a second, gain events a second, how) of stats[OWN_RAGE_KEY]'s rows, each on its own skill's hits, together at
    most one Rage-gaining Hit every `every` seconds. `rage_gain`: conditions._rage_gain."""
    parts = []
    for row in stats.get(OWN_RAGE_KEY) or ():
        seen = dict(stats)
        if row["index"] is None:
            seen["_gem_line_texts"] = {row["text"]}  # (the reader's rule for a gem's line: the main skill's own hits)
        else:
            sides = [r for r in stats.get("_side_rows") or () if r.get("index") == row["index"] and r["name"] == row["skill"]]
            if not sides:
                continue
            seen.update({"Speed": 0.0, "_side_rows": sides, "_gem_line_texts": ()})
        if (got := rage_gain(row["text"], seen, own_hits)) is None or got[1] <= 0:
            continue
        if seen.get("_rage_fill_used"):
            stats["_rage_fill_used"] = True
        parts.append((row, got[0] * row["weight"], got[1] * row["weight"]))
    # (one skill's rows share its hits: its largest; different skills' hits are different hits)
    hits: dict[object, float] = {}
    for row, _, events in parts:
        hits[row["index"]] = max(hits.get(row["index"], 0.0), events)
    total = sum(hits.values())
    if total <= 0:
        return 0.0, 0.0, []
    kept = min(1.0, 1 / every / total)
    return (sum(g for _, g, _ in parts) * kept, total * kept,
            [f"{row['skill']}: {row['text'][5:]} ({row['from']}; {events * kept:.2f} gains/s)" for row, _, events in parts])


# (TRAIN193A, real PoB, an OVERCOUNT, on main too) Short Temper's "Gain 5 Rage on Melee Hit if you've spent a Frenzy Charge
# Recently" (stat gain_x_rage_on_melee_hit_if_consumed_frenzy_charge_recently, game 27643583): conditions._rage_gain read it as
# "Gain 5 Rage on Melee Hit", so a build that spends no Frenzy Charge held 27 Rage from it (+28% DPS). Now: the plain line's
# gain x the share of the time a charge of that kind was spent in the past 4 s (KeywordPopups Recently), as section 1 reads it.
# The gains come in bursts, one a 4 s window: read as even gains, a burst every 36 s paused the loss all fight (22.6 Rage held;
# by hand 6 to 9). So below the whole fight each window is ONE gain of what the plain line makes in 4 s, at most the maximum
# (the time it takes to climb inside the window isn't counted: the lower reading, MEDIUM).
RAGE_IF_SPENT = re.compile(r"^(Gain \d+ Rage on .+?) if you've (?:spent|consumed) an? (Power|Frenzy|Endurance) Charge Recently$",
                           re.I)
CHARGE_SPENT_KEY = "_m7_charge_spent"


def charge_spent_shares(build, texts: Iterable[str]) -> dict[str, tuple[float, str]]:
    """{charge kind: (share of the time one was spent Recently, how)} for the kinds RAGE_IF_SPENT lines name, from the charge
    model's last round (build.charge_flow)."""
    kinds = {m.group(2).title() for t in texts or () if (m := RAGE_IF_SPENT.match(str(t).strip()))}
    found = {}
    for kind in kinds:
        flow = (getattr(build, "charge_flow", None) or {}).get(kind) or (0.0, "")
        share, how = consumed_share(number(flow[0]), *spend_of(build, kind), RECENTLY)
        found[kind] = (share, f"{how}; {flow[1]}" if flow[1] else how)
    return found


def rage_if_spent(text: str, stats: dict, plain_gain) -> tuple[float, float, str] | None:
    """For a RAGE_IF_SPENT line: `plain_gain(the line without its "if")` x the share a charge was spent; None for any other."""
    m = RAGE_IF_SPENT.match((text or "").strip())
    if not m:
        return None
    before = number(stats.get("_rage_own_events"))
    got = plain_gain(m.group(1))
    if got is None:
        return 0.0, 0.0, "not a Rage gain this reader reads: 0"
    kind = m.group(2).title()
    share, how = (stats.get(CHARGE_SPENT_KEY) or {}).get(kind) or (0.0, f"the {kind} Charges spent weren't read: 0")
    if "_rage_own_events" in stats:  # (the build's own Rage-gaining hits: this line's only while it is on)
        stats["_rage_own_events"] = max(before, min(number(stats["_rage_own_events"]), got[1] * share))
    said = f"{got[2]}, x {share:.0%} with a {kind} Charge spent in the past 4 s ({how})"
    if share >= 1 - 1e-9 or share <= 0 or got[0] <= 0:
        return got[0] * share, got[1] * share, said
    from builder.search import models

    most = number(stats.get("MaximumRage")) or models.RAGE_MAXIMUM
    burst, windows = min(got[0] * RECENTLY, most), share / RECENTLY
    return burst * windows, windows, f"{said}: {burst:.1f} Rage a window, one every {1 / windows:.1f} s"


def line_rage(build, texts: Iterable[str], stats: dict, rage_gain, qualifies) -> bool:
    """Whether a line of the build gives Rage that PoB can't know of (TRAIN193A, real PoB, an UNDERCOUNT to 0; on main too).
    PoB has Rage at all only with its Condition:CanGainRage (CalcPerform 777), which ModParser sets for the wordings it knows. It
    has none for "Gain N Rage when you summon a Totem", "... when you kill a Bleeding Enemy", "... when your Hit Ignites a target"
    or "... when you use a Life Flask" (checked: the 17 lines of the 1.0.1 tree that gain Rage, each in PoB's ModCache), so with such
    a line alone Maximum Rage read 0 and the gain conditions._rage_gain works out was thrown away.
    `rage_gain`: conditions._rage_gain; `qualifies`: whether a line applies to the main skill. False where PoB knows by itself."""
    if number(stats.get("MaximumRage")) > 0 and not (getattr(build, "m7_line_rage", False) or getattr(build, "m7_own_rage", None)):
        return False
    from builder.search import models

    look = {**stats, "MaximumRage": number(stats.get("MaximumRage")) or models.RAGE_MAXIMUM}
    for t in (str(x).strip() for x in texts or ()):
        if "rage" in t.lower() and qualifies(t) and (got := rage_gain(t, look, True)) and number(got[0]) > 0:
            return True
    return False


def own_rage_mods(build) -> list[dict]:
    """[PoB's Condition:CanGainRage] where such a row or line was found (the evidence, a round behind): its Rage then reaches
    PoB's damage also where PoB doesn't map the stat or the wording."""
    found = getattr(build, "m7_own_rage", None) or getattr(build, "m7_line_rage", False)
    return [raw_mod("Condition:CanGainRage", "FLAG", 1, tag=OWN_RAGE_TAG)] if found else []


# ---------------------------------------------------------------------------------------------------------------------
# 10. Damage and Critical Hit lines of the 1.0 tree and of Prospero's Coins that nothing read (UNDERCOUNTS to 0; checked:
# INVENTORY1's search and mine, by the words and the stat ids, over builder, engine/bridge.lua and the ledger; PoB's
# ModParser has none of these wordings):
# - Weak Points (tree): "16% increased Damage if you've inflicted a Damaging Ailment in the past 8 seconds": the share of the
#   fight one of your Bleeds, Poisons or Ignites was applied in the past 8 s (conditions.applied_recently, the reading of the
#   "in the past 4 seconds" boxes, at 8 s; the three taken as independent). "16% increased Damage if your Hits have
#   Extracted Impale in the past 8 seconds": min(1, 8 s x the build's Extractions a second) (r10_models10.impale_flow).
# - Assassinate (tree): "10% increased Critical Hit Chance against targets that are on Low Life": under PoB's boss-on-Low-Life
#   box, which Search.weigh_life weighs at the damage dealt there.
# - coin "of One with Winter": "Enemies take (4-5)% increased Cold Damage for each time you have Consumed Freeze from them in
#   the past 8 seconds": x 8 s x the Freezes a second the build makes AND consumes (one consumption each: a Freeze that can
#   be Consumed again isn't counted twice, an undercount, LOW). No cap in the text.
# - coin "of No Mercy": "(8-10)% increased Magnitude of Poison you inflict per Shade you have": x the Shades standing on
#   average, published by preview.stealth (build.shades_alive).
# - coin "of Forced Outcome": "Gain 10% increased Critical Hit Chance each second, up to 40%. This Critical Hit Chance is lost
#   whenever you Critically Hit": with your crits random in time at c a second, on average 10% x (e^-c + e^-2c + e^-3c +
#   e^-4c). c counts one crit per hitting use at least: the last pass's crits (MEDIUM).
# - coin "of Enter the Dark": "Inflict 1 Critical Weakness on Enemies within 3 metres of Shades you create": a stack for each
#   Shade made while you fight within 3 m of the boss (you leave the Shade where you stand).
# - coin "of The Fourth Teaching": "-0.3 seconds to base Energy Shield Recharge delay": PoB knows only "second to base ...".
# Caveats checked: PoB doesn't parse these texts, so nothing counts twice; a build with no source of an event gets 0, said.
PAST_8 = 8.0
DAMAGE_LINES_ENTRY = "model-missing7-damage-lines"
_WEAK_AILMENT = re.compile(r"^(\d+(?:\.\d+)?)% increased Damage if you've inflicted a Damaging Ailment in the past 8 "
                           r"seconds$", re.I)
_WEAK_IMPALE = re.compile(r"^(\d+(?:\.\d+)?)% increased Damage if your Hits have Extracted (?:an )?Impale in the past 8 "
                          r"seconds$", re.I)
_LOW_LIFE_CRIT = re.compile(r"^(\d+(?:\.\d+)?)% increased Critical Hit Chance against targets that are on Low Life$", re.I)
_COLD_PER_FREEZE = re.compile(r"^Enemies take (\d+(?:\.\d+)?)% increased Cold Damage for each time you have Consumed Freeze "
                              r"from them in the past 8 seconds$", re.I)
_POISON_PER_SHADE = re.compile(r"^(\d+(?:\.\d+)?)% increased Magnitude of Poison you inflict per Shade you have$", re.I)
_CRIT_EACH_SECOND = re.compile(r"^Gain (\d+(?:\.\d+)?)% increased Critical Hit Chance each second, up to (\d+(?:\.\d+)?)%\. "
                               r"This Critical Hit Chance is lost whenever you Critically Hit$", re.I)
SHADE_WEAKNESS = re.compile(r"^Inflict (\d+) Critical Weakness on Enemies within (\d+(?:\.\d+)?) metres of Shades you "
                            r"create$", re.I)
_ES_DELAY = re.compile(r"^-(\d+(?:\.\d+)?) seconds to base Energy Shield Recharge delay$", re.I)


def _asked(texts: Iterable[str], *patterns: re.Pattern) -> bool:
    return any(p.match(str(t).strip()) for t in texts or () for p in patterns)


def past8_events(texts: Iterable[str], stats: dict) -> dict[str, tuple[float, str]]:
    """{"ailment": (share of the fight, how), "freeze": (Freezes consumed a second, how), "crits": (a second, how)} for the
    lines above that the build has, from the conditions' own stats (published on the build, a round behind)."""
    from builder.search import conditions, models

    texts, out = list(texts or ()), {}
    if _asked(texts, _WEAK_AILMENT):
        away, parts = 1.0, []
        for ailment in ("Bleed", "Poison", "Ignite"):
            share, how = conditions.applied_recently(stats, ailment, PAST_8)
            if share > 0:
                away *= 1 - share
                parts.append(f"{ailment} {share:.0%} ({how})")
        out["ailment"] = (1 - away, "; ".join(parts) or "the build inflicts no Bleeding, Poison or Ignite on the boss: 0")
    if _asked(texts, _COLD_PER_FREEZE):
        eats = [k for k in ("_consumes", "_side_consumes") if "Freeze" in (stats.get(k) or {})]
        rate = models.buildup_rate(models.at_main_share(stats), "Freeze") if eats else 0.0
        out["freeze"] = (rate, f"the build Freezes the boss {rate:.3f} times a second and consumes each" if eats else
                         "no skill of the build consumes Freeze: 0")
    if _asked(texts, _CRIT_EACH_SECOND):
        out["crits"] = (models.crits_per_second(models.at_main_share(stats)), "the main skill's crits")
    return out


def damage_lines_model(texts: Iterable[str], events: dict | None, shades: tuple[float, str] | None,
                       forbidden: set[str] = frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of the lines above except the Extracted Impale one. `events`: past8_events' reading; `shades`:
    (Shades standing on average, how)."""
    mods, notes = [], []
    if DAMAGE_LINES_ENTRY in forbidden:
        return mods, notes

    def note(text, value, basis, confidence="MEDIUM", play=""):
        notes.append({"label": f"\"{text}\"*", "entry": DAMAGE_LINES_ENTRY, "value": value, "basis": basis,
                      "confidence": confidence, "play": play})

    events = events or {}
    for raw in texts or ():
        t = str(raw).strip()
        if m := _WEAK_AILMENT.match(t):
            up, how = events.get("ailment") or (0.0, "not worked out yet")
            if up > 0:
                mods.append(line("1% increased Damage", float(m.group(1)) * up))
            note(t, f"{up:.0%} of the fight", how, play="Keep Bleeding, Poison or Ignite on the boss")
        elif m := _LOW_LIFE_CRIT.match(t):
            mods.append(raw_mod("CritChance", "INC", float(m.group(1)), tag="LowLifeCrit", enemy_condition="LowLife"))
            note(t, "while the boss is on Low Life", "weighed at the damage dealt while it is there", "HIGH")
        elif m := _COLD_PER_FREEZE.match(t):
            rate, how = events.get("freeze") or (0.0, "not worked out yet")
            if rate > 0:
                mods.append(raw_mod("ColdDamageTaken", "INC", float(m.group(1)) * rate * PAST_8, tag="ColdPerFreeze",
                                    enemy=True))
            note(t, f"{float(m.group(1)) * rate * PAST_8:.1f}% on average", f"{how}, x 8 s",
                 play="Consume each Freeze" if rate > 0 else "")
        elif m := _POISON_PER_SHADE.match(t):
            held, how = shades or (0.0, "the build makes no Shade: 0")
            if held > 0:
                mods.append(raw_mod("AilmentMagnitude", "INC", float(m.group(1)) * held, tag="PoisonPerShade",
                                    keywords=["Poison"]))
            note(t, f"{held:.2f} Shades on average", how, "MEDIUM-LOW")
        elif m := _CRIT_EACH_SECOND.match(t):
            each, most = float(m.group(1)), float(m.group(2))
            rate, how = events.get("crits") or (0.0, "not worked out yet")
            steps = int(most / each + 1e-6) if each > 0 else 0
            value = each * sum(math.exp(-max(rate, 0.0) * k) for k in range(1, steps + 1))
            mods.append(line("1% increased Critical Hit Chance", value))
            note(t, f"{value:.1f}% on average", f"{rate:.2f} crits a second ({how}), each losing all of it")
        elif m := _ES_DELAY.match(t):
            mods.append(line("-1 second to base Energy Shield Recharge delay", float(m.group(1))))
    return mods, notes


def request_bans(build) -> set[str]:
    """The ledger entries the request forbids, for functions that aren't given them."""
    request = getattr(getattr(build, "ctx", None), "request", None)
    return set(getattr(request, "forbid_ledger_entries", None) or ())


def extracted_impale_mods(texts: Iterable[str], extractions: float, forbidden: set[str] = frozenset()
                          ) -> tuple[list[dict], str]:
    """(mods, how) for "increased Damage if your Hits have Extracted Impale in the past 8 seconds"."""
    value = sum(float(m.group(1)) for t in texts or () if (m := _WEAK_IMPALE.match(str(t).strip())))
    up = min(1.0, max(extractions, 0.0) * PAST_8)
    if value <= 0 or DAMAGE_LINES_ENTRY in forbidden:
        return [], ""
    return ([line("1% increased Damage", value * up)] if up > 0 else []), (
        f"{value:g}% increased Damage {up:.0%} of the fight (Extracted Impale in the past 8 s: {extractions:.2f} a second)")


def shade_weakness_hits(texts: Iterable[str], flow, metres: float, forbidden: set[str] = frozenset()
                        ) -> list[tuple[str, float]]:
    """[(how, Critical Weakness stacks a second)] from "Inflict N Critical Weakness on Enemies within M metres of Shades you
    create". `flow`: build.shade_flow (Shades made a second, ...); `metres`: your distance to the boss."""
    made = number(flow[0]) if flow and DAMAGE_LINES_ENTRY not in forbidden else 0.0
    out = []
    for t in texts or ():
        if (m := SHADE_WEAKNESS.match(str(t).strip())) and made > 0 and metres <= float(m.group(2)):
            out.append((f"{m.group(1)} on each Shade you create ({made:.3f} a second)", int(m.group(1)) * made))
    return out


# ---------------------------------------------------------------------------------------------------------------------
# 11. DEFILER, and recovery and defence lines of the 1.0 tree nothing read (UNDERCOUNTS to 0)
# DEFILER (KeywordPopups Defiler, game 27643583; BuffDefinitions bones_buff): "Having any amount of Defiler grants 10% more
# Physical Spell damage. You can accumulate a maximum of 10 Defiler, but gaining more does not affect the Magnitude, it just
# allows effects which expend the buff to do so more times." Nothing in PoB or here read the buff. What carries it (checked:
# all eight Stats ids holding "bones_buff" in game 27643583, looked up in PassiveSkills, Mods, the skill stat sets and
# BuffDefinitions; no second source: poe2db not read for the buff): the Witch nodes
# - Crypt Keeper: "Every 3 seconds, Consume a Corpse in your Presence to gain 1 Defiler": at the corpses the build's kills and
#   skills leave it (build.corpse_flow's "assumed" ticks: its share of them);
# - Bone Spike: "Bone Spells remove 1 Defiler if able to gain 30% increased Critical Hit Chance";
# - Bone Armour: "Lose 1 Defiler when you take Physical Damage from a Hit" and "Take -150 Physical Damage from Hits while you
#   have Defiler".
# Uptime: nothing in the files ends it but death (CancelOnDeath; no duration stat), so with neither spender it is up all
# fight once gained. With a spender: min(1, (gained a second + the 10 you can walk in with / the fight's length) / (Bone
# Spells used a second + the boss's landed Hits a second)). Every landed Hit counted as holding Physical Damage (the lower
# reading, LOW). The 10 from before the fight: MEDIUM-LOW (corpses of the way there). Bone Armour's -150 is part-time then,
# so the defence floors leave it off (DEFILER_FLOOR_KEY).
# THE OTHER LINES, each at the build's own events:
# - Symbol of Defiance: "Recover 8% of maximum Life / Mana when you place a Banner" (assumptions.banner_place_rate);
# - Thrill of the Hunt: "Recover 3% of maximum Life on Killing a Bleeding Enemy"; Infused Edge: "Recover 2% of maximum Mana on
#   kill against enemies affected by Necrotic Poison": the adds killed a second x your chance to Bleed / Poison a Hit (one Hit
#   a kill, the lower reading, as SANGUINE_KILL_STAT's; Necrotic Poison only where the build inflicts it);
# - Reaping: "Gain 10 Life on dealing an Opening Blow": the first Hit on each add, and the Hits in the boss's own window;
# - Mechanical Genius: "10% increased Life / Mana Regeneration rate per Hazard Triggered in the past 8 seconds, up to 30%";
# - From the Shadows: "30% increased Evasion Rating if Stealth has broken Recently": every Stealth ends broken (you Ambush, or
#   a Hit finds you), so 4 s x your Stealth entries a second (build.stealth_entries); off in the floors;
# - Teachings of the Brotherhood: "-1 second to Energy Shield Recharge Delay when you enter Stealth": the stat is
#   energy_shield_recharge_CURRENT_delay_+ms_on_entering_stealth, so each entry takes 1 s off the delay then running: at r
#   entries a second a delay d passes in d / (1 + r);
# - Substitution: "You Recoup 10% of damage taken by your Shades as Life": Perfect Crime's 20% of each landed Hit while a Shade
#   stands. Enemies also hit Shades by mistake (KeywordPopups Shade: they "cannot distinguish between you and your Shades"):
#   how often is in no data found, not counted (an UNDERCOUNT, said);
# - Readied Recovery: "Skills used while Readied have 30% increased amount Leeched": x the Readied share of the main skill.
# Caveats checked: PoB parses none of these texts (INVENTORY1's run and ModParser), so nothing counts twice.
DEFILER_ENTRY = "model-missing7-defiler"
DEFILER_FLOOR_KEY = "_m7_defiler"
STEALTH_EVASION_FLOOR_KEY = "_m7_stealth_evasion"
RECOVERY_LINES_ENTRY = "model-missing7-recovery-lines"
DEFILER_MORE, DEFILER_MAX = 10.0, 10.0
BONE_SKILLS = frozenset({"Bone Blast", "Bone Cage", "Bone Offering", "Bonestorm", "Unearth", "His Vile Intrusion"})  # (SkillType.Bone)
DEFILER_TICK = re.compile(r"^Every (\d+(?:\.\d+)?) seconds, Consume a Corpse in your Presence to gain (\d+) Defiler$", re.I)
_DEFILER_CRIT = re.compile(r"^Bone Spells remove (\d+) Defiler if able to gain (\d+(?:\.\d+)?)% increased Critical Hit Chance$",
                           re.I)
_DEFILER_LOSS = re.compile(r"^Lose (\d+) Defiler when you take Physical Damage from a Hit$", re.I)
_DEFILER_GUARD = re.compile(r"^Take -(\d+(?:\.\d+)?) Physical Damage from Hits while you have Defiler$", re.I)
_ANY_CORPSE_TICK = re.compile(r"^every (\d+(?:\.\d+)?) seconds?,? consume a (?:nearby )?corpse\b", re.I)


def defiler_gain(texts: Iterable[str], flow: dict | None) -> float:
    """Defiler gained a second: Crypt Keeper's part of the corpses the periodic ticks take (build.corpse_flow)."""
    ticks = [(str(t).strip(), float(m.group(1))) for t in texts or () if (m := _ANY_CORPSE_TICK.match(str(t).strip()))]
    whole = sum(1 / every for _, every in ticks if every > 0)
    mine = sum(int(m.group(2)) / float(m.group(1)) for t, _ in ticks if (m := DEFILER_TICK.match(t)))
    took = number(((flow or {}).get("assumed") or (0.0, ""))[0])
    return took * mine / whole if whole > 0 else 0.0


def defiler_model(texts: Iterable[str], flow: dict | None, main_name: str | None, main_types: set[str], uses: float,
                  landed: float, fight: float, in_floors: bool = False, forbidden: set[str] = frozenset()
                  ) -> tuple[list[dict], float, list[dict]]:
    """(mods, the share of the fight Bone Armour's guard is up when below 1, notes). `uses`: the main skill's uses a
    second; `landed`: the boss's landed Hits a second; `fight`: its seconds."""
    lines = [str(t).strip() for t in texts or ()]
    if DEFILER_ENTRY in forbidden or not any(DEFILER_TICK.match(t) for t in lines):
        return [], 0.0, []
    bone = bool(main_name) and (main_name in BONE_SKILLS or "Bone" in main_types)
    gain = defiler_gain(lines, flow)
    crit = [(int(m.group(1)), float(m.group(2))) for t in lines if (m := _DEFILER_CRIT.match(t))]
    lost = sum(int(m.group(1)) for t in lines if (m := _DEFILER_LOSS.match(t)))
    spells = max(uses, 0.0) * sum(n for n, _ in crit) if bone else 0.0
    drain = spells + max(landed, 0.0) * lost
    income = gain + (DEFILER_MAX / fight if fight > 0 else 0.0)
    up = min(1.0, income / drain) if drain > 0 else 1.0
    how = (f"{gain:.3f} gained a second from corpses, and up to {DEFILER_MAX:g} brought into a {fight:.0f} s fight; " + (
        f"spent {drain:.2f} a second ({spells:.2f} by Bone Spells, {max(landed, 0.0) * lost:.2f} by Hits on you)"
        if drain > 0 else "nothing spends it"))
    mods = [raw_mod("PhysicalDamage", "MORE", DEFILER_MORE * up, tag="Defiler", mod_flags=["Spell"])] if up > 0 else []
    if bone and up > 0:
        mods += [line("1% increased Critical Hit Chance", v * up, skill=main_name) for _, v in crit]
    guard = sum(float(m.group(1)) for t in lines if (m := _DEFILER_GUARD.match(t)))
    if guard > 0 and up > 0 and not (in_floors and up < 1):
        mods.append(raw_mod("PhysicalDamageTakenWhenHit", "BASE", -guard * up, tag="DefilerGuard"))
    note = {"label": "Defiler: 10% more Physical Spell damage*", "entry": DEFILER_ENTRY, "value": f"{up:.0%} of the fight",
            "basis": how + ("; Bone Spells' extra crit chance while it is up" if crit and bone else ""),
            "confidence": "MEDIUM" if drain <= 0 else "MEDIUM-LOW",
            "play": "Walk into the fight with 10 Defiler: stand near corpses on the way there"}
    return mods, (up if guard > 0 and up < 1 else 0.0), [note]


_BANNER_RECOVER = re.compile(r"^Recover (\d+(?:\.\d+)?)% of maximum (Life|Mana) when you place a Banner$", re.I)
_BLEED_KILL = re.compile(r"^Recover (\d+(?:\.\d+)?)% of maximum (Life|Mana) on Killing a Bleeding Enemy$", re.I)
_NECROTIC_KILL = re.compile(r"^Recover (\d+(?:\.\d+)?)% of maximum (Life|Mana) on kill against enemies affected by Necrotic "
                            r"Poison$", re.I)
_OPENING_GAIN = re.compile(r"^Gain (\d+(?:\.\d+)?) (Life|Mana) on dealing an Opening Blow$", re.I)
_SHADE_RECOUP = re.compile(r"^You Recoup (\d+(?:\.\d+)?)% of damage taken by your Shades as (Life|Mana)$", re.I)
HAZARD_REGEN = re.compile(r"^(\d+(?:\.\d+)?)% increased (Life|Mana) Regeneration rate per Hazard Triggered in the past 8 "
                          r"seconds, up to (\d+(?:\.\d+)?)%$", re.I)
_STEALTH_EVASION = re.compile(r"^(\d+(?:\.\d+)?)% increased Evasion Rating if Stealth has broken Recently$", re.I)
_STEALTH_DELAY = re.compile(r"^-(\d+(?:\.\d+)?) seconds? to Energy Shield Recharge Delay when you enter Stealth$", re.I)
_READIED_LEECH = re.compile(r"^Skills used while Readied have (\d+(?:\.\d+)?)% increased amount Leeched$", re.I)
RECOVERY_LINES = (_BANNER_RECOVER, _BLEED_KILL, _NECROTIC_KILL, _OPENING_GAIN, _SHADE_RECOUP)
ES_BASE_DELAY = 4.0  # (PoB data.misc.EnergyShieldRechargeDelay)


def recovery_lines_income(income, texts: Iterable[str], stats: dict, *, banners=None, enemies: float = 0.0, hits: float = 0.0,
                          necrotic=None, window: float = 0.05, shade_taken=None, forbidden: set[str] = frozenset()) -> None:
    """Adds RECOVERY_LINES' Life and Mana a second to `income` (recovery.Income). Callables read only when their line is
    there: `banners` () -> (Banners placed a second, how), `necrotic` () -> (Necrotic Poisons on the boss, how),
    `shade_taken` () -> (damage your Shades take a second, how). `window`: the share of the fight the boss takes Opening
    Blows."""
    if RECOVERY_LINES_ENTRY in forbidden:
        return
    for t in (str(x).strip() for x in texts or ()):
        if m := _BANNER_RECOVER.match(t):
            rate, how = banners() if banners else (0.0, "")
            income.add(f"{m.group(2).title()}OnEventRecovery", float(m.group(1)) / 100 * number(stats.get(m.group(2).title()))
                       * number(rate), f"{m.group(1)}% of maximum {m.group(2)} a Banner x {number(rate):.3f} placed a second ({how})")
        elif (m := _BLEED_KILL.match(t)) or (n := _NECROTIC_KILL.match(t)):
            bleeding = m is not None
            m = m or n
            chance = min(1.0, number(stats.get("BleedChancePerHit" if bleeding else "PoisonChancePerHit")) / 100)
            if not bleeding and chance > 0 and number((necrotic() if necrotic else (0.0, ""))[0]) <= 0:
                chance = 0.0
            pool = m.group(2).title()
            income.add(f"{pool}OnKillRecovery", float(m.group(1)) / 100 * number(stats.get(pool)) * enemies * chance,
                       f"{m.group(1)}% of maximum {pool} a kill x {enemies:.3f} enemy kills/s x {chance:.0%} "
                       f"{'Bleeding' if bleeding else 'with Necrotic Poison'} (one Hit a kill)")
        elif m := _OPENING_GAIN.match(t):
            blows = enemies + hits * min(max(window, 0.0), 1.0)
            income.add(f"{m.group(2).title()}OnEventRecovery", float(m.group(1)) * blows,
                       f"{m.group(1)} {m.group(2)} an Opening Blow x {blows:.2f} a second (each add's first Hit, and your "
                       f"Hits in the boss's window, {window:.0%} of the fight)")
        elif m := _SHADE_RECOUP.match(t):
            taken, how = shade_taken() if shade_taken else (0.0, "")
            income.add(f"{m.group(2).title()}OnEventRecovery", float(m.group(1)) / 100 * number(taken),
                       f"{m.group(1)}% of the {number(taken):,.0f} damage a second your Shades take, Recouped ({how})")


def shade_damage_taken(build, stats: dict) -> tuple[float, str]:
    """(damage a second your Shades take, how): Perfect Crime's part of each landed boss Hit while a Shade stands."""
    from builder.preview import duplicity, infiltrator
    from builder.search import boss_hits

    held = number((getattr(build, "shades_alive", None) or (0.0,))[0])
    if held <= 0 or infiltrator.PERFECT_CRIME not in infiltrator.allocated(build):
        return 0.0, "no Perfect Crime: how often enemies hit a Shade by mistake isn't in the data, not counted"
    read = {**stats, **build.call("stats", fields=[f"{t}TakenHit" for t in boss_hits.TYPES] + ["enemySkillTime"])}
    rate = number(duplicity.boss_hit_rate(read)[0])
    taken = infiltrator.SHADE_SOAK * number(boss_hits.type_taken(read)) * rate * min(1.0, held)
    return taken, f"Perfect Crime: {infiltrator.SHADE_SOAK:.0%} of each landed Hit, a Shade up {min(1.0, held):.0%} of the fight"


def recovery_lines_mods(texts: Iterable[str], entries: dict | None, readied: float, in_floors: bool = False,
                        forbidden: set[str] = frozenset()) -> tuple[list[dict], float, list[dict]]:
    """(mods, the share of the fight From the Shadows' Evasion is up, notes) for the lines PoB can hold. `entries`:
    build.stealth_entries; `readied`: the Readied share of the main skill's uses."""
    mods, notes, evasion_up = [], [], 0.0
    if RECOVERY_LINES_ENTRY in forbidden:
        return mods, evasion_up, notes
    rate = number((entries or {}).get("rate"))
    for t in (str(x).strip() for x in texts or ()):
        if m := _STEALTH_EVASION.match(t):
            up = min(1.0, 4.0 * rate)
            evasion_up = max(evasion_up, up)
            value, how = f"{up:.0%} of the fight", f"{rate:.3f} Stealths broken a second, each remembered 4 s"
            if up > 0 and not (in_floors and up < 1):
                mods.append(line("1% increased Evasion Rating", float(m.group(1)) * up))
        elif m := _STEALTH_DELAY.match(t):
            cut = float(m.group(1)) * rate
            value, how = f"the delay x{1 / (1 + cut):.2f}", f"each of {rate:.3f} Stealth entries a second takes 1 s off it"
            if cut > 0:
                mods.append(line("-1 second to base Energy Shield Recharge delay", ES_BASE_DELAY * cut / (1 + cut)))
        elif m := _READIED_LEECH.match(t):
            value, how = f"{float(m.group(1)) * readied:.1f}% increased", f"{readied:.0%} of the main skill's uses are Readied"
            if readied > 0:
                mods += [line(f"1% increased amount of {pool} Leeched", float(m.group(1)) * readied) for pool in ("Life", "Mana")]
        else:
            continue
        notes.append({"label": f"\"{t}\"*", "entry": RECOVERY_LINES_ENTRY, "value": value, "basis": how,
                      "confidence": "MEDIUM"})
    return mods, evasion_up, notes


def hazard_regen_mods(texts: Iterable[str], rate: float, forbidden: set[str] = frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for HAZARD_REGEN at `rate` Hazards Triggered a second."""
    mods, notes = [], []
    for t in (str(x).strip() for x in texts or ()):
        if RECOVERY_LINES_ENTRY not in forbidden and (m := HAZARD_REGEN.match(t)):
            value = min(float(m.group(3)), float(m.group(1)) * max(rate, 0.0) * PAST_8)
            if value > 0:
                mods.append(line(f"1% increased {m.group(2).title()} Regeneration rate", value))
            notes.append({"label": f"\"{t}\"*", "entry": RECOVERY_LINES_ENTRY, "value": f"{value:.1f}%",
                          "basis": f"{rate:.2f} Hazards Triggered a second, over 8 s", "confidence": "MEDIUM"})
    return mods, notes


PART_TIME_KEYS = (*PART_TIME_KEYS, DEFILER_FLOOR_KEY, STEALTH_EVASION_FLOOR_KEY)


# ---------------------------------------------------------------------------------------------------------------------
# 12. TOTEMS (1.0 tree lines nothing read: UNDERCOUNTS to 0)
# - Kitava's Voracity: "Your Totems apply Ravenous on Hit for 8 seconds". KeywordPopups Ravenous (game 27643583): "a Debuff
#   that causes Hits against the target to have 100% more amount of Life Leeched". Carrier (checked: the Stats ids holding
#   "ravenous", looked up in PassiveSkills, Mods and the skill stat sets of game 27643583; the other four ids are the skill
#   Ravenous Swarm's; poe2db not read: UNVERIFIED second source): this node. Share: 1 - e^(-8 s x your totems' landed Hits a
#   second), from the totem skills' own rows, the main's or one pressed beside it. The amount goes on PoB's "amount of Life
#   Leeched", which recovery.leech_line_fix puts on each instance (PoB itself holds it on its cap).
# - Hinekora's Protection: "Your Totems cannot die if they have been Summoned Recently": a totem lives at least 4 s, so its
#   deaths to the boss are at most one every 4 s (assumptions.totem_boss_kills).
# - Hinekora's Fury: "Enemies killed by your Melee Totems have a 10% chance to Explode, dealing 25% of their maximum Life as
#   Fire Damage": SEARCHB20's reading of an add exploding beside the boss, on every kill while the main skill is a Melee
#   totem's. A totem beside another main skill: 0, said (which of them lands the killing blow isn't read: an UNDERCOUNT).
RAVENOUS_ENTRY = "model-missing7-totem-lines"
_RAVENOUS = re.compile(r"^Your Totems apply Ravenous on Hit for (\d+(?:\.\d+)?) seconds$", re.I)
_TOTEM_SAFE = re.compile(r"^Your Totems cannot die if they have been Summoned Recently$", re.I)
TOTEM_EXPLODE = re.compile(r"^(?:Enemies|Targets) killed by your Melee Totems have a (\d+(?:\.\d+)?)% chance to Explode, dealing "
                           r"(\d+(?:\.\d+)?)% of their maximum Life as Fire Damage$", re.I)
RAVENOUS_MORE = 100.0


def totem_hits(build, texts: Iterable[str], found: Iterable, main, deaths_of, forbidden: set[str] = frozenset()) -> tuple[float, str]:
    """(your totems' landed Hits a second on average, how): a totem main's (build.m7_totem_hits, Conditions), and each skill the
    totems beside the main use, at its own rate x how many of that group's totems are up (side_totems). (0.0, "") without a
    Ravenous line. `deaths_of(out)` fills assumptions.totem_deaths' readings.
    (TRAIN193A, real PoB, an UNDERCOUNT to 0) They were read off the side rows, which name a group by its gem: the gem is the
    totem (Shockwave Totem, Dark Effigy, Ancestral Warrior Totem), its row the placing of it, and what Hits is another skill of the
    group (Shockwave Slam, Vile Effusion, the socketed Slam: the bridge's byTotem), so no totem ever counted."""
    if RAVENOUS_ENTRY in forbidden or not any(_RAVENOUS.match(str(t).strip()) for t in texts or ()):
        return 0.0, ""
    from builder.search import models

    hits = number(getattr(build, "m7_totem_hits", 0.0))
    parts = [f"your main skill's totems {hits:.2f}/s"] if hits > 0 else []
    by_totem = {(e.get("group"), e.get("name")) for e in build.call("activeSkills")["skills"]
                if e.get("byTotem") and not e.get("disabled")}
    own = main.group if main is not None else None
    spots = [(g["index"], n) for g in build.groups() if g.get("enabled") is not False and g["index"] != own
             for n, s in enumerate(g.get("skills") or [], 1) if (g["index"], s.get("name")) in by_totem]
    if not spots:
        return hits, "; ".join(parts)
    out: dict = {}
    deaths_of(out)
    limit = max((number(s.totem_limit) for s in found), default=0.0)
    for row in build.call("useRates", indices=[i for i, _ in spots], actives=[n for _, n in spots])["rates"]:
        placed = {name: r for name, r in (out.get("rows") or {}).items() if r.get("index") == row.get("index")}
        _share, held, _life, how = side_totems(placed, out.get("each"), out.get("away"), limit, models.press_choices(build))
        each = number(row.get("speed")) * models.hit_fraction(row)
        if held * each > 0:
            hits += held * each
            parts.append(f"{row.get('name')} {each:.2f}/s a totem x {held:.2f} up ({how})")
    return hits, "; ".join(parts)


def ravenous_mods(texts: Iterable[str], totem_hits: float, how: str = "", forbidden: set[str] = frozenset()
                  ) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Ravenous on the boss at your totems' landed Hits a second."""
    seconds = max((float(m.group(1)) for t in texts or () if (m := _RAVENOUS.match(str(t).strip()))), default=0.0)
    if seconds <= 0 or RAVENOUS_ENTRY in forbidden:
        return [], []
    up = 1 - math.exp(-seconds * max(totem_hits, 0.0))
    mods = [raw_mod("MaxLifeLeechRate", "MORE", RAVENOUS_MORE * up, tag="Ravenous")] if up > 0 else []
    return mods, [{"label": "Ravenous on the boss: 100% more Life Leeched*", "entry": RAVENOUS_ENTRY,
                   "value": f"{up:.0%} of the fight", "confidence": "MEDIUM",
                   "basis": f"your totems land {totem_hits:.2f} Hits a second, each applying it for {seconds:g} s"
                   + (f": {how}" if how else "")
                   if totem_hits > 0 else "no totem of the build Hits the boss: 0",
                   "play": "Keep a totem up that Hits the boss: your own Hits then Leech twice the Life"}]


def safe_totem_deaths(texts: Iterable[str], rate: float, forbidden: set[str] = frozenset()) -> float:
    """One totem's deaths a second with Hinekora's Protection: none in its first 4 s."""
    if RAVENOUS_ENTRY in forbidden or not any(_TOTEM_SAFE.match(str(t).strip()) for t in texts or ()):
        return rate
    return min(rate, 1 / 4.0)


def totem_explode_model(texts: Iterable[str], melee_totem: bool, near: tuple[float, float, str], add_life: float,
                        fire_resist: float, forbidden: set[str] = frozenset()) -> tuple[float, list[dict]]:
    """(DPS on the boss, notes) of adds your Melee Totems kill exploding beside it. `near`: (add kills a second near the boss,
    their share, how); `add_life`: an add's Life."""
    each = sum(float(m.group(1)) / 100 * float(m.group(2)) / 100 for t in texts or ()
               if (m := TOTEM_EXPLODE.match(str(t).strip())))
    if each <= 0 or RAVENOUS_ENTRY in forbidden:
        return 0.0, []
    dps = max(near[0], 0.0) * each * max(add_life, 0.0) * (1 - min(fire_resist, 100.0) / 100) if melee_totem else 0.0
    why = (f"{near[0]:.3f} adds a second die near it ({near[2]}), each worth {each:.1%} of its {add_life:,.0f} Life on average, "
           f"less {fire_resist:g}% Fire Resistance" if melee_totem else
           "the main skill isn't a Melee totem's, so none of the kills are read as a totem's: 0")
    return dps, [{"label": "Adds killed by your Melee Totems explode*", "entry": RAVENOUS_ENTRY, "value": f"{dps:,.0f} DPS",
                  "confidence": "LOW", "basis": why, "play": "Kill the boss's adds beside it" if dps > 0 else ""}]


# ---------------------------------------------------------------------------------------------------------------------
# 13. Three item lines nothing read (UNDERCOUNTS)
# - Bluetongue: "Insufficient Mana doesn't prevent your Sword Skills": the Mana cost cap held a Sword main skill to what the
#   Mana pays for, as any other. A use still takes the Mana there is (the text's "insufficient Mana"), so the full pace runs
#   and the share of its Mana really paid is income / cost (published as Atmospheric Mana's is). A triggered main skill keeps
#   the cap: whether a trigger is "your Sword Skill" is UNVERIFIED (an UNDERCOUNT if it is).
# - coin "of Runic Meridians": "+2% to all Elemental Resistances per Rune in your Equipment": the augments named Runes in the
#   worn items' sockets (KeywordPopups Rune: "Augments of Kalguuran origin"; Soul Cores and Idols aren't). A Legacy whose
#   name holds no "Rune" isn't counted (LOW: its class isn't read here).
# - Runeforged Fists of Stone's "Has +1 to maximum Runic Ward per 2 player levels": stonefist.PER_LEVEL now takes it.
SWORD_FREE_ENTRY = "model-missing7-item-lines"
_SWORD_FREE = re.compile(r"^Insufficient Mana doesn't prevent your Sword Skills$", re.I)
_RES_PER_RUNE = re.compile(r"^\+(\d+(?:\.\d+)?)% to all Elemental Resistances per Rune in your Equipment$", re.I)


def sword_mana(texts: Iterable[str], tags: Iterable[str], triggered: bool, income: float, spend: float,
               forbidden: set[str] = frozenset()) -> tuple[float, float, str]:
    """(the Mana income a second to give the cost cap, the share of the main skill's Mana really paid, how) with Bluetongue;
    (0, 1, "") where it changes nothing. `income` / `spend`: Mana a second at the full pace."""
    if (SWORD_FREE_ENTRY in forbidden or triggered or spend <= income or "sword" not in {str(t).lower() for t in tags or ()}
            or not any(_SWORD_FREE.match(str(t).strip()) for t in texts or ())):
        return 0.0, 1.0, ""
    paid = max(income, 0.0) / spend
    return spend, paid, (f"insufficient Mana doesn't prevent your Sword Skills (Bluetongue): the full pace runs, its Mana "
                         f"{paid:.0%} paid")


def worn_runes(build) -> int:
    """The Runes socketed in the worn items (their "Rune:" lines naming a Rune)."""
    total = 0
    for option in (getattr(build, "equipped", None) or {}).values():
        for row in str(getattr(option, "raw", "") or "").splitlines():
            if row.strip().startswith("Rune:") and "rune" in row.split(":", 1)[1].lower():
                total += 1
    return total


def rune_resistance_mods(texts: Iterable[str], runes: int, forbidden: set[str] = frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of the coin "of Runic Meridians" at the build's `runes`."""
    each = sum(float(m.group(1)) for t in texts or () if (m := _RES_PER_RUNE.match(str(t).strip())))
    if each <= 0 or SWORD_FREE_ENTRY in forbidden:
        return [], []
    return ([line("+1% to all Elemental Resistances", each * runes)] if runes > 0 else []), [{
        "label": "Elemental Resistances per Rune*", "entry": SWORD_FREE_ENTRY, "value": f"+{each * runes:g}%",
        "basis": f"{runes} Runes in your equipment, {each:g}% each", "confidence": "MEDIUM"}]


# ---------------------------------------------------------------------------------------------------------------------
# 14. The coin "of Perfect Crime" (new in 1.0.1, AssassinCoinPerfectCrime1; an UNDERCOUNT to 0): "(10-12)% of Damage from Hits
# is taken from your nearest Shade's Life before you". The tree node of that name (20%) has a model of its own, which asks for
# the node and counts Scapegoat's Shades (preview.infiltrator.perfect_crime_model); a coin was read by nothing.
# Share of the boss's Hits a Shade is there to take: the Shades you keep up (build.shades_alive), each living its duration or
# until the soak has used up its Life, whichever is sooner; 1 - e^-(Shades up on average) (Shades made at random times: the
# lower reading beside evenly spaced ones). Given to PoB as less Damage taken from Hits, as the node's is; part-time below 1,
# so the defence floors leave it off. With the node too, both soak: the coin's own part only is given here, and the node's
# faster wear isn't taken off the Shades (LOW, a small OVERCOUNT with both).
SHADE_COIN_ENTRY = "model-missing7-shade-soak-coin"
SHADE_COIN_FLOOR_KEY = "_m7_shade_coin"
# (the node's own line says 20%: preview.infiltrator reads that one, so this pattern takes only 10% to 19%)
SHADE_COIN = re.compile(r"^(1\d(?:\.\d+)?)% of Damage from Hits is taken from your nearest Shade's Life before you$", re.I)


def shade_coin_mods(texts: Iterable[str], shades: tuple[float, str] | None, life: float, seconds: float, taken: float,
                    rate: float, in_floors: bool = False, forbidden: set[str] = frozenset()
                    ) -> tuple[list[dict], float, list[dict]]:
    """(mods, the share of the boss's Hits soaked when below 1, notes). `shades`: build.shades_alive; `life` / `seconds`: a
    Shade's Life and duration; `taken`: an average landed Hit after your mitigation; `rate`: landed Hits a second."""
    pct = sum(float(m.group(1)) for t in texts or () if (m := SHADE_COIN.match(str(t).strip())))
    if pct <= 0 or SHADE_COIN_ENTRY in forbidden:
        return [], 0.0, []
    held = number((shades or (0.0,))[0])
    soak = pct / 100 * max(taken, 0.0)
    lives = seconds
    if held > 0 and soak > 0 and rate > 0 and life > 0:
        lives = min(seconds, math.ceil(life / soak - 1e-9) / rate)
        if math.isfinite(seconds):  # (Shades that last until killed: held stays as published, at most the limit; LOW)
            held *= lives / seconds if seconds > 0 else 0.0
    up = 1 - math.exp(-held) if held > 0 else 0.0
    mods = [line("1% less Damage taken from Hits", pct * up, tag="ShadeCoin")] if up > 0 and not in_floors else []
    return mods, up, [{"label": f"{pct:g}% of Hits to your nearest Shade*", "entry": SHADE_COIN_ENTRY,
                       "value": f"{pct * up:.1f}% less on average", "confidence": "LOW",
                       "basis": (f"a Shade up for {up:.0%} of the boss's Hits ({held:.2f} on average, each living {lives:.1f} s)"
                                 if up > 0 else "the build makes no Shade: 0"),
                       "play": "Keep a Shade near you" if up > 0 else ""}]


def shade_coin_for(build, texts: Iterable[str], stats: dict, in_floors: bool, forbidden: set[str]
                   ) -> tuple[list[dict], float, list[dict]]:
    """shade_coin_mods on the build's own Shades and the boss's Hits; nothing is read without the line."""
    if not any(SHADE_COIN.match(str(t).strip()) for t in texts or ()):
        return [], 0.0, []
    from builder.preview import duplicity, infiltrator, stealth
    from builder.search import boss_hits, r10_gemr1

    read = {**stats, **build.call("stats", fields=[f"{t}TakenHit" for t in boss_hits.TYPES] + ["enemySkillTime"])}
    life = (infiltrator.SHADE_LIFE * (1 + number(stealth.ambush_inputs(build)["shade_life"]) / 100)
            * number(r10_gemr1.resilient_shades_life(build)[0]))
    return shade_coin_mods(texts, getattr(build, "shades_alive", None), life, number(stealth.shade_inputs(build)[0]),
                           number(boss_hits.type_taken(read)), number(duplicity.boss_hit_rate(read)[0]), in_floors, forbidden)


PART_TIME_KEYS = (*PART_TIME_KEYS, SHADE_COIN_FLOOR_KEY)


# ---------------------------------------------------------------------------------------------------------------------
# 15. "... while you have a Totem" with the totem beside the main skill (UNDERCOUNTS to 0). PoB turns its condition HaveTotem
# on only while the MAIN skill is a totem, else by a box (ConfigOptions conditionHaveTotem) that nothing here ticked. So a
# Slam build with a Shockwave Totem beside it got nothing from any such line (the wording's stats in game 27643583, from
# everything.tsv, all stats named *_while_totem_active: Area of Effect, Attack Speed, Damage, Damage as Extra Fire / Cold /
# Lightning, Life Regeneration, Chaos and Elemental Resistances and their maximum, Armour from Boots and against Elemental
# Damage, the Critical Damage Bonus of Hits against you, Shock / Chill / Ignite duration and Slowing Potency on you).
# - The share: each totem skill beside the main keeps one totem up (models.totem_deaths' convention). It lives its Totem
#   Duration or until the boss's Hits destroy it (assumptions.totem_deaths), and comes back at the rate the build places it
#   (conditions.totem_placement_rate: its cooldown, the search's chosen presses, else once per Totem Duration). Up =
#   placements x how long one lives, at most 1; several skills as independent. A totem the boss kills early is NOT taken as
#   re-placed at once, since no press is charged for that: the lower reading.
# - Part-time below 1: the box is weighed at its share and off in the defence floors, as every other box.
# - Wooden Wall ("20% of Damage from Hits is taken from your nearest Totem's Life before you"): PoB's Total Totem Life is the
#   weakest such totem's Life ("nearest" isn't known: the lower reading).
# - "Gain 3 Rage when you summon a Totem": the same totems' placements (conditions.event_rates), 0 before.
# - Fortified Location ("per Summoned Totem in your Presence"): PoB counts the main totem's limit, so 0 with another main
#   skill. Here the average number up, held near you, on the main skill (a totem's own Attacks have PoB's count).
HAVE_TOTEM_ENTRY = "model-missing7-side-totem"
HAVE_TOTEM_KEY = "_m7_side_totems"
PER_TOTEM_FLOOR_KEY = "_m7_per_totem"
HAVE_TOTEM = re.compile(r"\bwhile you have a Totem\b|\bnearest Totem's Life before you\b|"
                        r"\bper Summoned Totem in your Presence\b", re.I)
_PER_TOTEM = re.compile(r"^(\d+(?:\.\d+)?)% increased (Attack Damage|Armour and Evasion Rating) per Summoned Totem in your "
                        r"Presence$", re.I)


def side_totems(rows: dict | None, deaths: dict | None, away: dict | None, limit: float, choices: dict | None = None
                ) -> tuple[float, float, float, str]:
    """(share of the fight a totem beside the main skill is up, how many are up on average, the weakest one's Life, how).
    `rows`: {totem skill: its useRates row}; `deaths` / `away`: {totem skill: its deaths a second while always re-placed, and
    those that are only the boss walking off}; `limit`: the shared Totem Limit; `choices`: the search's presses."""
    from builder.search import conditions

    none_up, held, lives, parts = 1.0, 0.0, [], []
    for name, row in (rows or {}).items():
        dies = number((deaths or {}).get(name)) - number((away or {}).get(name))
        placed, how, _low = conditions.totem_placement_rate(row, choices)
        up = min(placed / dies, 1.0) if dies > 0 and placed > 0 else 0.0
        parts.append(f"{name} up {up:.0%} (placed {how}" + (f"; one lives {1 / dies:.1f} s)" if dies > 0 else ")"))
        if up > 0:
            none_up, held = none_up * (1 - up), held + up
            if number(row.get("totemLife")) > 0:
                lives.append(number(row["totemLife"]))
    if not parts:
        return 0.0, 0.0, 0.0, "the build has no totem beside its main skill: 0"
    return 1 - none_up, min(held, max(number(limit), 1.0)), min(lives, default=0.0), "; ".join(parts)


def side_totems_for(build, texts: Iterable[str], found: Iterable, main, deaths_of, forbidden: set[str] = frozenset()
                    ) -> tuple[float, float, float, str] | None:
    """side_totems of the build, or None without such a line, or where the main skill is itself a totem (PoB counts it).
    `deaths_of(out)` fills assumptions.totem_deaths' readings."""
    if main is None or HAVE_TOTEM_ENTRY in forbidden or not any(HAVE_TOTEM.search(str(t)) for t in texts or ()):
        return None
    summoners = [s for s in found if s.totem_limit > 0]
    if any(s.group == main.group for s in summoners):
        return None
    from builder.search import models

    out: dict = {}
    deaths_of(out)
    return side_totems(out.get("rows"), out.get("each"), out.get("away"), max((s.totem_limit for s in summoners), default=0.0),
                       models.press_choices(build))


def per_totem_mods(texts: Iterable[str], totems: tuple[float, float, float, str] | None, main_name: str | None,
                   in_floors: bool = False, forbidden: set[str] = frozenset()) -> tuple[list[dict], float, list[dict]]:
    """(mods, the share up when the defence part is part-time, notes) of Fortified Location with a totem beside the main."""
    found = [m for t in texts or () if (m := _PER_TOTEM.match(str(t).strip()))]
    if not found or not totems or HAVE_TOTEM_ENTRY in forbidden:
        return [], 0.0, []
    share, held, _life, how = totems
    attack = sum(float(m.group(1)) for m in found if m.group(2).lower() == "attack damage")
    armour = sum(float(m.group(1)) for m in found if m.group(2).lower() != "attack damage")
    part = 0 < share < 1 and armour > 0
    mods = []
    if held > 0 and attack > 0:
        mods.append(line("1% increased Attack Damage", attack * held, skill=main_name))
    if held > 0 and armour > 0 and not (part and in_floors):
        mods.append(line("1% increased Armour and Evasion Rating", armour * held))
    return mods, share if part else 0.0, [{
        "label": "Per Summoned Totem in your Presence*", "entry": HAVE_TOTEM_ENTRY, "confidence": "MEDIUM-LOW",
        "value": f"+{attack * held:.0f}% Attack Damage, +{armour * held:.0f}% Armour and Evasion Rating",
        "basis": f"{held:.2f} totems up on average: {how}",
        "play": "Place your totems near you: they count only in your Presence" if held > 0 else ""}]


PART_TIME_KEYS = (*PART_TIME_KEYS, PER_TOTEM_FLOOR_KEY)


# ---------------------------------------------------------------------------------------------------------------------
# 16. The coin "of Pyromantic Pact" (new in 1.0.1, AssassinCoinPyromanticPact1; an UNDERCOUNT to 0): "Non-Channelling Spells
# Gain 1% of Damage as extra Fire damage for each 100 current Mana you have" and "Non-Channelling Spells cost an additional 2%
# of your maximum Mana" (non_skill_base_all_damage_%_to_gain_as_fire_with_non_channelling_spells_per_100_current_mana 1,
# base_mana_cost_+_with_non_channelling_spells_%_maximum_mana 2). The ascendancy's own skill, 4% and dearer, is pact10.py's.
# - The cost can't be switched off (the coin is on the weapon), so it always goes to PoB on the main skill, whatever Mana is
#   left: nothing here flips from one pass to the next.
# - Current Mana, from the build's whole Mana income (recovery.refill_rate) against what the main skill spends:
#   the income covers it: full, less half of what one cast takes until it is refilled;
#   it doesn't: Mana falls in a straight line from full to empty, then stays there; averaged over the fight's length.
# - Caveats: side Spells pay the extra cost too, not charged here (LOW, an OVERCOUNT of the Mana left); Mana that Hits take
#   (Mind over Matter) isn't read (LOW, the same way); a Channelling or Attack main skill gets nothing from it.
MANA_COIN_ENTRY = "model-missing7-mana-fire-coin"
MANA_COIN_TAG = "M7ManaFireCoin"
MANA_COIN = re.compile(r"^Non-Channelling Spells Gain (\d+(?:\.\d+)?)% of Damage as extra Fire damage for each 100 current "
                       r"Mana you have$", re.I)
MANA_COIN_COST = re.compile(r"^Non-Channelling Spells cost an additional (\d+(?:\.\d+)?)% of your maximum Mana$", re.I)


def mana_held(pool: float, income: float, spent: float, casts: float, fight: float) -> tuple[float, str]:
    """(the average Mana you hold over the fight, how): `spent` Mana a second by `casts` uses a second, `income` a second."""
    if pool <= 0:
        return 0.0, "no Mana"
    if spent <= 0 or casts <= 0:
        return pool, "nothing spends it: full"
    if income >= spent:
        return max(pool - spent / casts * (spent / income) / 2, 0.0), (
            f"{income:,.0f} Mana a second covers the {spent:,.0f} spent: full but for the cast being refilled")
    dry = pool / (spent - income)
    if fight <= 0 or fight >= dry:
        share = dry / fight / 2 if fight > 0 else 0.0
        return pool * share, (f"{income:,.0f} Mana a second against {spent:,.0f} spent: empty after {dry:.0f} s of the "
                              f"{fight:.0f} s fight")
    return pool - (spent - income) * fight / 2, (f"{income:,.0f} Mana a second against {spent:,.0f} spent: falling all "
                                                 f"through the {fight:.0f} s fight")


def mana_coin_mods(texts: Iterable[str], main_name: str | None, spell: bool, pool: float, income: float, spent: float,
                   casts: float, fight: float, counted: bool, forbidden: set[str] = frozenset()
                   ) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of the coin. `spent`: PoB's Mana a second of the main skill, with the coin's own cost in it when
    `counted` (its last pass gave it to PoB)."""
    texts = [str(t).strip() for t in texts or ()]
    each = sum(float(m.group(1)) for t in texts if (m := MANA_COIN.match(t)))
    more = sum(float(m.group(1)) for t in texts if (m := MANA_COIN_COST.match(t))) / 100
    if each <= 0 or MANA_COIN_ENTRY in forbidden:
        return [], []
    note = {"label": "Fire damage from your current Mana (coin of Pyromantic Pact)*", "entry": MANA_COIN_ENTRY}
    if not (main_name and spell and pool > 0 and casts > 0):
        return [], [{**note, "value": 0, "confidence": "HIGH", "basis": "the main skill isn't a non-Channelling Spell: 0"}]
    held, how = mana_held(pool, income, spent + (0.0 if counted else casts * more * pool), casts, fight)
    fire = each * held / 100
    mods = [raw_mod("ManaCost", "BASE", more * pool, main_name, tag=MANA_COIN_TAG)] if more > 0 else []
    if fire > 0:
        mods.append(raw_mod("DamageGainAsFire", "BASE", fire, main_name, tag=MANA_COIN_TAG))
    return mods, [{**note, "value": f"{fire:.1f}% of Damage as extra Fire", "confidence": "MEDIUM-LOW",
                   "basis": f"{held:,.0f} Mana held on average of {pool:,.0f}: {how}; {main_name} costs {more * pool:,.0f} more a cast",
                   "play": "Keep your Mana high: the Fire damage follows the Mana you hold"}]


def mana_coin_for(build, texts: Iterable[str], main_name: str | None, types: Iterable[str], last_mods: Iterable[dict] | None,
                  share_of, forbidden: set[str] = frozenset()) -> tuple[list[dict], list[dict]]:
    """mana_coin_mods on the build's own Mana; nothing is read without the line. `share_of()`: the main skill's share of the
    fight, whose casts alone spend Mana (its cut for a short Mana pool left out: mana_held works that out itself)."""
    if not any(MANA_COIN.match(str(t).strip()) for t in texts or ()):
        return [], []
    from builder.search import flasks, objective, recovery

    added = getattr(build, "added_stats", None)
    seen = {**build.call("stats", fields=sorted(set(objective.RECOVERY_INPUTS) | {
        "Mana", "ManaUnreserved", "ManaRegenRecovery", "ManaPerSecondCost", "Speed"})), **(added() if callable(added) else {})}
    types, share = set(types or ()), number(share_of())
    return mana_coin_mods(texts, main_name, "Spell" in types and "Channel" not in types,
                          number(seen.get("ManaUnreserved")) or number(seen.get("Mana")), recovery.refill_rate(seen, "Mana")[0],
                          number(seen.get("ManaPerSecondCost")) * share, number(seen.get("Speed")) * share,
                          number(flasks.fight_length(build)[0]),
                          any(m.get("tag") == MANA_COIN_TAG for m in last_mods or ()), forbidden)


def cost_without(build, last_mods: list[dict] | None, tag: str, cost: float) -> float:
    """PoB's Mana a second of the main skill without what a model of `tag` gave it in the last pass (`cost`: with it). The
    Pyromantic Pact skill's model read its own extra cost back as the build's and added it again (an UNDERCOUNT)."""
    mods = list(last_mods or ())
    own = [m for m in mods if m.get("tag") != tag]
    if len(own) == len(mods):
        return cost
    try:
        return number(build.call("setAssumptions", mods=own, fields=["ManaPerSecondCost"])["stats"].get("ManaPerSecondCost"))
    finally:
        build.call("setAssumptions", mods=mods, fields=[])
