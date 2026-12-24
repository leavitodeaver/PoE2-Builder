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
