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
    """(the share of the fight any of Soul Mantle's curses is on you, how) from the totems that die a second."""
    from builder.search import recovery

    lines = [str(t).strip() for t in texts or ()]
    if any(recovery.CURSE_IMMUNE.match(t) for t in lines):
        return 0.0, "you're immune to Curses"
    if not any(recovery.SOUL_MANTLE.match(t) for t in lines) or number(deaths) <= 0:
        return 0.0, "nothing in the build Curses you"
    longer = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                 for t in lines if (m := recovery.CURSE_DURATION_ON_YOU.match(t)))
    seconds = recovery.SOUL_CURSE_SECONDS * max(1 + longer / 100, 0.0)
    share = 1 - math.exp(-number(deaths) * seconds)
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


def own_rage_mods(build) -> list[dict]:
    """[PoB's Condition:CanGainRage] where such a row was found (the evidence, a round behind): its Rage then reaches PoB's
    damage also where PoB doesn't map the stat."""
    return [raw_mod("Condition:CanGainRage", "FLAG", 1, tag=OWN_RAGE_TAG)] if getattr(build, "m7_own_rage", None) else []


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
