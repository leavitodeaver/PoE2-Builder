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
# (PARSE8, RESEARCH116 C11, the manager 16 Dec 08:51: an UNDERCOUNT) The skill also carries spells_can_extract_impale and
# extract_up_to_X_additional_impale_stacks_on_hit 2 (constantStats, every level; PoB 1.0 overlay Skills/other.lua
# EternalScreamsPlayer; R116 C11 from the game files): "Extracts up to 2 additional Impales on Hit". Nothing read it:
# the bridge's setImpale gives an Extracting share to Attacks only and reads the extra-Impale stat on supports only
# (checked: engine/bridge.lua setImpale; models.impale_parts), so a Screamcatcher Impale build's screams Extracted
# nothing. Now each scream hit (screams_rate: the Pinned share / 0.5 s) Extracts 1 + 2 Impales, a source of
# Extractions in assumptions.impale beside the other groups' (models.impale_others: strongest Impales first, up to
# the Impales there are); the 1.0 cap (a hit that can inflict Impale can't Extract) applies from its own row's Impale
# chance where the build has its group (models.impale_extract_share). "Up to": no more than the boss holds (the flow
# caps it). MEDIUM (the Spell Extracting at all: the stat's text, UNVERIFIED in game).
SCREAMS_EXTRA_IMPALES = 2  # extract_up_to_X_additional_impale_stacks_on_hit


def screams_impale_source(pinned: float, row: dict | None) -> tuple[str, float, dict] | None:
    """(PARSE8, the note above) Eternal Screams as an Impale-Extracting source for models.impale_others:
    (name, hits a second, row), its row the group's useRates row if the build has one (its Impale chance, crit), with
    its Extracting share 1 and 1 + 2 Impales an Extraction; None when the boss isn't Pinned."""
    rate, _how = screams_rate(pinned)
    if rate <= 0:
        return None
    base = dict(row or {})
    base.update({"LedgerImpaleExtract": 1.0, "LedgerImpaleExtractEach": 1.0 + SCREAMS_EXTRA_IMPALES, "speed": 0,
                 "HitChance": 100, "TotalDPS": 0})
    return f"{SCREAMS_NAME} (Screamcatcher, the Pinned boss)", rate, base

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
# - (U426, an UNDERCOUNT: 0 on every build whose models charge no roll) the fight's own dodge rolls, which the build makes
#   anyway (assumptions.fight_rolls: THE USER's 2 in 3 of the boss's telegraphed attacks, one roll a map pack), are moving
#   time too, and free: the fight already needs them;
# - (U426) a main skill you can use while moving (pob_audit2.usable_while_moving, no channel) lets you walk round the boss
#   as you attack: the best share, below, at no cost, unless another "while stationary" line keeps you standing;
# - (U426) any other main skill stops while you move. Moving on purpose is then a play the search chooses
#   (inner.choose_roll_pace, assumptions.mountain_pace): the main skill pays the time, and it's kept where the full score is
#   higher; without that choice only the fight's own moves count.
# The best share: the time in which what you bank standing is just spent moving, 4/9 of the fight (4 s = 5 m): 20/9 = 2.22
# slams a second. More moving banks less, less moving spends less. MEDIUM: that you stay within reach as you move (round
# the boss, not away from him) is the player's doing.
MOUNTAIN_GAIN = re.compile(r"^Gain (\d+) Crushing Pressure every (\d+(?:\.\d+)?) seconds? while stationary, up to a "
                           r"maximum of (\d+)$", re.I)
MOUNTAIN_SPEND = re.compile(r"^Consume (\d+) Crushing Pressure to Trigger Mountain's Wake every (\d+(?:\.\d+)?) "
                            r"seconds? while moving$", re.I)
MOUNTAIN_NAME, MOUNTAIN_ID = "Mountain's Wake", "TriggeredMountainsWakePlayer"
MOUNTAIN_BURN = 5.0  # slams a second while moving (every 0.2 s): the row note's walk share
# (U426, AUD1, 31 Dec: an OVERCOUNT, the whole of it on a build that fights from 5 m) Where the Slam lands: your own movement sets it off
# and its stat set holds no projectile, no range and no target (TriggeredMountainsWakePlayer, 27643583: a Slam of 20 = 2 m; "Impact
# radius is 2 metres"), so it lands at you (MEDIUM: its ActiveSkills row has no description). The boss is hit from within
# conditions.around_reach alone, as U416's three; the search also tries standing there (conditions.around_places).
MOUNTAIN_METRES = 2.0


def screams_rate(pinned: float) -> tuple[float, str]:
    """(Eternal Screams hits a second, how) from the boss's Pinned share."""
    share = min(max(pinned, 0.0), 1.0)
    if share <= 0:
        return 0.0, "the build doesn't Pin the boss (its Pinned share 0): no scream, 0"
    rate = share / SCREAMS_INTERVAL
    return rate, (f"the boss Pinned by you {share:.0%} of the fight (the Pinned box's model), a hit every "
                  f"{SCREAMS_INTERVAL:g} s while Pinned: {rate:.2f} hits a second")


def mountain_share(texts: list[str]) -> float:
    """(U426) The share of the fight to move that spends just what you bank standing: bank / (bank + burn); 0 without both lines."""
    row = mountain_rate(texts, False, 0.0)[2]
    spend = next((m for t in texts if (m := MOUNTAIN_SPEND.match(t.strip()))), None)
    return row * float(spend.group(2)) if row > 0 and spend is not None else 0.0


def mountain_rate(texts: list[str], moving_all: bool, rolling: float, own: float = 0.0,
                  walks: str = "") -> tuple[float, str, float]:
    """(Mountain's Wake slams a second, how, the best share's rate) from Kaom's Roots' two lines. The best share moves
    bank / (bank + burn) of the fight. `rolling` the share the models charge as rolling, `own` (U426) the share of the rolls
    the build makes anyway or on purpose, `walks` the main skill you can walk with at no cost ("": none)."""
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
    moving = min(max(rolling, own, 0.0), 1.0)
    whose = "the models' dodge rolls" if rolling >= own else "your dodge rolls"
    if walks and moving < walk:  # (rolls past it bank less than you spend: they stand as they are)
        moving, whose = walk, f"walking round the boss while you use {walks}, which you can use while moving"
    rate = min(bank * (1 - moving) / burn_cost, burn * moving)
    if rate <= 0:
        return 0.0, ("the build stands while using skills and doesn't dodge roll (no moving time): the Pressure is "
                     "never spent, 0"), row
    return rate, (f"standing {1 - moving:.0%} of the fight banks {bank:g} Crushing Pressure a second, moving "
                  f"{moving:.0%} ({whose}) spends {burn:g} a second: {rate:.2f} slams a second"), row


def item_trigger_lines(texts: list[str], skills: list, main, pinned: float, moving_all: bool,
                       rolling: float, place: tuple[float, float] | None = None, own: float = 0.0,
                       walks: str = "") -> tuple[list[dict], list[dict], set[int]]:
    """(mods, notes, groups to count in Full DPS) for the two triggers above. `skills` the build's models.Skill list,
    `pinned` build.enemy_shares["Pinned"], `moving_all` PoB's conditionMoving, `rolling` the dodge-roll share, `place` (U426: the metres
    you stand from the boss, the metres from which Mountain's Wake reaches him), None: beside him; `own`, `walks` (U426):
    mountain_rate's."""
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
        rate, how, row = mountain_rate(texts, moving_all, rolling, own, walks)
        play = "Stand to bank Crushing Pressure, then move (dodge roll or walk) to spend it in slams"
        if how and place is not None and place[0] > place[1] + 1e-9:
            how = (f"the slams land around you and reach the boss from {place[1]:.1f} m; this build fights from {place[0]:g} m: 0. "
                   f"Row, within reach: {rate:.2f} a second ({how}). The search tries standing there and keeps what scores better")
            play, rate, row = f"The slams land around you: step within {place[1]:.1f} m of the boss for them", 0.0, None
        if row is not None and rate >= row - 1e-9:  # (U426: the best share already)
            row = None
        if how:
            plans.append((MOUNTAIN_NAME, MOUNTAIN_ID, rate, how, "Kaom's Roots: Mountain's Wake while moving*", play, row))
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
            notes.append({"label": f"{label[:-1]}, row: moving on purpose to spend the bank*",
                          "value": round(row, 3), "confidence": "LOW",
                          "basis": (f"moving {row / MOUNTAIN_BURN:.0%} of the fight spends all "
                                    f"the Crushing Pressure banked standing: {row:.2f} slams a second. The main skill pays that "
                                    "time, or another \"while stationary\" line does; the search weighs moving on purpose and "
                                    "keeps what scores better"),
                          "play": ""})
    return mods, notes, groups


# --- Keelhaul (1.0 unique belt), "Trigger Geyser Skill when you use a Flask" (PARSE10) --------------------------------
# Mod UniqueGrantsTriggeredGeyserSkill1 (trigger_geyser_on_flask_use); 1.0.0 patch notes: "Trigger Geyser Skill on
# nearby enemy when using a Flask" (RESEARCH116 C10: on the boss, MEDIUM-HIGH). Its level is the item's ROLL, "Grants
# Skill: Level (1-20) Geyser" (THE USER 8 / 17 Dec: poe2db shows one copy's roll, never a fixed level; items-17 58c38f850
# writes the grant so; PoB runs the Geyser group at the rolled level, capped by the character's attributes; ROLLCHECK1). Geyser (GeyserPlayer, PoB 1.0 overlay Skills/act_int.lua 26650): a 6 s ground geyser, radius 1.2 m,
# a hit every 0.15 s (hitTimeOverride, so PoB scores ONE geyser pulsing nonstop whatever its trigger rate: CalcOffence
# 3247-3249), limit 15. So with u Flask uses a second (passive_models.flask_uses: the Life and the Mana Flask, each at
# its own charges; no flat rate) the geysers up are min(15, u x its duration), each hitting while the boss stays in it
# (every overlapping geyser hitting the boss: MEDIUM, RESEARCH120 B16; a row for one at a time; AUDIT100 406f; where they land: RESEARCH122 W5, on or between
# nearby enemies, all on the boss only while it is alone, LOW-MEDIUM, labelled in the note)
# (conditions.ground_stay, the boss walking out: the one rule). Model: the Geyser group in Full DPS, its entry x geysers
# up x the stay share. Charms read as not Flasks (KW 306 "Charms ... Similar to Flasks": a separate kind; RESEARCH120 B16:
# the text links Flask, MEDIUM-HIGH). No Flask equipped or no Geyser group (the item's "Grants Skill: Level (1-20)
# Geyser" line makes it: items-17 58c38f850): 0, said. Geyser's own area mods aren't read (base 1.2 m: lower).
GEYSER_LINE = re.compile(r"^Trigger Geyser Skill (?:on nearby enemy )?when (?:you use|using) a Flask$", re.I)
GEYSER_NAME, GEYSER_ID = "Geyser", "GeyserPlayer"
GEYSER_SECONDS, GEYSER_RADIUS, GEYSER_LIMIT = 6.0, 1.2, 15


def geyser_up(uses: float, seconds: float = GEYSER_SECONDS, limit: int = GEYSER_LIMIT) -> float:
    """Geysers up on average at `uses` Flask uses a second, each lasting `seconds`, at most `limit`."""
    return min(float(limit), max(uses, 0.0) * max(seconds, 0.0))


def geyser_model(texts: list[str], skills: list, main, uses: float, uses_how: str, stay: tuple[float, float, str],
                 seconds: float = GEYSER_SECONDS) -> tuple[list[dict], set[int]]:
    """(notes, groups to count in Full DPS) for GEYSER_LINE; the scale rides in the note's "full_dps" (the entry
    scales, as models.verisium_model). `stay` conditions.ground_stay's (share, fixed-move row, how)."""
    from builder.search import models

    if not any(GEYSER_LINE.match(t.strip()) for t in texts):
        return [], set()
    label = "Keelhaul: Geyser on each Flask use*"
    if main is not None and models.granted_copy(main, GEYSER_NAME, GEYSER_ID) and main.skill_id:
        return [], set()  # (Geyser is the main skill: its own scoring stands)
    copies = [s for s in skills if models.granted_copy(s, GEYSER_NAME, GEYSER_ID) and s.group is not None]
    if not copies:
        return [{"label": label, "value": 0, "confidence": "HIGH",
                 "basis": "no Geyser group from the item in the build (its 'Grants Skill: Level (1-20) Geyser' line, "
                          "the item's rolled level): nothing to trigger, 0"}], set()
    up = geyser_up(uses, seconds)
    share = min(max(stay[0], 0.0), 1.0)
    scale = up * share
    if scale <= 0:
        return [{"label": label, "value": 0, "confidence": "HIGH",
                 "basis": f"{uses_how or 'no Flask use'}: no geyser, 0",
                 "play": "Use a Flask to raise a Geyser under the boss"}], set()
    return [{"label": label, "value": round(scale, 3), "confidence": "MEDIUM",
             "basis": (f"{uses:.3f} Flask uses a second ({uses_how}) x {seconds:g} s = {up:.2f} geysers up (limit "
                       f"{GEYSER_LIMIT}); the boss in a geyser {share:.0%} of its time ({stay[2] or 'it stands'}): "
                       f"PoB's one-geyser entry x {scale:.2f}. Every geyser up hits the boss, as they rise on it "
                       "(overlapping geysers each hit: MEDIUM, RESEARCH120 B16; the data holds no rule, AUDIT100 406f). "
                       "They land on or between NEARBY ENEMIES (RESEARCH122 W5, video: 3-8 columns at once, several on "
                       "the boss): on the boss every time only while it is alone (LOW-MEDIUM); with its adds out some "
                       "land on them (not modelled: fewer on the boss, a lower row). Rows: overlapping geysers not "
                       f"stacking (one at a time) x{min(up, 1.0) * share:.2f}; the boss always inside x{up:.2f}. Charms "
                       "don't trigger it (RESEARCH120 B16, MEDIUM-HIGH: the text links Flask). Geyser's area mods not "
                       "read (lower)"),
             "play": f"Use your Flasks on cooldown with the boss in reach: without it +0; with it {up:.1f} geysers up",
             "full_dps": {GEYSER_NAME: scale}}], {c.group for c in copies}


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
# stealth.stealth_breaks). "Recently" (4 s): the share 1 - e^(-4 x entries a second). (PARSE20) Every Stealth source
# the Ambush model reads counts: preview/stealth.ambush_model publishes build.stealth_entries (Shroud at its use rate,
# Duplicity, the Assassin's entries, Curtain Call capped by its 0.5 s cooldown; a round behind; Shadowstep added in
# Assumptions.models at its PoB use rate unless published), which replaces the
# Mark-Activation reading when it is there (stealth_entries_read; it holds Curtain Call, so never both).
# Eclipse gives none here: it makes Attacks count as used from Stealth (missing2.eclipse) and enters none, so no Stealth
# breaks (a reading, UNVERIFIED).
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


def stealth_entries_read(published, curtain_rate: float, curtain_how: str) -> tuple[float, str, bool]:
    """(PARSE20) (Stealth entries a second, how, every read source) for LUCKY_DEFLECT_STEALTH: preview/stealth's
    build.stealth_entries ({"rate", "how", "parts"}) when it was published (it already counts Curtain Call, at its
    cooldown), else the Mark-Activation reading of Curtain Call alone (the 1.0 preview off, or no pass yet)."""
    if isinstance(published, dict) and "rate" in published:
        rate = max(float(published.get("rate") or 0.0), 0.0)
        return rate, ("every Stealth source read: " + (published.get("how") or "none used")), True
    return curtain_rate, curtain_how, False


def lucky_deflect_stealth(texts: list[str], chance: float, rating: float, entries: float,
                          how: str, lucky_already: bool = False,
                          all_sources: bool = False) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for LUCKY_DEFLECT_STEALTH: `chance` PoB's DeflectChance (%), `rating` its DeflectionRating,
    `entries` Stealth entries a second (Curtain Call's: the Mark Activations), `how` their basis, `lucky_already`
    PoB's own DeflectIsLucky flag is on (AUDIT99 A67-377: Glancing Blows, or "Chance to Deflect is Lucky while on Low
    Life" while PoB holds Low Life; Lucky doesn't stack, so the line adds nothing then); `all_sources`: `entries` is
    stealth_entries_read's total of every read Stealth source (PARSE20), not Curtain Call's alone."""
    unread = ("Eclipse counts for none (it makes Attacks count as used from Stealth, entering none: a reading, UNVERIFIED)"
              if all_sources
              else "no Shroud / Duplicity / Assassin Stealth published this pass (none in the build, or the 1.0 preview off)")
    if not any(LUCKY_DEFLECT_STEALTH.match(t.strip()) for t in texts):
        return [], []
    label = "Fidelio: Lucky Deflect chance after Stealth breaks*"
    if lucky_already:
        return [], [{"label": label, "value": 0, "confidence": "HIGH",
                     "basis": (f"Deflect is already Lucky in PoB (DeflectIsLucky: Glancing Blows, or Lucky Deflect on "
                               f"Low Life while on Low Life; PoB's {chance:.1f}% holds it): Lucky doesn't stack, 0"),
                     "play": "this line adds nothing beside Glancing Blows or a Lucky-on-Low-Life Deflect"}]
    share = 1 - math.exp(-RECENTLY * max(entries, 0.0))
    if share <= 0 or chance <= 0:
        why = (f"no Stealth from this build's read sources ({how}; {unread})" if share <= 0
               else "no Deflect chance to make Lucky")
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
                  f"(PoB's own formula); {unread}"),
        "play": (f"without entering Stealth Deflect {chance:.1f}%; with it {target:.1f}%" if all_sources
                 else f"without Mark Activations Deflect {chance:.1f}%; with them {target:.1f}%")}]


# --- Shattered Moon (1.0 unique wand), "Trigger Blood Moon Crystals on Hitting a Bleeding and Frozen target" ----------
# Mod UniqueSkillBloodMoonCrystals1 (trigger_blood_moon_crystals_on_hitting_bleeding_frozen_enemy); the wand also has
# "Grants Skill: Level (1-20) Bloodmoon Crystals" (TriggeredBloodMoonCrystalPlayer; the line spells it "Blood Moon").
# The skill (PoB 1.0 overlay Skills/other.lua): "Fires explosive blood-filled Fragments which deal Physical Damage in an
# Area based on a percentage of the expected Damage of the Bleeding on the target. Cannot inflict Bleeding."; 4
# fragments a use, fired 0.4-2.5 m (skill_fragment_min / max_firing_distance 4 / 25), radius 1 m, detonating after 1.5 s;
# cooldown 0.33 s (3 stored uses, which only buffer bursts); its damage stat triggered_blood_moon_crystals_physical_
# damage_equal_to_x_permilliage_of_remaining_bleed_damage, 71 at level 1 + 1 a level (90 at 20; items roll to level 20,
# the user's 8 Dec rule). PoB maps no damage to that stat (checked: no use in PoB's SkillStatMap / Modules or the
# overlay), so the group scores 0 (PoB 0.23.1 had no row; the 1.0 overlay has one, still without damage: r10_models10's
# FRAGMENT_SKILLS_OWN_MODEL). Modelled as Haemocrystals (models.haemocrystals_model, COV72 / COV74), whose
# crystals deal "8% of the remaining Bleed damage" the same way:
# - uses a second: the main skill's hits (at its share of the fight) on the boss while it is Bleeding AND Frozen (the
#   Bleeding box's model, conditions.ailment_uptime; the Frozen box's, build.ailment_uptimes; taken as independent,
#   MEDIUM; row: the smaller share, as if they always overlap), at most one per 0.33 s (models.cooldown_trigger_rate);
# - "only one [Fragment] can damage a single enemy" (KeywordPopups Fragment; r10_models10): one hit a use, when any of
#   the 4 lands within 1 m (x your Area) + the boss's hit radius of it: 1 - (1 - reach)^4, each uniform over the
#   0.4-2.5 m ring (MEDIUM);
# - each hit 90 / 1000 of the Bleed's remaining damage: PoB's Bleed DPS of the main skill x (its duration - the time
#   since the last hit refreshed it, min(duration, 1 / hits)) (Haemocrystals' reading), x your generic Damage / Physical
#   and Fragment Skill modifiers (R95-4, as Haemocrystals: Spell-flagged lines not read, lower), less the boss's Armour
#   (a Physical Hit, at most 75%).
# (MECHR65, an UNDERCOUNT) "on Hitting" names no skill: your other skills' hits (follow_ups.side_hits, each at its use rate; a
# totem's left out) Trigger it too, sharing its 0.33 s. The Bleed is still the main skill's, refreshed by its own hits alone.
BLOOD_MOON = re.compile(r"^Trigger Blood ?Moon Crystals on Hitting a Bleeding and Frozen (?:target|enemy)$", re.I)
BLOOD_MOON_PERMILLE = 90.0  # level 20 (71 at level 1, +1 a level)
BLOOD_MOON_COOLDOWN = 0.33
BLOOD_MOON_FRAGMENTS = 4
BLOOD_MOON_RADIUS = 1.0  # active_skill_base_area_of_effect_radius 10
BLOOD_MOON_RING = (0.4, 2.5)  # skill_fragment_min / max_firing_distance 4 / 25
BLOOD_MOON_FUSE = 1.5  # base_skill_detonation_time 1500
BLOOD_MOON_ARMOUR_CAP = 0.75


def blood_moon_reach(boss_radius: float, area_inc: float = 0.0) -> float:
    """The share of a use with at least one of its 4 Fragments within reach of the boss (see above)."""
    radius = BLOOD_MOON_RADIUS * math.sqrt(max(1 + area_inc / 100, 0.0)) + max(boss_radius, 0.0)
    lo, hi = BLOOD_MOON_RING
    one = min(1.0, max(0.0, (min(radius, hi) ** 2 - lo ** 2) / (hi ** 2 - lo ** 2))) if radius > lo else 0.0
    return 1 - (1 - one) ** BLOOD_MOON_FRAGMENTS


def blood_moon_model(hits: float, bleeding: float, frozen: float, bleed_dps: float, duration: float,
                     boss_radius: float, *, scale: float = 1.0, area_inc: float = 0.0, armour: float = 0.0,
                     scale_how: str = "", side: list[tuple[str, float]] = ()) -> tuple[float, list[dict]]:
    """(added DPS, notes): `hits` the main skill's hits a second at its share of the fight, `bleeding` / `frozen` the
    boss's shares, `bleed_dps` the main skill's Bleed DPS (PoB), `duration` the Bleed's (s); `side` your other skills'
    (name, hits a second), which Trigger it too."""
    from builder.search.models import cooldown_trigger_rate, trigger_stored

    label = "Shattered Moon: Bloodmoon Crystals on the Bleeding and Frozen boss*"
    both = min(max(bleeding, 0.0), 1.0) * min(max(frozen, 0.0), 1.0)
    if hits <= 0 or both <= 0 or bleed_dps <= 0 or duration <= 0:
        why = ("no hit" if hits <= 0 else "no Bleed DPS to take a share of" if bleed_dps <= 0 or duration <= 0
               else f"the boss is never both Bleeding ({bleeding:.0%}) and Frozen ({frozen:.0%})")
        return 0.0, [{"label": label, "value": "+0", "confidence": "MEDIUM", "basis": f"{why}: no Crystals, 0",
                      "play": "Bleed and Freeze the boss, then hit it, to fire Bloodmoon Crystals"}]
    others = sum(h for _, h in side)
    stored = trigger_stored("TriggeredBloodMoonCrystalPlayer")  # (MECHR67, D74: 3 uses, not 1)
    uses = cooldown_trigger_rate(hits + others, both, BLOOD_MOON_COOLDOWN, stored)
    upper = cooldown_trigger_rate(hits + others, min(bleeding, frozen), BLOOD_MOON_COOLDOWN, stored)
    reach = blood_moon_reach(boss_radius, area_inc)
    remaining = max(duration - min(duration, 1.0 / hits), 0.0)
    raw = BLOOD_MOON_PERMILLE / 1000 * bleed_dps * remaining * max(scale, 0.0)
    cut = min(armour / (armour + 10 * raw), BLOOD_MOON_ARMOUR_CAP) if armour > 0 and raw > 0 else 0.0
    each = raw * (1 - cut)
    dps = uses * reach * each
    return dps, [{"label": label, "value": f"+{dps:,.1f} DPS", "confidence": "MEDIUM",
                  "basis": (f"{hits:.2f} hits a second on the boss"
                            + "".join(f" + {n} {h:.2f}" for n, h in side) + f", {both:.0%} of them while it is Bleeding "
                            f"({bleeding:.0%}) and Frozen ({frozen:.0%}) (taken as independent), at most one use per "
                            f"{BLOOD_MOON_COOLDOWN:g} s: {uses:.3f} uses a second; {reach:.0%} with a Fragment within "
                            f"reach (only one can hit the boss); each {BLOOD_MOON_PERMILLE:g}/1000 of the Bleed's "
                            f"remaining {bleed_dps:,.0f} x {remaining:.2f} s, x{scale:.2f} ({scale_how or 'no modifiers read'}),"
                            f" less {cut:.0%} to the boss's Armour = {each:,.0f}. Row: Bleeding and Frozen always "
                            f"together: {upper * reach * each:,.1f} DPS. PoB maps no damage to the skill (0 before); "
                            "Spell-flagged modifiers not read (lower)"),
                  "play": (f"Keep the boss Bleeding and Frozen and hit it: without it +0; with it +{dps:,.1f} DPS")}]


def blood_moon_crystals(build, stats: dict, main) -> tuple[float, list[dict]]:
    """(added DPS, notes) for BLOOD_MOON from the build (the gatherer of blood_moon_model's inputs)."""
    from builder.search import assumptions, bosses, conditions, follow_ups, models, r10_models10

    sums = ["ModSum:INC:Damage", "ModSum:INC:PhysicalDamage", "ModSum:MORE:Damage", "ModSum:MORE:PhysicalDamage",
            "ModSum:INC:AreaOfEffect"]
    got = build.call("stats", fields=["Speed", "HitChance", "BleedDuration", "BleedDPS", "BleedChancePerHit",
                                      "PhysicalHitAverage"] + sums)
    shared = assumptions.with_main_share(build, got, main)
    hits = (models.number(models.at_main_share(shared, per_use=False).get("Speed"))
            * (models.number(got.get("HitChance")) or 100.0) / 100.0)
    bleeding = conditions.ailment_uptime(shared, "Bleed")
    frozen = models.ailment_up_of(build)[0].get("Freeze", 0.0)
    duration = models.number(got.get("BleedDuration")) or conditions.AILMENT_DURATION["Bleed"]
    texts = [line["text"] for line in (build.call("sourceLines").get("lines") or [])]
    frag = r10_models10.fragment_sums(texts)
    inc = (models.number(got.get("ModSum:INC:Damage")) + models.number(got.get("ModSum:INC:PhysicalDamage"))
           + models.haemo_flagged_inc(texts)[0] + frag["damage"])
    more = models.number(got.get("ModSum:MORE:Damage")) + models.number(got.get("ModSum:MORE:PhysicalDamage"))
    scale = max(1 + inc / 100, 0.0) * max(1 + more / 100, 0.0)
    area = models.number(got.get("ModSum:INC:AreaOfEffect")) + r10_models10.fragment_area_inc("Bloodmoon Crystals", frag)
    config = build.call("getConfig")["input"]
    armour = (models.number(config.get("enemyArmour"))
              or models.number(bosses.defence_vars(bosses.of(stats).name)["enemyArmour"]))
    if config.get("conditionEnemyArmourBroken"):
        broken = models.number(config.get("multiplierArmourBreak"))
        armour = max(armour - broken, 0.0) if broken >= 1 else 0.0
    return blood_moon_model(hits, bleeding, frozen, models.number(got.get("BleedDPS")), duration,
                            bosses.hit_radius(stats)[0], scale=scale, area_inc=area, armour=armour,
                            side=follow_ups.side_hits(build), scale_how=f"+{inc:g}% increased, +{more:g}% more Damage / Physical")
