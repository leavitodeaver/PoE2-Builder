"""PARSE7 (16 Dec 2026): 1.0 unique lines that trigger an item-granted skill, each at the build's own rate.

PoB parses each unique's "Grants Skill: Level (1-20) X" line (ModCache ExtraSkill), so the skill has its own group
(fromItem), but not the trigger line ("PoB parses nothing": scratch/parse5/still5.tsv), and the search never puts an
item's group in Full DPS by itself (models.item_trigger_model's note, MECHB36). As there, each model gives the granted
skill's copies a trigger rate (models.trigger_rate, in_group) and returns their groups to count in Full DPS.
Readers searched first (the manager's 16 Dec rule): git grep over parse-3 and 13 lane tips (scratch/parse6/readers2.sh,
builder engine ledger): no reader of either line; PARSE6's no-model screens POE2T29751-29754 moved nothing.
"""
from __future__ import annotations

import math
import re

# --- Screamcatcher (1.0 unique staff), "Trigger Eternal Screams when you Pin a target" -------------------------------
# Mod UniqueTriggerEternalScreamsOnApplyingPin1 (trigger_eternal_screams_on_applying_pin); the staff also has "Grants
# Skill: Level (1-20) Eternal Screams". The skill (EternalScreamsPlayer, PoB 1.0 overlay Skills/other.lua): "Targets you
# Pin become assailed by horrific screams taking Physical Hit damage on an interval until they are no longer Pinned",
# active_skill_damage_tick_interval_ms 500, trigger_eternal_screams_on_applying_pin_chance_% 100. So while the boss is
# Pinned by you it takes one hit every 0.5 s: hits a second = the boss's Pinned share (build.enemy_shares["Pinned"], the
# Pinned box's own model: your Pin buildup against the boss's threshold, its Pin duration and the Unique's 3 consuming
# hits; a round behind) / 0.5 s. No Pin: 0 (no flat rate). MEDIUM: a re-Pin while Pinned taken not to stack a second
# scream (the text: "until they are no longer Pinned", one assault a Pin; UNVERIFIED); the interval taken as fixed
# (no stat scales it; UNVERIFIED).
ETERNAL_SCREAMS = re.compile(r"^Trigger Eternal Screams when you Pin an? (?:target|enemy)$", re.I)
SCREAMS_NAME, SCREAMS_ID = "Eternal Screams", "EternalScreamsPlayer"
SCREAMS_INTERVAL = 0.5  # active_skill_damage_tick_interval_ms 500

# --- Kaom's Roots (1.0 unique boots), Mountain's Wake ------------------------------------------------------------------
# Mod UniqueMountainsWake1: unique_kaoms_roots_gain_unyielding_stance_every_X_ms_while_not_moving 250 ("Gain 1 Crushing
# Pressure every 0.25 seconds while stationary, up to a maximum of 15") and unique_kaoms_roots_trigger_mountains_wake_
# every_X_ms_while_moving 200 ("Consume 1 Crushing Pressure to Trigger Mountain's Wake every 0.2 seconds while moving");
# the boots grant Mountain's Wake (TriggeredMountainsWakePlayer: an Attack Slam, can_perform_skill_while_moving).
# So Pressure is banked only standing (4 a second, at most 15) and spent only moving (5 a second): the slams a second
# over the fight = min(4 x standing share, 5 x moving share) (the 15 cap never binds while each moving spell is under
# 3 s, as a dodge roll is). The build's own moving time:
# - walking all fight (PoB's conditionMoving on, the search's choose_moving): never stationary, so no Pressure: 0;
# - else the time the models' dodge rolls take (the "Time spent dodge rolling" notes, Search.rolling_share's reading):
#   the moving time; the rest standing.
# Row (not scored): walking on purpose to spend the bank, 4/9 of the fight (4 s = 5 m): 20/9 = 2.22 slams a second, at
# the cost of the stationary lines (Kaom's own included) holding only 5/9 of the fight; the search doesn't weigh that
# play yet (FOR SEARCH). MEDIUM.
MOUNTAIN_GAIN = re.compile(r"^Gain (\d+) Crushing Pressure every (\d+(?:\.\d+)?) seconds? while stationary, up to a "
                           r"maximum of (\d+)$", re.I)
MOUNTAIN_SPEND = re.compile(r"^Consume (\d+) Crushing Pressure to Trigger Mountain's Wake every (\d+(?:\.\d+)?) "
                            r"seconds? while moving$", re.I)
MOUNTAIN_NAME, MOUNTAIN_ID = "Mountain's Wake", "TriggeredMountainsWakePlayer"
MOUNTAIN_BURN = 5.0  # slams a second while moving (every 0.2 s): the row note's walk share


def screams_rate(pinned: float) -> tuple[float, str]:
    """(Eternal Screams hits a second, how) from the boss's Pinned share."""
    share = min(max(pinned, 0.0), 1.0)
    if share <= 0:
        return 0.0, "the build doesn't Pin the boss (its Pinned share 0): no scream, 0"
    rate = share / SCREAMS_INTERVAL
    return rate, (f"the boss Pinned by you {share:.0%} of the fight (the Pinned box's model), a hit every "
                  f"{SCREAMS_INTERVAL:g} s while Pinned: {rate:.2f} hits a second")


def mountain_rate(texts: list[str], moving_all: bool, rolling: float) -> tuple[float, str, float]:
    """(Mountain's Wake slams a second, how, the walk-on-purpose row's rate) from Kaom's Roots' two lines. The row
    walks bank / (bank + burn) of the fight."""
    gain = next((m for t in texts if (m := MOUNTAIN_GAIN.match(t.strip()))), None)
    spend = next((m for t in texts if (m := MOUNTAIN_SPEND.match(t.strip()))), None)
    if gain is None or spend is None:
        return 0.0, "", 0.0
    bank = float(gain.group(1)) / float(gain.group(2))  # Pressure a second while standing
    burn = 1.0 / float(spend.group(2))  # slams a second while moving, one Pressure each (x its count)
    burn_cost = float(spend.group(1)) or 1.0
    walk = bank / (bank + burn_cost * burn)  # (bank x s = burn_cost x burn x m, s + m = 1)
    row = burn * walk
    if moving_all:
        return 0.0, ("the build walks all fight (the search's moving choice): never stationary, so no Crushing "
                     "Pressure: 0"), row
    moving = min(max(rolling, 0.0), 1.0)
    rate = min(bank * (1 - moving) / burn_cost, burn * moving)
    if rate <= 0:
        return 0.0, ("the build stands while using skills and doesn't dodge roll (no moving time): the Pressure is "
                     "never spent, 0"), row
    return rate, (f"standing {1 - moving:.0%} of the fight banks {bank:g} Crushing Pressure a second, moving "
                  f"{moving:.0%} (the models' dodge rolls) spends {burn:g} a second: {rate:.2f} slams a second"), row


def item_trigger_lines(texts: list[str], skills: list, main, pinned: float, moving_all: bool,
                       rolling: float) -> tuple[list[dict], list[dict], set[int]]:
    """(mods, notes, groups to count in Full DPS) for the two triggers above. `skills` the build's models.Skill list,
    `pinned` build.enemy_shares["Pinned"], `moving_all` PoB's conditionMoving, `rolling` the dodge-roll share."""
    from builder.search import models

    mods: list[dict] = []
    notes: list[dict] = []
    groups: set[int] = set()
    plans = []
    if any(ETERNAL_SCREAMS.match(t.strip()) for t in texts):
        rate, how = screams_rate(pinned)
        plans.append((SCREAMS_NAME, SCREAMS_ID, rate, how, "Screamcatcher: Eternal Screams on the Pinned boss*",
                      "Pin the boss (Pin buildup on the main skill) to set off Eternal Screams", None))
    if any(MOUNTAIN_SPEND.match(t.strip()) for t in texts):
        rate, how, row = mountain_rate(texts, moving_all, rolling)
        if how:
            plans.append((MOUNTAIN_NAME, MOUNTAIN_ID, rate, how, "Kaom's Roots: Mountain's Wake while moving*",
                          "Stand to bank Crushing Pressure, then move (dodge roll or walk) to spend it in slams", row))
    for name, sid, rate, how, label, play, row in plans:
        if main is not None and models.granted_copy(main, name, sid) and main.skill_id:
            continue  # (the granted skill is the main skill: its own use rate stands, as item_trigger_model)
        copies = [s for s in skills if models.granted_copy(s, name, sid) and s.group is not None
                  and (main is None or s.group != main.group)]
        if not copies:
            notes.append({"label": label, "value": 0, "confidence": "HIGH",
                          "basis": f"no {name} group from the item in the build: nothing to trigger ({how})"})
            continue
        mods += [m for c in copies for m in models.in_group(models.trigger_rate(name, rate), c.group, {name})]
        if rate > 0:
            groups.update(c.group for c in copies)
        note = {"label": label, "value": round(rate, 3), "confidence": "MEDIUM" if rate > 0 else "HIGH",
                "basis": (f"{how}; PoB makes the skill but never triggers it, and its group wasn't in Full DPS (0 "
                          "before)"),
                "play": (f"{play}: without it +0; with it {rate:.2f} a second" if rate > 0 else play)}
        notes.append(note)
        if row is not None:
            notes.append({"label": f"{label[:-1]}, row: walking on purpose to spend the bank*",
                          "value": round(row, 3), "confidence": "LOW",
                          "basis": (f"walking {row / MOUNTAIN_BURN:.0%} of the fight to spend all "
                                    f"the Crushing Pressure banked standing: {row:.2f} slams a second, but the build's "
                                    "stationary lines then hold only the standing share (not weighed: FOR SEARCH)"),
                          "play": ""})
    return mods, notes, groups


# --- Daresso's Defiance (1.0 unique body armour), "+5% of Armour also applies to Elemental Damage per 5% Chance to
# Deflect that Hit" -------------------------------------------------------------------------------------------------------
# Mod UniqueArmourAppliesToElementalDamagePerXChanceToDeflect1. PoB reads the plain form "+N% of Armour also applies to
# Elemental Damage" (ModParser: ArmourAppliesToFire / Cold / LightningDamageTaken BASE N) but leaves this one's "per 5%
# Chance to Deflect that Hit" over (still5.tsv), so it counted 0. Given as the plain line at N = 5 x floor(chance / 5),
# the chance PoB's DeflectChance (a round behind: Deflection the assumptions add, Daresso's Dance's among them, is in it
# the pass after). MEDIUM: "that Hit" read as the build's steady chance (no per-hit modifier of Deflect chance read);
# "per 5%" taken as whole steps (PoE's usual rounding for "per X").
ARMOUR_PER_DEFLECT = re.compile(r"^\+?(\d+(?:\.\d+)?)% of Armour also applies to Elemental Damage per (\d+(?:\.\d+)?)% "
                                r"Chance to Deflect that Hit$", re.I)
ARMOUR_DEFLECT_TAG = "ArmourPerDeflect"


def armour_per_deflect(texts: list[str], deflect: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for ARMOUR_PER_DEFLECT at `deflect` (PoB's DeflectChance, %)."""
    from builder.search.models import line

    found = [m for t in texts if (m := ARMOUR_PER_DEFLECT.match(t.strip()))]
    if not found:
        return [], []
    label = "Armour also applies to Elemental Damage per Deflect chance*"
    total = sum(float(m.group(1)) * math.floor(max(deflect, 0.0) / float(m.group(2)))
                for m in found if float(m.group(2)) > 0)
    if total <= 0:
        return [], [{"label": label, "value": 0, "confidence": "HIGH",
                     "basis": f"Deflect chance {deflect:.1f}%, under one step: 0",
                     "play": "Raise your Deflection Rating to make Armour count against Elemental Damage"}]
    return [line("+1% of Armour also applies to Elemental Damage", total, tag=ARMOUR_DEFLECT_TAG)], [{
        "label": label, "value": f"+{total:g}%", "confidence": "MEDIUM",
        "basis": (f"PoB's Deflect chance {deflect:.1f}% (a round behind), whole steps: +{total:g}% of Armour against "
                  "Fire, Cold and Lightning hits (PoB reads the plain line; it left 'per ... Deflect' over: 0 before)"),
        "play": f"each 5% Deflect chance adds 5% of Armour against Elemental hits (now +{total:g}%)"}]


# --- Fidelio (1.0 unique helmet), "Chance to Deflect Hits is Lucky if Stealth has broken Recently" ---------------------
# Mod UniqueLuckyDeflectionIfBrokenStealthRecently1; PoB reads "chance to deflect is lucky" (flag DeflectIsLucky,
# CalcDefence: 1 - (1 - p)^2) but not this conditional form (still5.tsv: "PoB parses nothing"). The build's own Stealth:
# Fidelio also carries "Trigger Curtain Call when your Marks Activate", and Curtain Call (CurtainCallPlayer) "grants you
# Stealth" on each Mark Activation, so its Stealth entries a second = the build's Mark Activations (models.
# mark_activations, the reader conditions' Mark rows use), and each entry breaks soon after (an Ambush or a Hit;
# stealth.stealth_breaks). "Recently" (4 s): the share 1 - e^(-4 x entries a second). Other Stealth sources (Shroud,
# Duplicity, the Assassin's: preview/stealth.ambush_model, which publishes no rate) aren't read: an UNDERCOUNT, named.
# The blend p + share x p(1 - p) is given to PoB as BASE Deflection Rating: PoB's chance is 150 - 150A / (A + 0.12R)
# (CalcDefence deflectChance, the boss's accuracy A cancels), so the rating for a target chance is R x (1/q' - 1) /
# (1/q - 1), q = (150 - chance) / 150. MEDIUM: PoB rounds the chance and caps it (DeflectionChanceCap) before its own
# Lucky step; this blend is capped with the rating, slightly lower near the cap.
LUCKY_DEFLECT_STEALTH = re.compile(r"^Chance to Deflect Hits is Lucky if Stealth has broken Recently$", re.I)
CURTAIN_CALL = re.compile(r"^Trigger Curtain Call when your Marks Activate$", re.I)
RECENTLY = 4.0
LUCKY_DEFLECT_TAG = "LuckyDeflectStealth"


def rating_for(rating: float, chance: float, target: float) -> float:
    """The Deflection Rating PoB turns into `target` % where `rating` gives `chance` % (the formula above)."""
    q, q2 = (150 - chance) / 150, (150 - target) / 150
    if rating <= 0 or chance <= 0 or q <= 0 or q >= 1 or q2 <= 0:
        return rating
    return rating * (1 / q2 - 1) / (1 / q - 1)


def lucky_deflect_stealth(texts: list[str], chance: float, rating: float, entries: float,
                          how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for LUCKY_DEFLECT_STEALTH: `chance` PoB's DeflectChance (%), `rating` its DeflectionRating,
    `entries` Stealth entries a second (Curtain Call's: the Mark Activations), `how` their basis."""
    if not any(LUCKY_DEFLECT_STEALTH.match(t.strip()) for t in texts):
        return [], []
    label = "Fidelio: Lucky Deflect chance after Stealth breaks*"
    share = 1 - math.exp(-RECENTLY * max(entries, 0.0))
    if share <= 0 or chance <= 0:
        why = (f"no Stealth from this build's read sources ({how}; Shroud / Duplicity / Assassin Stealth not read, an "
               "UNDERCOUNT)" if share <= 0 else "no Deflect chance to make Lucky")
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "basis": f"{why}: 0",
                     "play": "Activate Marks (Curtain Call grants Stealth) to keep Deflect Lucky"}]
    p = chance / 100
    target = 100 * (p + share * p * (1 - p))
    added = rating_for(rating, chance, target) - rating
    from builder.search.models import raw_mod

    return [raw_mod("DeflectionRating", "BASE", added, tag=LUCKY_DEFLECT_TAG)], [{
        "label": label, "value": f"Deflect {chance:.1f}% -> {target:.1f}%", "confidence": "MEDIUM",
        "basis": (f"Stealth broken in the past {RECENTLY:g} s {share:.0%} of the fight ({entries:.3f} Stealth entries a "
                  f"second: {how}); Lucky then, PoB's {chance:.1f}% otherwise: given as +{added:,.0f} Deflection Rating "
                  "(PoB's own formula); other Stealth sources not read (an UNDERCOUNT)"),
        "play": f"without Mark Activations Deflect {chance:.1f}%; with them {target:.1f}%"}]
