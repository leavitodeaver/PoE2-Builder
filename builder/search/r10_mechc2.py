"""R10 MECHCB1 (MECH-C2: charges, buffs, resources, banners): the 1.0 rules of this lane's queue rows, as pure helpers.

Every 1.0 number here comes from the 1.0.0 patch notes (C:/PROJECTS/PoE2 Builder/scratch/manager/research/patchnotes/
1.0.0.md, cited "1.0.0 line N") or, where the notes give none, poe2db's datamined 1.0 entry ("poe2db 1.0, <date>,
provisional"), ONE named constant per number so the 11 Dec game-file export replaces it in one place. Callers ask
builder.rules10.on() and keep the 0.5 reading in the else (imported 0.5 builds, regression tests).
"""
from __future__ import annotations

import os
import re
from collections import ChainMap

from builder import rules10
from builder.search.traced import Traced

# ---- Pinnacle of Power (Adonia's Ego's granted skill) ------------------------------------------------------------------
# 1.0.0 line 369: "The Pinnacle of Power skill now has a base duration of 12 seconds (previously 5 seconds per power
# charge consumed)." So a press holds the buff 12 s x its Skill Effect Duration whatever the charges spent (0.5: 5 s a
# charge, 15 s a press at 3 charges: an OVERCOUNT of its uptime under 1.0). Still "can only be used while you have
# maximum Power Charges" and still a per-charge more-damage stat: the notes change neither (1.0.0 lines 368-369 are the
# item's whole entry), so a press still spends the maximum M.
PINNACLE_BASE_SECONDS_10 = 12.0  # (1.0.0 line 369)


def pinnacle_uptime(spent: float, most: float, per_charge_s: float, scale: float) -> tuple[float, float]:
    """(uptime share, seconds a press holds the buff) for Pinnacle of Power. `spent`: Power Charges a second it spends;
    `most`: the maximum it spends a press; `per_charge_s`: 0.5's seconds a charge (its level stat); `scale`: its Skill
    Effect Duration multiplier. 1.0: presses (spent / most) x 12 s x scale; 0.5: spent x per_charge_s x scale."""
    if most < 1 or spent <= 0:
        return 0.0, 0.0
    if rules10.on():
        hold = PINNACLE_BASE_SECONDS_10 * scale
        return min(1.0, spent / most * hold), hold
    hold = per_charge_s * most * scale
    return min(1.0, spent * per_charge_s * scale), hold


# ---- Sanguine Tides (Blood Mage) ----------------------------------------------------------------------------------------
# 1.0.0 line 749: "The Sanguine Tides Ascendancy Passive Skill has been reworked. It now requires the Vitality Siphon
# Passive Skill, and grants the Blood Reservoir Skill. While active, this skill stores blood equal to a percentage of the
# life you recover from Leech. Using this Skill violently expels the stored blood, damaging enemies around you for a short
# duration." The 0.5 node (Life spent fills Life Flask charges, a full flask's charges consumed on Hit for % of damage as
# extra Physical: models.sanguine_model) is gone, but our tree data is still 0.5's until the 11 Dec export, so its lines
# still match the ledger's sanguine-tides entry: under 1.0 sanguine_model counts nothing (an OVERCOUNT taken away). The
# new Blood Reservoir skill (damage from blood stored out of Leech) is not modelled here yet: WAITS-1.0-DATA (its stats).
SANGUINE_TIDES_10_NOTE = {
    "label": "Sanguine Tides (1.0)", "value": "not counted",
    "basis": ("reworked in 1.0 (1.0.0 line 749): the 0.5 node's Life Flask charges and extra Physical read as gone; it now "
              "grants Blood Reservoir (blood stored from Leech, released around you): counted on its own row from "
              "poe2db's provisional 1.0 numbers (blood_reservoir_model)"),
    "confidence": ("MEDIUM (the patch note's 'reworked ... now grants'; poe2db's page still shows the 0.5 lines, no 1.0 "
                   "stat block: UNVERIFIED that they're gone, AUDIT66 A66-3)")}


def sanguine_tides_10_note(kept: list[dict]) -> dict:
    """SANGUINE_TIDES_10_NOTE with the 0.5 model's own result (`kept`: models._sanguine_05's notes) as the row "if 1.0
    keeps the 0.5 lines beside Blood Reservoir" (AUDIT66 A66-3, CLAUDE.md rule 5: a labelled assumption, not a drop)."""
    row = next((f"{n.get('value')} ({n.get('label')})" for n in kept), "nothing (the 0.5 model counts none here)")
    return {**SANGUINE_TIDES_10_NOTE, "row": f"if 1.0 keeps the 0.5 lines beside Blood Reservoir: {row}"}


# ---- Bypassing a cooldown restarts it ----------------------------------------------------------------------------------
# 1.0.0 line 855: "Bypassing a skill's cooldown now also restarts its cooldown." In 0.5 a bypass (a use paid with a
# charge, or Rage with Enraged Warcry, while the skill is on cooldown) left the running cooldown alone, so the cooldown's
# own uses went on and the bypasses ADDED to them (conditions.bypass_mods: e more uses a second on top of the plain rate
# p). In 1.0 each bypass starts the cooldown again, so a cooldown use comes only after a full cooldown with no bypass in
# it. HEADLINE (MEDIUM-LOW): the spare charges arrive at random (the Poisson refresh model the charge code uses) at e a
# second, each spent at once (the skill is always on cooldown between uses: a cooldown use fires the moment it's ready),
# so the time between uses is min(cooldown, the wait for a spare charge): mean (1 - e^(-e x c)) / e with c = 1 / p, and
# the uses a second r = e / (1 - e^(-e / p)), the added uses r - p (at most e: e.g. e = p adds 0.58 p, not p). The charges
# spent stay e a second. ROW: evenly spaced spares (one every 1 / e s): r = max(p, e), the added uses max(0, e - p).
def bypass_restart_added(e: float, plain: float) -> float:
    """Uses a second a bypass at `e` a second adds above the cooldown rate `plain` (1.0.0 line 855: a bypass restarts
    the cooldown). Under POE2_RULES=0.5 the 0.5 reading: e (the bypasses simply add)."""
    if e <= 0:
        return 0.0
    if not rules10.on() or plain <= 0:
        return e
    import math
    return max(0.0, e / -math.expm1(-e / plain) - plain)


def bypass_restart_even(e: float, plain: float) -> float:
    """The evenly-spaced row of bypass_restart_added: max(0, e - plain) under 1.0, e under 0.5."""
    return max(0.0, e - plain) if rules10.on() and plain > 0 else max(e, 0.0)


# ---- Arcane Surge --------------------------------------------------------------------------------------------------------
# 1.0.0 line 554: "The Arcane Surge Buff now lasts for 8 seconds (previously 4)" (every source that names no duration:
# conditions.ARCANE_SURGE_DURATION, 0.5's KeywordPopups "lasts for 4 seconds by default"). 1.0.0 line 1176, the Arcane
# Surge support: "after spending 40% of your maximum Mana on Supported Skills (previously 100% ...) ... for the default
# duration of 8 seconds (previously 10)" (0.5: support_arcane_surge_gain_buff_on_%_of_maximum_mana_use_threshold 100,
# support_arcane_surge_base_duration_ms 10000 at its one level, PoB sup_int.lua 614-615).
ARCANE_SURGE_SECONDS_10 = 8.0  # (1.0.0 lines 554, 1176)
ARCANE_SURGE_SUPPORT_PCT_10 = 40.0  # (1.0.0 line 1176)


def arcane_surge_default_s(old: float) -> float:
    """Arcane Surge's default duration: 8 s under 1.0, `old` (0.5's 4 s) under POE2_RULES=0.5."""
    return ARCANE_SURGE_SECONDS_10 if rules10.on() else old


def arcane_surge_support(pct: float, seconds: float) -> tuple[float, float]:
    """(threshold % of maximum Mana, seconds) of the Arcane Surge support: 1.0's (40, 8), or the gem data's under 0.5."""
    return (ARCANE_SURGE_SUPPORT_PCT_10, ARCANE_SURGE_SECONDS_10) if rules10.on() else (pct, seconds)


# ---- Cooldowns removed: Flameblast, Eye of Winter, Snap, Lightning Conduit ----------------------------------------------
# 1.0.0 line 930: "The following skills have had their Cooldown removed: Flameblast, Eye of Winter, Snap, and Lightning
# Conduit." Our PoB data is 0.5's (Flameblast 10 s, Eye of Winter 10 s, Lightning Conduit 8 s, Snap 4 s), and PoB caps
# a main skill's speed at one use a cooldown (CalcOffence 3005-3008): an UNDERCOUNT of these mains under 1.0. Under
# rules10.on() the MAIN skill's cooldown is set to 0 with PoB's own path for a skill with no cooldown wait
# (CooldownRecovery OVERRIDE 0, as its "Ignore Warcry Cooldowns"; CalcOffence calcSkillCooldown 411-419), so its speed is
# its cast / channel rate. As a SIDE skill each keeps its 0.5 cooldown cadence in PoB (its presses there are the lower
# reading: a 1.0 player can press it at least that often; more is the play's, said). Their other 1.0 changes (cast times,
# damage: 1.0.0 lines 935, 940, 944) are not this row's. Snap's Remnants (assumptions.REMNANT_SOURCES, remnant_presses)
# keep 0.5's one cast per cooldown x Cooldown Recovery as the LOWER reading where Snap isn't a pressed side group; where
# it is, its Remnants come at the press model's own rate (MODEL15: assumptions.snap_press_rate / with_snap_press, the
# search's chosen press rate; was OPEN).
COOLDOWN_REMOVED_10 = ("Flameblast", "Eye of Winter", "Snap", "Lightning Conduit")  # (1.0.0 line 930)
COOLDOWN_REMOVED_TAG = "R10CooldownRemoved"


# (AUDIT66 A66-20) Their other 1.0 lines, NOT in this change: the train takes it only together with them (the manager's
# TRAIN binding, 8 Dec 20:47). Without them the three below score 0.5's cast time and damage with no cooldown (OVER).
COOLDOWN_REMOVED_OTHERS = {
    "Eye of Winter": "Its 1.0 damage and shard rate (1.0.0 line 935) are MECHBB1's row, applied beside this one",
    "Lightning Conduit": "Its 1.0 2.4 s cast and lower damage (1.0.0 line 940) are MECHBC1's row, applied beside this one",
    "Snap": "Its 1.0 0.75 s cast and the lost 50% more against Unique enemies (1.0.0 line 944) are MECHBC1's row, "
            "applied beside this one",
    "Flameblast": "No other 1.0 base change in the notes (checked: 1.0.0.md lines 656, 930)"}


def cooldown_removed_mods(main: str | None) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the main skill's cooldown set to 0 under 1.0 when it is one of COOLDOWN_REMOVED_10."""
    if not rules10.on() or main not in COOLDOWN_REMOVED_10:
        return [], []
    from builder.search import models
    return [models.raw_mod("CooldownRecovery", "OVERRIDE", 0, skill=main, tag=COOLDOWN_REMOVED_TAG)], [{
        "label": f"{main}: no cooldown in 1.0", "value": "its speed is its cast rate",
        "basis": ("1.0.0 line 930: Flameblast, Eye of Winter, Snap and Lightning Conduit had their cooldown removed; "
                  "our 0.5 data still holds one, so it is set to 0 for the main skill (as a side skill each keeps its "
                  "0.5 cadence, the lower reading). "
                  + COOLDOWN_REMOVED_OTHERS.get(main, "")),
        "confidence": "HIGH (the patch note)"}]



# ---- Infusions collected wherever they fall: Living Bomb, Frost Bomb, Orb of Storms --------------------------------------
# 1.0.0 line 929: "Infusions generated with Living Bomb, Frost Bomb and Orb of Storms are now automatically collected by
# the caster, no matter how far away they are." assumptions.BOSS_SPOT_INFUSIONS (MECHC33, R26-35) left Living Bomb's and
# Frost Bomb's Remnants uncollected while you stand still at range (they appear at the boss): under 1.0 they are
# collected. Snap's and Siphon Elements' stay in that rule (the line names only the three; whether theirs changed is
# UNVERIFIED: the note is silent, so the 0.5 reading stands). Orb of Storms was never in it (its Orb can sit at your feet).
AUTO_COLLECTED_INFUSIONS_10 = ("Living Bomb", "Frost Bomb", "Orb of Storms")  # (1.0.0 line 929)


def out_of_reach_infusions(old: tuple[str, ...]) -> tuple[str, ...]:
    """The Infusion sources whose Remnants a ranged, standing-still build can't collect: under 1.0 without
    AUTO_COLLECTED_INFUSIONS_10; under 0.5 `old`."""
    return tuple(n for n in old if n not in AUTO_COLLECTED_INFUSIONS_10) if rules10.on() else tuple(old)


# ---- Rampage -------------------------------------------------------------------------------------------------------------
# 1.0.0 line 998: "Rampage: Now costs 4 rage per second (previously 5). Now deals approximately 6% more damage at all
# levels." conditions.RAGE_PER_SECOND holds 0.5's 5 Rage/s (a hand copy of PoB's RagePerMinute 300): read through
# rage_per_second. The damage: "approximately 6% more", one constant until the 11 Dec files give the levels' numbers
# (the main skill only: the line is the skill's own damage).
RAMPAGE_RAGE_PER_SECOND_10 = 4.0  # (1.0.0 line 998)
RAMPAGE_MORE_10 = 6.0  # (1.0.0 line 998, "approximately": PROVISIONAL until the 1.0 game files)
RAMPAGE = "Rampage"


def rage_per_second(name: str, table: dict[str, float]) -> float:
    """A channelled Rage spender's Rage a second: 1.0's Rampage 4, else `table`'s (conditions.RAGE_PER_SECOND)."""
    if name == RAMPAGE and rules10.on():
        return RAMPAGE_RAGE_PER_SECOND_10
    return table[name]


def rampage_mods(main: str | None) -> tuple[list[dict], list[dict]]:
    """(mods, notes): 1.0's ~6% more damage on Rampage as the main skill (none under 0.5 or for another main)."""
    from builder.search import models
    # (GAP4, 11 Dec) only while PoB's data is 0.5's (models.pob_data_05): the 1.0 PoB data overlay holds 1.0's damage
    # (checked: data/pob-data-1_0/game-27312575 act_str.lua Rampage level 20 baseMultiplier 3.27, vendor PoB 3.06: x1.069)
    if not rules10.on() or main != RAMPAGE or not models.pob_data_05():
        return [], []
    return [models.raw_mod("Damage", "MORE", RAMPAGE_MORE_10, skill=RAMPAGE, tag="R10Rampage")], [{
        "label": "Rampage: 1.0's damage*", "value": f"{RAMPAGE_MORE_10:g}% more Damage",
        "basis": ("1.0.0 line 998: 'approximately 6% more damage at all levels' over 0.5's gem data (and 4 Rage a second, "
                  "was 5); provisional until the 1.0 game files give each level's numbers"),
        "confidence": "MEDIUM (the patch note's 'approximately')"}]


# ---- Charges by the target's rarity: Boneshatter (Stun), Sniper's Mark (consume) ------------------------------------------
# 1.0.0 line 953: "Boneshatter: Now grants Endurance Charges when it Stuns Enemies. Stunning Normal and Magic Monsters
# grants 1 Endurance Charge, Rare Monsters grant 2 Endurance Charges, and Unique Monsters grant 3 Endurance Charges."
# 1.0.0 line 898: "Sniper's Mark: Now grants 1 Frenzy Charge when the Mark is consumed on a Normal or Magic monster, 2 when
# Consumed on a Rare monster, and 3 when Consumed on a Unique monster." The boss is a Unique (every preset), so 3 a
# Stun / a consume; the preset's adds (Normal / Magic / Rare) aren't stunned or marked here (the lone-boss reading).
# Boneshatter's Stuns: the main skill's HEAVY Stuns of the boss (models.heavy_stun_rate, from the build's own buildup).
# (RECHECK3D, 11 Dec 2026; RECHECK3C's helper, h_verdicts MECHCB1 33) The 1.0 game text settles the note's "Stuns": the
# 1.0 export's ActiveSkills boneshatter reads "[HeavyStun|Heavy Stunning] enemies creates a Shockwave ... and granting
# an [Charges|Endurance Charge], with higher [Rarity] monsters granting additional [Charges]" (the game data wins for
# the rule, the manager's ruling 11 Dec 10:00; the patch note's "Stuns" written down). Before: Heavy + Light Stuns
# (models.stun_rate), an OVERCOUNT by the Light Stun share. As a SIDE skill its Stuns aren't rated (they share the
# boss's one stun bar): 0, said. Sniper's Mark: the existing per-activation rate (conditions._charge_rate's "activates the mark" branch, the
# lower of crits and Mark uses) x 3.
CHARGES_PER_UNIQUE_10 = 3.0  # (1.0.0 lines 898, 953: a Unique monster)
BONESHATTER = "Boneshatter"


def boneshatter_charge_gains(kind: str, stats: dict) -> list[tuple[str, str, tuple[float, str]]]:
    """[(text, kind, (Endurance Charges a second, how))] for 1.0's Boneshatter as the main skill (none otherwise), in
    the shape conditions._charges_held's `found` takes."""
    if not rules10.on() or kind != "Endurance" or stats.get("_main_skill") != BONESHATTER:
        return []
    from builder.search import conditions, models
    heavy, how = models.heavy_stun_rate(stats)[:2]
    heavy, totem = conditions._totem_cut(heavy, stats)  # (MISSING6, an OVERCOUNT: a totem's Heavy Stuns give you no charge, as its hits)
    how += totem
    rate = CHARGES_PER_UNIQUE_10 * heavy
    return [("Boneshatter: Endurance Charges when it Heavy Stuns (1.0)", "Endurance", (rate, (
        f"the 1.0 gem text (ActiveSkills boneshatter: on Heavy Stunning; 1.0.0 line 953): {CHARGES_PER_UNIQUE_10:g} a "
        f"Heavy Stun of the boss (a Unique) x {heavy:.3f} Heavy Stuns/s ({how}); Light Stuns grant none")))]


def mark_consume_count() -> float:
    """Frenzy Charges a Sniper's Mark consume on the boss grants: 3 (a Unique) under 1.0, 1 under 0.5."""
    return CHARGES_PER_UNIQUE_10 if rules10.on() else 1.0


# ---- Remnants of Kalguur: a Remnant on Immobilising -----------------------------------------------------------------------
# 1.0.0 line 1045: "Remnants of Kalguur: Now has 50% chance to spawn a Remnant on Immobilising an Enemy (previously only
# when you Stunned an Enemy)." KeywordPopups Immobilised (game 26744644): "A target is immobilised if it cannot move, for
# example due to being [Frozen], [Pinned], [HeavyStun|Heavy Stunned], or [Electrocute|Electrocuted]." So under 1.0 its
# events are the boss's Freezes, Electrocutes, Pins and Heavy Stuns (models.immobilise_rate, from the build's own
# buildup), no longer Light Stuns (a Light Stun doesn't stop movement; the 0.5 reading counted Heavy + Light Stuns:
# models.stun_rate). "for example" leaves other immobilising effects open (UNVERIFIED: none read). The 50% chance and the
# one-per-3-s limit (KALGUUR_CHANCE / KALGUUR_COOLDOWN) are unchanged by the note.
KALGUUR_EVENTS_10 = {"freeze", "electrocute", "pin", "stun"}
KALGUUR_EXTRA_FIELDS = ("PinBuildupAvg",)  # (models.IMMOBILISE_FIELDS' one field models.MODEL_FIELDS lacks)


def kalguur_events(stats: dict, melee: bool) -> tuple[float, str]:
    """(events a second that can spawn a Remnant of Kalguur, how): 1.0's Immobilises, 0.5's Stuns."""
    from builder.search import models
    if rules10.on():
        rate, how = models.immobilise_rate(stats, KALGUUR_EVENTS_10)
        return rate, f"Immobilises (1.0.0 line 1045): {how}"
    return models.stun_rate(stats, melee)


# ---- Banners -------------------------------------------------------------------------------------------------------------
# 1.0.0 line 1050: "Banner Skills no longer have a shared global limit and are now limited to 1 per type of Banner. They
# now require 100 Glory to use (previously 200), and Banners now generate half as much Glory per Hit. Banners Skills now
# have a 10 second duration at all gem levels (previously 6-9.8 seconds at levels 4-20), and the Banner Aura radius is
# now 4.5-6.1 metres at gem levels 4-20 (previously 6 metres at all gem levels). Banner Skills now generate 50% less
# Glory from attacking Unique Monsters." On the boss (a Unique): 20 a hit (100% of its 20 Power) x 0.5 (50% less from a Unique) = 10
# a hit, at 100 a placement: 10 hits a banner. (FIX5, U605; AUD2's find of 31 Dec 2026, an UNDERCOUNT: 5 before) The notes' "half as much
# Glory per Hit" has no stat of its own beside the "50% less": the three Banners' sets hold active_skill_requires_X_glory 100,
# active_skill_generates_mp_%_glory_per_attack_hit 100 (0.5's own number) and glory_generated_from_unique_monsters_+%_final -50 (game
# 27643583), and poe2db's War Banner prints the same three (31 Dec: "generates 100% of Monster Power as Glory", "50% less Glory from Unique
# Monsters", "Requires 100 Glory"), as Sandblast's and the Chariot's do, which count 10. Notes and files disagree: the files and poe2db
# are followed, the notes' 5 is a row. POE2_BANNER_GLORY=0: 5, as before. Each type counts its own limit of
# 1, so War, Defiance and Dread Banner can all stand at once: conditions.banner_limit's shared cut doesn't apply (its
# "+N to maximum number of placed Banners" / "no Limit" lines no longer change it; 1.0.0 line 625 moves Whoever Pays
# Best's no-limit line to "as this is now standard behaviour"). Duration: 10 s x the build's duration modifiers (PoB's
# DurationMod on the banner's useRates row), not PoB's 0.5 level duration. Radius: 6.1 m at gem level 20 (the gem level
# isn't read: lower levels down to 4.5 m, an overcount of the stay share below level 20, small).
BANNER_GLORY_COST_10 = 100.0  # (1.0.0 line 1050)
BANNER_GLORY_FILES = os.environ.get("POE2_BANNER_GLORY", "1") != "0"  # (U605)
BANNER_GLORY_PER_HIT_10 = 20.0 * 0.5 * (1.0 if BANNER_GLORY_FILES else 0.5)  # (100% of 20 Power, 50% less from a Unique)
BANNER_SECONDS_10 = 10.0  # (1.0.0 line 1050)
BANNER_METRES_10 = 6.1  # (1.0.0 line 1050, gem level 20)
BANNER_NAMES = ("War Banner", "Defiance Banner", "Dread Banner")


def glory_skill(name: str, row: tuple) -> tuple:
    """A models.GLORY_SKILLS row (Glory a use, {event: Glory an event on the boss}) under the rules in force: 1.0's
    banners (BANNER_GLORY_COST_10, BANNER_GLORY_PER_HIT_10), else `row`."""
    if rules10.on() and name in BANNER_NAMES:
        return BANNER_GLORY_COST_10, {e: BANNER_GLORY_PER_HIT_10 for e in row[1]}
    return row


def banner_seconds(pob_duration: float, duration_mod: float | None, fallback: float) -> float:
    """A placed banner's seconds: 1.0's 10 s x the build's duration modifiers; 0.5's PoB duration (else `fallback`)."""
    if rules10.on():
        return BANNER_SECONDS_10 * (duration_mod if duration_mod and duration_mod > 0 else 1.0)
    return pob_duration or fallback


def banner_metres(old: float) -> float:
    return BANNER_METRES_10 if rules10.on() else old


# ---- Whoever Pays Best: double maximum Glory -----------------------------------------------------------------------------
# 1.0.0 line 625: "The Whoever Pays Best Ascendancy Passive Skill now grants Skills can store up to double their maximum
# Glory. It no longer grants There is no Limit to the number of Banners you can place". Read (best judgment, RE-CHECK at
# 1.0): each Glory skill's bank holds 2x its maximum Glory, and its use still needs 1x (the "maximum Glory" a use requires
# is unchanged, so a skill used "at maximum Glory" still fires at 1x; row: the maximum itself doubles, so a use needs 2x
# and the store is 1 use, as 0.5). Where it moves the score (models.glory_start / glory_plan): the bank carried in to the
# boss and through its off-field gaps holds up to 2 uses (was 1), and "generates N% of its maximum Glory when your Marks
# Activate" gives N% of the doubled store. Its tell until the 1.0 tree is in: the node's 0.5 line "There is no Limit on
# the number of Banners you can place" (unlimited_banners_allowed: only Whoever Pays Best carries it, checked:
# conditions.BANNER_UNLIMITED's note, PassiveSkills and Mods), or its 1.0 line itself. 0.5: no change (1x).
GLORY_STORE_10 = 2.0  # (1.0.0 line 625: "double their maximum Glory")
GLORY_STORE_LINE = re.compile(r"skills can store up to double their maximum glory", re.I)
GLORY_STORE_TELL_05 = re.compile(r"there is no limit on the number of banners you can place", re.I)  # (the node's 0.5 line)


def glory_store(texts) -> tuple[float, str]:
    """(how many times its maximum Glory a skill's bank holds, how): 2 under 1.0 with Whoever Pays Best (the note above),
    else 1."""
    if rules10.on() and any(GLORY_STORE_LINE.search(t) or GLORY_STORE_TELL_05.search(t) for t in texts):
        return GLORY_STORE_10, ("Whoever Pays Best: skills store up to double their maximum Glory (1.0.0 line 625; "
                                "best judgment, RE-CHECK at 1.0: a use still needs 1x; row, the maximum itself doubled: "
                                "no gain)")
    return 1.0, ""


# The 1.0 game data agrees with line 1050 (RECHECK3B, 11 Dec; RECHECK3's DIFFERENT verdict on KeywordPopups withdrawn):
# 1.0's KeywordPopups Banner still reads "Normally you have a limit of a single Banner placed at one time", but that
# text is 0.5's word for word, while every stat that set the shared limit is gone from 1.0's Stats table:
# number_of_banners_allowed, virtual_number_of_banners_allowed, number_of_additional_banners_allowed and
# unlimited_banners_allowed (present in data/game-26650308, absent in data/snapshot-27312575); Reinforced Rallying lost
# its +1 (now remove_all_damaging_ailments_when_you_place_a_banner, banner_aura_effect_+%) and Whoever Pays Best its
# no-limit line (now banners_gain_X_glory_per_second, skills_maximum_glory_is_double_required_glory). A stale keyword
# text, so 1 per type stands. The per-type 1 itself has no stat (a type's gem is one skill; UNVERIFIED that nothing in
# 1.0 raises it: searched the 1.0 Stats ids and every snapshot .csd line naming a Banner, nothing found; the 95
# schema-less tables unsearched).
def banner_limit_10() -> tuple[float, str] | None:
    """(the limit, how) under 1.0 (1 per type: no shared cut), None under 0.5."""
    if rules10.on():
        import math
        return math.inf, "1.0: limited to 1 per type of Banner, no shared limit (1.0.0 lines 625 / 1050)"
    return None


# ---- Magma Barrier -------------------------------------------------------------------------------------------------------
# 1.0.0 line 1059: "Magma Barrier: Now states that Modifiers to Cooldown Recovery Rate also apply to Imbuement Time, this
# is a descriptional change only. The charge time is now a cooldown modifiable repeat interval. Now becomes fully Imbued
# after 4 seconds (previously 8)." conditions.MAGMA_CHARGE_UP is 0.5's 8 s (igneous_shield_charge_up_time_ms 8000). Under
# 1.0: 4 s. Cooldown Recovery Rate shortens it under BOTH rules ("descriptional change only": the game already did so in
# 0.5): the skill's Cooldown Recovery MULTIPLIER (PoB's cooldownRecovery: 1.3 = 30% faster, not a percent) from
# stats[MAGMA_CDR_KEY], which the evidence pass fills from Magma Barrier's own skill (R10 MECH147, conditions.py's
# MAGMA_BARRIER_NAME); where it is absent, 1 (said: an UNDERCOUNT where the build has Cooldown Recovery).
MAGMA_CHARGE_UP_10 = 4.0  # (1.0.0 line 1059)
# (GAP4, 11 Dec; GAP2's MAGMA_CHARGE_UP "LOOKUP FAILED" row: igneous_shield_charge_up_time_ms is gone in 1.0) checked in the
# 1.0 files (27312575 GrantedEffectStatSets MagmaBarrierPlayer): base_cooldown_modifiable_repeat_interval_ms 4000 and
# cooldown_recovery_modifiers_also_apply_to_repeat_interval (its 0.5 set: igneous_shield_charge_up_time_ms 8000): 4 s over
# the skill's Cooldown Recovery, as above. No code reads the 0.5 stat id (constants only: conditions.MAGMA_CHARGE_UP).
MAGMA_CDR_KEY = "_magma_cooldown_recovery"


def magma_charge_up(stats: dict, old: float) -> tuple[float, str]:
    """(Magma Barrier's seconds to full imbuement, a parenthetical how): 1.0's 4 s (0.5's `old`) / the skill's Cooldown
    Recovery."""
    base = MAGMA_CHARGE_UP_10 if rules10.on() else old
    cdr = stats.get(MAGMA_CDR_KEY)
    try:
        cdr = float(cdr) if cdr is not None else None
    except (TypeError, ValueError):
        cdr = None
    src = "; 1.0.0 line 1059" if rules10.on() else ""
    if cdr and cdr > 0:
        return base / cdr, f" ({base:g} s / its Cooldown Recovery x{cdr:.2f}{src})"
    return base, f" ({base:g} s{src}; its Cooldown Recovery not read)"


# ---- Hollow Form: no Power Charges while using it -------------------------------------------------------------------------
# 1.0.0 line 797: "The Hollow Form Skill granted by the Hollow Form Technique Ascendancy Skill now has You cannot gain Power
# Charges while using this Skill." Read through conditions' one rule for that line (Flicker Strike's NO_POWER_STAT,
# `_main_no_power` in _charge_rate: the main skill's hits make none, other gains land only in the time away from it; MECHBC1
# 18becfb81 / AUDIT65 A65-15 route the images' side through the same rule). Here the build's own Power Charge lines: a main
# skill held in Hollow Form (its group holds the Hollow Form gem: you channel it the whole time the main skill is used)
# gains none while used, so the "per Power Charge" lines read the charges the time away makes (MECHBC1's routing,
# 8 Dec 21:20). 0.5: no such line (PoB 0.5's Hollow Form has no cannot_gain_power_charges_during_skill), unchanged.
HOLLOW_FORM_NO_POWER = "Hollow Form's 1.0 \"You cannot gain Power Charges while using this Skill\" (1.0.0 line 797)"


def hollow_no_power(group: dict | None) -> str | None:
    """`_main_no_power`'s reason under 1.0 when the main group holds Hollow Form (the note above), else None."""
    from builder.search.models import HOLLOW_FORM
    if rules10.on() and group is not None and any(g.get("name") == HOLLOW_FORM for g in group.get("gems") or ()):
        return HOLLOW_FORM_NO_POWER
    return None


# ---- Ailith's Chimes -----------------------------------------------------------------------------------------------------
# 1.0.0 line 1168: "Ailith's Chimes: Now grants a Power Charge when expending Combo (previously 25% Surpassing Chance per
# Combo expended)." conditions.power_support_rate read 0.25 x the Combo the main skill expends a use x its uses a second
# (MECHC54). Under 1.0: one Power Charge each use that expends Combo (the main skill's uses a second when it expends any
# Combo a use), whatever the amount: an UNDERCOUNT below 4 Combo a use, an OVERCOUNT above it.
def ailith_charges(combo: float, uses: float, chance: float) -> tuple[float, str]:
    """(Power Charges a second, how) from Ailith's Chimes on the main skill: `combo` Combo it expends a use, `uses` uses
    a second; `chance` 0.5's per-Combo chance."""
    if rules10.on():
        rate = uses if combo > 0 else 0.0
        return rate, (f"1.0: a Power Charge each use that expends Combo (1.0.0 line 1168; {combo:g} Combo a use) x "
                      f"{uses:.2f} uses/s")
    return chance * combo * uses, f"{chance:.0%} a Combo expended x {combo:g} Combo a use x {uses:.2f} uses/s"


# --- Combo Finisher I / II (1.0.0 lines 1210-1211) -------------------------------------------------------------------
# "Combo Finisher I: ... lose Combo if they generate no Combo for 6 seconds (previously 4), ... deal 40% More Damage
# (previously 25%), and ... Require 6 Combo to use (previously 3)." "Combo Finisher II: ... deal 50% More Damage
# (previously 40%), and ... Require 8 Combo to use (previously 5)." The decay is usage.COMBO_DECAY's hand copy; the Combo
# count is the gem's support_combo_finisher_required_number_of_combo_stacks (bridge data). Under 1.0 the count is lifted
# only where the data still holds the 0.5 value (3 / 5), so the 1.0 data passes through once PoB carries it. The More
# Damage is PoB's own gem stat, read at 0.5's value: combo_finisher_mods lifts it by the ratio under 1.0 while the data is
# 0.5's (the tell: the gem's Combo count still 0.5's; AUDIT66 A66-26). The decay half (6 s) is GEM77's general rule
# (usage.combo_base_delay, 1.0.0 line 572; A66-26's ruling): not here.
COMBO_REQUIRED_10 = {"Combo Finisher I": (3.0, 6.0), "Combo Finisher II": (5.0, 8.0)}  # (0.5 value, 1.0 value)
COMBO_MORE_10 = {"Combo Finisher I": (25.0, 40.0), "Combo Finisher II": (40.0, 50.0)}  # (% more: 0.5, 1.0)
COMBO_MORE_TAG = "R10ComboFinisherMore"


def combo_required(name: str, value: float) -> float:
    """The Combo a use of `name` needs: the 1.0 count under 1.0 where the data still holds the 0.5 one, else `value`."""
    old, new = COMBO_REQUIRED_10.get(name, (None, None))
    return new if rules10.on() and old is not None and value == old else value


# --- Nebuloch's 1.0 line spends an Endurance Charge (1.0.0 lines 286-288; manager 08 Dec 19:45) ---------------------
# COV75 (ed2c5c0b0, models.nebuloch_chaos_model) models the gain: "Attacks consume an Endurance Charge to gain 150% of
# Damage as extra Chaos Damage" (its PROVISIONAL wording, tool_uniques.json raw_1_0), N x build.nebuloch_found. Here the
# charge flow counts that line as an Endurance consumer, as MECHC46 counts the 0.5 crit line (conditions.NEBULOCH_CRIT),
# so nebuloch_found is set for it. Both lines stay read: imported 0.5 copies keep the crit line (existing items unaffected).
# (RECHECK3D, 11 Dec 2026) and the REAL 1.0 wording (models.NEBULOCH_CHAOS_10's note: "Damaging Attacks which do not
# already consume Endurance Charges consume an Endurance Charges if able to Gain 150% of damage as Chaos damage")
NEBULOCH_SPEND_10 = re.compile(r"^(?:Attacks consume an? Endurance Charge to gain \d+(?:\.\d+)?% of Damage"
                               r"(?: with Hits)? as extra Chaos Damage|Damaging Attacks which do not already consume "
                               r"Endurance Charges consume an Endurance Charges? if able to Gain \d+(?:\.\d+)?% of "
                               r"damage as (?:extra )?Chaos damage)$", re.I)


def nebuloch_spends(text: str, crit: re.Pattern) -> bool:
    """Is `text` a Nebuloch line that spends an Endurance Charge each Attack: the 0.5 `crit` line always, the 1.0 extra
    Chaos line under 1.0?"""
    text = text.strip()
    return bool(crit.match(text) or (rules10.on() and NEBULOCH_SPEND_10.match(text)))


# --- Ancestral Spirit Turtle: an Endurance Charge every 6 s in its aura (1.0.0 line 609) ---------------------------
# "The Ancestral Spirit Turtle now causes you to gain an Endurance Charge every 6 seconds while inside its aura." The
# spirits come from Warbringer's Answered Call, one per Totem summoned (models.ancestral_spirits_model, MECHB29). Which
# of the four types a summon makes isn't in the game text; RESEARCH101 R101-36 (MEDIUM, via the manager 8 Dec 20:29):
# each totem's spirit is RANDOM among the four, equal odds assumed (the weights UNVERIFIED), so each alive spirit is a
# Turtle with chance 1/4 (MEDIUM): P(a Turtle up) = 1 - (3/4)^N, N the spirits alive (25% / 44% / 58% for 1 / 2 / 3).
# Re-summoning re-rolls, so the play guide says to re-place totems until a Turtle shows (the headline stays the random
# share, the lower reading; a row: one Turtle always up, 1/6 a second). Standing in
# its aura: a totem build stands by its totems, taken as all fight (MEDIUM-LOW; the row: 0 when you leave them).
# Input: stats[ANCESTRAL_SPIRITS_KEY] = (spirits alive, how), which Conditions.evidence (MECH146's) is asked to fill
# from the main skill's Totem Limit when the build has Ancestral Spirits; absent, 0 with a note (no source read).
TURTLE_ENDURANCE_SECONDS_10 = 6.0
TURTLE_TYPES = 4  # (PoB's four spirit types: Turtle, Jade Hulk, Jadecaster, Warhorn; bridge.minionTypes)
ANCESTRAL_SPIRITS_KEY = "_ancestral_spirits"


def turtle_charge_gains(kind: str, stats: dict) -> list[tuple[str, str, tuple[float, str]]]:
    """[(text, kind, (Endurance Charges a second, how))] from an Ancestral Spirit Turtle under 1.0, else []."""
    spirits = stats.get(ANCESTRAL_SPIRITS_KEY)
    if not rules10.on() or kind != "Endurance" or not spirits:
        return []
    count, how = spirits
    if count <= 0:
        return []
    turtle = 1 - (1 - 1 / TURTLE_TYPES) ** count
    rate = turtle / TURTLE_ENDURANCE_SECONDS_10
    return [("Ancestral Spirit Turtle: an Endurance Charge every 6 s in its aura (1.0)", "Endurance", (rate, (
        f"1.0.0 line 609: one every {TURTLE_ENDURANCE_SECONDS_10:g} s x a Turtle up {turtle:.0%} of the time ({count:g} "
        f"spirits alive, {how}; each a Turtle 1 in {TURTLE_TYPES} at random, RESEARCH101 R101-36, MEDIUM) x inside its "
        "aura all fight (you stand by your totems, MEDIUM-LOW; 0 when you leave them). Play: re-place your totems until "
        f"a Turtle shows (each summon re-rolls; row, a Turtle always up: {1 / TURTLE_ENDURANCE_SECONDS_10:.3f}/s)")))]


# --- Perfection 3 stacks x 8%, Tasalio's Rhythm 3 stacks x 15% (1.0.0 lines 1295, 1358) -----------------------------
# "Perfection: The Perfection buff now stacks up to 3 times (previously 4), granting 8% more Damage per stack (previously
# 5%)." "Tasalio's Rhythm: Supported Skills now deal 15% more Damage for each stack (previously 10%), and have a 50%
# shorter Perfect Timing window for each stack (previously 30%). Now stacks up to 3 times (previously 5)." The hand copies
# are models.PERFECTION_MORE / _STACKS, TASALIO_MORE / _STACKS, TASALIO_WINDOW_LESS (MECHC93 / MECHC98). The gem's own
# +100% window (TASALIO_OWN_WINDOW) isn't named by the note: kept (UNVERIFIED that it stays).
PERFECTION_10 = (8.0, 3)  # (more a stack, stacks)
TASALIO_10 = (15.0, 3, 0.50)  # (more a stack, stacks, shorter window a stack)


def perfection_numbers(more: float, stacks: int) -> tuple[float, int]:
    """Perfection's (% more a stack, most stacks): 1.0's under 1.0, else the 0.5 hand copy given."""
    return PERFECTION_10 if rules10.on() else (more, stacks)


def tasalio_numbers(more: float, stacks: int, less: float) -> tuple[float, int, float]:
    """Tasalio's Rhythm's (% more a stack, most stacks, shorter window a stack): 1.0's under 1.0, else the 0.5 copy."""
    return TASALIO_10 if rules10.on() else (more, stacks, less)


# --- Garukhan's Resolve needs 12 Combo (1.0.0 line 1260) --------------------------------------------------------------
# "Garukhan's Resolve: Is now in the Combo Finisher Family. It now requires 12 Combo to use Supported Skills." Its 0.5 gem
# carries no Combo stat (bridge usageRules has no entry for it), so usage.requirements would never read a count. Under
# 1.0, usage.usage_rules gains an entry for it in the Combo Finisher shape (support_combo_finisher_required_number_of_
# combo_stacks 12), only where the data gives it no Combo stat of its own (so the 1.0 data passes through). Its decay
# delay isn't in the note: not added to usage.COMBO_DECAY (UNVERIFIED; no decay check for it, the upper reading). Its
# Combo isn't read by conditions' _combo_on_use (COMBO_GEMS, read in Conditions.evidence: FOR MECH146).
GARUKHAN = "Garukhan's Resolve"
GARUKHAN_COMBO_10 = 12.0
COMBO_STAT = "support_combo_finisher_required_number_of_combo_stacks"


def usage_rules_10(rules: dict):
    """The bridge's usageRules with 1.0's Garukhan's Resolve entry under 1.0 (see above), else `rules` as given. A live
    overlay (ChainMap), not a copy: later changes to `rules` show through, and writes land in `rules`' overlay only."""
    if not rules10.on():
        return rules
    own = rules.get(GARUKHAN) or {}
    if any(stat.endswith("required_number_of_combo_stacks") for stat in (own.get("stats") or {})):
        return rules
    entry = {**own, "addsUsageCondition": True, "stats": {**(own.get("stats") or {}), COMBO_STAT: GARUKHAN_COMBO_10}}
    return ChainMap({GARUKHAN: entry}, rules)


def combo_finisher_mods(main: str | None, gems: list[str], rules: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Combo Finisher I / II on the main skill's group, under 1.0, while PoB's data still holds 0.5's
    count (so 0.5's More): a Damage MORE on the main skill of (1 + new) / (1 + old) - 1, one each."""
    from builder.search import models
    # (GAP4, 11 Dec) off over the 1.0 PoB data overlay (models.pob_data_05), not only by the Combo-count tell: the
    # overlay's gems carry 1.0's More (checked: data/pob-data-1_0/game-27312575 sup_dex.lua 1393-1394 / 1425-1426:
    # 6 Combo + 40%, 8 Combo + 50%), and the tell reads the bridge's usageRules, which may lag the overlay
    if not rules10.on() or not main or not models.pob_data_05():
        return [], []
    mods, notes = [], []
    for name in gems:
        if name not in COMBO_MORE_10:
            continue
        old_count = COMBO_REQUIRED_10[name][0]
        count = next((v for k, v in ((rules.get(name) or {}).get("stats") or {}).items()
                      if k.endswith("required_number_of_combo_stacks")), None)
        if count is not None and float(count) != old_count:
            continue  # (the 1.0 data: PoB's own More is 1.0's)
        old, new = COMBO_MORE_10[name]
        lift = ((1 + new / 100) / (1 + old / 100) - 1) * 100
        mods.append(models.raw_mod("Damage", "MORE", lift, skill=main, tag=COMBO_MORE_TAG))
        notes.append({"label": f"{name}: {new:g}% more Damage in 1.0*", "value": f"x{1 + lift / 100:.3f} on {main}",
                      "basis": (f"1.0.0 lines 1210-1211: {new:g}% More (was {old:g}%); PoB's 0.5 data applies {old:g}%, "
                                f"so x{(1 + new / 100):.2f} / x{(1 + old / 100):.2f} is added (provisional, the note's "
                                "number)"), "confidence": "HIGH (the patch note)"})
    return mods, notes


# --- Blood Reservoir, Sanguine Tides' 1.0 skill (1.0.0 line 749; AUDIT66 A66-4) ----------------------------------------
# 1.0.0 line 749: "... grants the Blood Reservoir Skill. While active, this skill stores blood equal to a percentage of the
# life you recover from Leech. Using this Skill violently expels the stored blood, damaging enemies around you for a short
# duration." poe2db 1.0 (https://poe2db.tw/us/Blood_Reservoir, image marked 1.0.0, fetched by AUDIT66 8 Dec ~19:36;
# PROVISIONAL, one constant each): "Stores 300% of Life Leeched as damage, up to 15257"; "Deals Physical Damage per second
# equal to the stored Leech"; "Blood expulsion radius is 3 metres"; "Blood expulsion duration is 4 seconds"; "Stored Life
# Leech grants up to 100% more Duration"; its quality gives Cooldown Recovery Rate, so it has a cooldown whose value
# poe2db doesn't show (a GAP: RESEARCH item).
# The model (the build's own Leech, no flat rate): L = PoB's LifeLeechRate (Life leeched a second); the store fills at
# 3 L a second up to the cap C. A press when it's full (the play strategy: pressing earlier gives less per second, since
# the "more Duration" grows with the store, read as linear in stored / C: UNVERIFIED) deals C a second for 4 s x 2 = 8 s;
# a cycle is the fill time C / 3L, at least the 8 s expulsion (the store taken to fill meanwhile: UNVERIFIED), and at
# least the cooldown (BLOOD_RESERVOIR_COOLDOWN_10, best judgment). So the added DPS is 8 C / max(C / 3L, 8, cooldown):
# min(24 L, 0.8 C) at 10 s.
# The boss stands in the 3 m around you (headline, a melee reading; row: 0 for a build that fights at range). It is a
# pressed skill: one button.
# (R10 NEWD4, the manager 10 Dec 21:44) GGG's 1.0.0 preview tree export 73854d1, node 52703 (Sanguine Tides, now
# AscendancyWitch2Notable1; its 0.5 id 65518 is Dominion of Blood's now), the granted skill's LEVEL-1 card: "Stores 200%
# of Life granted by Life Remnants as blood", "Stores 100% of Life recovered from Leech as blood", "Maximum 58 blood
# stored", "Blood Expulsion deals UNSCALABLE Physical damage per second equal to the stored blood", radius 3 m, 4 s,
# "Stored blood grants up to 100% more Duration". 1.0 PREVIEW: subject to change.
# - Leech 100% / cap 58 at level 1 vs poe2db's 300% / 15257 (its level not shown): level steps; the endgame reading
#   stays poe2db's (MEDIUM-LOW, RE-CHECK at 1.0 with the level table).
# - NEW SOURCE (an UNDER before): Life from Life Remnants, at the file's 200% (its level-1 value; the lower reading,
#   LOW: if it grows with level as Leech's 100% -> 300%, 600%: a row). Read from the build's recovery income
#   (build.recovery_sources["LifeRemnantRecovery"]: the Life Remnants the build collects, Rip's and Sanguine Revelry's
#   included: a small OVER where Hateful Remnants' Life is counted, LOW).
# - (R10 MECHCB2, 10 Dec) WHERE A BLOOD MAGE'S LIFE REMNANTS COME FROM: its free start node Sanguimancy grants the Life
#   Remnants skill (0.5: PoB TreeData 0_5 "Sanguimancy ... Grants Skill: Life Remnants"; 1.0: GGG's export 73854d1 node
#   8415 AscendancyWitch2Notable3, isFree, "Grants Skill: Life Remnants": a Remnant on Hit at most every 3 s, 25% on kill,
#   11 Life each at level 1; PoB's LifeRemnantsPlayer table 410 at level 20, its level following the character's). So
#   every Blood Mage has this source, the bare skeleton included: NEWD4's 99.6 a second is it (checked: the 1.0 export's
#   node stats and PoB's skill table; second source: PoB's 0.5 tree). blood_reservoir_10 reads it.
# - (R10 MECHCB2) blood_reservoir_10 runs AFTER Assumptions.life_mana_income in the same pass (its named block), so both
#   inputs are this pass's: before, the block sat in Assumptions.models, ahead of the recovery step, and read the last
#   pass's Remnant Life (another candidate's, or 0 on a first pass).
# - (R10 MECHCB2) "Life recovered from Leech": PoB's LifeLeechRate with the boss's Leech resistance, the one-instance rule
#   and the misread amount / speed lines that life_mana_income works out (recovery_sources["LifeLeechResisted"], negative
#   where PoB overcounts): before, PoB's raw rate (an OVERCOUNT by the resisted share). The node's own 1.0 line "Life
#   Leech effects are not removed when Unreserved Life is Filled" (export 73854d1 node 52703) is read as the Leech going
#   on, and storing, at full Life (MEDIUM-LOW, RE-CHECK at 1.0: whether blood is stored from Leech that recovers nothing
#   at full Life; row: only while below full).
# - The damage is damage over time, unscalable: the boss's Armour (Hits only) doesn't cut it, and the build's modifiers
#   don't scale it (it was UNVERIFIED Hit or DoT; checked: the card's "unscalable Physical damage per second").
# (RECHECK2, 11 Dec: the INSTALLED 1.0, snapshot-27312575) GrantedEffectStatSets LeechBearerPlayer's CONSTANT stats:
# leech_bearer_gains_%_..._from_total_life_recovery_per_minute_from_leech = 100 and ..._from_life_remnants_life_restored =
# 200 at EVERY level (poe2db's 300% was an OVERCOUNT x3 of the Leech part; the 6.0 Remnant row had no source: dropped);
# leech_bearer_maximum_stored_physical_damage by level (GrantedEffectStatSetsPerLevel): L18 12851, L19 16190, L20 20343
# (poe2db's 15257 is no level's value). GrantedEffectsPerLevel rows of LeechBearerPlayer / LeechBearerActivePlayer:
# Cooldown 0, StoredUses 0 at every level: NO cooldown (MECHCB1's 10 s guess is a row). The granted skill's level: its
# ActorLevel column puts L19 at character level 90.5 and L20 at 97.7 (if it follows the character's level as Life
# Remnants' does: UNVERIFIED): the headline L19 (a level-90s character), rows L18 / L20.
BLOOD_RESERVOIR_STORE_10 = 1.0  # (100% of Life recovered from Leech; LeechBearerPlayer constant stat, 27312575)
BLOOD_RESERVOIR_REMNANT_10 = 2.0  # (200% of Life restored by Life Remnants; the same set's constant stat, every level)
# (RECHECK3C, the manager 11 Dec 11:16, item 2; the 10:57 ruling) the cap at the ONE shared granted-skill level,
# granted_level.granted_skill_level(the character level): PoB's rule, the highest gem level the character level allows
# (78 -> 18, 84 -> 19, 90 -> 20; UNVERIFIED for 1.0: no exported field gives a passive-granted skill's level; RECHECK5B
# checked PassiveSkills, MECHCB1 line 13). Before: level 19's 16190 at every character level, an OVERCOUNT below 84 and
# an UNDERCOUNT from 90. The cap at every gem level 1-20, leech_bearer_maximum_stored_physical_damage, LeechBearerPlayer
# (data/snapshot-27312575, GrantedEffectStatSetsPerLevel; scratch/recheck3c/statlevels.py); a fixed value per level
# (no interpolation). Rows: one gem level lower and higher (the level rule is the open question).
BLOOD_RESERVOIR_CAP_LEVELS_10 = (58.0, 103.0, 174.0, 263.0, 384.0, 535.0, 736.0, 999.0, 1331.0, 1760.0, 2302.0, 2986.0,
                                 3854.0, 4938.0, 6304.0, 8026.0, 10179.0, 12851.0, 16190.0, 20343.0)  # gem levels 1-20


def blood_reservoir_cap(gem_level: int) -> float:
    """Blood Reservoir's 1.0 store cap at `gem_level` (1-20, clamped)."""
    return BLOOD_RESERVOIR_CAP_LEVELS_10[min(max(int(gem_level), 1), len(BLOOD_RESERVOIR_CAP_LEVELS_10)) - 1]



BLOOD_RESERVOIR_SECONDS_10 = 4.0  # (expulsion duration; poe2db 1.0, provisional)
BLOOD_RESERVOIR_MORE_DURATION_10 = 100.0  # ("up to 100% more Duration" from the stored Leech; poe2db 1.0)
BLOOD_RESERVOIR_METRES_10 = 3.0  # (expulsion radius; poe2db 1.0, provisional)
# Its cooldown: poe2db shows a Cooldown Recovery quality but no value. BEST JUDGMENT (THE USER's rule via the manager,
# 8 Dec: labelled, alternatives as rows; scratch/manager/r10/recheck/MECHCB1.md): 10 s, a cooldown a little longer than
# its own 8 s full expulsion (so casts don't overlap), LOW. It binds only where the store fills faster than that (Life
# leeched over C / 30 = 509 a second); rows: no cooldown (the store's fill alone) and 20 s.
BLOOD_RESERVOIR_COOLDOWN_10 = 0.0  # (RECHECK2: GrantedEffectsPerLevel Cooldown 0 at every level, 27312575)
BLOOD_RESERVOIR_COOLDOWN_ROWS_10 = (10.0,)  # (MECHCB1's old best-judgment cooldown, a row)
SANGUINE_TIDES = "Sanguine Tides"
BLOOD_RESERVOIR = "Blood Reservoir"
BLOOD_RESERVOIR_LABEL = "Blood Reservoir (Sanguine Tides, 1.0)*"  # (Assumptions.unbuilt_grants skips the grant with this row)


def blood_reservoir_model(has_node: bool, leech: float, remnant_life: float = 0.0, *, leech_how: str = "",
                          remnant_how: str = "", char_level: int | None = None,
                          place: tuple[float, float] | None = None) -> tuple[float, list[dict]]:
    """(added DPS, notes) for Blood Reservoir under 1.0 (see above): `leech` the Life recovered from Leech a second;
    `remnant_life` the Life a second the build gains from Life Remnants (this pass's recovery income); `leech_how` /
    `remnant_how` where each comes from (blood_reservoir_10); `char_level` the character's level, for the granted
    skill's level (granted_level; unread: GRANTED_LEVEL_UNKNOWN, said); `place` (U416: the metres you stand from the boss, the metres
    from which it reaches him), None: beside him."""
    from builder.search import granted_level
    if not rules10.on() or not has_node:
        return 0.0, []
    label = BLOOD_RESERVOIR_LABEL
    leech, remnant_life = max(0.0, leech), max(0.0, remnant_life)
    if leech <= 0 and remnant_life <= 0:
        return 0.0, [{"label": label, "value": 0, "confidence": "MEDIUM",
                      "basis": ("the build leeches no Life (PoB's LifeLeechRate 0) and collects no Life Remnants: nothing "
                                "is stored, no damage")}]
    gem_level = granted_level.granted_skill_level(char_level)
    level_how = (f"gem level {gem_level} at character level {int(char_level)}" if char_level else
                 f"gem level {gem_level} (the character level unread)")
    cap, store = blood_reservoir_cap(gem_level), BLOOD_RESERVOIR_STORE_10
    cap_rows = [(lv, blood_reservoir_cap(lv)) for lv in (gem_level - 1, gem_level + 1)
                if 1 <= lv <= len(BLOOD_RESERVOIR_CAP_LEVELS_10)]
    active = BLOOD_RESERVOIR_SECONDS_10 * (1 + BLOOD_RESERVOIR_MORE_DURATION_10 / 100)

    def at(cooldown: float, remnant: float = BLOOD_RESERVOIR_REMNANT_10, cap: float = cap) -> float:
        return cap * active / max(cap / (store * leech + remnant * remnant_life), active, cooldown)
    fill = cap / (store * leech + BLOOD_RESERVOIR_REMNANT_10 * remnant_life)
    dps = at(BLOOD_RESERVOIR_COOLDOWN_10)
    if place is not None and place[0] > place[1] + 1e-9:  # (U416: conditions.AROUND_YOU's note)
        return 0.0, [{
            "label": label, "value": 0, "confidence": "MEDIUM",
            "basis": (f"it damages enemies within {BLOOD_RESERVOIR_METRES_10:g} m around you, so it reaches the boss from {place[1]:.1f} m, and this "
                      f"build fights from {place[0]:g} m: 0. Row, standing within reach: {dps:,.0f} a second. The search tries standing "
                      "there and keeps what scores better (without your area modifiers: an UNDERCOUNT of the reach where you have them)"),
            "play": (f"Blood Reservoir reaches {BLOOD_RESERVOIR_METRES_10:g} m around you. From {place[0]:g} m: 0; step within {place[1]:.1f} m "
                     f"of the boss for it: {dps:,.0f} DPS.")}]
    where = (f"you stand {place[0]:g} m from the boss, within the {place[1]:.1f} m it reaches" if place is not None else
             "the boss taken within 3 m (row: 0 at range)")
    rows = ", ".join(f"{'no' if cd <= 0 else f'{cd:g} s'} cooldown: {at(cd):,.0f}" for cd in BLOOD_RESERVOIR_COOLDOWN_ROWS_10)
    rows += "".join(f"; gem level {lv} (cap {c:,.0f}): {at(BLOOD_RESERVOIR_COOLDOWN_10, cap=c):,.0f}"
                    for lv, c in cap_rows)
    rows += (f"; without the Remnants: "
             f"{at(BLOOD_RESERVOIR_COOLDOWN_10, 0.0) if leech > 0 else 0.0:,.0f}")
    return dps, [{
        "label": label, "value": round(dps, 1), "confidence": "MEDIUM (the installed 1.0's skill rows; the skill's level UNVERIFIED)",
        "basis": (f"stores {store:.0%} of the {leech:,.0f} Life leeched a second{f' ({leech_how})' if leech_how else ''} "
                  f"and {BLOOD_RESERVOIR_REMNANT_10:.0%} of the {remnant_life:,.0f} Life a second from Life Remnants "
                  f"({remnant_how or 'the recovery income'}), up to {cap:,.0f} (full in {fill:.1f} s); "
                  f"pressed when full, it deals {cap:,.0f} unscalable Physical damage over time a second for {active:g} s "
                  f"({BLOOD_RESERVOIR_SECONDS_10:g} s, +{BLOOD_RESERVOIR_MORE_DURATION_10:g}% from a full store; no Armour "
                  f"against damage over time) within {BLOOD_RESERVOIR_METRES_10:g} m of "
                  "you, no cooldown (the 1.0 skill rows have none): "
                  f"{dps:,.0f} a second over the fight; rows: {rows}. {where}. "
                  "1.0.0 line 749; GGG's 1.0 preview tree 73854d1 node 52703 "
                  "(level-1 card: 200% of Remnant Life, 100% of Leech, 58 cap); the installed 1.0's LeechBearerPlayer "
                  f"rows: 100% / 200% at every level, cap {cap:,.0f} at {level_how} ("
                  f"{granted_level.GRANTED_LEVEL_LABEL})"),
        # (MECHR56 row 1, persist_press' note) its presses a second, one a cycle: for the button and its time
        "presses": 1.0 / max(fill, active, BLOOD_RESERVOIR_COOLDOWN_10, 1e-9),
        "play": (f"Press Blood Reservoir when its store is full (about every "
                 f"{max(fill, active, BLOOD_RESERVOIR_COOLDOWN_10):.0f} s), standing next to "
                 "the boss. Without it: 0; with it: this row.")}]


def _number(value) -> float:
    if value.__class__ is Traced:  # (MISSING11, U182)
        return value
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def blood_reservoir_10(build, main=None) -> tuple[float, list[dict]]:
    """(added DPS, notes) for Blood Reservoir from the build's own sources, this pass's (the note above): call it AFTER
    Assumptions.life_mana_income (it reads build.recovery_sources). `main`: the main skill, for where you stand. 0.5, or no Sanguine
    Tides: (0, [])."""
    from builder.search import conditions, missing6
    if not rules10.on():
        return 0.0, []
    if not any(p.get("name") == SANGUINE_TIDES for p in build.call("facts", fields=[]).get("passives") or []):
        return 0.0, []
    sources = getattr(build, "recovery_sources", None) or {}
    raw = _number(build.call("stats", fields=["LifeLeechRate"]).get("LifeLeechRate"))
    resisted = _number(sources.get("LifeLeechResisted"))  # (negative: the part PoB counts that isn't recovered)
    leech = max(0.0, raw + resisted)
    leech_how = (f"PoB's {raw:,.0f} {'less' if resisted < 0 else 'plus'} {abs(resisted):,.0f} for the boss's Leech "
                 "resistance, one instance at a time and the misread Leech lines (the recovery notes)"
                 if abs(resisted) > 1e-9 else "")
    remnant = _number(sources.get("LifeRemnantRecovery"))
    remnant_how = ("this pass's recovery income: Sanguimancy's Life Remnants, every Blood Mage's, at the build's hits, "
                   "with any Remnant pickup lines (a small OVER where they're on other Remnants, LOW)")
    char_level = int(_number(getattr(getattr(build, "ctx", None), "level", 0)))  # (the granted skill's level)
    place = ((missing6.boss_metres(build, main), conditions.around_reach(build, BLOOD_RESERVOIR_METRES_10)[0])
             if conditions.AROUND_YOU else None)  # (U416)
    return blood_reservoir_model(True, leech, remnant, leech_how=leech_how, remnant_how=remnant_how,
                                 char_level=char_level, place=place)


# --- Meginord's Girdle's 1.0 lines (1.0.0 line 455; MECHC103's routing, the manager 8 Dec 20:27) ---------------------
# "Now grants Gain 10 Glory per second during Life Flasks, and Gain 5-30 Rage when a Life Flask Ends if you have at least
# 200 Strength. Existing items will not have these modifiers." Rage: conditions' Rage reader takes the line's event from
# _named_event; "when a Life Flask Ends" is the build's Life Flask uses (stats["_events"]["LifeFlask"]: each use's effect
# ends once; uses that refresh a running effect end fewer times: an OVERCOUNT where they overlap, MEDIUM), and "if you
# have at least N Strength" reads the build's Strength (PoB's Str, in EVIDENCE_FIELDS): under N, 0. Glory: glory_lines'
# "during_flask" reads N a second x the share of the fight a Life Flask is active, stats["_life_flask_up"] (FOR MECHC103:
# its flask model's effect share; absent, 0 with a note: no source read). The text comes with the item's 1.0 copy (its
# provisional text: FOR COV75); the readers match both wordings: "Life Flasks" / "Life Flask effect".
# (RECHECK1) the real 1.0 wording (Mods UniqueGenerateRageOnLifeFlaskEndedIfEnoughStrength1): "Gain (5-30) Rage when any
# Life Flask effect ends if you have at least 200 Strength"
FLASK_ENDS = re.compile(r"\bwhen (?:an?|any) (life |mana )?flask(?:'s)?(?: effect)? ends\b", re.I)
GLORY_IF_LIFE_FLASK_RECENTLY = re.compile(r"^skills which require glory generate (\d+(?:\.\d+)?) glory every "
                                          r"(?:(\d+(?:\.\d+)?) )?seconds? if you have used a life flask recently$", re.I)
RECENTLY_S = 4.0  # (KeywordPopups Recently: the past 4 seconds)
ATTRIBUTE_AT_LEAST = re.compile(r"\bif you have at least (\d+) (Strength|Dexterity|Intelligence)\b", re.I)
ATTRIBUTE_FIELDS = {"strength": "Str", "dexterity": "Dex", "intelligence": "Int"}
GLORY_DURING_LIFE_FLASK = re.compile(r"^gain (\d+(?:\.\d+)?) glory per second during (?:any )?life flasks?(?: effect)?$",
                                     re.I)


def flask_end_event(when: str, stats: dict) -> tuple[float, str] | None:
    """(events a second, how) for "when a (Life / Mana) Flask ends", from that flask kind's uses, with an "if you have at
    least N <attribute>" gate; None when `when` names no flask ending."""
    if not (m := FLASK_ENDS.search(when)):
        return None
    kind = f"{(m.group(1) or '').strip().capitalize()}Flask"
    if (gate := ATTRIBUTE_AT_LEAST.search(when)) is not None:
        field = ATTRIBUTE_FIELDS[gate.group(2).lower()]
        have, need = float(stats.get(field) or 0.0), float(gate.group(1))
        if have < need:
            return 0.0, f"needs at least {need:g} {gate.group(2)}; the build has {have:g}: 0"
    rate, how = (stats.get("_events") or {}).get(kind, (0.0, f"no {kind} used: 0"))
    return rate, f"a {(m.group(1) or '')}Flask's effect ending, once a use ({how}; overlapping uses end fewer times)"


def glory_during_life_flask(text: str, stats: dict) -> tuple[float, str] | None:
    """(Glory a second, how) for "Gain N Glory per second during Life Flasks", or None for another line. (RECHECK1)
    Also the real 1.0 line (Mods UniqueGenerateGloryIfLifeFlaskUsed1): "Skills which require Glory generate 10 Glory
    every second if you have used a Life Flask Recently": N a second x the share of the fight within 4 s (KeywordPopups
    Recently) of a Life Flask use, min(1, 4 x the build's Life Flask uses a second) (uses spread evenly: a player who
    wants the line spaces them, MEDIUM); no Life Flask used: 0, said."""
    if m := GLORY_IF_LIFE_FLASK_RECENTLY.match(text.strip()):
        rate, how = (stats.get("_events") or {}).get("LifeFlask", (0.0, "no Life Flask used"))
        share = min(1.0, RECENTLY_S * float(rate or 0.0))
        every = float(m.group(2) or 1)
        return (float(m.group(1)) / every * share,
                f"{m.group(1)} every {every:g} s x a Life Flask used in the past {RECENTLY_S:g} s {share:.0%} "
                f"({float(rate or 0.0):.2f} uses a second: {how})")
    if not (m := GLORY_DURING_LIFE_FLASK.match(text.strip())):
        return None
    up = stats.get("_life_flask_up")
    if up is None:
        return 0.0, f"'{text.strip()}': the Life Flask's effect share isn't read here: 0 (no source, never a flat guess)"
    share, how = up if isinstance(up, tuple) else (up, "")
    return float(m.group(1)) * float(share), f"{m.group(1)} a second x a Life Flask active {float(share):.0%} ({how})"
