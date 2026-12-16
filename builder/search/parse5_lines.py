"""(PARSE5 row 4) 1.0 item lines PoB can't read: Divine Strikes while your Armour is Fully Broken (Pledge of Absolution) and
Death's Hand's "All Damage dealt by Minions Contributes to Freeze Buildup". Each from the build's own rates.

Game data 27404403 (checked: every Stats id holding divine_strike / armour_break / broken / freeze with minion, with the
Mods rows carrying each, scratch/parse4/statgrep.py; texts from 1.0 PoB data StatDescriptions/stat_descriptions.lua;
second source: poe2db UNVERIFIED, not read):
- divine_strikes_buff_grant_while_armour_fully_broken (UniqueDivineStrikesWhileArmourFullyBroken1: Pledge of Absolution);
  divine_strikes_while_on_low_energy_shield (HandWrapsUniqueDivineStrikesWhileOnLowEnergyShield1: not offered, not read
  here); has_divine_strikes has no Mods row.
- KeywordPopups DivineStrikes (1.0): "Strikes deal Splash Damage / 100% of your Splash Damage is Converted to Lightning /
  Strikes Gain 15% of your Damage as Extra Lightning Damage". On the lone boss only the last part counts: Splash is "an
  additional Hit to OTHER enemies around the one hit by the Strike" (KeywordPopups MeleeSplash).
- The wearer's own Armour (KeywordPopups ArmourBreak: Armour Broken to 0 is Fully Broken "for 15 seconds, or 4 seconds for
  players"): Broken by "Break your Armour equal to N% of Physical Damage you deal with Hits"
  (armour_break_physical_damage_%_dealt_as_armour_break_to_self, the same gloves 1%) and "Hits against you Break Armour
  equal to N% of Physical Damage" (hits_against_self_have_armour_break_physical_damage_%_dealt_as_armour_break, (40-60)%
  on the same gloves), scaled by "N% increased / reduced Armour Break taken" (armour_break_taken_+%); none with "Your
  Armour cannot be Broken" (cannot_be_armour_broken).
- minion_all_damage_can_freeze (UniqueAllMinionDamageCanFreeze1: Death's Hand).
"""
from __future__ import annotations

import re

from builder.search.models import duration_scale, raw_mod

DIVINE_ARMOUR = re.compile(r"^You have Divine Strikes while your Armour is Fully Broken$", re.I)
SELF_BREAK = re.compile(r"^Break your Armour equal to (\d+(?:\.\d+)?)% of Physical Damage you deal with Hits$", re.I)
TAKEN_BREAK = re.compile(r"^Hits against you Break Armour equal to (\d+(?:\.\d+)?)% of Physical Damage$", re.I)
NO_BREAK = re.compile(r"^Your Armour cannot be Broken$", re.I)
BREAK_TAKEN = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Armour Break taken$", re.I)
PLAYER_FULL_BREAK = 4.0  # (KeywordPopups ArmourBreak, 1.0: "or 4 seconds for players")
DIVINE_GAIN = 15.0  # (KeywordPopups DivineStrikes: "Strikes Gain 15% of your Damage as Extra Lightning Damage")
DIVINE_TAG = "DivineStrikes"
SELF_ARMOUR_TAG = "SelfArmourBreak"
# a Strike skill: read by FIXUP2's context.is_strike (the Strike type under 1.0's or PoB's name, MeleeSingleTarget, or
# the gem's strike tag; POE2T29733: Ice Strike's types hold MeleeSingleTarget). TRAIN185 merge: parse-3's own
# STRIKE_TYPES copy dropped for the shared helper (the manager's merge note).
DIVINE_FIELDS = ["Armour", "PhysicalHitAverage", "MainHand.PhysicalHitAverage", "AverageHit", "MainHand.AverageHit",
                 "TotalDPS", "Evasion", "EvadeChance", "EffectiveBlockChance", "EffectiveProjectileBlockChance",
                 "enemySkillTime", "PhysicalTakenHit"]
MINION_FREEZE = re.compile(r"^All Damage dealt by Minions Contributes to Freeze Buildup$", re.I)
FREEZE_FLAGS = ("PhysicalCanFreeze", "LightningCanFreeze", "FireCanFreeze", "ChaosCanFreeze")


def _sum(pattern: re.Pattern, texts: list[str]) -> float:
    return sum(float(m.group(1)) for t in texts if (m := pattern.match(t.strip())))


def self_broken_share(armour: float, rate: float, held: float) -> float:
    """Share of the fight the wearer's Armour is Fully Broken: Broken from full at `rate` Armour a second, then Fully
    Broken `held` seconds, then whole again (a partial Break taken not to fade: UNVERIFIED for players, as the boss
    model reads it). No Armour and any Break: Fully Broken all fight (READING: a Break of 0 Armour leaves it at 0)."""
    if rate <= 0 or held <= 0:
        return 0.0
    if armour <= 0:
        return 1.0
    return held / (armour / rate + held)


def own_break(texts: list[str], armour: float, phys_dealt: float, landed: float,
              phys_part: float) -> tuple[float, str]:
    """(the share of the fight your own Armour is Fully Broken, how) from the self-Break lines worn (SELF_BREAK,
    TAKEN_BREAK, scaled by BREAK_TAKEN; the players' 4 s Full Break x the Armour Break Duration lines). `armour` your
    Armour before this module's own cut (SELF_ARMOUR_TAG), `phys_dealt` the Physical hit damage you deal a second (at the
    main skill's share of the fight), `landed` the boss's hits landing on you a second, `phys_part` the mean Physical
    part of a landed hit after your mitigation. "Your Armour cannot be Broken": 0."""
    if any(NO_BREAK.match(t.strip()) for t in texts):
        return 0.0, "'Your Armour cannot be Broken' is also worn: never Fully Broken"
    taken = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                for t in texts if (m := BREAK_TAKEN.match(t.strip())))
    scale = max(0.0, 1 + taken / 100)
    own = _sum(SELF_BREAK, texts) / 100 * phys_dealt * scale
    hit = _sum(TAKEN_BREAK, texts) / 100 * landed * phys_part * scale
    # (A67-343, AUDIT98 404r) the plain 4 s: "increased Armour Break Duration" lines are for Breaks you inflict; whether
    # they lengthen your own Full Break is UNVERIFIED, so that share is the variant, said in the note
    held_inc = duration_scale(texts, "Armour Break")
    share = self_broken_share(armour, own + hit, PLAYER_FULL_BREAK)
    variant = self_broken_share(armour, own + hit, PLAYER_FULL_BREAK * held_inc)
    return share, (
        f"your {armour:,.0f} Armour Broken {own + hit:,.1f} a second ({own:,.1f} from {phys_dealt:,.0f} Physical hit "
        f"damage you deal a second, {hit:,.1f} from {landed:.2f} landed boss hits a second of {phys_part:,.0f} "
        f"Physical" + (f", x{scale:g} Armour Break taken" if scale != 1 else "") + f"), then Fully Broken "
        f"{PLAYER_FULL_BREAK:g} s (the players' 4 s"
        + (f"; VARIANT, if your Armour Break Duration lines (x{held_inc:g}) lengthen your own Full Break too, UNVERIFIED: "
           f"{variant:.0%}" if held_inc != 1 else "") + f"): {share:.0%} of the fight")


def self_armour_model(texts: list[str], share: float, how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the self-Break lines (SELF_BREAK / TAKEN_BREAK): your Armour is 0 while Fully Broken
    (KeywordPopups ArmourBreak: "Armour Broken to 0 is Fully Broken"), a `share` of the fight (own_break), which PoB
    doesn't read (the lines aren't in its ModCache: it keeps your Armour whole, an OVERCOUNT of defence). Given to PoB
    as your Armour MORE -share (the fight's mean Armour). MEDIUM: (a) the partial Break while it builds isn't counted
    (READING: whether a player's partial Break fades is UNVERIFIED; counting it would lower Armour further, so this is
    the higher reading); (b) the mean Armour, where Armour's reduction is concave, cuts a hit's reduction a little less
    than the fight-weighted mean of 'whole' and 'none' would (a slight overcount of defence kept)."""
    if not any(SELF_BREAK.match(t.strip()) or TAKEN_BREAK.match(t.strip()) for t in texts):
        return [], []
    label = "Your Armour Broken by your own lines (0 while Fully Broken)*"
    if share <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": f"never Fully Broken ({how}): Armour kept whole"}]
    return [raw_mod("Armour", "MORE", -100.0 * min(share, 1.0), tag=SELF_ARMOUR_TAG)], [{
        "label": label, "value": f"Armour x{1 - min(share, 1.0):.2f}", "confidence": "MEDIUM",
        "basis": (f"{how}; your Armour is 0 while Fully Broken, so the fight's mean Armour is cut by that share (PoB "
                  "doesn't read the lines and keeps it whole; the partial Break while it builds not counted, READING: "
                  "the higher Armour; the mean Armour, not the mean reduction: a slight overcount of defence kept)"),
        "play": (f"your own lines Break your Armour: it is 0 {min(share, 1.0):.0%} of the fight (without them, whole)")}]


def divine_strikes_model(texts: list[str], main_name: str | None, strike: bool, share: float,
                         how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for DIVINE_ARMOUR: `strike` the main skill is a melee Strike Attack; `share`, `how`: own_break's
    share of the fight your Armour is Fully Broken."""
    if not any(DIVINE_ARMOUR.match(t.strip()) for t in texts):
        return [], []
    label = "Divine Strikes while your Armour is Fully Broken*"
    if any(NO_BREAK.match(t.strip()) for t in texts):
        return [], [{"label": label, "value": 0, "confidence": "HIGH",
                     "basis": "'Your Armour cannot be Broken' is also worn: never Fully Broken, 0"}]
    if share <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": f"nothing Breaks your Armour ({how}): 0",
                     "play": "Divine Strikes needs your own Armour Fully Broken: hits you deal or take must Break it"}]
    if not strike or main_name is None:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": (f"{main_name or 'the main skill'} isn't a melee Strike (Divine Strikes' Lightning gain is "
                               f"for Strikes; its Splash hits other enemies only); {how}"),
                     "play": "Divine Strikes helps Strike skills"}]
    gain = DIVINE_GAIN * share
    return [raw_mod("DamageGainAsLightning", "BASE", gain, main_name, tag=DIVINE_TAG, hit_only=True)], [{
        "label": label, "value": f"+{gain:.2f}% of Damage as Lightning", "confidence": "MEDIUM",
        "basis": (f"{main_name} gains 15% of its Damage as extra Lightning while your Armour is Fully Broken, {how}; "
                  "its Splash (to other enemies) isn't counted on the lone boss; other Strike skills of the build not "
                  "counted (the main only); PoB doesn't read the line (0 before)"),
        "play": (f"without it no Lightning gain; with it 15% while your Armour is Fully Broken ({share:.0%} of the "
                 "fight): let hits Break your own Armour")}]


def minion_freeze_mods(texts: list[str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for MINION_FREEZE: PoB's own "all your damage can freeze" flags (ModParser 3897) on the minions, so
    their Physical / Lightning / Fire / Chaos hit damage builds Freeze as their Cold does (CalcOffence's CanFreeze reads);
    the boss's Frozen share then comes from the build's own Freeze models reading the minions' buildup."""
    if not any(MINION_FREEZE.match(t.strip()) for t in texts):
        return [], []
    return [raw_mod(flag, "FLAG", 1, tag="MinionAllFreeze", minion=True) for flag in FREEZE_FLAGS], [{
        "label": "All Damage dealt by Minions Contributes to Freeze Buildup*", "value": "minions' Freeze buildup",
        "confidence": "MEDIUM",
        "basis": ("given to PoB as its own 'all damage can freeze' flags on the minions (Physical, Lightning, Fire, Chaos "
                  "can Freeze), so every part of a minion's hit builds Freeze; PoB doesn't read the line (0 before)"),
        "play": "your minions' hits of any type build Freeze on the boss"}]


# (A67-342, AUDIT98 404r) Winter's Bite's "Hits with this Weapon Impale Frozen Enemies N times" is read by the bridge
# (R10 MODEL23, engine/bridge.lua ~635-660: LedgerImpaleWeaponTimes on the weapon while the boss's Frozen box is on);
# parse-3's a83cdb816 model here counted it a second time and is removed (PARSE5's earlier 'read nowhere' grep had
# skipped engine/).


# (PARSE5) "Your Sand Disks deal (25-35)% more Damage against Frozen enemies" (AgnarVerisiumImplicitSandDiskAgainstFrozen1,
# the 1.0 sword base's implicit, Data/Bases/sword.lua 619; PoB doesn't read it: the 27404403 overlay sweep). Sand Disks
# are stat sets labelled "Sand Disks" on several 1.0 Attacks (Data/Skills/act_str.lua 22286 / 24850 / 26287; the Blade
# Plunge / Sandblast sets in Gems.lua): the line rides models.line's `sets` (GEM46, BridgeStatSet<label>), which reaches
# that set where PoB calculates it and where setRates scores the skill's other sets. Against the boss while Frozen: x the
# boss's Frozen share (the resolver's, from the build's own Freeze: models.ailment_up_of), as a mean MORE (damage is
# linear in a MORE). No Freeze: 0. MEDIUM: the share is the fight's, not the Sand Disk hits' own timing.
SAND_DISK_FROZEN = re.compile(r"^Your Sand Disks deal (\d+(?:\.\d+)?)% more Damage against Frozen enemies$", re.I)
# (A67-352, AUDIT98 404t) Sand Disks are every stat set the game flags is_sand_disk_stat_set, under four labels in the
# 1.0 data (checked: scratch/parse6/sandlabels.py over data/pob-data-1_0/game-27404403/Data/Skills, all 12 flags):
# "Sand Disks" (Blade Plunge, Sand Scour, Perforate, Gladiator's Prowess), "Sand Disk" (Sandblast, Sword Slash x4),
# "Sand of the Dunes" (its own skill) and "Sand-Enhanced" (Cyclone, Arctic Cyclone).
SAND_DISK_SETS = ("Sand Disks", "Sand Disk", "Sand of the Dunes", "Sand-Enhanced")


def sand_disk_frozen_model(texts: list[str], frozen: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for SAND_DISK_FROZEN at the boss's Frozen share `frozen`."""
    from builder.search.models import line

    more = _sum(SAND_DISK_FROZEN, texts)
    if more <= 0:
        return [], []
    label = "Sand Disks: more Damage against Frozen enemies*"
    share = min(max(frozen, 0.0), 1.0)
    if share <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": f"{more:g}% more while the boss is Frozen, and the build never Freezes it: 0",
                     "play": "Freeze the boss for your Sand Disks' more Damage"}]
    return [line("1% more Damage", more * share, sets=list(SAND_DISK_SETS), tag="SandDiskFrozen")], [{
        "label": label, "value": f"+{more * share:.2f}% more", "confidence": "MEDIUM",
        "basis": (f"{more:g}% more while the boss is Frozen, {share:.0%} of the fight (the build's own Freeze): a mean "
                  f"{more * share:.2f}% more on the skills' Sand Disk stat sets (labels {', '.join(SAND_DISK_SETS)}); PoB "
                  "doesn't read the line (0 before). It "
                  "moves a score only where a Sand Disks set is calculated or scored (setRates): on parse-3 none is "
                  "(POE2T29739: Perforate scores Drill, Blade Plunge Blood Ground; builder/preview/buried.py counts "
                  "Disks for other lines); mech-r1 3b124ddfe / b264944af score the stance variant sets (MECHR2)"),
        "play": f"without Freeze no gain; with it {more:g}% more Sand Disk damage while Frozen ({share:.0%} of the fight)"}]


# (PARSE5) Unholy Might on a minion's Revive (1.0 uniques; PoB reads neither: the 27404403 overlay sweep):
# - "Gain Unholy Might for N seconds when your Minions Revive" (UniqueGainUnholyMightWhenYourMinionsRevive1): you hold it
#   N s after each Revive of any of your minions;
# - "Your Minions Gain Unholy Might for N seconds when they Revive" (UniqueMinionsGainUnholyMightOnRevive1): each minion
#   holds it the first N s of its time alive after it Revives.
# A minion Revives only after it is Killed: the rate is the build's own minion deaths (models.minion_deaths: Sacrifice,
# Explosive Demise, the boss's hits, ...; capped by the revive timer), never a flat rate (CLAUDE.md); none: 0. Unholy
# Might (KeywordPopups UnholyMight): 30% of all Damage gained as extra Chaos; PoB's own buff is DamageGainAsChaos 0.3 x
# its magnitude multiplier (CalcPerform 659-662), so the mean is given as that BASE x the uptime (increased magnitude
# not applied to this part: an undercount where the build has some). Revives spread evenly (as models.revived_recently_
# share: MEDIUM-LOW). With "You have Unholy Might" (always on) the player line adds nothing.
UNHOLY_ON_REVIVE = re.compile(r"^Gain Unholy Might for (\d+(?:\.\d+)?) seconds when your Minions Revive$", re.I)
MINION_UNHOLY_ON_REVIVE = re.compile(r"^Your Minions Gain Unholy Might for (\d+(?:\.\d+)?) seconds when they Revive$", re.I)
UNHOLY_GAIN = 30.0  # % of Damage gained as Chaos (KeywordPopups UnholyMight)


# (A67-351, AUDIT98 404t) Unholy Might is one buff: a second source never stacks a second 30%. So each line adds only
# the time no other source already covers: mine x (1 - the existing uptime). The existing uptime: (a) a line PoB itself
# reads as a grant (ModParser 3182 / 4274 / 4692 / 4872 / 5505: "You have Unholy Might", "... while you have no Energy
# Shield", "on Block", "during Flask Effect", Necromantic Conduit's "you and Allies in your Presence have Unholy Might",
# "Minions have Unholy Might"): PoB turns it on through its own condition, read here as on all fight (a READING: where
# PoB's condition is off this undercounts the line; LOW, named in the note); (b) Kurgal's Leash's boxes buffUnholyMight /
# minionbuffUnholyMight at their resolver share (conditions.py, build.unholy_might_boxes).
_POB_GRANT = re.compile(r"\b(?:have|gain|grants?)\s+Unholy Might\b|^Unholy Might during\b", re.I)
_MINION_GRANT = re.compile(r"^(?:Your )?Minions have Unholy Might|Allies in your Presence have Unholy Might", re.I)
_PLAYER_GRANT_EXCEPT = re.compile(r"^(?:Your )?Minions\b", re.I)


def existing_unholy(texts: list[str], boxes: tuple[float, float] = (0.0, 0.0)) -> tuple[float, float, str, str]:
    """(your existing Unholy Might share, your minions', how, how) from PoB's own grants and Kurgal's boxes."""
    others = [t.strip() for t in texts
              if not UNHOLY_ON_REVIVE.match(t.strip()) and not MINION_UNHOLY_ON_REVIVE.match(t.strip())]
    mine = next((t for t in others if _POB_GRANT.search(t) and not _PLAYER_GRANT_EXCEPT.match(t)), None)
    theirs = next((t for t in others if _MINION_GRANT.search(t)), None)
    you_box, minion_box = (min(1.0, max(0.0, float(b or 0.0))) for b in boxes)
    you = (1.0, f"PoB already gives you Unholy Might ('{mine}', read as on all fight: LOW)") if mine else (
        (you_box, f"Kurgal's Leash already gives you Unholy Might {you_box:.0%} of the fight") if you_box > 0
        else (0.0, "no other source of Unholy Might on you"))
    them = (1.0, f"PoB already gives your minions Unholy Might ('{theirs}', read as on all fight: LOW)") if theirs else (
        (minion_box, f"Kurgal's Leash already gives your minions Unholy Might {minion_box:.0%} of the fight")
        if minion_box > 0 else (0.0, "no other source of Unholy Might on your minions"))
    return you[0], them[0], you[1], them[1]


def unholy_on_revive_model(texts: list[str], deaths: float, count: float, revive: float,
                           how: str, boxes: tuple[float, float] = (0.0, 0.0)) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for UNHOLY_ON_REVIVE / MINION_UNHOLY_ON_REVIVE: `deaths` your Reviving minions Killed a second
    (models.minion_deaths, each followed by a Revive), `count` how many there are, `revive` the seconds one is down,
    `boxes` Kurgal's Leash's (you, minions) Unholy Might shares (A67-351: one buff, the lines add only the uncovered time)."""
    own, theirs = _sum(UNHOLY_ON_REVIVE, texts), _sum(MINION_UNHOLY_ON_REVIVE, texts)
    if own <= 0 and theirs <= 0:
        return [], []
    mods: list[dict] = []
    notes: list[dict] = []
    you_had, them_had, you_how, them_how = existing_unholy(texts, boxes)
    if own > 0:
        label = "Unholy Might when your Minions Revive*"
        if you_had >= 1.0:
            notes.append({"label": label, "value": 0, "confidence": "LOW",
                          "basis": f"{you_how}: one buff, so nothing added (A67-351)"})
        elif deaths <= 0:
            notes.append({"label": label, "value": 0, "confidence": "MEDIUM",
                          "basis": f"your minions Revive only after being Killed, and {how}: 0",
                          "play": "Kill your own Reviving minions (Sacrifice, Explosive Demise) to gain Unholy Might"})
        else:
            line_up = min(1.0, deaths * own)
            up = line_up * (1.0 - you_had)
            mods.append(raw_mod("DamageGainAsChaos", "BASE", UNHOLY_GAIN * up, tag="UnholyOnRevive"))
            notes.append({"label": label, "value": f"+{UNHOLY_GAIN * up:.1f}% of Damage as Chaos",
                          "confidence": "MEDIUM-LOW",
                          "basis": (f"{deaths:.3g} Revives a second ({how}), each {own:g} s of Unholy Might (30% of "
                                    f"Damage as extra Chaos), spread evenly: up {line_up:.0%} of the fight; {you_how}, "
                                    f"so it adds {up:.0%} (one buff, A67-351); PoB doesn't read the line (0 before); "
                                    "increased Unholy Might magnitude not applied to this part"),
                          "play": (f"without it no Unholy Might; with it {up:.0%} of the fight: keep your Reviving "
                                   "minions dying and reviving")})
    if theirs > 0:
        label = "Your Minions' Unholy Might when they Revive*"
        if them_had >= 1.0:
            notes.append({"label": label, "value": 0, "confidence": "LOW",
                          "basis": f"{them_how}: one buff, so nothing added (A67-351)"})
        elif deaths <= 0 or count <= 0:
            notes.append({"label": label, "value": 0, "confidence": "MEDIUM",
                          "basis": f"your minions Revive only after being Killed, and {how}: 0",
                          "play": "Kill your own Reviving minions so they Revive with Unholy Might"})
        else:
            alive = count / deaths - revive
            share = (1.0 if alive <= theirs else theirs / alive) * (1.0 - them_had)
            mods.append(raw_mod("DamageGainAsChaos", "BASE", UNHOLY_GAIN * share, tag="MinionUnholyOnRevive",
                                minion=True))
            notes.append({"label": label, "value": f"+{UNHOLY_GAIN * share:.1f}% of Damage as Chaos",
                          "confidence": "MEDIUM-LOW",
                          "basis": (f"each of the {count:g} dies every {count / deaths:.3g} s ({how}), is down "
                                    f"{revive:.3g} s, alive {max(alive, 0):.3g} s, the first {theirs:g} s with Unholy "
                                    f"Might (30% of Damage as extra Chaos); {them_how}, so it adds {share:.0%} of its "
                                    "time alive (one buff, A67-351); PoB doesn't read the line (0 before)"),
                          "play": (f"without it no Unholy Might on your minions; with it {share:.0%} of their time "
                                   "alive: keep them dying and reviving")})
    return mods, notes


# (PARSE5) Daresso's Defiance (1.0 unique body armour): "Gain 1 Daresso's Dance whenever you Consume a Frenzy Charge" and
# "Lose 1 Daresso's Dance when you take damage from a Hit". No reader (checked, the manager's 06:07 rule: git grep -i
# "daresso|dance" over parse-3 and mech-r1 / gem-10 / items-17 / pbexport-8 / roles-1 / origin/main, builder engine
# ledger: none; POE2T29746's no-model screen: neither line moves the score, a condition or a note; PoB's ModParser has
# no form). Daresso's Dance (KeywordPopups DaressosDance, 27404403): "up to 10 ..., each of which grants Deflection Rating
# equal to 10% of Evasion Rating and 2% increased Skill Speed. Daresso's Dance has infinite duration." Stacks from the
# build's own rates: +1 per Frenzy Charge consumed (build.charge_flow["Frenzy"]), -1 per boss hit that damages you
# (cost_hits, the defence cadence) when the losing line is worn; the mean count is the steady state of that up / down walk capped at
# 10 (pi_k ~ (gain / loss)^k; no loss: 10 once built). No Frenzy consumed: 0. Given as PoB's own lines x the mean:
# "1% increased Skill Speed" x 2n, "Gain Deflection Rating equal to 1% of Evasion Rating" x 10n (ModParser 775 / 4238).
# MEDIUM: the build-up at the fight's start not counted; the walk taken as random.
DARESSO_GAIN = re.compile(r"^Gain (\d+) Daresso's Dance whenever you Consume a Frenzy Charge$", re.I)
DARESSO_LOSE = re.compile(r"^Lose (\d+) Daresso's Dance when you take damage from a Hit$", re.I)
DARESSO_MAX = 10
DARESSO_SPEED, DARESSO_DEFLECT = 2.0, 10.0  # % increased Skill Speed / % of Evasion as Deflection, per stack


def cost_hits(seen: dict) -> tuple[float, str]:
    """(A67-355 / A67-357, AUDIT98 404v) (the boss's hits landing on you a second at the COST cadence, how):
    boss_hits.landing_hits, PoB's scored enemySkillTime (the defence cadence the defence readers use), not
    boss_hits.gain_hits' "when hit" benefit pace (LOW, "Not for defences"): a loss or a cost counted at the benefit pace
    is too rare (more stacks kept, less Armour Broken: an overcount)."""
    from builder.search import boss_hits

    rate = max(boss_hits.landing_hits(seen), 0.0)
    return rate, f"{rate:.2f} landed hits/s at the defence cadence (PoB's enemySkillTime)"


def mean_stacks(gain: float, loss: float, cap: int) -> float:
    """The steady-state mean of a count that rises by one at `gain` a second and falls by one at `loss` a second,
    held to 0..cap."""
    if gain <= 0:
        return 0.0
    if loss <= 0:
        return float(cap)
    r = gain / loss
    weights = [r ** k for k in range(cap + 1)]
    return sum(k * w for k, w in enumerate(weights)) / sum(weights)


def mean_stacks_jumps(gains: list[tuple[float, int]], loss: float, cap: int) -> float:
    """(A67-356, AUDIT98 404v NIT) The steady-state mean of a count on 0..cap that jumps up by `size` (held to the cap)
    at each `rate` of `gains` [(rate a second, size)] and falls by one at `loss` a second: the balance equations of that
    chain solved exactly (Gaussian elimination, cap + 1 states). All sizes 1: mean_stacks."""
    gains = [(r, max(int(k), 1)) for r, k in gains if r > 0]
    if not gains:
        return 0.0
    if loss <= 0:
        return float(cap)
    n = cap + 1
    q = [[0.0] * n for _ in range(n)]  # generator: q[i][j] the rate i -> j
    for i in range(n):
        for r, k in gains:
            j = min(i + k, cap)
            if j != i:
                q[i][j] += r
        if i > 0:
            q[i][i - 1] += loss
        q[i][i] = -sum(q[i][j] for j in range(n) if j != i)
    # pi Q = 0, sum(pi) = 1: the transposed system with its last equation swapped for the normalisation
    a = [[q[j][i] for j in range(n)] + [0.0] for i in range(n)]
    a[-1] = [1.0] * n + [1.0]
    for c in range(n):
        piv = max(range(c, n), key=lambda r_: abs(a[r_][c]))
        a[c], a[piv] = a[piv], a[c]
        if abs(a[c][c]) < 1e-15:
            continue
        for r_ in range(n):
            if r_ != c and a[r_][c] != 0.0:
                f = a[r_][c] / a[c][c]
                a[r_] = [x - f * y for x, y in zip(a[r_], a[c])]
    pi = [a[i][n] / a[i][i] if abs(a[i][i]) > 1e-15 else 0.0 for i in range(n)]
    return sum(i * max(p_, 0.0) for i, p_ in enumerate(pi))


def daresso_model(texts: list[str], frenzy: float, frenzy_how: str, landed: float,
                  landed_how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for DARESSO_GAIN / DARESSO_LOSE: `frenzy` Frenzy Charges you consume a second, `landed` boss hits
    damaging you a second."""
    from builder.search.models import line

    per = _sum(DARESSO_GAIN, texts)
    if per <= 0:
        return [], []
    label = "Daresso's Dance (Skill Speed and Deflection)*"
    lose = _sum(DARESSO_LOSE, texts)
    gain, loss = frenzy * per, landed * lose
    n = mean_stacks(gain, loss, DARESSO_MAX)
    if n <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": f"no Frenzy Charge consumed ({frenzy_how}): no Daresso's Dance, 0",
                     "play": "Consume Frenzy Charges to stack Daresso's Dance"}]
    return [line("1% increased Skill Speed", DARESSO_SPEED * n, tag="DaressoDance"),
            line("Gain Deflection Rating equal to 1% of Evasion Rating", DARESSO_DEFLECT * n, tag="DaressoDance")], [{
        "label": label, "value": f"{n:.1f} stacks: +{DARESSO_SPEED * n:.1f}% Skill Speed", "confidence": "MEDIUM",
        "basis": (f"+{per:g} a Frenzy Charge consumed ({gain:.2f}/s: {frenzy_how}), -{lose:g} a damaging hit "
                  f"({loss:.2f}/s: {landed_how}): a mean {n:.2f} of {DARESSO_MAX} (the steady state; the build-up at "
                  f"the start not counted); each 2% increased Skill Speed and Deflection Rating equal to 10% of "
                  "Evasion (KeywordPopups); PoB doesn't read the lines (0 before)"),
        "play": (f"without Frenzy consumption 0 stacks; with it {n:.1f} (keep consuming Frenzy Charges faster than the "
                 "boss hits you)")}]


# (PARSE5) The Leviathan (1.0 unique body armour): "Gain 1 Leviathan Scale every 4 seconds" and "Gain 3 Leviathan Scales
# for each Endurance Charge you consume". No reader (checked, the manager's 06:07 rule: git grep -i "leviathan scale" over
# parse-3 and mech-r1 / gem-10 / items-17 / pbexport-8 / roles-1 / origin/main, builder engine ledger: none; POE2T29746's
# no-model screen: the Endurance line moves nothing). Leviathan Scales (KeywordPopups LeviathanScales, 27404403): "Each
# grants 4% more Armour, +25% of Armour also applies to Lightning Damage. Leviathan Scales never expire, but one Scale is
# lost each time you are Stunned. Maximum 10 stacks." Mean Scales = the steady state (mean_stacks) of the gains (N / T a
# second from the timed line + N per Endurance Charge consumed, build.charge_flow["Endurance"]) and the losses (Light
# Stuns on you a second: recovery._light_stuns_raised, the build's own Stun threshold against the boss's hits; Heavy
# Stuns on you not counted: a slight overcount of Scales). Given as PoB's own lines x the mean: "1% more Armour" x 4n
# (a stack's more taken as one summed MORE, as PoB sums a per-stack more) and "+1% of Armour also applies to Lightning
# Damage" x 25n (ModParser 2595). MEDIUM: the build-up at the start not counted.
LEVIATHAN_TIMED = re.compile(r"^Gain (\d+) Leviathan Scales? every (\d+(?:\.\d+)?) seconds?$", re.I)
LEVIATHAN_ENDURANCE = re.compile(r"^Gain (\d+) Leviathan Scales? for each Endurance Charge you consume$", re.I)
LEVIATHAN_MAX = 10
LEVIATHAN_ARMOUR, LEVIATHAN_LIGHTNING = 4.0, 25.0


def leviathan_model(texts: list[str], endurance: float, endurance_how: str, stuns: float,
                    stuns_how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for LEVIATHAN_TIMED / LEVIATHAN_ENDURANCE: `endurance` Endurance Charges you consume a second,
    `stuns` Stuns on you a second."""
    from builder.search.models import line

    timed = sum(float(m.group(1)) / float(m.group(2)) for t in texts
                if (m := LEVIATHAN_TIMED.match(t.strip())) and float(m.group(2)) > 0)
    per = _sum(LEVIATHAN_ENDURANCE, texts)
    if timed <= 0 and per <= 0:
        return [], []
    label = "Leviathan Scales (more Armour, Armour against Lightning)*"
    gain = timed + per * max(endurance, 0.0)
    # (A67-356 NIT) the Endurance line's Scales come N at once: a jump of N, not N single steps
    n = mean_stacks_jumps([(timed, 1), (max(endurance, 0.0), int(per) if per >= 1 else 1)] if per > 0 else [(timed, 1)],
                          max(stuns, 0.0), LEVIATHAN_MAX)
    if n <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": f"no Scale gained (no timed line, no Endurance Charge consumed: {endurance_how}): 0"}]
    return [line("1% more Armour", LEVIATHAN_ARMOUR * n, tag="LeviathanScales"),
            line("+1% of Armour also applies to Lightning Damage", LEVIATHAN_LIGHTNING * n, tag="LeviathanScales")], [{
        "label": label, "value": f"{n:.1f} Scales: {LEVIATHAN_ARMOUR * n:.0f}% more Armour", "confidence": "MEDIUM",
        "basis": (f"gained {gain:.2f}/s ({timed:.2f}/s timed, {per:g} per Endurance Charge consumed: {endurance_how}), "
                  f"lost one a Stun on you ({stuns:.3f}/s: {stuns_how}; Heavy Stuns on you not counted: only while raising a shield, parrying or riding, RESEARCH115 A22, a small overcount of Scales for those builds; each hit of a boss combo counted, the defence cadence): a mean {n:.2f} of "
                  f"{LEVIATHAN_MAX} (the steady state); each 4% more Armour and +25% of Armour against Lightning "
                  "(KeywordPopups); PoB doesn't read the lines (0 before)"),
        "play": f"keep from being Stunned to hold your Scales: {n:.1f} on average (without the lines 0)"}]
