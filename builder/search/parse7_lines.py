"""PARSE7 (16 Dec 2026): 1.0 unique lines that trigger an item-granted skill, each at the build's own rate.

PoB parses each unique's "Grants Skill: Level (1-20) X" line (ModCache ExtraSkill), so the skill has its own group
(fromItem), but not the trigger line ("PoB parses nothing": scratch/parse5/still5.tsv), and the search never puts an
item's group in Full DPS by itself (models.item_trigger_model's note, MECHB36). As there, each model gives the granted
skill's copies a trigger rate (models.trigger_rate, in_group) and returns their groups to count in Full DPS.
Readers searched first (the manager's 16 Dec rule): git grep over parse-3 and 13 lane tips (scratch/parse6/readers2.sh,
builder engine ledger): no reader of either line; PARSE6's no-model screens POE2T29751-29754 moved nothing.
"""
from __future__ import annotations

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
