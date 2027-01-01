"""Life and Mana recovery from the sources PoB doesn't turn into a rate (MECHC12; the user's rule, 12 Nov 2026: "regen is
not the only source of recovery, not by a longshot ... that applies for health and mana too").

PoB gives regeneration, leech, recoup and on-hit gains as per-second outputs (LifeRegenRecovery, LifeLeechRate, LifeOnHitRate,
{Type}LifeRecoup ...), and the search adds flasks (flasks.RECOVERY_FIELDS). Every source below is per event in PoB or not
parsed at all, so nothing read it before (MECHC11's inventory, scratch/mechc11/recovery_inventory.md, sections 5-9). Each is
turned into a rate here from the build's own events (CLAUDE.md: no flat rates where the build decides the rate; no source,
0 with a note):

- On Kill (LifeOnKillRecovery / ManaOnKillRecovery): PoB's LifeOnKill / ManaOnKill (the main skill's "Life per enemy killed",
  "Recover N% of maximum Life on Kill", Cannibalism ...; CalcOffence 4547-4556, 0 for traps / mines / totems as PoB has it)
  x the enemies the build kills a second (models.kill_rate: the boss preset's adds; 0 against a lone boss, whose death ends
  the fight). Your own minions Killed (the ruling on A17-4 counts them as Kills, LOW) are not counted here: PoB sums every
  on-Kill line into one number, and most say "enemy" (a possible undercount). Also "Recover N% of your maximum Life / Mana
  when an Enemy dies in your Presence" (two uniques; PoB parses nothing, ModCache gives nil): every add's death taken as in
  your Presence (LOW).
- Remnants (LifeRemnantRecovery / ManaRemnantRecovery): Life Remnants ("Spawn a Remnant on Hitting a target, no more than
  once every 3000 ms"; N% chance on kill) and Mana Remnants (on Critically Hitting a target with an Elemental Ailment, once
  every 2000 ms; N% chance on killing an enemy with an Elemental Ailment), each Remnant at PoB's per-Remnant amount
  (base x RemnantEffect, the bridge's activeSkills remnantGain); "Recover N% of Maximum Life / Mana when you collect a
  Remnant" (passives; PoB parses nothing) on every Remnant the build collects (MECHC15, AUDIT26 A26-3: its Infusion,
  Ward and other Remnants too, assumptions.remnant_supply), and the build's additional-Remnant / reappear / double-pickup
  lines on all of them (COV17, assumptions.remnant_multiplier). Every Remnant taken as collected (the play guide says to walk
  onto each; MEDIUM-LOW: where they appear is UNVERIFIED, research/no-effect-remnant-range.md).
- Charms (CharmLifeRecoveryRate / CharmManaRecoveryRate): a charm's own "Recover N Life / Mana when Used" (PoB parses
  nothing) at that charm's uses a second (flasks.uses_per_second: its trigger and the charges the build generates), and
  "Recover N% of maximum Mana when a Charm is used" at every charm's uses.
- Events (LifeOnEventRecovery / ManaOnEventRecovery): "Recover N% of maximum Life and Mana when you use a Warcry" (the
  build's Warcries, conditions.event_rates), "Recover N% of maximum Life when you Heavy Stun a Rare or Unique Enemy" (the
  boss's Heavy Stuns, models.heavy_stun_rate), "Recover N% of maximum Life / N Life when you Ignite an Enemy" and "Recover
  N% of maximum Mana when you Shock an Enemy" (the main skill's hits x its chance to inflict it). PoB parses none of them.
  Lines no rate reads yet are named in the note (EVENT_UNREAD): an undercount until they are.
- Spent and consumed (LifeOnConsumeRecovery / ManaOnConsumeRecovery; MECHC13): "Recover N% of maximum Life for each
  Endurance Charge consumed" and "Recover N% of maximum Mana when you consume a Power Charge" at the charges the build's
  consumers spend a second (Conditions' charge model: the lower of the charges made and the consumers' uses, one a use;
  build.charge_flow); "Recover N% of maximum Life per Glory consumed" at the Glory the build's Glory skills spend a second
  (models.glory_spent: their uses x their Glory cost); "Recover N% of Maximum Life / Mana when you expend at least 10
  Combo" at the uses of the build's Combo skills that build 10 or more (usage.combo_rate's rotation: the Combo built a use
  is the skill's requirement); "Recover N% of maximum Life when you Consume a corpse" and "Regenerate N% of maximum Mana
  over 2 seconds when you Consume a corpse" at the corpses the build's corpse skills use a second (their uses, at most the
  boss preset's corpses: models.corpse_supply; none on a lone boss); "Recover N% of maximum Life when you create an
  Offering" at the build's Offering skills' uses (on cooldown, duration, or the search's chosen rate); "Recover N% of
  maximum Life when one of your Minions is Revived" (MECHC18, LifeOnEventRecovery) at the build's Persistent, Reviving
  minions Killed a second (models.minion_deaths: Sacrifice, Minion Pact, Explosive Demise; the boss killing them isn't
  counted yet, a lower reading); "Consume all Rage when Shapeshifting to Human form to recover 1% of maximum life per
  Rage Consumed" (Invigorating Hate, MECHC21) at the Rage the build's shifts back to Human form consume a second
  (conditions.human_shifts / rage_held; build.charge_flow["Rage"]).

Amounts are taken as written: recovery-rate modifiers aren't applied to them (MEDIUM; checked, MECHD23: PoB's own
gains on hit / kill are flat too, CalcOffence 4539-4553 LifeOnHit / LifeOnKill with no RecoveryRateMod, while PoB scales
regeneration, leech, recharge and Recoup, CalcDefence 1721 / 1800 / 775, CalcOffence 4931; the Recoup readers here take
the rate, RECOUP_RATE's note; the game's KeywordPopups don't say: PoB's split kept). "Cannot Recover Life other than from
Leech" (Vaal Pact) zeroes the Life parts and "Mana Recovery other than Regeneration cannot Recover Mana" (Indigon) the Mana
parts, all but the corpse line's Mana, which is Regeneration (MECHC16, AUDIT28 A28-4; UNVERIFIED in game, LOW); for Indigon
the bridge also zeroes PoB's own Mana leech, on-hit, on-kill, on-block and recoup outputs and the Mana flask's recovery
(MECHC14: PoB parses the line to no mod, so they had still counted: an OVERCOUNT).
"""

from __future__ import annotations

import functools
import json
import math
import os
import re
from pathlib import Path
from dataclasses import dataclass, field

from builder.search.traced import number_cache

# The fields, per second (for SEARCH: objective.SUSTAIN_POOLS / RECOVERY_POOLS read them from the build's stats)
FIELDS = {
    "Life": ("LifeOnKillRecovery", "LifeRemnantRecovery", "CharmLifeRecoveryRate", "LifeOnEventRecovery",
             "LifeOnConsumeRecovery", "LifePreventedRecoup", "LifeFlameLeechRecovery",
             "LifeFlaskDrain",  # (MECHC26: Uhtred's Chalice's Life loss, NEGATIVE: flasks.flask_life_drain)
             "LifeSacrificed",  # (MECHC41: Citaqualotl's Thesis' Life sacrificed per roll, NEGATIVE: life_sacrifice_income)
             "LifeRiftRecovery",  # (MECHC29: Temporal Rift's reset to 4 s ago, rift_income)
             "LifeExtraIncome",  # (MECHC94: other lanes' sources through build.extra_income, extra_income below)
             "LifeLostOnKill",  # (POBAFIX4, POBA4 rank 449: "Lose N% of maximum Life on Kill", NEGATIVE: kill_loss_income)
             "LifeSacrificeCapped"),  # (POBAFIX3, rank 940: The Black Doubt's Life past the Mana it can take, black_doubt_cap)
    "Mana": ("ManaOnKillRecovery", "ManaRemnantRecovery", "CharmManaRecoveryRate", "ManaOnEventRecovery",
             "ManaOnConsumeRecovery", "ManaFlameLeechRecovery", "ManaRiftRecovery",
             "ManaFlaskDrain",  # (MECHC38: a Life flask's "Removes N% of Life Recovered from Mana", NEGATIVE)
             "ManaLostOnKill",  # (MECHC42: Arvil's Wheel's "Lose 1% of maximum Mana on Kill", NEGATIVE: kill_loss_income)
             "ManaLostOnBlock",  # (PARSE12: Stone of Lazhwar's "Lose 10% of your maximum Mana when you Block", NEGATIVE)
             "ManaExtraIncome",  # (MECHC94: build.extra_income, extra_income below)
             "ManaSacrificeCapped"),  # (POBAFIX3, rank 940: The Black Doubt's drain PoB takes past the Mana there is)
    # (MECHC17) Energy Shield on events: "Regenerate N% of maximum Energy Shield over 1 second when Stunned" (hit_income).
    # For SEARCH: objective.RECOVERY_POOLS["EnergyShield"] doesn't read it yet
    "EnergyShield": ("EnergyShieldOnEventRecovery", "EnergyShieldPreventedRecoup",  # (MECHC21: Scarred Faith's)
                     # (MECHC23, AUDIT33 A33-1) the Life flask's recovery applied to Energy Shield (Shavronne's Satchel:
                     # flasks.es_recovery_per_second, at the flask's own use rate)
                     "EnergyShieldFlaskRecovery",
                     "EnergyShieldGhostDanceRegen",  # (MECHC27: Ghost Dance's regeneration, ghost_dance_income)
                     "EnergyShieldSacrificed",  # (MECHC27, NEGATIVE: Eldritch Empowerment's sacrifice, sacrifice_income)
                     "EnergyShieldRiftRecovery",  # (MECHC29: Temporal Rift, rift_income)
                     "EnergyShieldLeechExcess",  # (MECHC49: Soul Tether's excess Life Leech, leech_excess_income)
                     "EnergyShieldExtraIncome"),  # (MECHC94: build.extra_income, extra_income below)
}
# The boss's Leech resistance (MECHC26; PATCH_CHECK H2-1, an OVERCOUNT before: neither PoB nor we applied any), a
# NEGATIVE field per pool: what PoB's {pool}LeechRate holds that the boss resists (leech_resisted). In FIELDS, so the
# sustain and recovery floors (objective's ADDED_RECOVERY) take it off once; Income.pool leaves it out (its sums are the
# event sources, and PoB's leech isn't one of them).
NEGATIVE_FIELDS = {"LifeFlaskDrain", "ManaFlaskDrain", "EnergyShieldSacrificed", "LifeSacrificed", "ManaLostOnKill",
                   "LifeLostOnKill", "ManaLostOnBlock",
                   # (POBAFIX3) corrections to PoB's own regeneration, not event income (ManaSacrificeCapped is >= 0)
                   "LifeSacrificeCapped", "ManaSacrificeCapped"}  # (losses, not event income: Income.pool leaves them out)
LEECH_RESISTED = {"Life": "LifeLeechResisted", "Mana": "ManaLeechResisted", "EnergyShield": "EnergyShieldLeechResisted"}
# (FIX2, U356: mostly an UNDERCOUNT) What is lost of the Leech, as a share of PoB's {pool}LeechRate, beside the amount: the amount
# was read at one state of the build and then stood beside the Leech of another. PoB's Leech moves with the hits a second, so with
# the cost cap's cut and with every gem, item or passive a comparison brings; the amount taken off did not. Of 592 sample builds 53
# leech Mana, and 3 had more of it taken off than there was: one bow build, cut to 0 at that moment, had no Leech left and 67.7 Mana
# a second still taken off, and never came up again (its Mana regeneration alone paid for its skill twice over). In a comparison
# the other way: a gem that doubles the hits doubled PoB's Leech and left the loss as it was. Now with_leech_now takes the share off
# the Leech there is. MEDIUM: the share itself moves a little with the hits a second (ONE_LEECH: fewer hits, less of it is lost);
# the next pass reads it again.
LEECH_LOST_SHARE = {pool: f"{pool}LeechLostShare" for pool in LEECH_RESISTED}
LEECH_EXCESS_SHARE = "LifeLeechExcessShare"  # (the same for Soul Tether's EnergyShieldLeechExcess, leech_excess_income)
for _pool, _field in LEECH_RESISTED.items():
    FIELDS[_pool] = (*FIELDS[_pool], _field)
ALL_FIELDS = tuple(f for fields in FIELDS.values() for f in fields)

LIFE_REMNANTS, MANA_REMNANTS = "Life Remnants", "Mana Remnants"
REMNANT_SKILLS = (LIFE_REMNANTS, MANA_REMNANTS)
# their level stats (game files / PoB's skill data: other.lua LifeRemnantsPlayer, act_int.lua ManaRemnantsPlayer)
LIFE_EVERY = "life_remnants_spawn_remnant_on_hit_vs_enemy_every_X_ms"  # 3000
LIFE_ON_KILL = "life_remnants_chance_to_spawn_orb_on_killing_enemy_%"  # 25 (+0.5 a quality)
MANA_EVERY = "mana_remnants_spawn_remnant_on_crit_vs_elemental_ailment_enemy_every_X_ms"  # 2000
MANA_ON_KILL = "mana_remnants_chance_to_spawn_orb_on_killing_enemy_with_elemental_ailment_%"  # 25
REMNANT_DEFAULTS = {LIFE_EVERY: 3000.0, LIFE_ON_KILL: 25.0, MANA_EVERY: 2000.0, MANA_ON_KILL: 25.0}

NUM = r"(\d+(?:\.\d+)?)"
PRESENCE_DEATH = re.compile(rf"recover {NUM}% of your maximum (life|mana) when (?:an enemy|a target) dies in your presence", re.I)
REMNANT_PICKUP = re.compile(rf"recover {NUM}% of maximum (life|mana) when you collect a remnant", re.I)
# (GAP4, 1.0 Arcane Remnants / Vigorous Remnants, an UNDERCOUNT before: no entry read the reworked nodes' 1.0 line, and
# PoB's 1.0 tree leaves it unmatched: statmap_tree10_special node:remnant9 / remnant10) "Regenerate 2% of maximum Mana /
# Life per second if you have collected a Remnant Recently": N% of the pool a second for the share of the fight a Remnant
# was collected in the past 4 s ("Recently", KeywordPopups), at the build's own collected Remnants a second (the same
# supply as REMNANT_PICKUP: its Life / Mana Remnants and its other Remnant sources, remnant_income). The share as
# 1 - exp(-4 x rate) (Remnants at random times; evenly spaced ones give min(1, 4 x rate), shown as a row: MEDIUM).
# Into the pool's RemnantRecovery field, so PoB's Life / Mana Regeneration rate modifiers are not applied (an
# undercount where the build has them, said). No Remnant source: 0, with the note.
REMNANT_RECENT_REGEN = re.compile(
    rf"regenerate {NUM}% of maximum (life|mana) per second if you have collected a remnant recently", re.I)
RECENTLY_S = 4.0
CHARM_OWN = re.compile(rf"^recover {NUM} (life|mana) when used$", re.I)
CHARM_ANY = re.compile(rf"recover {NUM}% of maximum mana when a charm is used", re.I)
WARCRY_BOTH = re.compile(rf"recover {NUM}% of maximum life and mana when you use a warcry", re.I)
WARCRY_LIFE = re.compile(rf"recover {NUM}% of maximum life when you use a warcry", re.I)
HEAVY_STUN_UNIQUE = re.compile(rf"recover {NUM}% of maximum life when you heavy stun a rare or unique (?:enemy|target)", re.I)
IGNITE_PCT = re.compile(rf"recover {NUM}% of maximum life when you ignite (?:an enemy|a target)", re.I)
IGNITE_FLAT = re.compile(rf"recover {NUM} life when you ignite (?:an enemy|a target)", re.I)
SHOCK_PCT = re.compile(rf"recover {NUM}% of maximum mana when you shock (?:an enemy|a target)", re.I)
# Spent and consumed (MECHC13; game files' stat descriptions, build 26476662, exact wording without the markup)
ENDURANCE_SPENT = re.compile(rf"recover {NUM}% of maximum life for each endurance charge consumed", re.I)
POWER_SPENT = re.compile(rf"recover {NUM}% of maximum mana when you consume a power charge", re.I)
GLORY_SPENT = re.compile(rf"recover {NUM}% of maximum life per glory consumed", re.I)
COMBO_SPENT = re.compile(rf"recover {NUM}% of maximum (life|mana) when you expend at least 10 combo", re.I)
COMBO_AT_LEAST = 10.0
CORPSE_LIFE = re.compile(rf"recover {NUM}% of maximum life when you consume a corpse", re.I)
CORPSE_MANA = re.compile(rf"regenerate {NUM}% of maximum mana over 2 seconds when you consume a corpse", re.I)  # (no PoE2 carrier: PoE1's Essence Glutton;
# RESEARCH26 R26-69, HIGH, checked every Stat column of the game tables, PoB-PoE2's Uniques and poe2db; kept, harmless)
OFFERING_LIFE = re.compile(rf"recover {NUM}% of maximum life when you create an offering", re.I)
# (MECHC18) you_gain_%_life_when_one_of_your_minions_is_revived (Stats 19093; the passive minion_defence9 and two Soul Core
# rows, MECHC17's carrier check): at the build's Persistent, Reviving minions Killed a second (models.minion_deaths: every
# one Killed is Revived once its revival ends, so in a steady fight the revives a second equal the deaths it caps)
MINION_REVIVED = re.compile(rf"recover {NUM}% of maximum life when one of your minions is revived", re.I)
# (MECHC21) Invigorating Hate (PassiveSkills rage27; conditions.INVIGORATING_HATE): at the Rage consumed a second by the
# build's shifts back to Human form (conditions.rage_held's build.charge_flow["Rage"])
RAGE_SHIFT = re.compile(rf"recover {NUM}% of maximum life per rage consumed", re.I)
# (MECHC53) The Devouring Diadem (PoB Data/Uniques/helmet.lua, Wicker Tiara, current variant): "Every 3 seconds, Consume a
# nearby Corpse to Recover 20% of maximum Life". PoB parses nothing of it and no model read it (checked: grep of builder/
# for "Devouring" / "Consume a nearby Corpse": none). It consumes at most one corpse every N s, from the corpses the boss
# fight gives (models.corpse_supply: the build's own Sacrifice corpses and the preset's killed adds; a lone boss gives
# none, KeywordPopups Corpse: a Unique's corpse can't be consumed). Headline: the corpses the build's corpse skills
# leave (the lower reading); row: the Diadem taking first. Whether its consume sets off "when you Consume a corpse"
# lines is UNVERIFIED: not added to them (the lower reading).
DIADEM = re.compile(rf"every {NUM} seconds, consume a nearby corpse to recover {NUM}% of maximum life", re.I)
# (MECHC21: MINION_REVIVED was missing here, so a build whose only spent line it was counted nothing: an UNDERCOUNT)
SPENT_LINES = (ENDURANCE_SPENT, POWER_SPENT, GLORY_SPENT, COMBO_SPENT, CORPSE_LIFE, CORPSE_MANA, OFFERING_LIFE,
               MINION_REVIVED, RAGE_SHIFT, DIADEM)
# On the boss's hits, your Blocks and your casts (MECHC14, AUDIT27 A27-32: PoB parses each to no mod, ModCache {nil, ...};
# game files' stat descriptions, build 26476662: missing_life_%_gained_as_life_before_hit (UniqueGainMissingLifeBeforeHit1),
# regenerate_%_armour_as_life_over_1_second_on_block (ArmourAsLifeRegnerationOnBlockUniqueShieldStrInt6),
# regenerate_X_life_over_1_second_on_cast (RegenerateLifeOnCastUniqueWand4) and PoB's Lifesprig wording "Leeches 1% of
# maximum Life when you Cast a Spell")
MISSING_BEFORE_HIT = re.compile(rf"recover {NUM}% of missing life before being hit by (?:an enemy|a target)", re.I)
ARMOUR_ON_BLOCK = re.compile(rf"regenerate {NUM}% of your armour as life over 1 second when you block", re.I)
CAST_REGEN = re.compile(rf"regenerate {NUM} life over 1 second when you cast a spell", re.I)  # (no PoE2 carrier either: RESEARCH26 R26-69, HIGH;
# PoE2's Lifesprig has the Leech line below instead; kept, harmless)
CAST_LEECH = re.compile(rf"leeches {NUM}% of maximum life when you cast a spell", re.I)
# (POBAFIX3; POBA4C rank 955, RESEARCH105 R105-8, MEDIUM-LOW: an OVERCOUNT on that pairing) "Regenerate N ... Life over
# 1 second when ..." is Life Regeneration (the game's word "Regenerate", against "Recover" / "Recoup" for one-off gains;
# BuffDefinitions' cannot_regen_life = no_life_regeneration is its own buff): "You have no Life Regeneration" and "Life
# Regeneration has no effect" (PoB: NoLifeRegen, ModCache 9937 / ModParser 2422) leave ARMOUR_ON_BLOCK, CAST_REGEN,
# STUNNED_LIFE and 1.0's Lifesprig regeneration at 0, with a row for the other reading (a one-off heal, counted).
# Vaal Pact's "Cannot Recover Life other than from Leech" (NoLifeRegen too) is restrict()'s already: every Life source.
# (checked: PoB's ModParser / ModCache for NoLifeRegen: these two lines and Vaal Pact's only.)
NO_LIFE_REGEN = re.compile(r"\b(?:you have no life regeneration|life regeneration has no effect)\b", re.I)
# "Regenerate N% of maximum Life over 1 second when Stunned" (regenerate_%_life_over_1_second_when_stunned; two
# passives; PoB's ModCache {nil, ...}: parsed to no mod): at the boss's hits that Light Stun you (MECHC15, stuns_taken)
STUNNED_LIFE = re.compile(rf"regenerate {NUM}% of maximum life over 1 second when stunned", re.I)
# (MECHC17) its Energy Shield form (regenerate_%_energy_shield_over_1_second_when_stunned): no carrier found (checked:
# every stat column of every game table, build 26476662: no Mod, passive, Timeless conquest, support or skill stat set
# carries it; PoB's data only in ModScalability's stat descriptions, no unique; poe2db's page for Energy Barrier, the
# ES-when-Stunned support, doesn't show it; no further second source: UNVERIFIED that none exists). Read all the same,
# at the boss's Stuns, so a source counts the day one appears
STUNNED_ES = re.compile(rf"regenerate {NUM}% of maximum energy shield over 1 second when stunned", re.I)
# Physical damage prevented, Recouped (MECHC21; FIX_QUEUE MECH67's Scarred Faith note): Scarred Faith's "5% of Physical
# Damage prevented Recouped as Energy Shield per enemy Power" (KeywordPopups ScarredFaith) and the passives' "N% of
# Physical Damage prevented Recouped as Life" (physical_damage_prevented_recouped_as_life_%). PoB parses both with leftover
# text (ModCache: PhysicalDamage BASE + " prevented Recouped as ..."), so never applies them; the ledger called them
# no-effect (no-effect-dot-and-recoup-defences, and the Life entry) while recovery wasn't checked, which it is now (the
# user's rule, memory recovery-every-source). "Prevented" (KeywordPopups Premitigation: "the target's mitigation, such as
# Armour, Resistances or Blocking, prevents any of that damage"): the Physical damage the build's Armour and flat
# reduction keep from the boss's landed hits, and Deflection's share (MECHD23: KeywordPopups Deflect "preventing 40% of
# the damage from those Hits"; it was not counted, an UNDERCOUNT for Deflection builds) (Assumptions.hit_rates); damage
# Blocked isn't counted (checked, MECHD23: KeywordPopups Recoup "When you take damage from a Hit, Recoup causes you to
# recover ..." and Block "completely prevents the damage": a Blocked hit leaves no damage taken to Recoup). Recoup returns over 4 s: in a steady fight the second's
# share of what's prevented. "per enemy Power" at the boss's Power (models.boss_power, with the build's Power lines).
# Scarred Faith's "You cannot Recover Energy Shield to above Armour" caps the pool, not the rate: not applied (LOW).
# The "if you have at least N Tribute" form (Twice Bled, PREVENTED_LIFE_TRIBUTE; MECHC25, COV27 (c): before, unread, an
# UNDERCOUNT) counts when PoB's Tribute output (CalcPerform 493, the summed "+N to Tribute") reaches N, else 0, noted.
PREVENTED_ES = re.compile(rf"^{NUM}% of physical damage prevented recouped as energy shield per (?:enemy|target|monster) power$", re.I)  # (GAP2) 1.0: "monster"
PREVENTED_LIFE = re.compile(rf"^{NUM}% of physical damage prevented recouped as life$", re.I)
PREVENTED_LIFE_TRIBUTE = re.compile(rf"^{NUM}% of physical damage prevented recouped as life if you have at least {NUM} "
                                    r"tribute$", re.I)
# (MECHC48; COV48's MECH-C row 12.0, an UNDERCOUNT before) Blood of the Warrior's "(15-30)% of Damage taken during
# effect Recouped as Life": PoB parses it with leftover text (ModCache 3157 / 3814 / 7238: DamageTaken BASE + " Recouped
# as Life"), so applies none. Its share of the damage the boss's landed hits deal a second (objective.boss_taken, every
# pool: the line names "Damage taken", not Life lost), x the flask's uptime (flasks.uptime: the flask's own "Effect is
# not removed when Unreserved Life is Filled" read there), as Life a second (recoup returns over 4 s: in a steady fight
# the second's share). Your recovery-rate modifiers on it: applied (RECOUP_RATE's note, MECHD23);
# your own damage over time not counted as taken (the lower reading).
FLASK_RECOUP = re.compile(rf"^{NUM}% of Damage taken during effect Recouped as Life$", re.I)
# Romira's Requital (MECHC63; COV58's offence ranking row 11, example builds 06 / 16 / 17 / 18; an UNDERCOUNT of Life
# recovery): "Minions created by Supported Skills take a portion of Hit Damage you would otherwise have taken ... A
# percentage of Damage taken this way is Recouped by you as Life" (PoB sup_int.lua SupportRomirasRequitalPlayer:
# companion_takes_%_damage_before_you_from_support 10, loyalty_%_of_redirected_damage_recouped_as_life_for_owner 200;
# gem_stat_descriptions: "You Recoup {0}% of Damage taken from Supported Minion's Life this way as Life"). PoB moves the
# 10% to the companion's Life (SkillStatMap: TakenFromCompanionBeforeYou, CalcDefence 3154) but reads the recoup stat
# nowhere (checked: grep loyalty_%_of_redirected over PoB's src: only the skill data and the stat description; none in
# builder/ before). The boss's damage taken (objective.boss_taken, PoB's {Type}TakenHit: before an ally takes its share)
# x the support's redirect share is what the companion takes for you; that x the recoup % comes back as Life (recoup
# returns over 4 s: in a steady fight the second's share, as FLASK_RECOUP). The companion taken as there all fight
# (MEDIUM: it revives when it dies; its Life cap on the redirect not applied); recovery-rate modifiers applied
# (RECOUP_RATE's note, MECHD23).
# (MECHD23) hit_income ran only when a HIT_LINES text was there, and Romira's Requital is a support gem with no text
# line, so a build with it and none of those lines got 0 (an UNDERCOUNT): the gem's name opens the gate too.
ROMIRAS_REQUITAL = "Romira's Requital"
COMPANION_REDIRECT_STAT = "companion_takes_%_damage_before_you_from_support"
LOYALTY_RECOUP_STAT = "loyalty_%_of_redirected_damage_recouped_as_life_for_owner"
# (MECHR12; MECHR11's leftover, an UNDERCOUNT of Life recovery) Rally (SupportRallyPlayer, overlay game-27434897
# sup_str.lua 9457: "Supported Skills Consume all Endurance Charges on use, causing you to restore a percentage of your
# maximum Life for each Charge Consumed"; constant stat 10). PoB maps no modifier from it (checked: the overlay's and
# vendor PoB's src hold the stat only in gem_stat_descriptions.lua) and nothing in builder/ or engine/ read it (checked:
# git grep of mech-r1, gem-10, parse-3, fixup-2, pbexport-8). Read at the Endurance Charges the supported skill consumes
# a second (conditions.charges_reaching: the charge model's consume-all split, MECHR11's runtime consumers), x the % x
# maximum Life, into LifeOnConsumeRecovery. No charge source: 0, said.
RALLY_LIFE_STAT = "consume_endurance_charges_on_use_to_recover_%_maximum_life_per_charge"
# Damage Blocked Recouped as Mana (MECHC49; COV48 rows 10.2 / 5.0, an UNDERCOUNT before: PoB parses it to nothing,
# ModCache 7083 {nil, ...}). Stat damage_blocked_%_recouped_as_mana (checked: its users over Mods, PassiveSkills,
# SoulCoreStats and GrantedEffectStatSets, game 26650308: Alkem Eira's UniqueDamageBlockedRecoupedAsMana1 at 100, "Damage
# Blocked is Recouped as Mana", and one Soul Core row, SoulCoreStats 496 at 30 / bonded 20, "N% of damage Blocked is
# Recouped as Mana"; second source PoB's Uniques/shield.lua 364). KeywordPopups Recoup: "an amount of the stated resource
# equal to a percentage of the damage you took over 8 seconds"; in a steady fight the per-second figure is the share.
# Each blocked hit's damage is taken as the hit would have dealt after your mitigation (PoB's {Type}TakenHit at the boss's
# type shares and Deflection's expected share: the lower reading; whether Block's "damage" is before mitigation is
# UNVERIFIED), at the boss's blocked hits a second (the benefit pace, as objective.on_block). Mana recovery-rate
# modifiers not applied (UNVERIFIED, lower).
BLOCK_RECOUP_MANA = re.compile(rf"^(?:{NUM}% of )?damage blocked is recouped as mana$", re.I)
# Chaos damage prevented Recouped during a charm's effect (MECHC49; COV48 row 10.1, an UNDERCOUNT: PoB leaves leftover
# text, ModCache 4645, so applies none). Forsaken Bangle (Amethyst Charm, "Used when you take Chaos damage from a Hit"):
# "50% of Chaos damage you prevent when Hit Recouped as Life and Mana during effect", stat
# charm_x%_of_chaos_damage_from_hits_prevented_recouped_as_life_and_mana_during_effect (checked: Stats ids holding chaos
# with prevent / recoup over Mods, PassiveSkills, SoulCoreStats and GrantedEffectStatSets, game 26650308: one Mods row,
# UniqueCharmRecoupChaosDamagePrevented1; the non-charm twin x%_of_chaos_damage_from_hits_prevented_recouped_as_life_and_
# mana has no user; second source PoB's Uniques/flask.lua 124). The Chaos you prevent per hit: PoB's ChaosTakenDamage (the hit after your 'taken as' shifts, before your mitigation;
# AUDIT92 A67-285: ChaosEnemyDamage, before the shifts, counted Chaos shifted away as prevented) less ChaosTakenHit
# (after it, x Deflection's expected kept share): what Deflection prevents counts (MECHD23: KeywordPopups Deflect
# "preventing 40% of the damage from those Hits"), at the boss's Chaos share of hits, at its landed hits (the gain pace,
# as the Physical line). x the charm's uptime (flasks.uptime with its trigger); the same amount to Life and to Mana, each
# x its Recovery rate (RECOUP_RATE).
CHAOS_PREVENTED = re.compile(rf"^{NUM}% of chaos damage you prevent when hit recouped as life and mana during effect$",
                             re.I)
# Recoup of the damage your totems take (MECHD23; COV78's gap-cov78-totem-recoup, an UNDERCOUNT of your Life recovery
# since MECHB109 / MECHB112 had the boss hit totems). Stat recoup_%_of_damage_taken_by_your_totems_as_life: one carrier,
# the Watchtowers notable (PassiveSkills totems9, 5%) (checked: every Stats id holding totem with recoup / recover / leech
# / as_life / gain_life, one id, and its users over every game table, game 26650308; second source PoB's ModCache 9063 /
# 9064, the line parsed to nothing, so nothing counts twice). The damage a second: assumptions.totem_boss_damage, the
# boss's hits on each totem as models.minion_boss_kills places and lands them (its on_rows: each landed use's chance x
# its hit after the totem's defences, capped at the totem's Life + Energy Shield) over the seconds between uses, x the
# totems of that skill up (each standing all fight: the downtime of a dead totem not taken off, a small OVERCOUNT, LOW).
# Recoup returns over its window, so in a steady fight the Life a second is N% of that. Recovery-rate modifiers
# applied (RECOUP_RATE's note).
# RECOUP_RATE (MECHD23, the manager's 04:22 verification job; was UNVERIFIED in every reader here: "recovery-rate
# modifiers not applied"): every Recoup this module reads (Physical / Chaos prevented, damage Blocked, a flask's Damage
# taken, Romira's Requital, the totems' damage) is x PoB's {pool}RecoveryRateMod, PoB's own rule for Recoup (checked:
# CalcDefence.lua 774-775, calcRecoup: "{Type}{pool}Recoup = recoup x output[{pool}RecoveryRateMod]", its breakdown
# "(recovery rate modifier)"; 1877-1890, the prevented-damage pseudo-recoup the same; output.{pool}RecoveryRateMod =
# calcLib.mod(modDB, "{pool}RecoveryRate"), 1669-1674, so Mind over Matter's "50% less Mana Recovery Rate" is in it).
# Second source: the game's KeywordPopups Recoup ("recover ... a percentage of the damage you took over 8 seconds") is
# silent on rate modifiers; poe2wiki refuses automated fetches; 1.0.0.md adds a separate "Recoup Speed" (Dustbloom,
# Warmth), not read here. MEDIUM: PoB's rule, so these readers now agree with PoB's own Recoup outputs.
TOTEM_RECOUP = re.compile(rf"^recoup {NUM}% of damage taken by your totems as life", re.I)
# (PARSE1, 1.0; an UNDERCOUNT before: still.tsv "PoB left over: prevented Recouped as Life") a 1.0 unique's "10% of Fire
# Damage prevented Recouped as Life" (UniqueFireDamagePreventedRecouped1, fire_damage_prevented_recouped_as_life_%). PoB
# parses it with leftover text, so never applies it. The Fire you prevent per hit as CHAOS_PREVENTED's Chaos: PoB's
# FireTakenDamage (the boss's hit after your 'taken as' shifts, before your mitigation; AUDIT92 A67-285: FireEnemyDamage,
# before the shifts, counted Fire shifted away as prevented) less FireTakenHit x Deflection's kept share, at the boss's Fire
# share of hits (boss_hits.type_shares) and its landed hits; Recoup is from Hits only (KeywordPopups Recoup "When you
# take damage from a Hit"), so a fully Blocked hit adds none, as the Physical line. x the Life Recovery rate
# (RECOUP_RATE). Real PoB (POE2T24314, a Spark Search against Arbiter of Ash, scratch/parse1/probe6.py): 979 Fire a
# hit less the 862 taken, x 71% Fire hits x 0.562 landing/s = 46.8 prevented/s: 4.68 Life/s Recouped; without the line 0.
FIRE_PREVENTED_LIFE = re.compile(rf"^{NUM}% of fire damage prevented recouped as life$", re.I)
# (OLD1, U448, LOOP1's find of 31 Dec; an UNDERCOUNT: 0) 1.0's Dustbloom: "When Hit, lose all stacks of Fragile Regrowth to recover 10% of
# your maximum Life and Mana per stack over 4 seconds. Maximum of 10 stacks" (KeywordPopups FragileRegrowth, 27643583; patch notes 1.0.0
# line 243 the same). The item itself says "Gain 1 Fragile Regrowth each second" and "Maximum 10 Fragile Regrowth" (UniqueFragileRegrowth1),
# so that line is the sign. Stacks climb g a second to M and go at each landed hit (`landed` a second, at random): a hit takes
# m = g (1 - e^(-h M / g)) / h of them (conditions.fragile_regrowth's mean). Whether two recoveries run side by side or the newer replaces
# the older isn't in the files (UNVERIFIED): the headline is the lower, one at a time, so each runs until the next hit, 4 s at most:
# m x 10% x (1 - e^(-4 h)) / 4 a second; side by side, h x m x 10%, is said beside it. x the pools' recovery rates. Hits you deal to yourself
# (Fireflower, Hiltless, ...) set it off too and aren't counted (an undercount, said). 0.5's item had no such recovery.
FRAGILE_REGROWTH = re.compile(rf"^gain {NUM} fragile regrowth each second$", re.I)
FRAGILE_REGROWTH_MAX = re.compile(rf"^maximum {NUM} fragile regrowth$", re.I)
FRAGILE_PCT, FRAGILE_SECONDS, FRAGILE_MOST = 10.0, 4.0, 10.0
HIT_LINES = (MISSING_BEFORE_HIT, ARMOUR_ON_BLOCK, CAST_REGEN, CAST_LEECH, STUNNED_LIFE, STUNNED_ES, PREVENTED_ES,
             PREVENTED_LIFE, PREVENTED_LIFE_TRIBUTE, FLASK_RECOUP, BLOCK_RECOUP_MANA, CHAOS_PREVENTED, TOTEM_RECOUP,
             FIRE_PREVENTED_LIFE, FRAGILE_REGROWTH)


def fragile_recovery(gain: float, most: float, landed: float) -> tuple[float, float, float]:
    """(U448, above) (share of the pool recovered a second one at a time, side by side, the stacks a hit takes)."""
    if gain <= 0 or most <= 0 or landed <= 0:
        return 0.0, 0.0, 0.0
    lost = min(most, gain * (1 - math.exp(-landed * most / gain)) / landed)
    each = lost * FRAGILE_PCT / 100
    return each * (1 - math.exp(-FRAGILE_SECONDS * landed)) / FRAGILE_SECONDS, each * landed, lost


# The game's Light Stun rule (KeywordPopups LightStun, build 26476662): "up to 100% base chance for Hits that deal 100%
# of the target's maximum Life" (StunThreshold: "A Hit that deals damage equal to or greater than your Stun Threshold
# is guaranteed to Stun you, and the chance scales down linearly"), "Chances lower than 15% are treated as 0%" (the
# StunThreshold popup says 10%: the higher floor taken, a lower bound). The game's two definitions disagree on the bonus
# (PATCH_CHECK K1-o1 / R4): KeywordPopups LightStun says "Physical damage, and player (but not monster) Melee Damage,
# each have 50% more Light Stun chance"; KeywordPopups Stun says "Monster Physical damage and Melee Damage have 100% more
# and 33% more Light Stun chance and Heavy Stun buildup respectively. These bonuses are multiplicative with each other",
# as 0.3.0's note does. Two sources against one (the manager, 15 Nov 01:01: HIGH): a boss's Physical hit x2 (MECHC26;
# was x1.5, an UNDERCOUNT of the Stuns on you). Its Melee 33% more (MECHC27, the manager 15 Nov 06:59: "x(1 + 0.33 x
# share)") applies to the share of the boss's hits that are Melee (MECH76's bosses.melee_share: a share of its damaging
# skills, LOW as hits; the worst case reads the highest real preset's), split per hit (a Melee hit at 1.33x, the rest at
# 1x, each under the 100% cap and the 15% floor: the manager's x(1 + 0.33 x share) wherever neither binds). Heavy Stun
# buildup on you isn't modelled here (only Light Stuns). Without melee_share (a tool before train 57): no bonus, said.
# PoB's own SelfStunChance uses other constants (Data.lua StunBaseMult 200,
# MinStunChanceNeeded 20) on its all-types-at-once enemy hit: not read
LIGHT_STUN_FLOOR, PHYSICAL_STUN_MORE, MONSTER_MELEE_STUN_MORE = 0.15, 2.0, 1.33
STUN_MORE_PER_RECENT, RECENT_STUN_SECONDS = 0.5, 4.0  # (MECHC27, L1-1: stuns_taken)


# (MECHD22; the re-check of passives-no-effect-stun-on-you, the manager 9 Dec 03:59) two lines PoB leaves unapplied:
# - "You cannot be Light Stunned if you've been Stunned Recently" (PoB: never on, its Condition StunnedRecently unset):
#   after each Stun, 4 s ("Recently") with no Light Stun: the Stuns a second s become s / (1 + 4 s) (a dead time, the
#   Stun's own count; Heavy Stuns not added, a small overcount kept). Read from the build's lines (`_texts`) or
#   `_light_immune_recent` (flasks' charm path).
# - "N% increased Stun Threshold during Empowered Attacks" (PoB parses StunThreshold INC N with the condition left as
#   text: not applied): `_empowered_threshold` = (N, q), q the share of the fight spent in Empowered attacks (Assumptions:
#   the build's own Empowered uses over the main skill's uses x its time; MEDIUM-LOW). The rate is mixed
#   (1 - q) s(T) + q s(T x (1 + N%)) (the INC taken as multiplying PoB's threshold: a little high, its other increases
#   not subtracted, LOW). No Empowered uses: q 0, nothing.
LIGHT_IMMUNE_RECENT = re.compile(r"^You cannot be Light Stunned if you've been Stunned Recently$", re.I)
EMPOWERED_THRESHOLD = re.compile(r"^(\d+(?:\.\d+)?)% increased Stun Threshold during Empowered Attacks$", re.I)


def stuns_taken(stats: dict, sizes: dict[str, float], weights: dict[str, float], landed: float) -> tuple[float, str]:
    """stuns_taken_base with the two lines above (MECHD22)."""
    texts = [str(t).strip() for t in stats.get("_texts") or ()]
    immune = bool(stats.get("_light_immune_recent")) or any(LIGHT_IMMUNE_RECENT.match(t) for t in texts)
    inc, share = stats.get("_empowered_threshold") or (0.0, 0.0)
    rate, how = stuns_taken_base(stats, sizes, weights, landed)
    if inc > 0 and share > 0 and rate > 0:
        high, _ = stuns_taken_base({**stats, "StunThreshold": _num(stats.get("StunThreshold")) * (1 + inc / 100)},
                                   sizes, weights, landed)
        mixed = (1 - share) * rate + share * high
        how += (f"; {inc:g}% increased Stun Threshold during Empowered Attacks, {share:.0%} of the fight: "
                f"{rate * 60:.1f} -> {mixed * 60:.1f} a minute (the INC on PoB's threshold, LOW)")
        rate = mixed
    if immune and rate > 0:
        cut = rate / (1 + RECENT_STUN_SECONDS * rate)
        how += (f"; no Light Stun for {RECENT_STUN_SECONDS:g} s after each Stun (your line): {rate * 60:.1f} -> "
                f"{cut * 60:.1f} a minute")
        rate = cut
    return rate, how


def stuns_taken_base(stats: dict, sizes: dict[str, float], weights: dict[str, float], landed: float
                     ) -> tuple[float, str]:
    """(Light Stuns the boss's hits put on you a second, how): `landed` hits a second, a `weights[t]` share of them of
    damage type t, each of `sizes[t]` damage after mitigation, against PoB's StunThreshold, less its StunAvoidChance."""
    threshold = _num(stats.get("StunThreshold"))
    avoid = min(max(_num(stats.get("StunAvoidChance")), 0.0), 100.0) / 100
    if threshold <= 0 or landed <= 0 or avoid >= 1:
        return 0.0, ("the build can't be Stunned" if avoid >= 1 else "no boss hit lands" if landed <= 0
                     else "no Stun Threshold")
    from builder.search import bosses

    melee_of = getattr(bosses, "melee_share", None)
    melee, melee_how = melee_of(stats) if melee_of is not None else (0.0, "no melee share in this build of the tool")
    melee = min(max(melee, 0.0), 1.0)

    def one(size: float) -> float:
        each = min(1.0, size)
        return each if each >= LIGHT_STUN_FLOOR else 0.0

    def chance_at(scale: float) -> tuple[float, list[str]]:
        total, parts = 0.0, []
        for t, w in weights.items():
            base = max(sizes.get(t, 0.0), 0.0) * (PHYSICAL_STUN_MORE if t == "Physical" else 1.0) / (threshold * scale)
            each = melee * one(base * MONSTER_MELEE_STUN_MORE) + (1 - melee) * one(base)
            total += w * each
            if w > 0:
                parts.append(f"{t} {w:.0%} of hits, {each:.0%}")
        return total, parts

    # (MECHC27; PATCH_CHECK L1-1, a small OVERCOUNT before) 0.2.0: "Players have 50% more Light Stun Threshold per time
    # stunned in past 4 seconds" (PoB Data/Misc.lua 222: light_stun_threshold_+%_final_per_number_of_times_stunned_in_past_
    # duration_from_ot 50; no PoB module reads it; no later note changes it). The Stuns a second s solve s = landed x
    # chance(threshold x (1 + 50% x 4 s x s)) (bisection): the expected count in the past 4 s, not each moment's own
    # count, and "more per time" taken as 1 + 50% per Stun (MEDIUM: the average of a nonlinear rule)
    first, _ = chance_at(1.0)
    raw = landed * first * (1 - avoid)
    low, high = 0.0, raw
    for _ in range(40):
        mid = (low + high) / 2
        if landed * chance_at(1 + STUN_MORE_PER_RECENT * RECENT_STUN_SECONDS * mid)[0] * (1 - avoid) > mid:
            low = mid
        else:
            high = mid
    rate = (low + high) / 2
    scale = 1 + STUN_MORE_PER_RECENT * RECENT_STUN_SECONDS * rate
    chance, parts = chance_at(scale)
    return rate, (f"{landed:.3f} boss hits landing/s x {chance:.1%} Light Stun chance ({'; '.join(parts)}: hit size "
                  f"after mitigation / Stun Threshold {threshold:,.0f}, a monster's Physical 100% more, its Melee 33% more on "
                  f"{melee:.0%} of hits ({melee_how}), under 15% none)"
                  + (f" x {1 - avoid:.0%} not avoided" if avoid > 0 else "")
                  + (f"; your threshold {scale - 1:.0%} higher from the Stuns of the past 4 s (50% more per Stun; "
                     f"{raw * 60:.1f} a minute without it)" if rate > 0 else "")
                  + "; each hit at its type's full size (LOW)")


def boss_stuns(hit: dict) -> tuple[float, str]:
    """(Light Stuns a second, how) from a stats-like dict (PoB's {Type}TakenHit, enemySkillTime, EvadeChance,
    EffectiveBlockChance, DeflectChance, DeflectEffect, StunThreshold, StunAvoidChance; "_boss" the request's boss): the
    boss's hits that land at the "when hit" benefit pace (objective.benefit_every), each type at its full hit size after
    mitigation and Deflection's expected share and its share of the boss's hits (MECHC15's stuns_taken; MECHC16: shared by
    the "when Stunned" recovery line and charms "Used when you become Stunned")."""
    from builder.search import boss_hits, objective  # (objective imports this module)

    def one(read: dict) -> tuple[float, str]:
        _, _, deflect = objective.boss_taken(read)
        landed = boss_hits.stun_land_share(read) / objective.benefit_every(read)  # (MECHD33 turn 5: Blocked hits Stun)
        keep, deflect, kept = deflect_stun_split(read, deflect)  # (MECHC77: Atziri's Step)
        sizes = light_stun_sizes(read, deflect)  # (MECHD33 turn 4: each source type's whole hit)
        rate, how = stuns_taken(read, sizes, boss_hits.type_shares(boss_hits.boss_name(read)), landed * keep)
        return rate, how + kept

    # (MECHC19, AUDIT29 A29-1: a gain) the worst-case pinnacle reads the lowest real boss's Stuns (boss_hits.gain_floor)
    return boss_hits.gain_floor(hit, one)


NO_LIFE = re.compile(r"cannot recover life other than from leech", re.I)
NO_MANA = re.compile(r"mana recovery other than regeneration cannot recover mana", re.I)
# Recovery on events no rate here reads yet (MECHC11's inventory section 7): named in the note, never counted (undercount)
EVENT_UNREAD = {
    # (Spirit Charges: no model of their gain or loss yet; MECHC13 left it here, an undercount)
    "Life when you lose a Spirit Charge": re.compile(r"recover \S+ of maximum life when you lose a spirit charge", re.I),
    "Life when your Trap is triggered": re.compile(r"life when your trap is triggered", re.I),
    # ("Life per Remnant's Rage (Sanguine Revelry)": read since MECHC88, assumptions.SANGUINE_LIFE_STAT)
    "all Mana when a flask is Used": re.compile(r"^recover all mana when used$", re.I),
}



# Time lost to Light Stuns on you (MECHC49; RESEARCH40 R40-4, HIGH; PLANS6's kw-light-stun, an OVERCOUNT before: a
# Light Stun stops you acting, "preventing them from taking actions for a fraction of a second" (KeywordPopups
# LightStun), and nothing took that time off). The live character.ot: stun_base_duration_override_ms 500 (the Light
# Stun; base_heavy_stun_duration_ms 3000 is the Heavy one); PoB's StunDuration = 0.5 s x (1 + increased stun duration on
# you) / (1 + Stun Recovery), rounded up to a server tick (CalcDefence 2809-2813), read here. The Light Stuns a second:
# stuns_taken (the 15% floor, Physical's and melee's more Light Stun chance, the 50% more threshold per Stun in the past
# 4 s, PoB's StunAvoidChance: "Cannot be Light Stunned" is StunImmune there, so 0) over the boss's landed hits of each
# type at its OWN per-USE cadence (bosses.USE_EVERY) with the user's 2/3 of its dodgeable hits dodged and red-flash hits
# avoided (boss_hits.ailment_hits, the headline readings; MECHC50: the manager's call in its brief, item 3d). On the worst-case pinnacle, the worst
# real preset (a cost), as chill_and_freeze_on_you; the defence cadence (one hit every enemySkillTime, 82% of the fight
# on the bare Spark skeleton: far above any one boss) is the upper row. The share lost L = Light Stuns a second x
# StunDuration, at most 90%; it reaches PoB as Speed MORE -100 x L (tag LightStunned; MECHC50: not ActionSpeed, which
# "Unaffected by Slows" drops, and a stun isn't a Slow), behind assumptions.BOSS_TIME_CUTS. MEDIUM: a stun while Frozen
# isn't taken off (a small overcount of the loss); the stun animation running past 0.5 s: UNVERIFIED (R40-4). Row:
# without Light Stuns, 0.
LIGHT_STUN_FIELDS = ("StunThreshold", "StunAvoidChance", "StunDuration", "enemySkillTime", "EvadeChance",
                     "EffectiveBlockChance", "EffectiveProjectileBlockChance", "DeflectChance", "DeflectEffect",
                     "PhysicalTakenHit", "FireTakenHit", "ColdTakenHit", "LightningTakenHit", "ChaosTakenHit")
LIGHT_STUN_BASE, LIGHT_STUN_MOST = 0.5, 0.9
# (MECHC77; the coverage audit's open unique row 14.2, 8 of NINJA1's codes: an OVERCOUNT of the time lost to Light Stuns
# for them) Atziri's Step: "Cannot be Light Stunned by Deflected Hits" (stat cannot_be_light_stunned_by_deflected_hits,
# Mods UniqueCannotBeLightStunnedByDeflectedHits1; checked: the Stats ids holding both "deflect" and "stun" in game
# 26650308 (that one), its carriers in Mods (that one unique), PassiveSkills and the skill stat sets (none); PoB's
# ModCache 6860 leaves the line's text over: it applies nothing). Deflected hits can't Light Stun you, so with the line
# only the hits NOT Deflected can (1 - PoB's DeflectChance of the landed hits), each at its full size (the Deflection
# factor objective.boss_taken blends into every hit's size belongs to the Deflected ones). Without the line the reading
# is unchanged (every hit at the blended size, MEDIUM).
DEFLECTED_NO_LIGHT_STUN = re.compile(r"^cannot be light stunned by deflected hits$", re.I)


def deflect_stun_split(read: dict, deflect: float) -> tuple[float, float, str]:
    """(the share of landed hits that can Light Stun you, the size factor on each, how) (DEFLECTED_NO_LIGHT_STUN's note):
    `deflect` objective.boss_taken's blended Deflection factor; `read["_texts"]` the build's lines, or
    `read["_deflect_stops"]` holding "LightStun" (flasks.deflect_stops, the charm triggers' hits)."""
    texts = read.get("_texts") or ()
    if "LightStun" not in (read.get("_deflect_stops") or ()) and not any(
            DEFLECTED_NO_LIGHT_STUN.match(str(t).strip()) for t in texts):
        return 1.0, deflect, ""
    chance = min(max(_num(read.get("DeflectChance")), 0.0), 100.0) / 100
    return 1.0 - chance, 1.0, (f"; Deflected hits can't Light Stun you (Atziri's Step): only the {1 - chance:.0%} not "
                               "Deflected, at full size")


def _light_stuns(read: dict, cadence: str = "use") -> tuple[float, str]:
    """(Light Stuns a second, how) on one preset's stats at `cadence` (boss_hits.ailment_hits')."""
    from builder.search import boss_hits, objective  # (objective imports this module)

    _, _, deflect = objective.boss_taken(read)
    read = {**read, "_onyou_cadence": cadence, "_onyou_source": True,  # (MECHD33 turn 4: each hit once, by its source)
            "_onyou_blocked_stuns": read.get("_onyou_blocked_stuns", True)}  # (turn 5: Blocked hits Stun, but raised)
    hits = {t: boss_hits.ailment_hits(read, t)[0] for t in objective.RECOVERY_DAMAGE_TYPES}
    landed = sum(hits.values())
    if landed <= 0:
        return 0.0, "no boss hit lands"
    keep, deflect, kept = deflect_stun_split(read, deflect)  # (MECHC77: Atziri's Step)
    sizes = light_stun_sizes(read, deflect)  # (MECHD33 turn 4: each source type's whole hit)
    rate, how = stuns_taken(read, sizes, {t: h / landed for t, h in hits.items()}, landed * keep)
    return rate, f"{boss_hits.boss_name(read) or 'the boss'}: {how}{kept}"


def landed_hits(read: dict, cadence: str = "use") -> tuple[float, str]:
    """(MECHC51) (the boss's landed hits a second on you, how) at `cadence` (boss_hits.ailment_hits' per-type hits
    summed: its own uses, the dodge, red-flash avoided, after PoB's evade and block)."""
    from builder.search import boss_hits, objective  # (objective imports this module)

    worst = boss_hits._worst()
    if cadence == "use" and worst is not None and boss_hits.boss_name(read) == worst:
        # (the worst case: the real preset landing the most hits, as light_stun_lost reads it, not the defence cadence)
        picks = sorted(((landed_hits(r, cadence)[0], n) for n, r in boss_hits.real_readings(read)), key=lambda p: -p[0])
        if picks:
            return picks[0][0], f"the worst real preset, {picks[0][1]}: {picks[0][0] * 60:.1f} landed hits a minute"
    read = {**read, "_onyou_cadence": cadence, "_onyou_source": True}  # (MECHD33 turn 4: each hit once, by its source)
    hits = sum(boss_hits.ailment_hits(read, t)[0] for t in objective.RECOVERY_DAMAGE_TYPES)
    return hits, f"{boss_hits.boss_name(read) or 'the boss'}: {hits * 60:.1f} landed hits a minute"


# (COV70; the coverage ranking's gem-stat "damage" slice: active_block_light_stun_threshold_+%_final "PoB never reads
# this stat", Raise Shield in 52 of NINJA1's 305 saved builds) Raise Shield's "50% more Light Stun Threshold while
# actively Blocking" (ShieldBlockPlayer constant 50, every level; the same stat on the [DNT] Kinetic Bash crossbow skill,
# not live). While the shield is raised the build's Light Stun Threshold is x1.5, so the Light Stuns of that share of the
# fight are read at it: rate = (1 - r) x rate(T) + r x rate(1.5 T), r the raised share (Raise Shield taps a second x
# RAISED_TAP_SECONDS, the build's own taps from models.raised_plan, a round behind; 0 without taps: no change). (COV72,
# RESEARCH92 R92-11, HIGH, the skill's text: a hit Blocked while the shield is raised does NOT Light Stun you; COV70 read
# those hits at PoB's passive Block chance, an overcount.) In the raised window every Blockable hit is Blocked and none
# Evaded ("You cannot Evade while your Shield is raised", MECHB85's reading in models.energy_gain), so only the hits that
# can't be Blocked land there: the window is read with Block 100% and Evade 0% (boss_hits.land_share: the red-flash share
# plus the evade-only share). Resonating Shield's held channel carries no such stat (checked: the stat sits on
# ShieldBlockPlayer, HazardousHoldoutPlayer ([DNT]) and a Rogue Exile copy only, 26650308; no Mod or passive).
RAISED_LIGHT_STUN_MORE = 0.5  # active_block_light_stun_threshold_+%_final 50
# (MECHD34; the manager 10 Dec 13:35 (2), MECHD33's named OVERCOUNT of Light Stuns on you) Two more windows with no Light
# Stun, from the skills' own text (checked: ActiveSkills refutation / runic_reprieve, game 26650308; poe2db Light_Stun
# lists the same two beside Raise Shield, MECHD33 turn 5):
# - Refutation: "While this Buff is active, you cannot be Light Stunned": no Light Stun at all in the buff's share of
#   the fight (read["_refute_share"]: models.ParryPlan.guarded, the parry plan's cast-on-cooldown buff share; 0 when the
#   plan doesn't cast it);
# - Runic Reprieve: "While Channelling this Skill, you cannot be Light Stunned by Hits you Block", its bubble "Blocking
#   Hits against you": in the share of the boss's damaging uses it is channelled into (read["_reprieve_share"]:
#   Assumptions.ward_damaged_share's channels over the boss's uses, the build's own play, a round behind), every Blockable
#   hit is Blocked and doesn't Light Stun; the hits it can't Block (red-flash) still do; Evasion kept as the build's (the
#   channel's Evade: UNVERIFIED; it changes nothing here, an evaded hit doesn't Stun either). Its per-level "Stun
#   Threshold while performing" (active_skill_stun_threshold_+%_while_performing_action) isn't read for the hits it
#   can't Block (a small OVERCOUNT of those stuns, named). The windows don't overlap: Refutation's share first, then
#   Raise Shield's and Reprieve's within what is left (each cut to it). Without a window: the plain reading.


# (PARSE21, MECHR26 row 106, an UNDERCOUNT of defence before: PoB 1.0 reads no stat for it, ModCache {nil}; no-model
# screen POE2T34683) "Cannot be Light Stunned while Channeling" (stat cannot_be_light_stunned_while_channelling: Ervig's
# Cane UniqueCannotBeLightStunnedWhileChanneling1, a soul core): no Light Stun in the share of the fight you channel
# (read["_channel_immune_share"]: conditions.channelling_share, the build's own channelled main / side skills, 0 without
# a channelled skill). Taken after Refutation's buff and before the raised / Reprieve windows (Reprieve is a channel).
CHANNEL_NO_LIGHT_STUN = re.compile(r"^cannot be light stunned while channell?ing$", re.I)


def _light_stuns_raised(read: dict, cadence: str = "use") -> tuple[float, str]:
    """(COV70) _light_stuns blended over the raised share `read["_raised_share"]` at RAISED_LIGHT_STUN_MORE's
    threshold (the note above); (MECHD34) and over Refutation's buff (`_refute_share`, none) and Runic Reprieve's
    channels (`_reprieve_share`, the Blockable hits none)."""
    rate, how = _light_stuns(read, cadence)
    refute = min(max(_num(read.get("_refute_share")), 0.0), 1.0)
    bastion = min(max(_num(read.get("_bastion_share")), 0.0), 1.0)  # (MISSING13, U235: Bastion of Light's Buff, a window as it)
    refute = 1.0 - (1.0 - refute) * (1.0 - bastion)
    chan = min(max(_num(read.get("_channel_immune_share")), 0.0), 1.0 - refute)
    raised = min(max(_num(read.get("_raised_share")), 0.0), 1.0 - refute - chan)
    reprieve = min(max(_num(read.get("_reprieve_share")), 0.0), 1.0 - refute - chan - raised)
    if read.get("_channel_immune"):
        # (AUDIT106 A67-473, PLAUSIBLE OVER before: Raise Shield and Runic Reprieve are Channel skills themselves, Skills
        # other.lua 13531 / 15018) with the line their held time is channel time, so immune: the windows are one union,
        # at least the channel share and at least their time (channelling_share may already hold them), none twice
        chan = min(max(chan, raised + reprieve), 1.0 - refute)
        raised = reprieve = 0.0
    threshold = _num(read.get("StunThreshold"))
    if rate <= 0 or (raised <= 0 or threshold <= 0) and refute <= 0 and reprieve <= 0 and chan <= 0:
        return rate, how
    blended, parts = (1 - refute - chan - raised - reprieve) * rate, []
    if raised > 0 and threshold > 0:
        up = _light_stuns({**read, "StunThreshold": threshold * (1 + RAISED_LIGHT_STUN_MORE), "EvadeChance": 0.0,
                           "EffectiveBlockChance": 100.0, "_onyou_blocked_stuns": False}, cadence)[0]
        blended += raised * up
        parts.append(f"the {raised:.0%} of the fight with Raise Shield raised: every Blockable hit Blocked, which doesn't "
                     f"Light Stun (RESEARCH92 R92-11), the rest at 50% more Light Stun Threshold ({up * 60:.1f} a minute "
                     "there)")
    elif raised > 0:
        blended += raised * rate
    if reprieve > 0:
        bubble = _light_stuns({**read, "EffectiveBlockChance": 100.0, "_onyou_blocked_stuns": False}, cadence)[0]
        blended += reprieve * bubble
        parts.append(f"the {reprieve:.0%} of the boss's uses Runic Reprieve is channelled into: every Blockable hit "
                     f"Blocked, which doesn't Light Stun while channelling (its skill text; {bubble * 60:.1f} a minute "
                     "there, the hits it can't Block)")
    if refute > 0:
        parts.append(f"the {refute:.0%} of the fight under {'Bastion of Light' if bastion > 0 else 'Refutation'}'s buff: no Light Stun "
                     "(its skill text)")
    if chan > 0:
        parts.append(f"the {chan:.0%} of the fight you channel: no Light Stun (Cannot be Light Stunned while Channeling)")
    return blended, how + "; " + "; ".join(parts) + f" ({rate * 60:.1f} a minute without)"


def light_stun_lost(stats: dict) -> tuple[float, list[dict]]:
    """(the share of the fight lost to Light Stuns, rows): the note above. `stats`: LIGHT_STUN_FIELDS and "_boss"
    (and "_raised_share": the share of the fight Raise Shield is raised, COV70)."""
    from builder.search import boss_hits

    worst = boss_hits._worst()
    if stats.get("_map_all_types"):  # (R10 MAP2: packs.on_you_view, the map packs at the build's clear)
        rate, how = _light_stuns_raised(stats, "defence")
        how = f"map packs: {how}"
    elif worst is not None and boss_hits.boss_name(stats) == worst:
        picks = sorted(((*_light_stuns_raised(read), name) for name, read in boss_hits.real_readings(stats)),
                       key=lambda r: -r[0])
        rate, how, _ = picks[0]
        others = ", ".join(f"{n}: {r * 60:.1f}" for r, _, n in picks[1:] if r > 0)
        how = f"the worst real preset ({how})" + (f"; the others a minute: {others}" if others else "")
    else:
        rate, how = _light_stuns_raised(stats)
    upper = _light_stuns_raised(stats, "defence")[0]
    seconds = _num(stats.get("StunDuration")) or LIGHT_STUN_BASE
    if rate <= 0 and upper <= 0:
        return 0.0, []
    lost = min(rate * seconds, LIGHT_STUN_MOST)
    return lost, [{"label": "Time lost to Light Stuns on you*",
                   "value": (f"{lost:.1%} of the fight (Speed x{1 - lost:.3f}); at the "
                             f"defence cadence: {min(upper * seconds, LIGHT_STUN_MOST):.1%}"),
                   "basis": (f"{rate * 60:.1f} Light Stuns a minute ({how}) x {seconds:.3f} s each (0.5 s base, the game's "
                             "character file; your Stun Recovery in PoB's StunDuration; R40-4). The boss's own uses (USE_EVERY), "
                             "2/3 of its dodgeable hits dodged (the user's rate), red-flash hits avoided; a stun while "
                             "Frozen not taken off. Row: without Light Stuns, 0% lost"),
                   "play": "more Stun Threshold or Stun Recovery cuts it (Cannot be Light Stunned: none)",
                   "confidence": "MEDIUM-LOW (0.5 s HIGH; the stun count from the presets' uses MEDIUM-LOW)"}]

def _sum(pattern: re.Pattern, texts: list[str], pool: str | None = None) -> float:
    total = 0.0
    for t in texts:
        for m in pattern.finditer(t):
            if pool is None or m.group(2).lower() == pool.lower():
                total += float(m.group(1))
    return total


@dataclass
class Income:
    """Life and Mana a second per field, with the parts the note names and the lines no rate reads."""
    rates: dict[str, float] = field(default_factory=lambda: {f: 0.0 for f in ALL_FIELDS})
    parts: list[str] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)
    # (MECHC16, AUDIT28 A28-4) Mana a second that is Regeneration ("Regenerate N% of maximum Mana over 2 seconds when you
    # Consume a corpse"): Indigon's "Mana Recovery other than Regeneration cannot Recover Mana" leaves it (restrict)
    mana_regen: float = 0.0
    # (MECHC74; MECHB78's ask via the manager 29 Nov 07:00: a small OVERCOUNT of unknown size, recovery from events counted
    # as fixed income though the capped main skill's OWN hits make them, so it should fall with the capped pace) {field:
    # the part of its amount a second the main skill's own hits make} (MAIN_HIT_TAGS' note); build.recovery_main_hits
    main_hit: dict[str, float] = field(default_factory=dict)
    # (MECHC94) {pool: amount a second} of build.extra_income's sources a restricting line allows (extra_income's note:
    # Mana "regeneration" under Indigon's line, Life "leech" under Vaal Pact's): restrict keeps them
    extra_kept: dict[str, float] = field(default_factory=dict)
    # (FIX2, U356: LEECH_LOST_SHARE's note) {LEECH_LOST_SHARE's and LEECH_EXCESS_SHARE's fields: the share}
    leech: dict[str, float] = field(default_factory=dict)

    def add(self, name: str, amount: float, how: str, main: float = 0.0) -> None:
        """`main`: the share of `amount` the main skill's own hits make (0: none, or not tagged; MAIN_HIT_TAGS)."""
        if amount > 0:
            self.rates[name] += amount
            self.parts.append(f"{how}: {amount:,.1f}/s")
            if main > 0:
                self.main_hit[name] = self.main_hit.get(name, 0.0) + amount * min(1.0, main)

    def pool(self, pool: str) -> float:
        return sum(self.rates[f] for f in FIELDS[pool] if f != LEECH_RESISTED.get(pool) and f not in NEGATIVE_FIELDS)


def kill_loss_each(texts: list[str], pool: str, size: float) -> float:
    """The build's "Lose N% of maximum <pool> on Kill" a Kill (KILL_LOSS), at a `size` maximum."""
    pct = sum(float(m.group(1)) for t in texts if (m := KILL_LOSS.match(t.strip())) and m.group(2).title() == pool)
    return pct / 100 * max(size, 0.0)


# (PARSE11: Seske's Spoon, UniqueRecoverXManaOnCriticalKillingBlow1, overlay ModItemExclusive 6384; PoB parses nothing,
# POE2T31119) "Recover N Mana when you Kill an Enemy with a Critical Hit": the build's add kills a second x the share of
# them its own critical Hits land (on_kill's `crit_kill`: the main skill's crit chance x the Hit share of its kills,
# models.hit_kill_share; MEDIUM-LOW: the killing blow taken as an ordinary hit of the main skill). A lone boss: no kill, 0.
CRIT_KILL_MANA = re.compile(r"^Recover (\d+(?:\.\d+)?) Mana when you Kill an Enemy with a Critical Hit$", re.I)


def on_kill(income: Income, stats: dict, texts: list[str], enemies: float,
            crit_kill: tuple[float, str] = (0.0, ""), cull_life_pct: float = 0.0) -> None:
    """PoB's LifeOnKill / ManaOnKill and the "enemy dies in your Presence" lines at `enemies` kills a second.
    `crit_kill` (PARSE11): (share of those kills landed by your critical Hits, how) for CRIT_KILL_MANA.
    (POBAFIX4, POBA4 rank 449, an OVERCOUNT before) PoB parses "Lose N% of maximum Life on Kill" into a NEGATIVE
    LifeOnKill BASE (PercentStat; ModCache 8519 / 8524, CalcOffence 4553), so it nets a positive on-Kill gain down before
    the clamp at 0 here: the loss is added back to PoB's sum and taken off as its own NEGATIVE field, LifeLostOnKill, in
    kill_loss_income (one reading). The Mana twin isn't in PoB's ManaOnKill (ModCache 8520: a Mana BASE), so not added.
    `cull_life_pct` (MECHR42, a DOUBLE MODEL): the main skill's recover_%_maximum_life_on_cull, which PoB's SkillStatMap
    556 puts in its LifeOnKill (BASE PercentStat Life) on EVERY kill while cull_income credits it at the Culls: taken out
    of PoB's sum here (real PoB POE2T34658: Life Drain, LifeOnKill 158 = 12% of 1,309 Life, read on Kill AND on Cull)."""
    if enemies <= 0:
        return
    shield = max(_num(stats.get("EnergyShieldOnKill")), 0.0)  # (MISSING6, U94, an UNDERCOUNT: PoB's third pool on Kill)
    income.add("EnergyShieldOnEventRecovery", shield * enemies,
               f"Energy Shield on Kill {shield:,.0f} (PoB's EnergyShieldOnKill) x {enemies:.3f} enemy kills/s")
    for pool in ("Life", "Mana"):
        name = f"{pool}OnKillRecovery"
        back = kill_loss_each(texts, pool, _num(stats.get(pool))) if pool == "Life" else 0.0
        if pool == "Life" and cull_life_pct > 0:
            back -= cull_life_pct / 100 * _num(stats.get("Life"))
        each = max(_num(stats.get(f"{pool}OnKill")) + back, 0.0)
        income.add(name, each * enemies, f"{pool} on Kill {each:,.0f} (PoB's {pool}OnKill) x {enemies:.3f} enemy kills/s")
        pct = _sum(PRESENCE_DEATH, texts, pool)
        maximum = _num(stats.get(pool))
        income.add(name, pct / 100 * maximum * enemies,
                   f"{pct:g}% of maximum {pool} when an enemy dies in your Presence x {enemies:.3f}/s (every add taken "
                   "as dying in your Presence, LOW)")
    crit_mana = sum(float(m.group(1)) for t in texts if (m := CRIT_KILL_MANA.match(t.strip())))
    if crit_mana > 0:
        share = min(max(crit_kill[0], 0.0), 1.0)
        income.add("ManaOnKillRecovery", crit_mana * enemies * share,
                   f"{crit_mana:g} Mana when you Kill with a Critical Hit x {enemies:.3f} enemy kills/s x {share:.0%} "
                   f"of them critical Hits of yours ({crit_kill[1] or 'no crit read'}; MEDIUM-LOW)")


def remnant_income(income: Income, skills: dict[str, dict], stats: dict, texts: list[str], *, hits: float,
                   crits: float, ailment_share: float, ailment_how: str, enemies: float,
                   others: tuple[float, str] = (0.0, ""), multiplier: float = 1.0, multiplier_how: str = "") -> None:
    """Life / Mana Remnants (`skills`: {name: {"gain": per Remnant, "levelStats": {...}}}) at the build's hits, crits on
    a target with an Elemental Ailment (`ailment_share` of the fight) and kills; pickup lines on every Remnant the build
    collects: these plus `others` (the build's other Remnant sources a second and what they are; MECHC15, A26-3).
    `multiplier`: times each Remnant made counts when collected (additional Remnants, reappearing, double pickups;
    assumptions.remnant_multiplier; COV17), on the Life / Mana Remnants' own gain and on the pickup lines."""
    count = made = 0.0
    times = f" x{multiplier:.3g} ({multiplier_how})" if multiplier != 1.0 else ""
    from builder.search import r10_models10  # (ITEMS13: Powertread: their own gain only; the pickup lines below read all)

    keep, keep_how = r10_models10.typed_remnant_keep(texts)
    for name, info in skills.items():
        level = {**REMNANT_DEFAULTS, **{k: _num(v) for k, v in (info.get("levelStats") or {}).items()}}
        pool = "Life" if name == LIFE_REMNANTS else "Mana"
        gain = _num(info.get("gain"))
        if name == LIFE_REMNANTS:
            every, triggers = level[LIFE_EVERY] / 1000, hits
            kills = level[LIFE_ON_KILL] / 100 * enemies
            trigger_how = f"{hits:.2f} hits/s"
        else:
            every, triggers = level[MANA_EVERY] / 1000, crits * ailment_share
            kills = level[MANA_ON_KILL] / 100 * enemies * ailment_share
            trigger_how = f"{crits:.2f} crits/s x the boss carrying an Elemental Ailment {ailment_share:.0%} ({ailment_how})"
        # (the next Remnant waits `every` s, then for the next qualifying hit: 1 / (every + 1 / rate))
        timed = 1.0 / (every + 1.0 / triggers) if triggers > 0 and every > 0 else 0.0
        rate = (timed + kills) * multiplier * _num(info.get("scale", 1.0))  # (MECHC60: its supports' extra Remnants)
        count += rate
        # (MECHC76, MAIN_HIT_TAGS) the part of the timed Remnants that moves with the main skill's hits: d ln(timed) /
        # d ln(its hits) = (1 / triggers) / (every + 1 / triggers) (the wait for the next hit moves, the cooldown doesn't)
        moves = (timed * (1.0 / triggers) / (every + 1.0 / triggers) * multiplier * _num(info.get("scale", 1.0))
                 if timed > 0 else 0.0)
        made += moves
        income.add(f"{pool}RemnantRecovery", rate * gain * keep,
                   f"{name} {rate:.3f} Remnants/s x {gain:,.0f} {pool} (one at most every {every:g} s on {trigger_how}"
                   + (f", plus {kills:.3f}/s from kills" if kills > 0 else "") + times + (f"; {keep_how}" if keep < 1.0 else "")
                   + "; at the share collected: 'Remnants made at the boss', assumptions.TARGET_REMNANTS)",
                   moves / rate if rate > 0 else 0.0)
    other = max(0.0, others[0]) * multiplier
    for pool in ("Life", "Mana"):
        pct = _sum(REMNANT_PICKUP, texts, pool)
        if pct > 0 and count + other > 0:
            income.add(f"{pool}RemnantRecovery", pct / 100 * _num(stats.get(pool)) * (count + other),
                       f"{pct:g}% of maximum {pool} per Remnant collected x {count + other:.3f}/s ("
                       + (f"Life / Mana Remnants {count:.3f}/s" if count else "")
                       + ("; " if count and other else "")
                       + (f"other Remnants {other:.3f}/s{times}: {others[1]}" if other else "")
                       + "; each taken as collected)", made / (count + other))
        regen = _sum(REMNANT_RECENT_REGEN, texts, pool)
        if regen > 0:
            got = count + other
            share = 1.0 - math.exp(-RECENTLY_S * got) if got > 0 else 0.0
            even = min(1.0, RECENTLY_S * got)
            if share > 0:
                income.add(f"{pool}RemnantRecovery", regen / 100 * _num(stats.get(pool)) * share,
                           f"Regenerate {regen:g}% of maximum {pool} a second while a Remnant was collected in the past "
                           f"{RECENTLY_S:g} s: {share:.0%} of the fight at {got:.3f} Remnants collected/s (at random "
                           f"times; evenly spaced: {even:.0%}; PoB's {pool} Regeneration rate modifiers not applied, "
                           "an undercount where the build has them; MEDIUM)", made / got)
            else:
                income.parts.append(f"Regenerate {regen:g}% of maximum {pool} a second if a Remnant was collected "
                                    "Recently: 0, the build makes no Remnant")


def charm_income(income: Income, charms: list[tuple[str, str, float, str]], stats: dict, texts: list[str]) -> None:
    """`charms`: (name, raw item text, uses a second, how) per equipped charm."""
    any_pct = _sum(CHARM_ANY, texts)
    total = 0.0
    for name, raw, uses, how in charms:
        total += uses
        if uses <= 0:
            continue
        for line in raw.splitlines():
            if m := CHARM_OWN.match(line.strip()):
                pool = m.group(2).capitalize()
                income.add(f"Charm{pool}RecoveryRate", float(m.group(1)) * uses,
                           f"{name}: {float(m.group(1)):g} {pool} when used x {uses:.3f} uses/s ({how})")
    if any_pct > 0 and total > 0:
        income.add("CharmManaRecoveryRate", any_pct / 100 * _num(stats.get("Mana")) * total,
                   f"{any_pct:g}% of maximum Mana when a Charm is used x {total:.3f} charm uses/s")


# "Recover N% of maximum Life when you use a Mana Flask" (MECHC33; COV37 via the manager, 16 Nov 11:48: an UNDERCOUNT,
# listed in EVENT_UNREAD before; PoB: no mod, ModCache 9097 / 9163): N% of maximum Life at each use of the Mana flask, at
# flasks.uses_per_second's rate for it (its generated charges, capped at the dips below full Mana: a Mana flask isn't
# drunk at full Mana, RESEARCH26 R26-29 (b), MEDIUM). Without it: 0.
MANA_FLASK_LIFE = re.compile(r"\brecover (\d+(?:\.\d+)?)% of maximum life when you use a mana flask\b", re.I)


def mana_flask_income(income: Income, stats: dict, texts: list[str], uses: float, how: str) -> None:
    """Life a second from MANA_FLASK_LIFE lines at the Mana flask's `uses` a second."""
    pct = sum(float(m.group(1)) for t in texts if (m := MANA_FLASK_LIFE.search(t)))
    if pct <= 0:
        return
    life = _num(stats.get("Life"))
    income.add("LifeOnEventRecovery", pct / 100 * life * uses,
               f"{pct:g}% of maximum Life a Mana flask use x {uses:.3f} uses/s ({how}; MEDIUM; without it: 0)")


# (MECHC74) MAIN_HIT_TAGS: which recovery the main skill's own hits make (Income.main_hit, published as
# build.recovery_main_hits for MECH-B's cost-cap scaling, MECHB78). Tagged (labelled, MEDIUM-LOW where a share is read):
# - event_income: an Ignite / Shock line's events (the main skill's hits x its chance): all of it; a Heavy Stun line's
#   stuns: the share the main skill's hits land (1 - models.stun_landed_by_others: the rest are other skills' Crushing
#   Blows and fill); a Warcry line's: the main skill's own Warcry uses' share of the build's (a Warcry main skill).
# (MECHC76, MECHB78's second ask via the manager 29 Nov ~19:08) tagged too, each from the build's own model, never a
# guessed share (CLAUDE.md), as the share of the events that MOVES with the main skill's pace (d ln events / d ln its
# Speed: what MECH-B's linear scaling needs, exact to first order; MEDIUM):
# - spent_income's Endurance / Power Charges consumed: the charge model rerun with the main skill's Speed (and its own
#   uses as a consumer) 1% higher (conditions.charge_flow_main: its on-hit / on-crit / per-use / Mana-spent gains move;
#   timed, boss-hit, block and side-skill gains don't; a consumer-bound flow moves with the main skill's share of uses);
# - Glory spent: models.glory_spent rerun with the main skill's Speed 1% higher (Assumptions.glory_main_share);
# - Combo: a Combo skill's rotation (usage.combo_rotation, cycle = A / (g B) + 1 / S): the spender's part (1 / S of the
#   cycle) when the main skill spends it, the builder's (A / (g B)) when it builds it, none when neither is the main;
# - Remnants: Life / Mana Remnants' timed part (on the main skill's hits / crits) at (1 / rate) / (every + 1 / rate);
#   their kill part and the other Remnant sources on the pickup lines (Infusion, Power Charge, Ward Remnants...) not;
# - kills / Culls: NOT tagged: the adds' kill / Cull rate is the boss preset's (models.kill_rate, bosses.kill_stats), a
#   fixed rate no pace of the main skill moves in the model.
# NOT tagged yet (counted as fixed, as before): on-hit and block lines, flasks and charms, corpses, Offerings, Revives.
MAIN_HIT_TAGS = ("Ignite / Shock lines: all; Heavy Stun lines: the main skill's landed share; Warcry lines: a Warcry "
                 "main skill's own share; charges / Glory / Combo spent and Life / Mana Remnants: the part that moves "
                 "with the main skill's pace (its model rerun or its formula); kills / Culls: none (the boss preset's "
                 "rate)")


def event_income(income: Income, stats: dict, texts: list[str], *, warcries: float = 0.0, warcry_how: str = "",
                 heavy_stuns: float = 0.0, heavy_how: str = "", hits: float = 0.0, warcry_main: float = 0.0,
                 heavy_main: float = 0.0, ignite_chance: float | None = None) -> None:
    """`warcry_main` / `heavy_main`: the share of the Warcries / Heavy Stuns the main skill makes itself (MAIN_HIT_TAGS);
    the Ignites and Shocks are its hits'. `ignite_chance` (FIX1, U324; conditions.main_ignite_chance): a hit's chance (0-1)
    with the Flammability that stands on the boss; None: the hit's own alone."""
    life, mana = _num(stats.get("Life")), _num(stats.get("Mana"))
    both, only = _sum(WARCRY_BOTH, texts), _sum(WARCRY_LIFE, texts)
    if warcries > 0:
        income.add("LifeOnEventRecovery", (both + only) / 100 * life * warcries,
                   f"{both + only:g}% of maximum Life a Warcry x {warcries:.3f} Warcries/s ({warcry_how})", warcry_main)
        income.add("ManaOnEventRecovery", both / 100 * mana * warcries,
                   f"{both:g}% of maximum Mana a Warcry x {warcries:.3f} Warcries/s", warcry_main)
    stun = _sum(HEAVY_STUN_UNIQUE, texts)
    if heavy_stuns > 0:
        income.add("LifeOnEventRecovery", stun / 100 * life * heavy_stuns,
                   f"{stun:g}% of maximum Life a Heavy Stun of the boss x {heavy_stuns:.3f}/s ({heavy_how})", heavy_main)
    ignites = hits * (min(_num(stats.get("IgniteChancePerHit")), 100) / 100 if ignite_chance is None else ignite_chance)
    if ignites > 0:
        pct, flat = _sum(IGNITE_PCT, texts), _sum(IGNITE_FLAT, texts)
        income.add("LifeOnEventRecovery", (pct / 100 * life + flat) * ignites,
                   f"{pct:g}% of maximum Life + {flat:g} Life an Ignite x {ignites:.2f} Ignites/s (the main skill's "
                   "hits x its Ignite chance)", 1.0)
    shocks = hits * min(_num(stats.get("ShockChancePerHit")), 100) / 100
    if shocks > 0:
        pct = _sum(SHOCK_PCT, texts)
        income.add("ManaOnEventRecovery", pct / 100 * mana * shocks,
                   f"{pct:g}% of maximum Mana a Shock x {shocks:.2f} Shocks/s (the main skill's hits x its Shock chance)",
                   1.0)


# Recovery on Culling (MECHC62; COV57's offence ranking row 44, example build 20's Killing Palm). Game wording
# (gem_stat_descriptions / skill_stat_descriptions, PoB's copies of game 26650308's): "Recover {0}% of maximum Life / Mana
# over four seconds on Culling an Enemy" (a skill's own stat: Killing Palm's quality, recover_%_maximum_mana_on_cull 0.2 a
# quality point, PoB act_int.lua 13831) and "... when Supported Skills Cull an Enemy" (SupportLifeOnCullPlayer /
# SupportManaOnCullPlayer, 12%); flat "active_skill_life_gained_on_cull" (Reap's level stat). Carriers (checked: every
# Stats id holding "on_cull" with life / mana / recover, over every table of game 26650308 and PoB's Data/Skills: the two
# supports' stat sets, Killing Palm's quality, Reap's per-level rows; life_gained_on_cull / mana_gained_on_cull only in
# ModType, on no Mod); PoB reads three of them nowhere, but recover_%_maximum_life_on_cull IS in PoB (MECHR42; checked:
# SkillStatMap 556 in vendor and the 1.0 overlay: LifeOnKill BASE PercentStat Life, on every kill; real PoB POE2T34658),
# so recovery.on_kill takes the main skill's copy out of PoB's LifeOnKill and it is read here only. A Cull is a kill, so against a lone boss
# only its adds' Culls count (bosses.kill_stats' AddCullsPerSecond, MECH-D's; the boss's own Cull ends the fight): 0 with
# no killable adds, and nothing where the build can't Cull. Each add is Culled once, so the Culls go to the one carrier
# that recovers most (a lower reading where two skills share the adds, MEDIUM-LOW); the "over four seconds" is a rate
# with the same total, counted per second as the whole amount a Cull (MEDIUM). (MECHC67, AUDIT39 A39-69 / A39-24) A
# Gemling Legionnaire's alternate gem quality (Advanced Thaumaturgy) reaches this reader: the bridge builds the
# levelStats / supportStats with altGemQuality() (784ff040); probe POE2T9623: Killing Palm 20/20's
# recover_%_maximum_life_on_cull none without the node, 12 with it.
CULL_STATS = {"recover_%_maximum_life_on_cull": ("Life", True), "recover_%_maximum_mana_on_cull": ("Mana", True),
              "active_skill_life_gained_on_cull": ("Life", False), "active_skill_mana_gained_on_cull": ("Mana", False)}


def cull_income(income: Income, stats: dict, carriers: dict[str, dict], culls: float, culls_how: str,
                can_cull: bool, why_cull: str) -> list[dict]:
    """(MECHC62, CULL_STATS' note) Life / Mana a second from the build's on-Cull stats at the adds' Culls; `carriers`
    {skill: {stat: value}} (its own level / quality stats and its supports' summed). Rows for the play guide."""
    rows = []
    for pool in ("Life", "Mana"):
        size = _num(stats.get(pool))
        best, who = 0.0, ""
        for skill, found in carriers.items():
            each = sum(_num(found.get(s)) * (size / 100 if pct else 1.0)
                       for s, (p, pct) in CULL_STATS.items() if p == pool)
            if each > best:
                best, who = each, skill
        if best <= 0:
            continue
        rate = culls if can_cull else 0.0
        if rate > 0:
            income.add(f"{pool}OnEventRecovery", best * rate,
                       f"{pool} on Culling {best:,.0f} ({who}) x {rate:.3f} add Culls/s ({culls_how})")
        rows.append({"label": f"{pool} recovered on Culling ({who})*",
                     "value": f"{best * rate:,.1f} {pool} a second",
                     "basis": (f"{best:,.0f} {pool} a Cull x " + (f"{rate:.3g} Culls/s ({culls_how}; {why_cull})"
                                                                   if can_cull else f"0 Culls: {why_cull}")
                               + "; a lone boss's own Cull ends the fight, so only its adds count; the four-second "
                                 "recovery counted whole; each add Culled once, by the skill that recovers most"),
                     "confidence": "MEDIUM (the adds' Cull rate: the boss preset's, LOW-MEDIUM)",
                     "play": (f"Cull the boss's adds with {who} for its {pool}" if rate > 0
                              else "")})
    return rows


def spent_income(income: Income, stats: dict, texts: list[str], *, endurance: tuple[float, str] = (0.0, ""),
                 power: tuple[float, str] = (0.0, ""), glory: tuple[float, str] = (0.0, ""),
                 combo: tuple[float, str] = (0.0, ""), corpses: tuple[float, str] = (0.0, ""),
                 offerings: tuple[float, str] = (0.0, ""), revived: tuple[float, str] = (0.0, ""),
                 rage: tuple[float, str] = (0.0, ""), diadem: tuple[float, str] = (0.0, ""),
                 main: dict[str, float] | None = None, rally: list[tuple[float, float, str]] | None = None) -> None:
    """Recovery on spending and consuming (MECHC13): each (events a second, how) from the build's own rates; Endurance /
    Power: charges consumed a second; Glory: Glory spent a second; Combo: uses of a Combo skill that expend 10 or more a
    second; corpses: corpses consumed a second; Offerings: Offerings created a second; revived: your minions Revived a
    second (MECHC18, into LifeOnEventRecovery). No rate, nothing: said in `parts`. `main` (MECHC76, MAIN_HIT_TAGS):
    {"endurance" / "power" / "glory" / "combo": the share of those events that moves with the main skill's pace}."""
    life, mana = _num(stats.get("Life")), _num(stats.get("Mana"))
    rows = (("Life", ENDURANCE_SPENT, endurance, "an Endurance Charge consumed", None, "endurance"),
            ("Mana", POWER_SPENT, power, "a Power Charge consumed", None, "power"),
            ("Life", GLORY_SPENT, glory, "a Glory spent", None, "glory"),
            ("Life", COMBO_SPENT, combo, "a use expending 10+ Combo", "Life", "combo"),
            ("Mana", COMBO_SPENT, combo, "a use expending 10+ Combo", "Mana", "combo"),
            ("Life", CORPSE_LIFE, corpses, "a corpse consumed", None, ""),
            ("Mana", CORPSE_MANA, corpses, "a corpse consumed (over 2 s)", None, ""),
            ("Life", OFFERING_LIFE, offerings, "an Offering created", None, ""),
            ("Life", MINION_REVIVED, revived, "a Minion Revived", None, ""),
            ("Life", RAGE_SHIFT, rage, "Rage consumed shifting to Human form", None, ""))
    main = main or {}
    for pool, pattern, (rate, how), event, which, key in rows:
        pct = _sum(pattern, texts, which) if which else sum(float(m.group(1)) for t in texts for m in pattern.finditer(t))
        if pct <= 0:
            continue
        if rate <= 0:
            income.parts.append(f"{pct:g}% of maximum {pool} per {event}: 0, {how or 'the build makes none'}")
            continue
        amount = pct / 100 * (life if pool == "Life" else mana) * rate
        share = min(1.0, max(0.0, _num(main.get(key)))) if key else 0.0
        income.add(f"{pool}On{'Event' if pattern is MINION_REVIVED else 'Consume'}Recovery", amount,
                   f"{pct:g}% of maximum {pool} per {event} x {rate:.3f}/s ({how})"
                   + (f"; {share:.0%} of it moves with the main skill's pace" if share > 0 else ""), share)
        if pattern is CORPSE_MANA:
            income.mana_regen += amount
    for pct, rate, how in rally or ():  # (MECHR12: RALLY_LIFE_STAT's note; (%, charges a second, how) a supported skill)
        if pct <= 0:
            continue
        if rate <= 0:
            income.parts.append(f"Rally: {pct:g}% of maximum Life per Endurance Charge consumed: 0, {how}")
            continue
        share = min(1.0, max(0.0, _num(main.get("endurance"))))
        income.add("LifeOnConsumeRecovery", pct / 100 * life * rate,
                   f"Rally: {pct:g}% of maximum Life per Endurance Charge consumed x {rate:.3f}/s ({how})"
                   + (f"; {share:.0%} of it moves with the main skill's pace" if share > 0 else ""), share)
    for t in texts:  # (MECHC53: DIADEM's note; `diadem`: the corpses it consumes a second, at most one every N s)
        m = DIADEM.search(t)
        if not m:
            continue
        pct, (rate, how) = float(m.group(2)), diadem
        if rate <= 0:
            income.parts.append(f"The Devouring Diadem's {pct:g}% of maximum Life a corpse: 0, {how or 'no corpse to consume'}")
            continue
        income.add("LifeOnConsumeRecovery", pct / 100 * life * rate,
                   f"The Devouring Diadem: {pct:g}% of maximum Life a corpse x {rate:.3f} corpses/s ({how})")


def companion_recoups(skills: list[dict]) -> list[tuple[float, float, str]]:
    """(MECHC63: COMPANION_REDIRECT_STAT's note) [(redirect %, recoup %, the skill)] for each enabled skill whose supports
    carry the recoup (the bridge's activeSkills rows with supportStats)."""
    out, seen = [], set()
    for row in skills:
        support = row.get("supportStats") or {}
        pct = _num(support.get(LOYALTY_RECOUP_STAT))
        name = row.get("name") or "a companion"
        if row.get("disabled") or pct <= 0 or (name, row.get("group")) in seen:
            continue
        seen.add((name, row.get("group")))
        out.append((_num(support.get(COMPANION_REDIRECT_STAT)), pct, name))
    return out


def hit_income(income: Income, stats: dict, texts: list[str], *, landed: float = 0.0, life_per_hit: float = 0.0,
               blocked: float = 0.0, casts: float = 0.0, cast_how: str = "", stunned: float = 0.0,
               stunned_how: str = "", refill: float = 0.0, refill_how: str = "", prevented: float = 0.0,
               prevented_how: str = "", power: float = 0.0, power_how: str = "", taken: float = 0.0,
               flask_recoup: list[tuple[float, float, str]] | None = None, blocked_hit: float = 0.0,
               chaos_recoup: list[tuple[float, float, str]] | None = None, chaos_prevented: float = 0.0,
               chaos_how: str = "", companion_recoup: list[tuple[float, float, str]] | None = None,
               lifesprigs: int = 0, overrides: list[dict] | None = None, totem_taken: float = 0.0,
               totem_how: str = "", recoup_mods: dict[str, float] | None = None, fire_prevented: float = 0.0,
               fire_how: str = "") -> None:
    """Life on the boss's hits, your Blocks and your casts (MECHC14, A27-32), each at the build's own rate: `landed` boss
    hits a second and the Life each takes (`life_per_hit`), `blocked` boss hits a second, `casts` Spells cast a second.
    "Recover N% of Missing Life before being Hit" (MECHC16, AUDIT28 A28-1: before, the last hit's Life alone, an OVERCOUNT
    whenever something refills Life between hits): the Life missing before a hit is the last hit's less what the build
    refills in the time between landed hits (`refill` Life a second, net of its Life costs: regeneration, leech, flasks,
    recoup and recovery.py's other sources), at least 0 (Life full before each hit: nothing). LOW, a lower bound: Life
    still missing from earlier hits isn't carried over (in a fight the build loses, missing Life grows until the line
    returns the deficit each hit)."""
    life = _num(stats.get("Life"))
    before = income.rates["LifeOnEventRecovery"]

    def rm(pool: str) -> float:  # (MECHD23: RECOUP_RATE's note) PoB's {pool}RecoveryRateMod on every Recoup
        return _num((recoup_mods or {}).get(pool)) or 1.0
    no_regen = any(NO_LIFE_REGEN.search(t) for t in texts)

    def regen_add(amount: float, how: str) -> None:  # (POBAFIX3, rank 955: NO_LIFE_REGEN's note)
        if no_regen:
            income.parts.append(f"{how}: 0, it is Life Regeneration and the build has no Life Regeneration (RESEARCH105 "
                                f"R105-8, MEDIUM-LOW); the other reading (a one-off heal): +{amount:,.1f} Life/s")
        else:
            income.add("LifeOnEventRecovery", amount, how)
    pct = _sum(ARMOUR_ON_BLOCK, texts)
    if pct > 0:
        armour = _num(stats.get("Armour"))
        if blocked > 0 and armour > 0:
            regen_add(pct / 100 * armour * blocked,
                      f"{pct:g}% of Armour {armour:,.0f} as Life a Block x {blocked:.3f} boss hits Blocked/s")
        else:
            income.parts.append(f"{pct:g}% of Armour as Life when you Block: 0, the build Blocks none of the boss's hits")
    flat, leech = _sum(CAST_REGEN, texts), _sum(CAST_LEECH, texts)
    sprig_regen, sprig_how = lifesprig_10(lifesprigs, casts)  # (MECHC103, R10: LIFESPRIG_10's note)
    if sprig_how:
        leech = max(leech - LIFESPRIG_LEECH_05 * lifesprigs, 0.0)
        if sprig_regen > 0:
            regen_add(sprig_regen, sprig_how)
        else:
            income.parts.append(sprig_how)
    if flat > 0 or leech > 0:
        if casts > 0:
            if flat > 0 and no_regen:  # (the regenerated part off, the Leech kept: NO_LIFE_REGEN's note)
                regen_add(flat * casts, f"{flat:g} Life regenerated a Spell cast x {casts:.2f} casts/s")
                flat = 0.0
            if flat > 0 or leech > 0:
                income.add("LifeOnEventRecovery", (flat + leech / 100 * life) * casts,
                           f"{flat:g} Life + {leech:g}% of maximum Life (leeched: its rate cap not applied) a Spell cast x "
                           f"{casts:.2f} casts/s ({cast_how})")
        else:
            income.parts.append(f"Life when you Cast a Spell: 0, {cast_how or 'the build casts no Spell'}")
    pct = _sum(STUNNED_LIFE, texts)
    if pct > 0:
        if stunned > 0:
            regen_add(pct / 100 * life * stunned,
                      f"{pct:g}% of maximum Life when Stunned x {stunned:.3f} Stuns/s ({stunned_how})")
        else:
            income.parts.append(f"{pct:g}% of maximum Life when Stunned: 0, {stunned_how or 'the boss never Stuns you'}")
    pct = _sum(STUNNED_ES, texts)
    if pct > 0:  # (MECHC17: the Energy Shield form, at the same Stuns)
        shield = _num(stats.get("EnergyShield"))
        if stunned > 0 and shield > 0:
            income.add("EnergyShieldOnEventRecovery", pct / 100 * shield * stunned,
                       f"{pct:g}% of maximum Energy Shield {shield:,.0f} when Stunned x {stunned:.3f} Stuns/s ({stunned_how})")
        else:
            income.parts.append(f"{pct:g}% of maximum Energy Shield when Stunned: 0, "
                                + ("the build has no Energy Shield" if shield <= 0 else
                                   stunned_how or "the boss never Stuns you"))
    for pool, pattern, field_name in (("Life", PREVENTED_LIFE, "LifePreventedRecoup"),
                                      ("Energy Shield", PREVENTED_ES, "EnergyShieldPreventedRecoup")):
        pct = sum(float(m.group(1)) for t in texts if (m := pattern.search(t.strip())))
        if pattern is PREVENTED_LIFE:  # (MECHC25) Twice Bled's Tribute form, when the build has the Tribute
            tribute = _num(stats.get("Tribute"))
            # (COV77) the line also as an expected-mode Historic override at its share (models.weighted_texts)
            from builder.search.models import weighted_texts

            for t, weight in weighted_texts(texts, overrides):
                if (m := PREVENTED_LIFE_TRIBUTE.search(t.strip())) is None or weight <= 0:
                    continue
                if tribute >= float(m.group(2)):
                    pct += weight * float(m.group(1))
                else:
                    income.parts.append(f"{m.group(1)}% of Physical damage prevented Recouped as Life: 0, the build has "
                                        f"{tribute:g} Tribute, under the line's {m.group(2)}")
        if pct <= 0:
            continue
        per = f" per enemy Power x {power:g} ({power_how or 'the boss'})" if pattern is PREVENTED_ES else ""
        share = pct * (power if pattern is PREVENTED_ES else 1.0) / 100
        if prevented > 0 and share > 0:
            income.add(field_name, share * prevented * rm(pool),
                       f"{pct:g}% of Physical damage prevented{per} Recouped as {pool} x {prevented:,.1f} prevented/s "
                       f"({prevented_how}) x {rm(pool):.2f} {pool} Recovery rate")
        else:
            income.parts.append(f"{pct:g}% of Physical damage prevented Recouped as {pool}: 0, "
                                + (prevented_how or "no Physical damage prevented from the boss's hits"))
    pct = sum(float(m.group(1)) for t in texts if (m := FIRE_PREVENTED_LIFE.match(t.strip())))
    if pct > 0:  # (PARSE1: FIRE_PREVENTED_LIFE's note)
        if fire_prevented > 0:
            income.add("LifePreventedRecoup", pct / 100 * fire_prevented * rm("Life"),
                       f"{pct:g}% of Fire damage prevented Recouped as Life x {fire_prevented:,.1f} Fire prevented/s "
                       f"({fire_how}) x {rm('Life'):.2f} Life Recovery rate")
        else:
            income.parts.append(f"{pct:g}% of Fire damage prevented Recouped as Life: 0, "
                                + (fire_how or "no Fire damage prevented from the boss's hits"))
    pct = sum(float(m.group(1) or 100) for t in texts if (m := BLOCK_RECOUP_MANA.match(t.strip())))
    if pct > 0:  # (MECHC49: BLOCK_RECOUP_MANA's note; `blocked_hit` the damage of one blocked hit)
        if blocked > 0 and blocked_hit > 0:
            income.add("ManaOnEventRecovery", pct / 100 * blocked_hit * blocked * rm("Mana"),
                       f"{pct:g}% of damage Blocked Recouped as Mana x {blocked_hit:,.0f} a blocked hit (after your "
                       f"mitigation: the lower reading) x {blocked:.3f} boss hits Blocked/s x {rm('Mana'):.2f} Mana "
                       "Recovery rate")
        else:
            income.parts.append(f"{pct:g}% of damage Blocked Recouped as Mana: 0, the build Blocks none of the boss's hits")
    for pct, up, what in chaos_recoup or []:  # (MECHC49: CHAOS_PREVENTED's note)
        amount = pct / 100 * chaos_prevented * up
        if amount > 0:
            how = (f"{pct:g}% of Chaos damage prevented Recouped during {what}'s effect x {chaos_prevented:,.1f} Chaos "
                   f"prevented/s ({chaos_how}) x the charm up {up:.0%} of the fight")
            income.add("LifePreventedRecoup", amount * rm("Life"), how + f" x {rm('Life'):.2f} Life Recovery rate (as Life)")
            income.add("ManaOnEventRecovery", amount * rm("Mana"), how + f" x {rm('Mana'):.2f} Mana Recovery rate (as Mana)")
        else:
            income.parts.append(f"{pct:g}% of Chaos damage prevented Recouped as Life and Mana during {what}'s effect: 0, "
                                + ("the charm is never up" if up <= 0 else chaos_how or "no Chaos prevented"))
    for pct, up, what in flask_recoup or []:  # (MECHC48: FLASK_RECOUP's note)
        if taken > 0 and up > 0:
            income.add("LifeOnEventRecovery", pct / 100 * taken * up * rm("Life"),
                       f"{pct:g}% of Damage taken Recouped as Life during {what}'s effect x {taken:,.1f} damage taken/s "
                       f"from the boss's landed hits x the flask up {up:.0%} of the fight x {rm('Life'):.2f} Life "
                       "Recovery rate")
        else:
            income.parts.append(f"{pct:g}% of Damage taken during {what}'s effect Recouped as Life: 0, "
                                + ("no boss hit lands" if taken <= 0 else "the flask is never up"))
    for redirect, pct, what in companion_recoup or []:  # (MECHC63: COMPANION_REDIRECT_STAT's note)
        if taken > 0 and redirect > 0:
            income.add("LifeOnEventRecovery", pct / 100 * redirect / 100 * taken * rm("Life"),
                       f"{pct:g}% Recouped of the {redirect:g}% of hit damage {what}'s companion takes for you x "
                       f"{taken:,.1f} damage taken/s from the boss's landed hits (the companion there all fight, MEDIUM) "
                       f"x {rm('Life'):.2f} Life Recovery rate")
        else:
            income.parts.append(f"{what}: {pct:g}% of the damage its companion takes for you Recouped as Life: 0, "
                                + ("no boss hit lands" if taken <= 0 else "it takes none"))
    pct = _sum(TOTEM_RECOUP, texts)  # (MECHD23: TOTEM_RECOUP's note)
    if pct > 0:
        if totem_taken > 0:
            income.add("LifeOnEventRecovery", pct / 100 * totem_taken * rm("Life"),
                       f"{pct:g}% of damage taken by your Totems Recouped as Life x {totem_taken:,.1f} damage your "
                       f"totems take a second from the boss's hits ({totem_how}) x {rm('Life'):.2f} Life Recovery rate")
        else:
            income.parts.append(f"{pct:g}% of damage taken by your Totems Recouped as Life: 0, "
                                + (totem_how or "no totem the boss hits"))
    from builder import rules10
    if (gain := _sum(FRAGILE_REGROWTH, texts)) > 0 and rules10.on():  # (U448: FRAGILE_REGROWTH's note)
        most = max((float(m.group(1)) for t in texts if (m := FRAGILE_REGROWTH_MAX.match(t.strip()))), default=FRAGILE_MOST)
        share, beside, lost = fragile_recovery(gain, most, landed)
        if share > 0:
            for pool in ("Life", "Mana"):
                whole = _num(stats.get(pool)) * rm(pool)
                income.add(f"{pool}OnEventRecovery", share * whole,
                           f"Fragile Regrowth: {lost:.1f} stacks lost a landed boss hit ({landed:.2f}/s) x {FRAGILE_PCT:g}% of maximum {pool} "
                           f"over {FRAGILE_SECONDS:g} s, one recovery at a time (UNVERIFIED; side by side {beside * whole:,.1f}/s; hits you "
                           f"deal to yourself not counted) x {rm(pool):.2f} {pool} Recovery rate")
        else:
            income.parts.append("Fragile Regrowth: 0, no boss hit lands, so no stack is lost")
    pct = _sum(MISSING_BEFORE_HIT, texts)
    if pct > 0:
        if landed > 0 and life_per_hit > 0:
            hit = min(life_per_hit, life)
            # (the cast, Block and Stun lines above refill Life between hits too)
            own = income.rates["LifeOnEventRecovery"] - before
            refill = max(refill, 0.0) + own
            between = refill / landed
            missing = max(hit - between, 0.0)
            what = ", ".join(x for x in (refill_how, f"the cast / Block / Stun lines {own:,.1f}" if own > 0 else "") if x)
            how = (f"{pct:g}% of Missing Life before a hit x {missing:,.0f} Life missing (the last hit's {hit:,.0f} less "
                   f"{between:,.0f} refilled in the {1 / landed:.2f} s between landed hits at {refill:,.1f} Life/s: "
                   f"{what or 'nothing'}; LOW: a lower bound) x {landed:.3f} boss hits landing/s")
            if missing > 0:
                income.add("LifeOnEventRecovery", pct / 100 * missing * landed, how)
            else:
                income.parts.append(f"{how}: 0, Life is full again before each hit")
        else:
            income.parts.append(f"{pct:g}% of Missing Life before being Hit: 0, no boss hit reaches Life")


def restrict(income: Income, texts: list[str]) -> None:
    """Vaal Pact's "Cannot Recover Life other than from Leech", "Mana Recovery other than Regeneration cannot Recover Mana"."""
    for pool, pattern in (("Life", NO_LIFE), ("Mana", NO_MANA)):
        if any(pattern.search(t) for t in texts) and income.pool(pool) > 0:
            for name in FIELDS[pool]:
                income.rates[name] = 0.0
            kept = income.mana_regen if pool == "Mana" else 0.0
            if income.extra_kept.get(pool, 0.0) > 0:  # (MECHC94: extra_income's sources the line allows)
                income.rates[f"{pool}ExtraIncome"] = income.extra_kept[pool]
                income.parts.append(f"kept under that line: {income.extra_kept[pool]:,.1f} {pool}/s of the extra sources "
                                    f"({'Regeneration' if pool == 'Mana' else 'Leech'}, which it allows)")
            if kept > 0:  # (MECHC16, AUDIT28 A28-4: the corpse line regenerates, and Indigon allows Regeneration)
                income.rates["ManaOnConsumeRecovery"] = kept
            income.parts.append(f"none of the {pool} above counts: the build has '{pattern.pattern}'"
                                + (f", except the {kept:,.1f} Mana/s regenerated when you Consume a corpse (it is "
                                   "Regeneration, which the line allows; UNVERIFIED in game, LOW)" if kept > 0 else ""))


def unread(texts: list[str]) -> list[str]:
    return [name for name, pattern in EVENT_UNREAD.items() if any(pattern.search(t.strip()) for t in texts)]


def note(income: Income) -> list[dict]:
    """The assumption note: what each source adds, or nothing when the build has none."""
    life, mana, shield = income.pool("Life"), income.pool("Mana"), income.pool("EnergyShield")
    missing = (f" Not counted (no rate reads them yet, so an undercount): {', '.join(income.unread)}."
               if income.unread else "")
    starts = any("Energy Shield Recharge starts" in p for p in income.parts)
    # (MECHC80) a flask's "when used" removal, charged or not (flasks.NEVER_USED_WHY's row), is shown even with no income
    flasked = any(p.startswith(("lost to flasks", "not lost to flasks")) for p in income.parts)
    # (MECHC83) a loss the floors net off (NEGATIVE_FIELDS: Event Horizon's, Eldritch Empowerment's sacrifice, ...) is
    # shown even with no income: before, a build with losses and no event income had no note naming them
    lost = any(income.rates[f] < 0 for f in NEGATIVE_FIELDS)
    if life <= 0 and mana <= 0 and shield <= 0 and not starts and not flasked and not lost and not income.unread:
        return []
    sources = "; ".join(income.parts) or "none of these sources gives anything in this fight"
    return [{
        "label": "Life and Mana from kills, Remnants, charms and other events*",
        "value": f"{life:,.1f} Life/s, {mana:,.1f} Mana/s" + (f", {shield:,.1f} Energy Shield/s" if shield > 0 else ""),
        "basis": f"{sources}. Rates from the build's own hits, kills (the boss preset's adds), charms and Warcries; "
                 f"amounts as written (recovery-rate modifiers not applied).{missing} Fields for the sustain and recovery "
                 f"floors: {', '.join(f for f in ALL_FIELDS if income.rates[f] > 0) or 'none above 0'}",
        "play": ("Walk onto each Remnant as it appears (it lasts 8 s); " if any("Remnant" in p for p in income.parts)
                 else "") + ("hold the use that starts Energy Shield Recharge until a boss hit has reset it, then use it "
                             "(with it: recharge from that moment; without it: only after the full delay); " if starts
                             else "") + "the recovery above comes with the play it names (without it: regeneration, leech and "
                           "flasks only)",
        "confidence": "MEDIUM-LOW"}]


def _num(value: object) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


# Monster Leech resistance by monster level (MECHC26; PATCH_CHECK H2-1): DefaultMonsterStats.LeechResistance, levels
# 1-100, permyriad (game files, Steam build 26476662, exported by MECHC26 with tools/datamine/export.mjs; the column
# RareUniqueLeechResistance is the same at every level). KeywordPopups LifeLeech / ManaLeech / EnergyShieldLeech:
# "Monsters have Leech Resistance that increases with monster level, reducing how much you recover from Leech from Hits
# against them"; stats base_resist_life_leech_permyriad / _mana_ / _energy_shield_. The shape matches 0.5.0's note
# (grep_notes "Leech Resist", its only hit): "Monster Leech resistance now starts at a later level, and values are
# lower at every level. All monster rarities now have the same amount of Leech resistance" (0 up to level 30 here; one
# column for every rarity). Second source: poe2db's Monster page shows the same table's Life / Damage by level (32,956 /
# 353.67 at 82) but no Leech column, so the Leech figures have the game files alone (MEDIUM; an in-game check is the
# user's: leech on a level-82+ boss against a low-level monster). PoB has no enemy Leech term (CalcOffence getBaseLeech).
MONSTER_LEECH_RESISTANCE = (
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    248, 638, 987, 1416, 1835, 2246, 2634, 3013, 3384, 3742,
    4077, 4405, 4717, 5022, 5307, 5453, 5601, 5749, 5892, 6038,
    6178, 6314, 6453, 6586, 6718, 6848, 6973, 7097, 7218, 7336,
    7453, 7565, 7674, 7781, 7884, 8003, 8119, 8227, 8332, 8432,
    8528, 8619, 8706, 8789, 8867, 8942, 9013, 9080, 9144, 9204,
    9262, 9316, 9367, 9415, 9460, 9502, 9542, 9579, 9613, 9645,
    9675, 9703, 9729, 9752, 9775, 9795, 9814, 9831, 9847, 9861,
)
MAX_ENEMY_LEVEL = 85  # (PoB's data.misc.MaxEnemyLevel, Modules/Data.lua: its enemy level is min(this, character level))
LEECH_POOLS = ("Life", "Mana", "EnergyShield")
LEECH_HIT_FIELDS = ("CritChance", "CritMultiplier", "AverageHit", "MainHand.AverageHit")  # (MECHC84: R78-5's hit sizes)
LEECH_FIELDS = tuple(f for pool in LEECH_POOLS for f in (
    f"{pool}LeechRate", f"{pool}LeechInstantRate", f"{pool}LeechInstances", f"{pool}LeechInstanceRate",
    f"Max{pool}LeechRate", f"{pool}RecoveryRateMod", f"{pool}LeechDuration", pool,
    f"Max{pool}LeechInstance")) + LEECH_HIT_FIELDS + (  # (MECHC69: + duration, pool; MECHC84: + PoB's per-hit cap, hits)
    "LedgerLifeLeechRateRaw", "LedgerLifeLeechWindow")  # (ITEMS16, AUDIT94 A67-303: Feasting Blade's window, _window)
# Feasting Blade's Blood Harvest window (ITEMS16, AUDIT94 A67-303; r10_models10.FEASTING_BLADE's note): with the search's
# LedgerLifeLeechWindow flag the bridge (setLeechWindow) scales PoB's LifeLeechRate alone to LedgerLifeLeechWindow x
# itself, after the calculation, keeping the rate before it as LedgerLifeLeechRateRaw. PoB's instance fields aren't scaled,
# so the stacked-sum check and the one-instance / R78 readings run on the raw rate, and what they keep is then scaled by
# the share (the window's cut taken as the raw rate's: the same hits, MEDIUM).


def _window(stats: dict, pool: str) -> tuple[float, float]:
    """(PoB's {pool} Leech rate before Feasting Blade's window, the window share, 1 where none)."""
    rate, share = _num(stats.get(f"{pool}LeechRate")), _num(stats.get("LedgerLifeLeechWindow"))
    if pool != "Life" or share <= 0 or stats.get("LedgerLifeLeechRateRaw") is None:
        return rate, 1.0
    return _num(stats.get("LedgerLifeLeechRateRaw")), share
# One Leech instance at a time per resource (MECHC69; POBR1's pobr finding via the manager 27 Nov 03:10, a likely
# OVERCOUNT in PoB and in us; checked HIGH: KeywordPopups Leech (26650308) "Only one instance of Leech for each resource
# can provide recovery at a time", LifeLeech / ManaLeech / EnergyShieldLeech "You can only recover from a single
# instance of <pool> Leech at a time"; patch 0.5.0 "Only a single Leech instance per resource (Life, Mana, or Energy
# Shield) can apply at a time. When multiple Leech instances are active, only the one with the highest recovery rate
# will recover you until it expires, after which the next-highest recovery rate instance will apply" (grep_notes
# --history "Leech": no later change)). The game's instance: a hit's Leech amount A "over a period of one second"
# (KeywordPopups LifeLeech), so at A x s a second for 1 / s s, s the Leech speed (PoB's {pool}LeechRate mod). PoB
# (CalcOffence 3341-3346, 4908-4916) keeps PoE1's model: every hit's instance stacks, each at the base 2% of the pool a
# second x s for PoB's duration A / (2% pool), so its rate is A x h x s (h hits a second), held to Max{pool}LeechRate:
# the instances stacked (and the speed counted on the amount too). One at a time, with the hits' instances alike and
# each waiting one expiring on its own timer (MEDIUM: "until it expires" reads so; the strongest-first order not read:
# the average hit's instance, a lower reading where crits leech more): A x s while a new instance comes before the last
# expires (h >= s), else every instance whole, A x h. So the stacking rate becomes PoB's uncapped sum / max(h, s), with
# A = PoB's duration x 2% of the pool and h = PoB's instances / its duration (the main skill's, as PoB reads them); the
# instant part and the cap as before. Rows: PoB's stacking (without) / one at a time (with), in the boss's Leech note.
# Where PoB's rate isn't that sum (Immortal Ambition, "Unaffected by non-instant Life Leech") or its duration / pool
# isn't read: unchanged, said. POE2_ONE_LEECH=0 is the old reading.
ONE_LEECH = os.environ.get("POE2_ONE_LEECH", "1") != "0"
LEECH_RATE_BASE = 0.02  # (PoB's data.misc.LeechRateBase, Modules/Data.lua 268: its instance rate's base, 2% of the pool)
# PoE2's Leech limits, not PoE1's (MECHC84; RESEARCH78 R78-5, research/leech-max-rate-r78.md, HIGH; the manager's held
# note of 1 Dec 09:56). PoB keeps two PoE1 caps: each hit's Leech held to 10% of the pool (MaxLifeLeechInstance BASE 10,
# CalcSetup 57-59; CalcOffence 4466, per crit / non-crit pass) and the stacked rate to 20% of Life / Mana, 10% of Energy
# Shield a second (MaxLifeLeechRate, CalcSetup 52-58). PoE2 has neither (checked: every Stats id holding "leech" with
# max / maximum / instance / cap / limit / per_leech, game 26650308: none (only life_leech_can_overcap_life and
# life_leech_recovery_applies_separately); KeywordPopups Leech / LifeLeech / ManaLeech / EnergyShieldLeech name only the
# one-instance rule and "Hits that deal more than 40,000 total damage are treated as though they only dealt 40,000
# damage"; second source patch 0.5.0: the 40,000 limit "... but increasing your leech percentage will always increase the
# amount of the resource you are gaining", which a per-hit amount cap would break; grep_notes: no line adds a cap). PoB's
# 10%-a-hit cap binds on nearly every leeching build (MECHC84's screen POE2T0852: an instance duration of exactly 5.00 s
# = 10% / 2% on 3b5206c76c, 7cb6f507a2, 8f609344d2, 5f610bf772, f16fdd26f3, 341f0687f9 ...: an UNDERCOUNT of Leech
# before the boss's resistance). So:
# - the per-hit cap is lifted in PoB (an installed BASE LEECH_LIFT % on Max<pool>LeechInstance: leech_lift_mods), so its
#   instance duration gives each hit's real average amount A; the stacked rate's cap isn't applied;
# - each hit's amount is cut to 40,000 damage (LEECH_HIT_CAP): the non-crit and crit hits from PoB's AverageHit,
#   CritChance and CritMultiplier (H_n = AverageHit / (1 + c (M - 1)), H_c = M H_n; the leech a hit's damage: its share
#   of A; the damage roll's spread inside a pass not read);
# - THE STRONGEST INSTANCE FIRST (0.5.0: "only the one with the highest recovery rate will recover you until it
#   expires"): with hits h a second faster than instances end (speed s: h >= s), n = h / s instances are alive, and the
#   one recovering is a crit's whenever any of them crit: s (A_c (1 - (1 - c)^n) + A_n (1 - c)^n) (the headline; each
#   waiting instance on its own timer, MEDIUM, as ONE_LEECH's note); slower hits: each whole, A h. Rows: the average
#   instance (MECHC69's reading, no caps) and PoB's own (every hit's instance stacked under PoE1's two caps).
# Until the lift is installed (a build's first round), PoB's capped amount is read, said. The instant part takes the
# 40,000 cut too. The order (RESEARCH81 R81-2, MEDIUM-HIGH): the cap acts on the hit's DAMAGE after the boss's mitigation
# (PoB's AverageHit against the configured boss, MEDIUM), the boss's Leech resistance on the RECOVERY (its level from
# PoB's enemy level, 82 on the pinnacle presets: 93.16%). life_leech_recovery_applies_separately has no carrier
# (R81-1, HIGH), so no exception to the one-instance rule but instant Leech. Where PoB's rate isn't its stacked sum
# (Immortal Ambition, unaffected by non-instant Leech) the cap isn't lifted: that reading stays PoB's. POE2_R78_LEECH=0 is MECHC69 / 83's reading (PoB's caps kept, the average instance).
R78_LEECH = os.environ.get("POE2_R78_LEECH", "1") != "0"
LEECH_HIT_CAP = 40000.0  # (KeywordPopups LifeLeech, 26650308; patch 0.5.0)
LEECH_INSTANCE_BASE = {"Life": 10.0, "Mana": 10.0, "EnergyShield": 10.0}  # (PoB's CalcSetup 57-59, % of the pool a hit)
LEECH_LIFT = 1.0e6  # (% of the pool: PoB's per-hit cap out of reach)
LEECH_LIFT_TAG = "R78Leech"


def leech_lift_mods(stats: dict) -> list[dict]:
    """PoB modifiers that lift its PoE1 per-hit Leech cap on each pool the build leeches (R78_LEECH's note)."""
    if not R78_LEECH:
        return []
    return [{"kind": "Raw", "name": f"Max{pool}LeechInstance", "type": "BASE", "value": LEECH_LIFT, "tag": LEECH_LIFT_TAG}
            for pool in LEECH_POOLS if (_num(stats.get(f"{pool}LeechRate")) > 0
                                        or _num(stats.get(f"{pool}LeechInstances")) > 0) and _leech_summed(stats, pool)]


def _leech_summed(stats: dict, pool: str) -> bool:
    """Whether PoB's {pool} Leech rate is its stacked sum under its rate cap (leech_rows' check; lifting the per-hit cap
    elsewhere would only raise a rate we can't take apart)."""
    cap, rate = _num(stats.get(f"Max{pool}LeechRate")), _window(stats, pool)[0]  # (A67-303: the raw rate)
    mod = _num(stats.get(f"{pool}RecoveryRateMod")) or 1.0
    summed = _num(stats.get(f"{pool}LeechInstances")) * _num(stats.get(f"{pool}LeechInstanceRate"))
    return cap > 0 and abs(_num(stats.get(f"{pool}LeechInstantRate")) + min(summed, cap) * mod - rate) <= 1e-6 * max(rate, 1.0)


def leech_hits(stats: dict, pool: str, faster: float = 1.0, amount: float = 1.0) -> dict | None:
    """PoE2's one-instance {pool} Leech a second before the boss's resistance and recovery-rate modifiers (R78_LEECH's
    note): {"strongest" (the headline), "average" (the average instance), "pob_sum" (PoB's stacked sum under its
    10%-a-hit cap, before its rate cap),
    "cut" (the 40,000 cut's share of the average amount), "how"}; None where PoB's instances, duration or pool aren't
    read. `faster` / `amount`: leech_line_fix's multipliers on PoB's speed and amount."""
    instances, rate = _num(stats.get(f"{pool}LeechInstances")), _num(stats.get(f"{pool}LeechInstanceRate"))
    duration, size = _num(stats.get(f"{pool}LeechDuration")), _num(stats.get(pool))
    if instances <= 0 or rate <= 0 or duration <= 0 or size <= 0:
        return None
    s_pob = rate / (size * LEECH_RATE_BASE)
    speed, hits = s_pob * faster, instances / duration
    each = duration * size * LEECH_RATE_BASE  # (PoB's average instance amount a hit, non-instant)
    cap = _num(stats.get(f"Max{pool}LeechInstance"))
    lifted = cap >= size * LEECH_LIFT / 200
    crit = min(max(_num(stats.get("CritChance")) / 100, 0.0), 1.0)
    multi = max(_num(stats.get("CritMultiplier")), 1.0) if crit > 0 else 1.0
    hit = _num(stats.get("AverageHit")) or _num(stats.get("MainHand.AverageHit"))
    parts = []
    if hit > 0:
        plain = hit / (1 + crit * (multi - 1))
        sizes = (plain, plain * multi)
        raw = (each * plain / hit, each * plain * multi / hit)
    else:
        sizes, raw = (0.0, 0.0), (each, each)
        parts.append("hit sizes not read: the 40,000 cut and the crits' instances not applied")
    if lifted:
        a_n, a_c = (a * (min(1.0, LEECH_HIT_CAP / h) if h > 0 else 1.0) for a, h in zip(raw, sizes))
    else:
        a_n, a_c = raw
        parts.append(f"PoB's {LEECH_INSTANCE_BASE[pool]:g}%-a-hit cap still on this round (lifted from the next): its "
                     "capped amount read, a lower reading")
    mean = crit * a_c + (1 - crit) * a_n
    cut = mean / each if each > 0 else 1.0
    if lifted and hit > 0 and cut < 1 - 1e-9:
        parts.append(f"hits over 40,000 damage leech as 40,000 (hits {sizes[0]:,.0f}, crits {sizes[1]:,.0f}): "
                     f"x{cut:.3f}")
    average = mean * min(hits, speed) * amount
    if hits <= speed:
        strongest = average
        parts.append(f"{hits:.2f} hits/s leeching, each instance over {1 / speed:.2f} s: each runs whole")
    else:
        alive = hits / speed
        none = (1 - crit) ** alive
        strongest = speed * (a_c * (1 - none) + a_n * none) * amount
        parts.append(f"{hits:.2f} hits/s leeching, each instance over {1 / speed:.2f} s (Leech speed x{speed:.2f}): "
                     f"{alive:.1f} alive at a time, the strongest recovering"
                     + (f" (a crit's {1 - none:.0%} of the time)" if crit > 0 and hit > 0 else ""))
    base_cap = size * LEECH_INSTANCE_BASE[pool] / 100
    pob_each = crit * min(raw[1], base_cap) + (1 - crit) * min(raw[0], base_cap)
    return {"strongest": strongest, "average": average, "pob_sum": pob_each * hits * s_pob, "cut": cut,
            "how": "; ".join(parts)}
# Leech lines PoB puts on PoE1's cap or leaves unparsed (MECHC83; MECHC82's item 3, NINJA1's 7 Vaal Pact carriers: an
# OVERCOUNT there, an UNDERCOUNT on every "increased amount of Life Leeched" line). The game: a hit's Leech amount is
# recovered "over a period of one second" (KeywordPopups LifeLeech, 26650308), one instance at a time (ONE_LEECH), so the
# amount and the speed both set the rate (A x s while hits come faster than instances end).
# - "N% increased / more amount of <pool> Leeched" (base_life_leech_amount_+%, combined_life_leech_amount_+%_final, ...):
#   PoB (ModParser 592-593: "amount of life leeched" = MaxLifeLeechRate) raises only its maximum leech rate, PoE1's
#   cap (CalcSetup 52-58: 20% of Life / Mana, 10% of Energy Shield a second), never the amount. Every MaxLifeLeechRate mod
#   in PoB's ModCache is such a line (checked: ModCache names MaxLife / MaxMana / MaxEnergyShieldLeechRate on no other
#   text), so the amount multiplier is PoB's cap over its base: Max{pool}LeechRate / (pool x base%). PoB's cap itself is
#   not applied with R78_LEECH (MECHC84: RESEARCH78 R78-5 settled it, PoE2 has no maximum Leech rate); without it, kept.
# - Speed: PoB parses only "Leech Life N% faster / slower" (ModParser 2417-2418, LifeLeechRate INC). Unparsed (ModCache
#   8407 / 8420 / 8426: nil): Vaal Pact's "Leech Life 67% less quickly" (a final multiplier), "Leech N% faster" (every
#   pool, leech_rate_+%) and "Leech Mana N% faster"; read here, the INC ones added to PoB's own (its speed taken as 1 +
#   its INC: PoB has no MORE leech-rate line, checked ModCache), the "less / more quickly" ones as multipliers.
LEECH_CAP_BASE = {"Life": 20.0, "Mana": 20.0, "EnergyShield": 10.0}  # (PoB's CalcSetup 52 / 53 / 58, % of the pool a s)
LEECH_POOL_WORDS = {"life": "Life", "mana": "Mana", "energy shield": "EnergyShield"}
LEECH_SPEED_TEXT = re.compile(rf"^leech(?: (life|mana|energy shield))? {NUM}% (faster|slower|less quickly|more quickly)$",
                              re.I)


def leech_line_fix(stats: dict, texts, pool: str) -> tuple[float, float, str]:
    """(amount multiplier, speed multiplier, how) on PoB's {pool} Leech from the lines PoB puts on its cap or leaves
    unparsed (LEECH_CAP_BASE's note); (1, 1, "") where none."""
    size, cap = _num(stats.get(pool)), _num(stats.get(f"Max{pool}LeechRate"))
    amount, parts = 1.0, []
    if size > 0 and cap > 0:
        amount = cap / (size * LEECH_CAP_BASE[pool] / 100)
        if abs(amount - 1) > 1e-6:
            parts.append(f"amount of {pool} Leeched x{amount:.2f} (PoB puts these lines on its {LEECH_CAP_BASE[pool]:g}% "
                         "a second cap only: here on each instance's amount)")
    inc, final, seen = 0.0, 1.0, []
    for text in texts or ():
        m = LEECH_SPEED_TEXT.match(str(text).strip())
        if not m or (m.group(1) and LEECH_POOL_WORDS[m.group(1).lower()] != pool):
            continue
        n, word = float(m.group(2)), m.group(3).lower()
        if word.endswith("quickly"):
            final *= max(1 + (n if word.startswith("more") else -n) / 100, 0.0)
        elif m.group(1) and m.group(1).lower() == "life":
            continue  # (PoB parses it: ModParser 2417-2418)
        else:
            inc += n if word == "faster" else -n
        seen.append(str(text).strip())
    speed = 1.0
    if seen:
        rate = _num(stats.get(f"{pool}LeechInstanceRate"))
        pob = rate / (size * LEECH_RATE_BASE) if rate > 0 and size > 0 else 1.0
        speed = max(pob + inc / 100, 0.0) * final / pob
        parts.append(f"Leech speed x{speed:.2f} from {'; '.join(seen)} (PoB parses none of these)")
    return amount, speed, "; ".join(parts)


# (MECHR42, a DOUBLE MODEL: the ledger's items-cov41 rewrites + leech_line_fix) "Leech Mana N% slower" (Hand Wraps) is
# rewritten by the ledger's items-mana-leech-slower to "N% reduced Mana leeched per second" (PoB: INC ManaLeechRate, in
# ManaLeechInstanceRate, CalcOffence 4914) on items AND the tree, and "Leech Mana N% faster" by items-mana-leech-faster on
# items only (TREADM1 left its tree copy to leech_line_fix). leech_line_fix took PoB to parse none of them and added the
# same N on PoB's speed, which already held it: the drawback twice (x0.5 for 25% slower, not x0.75), the item "faster"
# twice. So a leech speed line PoB gets through a ledger rewrite (an item line whose entry is on_items; a tree line whose
# entry is on_tree) is left out of leech_line_fix's lines: one reader.
def leech_texts_one_reader(lines) -> list[str]:
    """sourceLines entries ({'text', 'source'}) as the texts leech_line_fix reads: a leech speed line (LEECH_SPEED_TEXT)
    PoB already gets through a ledger rewrite is left out (see above); every other line kept."""
    from builder import ledger

    out = []
    by_source: dict[str, set[str]] = {}
    for e in lines or ():
        by_source.setdefault(str(e.get("source") or ""), set()).add(str(e.get("text") or "").strip())
    for e in lines or ():
        t, source = str(e.get("text") or "").strip(), str(e.get("source") or "")
        if LEECH_SPEED_TEXT.match(t):
            tree = source.startswith("passive:")
            got = ledger.translate(t, tree=True) if tree else ledger.translate(t)
            # an item line only where its stand-in is on the same item (real PoB POE2T34656: context / items add it
            # beside the line PoB ignores; a path that didn't keeps the model's reading)
            if got and got[1] and (tree or (got[0].on_items and any(
                    x.strip() in by_source.get(source, ()) for x in ledger.item_lines(got[1])))):
                continue
        out.append(t)
    return out


def leech_single_share(stats: dict, pool: str, faster: float = 1.0) -> tuple[float, str] | None:
    """(the share of PoB's stacked non-instant {pool} Leech one instance at a time keeps, how); None where it can't be
    read (no instances, duration or pool). See ONE_LEECH's note. `faster`: leech_line_fix's speed multiplier on PoB's."""
    instances, rate = _num(stats.get(f"{pool}LeechInstances")), _num(stats.get(f"{pool}LeechInstanceRate"))
    duration, size = _num(stats.get(f"{pool}LeechDuration")), _num(stats.get(pool))
    if instances <= 0 or rate <= 0 or duration <= 0 or size <= 0:
        return None
    speed = rate / (size * LEECH_RATE_BASE) * faster
    hits = instances / duration
    share = 1.0 / max(hits, speed)
    return share, (f"{hits:.2f} hits/s leeching, each instance over {1 / speed:.2f} s (Leech speed x{speed:.2f}): "
                   + ("a new one comes before the last ends, so one recovers at a time" if hits >= speed else
                      "each runs whole before the next") + f": x{share:.3f} of PoB's stacked rate")


def leech_resistance(level: float) -> float:
    """The monster level's Leech resistance, 0-1 (MONSTER_LEECH_RESISTANCE)."""
    index = min(max(int(level), 1), len(MONSTER_LEECH_RESISTANCE)) - 1
    return MONSTER_LEECH_RESISTANCE[index] / 10000


def leech_resisted(stats: dict, resist: float, texts=()) -> dict[str, float]:
    """{pool: the leech a second PoB's {pool}LeechRate holds that a boss with `resist` Leech resistance takes off}.

    PoB (CalcOffence 4908-4935): rate = instant rate + min(instances x instance rate, Max{pool}LeechRate) x
    {pool}RecoveryRateMod, the instances from each hit's leech amount. The resistance cuts each hit's amount, so the
    instant part and the instances scale by (1 - resist) and the rate cap holds as before. Where PoB's rate isn't that
    sum (Immortal Ambition moving Life leech to Energy Shield; "Unaffected by non-instant Life Leech"), the rate itself
    scales by (1 - resist). Whether the resistance applies before or after the per-hit cap ("Hits that deal more than
    40,000 total damage are treated as though they only dealt 40,000") is UNVERIFIED: taken after, so a hit over the cap
    loses the same share. `texts`: the build's lines, for leech_line_fix (MECHC83): then the result also holds what
    PoB misreads of the amount and speed lines, negative where PoB undercounts."""
    return {pool: lost for pool, (lost, _single, _how) in leech_cuts(stats, resist, texts).items()}


def leech_cuts(stats: dict, resist: float, texts=()) -> dict[str, tuple[float, float, str]]:
    """{pool: (leech a second PoB counts that the boss resists or one-instance-at-a-time takes off, the part of it the
    one-instance rule takes (ONE_LEECH's note), how)}: leech_resisted's reading with the instance rule. With `texts`
    (MECHC83) the amount and speed lines PoB misreads (leech_line_fix) are read first: then the first number may be
    NEGATIVE (PoB's rate below the game's: an undercount it adds back), and `how` names the lines. With R78_LEECH
    (MECHC84) it may be negative without `texts` too (PoB's PoE1 caps lifted)."""
    return {pool: (lost, single, how) for pool, (lost, single, how, _rows) in leech_rows(stats, resist, texts).items()}


def leech_rows(stats: dict, resist: float, texts=()) -> dict[str, tuple[float, float, str, dict | None]]:
    """leech_cuts' tuples with a fourth part: R78_LEECH's readings a second after the boss's resistance ({"strongest"
    (the headline), "average", "pob"}), or None where they aren't read."""
    keep = 1.0 - min(max(resist, 0.0), 1.0)
    out = {}
    for pool in LEECH_POOLS:
        scaled = _num(stats.get(f"{pool}LeechRate"))
        rate, window = _window(stats, pool)  # (A67-303: Feasting Blade's window, _window's note)
        if scaled <= 0 or rate <= 0:
            continue
        instant = _num(stats.get(f"{pool}LeechInstantRate"))
        uncapped = _num(stats.get(f"{pool}LeechInstances")) * _num(stats.get(f"{pool}LeechInstanceRate"))
        cap, mod = _num(stats.get(f"Max{pool}LeechRate")), _num(stats.get(f"{pool}RecoveryRateMod")) or 1.0
        single, how, rows, signed = 1.0, "", None, bool(texts)
        if cap > 0 and abs(instant + min(uncapped, cap) * mod - rate) <= 1e-6 * max(rate, 1.0):
            amount, faster, fix_how = leech_line_fix(stats, texts, pool) if texts else (1.0, 1.0, "")
            found = leech_hits(stats, pool, faster, amount) if R78_LEECH and ONE_LEECH else None
            if found is not None:  # (MECHC84: R78_LEECH's note)
                now = instant * amount * found["cut"] * keep
                kept = now + found["strongest"] * keep * mod
                rows = {"strongest": kept, "average": now + found["average"] * keep * mod,
                        "pob": instant * keep + min(found["pob_sum"] * keep, cap) * mod}
                alone = rows["pob"]
                how = "; ".join(h for h in (fix_how, found["how"]) if h)
                signed = True
            else:
                if ONE_LEECH and (share := leech_single_share(stats, pool, faster)) is not None:
                    single, how = min(share[0], 1.0), share[1]
                instant, uncapped = instant * amount, uncapped * amount * faster
                kept = instant * keep + min(uncapped * single * keep, cap) * mod
                alone = instant * keep + min(uncapped * keep, cap) * mod  # (the boss's resistance alone)
                how = "; ".join(h for h in (fix_how, how) if h)
        else:
            kept = alone = rate * keep
            how = ("PoB's rate isn't its stacked sum here (Immortal Ambition / unaffected by non-instant Leech): "
                   "the one-instance rule and the amount / speed lines not read") if ONE_LEECH else ""
        if window != 1.0:  # (A67-303: what the readings keep, in Blood Harvest only)
            kept, alone = kept * window, alone * window
            rows = {k: v * window for k, v in rows.items()} if rows is not None else None
            how = "; ".join(h for h in (how, f"Leech restores Life only in Blood Harvest (Feasting Blade): x{window:.4f} "
                                             f"of PoB's {rate:,.1f}/s before the window") if h)
            rate = scaled
        lost = rate - kept if signed else max(rate - kept, 0.0)
        if abs(lost) > 1e-9 or how:
            out[pool] = (lost, max(alone - kept, 0.0), how, rows)
    return {pool: v for pool, v in out.items() if abs(v[0]) > 1e-9}


def at_full_pace(stats: dict, cut: float) -> dict:
    """(FIX1, U337, an UNDERCOUNT) `stats`' gain-on-hit and Leech fields as they are at the main skill's full pace, where PoB
    holds the cost cap's cut `cut` (0-1) as a "DPS" MORE line. PoB's hits a second hold every such line (CalcOffence 4065-4067:
    hitRate = hit chance x speed x DpsMultiplier) and its gain on hit and Leech are made from them (4526-4547), so they came cut
    already, and models.cost_pace, which wants them at the full pace (COST_HIT_FIELDS' note), cut them a second time. The
    instances and the instant part rise by 1 / cut, the stacked rate is held to PoB's maximum again (4908-4935); where PoB's
    rate isn't that sum, the rate itself rises. A cut of 0 shows no hits to read back: left as it is (LOW)."""
    if not 0.0 < cut < 1.0:
        return dict(stats)
    out = dict(stats)
    for pool in LEECH_POOLS:
        for f in (f"{pool}OnHitRate", f"{pool}LeechInstantRate", f"{pool}LeechInstances"):
            if f in stats:
                out[f] = _num(stats[f]) / cut
        rate, window = _window(stats, pool)
        if rate <= 0:
            continue
        instant = _num(stats.get(f"{pool}LeechInstantRate"))
        uncapped = _num(stats.get(f"{pool}LeechInstances")) * _num(stats.get(f"{pool}LeechInstanceRate"))
        cap, mod = _num(stats.get(f"Max{pool}LeechRate")), _num(stats.get(f"{pool}RecoveryRateMod")) or 1.0
        whole = rate / cut
        if cap > 0 and abs(instant + min(uncapped, cap) * mod - rate) <= 1e-6 * max(rate, 1.0):
            whole = instant / cut + min(uncapped / cut, cap) * mod
        out[f"{pool}LeechRate"] = whole * window
        if window != 1.0:
            out["LedgerLifeLeechRateRaw"] = whole
    return out


def leech_kept(stats: dict, resist: float, texts=(), pool: str = "Life") -> tuple[float, float]:
    """(the {pool} Leech a second the tool keeps against a boss with `resist` (leech_rows' headline: the one-instance
    rule), the same before the one-instance rule (the boss's resistance alone, leech_rows' second number)). ITEMS16
    (AUDIT94 A67-302): Feasting Blade's Blood Tithe a second."""
    rate = _num(stats.get(f"{pool}LeechRate"))
    lost, single, _how, _rows = leech_rows(stats, resist, texts).get(pool, (0.0, 0.0, "", None))
    kept = max(rate - lost, 0.0)
    return kept, kept + max(single, 0.0)


def with_leech_now(stats: dict) -> dict:
    """(FIX2, U356: LEECH_LOST_SHARE's note) `stats` with the Leech that is lost worked out from the Leech PoB has in the same
    `stats`, and Soul Tether's Energy Shield too. Unchanged without the shares (a stand-in build) or without PoB's Leech in them."""
    for pool, name in LEECH_LOST_SHARE.items():
        if name in stats and f"{pool}LeechRate" in stats:
            stats[LEECH_RESISTED[pool]] = -_num(stats[name]) * _num(stats[f"{pool}LeechRate"])
    if LEECH_EXCESS_SHARE in stats and "LifeLeechRate" in stats:
        stats["EnergyShieldLeechExcess"] = _num(stats[LEECH_EXCESS_SHARE]) * _num(stats["LifeLeechRate"])
    return stats


def leech_income(income: Income, stats: dict, level: float, texts=()) -> list[dict]:
    """The boss's Leech resistance as negative recovery (LEECH_RESISTED), at the enemy `level` PoB scores against; its
    note, or [] when PoB gives the build no leech. `texts` (MECHC83): the amount / speed lines PoB misreads
    (leech_line_fix), in the same field (positive where PoB undercounts), with their own note."""
    resist = leech_resistance(level)
    parts, single_parts, line_parts = [], [], []
    plain = leech_cuts(stats, resist)
    r78 = False
    read = leech_rows(stats, resist, texts)
    for pool, name in LEECH_LOST_SHARE.items():  # (U356; no Leech now: what the boss resists of any that a comparison brings)
        rate = _num(stats.get(f"{pool}LeechRate"))
        income.leech[name] = read[pool][0] / rate if rate > 0 and pool in read else 0.0 if rate > 0 else resist
    for pool, (lost, single, how, rows) in read.items():
        rate = _num(stats.get(f"{pool}LeechRate"))
        amount, faster, fix_how = leech_line_fix(stats, texts, pool) if texts else (1.0, 1.0, "")
        if fix_how and lost != plain.get(pool, (0.0,))[0]:
            line_parts.append(f"{pool}: {rate - plain.get(pool, (0.0,))[0]:,.1f}/s with PoB's reading of the lines "
                              f"(without) / {rate - lost:,.1f}/s (with): {fix_how}")
        if abs(lost) > 1e-9:
            income.rates[LEECH_RESISTED[pool]] = -lost
            if rows is not None:  # (MECHC84: R78_LEECH's note)
                r78 = True
                parts.append(f"{pool} {rate:,.1f}/s in PoB, {rows['pob']:,.1f}/s on PoB's own reading after it")
                single_parts.append(f"{pool}: {rows['strongest']:,.1f}/s the strongest instance first (with) / "
                                    f"{rows['average']:,.1f}/s the average instance / {rows['pob']:,.1f}/s PoB's reading, "
                                    "every hit's instance stacked under PoE1's 10%-a-hit and rate caps (without): "
                                    + "; ".join(h for h in how.split("; ") if h not in fix_how.split("; ")))
                continue
            parts.append(f"{pool} {rate:,.1f}/s in PoB, {plain.get(pool, (0.0, 0.0))[0] - plain.get(pool, (0.0, 0.0))[1]:,.1f}"
                         "/s resisted")
            if single > 0:  # (MECHC69: ONE_LEECH's note)
                single_parts.append(f"{pool}: {rate - (lost - single):,.1f}/s stacked (without) / "
                                    f"{rate - lost:,.1f}/s one at a time (with): "
                                    + "; ".join(h for h in how.split("; ") if h not in fix_how.split("; ")))
    if not parts:
        return []
    if line_parts:
        line_note = [{"label": "Leech amount and speed lines PoB misreads*",
                      "value": "; ".join(p.split(": ")[0] + ": " + p.split(": ")[1] for p in line_parts),
                      "basis": ("; ".join(line_parts) + ". KeywordPopups LifeLeech (26650308): a hit's Leech amount is "
                                "recovered over one second, one instance at a time; PoB puts the \"amount of <pool> "
                                "Leeched\" lines on its maximum Leech rate (PoE1's cap) and parses no \"Leech N% "
                                "faster\", \"Leech Mana N% faster\" or Vaal Pact's \"Leech Life 67% less quickly\" "
                                "(recovery.LEECH_CAP_BASE's note)" + ("; PoE2 has no maximum Leech rate (R78-5): PoB's "
                                "cap not applied" if r78 else "; PoB's cap kept (UNVERIFIED in PoE2)")),
                      "confidence": "MEDIUM"}]
    else:
        line_note = []
    notes = [{"label": "One Leech instance at a time*",
              "value": "; ".join(p.split(": ")[0] + ": " + p.split(": ")[1] for p in single_parts),
              "basis": ("; ".join(single_parts) + ". KeywordPopups Leech (game 26650308): \"Only one instance of Leech "
                        "for each resource can provide recovery at a time\"; patch 0.5.0. PoB stacks every hit's "
                        "instance (PoE1's model); taken off the sustain and recovery floors (MEDIUM: the hits' instances "
                        "alike; the strongest-first order not read)") if not r78 else (
                  "; ".join(single_parts) + ". KeywordPopups Leech (game 26650308): \"Only one instance of Leech for "
                  "each resource can provide recovery at a time\"; patch 0.5.0: \"only the one with the highest recovery "
                  "rate will recover you until it expires\"; KeywordPopups LifeLeech: hits over 40,000 damage leech as "
                  "40,000. PoE2 has no maximum Leech rate and no per-hit cap (RESEARCH78 R78-5, HIGH; "
                  "recovery.R78_LEECH's note): PoB's PoE1 caps lifted. Into the sustain and recovery floors (MEDIUM: "
                  "waiting instances run out on their own timers; crit and non-crit hits from PoB's averages, the "
                  "damage roll's spread not read)"),
              "confidence": "MEDIUM"}] if single_parts else []
    return line_note + notes + [{"label": "The boss's Leech resistance*",
             "value": f"{resist:.1%} of each hit's leech (monster level {int(level)})",
             "basis": ("; ".join(parts) + ". DefaultMonsterStats.LeechResistance (game files; the same for every "
                       "rarity, 0 up to level 30, as 0.5.0's note describes); PoB applies none. The cut is on each hit's "
                       + ("leech, after the 40,000-damage cut on its damage (R81-2, MEDIUM-HIGH); PoE2 has no maximum leech "
                          "rate (R78-5); in the sustain and recovery floors" if r78 else
                          "leech, so PoB's maximum leech rate still holds; taken off the sustain and recovery floors")),
             "confidence": "MEDIUM (the table: game files alone; poe2db shows no Leech column)"}]


# Into the Breach's Red / Blue Flames of Chayula (MECHC26; PATCH_CHECK H1-9, an UNDERCOUNT before: PoB only displays
# BreachFlameLifeLeech / ManaLeech, CalcOffence 1700-1718). KeywordPopups RedFlamesOfChayula / BlueFlamesOfChayula:
# "Leech 20% of your maximum Life / Mana to you when collected" (IntoTheBreachPlayer breach_flame_life_leech_% /
# _mana_leech_% 20; 0.5.0: 20%, was 15% since 0.4.0, 7% before), x Remnant effect (the bridge's remnantGain FlameLife /
# FlameMana, as PoB builds it). A flame every breach_flame_spawn_rate_ms 1210 (REMNANT_SOURCES), each collected (the
# Remnant play note). Its colour: "All Flames of Chayula that you manifest are Red / Blue / Purple" (Choice of Life / Mana /
# Power, Acolyte of Chayula) sets it; without one, a third each: Purple a third is THE USER'S OBSERVATION FROM PLAY
# (16 Nov ~21:10, relayed by the manager 21:16: "About a third"; MEDIUM; the game files give no weights), Red and Blue
# splitting the other two thirds evenly (UNVERIFIED, LOW). Not a
# hit against the boss, so its Leech resistance doesn't apply ("Leech from Hits against them"). Held under PoB's maximum
# leech rate less the hit leech the build keeps (one cap for all Leech, a lower reading: "You can only recover from a
# single instance of Life Leech at a time" is UNVERIFIED against PoB's several).
FLAME_COLOUR = re.compile(r"^all flames of chayula that you manifest are (red|blue|purple)$", re.I)
FLAME_POOLS = {"Life": ("FlameLife", "red", "LifeFlameLeechRecovery"), "Mana": ("FlameMana", "blue", "ManaFlameLeechRecovery")}
# (POBAFIX4, POBA4 rank 478, an OVERCOUNT before) the build's lines that stop its Leech of a pool. PoB reads "Cannot Leech
# Life / Mana" and "Cannot Leech or Regenerate Mana" as CannotLeech{Life,Mana} FLAGs, which stop only its hit Leech
# (CalcOffence 4209-4211); our Leech sources outside PoB's hits (the Flames of Chayula here, Mana Drain's Leech in
# models.mana_drain_income) read them through cannot_leech. The game's stats (checked: every Stats id holding
# cannot_leech and their Mods users, game 26650308; PoB ModItemExclusive): base_cannot_leech ("Cannot Leech": PoB parses
# nothing, ModCache 6842; no unique in PoB's data carries it), base_cannot_leech_life, base_cannot_leech_mana
# (CannotLeechManaUnique__1_, HandWrapsUniqueMaximumManaIncrease3), cannot_leech_or_regenerate_mana (two uniques),
# cannot_leech_when_on_low_life (part-time: not read here, the Low Life share's question; named) and
# cannot_leech_life_from_critical_strikes (crits only; a flame's Leech is no crit: not read).
CANNOT_LEECH = {"Life": re.compile(r"^Cannot Leech(?: Life)?$", re.I),
                "Mana": re.compile(r"^Cannot Leech(?: Mana| or Regenerate Mana)?$", re.I)}


def cannot_leech(texts: list[str], pool: str) -> str:
    """The build's line that stops its Leech of `pool` (CANNOT_LEECH), or ""."""
    pattern = CANNOT_LEECH.get(pool)
    return next((t.strip() for t in texts if pattern and pattern.match(t.strip())), "")


def flame_shares(texts: list[str]) -> tuple[dict[str, float], str]:
    """({colour: share of the flames}, how)."""
    chosen = {m.group(1).lower() for t in texts if (m := FLAME_COLOUR.match(t.strip()))}
    if chosen:
        return ({c: 1.0 / len(chosen) if c in chosen else 0.0 for c in ("red", "blue", "purple")},
                "all " + " / ".join(sorted(chosen)) + " (the build's 'All Flames of Chayula ... are' line)")
    return {c: 1 / 3 for c in ("red", "blue", "purple")}, (
        "a third Purple (the user's observation from play, 16 Nov: \"about a third\"; MEDIUM; no weights in the game "
        "files), Red and Blue a third each (the other two thirds split evenly: UNVERIFIED, LOW)")


def flame_income(income: Income, stats: dict, flames: float, gain: dict, texts: list[str], how: str) -> None:
    """Life / Mana a second from collecting Red / Blue Flames of Chayula: `flames` a second (after the build's Remnant
    multiplier lines), `gain` the bridge's remnantGain for Into the Breach (FlameLife / FlameMana: % of maximum, x Remnant
    effect). Call after leech_income (its resisted hit leech sets the room left under the cap)."""
    if flames <= 0:
        return
    shares, colour = flame_shares(texts)
    for pool, (key, hue, name) in FLAME_POOLS.items():
        pct = _num((gain or {}).get(key))
        if pct <= 0 or shares[hue] <= 0:
            continue
        if stop := cannot_leech(texts, pool):  # (POBAFIX4, rank 478)
            income.parts.append(f"{hue.title()} Flames of Chayula: 0 {pool} (\"{stop}\": a flame's recovery is Leech)")
            continue
        want = flames * shares[hue] * pct / 100 * _num(stats.get(pool))
        kept = _num(stats.get(f"{pool}LeechRate")) + income.rates.get(LEECH_RESISTED[pool], 0.0)
        if R78_LEECH:  # (MECHC84: no maximum Leech rate in PoE2; a flame's Leech is an instance like a hit's)
            flame_r78(income, stats, pool, flames * shares[hue], pct, kept, name,
                      f"{hue.title()} Flames of Chayula ({flames:.2f} flames/s, {how}; {colour}), Leech {pct:g}% of "
                      f"maximum {pool} each")
            continue
        cap = _num(stats.get(f"Max{pool}LeechRate"))
        room = max(cap - kept, 0.0) if cap > 0 else want
        amount = min(want, room)
        if amount > 0:
            income.add(name, amount, f"{hue.title()} Flames of Chayula ({flames:.2f} flames/s, {how}; {colour}), Leech "
                                     f"{pct:g}% of maximum {pool} each" + (f", held to the {cap:,.0f}/s leech cap less "
                                                                            f"{kept:,.1f}/s hit leech" if amount < want else ""))


def flame_r78(income: Income, stats: dict, pool: str, per: float, pct: float, kept: float, name: str, how: str) -> None:
    """A Flame of Chayula's Leech under PoE2's one-instance rule (R78_LEECH's note; MECHC84): each flame an instance of
    pct% of the pool over 1 / s s (s the pool's Leech speed in PoB), one at a time; while one runs (a share
    t = min(1, per / s) of the fight) it, the stronger, displaces the hits' instance (kept a second). Before (PoB's cap
    reading) the flames filled the room under PoE1's maximum rate. A hit instance stronger than a flame's: the flames
    wait out and recover nothing (said). A Flame's Leech is an instance (RESEARCH81 R81-3, MEDIUM: "Leech recovers an
    amount of Life, ... usually as a result of Hitting", "Only one instance of Leech for each resource can provide recovery at a time"), with no 40,000 cap and no boss
    resistance (MEDIUM-HIGH: both are written for Hits). Row: the Flame on top of the hits' Leech."""
    size = _num(stats.get(pool))
    rate = _num(stats.get(f"{pool}LeechInstanceRate"))
    speed = rate / (size * LEECH_RATE_BASE) if rate > 0 and size > 0 else 1.0
    each = pct / 100 * size
    if per <= 0 or each <= 0:
        return
    if kept >= each * speed:
        income.parts.append(f"{how}: 0, the hits' Leech instance ({kept:,.1f}/s) outruns a flame's ({each * speed:,.1f}/s)")
        return
    share = min(1.0, per / speed)
    amount = min(per, speed) * each - kept * share
    if amount > 0:
        income.add(name, amount, f"{how}, one instance at a time over {1 / speed:.2f} s: {min(per, speed) * each:,.1f}/s"
                                 f" (row, on top of the hits' Leech: that much more than it; R81-3)"
                                 + (f" less the hits' {kept:,.1f}/s Leech for the {share:.0%} of the fight a flame's "
                                    "instance runs" if kept > 0 else "") + " (no maximum Leech rate in PoE2, R78-5)")


# Excess Life Leech applied to Energy Shield (MECHC49; COV48 row 11.5, an UNDERCOUNT before: PoB parses it to nothing,
# ModCache 7440 {nil, ...}, though it applies the same belt's "You lose 5% of maximum Energy Shield per second"). Soul
# Tether's "Excess Life Recovery from Leech is applied to Energy Shield", stat life_leech_excess_goes_to_energy_shield
# (checked: its users over Mods, PassiveSkills, SoulCoreStats and GrantedEffectStatSets, game 26650308: one Mods row,
# UniqueLifeLeechExcessToEnergyShield1; second source poe2db's Soul Tether, version 0.1.0, and PoB's Uniques/belt.lua
# 257. The PoE1 stat life_leech_applies_to_energy_shield_instead_on_full_life has no PoE2 Mods / passive user, same
# check.) KeywordPopups LifeLeech: "all Life Leech is removed when Life is filled". Whether the line keeps Leech running
# at full Life (so it fills Energy Shield the whole time you're on Full Life) or only passes on what's left of the leech
# when Life fills is NOT STATED (poe2db gives the line alone; UNVERIFIED, a RESEARCH question). Two readings:
#   - the headline, the lower one (the rule for a defence): only the leech left when Life fills, half a second of the
#     kept leech rate (a leech lasts one second, met halfway on average: LOW) a refill, one refill per boss hit that
#     reaches Life (none on Full Life all fight or never full: 0);
#   - the upper one: the kept leech rate x the share of the fight on Full Life (full_life_share), a row in the note.
# Both at most the kept leech (PoB's LifeLeechRate less the boss's Leech resistance). Energy Shield recovery-rate
# modifiers not applied (UNVERIFIED).
LEECH_EXCESS_ES = re.compile(r"^excess life recovery from leech is applied to energy shield$", re.I)
LEECH_EXCESS_HALF = 0.5


def leech_excess_income(income: Income, stats: dict, texts: list[str]) -> list[dict]:
    """Soul Tether's excess Life Leech as Energy Shield (the note above) into EnergyShieldLeechExcess; its row, or [].
    `stats`: full_life_share's, with LifeLeechRate. The refills a second: the boss's landed hits a second x the share
    of their damage that reaches Life (life_flows: after Energy Shield's own refill; LOW)."""
    from builder.search import objective

    if not any(LEECH_EXCESS_ES.match(t.strip()) for t in texts):
        return []
    taken, hits, _ = objective.boss_taken(stats)
    total = sum(taken.values())
    refills = hits * min(1.0, life_flows(stats)[1] / total) if total > 0 else 0.0
    kept = max(_num(stats.get("LifeLeechRate")) + income.rates.get(LEECH_RESISTED["Life"], 0.0), 0.0)
    if kept <= 0:
        income.parts.append("Excess Life Leech applied to Energy Shield: 0, the build Leeches no Life")
        return []
    full, full_how = full_life_share(stats)
    upper = kept * full
    lower = min(kept * LEECH_EXCESS_HALF * max(refills, 0.0), upper) if 0 < full < 1 else 0.0
    if lower > 0:
        income.leech[LEECH_EXCESS_SHARE] = lower / _num(stats.get("LifeLeechRate"))  # (U356)
        income.add("EnergyShieldLeechExcess", lower,
                   f"excess Life Leech applied to Energy Shield: {LEECH_EXCESS_HALF:g} s of {kept:,.1f} Life Leech/s a "
                   f"refill x {refills:.3f} refills/s (the lower reading, LOW)")
    return [{"label": "Excess Life Leech applied to Energy Shield*",
             "value": f"{lower:,.1f} Energy Shield/s (if Leech keeps running at full Life: {upper:,.1f}/s)",
             "basis": (f"Life Leech kept {kept:,.1f}/s (after the boss's Leech resistance). Headline: only the leech left "
                       f"when Life fills, half a second of it a refill at {refills:.3f} boss hits reaching Life a second"
                       + (" (on Full Life all fight or never: no refill, 0)" if not 0 < full < 1 else "")
                       + f". Other reading: Leech keeps running on Full Life and fills Energy Shield then, {full:.0%} of "
                       f"the fight ({full_how}). Which one the game does is not stated (KeywordPopups: \"all Life Leech is "
                       "removed when Life is filled\"; poe2db gives the line alone): UNVERIFIED. Energy Shield "
                       "recovery-rate modifiers not applied"),
             "confidence": "LOW (which reading: UNVERIFIED; half a second a refill)"}]


# Overflow (MECHC49; COV48 rows 10.1 / 11.2 / 7.3 / 5.5, plans/kw-overflow.md; UNDERCOUNTS: PoB parses each line to
# nothing, ModCache 8477-8478, 8490, 8560-8562). KeywordPopups Overflow: "Recovery which Overflows its maximum can be
# recovered up to 1.5 times that maximum." The carriers (checked: Stats ids holding overflow / overcap / excess over
# Mods, PassiveSkills, SoulCoreStats and GrantedEffectStatSets, game 26650308, and the plan's stat.py sweep; second
# source PoB's Uniques / ModItem / LegionPassives):
#   - "Life Leech can Overflow Maximum Life": Couture of Crimson (UniqueLifeLeechOvercapLife1) and the Amanamu glove
#     suffix (HandWrapsAbyssModGlovesAmanamuSuffixPercentOfLifeLeechInstant, ModItem 2143);
#   - "Life Recovery from Flasks can Overflow Maximum Life": The Gnashing Sash (UniqueLifeFlasksOvercapLife1);
#   - "Mana Recovery from Flasks can Overflow maximum Mana during Effect": Uhtred's Chalice;
#   - "Mana Recovery from Regeneration Overflows maximum Mana": Kurgal's Ambition (a Timeless jewel keystone; PoB
#     applies its "50% less Mana Regeneration Rate" half, not this one);
#   - Runic Ward's overflow belt implicit is MECH-B's (models.ward_plan), not here.
# The plan's handling: the floors keep the un-overflowed pool (the worst case, between refills); each carrier gets a
# row. Above the maximum only the overflowing source can push the pool up, and the build's drains (the boss's landed
# hits on that pool, its costs on it, its own steady loss) come off it: with the source giving I a second against D a
# second of drains, the pool climbs at I - D, to 1.5 x maximum in 0.5 x maximum / (I - D) s; a flask's source runs for
# its effect only (the climb stops when it ends, then the drains bring the pool back down). RESEARCH39 R39-17 (MEDIUM):
# overflowed Life doesn't decay (no decay stat), damage takes the overflow first, and regeneration and other flasks don't
# refill it (only the overflowing source does: the climb above); a build with Life overflow counts as on Full Life while
# no Life is Reserved. Whether Leech is still "removed when Life is filled" at the maximum or at 1.5x: UNVERIFIED (LOW).
# Moves no number (the plan's floors rule): a play-guide row.
OVERFLOW_CAP = 1.5
OVERFLOW_LINES = {
    "leech": re.compile(r"^life leech can overflow maximum life$", re.I),
    # (MECHC103, R10, 1.0.0 line 509: The Belly of the Beast's 1.0 "Life Recovered from Flasks can Overflow", wording
    # from the notes, the item's own text UNVERIFIED until the 11 Dec export; "existing items will be unaffected")
    "life_flask": re.compile(r"^life (?:recovery|recovered) from flasks can overflow(?: maximum life)?$", re.I),
    # (MECHC103, R10, 1.0.0 line 365: Zerphi's Serape's 1.0 "Life Regeneration can Overflow Maximum Life", the notes'
    # wording; its row as Mana Regeneration's, from PoB's LifeRegenRecovery)
    "life_regen": re.compile(r"^life (?:regeneration|recovery from regeneration) (?:can )?overflows? maximum life$", re.I),
    "mana_flask": re.compile(r"^mana recovery from flasks can overflow maximum mana during effect$", re.I),
    "mana_regen": re.compile(r"^mana recovery from regeneration overflows maximum mana$", re.I),
}


def overflow_kinds(texts: list[str]) -> set[str]:
    """The OVERFLOW_LINES kinds the build's lines carry."""
    return {k for k, pattern in OVERFLOW_LINES.items() if any(pattern.match(t.strip()) for t in texts)}


def overflow_row(pool: str, source: str, inflow: float, drains: float, maximum: float, drains_how: str,
                 window: float | None = None) -> dict:
    """The overflow row for one carrier (the note above): `inflow` the overflowing source a second, `drains` what comes
    off the pool a second, `maximum` the pool's maximum; `window`: the seconds the source runs (a flask's effect), None
    for a steady source."""
    room = (OVERFLOW_CAP - 1) * max(maximum, 0.0)
    net = inflow - drains
    if room <= 0 or inflow <= 0:
        value = f"none (no {source.lower()} a second)" if room > 0 else f"none (no maximum {pool})"
        held = 0.0
    elif net <= 0:
        value = f"none held: {source.lower()} {inflow:,.1f}/s doesn't outpace the drains {drains:,.1f}/s"
        held = 0.0
    else:
        fill = room / net
        held = room if window is None or window >= fill else net * window
        value = (f"up to {maximum + held:,.0f} {pool} ({held:,.0f} above the maximum {maximum:,.0f}"
                 + (f", reached in {fill:.1f} s" if held >= room else f" by the end of the {window:.1f} s effect") + ")")
    return {"label": f"{pool} Overflow from {source}*", "value": value,
            "basis": (f"{source} {inflow:,.1f} {pool}/s can pass the maximum, up to {OVERFLOW_CAP:g}x (KeywordPopups "
                      f"Overflow); the drains on it {drains:,.1f}/s ({drains_how})"
                      + (f"; the source runs {window:.1f} s a use (the flask's effect)" if window is not None else "")
                      + ". The defence floors keep your maximum (the worst case, between refills: plans/kw-overflow.md). "
                      "Overflow doesn't decay; damage takes it first; only this source refills it (R39-17, MEDIUM)"),
            "play": (f"keep the {source.lower()} running to sit above your maximum {pool} (with it: the row above; "
                     f"without: your maximum)") if held > 0 else "",
            "confidence": "LOW-MEDIUM (the steady climb; no decay: R39-17, MEDIUM; Leech's stop at full: UNVERIFIED)"}


# ---------------------------------------------------------------------------------------------------------------------
# On Full Life (MECHC27; PATCH_CHECK MC-4 and MECH75's Full-Life penalties). PoB's "Are you always on Full Life?" box
# (conditionFullLife, ConfigOptions 136) is never set, so "while / when on Full Life" lines (Initiative, Killer Instinct,
# High Alert, Foxshade, Pain Attunement's 30% less Critical Damage Bonus, Zealot's Oath's "Excess Life Recovery from
# Regeneration is applied to Energy Shield": ModParser 1801 / 2421) counted never and "while not on Full Life" lines (the
# faster Energy Shield Recharge starts, ModParser 1803) all fight. PoB sets FullLife itself only for Chaos Inoculation
# (CalcDefence 124-126: Life becomes 1).
# The share of the fight you're NOT on Full Life, from the build: Life comes off in dips (the boss's landed hits on Life,
# the main skill's Life costs) and the recovery left after any steady loss (PoB's regeneration, leech, on-hit; recoup and
# gains on Block; the search's flasks and recovery.FIELDS' sources; Life Recharge at its share) refills them. With dips
# of D Life a second refilled at R a second, Life is below full D / R of the time, whatever the dips' timing (the busy
# share of a refill that runs only while Life is missing: work in = work out). A steady loss below R (a degen you
# regenerate through) leaves you on Full Life, so it comes off R instead; at or above R you're never on Full Life again.
# Energy Shield takes the boss's hits first but for PoB's EnergyShieldBypass share; what ES's own recovery (regeneration,
# leech, on-hit, recoup, recharge at its share) doesn't refill spills onto Life. Mind over Matter's share of what reaches
# Life goes to Mana (sharedMindOverMatter). The boss's hits at PoB's scored cadence (enemySkillTime, the defence pace;
# objective.boss_taken: after evade, block and Deflection). MEDIUM: dips are taken as refilled at the average rate (a
# hit bigger than the ES left spills at once: a lower reading of Life's dips); "considered on Full Life at N% Life"
# (FullLifePercentage under 100) isn't read (each dip smaller than the slack would count as Full Life: a lower reading).
def life_flows(stats: dict) -> tuple[float, float, float, float, list[str]]:
    """(MECHC28, out of full_life_share) (Life recovery a second, the boss's landed hits that reach Life a second, Life
    costs a second, the build's own steady Life loss a second, how) from PoB's recovery outputs with the search's added
    recovery fields. Recovery: the RECOVERY_POOLS Life fields (PoB's LifeRegenRecovery already nets its Life degens),
    recoup, Block gains and Life Recharge."""
    from builder.search import objective

    taken, hits, _ = objective.boss_taken(stats)
    es = _num(stats.get("EnergyShield")) > 0
    _, spill = past_energy_shield(stats)
    flows = past_energy_shield_by_type(stats)
    shares = mom_shares(stats)
    # (R10 MODEL21, A67-186) each type's flow at its own Mind over Matter (PoB's shared + {Type}MindOverMatter)
    hit_life = sum(v * (1 - shares.get(t, shares[None])) for t, v in flows.items())
    mom = 1 - hit_life / sum(flows.values()) if sum(flows.values()) > 0 else shares[None]
    cost = max(_num(stats.get("LifePerSecondCost")), 0.0)
    steady = objective.own_loss(stats)["Life"]
    life_fields, _ = objective.RECOVERY_POOLS["Life"]
    back = (sum(_num(stats.get(f)) for f in life_fields) + objective.recoup(stats, taken, "Life")
            + objective.on_block(stats, "Life") + objective.life_recharge(stats, hits)[0])
    parts = [f"{hit_life:,.1f} Life/s from the boss's landed hits"
             + (f" (after Energy Shield: {spill:,.1f}/s it doesn't refill spills over)" if es else "")
             + (f", {mom:.0%} of it to Mana (Mind over Matter)" if mom > 0 else ""),
             *([f"{cost:,.1f}/s of Life costs"] if cost > 0 else [])]
    return back, hit_life, cost, steady, parts


def past_energy_shield(stats: dict, nonhit: tuple[float, float] = (0.0, 0.0)) -> tuple[float, float]:
    """(the boss's landed hits a second that bypass Energy Shield, the part Energy Shield takes but its recovery doesn't
    refill: it spills onto Life) (life_flows' Energy Shield step; PoB's order, CalcDefence 588-620: Energy Shield first
    but for its bypass, then Mind over Matter on what is left). (MODEL15, the manager's ruling 4 of 11 Dec 13:21)
    `nonhit`: (damage over time a second that lands on Energy Shield, that bypasses it) added to the hits' flows, so
    degens share Energy Shield and its recovery with the hits as PoB puts them (CalcDefence 3938-3950: degens through
    Energy Shield first too); (0, 0), the default, is the hits alone (life_flows', mom_mana_drain's: unchanged)."""
    from builder.search import objective

    taken, hits, _ = objective.boss_taken(stats)
    es = _num(stats.get("EnergyShield")) > 0
    to_es, to_life = max(nonhit[0], 0.0), max(nonhit[1], 0.0)
    for t, value in taken.items():
        bypass = min(max(_num(stats.get(f"{t}EnergyShieldBypass")), 0.0), 100.0) / 100 if es else 1.0
        to_es += value * (1 - bypass)
        to_life += value * bypass
    es_fields, _ = objective.RECOVERY_POOLS["EnergyShield"]
    es_back = (sum(_num(stats.get(f)) for f in es_fields) + objective.recoup(stats, taken, "EnergyShield")
               + objective.es_recharge(stats, hits)[0]) if to_es > 0 else 0.0
    if to_es > 0 and objective.ES_OFFERED in stats:  # (MISSING5, A67-596: Self Sacrifice's, up to what the pool can hold)
        es_back += objective.es_offered(stats, taken, hits, es_back)
    # (MISSING8, U100) a full Energy Shield takes nothing in: what comes back counts up to what the hits (each at most the
    # pool) and the damage over time take off it; the rest of a hit goes on to Mana and Life whatever the recovery
    es_back = min(es_back, objective.es_hit_loss(stats, taken, hits) + max(nonhit[0], 0.0))
    return to_life, max(to_es - es_back, 0.0)


# (R10 MODEL21, AUDIT89 A67-186, an UNDERCOUNT of the drain) PoB's per-type Mind over Matter: "N% of <Type> Damage is
# taken from Mana before Life" lines (1.0 ModCache: Physical, Lightning, Chaos ones, "Chaos Damage is taken from Mana
# before Life"; checked: every 27335028 overlay line holding "taken from Mana before Life") sum to {Type}
# DamageTakenFromManaBeforeLife, and PoB's output {Type}MindOverMatter = min(that, 100 - shared) (CalcDefence 2992), the
# type's hits taking min(shared + {Type}MindOverMatter, 100)% from Mana (CalcDefence 595). Before, only the shared figure
# was read: a build with per-type lines alone drained 0. Each type's share is read here; the non-hit loss (untyped in
# objective.nonhit_split) at the shared figure (the lower reading, LOW).
def mom_shares(stats: dict) -> dict:
    """{damage type: the share of its damage past Energy Shield taken from Mana, None: the shared share} (PoB's
    sharedMindOverMatter + {Type}MindOverMatter, at most 100%)."""
    from builder.search import objective

    shared = min(max(_num(stats.get("sharedMindOverMatter")), 0.0), 100.0)
    out = {t: min(shared + max(_num(stats.get(f"{t}MindOverMatter")), 0.0), 100.0) / 100
           for t in objective.RECOVERY_DAMAGE_TYPES}
    out[None] = shared / 100
    return out


def past_energy_shield_by_type(stats: dict, nonhit: tuple[float, float] = (0.0, 0.0)) -> dict:
    """(R10 MODEL21) past_energy_shield's flow by damage type ({type: a second}, None: the non-hit loss): each type's
    hits bypassing Energy Shield, plus its part of what Energy Shield's recovery doesn't refill (the spill, split by what
    each type sent to Energy Shield). The values sum to past_energy_shield's two figures."""
    from builder.search import objective

    taken, hits, _ = objective.boss_taken(stats)
    es = _num(stats.get("EnergyShield")) > 0
    to_es = {None: max(nonhit[0], 0.0)}
    out = {None: max(nonhit[1], 0.0)}
    for t, value in taken.items():
        bypass = min(max(_num(stats.get(f"{t}EnergyShieldBypass")), 0.0), 100.0) / 100 if es else 1.0
        to_es[t] = to_es.get(t, 0.0) + value * (1 - bypass)
        out[t] = out.get(t, 0.0) + value * bypass
    total = sum(to_es.values())
    _, spill = past_energy_shield(stats, nonhit)
    if spill > 0 and total > 0:
        for t, v in to_es.items():
            out[t] = out.get(t, 0.0) + spill * v / total
    return out


# (R10 MODEL13; the manager 11 Dec 10:43 from GGG4's trace POE2T20474-20476, an OVERCOUNT) Mind over Matter's Mana drain.
# 1.0 keystone (data/snapshot-27312575, stat_descriptions keystone_mana_shield): "All Damage is taken from Mana before Life
# / 50% less Mana Recovery Rate"; PoB's sharedMindOverMatter (100 with the keystone; DamageTakenFromManaBeforeLife lines
# sum, capped at 100) applies after Energy Shield, to the damage that would reach Life (CalcDefence 588-620). So the Mana
# the boss's hits take a second = MoM x (the hits bypassing Energy Shield + what Energy Shield's recovery doesn't refill),
# the same flow life_flows sends to Life x (1 - MoM). Assumptions.mana_cap takes it off the Mana that pays costs (before:
# costs against regeneration only, so a Mind over Matter build's casts read as paid while the hits emptied the pool).
# Per-type "N% of <Type> Damage taken from Mana before Life" ({Type}MindOverMatter) isn't read (an UNDERCOUNT of the
# drain where a build has one, LOW). Chaos Inoculation (1.0: "Maximum Life is 1 / Immune to Chaos Damage and
# Bleeding") doesn't change it: with the keystone all damage past Energy Shield is taken from Mana first.
# (R10 MODEL16, AUDIT82 A67-163, the manager 17:12: ONE figure, ONE order) the drain also holds the non-hit loss (the
# build's own degen and Bleed, the boss's Ignites) past Energy Shield, as objective.boss_recovery read it since MODEL15's
# ruling 4 (before: the cost cap took the hits only, survival hits + non-hits: two figures). Every reader takes this one:
# Assumptions.mana_cap (off the Mana that pays costs), objective.boss_recovery (Mana's recovery part), black_doubt_cap.
# The ORDER: Mind over Matter's draw first, the casts from what is left (the cap's; a hit takes Mana whenever there is
# any, a cast needs its whole cost), so the readers net only the cost the cap lets the build pay (objective.
# cost_paid: before, survival netted the FULL cost and then capped Mana's part at the drain, the same Mana spent
# twice: survival UNDERCOUNTED on every MoM build whose cap binds).
def mom_mana_drain(stats: dict) -> tuple[float, str]:
    """(Mana a second the boss's landed hits and the non-hit loss take through Mind over Matter, how) (the notes above);
    (0, "") without it."""
    from builder.search import objective

    shares = mom_shares(stats)
    if max(shares.values()) <= 0:
        return 0.0, ""
    nonhit = objective.nonhit_split(stats, objective.own_nonhit_loss(stats))
    to_life, spill = past_energy_shield(stats, nonhit)
    # (R10 MODEL21, A67-186) each type at its own share (mom_shares), the non-hit loss at the shared one
    flows = past_energy_shield_by_type(stats, nonhit)
    drain = sum(v * shares.get(t, shares[None]) for t, v in flows.items())
    if drain <= 0:
        return 0.0, ""
    mom = drain / (to_life + spill) if to_life + spill > 0 else shares[None]
    typed = [f"{t} {shares[t]:.0%}" for t in objective.RECOVERY_DAMAGE_TYPES if shares[t] > shares[None]]
    return drain, (f"{drain:,.1f} Mana/s of the boss's landed hits" + (" and the damage over time" if sum(nonhit) > 0
                                                                        else "")
                   + f" through Mind over Matter ({mom:.0%} of {to_life + spill:,.1f}/s past Energy Shield"
                   + (f"; by type: {', '.join(typed)}, the rest {shares[None]:.0%}" if typed else "")
                   + (f", {spill:,.1f}/s of it what Energy Shield's recovery doesn't refill" if spill > 0 else "")
                   + ")")


# (BLOCK178, 12 Dec; TRAIN178's blocker: MODEL13 5e0b8625c read two real-PoB test builds as dealing NO damage) How much of
# mom_mana_drain the casts lose. A hit takes Mana from the POOL, only what is in it when the hit lands (keystone text "All
# Damage is taken from Mana before Life": what Mana can't take goes to Life; PoB's own Mind over Matter pool caps its
# protection at the Mana there is, CalcDefence 2965-2973's poolProtected), and the boss lands its hits one at a time
# (objective.boss_taken: landed hits a second, PoB's enemySkillTime). A player who casts as soon as a cost is paid holds
# less than one cost when a hit lands, so the hits take at most one use's cost a hit, and never more than the Mana that
# comes in: charged = min(drain, income, cost x landed hits a second). The cap's order (MODEL16: the hit first, a cast
# needs its whole cost) is kept: where a hit's interval brings in less than one cost, every hit empties the pool and
# the casts get nothing (charged = income: pace 0), as before. Before, the drain was a steady flow against the casts:
# 10% "Damage taken from Mana before Life" on a 1,400-Life build under a 13,600/s boss read 1,360 Mana/s against 85 of
# regeneration, pace 0, the build NO damage, while each hit could take only the 10-20 Mana a greedy caster holds. The
# remainder a hit finds is read at its top (one whole cost; its mean is about half): the drain on the HIGH side, LOW-
# MEDIUM. Where the bound binds, the hits outrun the income, so no starting pool is kept for the fight (Assumptions.
# mana_cap spreads none: the low side).
# (BLOCK178 pass 3; AUDIT89 A67-185, an OVERCOUNT pass 1 brought in) Only the HITS land one at a time. Damage over time
# taken through Mind over Matter (the build's own degen and Bleed, the boss's Ignites: objective.nonhit_split, the
# non-hit part mom_mana_drain holds since MODEL16) comes off Mana regeneration as a steady flow (PoB: CalcDefence
# 3968-4002, the degens' takenFromMana against ManaRegen), so it is charged in full, first; the per-hit bound applies to
# the hits' part, out of the Mana the steady part leaves (e.g. a 300 Mana/s degen, 1 hit/s, cost 20, income 100: the
# casts get nothing, pace 0; pass 1 read 0.8).
def life_drain_parts(stats: dict) -> tuple[float, float]:
    """(R10 MODEL24, the manager 13 Dec 07:08 (1), THE USER's 12 Dec rule) (the hits' part, the damage over time's part)
    of the boss's damage (and the build's own non-hit loss) that reaches LIFE a second: past Energy Shield (its bypass +
    what its recovery doesn't refill, past_energy_shield_by_type) less the share Mind over Matter takes from Mana
    (mom_shares). The same Life pays Life costs, so Assumptions.mana_cap takes it off the Life the casts get, as Mind
    over Matter's Mana drain comes off the Mana (shared pool, casts between hits: mom_cost_drain). (0, 0): none."""
    from builder.search import objective

    shares = mom_shares(stats)
    nonhit = objective.nonhit_split(stats, objective.own_nonhit_loss(stats))
    total = sum(v * (1 - shares.get(t, shares[None])) for t, v in past_energy_shield_by_type(stats, nonhit).items())
    if total <= 0:
        return 0.0, 0.0
    hits = min(sum(v * (1 - shares.get(t, shares[None])) for t, v in past_energy_shield_by_type(stats).items()), total)
    return max(hits, 0.0), max(total - hits, 0.0)


def mom_drain_parts(stats: dict) -> tuple[float, float]:
    """(the hits' part, the damage over time's part) of mom_mana_drain (Mana a second); (0, 0) without Mind over Matter.
    The hits' part is the drain with no non-hit loss (past_energy_shield's default); the rest is the steady part."""
    total = mom_mana_drain(stats)[0]
    if total <= 0:
        return 0.0, 0.0
    # (R10 MODEL21, A67-186) the hits' part by type, each at its own Mind over Matter share (mom_shares)
    shares = mom_shares(stats)
    hits = min(sum(v * shares.get(t, shares[None]) for t, v in past_energy_shield_by_type(stats).items()), total)
    return hits, max(total - hits, 0.0)


# (R10 MODEL21; the manager 12 Dec 10:32 / 11:14, THE LAUNCH BLOCKER: ANY Mind over Matter zeroed DPS on TRAIN178)
# The bound above read the casts as getting nothing wherever a hit interval brings in less than one cost (a greedy
# caster's pool never reaches a cost between two hits): with the default boss's 1.7-2.0 landed hits a second, that is
# nearly every build (bt2 41.4 Mana/s against 45 a cast, 1.70 hits/s: 24 a hit interval; bt17 at 8% Mind over Matter:
# 27 against 70), so their mains read x0 though PoB gives 7,575 / 5,113. That reading needs the hits to land like a
# clock. Taken instead as RANDOM in time (Poisson at the landed rate h; the boss mixes skills, telegraphs and moves, and
# evasion / block thin its hits at random: LOW-MEDIUM, the strict-cadence reading said in the note), the pool refills at
# the income I left after the steady part from 0 after each hit that empties it, and a cast fires when it reaches the
# cost c before the next hit: a renewal process, casts a second = h / (e^(h c / I) - 1) (each cycle ends at the cost or
# the next hit, whichever comes first, and starts again from 0 either way). Exact where a hit takes at least the pool
# (its Mana part d >= c); where d < c a hit leaves some, so the casts get at least that (a lower bound) and at most the
# income less each hit's expected take of an even pool, h (d - d^2 / (2c)): the larger of the two. It is never 0 while
# income is left, and for a large income it tends to I - h c / 2 (half a cost a hit, the expected-value reading).
# Damage over time stays charged in full first (A67-185: a steady flow against regeneration, PoB CalcDefence 3968-4002;
# KeywordPopups MindOverMatter, 1.0: "All Damage is taken from Mana before Life", so the boss's Ignites too).
def mom_cast_mana(income: float, cost: float, hits: float, per_hit: float) -> float:
    """(R10 MODEL21, the note above) the Mana a second the casts get while the boss's hits take theirs: `income` after
    the steady part, `cost` one use's, `hits` landed a second, `per_hit` a hit's Mana part (the hits' drain / hits)."""
    if income <= 0 or cost <= 0:
        return max(income, 0.0)
    if hits <= 0:
        return income
    x = hits * cost / income
    renewal = cost * hits / math.expm1(x) if x < 700 else 0.0
    if per_hit >= cost:
        return min(renewal, income)
    expected = income - hits * (per_hit - per_hit * per_hit / (2 * cost))
    return min(max(renewal, expected), income)


def mom_cost_drain(drain: float, income: float, cost: float, hits: float, steady: float = 0.0,
                   burst: tuple[float, float] | None = None) -> tuple[float, bool]:
    """(the Mana a second Mind over Matter takes from the casts, whether the per-hit bound binds) (the notes above):
    `drain` the hits' part, `steady` the damage over time's part (charged in full). With no per-use cost or hit rate
    read: the whole drain (the steady flow, the low side for the casts). (R10 MODEL21) The hits' part: what the casts
    don't get (mom_cast_mana), at most the drain. `burst` (b, u): b of `steady` (its fight average) burns only a share u
    of the fight, at b / u then (the boss's Ignites on you): the casts get mom_cast_mana of the income left without it for
    1 - u of the fight and with it for u."""
    drain, steady = max(drain, 0.0), max(steady, 0.0)
    if drain <= 0 and not burst:
        return steady, False
    if cost <= 0 or hits <= 0:
        return drain + steady, False
    per_hit = drain / hits
    if burst and 0 < burst[1] < 1 and 0 < burst[0] <= steady + 1e-9:
        b, u = burst
        off = max(income - (steady - b), 0.0)
        on = max(income - (steady - b) - b / u, 0.0)
        casts = (1 - u) * mom_cast_mana(off, cost, hits, per_hit) + u * mom_cast_mana(on, cost, hits, per_hit)
        taken = max(income, 0.0) - casts
        return (taken, True) if taken < drain + steady - 1e-9 else (drain + steady, False)
    left = max(income - steady, 0.0)
    bound = left - mom_cast_mana(left, cost, hits, per_hit)
    return (bound + steady, True) if bound < drain else (drain + steady, False)


# (R10 MODEL22; the manager 12 Dec 11:56 (2): RE-CHECK THE BOSS'S LANDED-HIT RATE, THE USER's no-flat-rates rule) The
# cost cap read the Mind over Matter drain at objective.boss_taken's DEFENCE cadence: PoB's scored enemySkillTime (on the
# worst-case pinnacle 0.51 s, the Red Queen's every-strike pace, bosses.HITS_EVERY, mixed with the pooled worst hits),
# every strike landing but for evade / block, no dodging, red-flash hits landing: 1.70-1.96 landed hits a second ALL
# FIGHT on bt2 / bt8 / bt16 / bt17 (POE2T21301), ~110 a minute, against the ~6 a minute (4.5-9.5) of the 8 pinnacle fight
# videos (RESEARCH41 R41-1). That cadence is the upper bound the DEFENCE floors keep on purpose (the user's MECHD4 rule:
# defences at the fast rate); the cost cap is a DPS reading, and the cautious bound there zeroed every Mind over Matter
# main. The model's HEADLINE hits on you (boss_hits.ailment_hits, the reading Chill / Freeze on you and the Light Stuns
# already use) are: each real preset at its OWN cadence (bosses.HITS_EVERY for strikes, USE_EVERY for uses, the build's
# Slows on the boss in it), evaded / blocked / avoided whole as PoB rolls it, red-flash hits AVOIDED by moving out (THE
# USER'S RULING 21 Nov 04:32, its time cost taken off the main elsewhere: red_flash_time_share) and 2 in 3 of the rest
# dodged by movement (THE USER'S RATE 21 Nov 05:20, boss_hits.ON_YOU_DODGE, from 8 fight videos: LOW-MEDIUM; not a flat
# guess of ours). Deflection doesn't stop a hit landing (KeywordPopups Deflect: it prevents a share of the hit's damage):
# it stays in the hit's size (objective.boss_taken's deflect factor). So the cap now reads that headline: the drain at the
# landed STRIKES a second (each strike deals its damage), the per-hit bound (mom_cast_mana) at the landed USES a second
# (a use's strikes land within ~1 s, so a pool emptied by its first strike can't refill before the next: one emptying
# event a use, its strikes' Mana together), by one factor on the boss's cadence (the type mix the preset's damage
# weights, as before; the per-type landed shares differ a little: LOW). On the worst-case pinnacle the real preset whose
# hits drain the most Mana (real_readings: its own hits, shares and cadence), as chill_and_freeze_on_you resolves it.
# A preset with no cadence table (a custom boss): the defence cadence, unchanged. The defence cadence is the row. The
# survivability side (objective's boss_recovery, the flask overflow, the reset refunds) keeps the defence cadence (the
# defence floor: the user's rule). POE2_MOM_HEADLINE_HITS=0: the defence cadence, as before.
# The boss's Ignites on you (boss_hits.boss_ailments_on_you, the cap's steady part) were read at the same defence cadence;
# for the cap they are read again at the chosen preset's headline hits (Assumptions' ailments pass, build.
# boss_ignite_headline, per preset: mom_ignite_presets), the defence reading kept for survival.
MOM_HEADLINE_HITS = os.environ.get("POE2_MOM_HEADLINE_HITS", "1") != "0"


def mom_hit_reading(stats: dict, preset: str | None = None) -> tuple[dict, float, float, str, str | None]:
    """(R10 MODEL22, the note above) (stats whose objective.boss_taken lands the headline STRIKES a second, the landed
    USES a second, the defence cadence's landed hits a second, how, the preset read); (stats, defence, defence, "", None)
    where the headline doesn't apply. `preset`: read that real preset only (the worst case's candidates)."""
    from builder.search import bosses, boss_hits, objective

    if MOM_MAPPING_PROFILE and _num(stats.get(MAPPING_KEY)) > 0:  # (a mapping request: MAPPING_KEY's note)
        read, landed, defence, how = mapping_hit_reading(stats)
        if how:
            return read, landed, defence, how, MAPPING_PRESET
    defence = objective.boss_taken(stats)[1]
    if not MOM_HEADLINE_HITS or defence <= 0 or _num(stats.get("enemySkillTime")) <= 0:
        return stats, defence, defence, "", None
    name = boss_hits.boss_name(stats)
    worst = boss_hits._worst()
    reads = boss_hits.real_readings(stats) if worst is not None and name == worst else [(name, stats)]
    best = None
    for preset_name, read in reads:
        if preset is not None and preset_name != preset:
            continue
        if preset_name not in bosses.HIT_EVERY or _num(read.get("enemySkillTime")) <= 0:
            continue
        on = {**read, "_onyou_source": True}
        strikes = sum(boss_hits.ailment_hits({**on, "_onyou_cadence": "strike"}, t)[0]
                      for t in objective.RECOVERY_DAMAGE_TYPES)
        uses = sum(boss_hits.ailment_hits({**on, "_onyou_cadence": "use"}, t)[0] for t in objective.RECOVERY_DAMAGE_TYPES)
        landed = objective.boss_taken(read)[1]
        if landed <= 0:
            continue
        scale = strikes / landed
        scaled = {**read, "enemySkillTime": _num(read["enemySkillTime"]) / scale if scale > 0 else 1e12}
        key = (mom_drain_parts(scaled)[0], uses)
        if best is None or key > best[0]:
            best = (key, preset_name, scaled, strikes, uses)
    if best is None:
        return stats, defence, defence, "", None
    _, preset, scaled, strikes, uses = best
    return scaled, min(uses, strikes), defence, (
        f"{'the worst real preset for it, ' if len(reads) > 1 else ''}{preset}: {strikes:.2f} landed strikes/s in "
        f"{min(uses, strikes):.2f} landed uses/s (its own cadence, red-flash hits avoided by moving out and 2 in 3 of the "
        f"rest dodged: the user's rulings 21 Nov, boss_hits.ailment_hits, LOW-MEDIUM; the defence cadence's "
        f"{defence:.2f} landed hits/s, every strike undodged, is the row)"), preset


def mom_ignite_presets(stats: dict) -> list[str]:
    """(R10 MODEL22) the presets mom_hit_reading may pick for `stats` (the worst case: every real one)."""
    from builder.search import bosses, boss_hits

    if MOM_MAPPING_PROFILE and _num(stats.get(MAPPING_KEY)) > 0:
        return [MAPPING_PRESET]
    name = boss_hits.boss_name(stats)
    worst = boss_hits._worst()
    names = list(bosses.REAL) if worst is not None and name == worst else [name]
    return [n for n in names if n in bosses.HIT_EVERY]


# (FIX3, U287; the manager's ruling of 26 Dec 2026, "ONE BOSS AT A TIME": each real boss is worked out whole, its hits AND its
# Ignites on you, and the worst of them counts) On the worst-case pinnacle the costs' reading took the boss whose HITS drain the most
# (for Life costs without Mind over Matter: the one that hits most often, whatever its hits do), and for Life its Ignites were the
# worst case's own, a mix no real boss has: they were read boss by boss only for a build with Mind over Matter. Now each pool that
# pays costs takes the real boss that leaves its casts the least, with that boss's own Ignites. The lowest pace over the pools is
# then the pace against the worst boss (the least over bosses of the least over pools is the least over both), so no pool mixes two
# bosses. POE2_ONE_BOSS=0: as before.
ONE_BOSS = os.environ.get("POE2_ONE_BOSS", "1") != "0"


def with_ignites(read: dict, ignites: dict, preset: str | None) -> dict:
    """`read` with the Ignites on you of `preset` ({preset: (Fire a second, Ignited share)}, build.boss_ignite_headline), where given."""
    from builder.search import objective

    own = (ignites or {}).get(preset)
    if own is None or objective.BOSS_IGNITE_PER_SECOND not in read:
        return read
    return {**read, objective.BOSS_IGNITE_PER_SECOND: own[0], objective.BOSS_IGNITED_SHARE: own[1]}


def worst_boss(stats: dict, ignites: dict, pool: str, income: float, cost: float) -> str | None:
    """(U287, the note above) the real boss that leaves the casts the least of `pool` ("Mana", "Life"): `income` a second before the
    boss's damage, `cost` one use's; None where one boss is asked for anyway (or the switch is off)."""
    from builder.search import objective

    names = mom_ignite_presets(stats) if ONE_BOSS else []
    if len(names) < 2:
        return None
    parts, best = mom_drain_parts if pool == "Mana" else life_drain_parts, None
    usual = objective.cost_recoup(stats, pool)[0]  # (what `income` holds of it: U423)
    for name in names:
        read, uses, _, how, _ = mom_hit_reading(stats, name)
        if not how:
            continue
        read = with_ignites(read, ignites, name)
        hit, steady = parts(read)
        back = income + objective.recoup(read, objective.boss_taken(read)[0], pool) - usual
        ignite, share = objective.boss_ignite_taken(read), min(max(_num(read.get(objective.BOSS_IGNITED_SHARE)), 0.0), 1.0)
        burst = ((steady * ignite / (ignite + objective.own_nonhit_loss(read)), share) if steady > 0 and ignite > 0 and 0 < share < 1
                 else None)
        left = back - mom_cost_drain(hit, back, cost, uses, steady, burst=burst)[0]
        if best is None or (left, -hit - steady, -uses) < best[0]:
            best = ((left, -hit - steady, -uses), name)
    return best[1] if best else None


# (R10 MODEL22; the manager 12 Dec 11:14 (a) / 11:56 (1): a mapping request's drain reads ITS OWN fight, never the
# pinnacle boss's) The MAPPING damage profile, for the cost cap's Mind over Matter drain on a request whose objective is
# "mapping" and that names no boss (MAPPING_KEY in the stats; Assumptions.cap_stats). No mapping profile existed (bosses.py,
# boss_hits.py and inner.boss_config hold the pinnacle presets only), so mapping requests read the pinnacle's hits. The
# profile, each part labelled:
# - the hit: PoB's own NON-BOSS enemy ("Is the enemy a Boss?: No", ConfigOptions.lua 1987-2007), from the game's monster
#   damage table: each of Physical / Fire / Cold / Lightning monsterDamageTable[level] x 1.5 x normalEnemyDPSMult (1 / 4.40,
#   Modules/Data.lua 295), Chaos that over 2.5 (HIGH that it is PoB's figure; MEDIUM that it is a map monster's average
#   hit: PoB's authors' calibration, one eighth of its pinnacle figure per type, Data.lua 297), all five in one hit (PoB's
#   "Average" damage type: each type weighted equally);
# - the level: the character's level (PoB's default enemy level) capped at 80, 1.0's highest map area level (the
#   manager 13:04 (3); MEDIUM-HIGH): MapTiers (1.0 export, snapshot-27339224) gives Waystone tier 1-16 = area level
#   65-80, the uber-boss map areas are 79-80 (WorldAreas), and poe2db's Waystones page lists the same 65-80 (12 Dec).
#   Lines that add monster levels ("Area has +1 to Monster Level", "Monsters have +1 Level": poe2db's Map Content,
#   read only in a summary: UNVERIFIED) aren't read (a level low there);
# - the pace: ONE monster hitting at PoB's 0.7 s (enemySpeed's placeholder; the build's Slows on the boss kept as a
#   ratio), every hit evaded / blocked / avoided as PoB rolls it, none red-flash, none dodged (no source gives a dodge share
#   for map monsters: the user's 2 in 3 is from pinnacle fights; it is the row). How many monsters hit at once while
#   mapping is the build's clear speed and the map's packs: NOT modelled (LOW: one monster; named for THE USER);
# - its Ignites on you: the boss_ailments_on_you reading at those hits, its burn scaled to the profile's Fire hit.
# PoB's own TakenHit fields are read at the pinnacle's hits (the boss config): scaled per type by the profile's hit over
# the one PoB was given (real_readings' linear rule: Armour against the smaller Physical hit understated, LOW-MEDIUM).
# The Ignite chance is read at the preset's Fire share of hits, not the profile's fifth (LOW). The defences of a
# mapping request still read the pinnacle (the floors' cautious side): a named gap.
# POE2_MOM_MAPPING_PROFILE=0: mapping requests read the boss's hits, as before.
MAPPING_KEY = "_mapping_level"
MAPPING_PRESET = "mapping"
MOM_MAPPING_PROFILE = os.environ.get("POE2_MOM_MAPPING_PROFILE", "1") != "0"
NORMAL_ENEMY_DPS_MULT = 1 / 4.40  # PoB Modules/Data.lua 295 data.misc.normalEnemyDPSMult
MAPPING_MAX_LEVEL = 80  # 1.0 MapTiers: Waystone tier 16 = area level 80 (the note above)
MAPPING_HIT_EVERY = 0.7  # PoB's enemySpeed placeholder (ConfigOptions.lua 1984: 700 ms)


@functools.lru_cache(maxsize=4)
def _monster_damage_table(path: str) -> tuple[float, ...]:
    text = Path(path).read_text(encoding="utf-8")
    m = re.search(r"data\.monsterDamageTable\s*=\s*\{([^}]*)\}", text)
    return tuple(float(v) for v in m.group(1).split(",") if v.strip()) if m else ()


def mapping_hits(level: float) -> dict[str, float]:
    """(R10 MODEL22, the note above) {type: the mapping profile's hit} at `level` (capped at MAPPING_MAX_LEVEL)."""
    from builder.pob import data10

    table = _monster_damage_table(str(data10.pob_data_file("Misc.lua")))
    if not table:
        return {}
    lv = int(min(max(round(level), 1), MAPPING_MAX_LEVEL, len(table)))
    hit = table[lv - 1] * 1.5 * NORMAL_ENEMY_DPS_MULT
    return {"Physical": hit, "Fire": hit, "Cold": hit, "Lightning": hit, "Chaos": hit / 2.5}


def mapping_hit_reading(stats: dict) -> tuple[dict, float, float, str]:
    """(R10 MODEL22) (stats whose objective.boss_taken lands the mapping profile's hits, landed hits a second, the
    pinnacle defence cadence's landed hits a second, how); (stats, ..., "") without MAPPING_KEY or the table."""
    from builder.search import bosses, boss_hits, objective, packs

    # (R10 MAP1: packs.py's note) the MAP PACKS, at the build's own clear: stats objective.prepare already rewrote read as
    # they are; others are rewritten here (the same function); the one-monster profile below only with the packs off
    # or no clear to read
    if packs.active(stats):
        read = stats if packs.APPLIED in stats else packs.with_map_packs(stats)
        if reading := read.get(packs.APPLIED):
            # (the defence floors read the same packs now, THE USER's "Use the mapping profile": one pace for both)
            land = objective.boss_taken(read)[1]
            return read, land, land, packs.describe(reading)
    defence = objective.boss_taken(stats)[1]
    level = _num(stats.get(MAPPING_KEY))
    hits = mapping_hits(level) if MOM_MAPPING_PROFILE and level > 0 else {}
    scored = _num(stats.get("enemySkillTime"))
    if not hits or defence <= 0 or scored <= 0:
        return stats, defence, defence, ""
    name = boss_hits.boss_name(stats)
    given = boss_hits.mean_hits(name)
    shares = boss_hits.type_shares(name)
    read = dict(stats)
    for t in objective.RECOVERY_DAMAGE_TYPES:
        if f"{t}TakenHit" in stats and given.get(t, 0) > 0 and shares.get(t, 0) > 0:
            # (the profile's hit over PoB's, and equal type weights over the preset's: boss_taken weights by shares)
            # (R10 MAP1, AUDIT91 A67-232: all five types in ONE hit, PoB's enemy, CalcDefence 2663; was x 1 / len(hits))
            read[f"{t}TakenHit"] = _num(stats[f"{t}TakenHit"]) * hits[t] / given[t] / shares[t]
        else:
            read[f"{t}TakenHit"] = 0.0
    slowed = scored / bosses.defence_hit_every(name)
    evade, block = boss_hits.evade_block(stats)
    landed = (1 - evade) * (1 - block) * boss_hits.hit_avoid_kept(stats) / (MAPPING_HIT_EVERY * slowed)
    share = boss_hits.land_share(stats)
    read["enemySkillTime"] = share / landed if landed > 0 else 1e12
    lv = int(min(max(round(level), 1), MAPPING_MAX_LEVEL))
    return read, landed, defence, (
        f"the MAPPING profile (LOW-MEDIUM): one level-{lv} monster, PoB's own non-boss enemy from the game's monster "
        f"damage table ({hits['Physical']:,.0f} a type, Chaos {hits['Chaos']:,.0f}), a hit every {MAPPING_HIT_EVERY:g} s"
        + (f" x{slowed:.2f} (your Slows)" if abs(slowed - 1) > 1e-9 else "")
        + f", {landed:.2f} landed hits/s (none dodged; how many monsters hit at once isn't modelled); the pinnacle's "
        f"{defence:.2f} landed hits/s is the row")


def mapping_ignite_scale(stats: dict) -> float:
    """(R10 MODEL22) the mapping profile's Fire hit over the one PoB was given (the Ignite burn's size), 1 without it."""
    from builder.search import boss_hits

    hits = mapping_hits(_num(stats.get(MAPPING_KEY))) if MOM_MAPPING_PROFILE and _num(stats.get(MAPPING_KEY)) > 0 else {}
    given = boss_hits.mean_hits(boss_hits.boss_name(stats)).get("Fire", 0.0)
    return hits["Fire"] / given if hits and given > 0 else 1.0


def es_hit_loss(stats: dict) -> float:
    """(MECHC95: BARKSKIN's note) the Energy Shield the boss's landed hits take a second (life_flows' Energy Shield part:
    each type's landed damage less its Energy Shield bypass), 0 without Energy Shield."""
    from builder.search import objective

    if _num(stats.get("EnergyShield")) <= 0:
        return 0.0
    taken, _, _ = objective.boss_taken(stats)
    return sum(value * (1 - min(max(_num(stats.get(f"{t}EnergyShieldBypass")), 0.0), 100.0) / 100)
               for t, value in taken.items())


def full_life_share(stats: dict) -> tuple[float, str]:
    """(share of the fight on Full Life, how). `stats`: PoB's outputs objective.RECOVERY_INPUTS names, Life,
    LifePerSecondCost, ChaosInoculation, with the search's added recovery fields."""
    from builder.search import objective

    if stats.get("ChaosInoculation") and _num(stats.get("ChaosInoculation")) > 0:
        return 1.0, "Chaos Inoculation: maximum Life 1, so PoB counts you on Full Life all fight"
    back, hit_life, cost, steady, parts = life_flows(stats)
    # (U820, an OVERCOUNT: "nothing takes Life off" beside a skill that Sacrifices it) each Sacrifice is a dip as a cost is
    given = objective.sacrifice_yields(stats, "Life")
    if given > 0:
        back, parts = back + given, [*parts, f"{given:,.1f}/s Sacrificed by your own skills"]
    dips = hit_life + cost + given
    if dips <= 0 and steady <= 0:
        return 1.0, "nothing takes Life off: no landed boss hit reaches Life, no Life cost or loss (on Full Life all fight)"
    net = back - steady
    if net <= 0:
        return 0.0, (f"{'; '.join(parts)}; your Life recovery ({back:,.1f}/s) doesn't outpace your own steady loss "
                     f"({steady:,.1f}/s): never back on Full Life")
    below = min(1.0, dips / net)
    return 1 - below, (f"{'; '.join(parts)}, refilled at {net:,.1f} Life/s"
                       + (f" (your {back:,.1f}/s recovery less {steady:,.1f}/s of your own steady loss)" if steady > 0
                          else "") + f": below full {below:.0%} of the fight, so on Full Life {1 - below:.0%} (MEDIUM)")


# A pool's whole refill rate (MECHC27; for COV-A's Force of Will, COV31's mana_missing_tens, which read PoB's
# ManaRegenRecovery alone: an OVERCOUNT of missing Mana for a build with Mana flasks, leech or recoup): what the recovery
# floor counts for the pool (objective.RECOVERY_POOLS: regeneration, leech after the boss's Leech resistance, on-hit, the
# search's flasks and recovery.FIELDS' sources), its recoup of the boss's landed hits and its gains on Block. Costs are
# not taken off (the caller counts its own spending). Energy Shield Recharge isn't in it (it waits for a delay: objective.
# es_recharge). `stats` as full_life_share's, with the search's added recovery fields (Build.added_stats).
def refill_rate(stats: dict, pool: str = "Mana") -> tuple[float, str]:
    """(the pool's recovery a second, how) for "Life", "Mana" or "EnergyShield"."""
    from builder.search import objective

    fields, _ = objective.RECOVERY_POOLS[pool]
    taken = objective.boss_taken(stats)[0]
    parts = {f: _num(stats.get(f)) for f in fields if _num(stats.get(f))}
    back, block = objective.recoup(stats, taken, pool), objective.on_block(stats, pool)
    total = sum(parts.values()) + back + block
    named = [f"{f} {v:,.1f}" for f, v in parts.items()] + ([f"recoup {back:,.1f}"] if back else []) + (
        [f"on Block {block:,.1f}"] if block else [])
    return total, f"{pool} refilled at {total:,.1f}/s ({', '.join(named) or 'no source'})"


# On Full Energy Shield (MECHC27; PATCH_CHECK MC-5): PoB's "Are you always on Full Energy Shield?" box
# (conditionFullEnergyShield, ConfigOptions 148) is never set, so Mysticism I / II's 30% / 40% increased Spell damage
# (sup_int.lua 7166-7208), "increased Spell Damage while on Full Energy Shield" and Dreamcatcher's lines counted never,
# and "increased Damage taken while on Full Energy Shield" never either. The share the same way as Full Life's: the boss's
# landed hits Energy Shield takes (all but PoB's EnergyShieldBypass share) as dips, refilled at ES's own recovery
# (regeneration, leech, on-hit, recoup, the added sources and Recharge at the share of the fight it runs between the
# boss's hits: objective.es_recharge), after any steady own loss on ES (objective.own_loss). No Energy Shield: the box
# stays off, as PoB has it (whether 0 of 0 counts as full in game: UNVERIFIED). MEDIUM.
def _es_flows(stats: dict) -> tuple[float, float, float, float]:
    """(the boss's landed hits on Energy Shield a second, its recovery a second, Recharge's part of it, your own steady
    loss on it a second): full_es_share's pieces."""
    from builder.search import objective

    taken, hits, _ = objective.boss_taken(stats)
    dips = objective.es_hit_loss(stats, taken, hits)  # (MISSING8, U100: a hit takes at most the pool, not its whole damage)
    fields, _ = objective.RECOVERY_POOLS["EnergyShield"]
    recharged = objective.es_recharge(stats, hits)[0]
    back = (sum(_num(stats.get(f)) for f in fields) + objective.recoup(stats, taken, "EnergyShield") + recharged
            + _num(stats.get(objective.ES_OFFERED)))  # (MISSING5: Self Sacrifice's, whole: how fast a dip fills again)
    return dips, back, recharged, objective.own_loss(stats)["EnergyShield"]


def full_es_share(stats: dict) -> tuple[float, str]:
    """(share of the fight on Full Energy Shield, how); stats as full_life_share's."""
    if _num(stats.get("EnergyShield")) <= 0:
        return 0.0, "no Energy Shield: the box stays off, as PoB has it (UNVERIFIED whether 0 of 0 counts as full)"
    if _num(stats.get(EVERLASTING_FIELD)) > 0:  # (MECHC36: Everlasting Sacrifice empties it the moment it's full)
        return 0.0, ("Everlasting Sacrifice: you Sacrifice all Energy Shield the moment it's full, so never on Full Energy "
                     "Shield for longer than an instant (without the shield: the share from your recovery)")
    if isinstance(stats.get(MYSTICISM_COST_KEY), tuple):  # (MECHC103, R10: Mysticism 1.0 pays a cast from it when full)
        cost, uses = stats[MYSTICISM_COST_KEY]
        share, how = full_es_share({k: v for k, v in stats.items() if k != MYSTICISM_COST_KEY})
        factor, cycle = mysticism_cycle(stats, cost, uses)
        return share * factor, f"{how}; {cycle}: on Full Energy Shield {share * factor:.0%} of the fight"
    dips, back, recharged, steady = _es_flows(stats)
    if dips <= 0 and steady <= 0:
        return 1.0, "no landed boss hit reaches Energy Shield and nothing of yours drains it: on Full Energy Shield all fight"
    net = back - steady
    if net <= 0:
        return 0.0, (f"{dips:,.1f} Energy Shield/s from the boss's landed hits; its recovery ({back:,.1f}/s, Recharge "
                     f"{recharged:,.1f}/s of it) doesn't outpace your own steady loss ({steady:,.1f}/s): never full again")
    below = min(1.0, dips / net)
    return 1 - below, (f"{dips:,.1f} Energy Shield/s from the boss's landed hits, refilled at {net:,.1f}/s (Recharge "
                       f"{recharged:,.1f}/s of it, at the share of the fight it runs between hits): below full {below:.0%} "
                       f"of the fight, so on Full Energy Shield {1 - below:.0%} (MEDIUM)")


def have_es_share(stats: dict) -> tuple[float, str]:
    """(POBAFIX3; POBA4C rank 791) (the share of the fight you have Energy Shield, how) for PoB's "Have Energy Shield"
    box, from full_es_share's flows: refilled faster than the boss's landed hits and your own losses take it, it never
    runs dry (the flows' reading: a single hit larger than the Energy Shield left isn't modelled, MEDIUM-LOW). Outpaced
    (AUDIT72 A67-93: no longer a flat 0, which gave "You have Unholy Might while you have no Energy Shield" all fight):
    the hits empty it, and recovery other than Recharge (regeneration, leech, recoup, the added sources, net of your
    own steady loss) puts some back at once, so it is above 0 nearly all fight; with Recharge its only recovery, it sits
    at 0 through Recharge's delay, so it is held the share of the fight Recharge runs (objective.es_recharge; a lower
    reading: a hit smaller than what's left doesn't empty it). MEDIUM-LOW. Before, on all fight whenever maximum Energy
    Shield was above 0 (an upper reading)."""
    if _num(stats.get("EnergyShield")) <= 0:
        return 0.0, "no Energy Shield"
    dips, back, recharged, steady = _es_flows(stats)
    if dips <= 0 and steady <= 0:
        return 1.0, "no landed boss hit reaches Energy Shield and nothing of yours drains it: Energy Shield all fight"
    if back - steady > dips:
        return 1.0, (f"{dips:,.1f} Energy Shield/s from the boss's landed hits, refilled at {back - steady:,.1f}/s after your own losses "
                     f"(Recharge {recharged:,.1f}/s of it): never runs dry (a single hit past what's left not modelled)")
    outpaced = (f"{dips:,.1f} Energy Shield/s from the boss's landed hits and {steady:,.1f}/s of your own losses outpace "
                f"its recovery ({back:,.1f}/s)")
    if (other := back - recharged - steady) > 0:
        return 1.0, (f"{outpaced}, but {other:,.1f}/s of it other than Recharge puts some back at once after each hit: "
                     f"Energy Shield above 0 nearly all fight (MEDIUM-LOW; the other reading, empty all fight after the "
                     f"opening, gives 'while you have no Energy Shield' lines such as Unholy Might all fight)")
    recharge = _num(stats.get("EnergyShieldRecharge"))
    running = min(max(recharged / recharge, 0.0), 1.0) if recharge > 0 else 0.0
    return running, (f"{outpaced}, and Recharge is its only recovery: at 0 through Recharge's delay after the hits, held "
                     f"the {running:.0%} of the fight Recharge runs (MEDIUM-LOW; a hit smaller than what's left doesn't "
                     f"empty it; the other reading, empty all fight, gives 'while you have no Energy Shield' lines such as "
                     f"Unholy Might all fight)")


# Everlasting Sacrifice (MECHC36; PATCH_CHECK MB-14), Mahuxotl's Machination's line. KeywordPopups EverlastingSacrifice:
# "When you reach full Energy Shield, Sacrifice all Energy Shield to gain +5% to all Maximum Resistances for 4 seconds";
# KeywordPopups Sacrifice: a loss that "does not count as taking damage" (so it doesn't hold Energy Shield Recharge off).
# (checked: the only Stats id with "everlasting", keystone_everlasting_sacrifice, is on one Mods row,
# UniqueEverlastingSacrifice1, no PassiveSkills / SoulCoreStats row, game 26650308; PoB-PoE2: Mahuxotl's Machination's
# {variant:2,3} line only, Data/Uniques/shield.lua 388; the patch notes name neither: no hit is not absence.) PoB sets
# Condition:EverlastingSacrifice from the line (ModCache 7404) but its "+5% to all maximum resistances" box
# (ConfigOptions 1612) is never set, and its hit pools count all the Energy Shield: an UNDERCOUNT of the resistances and an
# OVERCOUNT of the pools. Here, from the build's own Energy Shield flows (full_es_share's pieces): it refills from 0 at
# its recovery less the boss's landed hits on it and your own steady loss (g a second); with g > 0 a cycle lasts ES / g
# s, the buff (keystone_everlasting_sacrifice_resistance, Buff category: "Buffs on you expire slower" stretches it) is up
# min(1, 4 s x expiry / cycle) of the fight, and Energy Shield climbs from 0 to full each cycle, so a boss hit meets half
# of it on average (a linear refill, MEDIUM). With g <= 0 the opening Sacrifice (you start full) is never refilled: no
# buff after it, and no Energy Shield held (the fluid reading's edge; MEDIUM-LOW). The bridge (setEverlastingSacrifice)
# takes the Energy Shield not held out of every hit pool under PoB's condition, so a what-if without the shield keeps its
# full pool; the +5% goes on PoB as ElementalResistMax / ChaosResistMax BASE 5 x uptime under the same condition.
# Not counted: ES-based "while on Low / below half Energy Shield" lines other than Full Energy Shield (the Unleashed's
# bypass below half reads the pool from full: named).
EVERLASTING = re.compile(r"^Everlasting Sacrifice$", re.I)
EVERLASTING_FIELD = "EverlastingSacrifice"  # (the bridge's output: 1 with the line equipped)
EVERLASTING_SECONDS, EVERLASTING_RES = 4.0, 5.0


def everlasting_sacrifice(stats: dict, expiry: tuple[float, str] | None = None) -> tuple[float, float, str]:
    """(share of the fight the +5% maximum resistances are up, the share of maximum Energy Shield a boss hit meets on
    average, how). `stats` as full_es_share's; `expiry`: conditions.buff_expiry's (factor, how)."""
    es = _num(stats.get("EnergyShield"))
    if es <= 0:
        return 0.0, 1.0, ("no Energy Shield: never full, so never Sacrificed (UNVERIFIED whether 0 of 0 counts as full; "
                          "PoB's pools stand)")
    dips, back, recharged, steady = _es_flows(stats)
    factor, expiry_how = expiry or (1.0, "")
    seconds = EVERLASTING_SECONDS * factor
    gain = back - steady - dips
    flows = (f"Energy Shield recovers {back:,.1f}/s (Recharge {recharged:,.1f}/s of it, at the share of the fight it runs "
             f"between hits) against the boss's landed hits on it {dips:,.1f}/s"
             + (f" and your own steady loss {steady:,.1f}/s" if steady > 0 else ""))
    if gain <= 0:
        return 0.0, 0.0, (f"{flows}: after the opening Sacrifice (you start full) it never refills to full, so no buff "
                          f"after the first {seconds:g} s and no Energy Shield left to meet the boss's hits (the edge of "
                          "a steady-flow reading, MEDIUM-LOW; without the shield: PoB's full pool)")
    cycle = es / gain
    up = min(1.0, seconds / cycle)
    return up, 0.5, (f"{flows}: it refills from 0 to {es:,.0f} in {cycle:.1f} s, then is Sacrificed again; +5% to all "
                     f"maximum resistances for {seconds:.3g} s"
                     + (f" ({expiry_how})" if factor != 1.0 else "")
                     + f" of each cycle, up {up:.0%} of the fight; a boss hit meets half the Energy Shield on average "
                     "(a linear refill, MEDIUM)")


# Ghost Dance (MECHC27; PATCH_CHECK H1-9's rest): "Regenerate Energy Shield equal to 2% of your Evasion Rating per second
# if you have lost a Ghost Shroud Recently" (GhostDancePlayer: skill_base_ghost_dance_grants_%_evasion_as_es_regeneration_
# per_minute_if_have_lost_ghost_dance_shroud_recently 120; patch 0.5.0, the newest entry: "When Hit, lose a Ghost Shroud",
# a Shroud every 11.7-10.1 s at gem levels 4-20, at most 3, "Modifiers to Cooldown Recovery Rate also apply"). PoB has
# only its "Do you use Ghost Shrouds?" box and no regeneration (ConfigOptions 854; CalcPerform 978): an UNDERCOUNT
# before. Shrouds are lost to the boss's landed hits at the "when hit" benefit pace (boss_hits.gain_hits, h a second):
# with hits at least as fast as Shrouds come (g = 1 / interval), each new Shroud is lost at the next hit, so a loss every
# 1 / g s and "Recently" (4 s) covers min(1, 4 g) of the fight; with slower hits a Shroud is always waiting, so every hit
# is a loss and the share is 1 - e^(-4 h) (Poisson hits). ES a second = 2% x Evasion x that share. MEDIUM. The interval
# over the skill's Cooldown Recovery Rate (MECHC51, GEM31's route: "Modifiers to Cooldown Recovery Rate also apply";
# the bridge's activeSkills cooldownRecovery, PoB's rate multiplier; an UNDERCOUNT before). Not read: regeneration-rate
# modifiers on the amount (taken as written, as the other sources here).
GHOST_DANCE = "Ghost Dance"
GHOST_INTERVAL_STAT = "base_cooldown_modifiable_repeat_interval_ms"
GHOST_REGEN_STAT = "skill_base_ghost_dance_grants_%_evasion_as_es_regeneration_per_minute_if_have_lost_ghost_dance_shroud_recently"


# (MECHC61; GEM41's note, the manager's LOW item) Ghost Dance holds up to 3 Shrouds ("at most 3", GhostDancePlayer's
# ghost_dance_max_stacks 3). The two closed forms above (each Shroud lost at the next hit; a Shroud always waiting) are
# the ends; between them, and with the boss's hits bunched at random, the stock decides how many hits find a Shroud and
# how the losses spread over the fight. ghost_dance_share now averages it: a seeded simulation of Poisson landed hits
# against a Shroud every `interval` s, the share of time with a loss in the past `recently` s. MEDIUM. The closed forms
# are the rows. (MECHC62; RESEARCH60 R60-3, research/ghost-dance-timer-at-max-r60.md: what the timer does while 3 are
# held is UNVERIFIED, no source.) The headline takes it to PAUSE at 3 (the next Shroud a whole interval after the first
# loss from full: the LOWER reading, the defence lower-headline rule); a row takes it to run on (the Shroud due while
# full lost, the timer keeping its rhythm: the higher one; about 0.005 of share apart, 0.293 vs 0.297 at 10.1 s, 0.1
# hits/s).
GHOST_STOCK = 3


def ghost_dance_share(interval: float, hits: float, recently: float = 4.0, runs_on: bool = False,
                      most: int = GHOST_STOCK) -> float:
    """Share of the fight you've lost a Ghost Shroud in the past `recently` s: a Shroud every `interval` s (at most
    GHOST_STOCK held), landed hits `hits` a second (GHOST_STOCK's note: the timer paused at the maximum; `runs_on`, the
    row: it keeps running)."""
    if interval <= 0 or hits <= 0:
        return 0.0
    every, landed = round(interval, 3), round(hits, 4)
    if every <= 0 or landed <= 0:
        # (MISSING13, U272's hits a build lives through: a CRASH) a hit rate that rounds to 0 divided by zero in the simulation.
        # So rare a hit always finds a Shroud: the share is that of a hit in the past `recently` s
        return 1.0 - math.exp(-hits * recently)
    return _ghost_cover(every, landed, recently, runs_on=runs_on, most=most)


@number_cache(maxsize=512)
def _ghost_cover(interval: float, hits: float, recently: float, shrouds: int = 3000, runs_on: bool = False,
                 most: int = GHOST_STOCK) -> float:
    import random

    rng = random.Random(61)
    warm = 20 * interval
    end = warm + shrouds * interval
    stock, due, t, covered, last_end = most, (interval if runs_on else math.inf), 0.0, 0.0, warm
    while True:
        t += rng.expovariate(hits)
        if t >= end:
            break
        while due <= t:  # (the Shrouds made by now)
            stock = min(most, stock + 1)
            if stock >= most and not runs_on:
                due = math.inf  # (paused at the maximum)
            else:
                due += interval
        if stock <= 0:
            continue
        if stock >= most and not runs_on:
            due = t + interval  # (the timer starts again on the first loss from full)
        stock -= 1
        if t + recently > warm:
            start = max(t, last_end, warm)
            stop = min(t + recently, end)
            if stop > start:
                covered += stop - start
            last_end = max(last_end, t + recently)
    return min(1.0, covered / (end - warm))


def ghost_dance_income(income: Income, level_stats: dict, evasion: float, hits: float, hits_how: str,
                       recovery_rate: float = 1.0) -> None:
    """Ghost Dance's Energy Shield regeneration a second into EnergyShieldGhostDanceRegen. `recovery_rate`: the skill's
    Cooldown Recovery Rate multiplier (1 = none)."""
    interval = _num(level_stats.get(GHOST_INTERVAL_STAT)) / 1000 / (recovery_rate if recovery_rate > 0 else 1.0)
    pct = _num(level_stats.get(GHOST_REGEN_STAT)) / 60 or 2.0
    most = int(_num(level_stats.get("ghost_dance_max_stacks"))) or GHOST_STOCK  # (MISSING6, U96: its alternate quality, 4)
    share = ghost_dance_share(interval, hits, most=most)
    on = ghost_dance_share(interval, hits, runs_on=True, most=most)  # (MECHC62, R60-3: the row)
    income.add("EnergyShieldGhostDanceRegen", pct / 100 * max(evasion, 0.0) * share,
               f"Ghost Dance: {pct:g}% of {evasion:,.0f} Evasion as Energy Shield a second while a Shroud was lost in the "
               f"past 4 s, {share:.0%} of the fight (a Shroud every {interval:.1f} s, the timer taken to pause at "
               f"{most} Shrouds, UNVERIFIED; {hits_how}; MEDIUM; row, the timer running on at {most}: "
               f"{on:.1%} of the fight, {pct / 100 * max(evasion, 0.0) * on:,.1f}/s)")


# Time of Need (MECHC51; GEM31's route, an UNDERCOUNT: no model before, PoB maps only its alternate quality's Life
# Regeneration rate): "Blessing recovers {0} Life and removes Curses and Elemental Ailments", "{0} seconds between
# Blessings", "Modifiers to Cooldown Recovery Rate also apply to Blessing frequency" (time_of_need.csd; TimeOfNeedPlayer
# skill_time_of_need_gain_x_life 628 and base_cooldown_modifiable_repeat_interval_ms 8100 at level 20, PoB act_str.lua).
# Life a second = the Blessing's Life / (the interval over the skill's Cooldown Recovery Rate), as an on-event recovery
# (Life recovery-rate modifiers not applied, taken as written: PoB's own flat gains take none, CalcOffence 4539-4553;
# checked, MECHD23). Its removal of Curses and Elemental Ailments on you isn't
# counted here (the ailments-on-you readings keep their own removal rows; an undercount of avoidance, named).
TIME_OF_NEED = "Time of Need"
TIME_OF_NEED_LIFE = "skill_time_of_need_gain_x_life"


def time_of_need_income(income: Income, level_stats: dict, recovery_rate: float = 1.0) -> None:
    """Time of Need's Blessing Life a second into LifeOnEventRecovery."""
    interval = _num(level_stats.get(GHOST_INTERVAL_STAT)) / 1000 / (recovery_rate if recovery_rate > 0 else 1.0)
    life = _num(level_stats.get(TIME_OF_NEED_LIFE))
    if interval > 0 and life > 0:
        income.add("LifeOnEventRecovery", life / interval,
                   f"Time of Need: a Blessing of {life:,.0f} Life every {interval:.1f} s (its Cooldown Recovery "
                   f"x{recovery_rate:.2f}; MEDIUM)")


# Eldritch Empowerment's sacrifice (MECHC27; MECHB30's 7622977 models its 30% more Spell damage and left this for MECH-C:
# an OVERCOUNT of defence): "Sacrifice 5% of maximum Energy Shield when you Cast a Spell" (the Lich notable, PoB tree 0_5
# node 58932; "Sacrificing Energy Shield does not interrupt Recharge") takes casts x 5% x maximum ES a second off the ES
# pool, whether or not the sacrifice is fully made (a partial one takes what's there). A NEGATIVE recovery field
# (EnergyShieldSacrificed) the recovery floor nets off ES's recovery (objective.boss_recovery clamps each pool at 0).
# Casts: the main skill's when it is a Spell (as MECHB30's model counts them; other spells' and triggered casts aren't:
# an undercount of the drain, the trigger question UNVERIFIED as there). The pool's average level below its maximum (the
# EHP / maximum-hit floors read PoB's full pool) is SEARCH's objective: said in the report.
SACRIFICE_ES = re.compile(r"sacrifice (\d+(?:\.\d+)?)% of maximum energy shield when you cast a spell", re.I)


def sacrifice_income(income: Income, texts: list[str], casts: float, energy_shield: float, how: str) -> None:
    """Eldritch Empowerment's ES sacrificed a second into EnergyShieldSacrificed (negative)."""
    pct = sum(float(m.group(1)) for t in texts for m in SACRIFICE_ES.finditer(t))
    drain = pct / 100 * max(energy_shield, 0.0) * max(casts, 0.0)
    if drain > 0:
        income.rates["EnergyShieldSacrificed"] = -drain
        income.parts.append(f"Energy Shield sacrificed: {pct:g}% of {energy_shield:,.0f} a cast x {how}: "
                            f"-{drain:,.1f}/s (Eldritch Empowerment)")


# Pledge of Absolution under Way of the Stonefist (ITEMS30, an OVERCOUNT in 417489783): "Sacrifice 10% of maximum Energy
# Shield when you Attack" (game 27491293 and 27643583 HandWrapsUniqueAttacksSacrificeEnergyShield1, stat
# attacks_sacrifice_%_of_maximum_energy_shield 10; poe2db the same words): the same cost at every Attack you use, main skill
# and side skills (assumptions.skill_uses_typed). As above: the pool's lower average isn't read by the EHP floors.
ATTACK_SACRIFICE_ES = re.compile(rf"sacrifice {NUM}% of maximum energy shield when you attack\b", re.I)


def attack_sacrifice_income(income: Income, texts: list[str], attacks: float, energy_shield: float, how: str) -> None:
    """The Energy Shield sacrificed a second at each Attack, off EnergyShieldSacrificed (negative)."""
    pct = sum(float(m.group(1)) for t in texts for m in ATTACK_SACRIFICE_ES.finditer(t))
    drain = pct / 100 * max(energy_shield, 0.0) * max(attacks, 0.0)
    if drain > 0:
        income.rates["EnergyShieldSacrificed"] -= drain
        income.parts.append(f"Energy Shield sacrificed: {pct:g}% of {energy_shield:,.0f} an Attack x {how}: -{drain:,.1f}/s")


# Event Horizon (MECHC83; MECHC82's item 3, 9 NINJA1 carriers by their active tree: an OVERCOUNT of sustain, 0 before):
# "Lose 3% of maximum Life and Energy Shield when you use a Chaos Skill" (PoB tree 0_5 Event Horizon; PoB's ModCache 8526
# parses "Life BASE -3" with " and Energy Shield when you use a Chaos Skill" left over, so it applies none of it; no
# model read it: checked builder/ for "Chaos Skill" / "Event Horizon"). A loss, not a cost or damage: Life and Energy
# Shield lost a second = N% x the pool x your Chaos skill uses a second, into LifeSacrificed / EnergyShieldSacrificed
# (the sustain and recovery floors net them off). The uses are the build's own (assumptions.chaos_skill_uses): the main
# skill when it has the Chaos skill type (ActiveSkillType Chaos) at its share of the fight, and every other enabled
# non-support Chaos skill at its own use rate (conditions.skill_use_rate: cooldown, duration or the search's chosen
# press, else 0); triggered skills excluded (KeywordPopups Trigger: "Triggering a Skill does not count as using it").
CHAOS_USE_LOSS = re.compile(rf"lose {NUM}% of maximum life and energy shield when you use a chaos skill", re.I)


def chaos_use_loss_income(income: Income, texts: list[str], life: float, energy_shield: float, uses: float,
                          how: str) -> None:
    """Event Horizon's Life and ES lost a second into LifeSacrificed / EnergyShieldSacrificed (negative; the note
    above). `uses`: the build's Chaos skill uses a second (`how` says which)."""
    pct = sum(float(m.group(1)) for t in texts for m in CHAOS_USE_LOSS.finditer(t))
    if pct <= 0:
        return
    life_loss = pct / 100 * max(life, 0.0) * max(uses, 0.0)
    es_loss = pct / 100 * max(energy_shield, 0.0) * max(uses, 0.0)
    if life_loss > 0:
        income.rates["LifeSacrificed"] -= life_loss
    if es_loss > 0:
        income.rates["EnergyShieldSacrificed"] -= es_loss
    income.parts.append(f"Life and Energy Shield lost on Chaos skill use (Event Horizon): {pct:g}% a use x {how}: "
                        f"Life -{life_loss:,.1f}/s, Energy Shield -{es_loss:,.1f}/s")


# Demon Form (MECHC28; PATCH_CHECK S2-4 / K1-o4): "You gain Demonflame every second you remain in demon form, causing your
# Life to be lost at an ever-increasing rate. Maximum 10 Demonflame. Revert to human form if you reach 1 Life, use a Skill
# that isn't a Spell, or reactivate this Skill" (PoB other.lua DemonFormPlayer; 0.2.0: "a maximum Demonflame of 10
# (previously uncapped). You now lose a flat amount of Life per second per Demonflame"; 0.3.0: "3% more Spell Damage per
# Demonflame"; Mastered Darkness: "Demonflame has no maximum", 0.2.0; grep_notes --history "Demon Form", newest 0.4.0, a
# Second Wind fix). Its cooldown doesn't tick in the form (demon_transformation_cooldown_does_not_tick), so a stint ends,
# then the cooldown runs. PoB keeps you in the form all fight at its placeholder 10 Demonflame (ConfigOptions 356-361,
# ConfigTab 1186) and nets the 10 stacks' Life loss into LifeRegenRecovery (CalcDefence 1746-1752).
DEMON_STEP = 0.05  # (s: the integration step)
DEMON_HORIZON = 900.0  # (s: a stint this long is taken as kept all fight)


def demon_form_cycle(life: float, net: float, per_stack: float, cap: float | None, cooldown: float,
                     limit: float = math.inf) -> tuple[float, float, float, str]:
    """(share of the fight in the form, average Demonflame while in it, seconds a stint, how) for a pool of `life`
    maximum Life gaining `net` Life a second out of the form (recovery less the boss's landed hits, costs and the
    build's own steady loss), losing `per_stack` Life a second per Demonflame (one gained each whole second in the form,
    at most `cap`; None: no maximum). A stint ends at 1 Life (the game reverts you) or at `limit` s (a non-Spell skill
    pressed then); the cooldown then runs out of the form, Life refilling at `net` (capped at full), and you enter again
    as it ends (the minimum of 2 Life to enter). The cycle repeats: the steady one is counted (entered at the Life the
    cooldown refills), not the first from full Life."""
    if life < 2 or per_stack <= 0:
        return 0.0, 0.0, 0.0, "under 2 maximum Life: Demon Form can't be entered" if life < 2 else "no Life loss read"
    if cap is not None and net >= per_stack * cap and limit == math.inf:
        return 1.0, float(cap), math.inf, (f"your {net:,.1f} Life/s outpaces the {per_stack * cap:,.1f}/s the "
                                           f"{cap:g} Demonflame take: kept in the form all fight")
    entry = life if net * cooldown >= life - 1 else max(1.0, 1.0 + max(net, 0.0) * cooldown)
    if entry < 2:
        return 0.0, 0.0, 0.0, (f"Life doesn't refill between stints ({net:,.1f}/s out of the form): "
                               "Demon Form can't be kept up")
    held, t, area = entry, 0.0, 0.0
    while held > 1 and t < min(limit, DEMON_HORIZON):
        stacks = math.floor(t + 1e-9)
        stacks = min(stacks, cap) if cap is not None else stacks
        held = min(life, held + (net - per_stack * stacks) * DEMON_STEP)
        area += stacks * DEMON_STEP
        t += DEMON_STEP
    if t >= DEMON_HORIZON:
        return 1.0, area / t, math.inf, f"kept {DEMON_HORIZON:g} s or more: in the form all fight"
    end = "you reach 1 Life and revert" if held <= 1 else f"a non-Spell skill pressed every {limit:.1f} s reverts you"
    share = t / (t + cooldown)
    return share, area / t if t else 0.0, t, (
        f"a stint of {t:.1f} s from {entry:,.0f} Life ({end}), then the {cooldown:g} s cooldown out of the form "
        f"(Life back at {net:,.1f}/s): in the form {share:.0%} of the fight at {area / t if t else 0:.1f} Demonflame on "
        f"average")


# Demon Form at the fight's start (BANK2; AUDIT47 A47-15, the manager's 30 Nov ruling 3: walk-in plays count). Entering
# the form is self-driven (no target needed): a player enters it in the boss's arrival gap, after the load, at full Life,
# and gains a Demonflame each whole second in it, losing per_stack Life a second per Demonflame (as demon_form_cycle), so
# the fight opens at min(cap, the whole seconds of the gap) Demonflame (stopped earlier where the Life runs out: the form
# reverts at 1 Life). The worst case takes the SHORTEST game-paced gap (ruling 4: what is built in the gap), the King's
# ~2 s. A start value for RAMP2's real-fight average (the steady stint is still the headline here); entered at the first
# targetable moment instead, it opens at 0 (the row).
def demon_form_start(life: float, net: float, per_stack: float, cap: float | None, walk: float) -> tuple[float, float, str]:
    """(Demonflame at the boss's first targetable moment, Life then, how) entering the form `walk` s before it (the
    note above)."""
    if life < 2 or per_stack <= 0 or walk <= 0:
        return 0.0, life, "not entered before the boss (no gap, or the form can't be entered)"
    held, t = life, 0.0
    while t < walk - 1e-9:
        stacks = math.floor(t + 1e-9)
        stacks = min(stacks, cap) if cap is not None else stacks
        step = min(DEMON_STEP, walk - t)
        held = min(life, held + (net - per_stack * stacks) * step)
        t += step
        if held <= 1:
            return 0.0, 1.0, f"entered {walk:g} s before the boss, it reverts at 1 Life first: 0 Demonflame at the boss"
    stacks = math.floor(walk + 1e-9)
    stacks = min(stacks, cap) if cap is not None else stacks
    return float(stacks), held, (f"entered {walk:g} s before the boss is targetable (after the load): {stacks:g} "
                                 f"Demonflame at the fight's start, {held:,.0f} Life left")


# Temporal Rift's reset (MECHC29; the manager, 15 Nov 13:14, from GEM12: "Temporal Rift resets Life, Mana and Energy
# Shield to their values 4 s ago (16 snapshots x 250 ms) ... a recovery effect for your recovery floors: model it with its
# cooldown and the build's use rate (no flat rate)"). The game (ActiveSkills temporal_rift): "Cast the Spell to return to
# the oldest afterimage, teleporting to that location and resetting your Life, Mana and Energy Shield to the values they
# had at the time"; PoB other.lua: temporal_rift_snapshot_interval 250 (the 16 snapshots: the manager's / GEM12's number,
# 4 s = assumptions.PHASED_DELAY); 0.3.0 fixed the reset of overcapped pools; 0.5.0 cast time 0.1 s (grep_notes --history,
# 0.5.0 the newest). In the steady fight a pool whose recovery keeps up with what takes it sits full, now and 4 s ago:
# the reset gives nothing. A pool losing a net d a second is d x 4 s lower than 4 s ago, so each use gives that back:
# used u times a second it cancels min(1, 4 s x u) of the net drain (uses on its cooldown are periodic). The net drains:
# Life's from life_flows (the boss's landed hits after Energy Shield, Life costs, the build's own loss, against Life's
# recovery); Mana's costs (and Mind over Matter's share of hits) against refill_rate; Energy Shield's share of the hits
# against its recovery and Recharge. Timing a use right after a big hit (more than the steady drift) isn't counted (an
# undercount, labelled); nor is a reset that lowers a pool that rose (the player presses it when it helps).
RIFT_SECONDS = 4.0


def rift_income(income: Income, stats: dict, uses: float, how: str) -> None:
    """Temporal Rift's reset as LifeRiftRecovery / ManaRiftRecovery / EnergyShieldRiftRecovery (comment above). `stats`:
    PoB's recovery outputs (objective.RECOVERY_INPUTS, Life, LifePerSecondCost, EnergyShield) with the search's added
    recovery fields; `uses`: Temporal Rift's uses a second."""
    from builder.search import objective

    share = min(1.0, RIFT_SECONDS * max(uses, 0.0))
    if share <= 0:
        return
    back, hit_life, cost, steady, _ = life_flows(stats)
    life = hit_life + cost + steady - back
    taken, hits, _ = objective.boss_taken(stats)
    es_in = 0.0
    if _num(stats.get("EnergyShield")) > 0:
        es_in = sum(v * (1 - min(max(_num(stats.get(f"{t}EnergyShieldBypass")), 0.0), 100.0) / 100) for t, v in taken.items())
    es = es_in - refill_rate(stats, "EnergyShield")[0] - (objective.es_recharge(stats, hits)[0] if es_in > 0 else 0.0)
    # (GGG5; MODEL14's note via the manager 11:12, an OVERCOUNT) Mind over Matter takes Mana only from what passes Energy
    # Shield (PoB's order, CalcDefence 588-620): the ONE shared reading, recovery.mom_mana_drain (MODEL13 5e0b8625c's
    # hunk, taken here as is). Before: MoM x every landed hit, so the drain the reset refunds counted hits ES had taken.
    mana = (max(_num(stats.get("ManaPerSecondCost")), 0.0) + mom_mana_drain(stats)[0]
            - refill_rate(stats, "Mana")[0])
    # (GGG4, bt10 probes POE2T20474 / 20475; the manager 10:12) a reset puts a pool back to its value 4 s ago, so ONE use
    # gives back at most the whole pool (it can't be lower than empty now, nor higher than full then): at most
    # uses x the pool's maximum a second. Without this bound a drain far beyond the pool (bt10: Mind over Matter 100%,
    # the boss's hits ~3,111 Mana/s against 1,405 Mana) came back at 78%: 2,494 Mana/s and 2,501 ES/s on a 5.12 s
    # cooldown (the true ceiling: 274 and 342), which lifted Comet's Mana cap (x0.365 -> none, DPS 851 -> 2,330).
    tops = {"Life": stats.get("Life"),
            "Mana": stats.get("ManaUnreserved") if stats.get("ManaUnreserved") is not None else stats.get("Mana"),
            "EnergyShield": stats.get("EnergyShield")}
    for pool, drain in (("Life", life), ("Mana", mana), ("EnergyShield", es)):
        if drain > 0:
            if tops[pool] is None:  # (the pool's size not read: no ceiling, as before)
                tops[pool] = math.inf
            tops[pool] = _num(tops[pool]) if tops[pool] != math.inf else math.inf
            ceiling = max(uses, 0.0) * tops[pool]
            back_rate = min(share * drain, ceiling)
            capped = (f"; capped at one full {pool} pool ({tops[pool]:,.0f}) a use: {ceiling:,.1f}/s"
                      if back_rate < share * drain else "")
            income.add(f"{pool}RiftRecovery", back_rate,
                       f"Temporal Rift ({how}): {share:.0%} of {pool}'s net loss of {drain:,.1f}/s back (reset to {RIFT_SECONDS:g} "
                       f"s ago){capped}")


# Heavy Stun on you (MECHC30; MECHC29's "Item 4"; RESEARCH #59, parry-player-heavy-stun.md). The rules (KeywordPopups
# HeavyStunPlayer, build 26476662): players "can receive Heavy Stun buildup where specifically mentioned while taking
# specific actions (such as raising their Shield, Parrying with a Buckler ...). A player's stun bar only empties when they
# are not taking these actions or Heavily Stunned. While Heavily Stunned players cannot Block, Deflect or Evade." The
# skills whose descriptions mention it: Raise Shield, Resonating Shield (its channel raises the shield and Blocks all
# Blockable hits), Parry, Refutation, Runic Reprieve (ActiveSkills); the five carrying active_skill_does_not_decay_heavy_
# stun_during_action and active_skill_heavy_stun_decay_after_action_delay_ms 2000 are ShieldBlockPlayer,
# ResonatingShieldPlayer, ParryPlayer, HazardousHoldoutPlayer and RunicReprievePlayer (GrantedEffectStatSets). After the
# action the bar waits 2 s, then empties 50% of the bar a second (PoB Data/Misc.lua 207-208 characterConstants, exported
# from the game: poise_decay_delay_ms 2000, poise_decay_%_per_second 50). A player Heavy Stun lasts 3 s (0.2.0 "Heavy Stun
# duration on players is now 3 seconds"; PoB characterConstants base_heavy_stun_duration_ms 3000; --history "Heavy Stun":
# no later change, newest 0.5.1). Buildup per hit (no published formula: poe2wiki and poe2db describe it only as "based on
# the damage of the hit" against the Stun Threshold, MECHC30's search): the game's own constant HeavyStunDamageScalePlayer
# 0.65 (PoB Data/Misc.lua 52, gameConstants exported from GameConstants.dat; the monster twin HeavyStunDamageScale 0.58 is
# what PoB's CalcOffence 5575 multiplies a hit's damage / the target's poise threshold by), so a hit fills 0.65 x its
# damage / your Stun Threshold of the bar (the factor sourced, its use as PoB's monster formula MEDIUM), the boss's
# Physical x2 and its Melee x1.33 (KeywordPopups Stun; recovery.stuns_taken's constants and bosses.melee_share), at each
# type's full hit size after mitigation (PoB's {Type}TakenHit; one type per hit, as stuns_taken: LOW). Evasion "instead
# grants an equal chance to avoid this Heavy Stun buildup" (Raise Shield's and Parry's descriptions; 0.2.0's note).
# Threshold: PoB's StunThreshold (Life, or ES / Mana with their keystones, plus its lines), x0.6 while parrying (ParryPlayer
# stun_threshold_+%_final_while_performing_action -40: very likely 0.3.1's "Reduced the Heavy Stun buildup a player gains
# when Parrying a hit by approximately 30%" itself, as 1/0.6 against 1/0.4 is 33% less, so no extra x0.7: UNVERIFIED which),
# x2 with "Double Stun Threshold while Shield is Raised" (Dionadair) while the shield is raised, x(1 + 30%) with Unbreakable
# (support_stability_heavy_stun_threshold_+%_final_while_performing_action 30) and x(1 + 50%) with Steadfast I / II while
# channelling (support_steadfast_stun_threshold_+%_final_while_channelling 50): PoB maps neither support stat (checked:
# grep of PoB's src finds them only in StatDescriptions and Steadfast's gem data, no SkillStatMap entry), and
# "N% increased Stun Threshold while Parrying" (jewels) as x(1 + N%) (in game it adds to your other increases: a slightly
# high threshold, MEDIUM). Decay modifiers (Defender's Resolve, the Amanamu shield suffix, Resolute Reprisal: all faster)
# change nothing below: a channel never decays, and 5 s between parries already empties the bar at the base rate.
# Not counted yet (named in the notes): Refutation's blocks during its buff, Raise Shield taps, Runic Reprieve's channel,
# Hazardous Holdout. Block and Evasion while channelling: assumptions.heavy_stunned_self.
# (MECHC103, R10, 1.0.0 line 279; MECH148's charge side: conditions.BITING_GALE) The Biting Gale's DEFENCE side: "Deflect
# all Hits you take while you have Endurance Charges". Each landing boss hit takes a charge (MECH148), so a hit is
# deflected when it finds one: the share of the item's spends that find a charge, conditions._charges_held's "share of
# their uses that find a charge" (= build.charge_flow's consumed / build.charge_wanted's sum, the same for every
# consumer: MEDIUM-LOW, as MECH148's side). PoB gets it as MECHC103_DEFLECT_ALL_SHARE (engine/bridge.lua
# installBitingGaleDeflect: Deflect chance = share x 100% + the rest x PoB's own). Its "-10% to Amount of Damage Prevented
# by Deflection" is PoB's (ModParser 370, DeflectEffect). The boss's adds' hits aren't counted (MECH148's note). Text from
# the notes (RE-CHECK at 1.0). 0.5 rules: none (Kingsguard's 0.5 lines are PoB's).
BITING_GALE_DEFLECT = re.compile(r"^Deflect all Hits you take while you have Endurance Charges\.?$", re.I)
DEFLECT_ALL_SHARE = "MECHC103_DEFLECT_ALL_SHARE"


def biting_gale_deflect(texts: list[str], flow: tuple | None, wanted: dict | None) -> tuple[list[dict], list[dict]]:
    """(PoB mods, rows) for The Biting Gale's Deflect-all line (the note above); ([], []) under 0.5 or without it."""
    from builder import rules10
    from builder.search import models

    if not rules10.on() or not any(BITING_GALE_DEFLECT.match(t.strip()) for t in texts):
        return [], []
    spent = sum(_num(u) for u in (wanted or {}).values())
    consumed = _num((flow or (0.0,))[0])
    share = min(1.0, consumed / spent) if spent > 0 else 0.0
    mods = [models.raw_mod(DEFLECT_ALL_SHARE, "BASE", 100 * share, tag="BitingGale10")] if share > 0 else []
    how = (f"{share:.0%} of the landing hits find an Endurance Charge ({consumed:.2f} of the {spent:.2f} charges a second "
           f"wanted are there: {(flow or (0, ''))[1]})" if spent > 0 else
           "no Endurance Charge spending read, so the held share isn't known: 0 (no flat guess)")
    return mods, [{"label": "The Biting Gale: every Hit Deflected while you hold an Endurance Charge (1.0)*",
                   "value": f"{share:.0%} of the boss's landing hits Deflected",
                   "basis": (f"1.0.0 line 279; {how}; each such hit takes a charge (MECH148's side); the rest use PoB's "
                             "own Deflect chance; 10% less damage prevented by Deflection (PoB's DeflectEffect)"),
                   "confidence": "MEDIUM-LOW (RE-CHECK at 1.0)",
                   "play": ("hold Endurance Charges: each deflected hit takes one (without them: your own Deflect chance "
                            "only)")}]


HEAVY_STUN_SCALE_PLAYER = 0.65
PLAYER_HEAVY_STUN_SECONDS = 3.0
HEAVY_DECAY_DELAY, HEAVY_DECAY_PER_SECOND = 2.0, 0.5
PARRY_STUN_THRESHOLD = 0.6
# (PARSE14) 1.0 words it "Stun Threshold is Doubled while Blocking" (UniqueDoubleStunThresholdWhileActiveBlock1, overlay
# ModItemExclusive 2289; stat local_shield_double_stun_threshold_while_active_blocking: "Blocking" is Active Blocking,
# the raised shield; also SoulCore Legacy of Dionadair, Shield; MECHR18's unread row 179): 0 before (an UNDERCOUNT).
RAISED_DOUBLE = re.compile(r"^(?:double stun threshold while shield is raised|stun threshold is doubled while blocking)$",
                           re.I)
PARRY_THRESHOLD_INC = re.compile(rf"^{NUM}% increased stun threshold while parrying$", re.I)
UNBREAKABLE_HEAVY = "support_stability_heavy_stun_threshold_+%_final_while_performing_action"
STEADFAST_CHANNEL = "support_steadfast_stun_threshold_+%_final_while_channelling"
# (COV70; the coverage ranking's gem-stat "damage" slice, "PoB never reads this stat") Styrn's Mountain (SupportStyrnsMountain,
# requireSkillTypes ActiveBlock: Raise Shield, Resonating Shield): "{0}% more Stun Threshold for Heavy Stuns while using
# Supported Skills" (constant 50), the same wording as Unbreakable's, so read the same way: x(1 + 50%) on the Heavy Stun
# threshold of the supported action (Raise Shield taps: raised_tap_stun_of; a Resonating Shield channel: channel_stun_of).
# PoB maps it nowhere (other.lua 17829 group only; no SkillStatMap entry). Its other line (more melee damage after a
# Block) is a separate stat, not read here.
KNIGHTS_LEGACY_HEAVY = "support_knights_legacy_heavy_stun_threshold_+%_final_while_performing_action"
HEAVY_STUN_SUPPORT_STATS = (UNBREAKABLE_HEAVY, STEADFAST_CHANNEL, KNIGHTS_LEGACY_HEAVY)
ACTIVE_BLOCK_CHANNELS = frozenset({"Resonating Shield"})  # a main skill that holds the shield raised all fight
HEAVY_STUN_FIELDS = (*(f"{t}TakenHit" for t in ("Physical", "Fire", "Cold", "Lightning", "Chaos")), "StunThreshold",
                     "EvadeChance", "enemySkillTime",
                     "Armour", "PhysicalDamageReduction", "PhysicalDamageReductionMax")  # (boss_hits.BIGGEST_FIELDS)


def _biggest_row(stats: dict, read, show) -> str:
    """'; <the biggest-hit row>' (MECHC32; the manager's 03:28 ruling) when reading the build's stats with every hit at its
    type's biggest ordinary hit (boss_hits.biggest_reading) moves the figure `read` gives; "" otherwise."""
    from builder.search import boss_hits

    big = boss_hits.biggest_reading(stats)
    if big is None:
        return ""
    head, worse = show(read(stats)), show(read(big))
    return f"; {boss_hits.BIGGEST_LABEL}: {worse}" if worse != head else ""


# (MECHD33; the per-hit readers' gap after cd569b9cf, the manager 10 Dec 11:22 (3): "Physical taken as an element
# UNDERSTATES stun") Heavy Stun reads each boss hit as its own event, so it needs the hit of each SOURCE type: PoB's
# {Type}TakenHit holds every source's moved part (CalcDefence 2390-2440; boss_hits.taken_weights' note), and reading each
# destination type as its own hit at the destination's share put Physical moved into Fire at Fire's share of the boss's
# hits (often small), its x2 Physical weight on the part still Physical only. Now a hit of source type s (share w_s, hit
# size E_s, config_vars) deals sum over d of E_s x shift[s][d] / 100 x kept_d on you, kept_d = TakenHit_d /
# sum over s' of E_s' x shift[s'][d] / 100 (d's mitigation, takenFlat and impale folded in), each part x2 where d is
# Physical (the stun weight by the type TAKEN, as PoB's TakenHit reads it). With no shift the same as before.
def shifted_hit_sizes(stats: dict) -> list[tuple[str, float, float]]:
    """[(source type, its share of the boss's hits, its hit's stun-weighted damage after mitigation)] (the note above)."""
    from builder.search import boss_hits

    name = boss_hits.boss_name(stats)
    shares = boss_hits.type_shares(name)
    # (MECHD33 turn 4: each part x its share not avoided, boss_hits' avoidance note)
    kept = boss_hits.type_avoid_kept(stats)
    weight = {t: (PHYSICAL_STUN_MORE if t == "Physical" else 1.0) * kept[t] for t in boss_hits.TYPES}
    parts = boss_hits.type_parts(stats)
    if parts is None:
        return [(t, w, max(_num(stats.get(f"{t}TakenHit")), 0.0) * weight[t]) for t, w in shares.items()]
    return [(s, w, sum(parts[s][d] * weight[d] for d in boss_hits.TYPES)) for s, w in shares.items()]


# (MECHD33 turn 4; the manager 10 Dec 11:44 (1)) Light Stun reads one hit as one event too (KeywordPopups LightStun: the
# chance by the Hit's damage against the Stun Threshold; PoB's SelfStunChance sums the whole hit by the type taken, Physical
# weighted, CalcDefence 2836), so its sizes are each SOURCE type's whole hit (shifted_hit_sizes), the Physical source's x2
# taken back off (stuns_taken_base weights the Physical one x2 itself): with no shift, PoB's {Type}TakenHit exactly.
def light_stun_sizes(stats: dict, deflect: float = 1.0) -> dict[str, float]:
    """{source type: its whole hit after mitigation, in stuns_taken_base's units} x `deflect` (the note above)."""
    from builder.search import boss_hits

    from builder.search import packs

    if packs.all_types_hit(stats):  # (R10 MAP2: a map hit Stuns at its whole size, every type in it: its Physical
        # part at PHYSICAL_STUN_MORE, the others once; stated per type so stuns_taken_base's Physical factor nets out)
        whole = sum(max(_num(stats.get(f"{t}TakenHit")), 0.0) * (PHYSICAL_STUN_MORE if t == "Physical" else 1.0)
                    for t in boss_hits.TYPES)
        return {t: whole / (PHYSICAL_STUN_MORE if t == "Physical" else 1.0) * deflect for t in boss_hits.TYPES}
    if boss_hits.shift_table(stats) is None:
        kept = boss_hits.type_avoid_kept(stats)  # (MECHD33 turn 4: each type x its share not avoided)
        return {t: max(_num(stats.get(f"{t}TakenHit")), 0.0) * kept[t] * deflect for t in boss_hits.TYPES}
    return {s: size / (PHYSICAL_STUN_MORE if s == "Physical" else 1.0) * deflect
            for s, _, size in shifted_hit_sizes(stats)}


def heavy_buildups(stats: dict, scale: float = 1.0) -> tuple[list[tuple[float, float]], str]:
    """([(share of the boss's hits, bars of Heavy Stun buildup one such blocked hit gives)], how) against PoB's
    StunThreshold x `scale` (the action's own threshold multipliers)."""
    from builder.search import boss_hits, bosses

    threshold = _num(stats.get("StunThreshold")) * scale
    if threshold <= 0:
        return [], "no Stun Threshold read"
    melee_of = getattr(bosses, "melee_share", None)
    melee, _ = melee_of(stats) if melee_of is not None else (0.0, "")
    melee = min(max(melee, 0.0), 1.0)
    out, parts = [], []
    whole = boss_hits.hit_avoid_kept(stats)  # (MECHD33 turn 4: an avoided hit deals no damage, so builds no Stun)
    for t, w, size in shifted_hit_sizes(stats):
        if w <= 0 or size <= 0:
            continue
        w *= whole
        bars = HEAVY_STUN_SCALE_PLAYER * size / threshold
        out += [(w * melee, bars * MONSTER_MELEE_STUN_MORE), (w * (1 - melee), bars)]
        parts.append(f"{t} {w:.0%} of hits, {bars:.0%} of the bar ({bars * MONSTER_MELEE_STUN_MORE:.0%} if Melee)")
    return [(w, b) for w, b in out if w > 0], (
        f"{'; '.join(parts) or 'no damaging hit'}: 0.65 (the game's HeavyStunDamageScalePlayer) x the hit after mitigation / "
        f"Stun Threshold {threshold:,.0f}, a monster's Physical x2, its Melee x1.33 on {melee:.0%} of hits")


# (PARSE21 r4; the manager 19 Dec 07:31 (2)) The bar fills from the boss's own hits, not from one average: before, the
# blocked hits needed were ceil(1 / mean) over heavy_buildups' per-TYPE average hits (each type as a separate hit, a skill
# dealing two types split in two). With a mix of small and large hits one big hit fills the bar where small ones don't,
# and two types in one skill land as one hit. Now: the preset's damaging skills (boss_hits.skill_hits, nukes and
# red-flash hits left out: those aren't blocked), each counted once (as boss_hits.mean_hits, LOW: no use rates); a
# skill's hit is its types' parts summed, each part at the bar share heavy_buildups gives that type's average hit (PoB's
# mitigated average, shifts and avoidance kept) x the part's raw size over the type's average (mean_hits); the Melee
# share x1.33 as before. The blocked hits to fill the bar are then the exact expectation over that mix (hits_to_fill: a
# renewal over the bar in 1/2000 steps; a hit avoided builds nothing). No skill list (the worst-case pinnacle's
# composite): the old per-type list, said.
FILL_GRID = 2000


def skill_heavy_buildups(stats: dict, scale: float = 1.0) -> tuple[list[tuple[float, float]], str] | None:
    """([(share of the boss's blockable hits, bars one such blocked hit gives)], how) from the preset's skill list, or
    None without one (the note above)."""
    from builder.search import boss_hits, bosses

    threshold = _num(stats.get("StunThreshold")) * scale
    name = boss_hits.boss_name(stats)
    rows = [r for r in boss_hits.skill_hits(name) if not r.get("nuke") and not r.get("red")]
    if threshold <= 0 or not rows:
        return None
    means = boss_hits.mean_hits(name)
    bars_of = {t: HEAVY_STUN_SCALE_PLAYER * size / threshold for t, w, size in shifted_hit_sizes(stats) if size > 0}
    melee_of = getattr(bosses, "melee_share", None)
    melee, _ = melee_of(stats) if melee_of is not None else (0.0, "")
    melee = min(max(melee, 0.0), 1.0)
    whole = boss_hits.hit_avoid_kept(stats)
    out, sizes = [], []
    for row in rows:
        bars = sum(bars_of.get(kind, 0.0) * raw * boss_hits.part_factor(kind, origin) / means[kind]
                   for kind, (raw, origin) in row["hit"].items() if _num(means.get(kind)) > 0)
        sizes.append(bars)
        w = whole / len(rows)
        out += [(w * melee, bars * MONSTER_MELEE_STUN_MORE), (w * (1 - melee), bars)]
    sizes.sort()
    full = sum(1 for b in sizes if b >= 1)
    return [(w, b) for w, b in out if w > 0], (
        f"{name}'s {len(rows)} blockable damaging skills, each one hit (LOW: no use rates), from {sizes[0]:.0%} to "
        f"{sizes[-1]:.0%} of the bar (median {sizes[len(sizes) // 2]:.0%}; {full} fill it alone): 0.65 (the game's "
        f"HeavyStunDamageScalePlayer) x the hit after mitigation / Stun Threshold {threshold:,.0f}, a monster's Physical x2, "
        f"its Melee x1.33 on {melee:.0%} of hits")


def hits_to_fill(buildups: list[tuple[float, float]], grid: int = FILL_GRID) -> float:
    """The expected hits until the bar fills, each hit drawn from `buildups` [(chance, bars)] (the rest build nothing);
    inf when no hit builds any (the note above)."""
    probs: dict[int, float] = {}
    for w, b in buildups:
        if w > 0 and b > 0:
            k = max(1, math.ceil(b * grid - 1e-9))
            probs[k] = probs.get(k, 0.0) + w
    hit = sum(probs.values())
    if hit <= 0:
        return math.inf
    hit = min(hit, 1.0)
    small = sorted((k, p) for k, p in probs.items() if k < grid)
    need = [0.0] * (grid + 1)
    for x in range(grid - 1, -1, -1):
        total = 1.0
        for k, p in small:
            if x + k >= grid:
                break
            total += p * need[x + k]
        need[x] = total / hit
    return need[0]


# (PARSE21 r5; the manager 19 Dec 07:43) ONE hit-mix reader for every Heavy Stun reading of blocked / parried hits:
# the channel's bar, Refutation's buff, a parry's / a Raise Shield tap's / a Runic Reprieve channel's "fills the bar
# alone" share and the parry part of the stun bar's fill. hit_mix: the preset's skill hits (skill_heavy_buildups), else
# the per-type averages (heavy_buildups), said. on_worst_preset: the worst-case pinnacle (a composite, no skill list)
# read on each real preset's own hits and pace (boss_hits.real_readings), the worst taken, the next ones named.
def hit_mix(stats: dict, scale: float = 1.0) -> tuple[list[tuple[float, float]], str]:
    """([(share of the boss's hits, bars one blocked / parried hit gives)], how) (the note above)."""
    listed = skill_heavy_buildups(stats, scale)
    if listed is not None:
        return listed
    buildups, how = heavy_buildups(stats, scale)
    return buildups, how + " (no skill list for this boss: the per-type average hits)"


def on_worst_preset(stats: dict, read, show=lambda v: f"{v:.0%}") -> tuple | None:
    """`read`(stats)'s result (first element the figure, last the how) on the worst real preset when `stats` is the
    worst-case pinnacle's; None otherwise (the note above)."""
    from builder.search import boss_hits

    worst = boss_hits._worst()
    if worst is None or boss_hits.boss_name(stats) != worst or stats.get("_real_read"):
        return None
    picks = sorted(((read({**r, "_real_read": True}), name) for name, r in boss_hits.real_readings(stats)),
                   key=lambda p: -p[0][0])
    if not picks:
        return None
    (first, name), others = picks[0], ", ".join(f"{n}: {show(r[0])}" for r, n in picks[1:4])
    return (*first[:-1], f"the worst real preset, {name}: {first[-1]}" + (f"; next: {others}" if others else ""))


def channel_heavy_stun(stats: dict, scale: float = 1.0) -> tuple[float, float, str]:
    """(share of the fight Heavily Stunned, Heavy Stuns a second, how) for a main skill that channels with the shield raised
    all fight (Resonating Shield): the bar never decays during the channel, so every blocked boss hit adds to it; at a
    full bar 3 s Heavily Stunned (the bar then starts over, as a monster's: MEDIUM), then channelling again."""
    from builder.search import boss_hits

    if (worst := on_worst_preset(stats, lambda r: channel_heavy_stun(r, scale))) is not None:
        return worst
    buildups, how = hit_mix(stats, scale)
    unavoidable, evadable = boss_hits.shares(stats)
    every = _num(stats.get("enemySkillTime")) or 0.7
    blockable = max(1 - unavoidable - evadable, 0.0)
    # (the manager, 15 Nov 20:55: "While the shield is raised there's no Evasion: no evaded hits, so every hit builds
    # stun"; Resonating Shield's own text has no "Evasion instead grants an equal chance to avoid" clause, which Raise
    # Shield's and Parry's do)
    blocked = blockable / every
    mean = sum(w * b for w, b in buildups)
    if blocked <= 0 or mean <= 0:
        return 0.0, 0.0, f"no blocked boss hit builds Heavy Stun ({how})"
    hits = max(1.0, hits_to_fill(buildups))
    fill = hits / blocked
    cycle = fill + PLAYER_HEAVY_STUN_SECONDS
    share = PLAYER_HEAVY_STUN_SECONDS / cycle
    return share, 1 / cycle, (
        f"channelling holds the shield raised and the bar never decays: {blocked:.2f} blocked boss hits a second (the "
        f"{blockable:.0%} that are Blockable, one every {every:g} s; no Evasion while raised, so each builds stun: the "
        f"manager's ruling), {mean:.0%} of the bar each on average ({how}), so a Heavy Stun every {hits:.2f} blocked hits on average ({fill:.1f} s), "
        f"{PLAYER_HEAVY_STUN_SECONDS:g} s each with no attacking, Block or Evasion: {share:.0%} of the fight. Releasing "
        "early to let it decay costs more time (2 s delay + up to 2 s of decay per bar), so not chosen (MEDIUM)")


def parry_heavy_stun(stats: dict, scale: float = PARRY_STUN_THRESHOLD) -> tuple[float, str]:
    """(chance one parry Heavy Stuns you, how): parries come models.PARRY_EVERY (5 s) apart and the bar empties between
    them (the 0.75 s retaliation, the 2 s delay, then at most 2 s at 50% a second), so a parry stuns only when that hit
    alone fills the bar; the parried hit drawn from the boss's own hits (hit_mix)."""
    from builder.search import boss_hits

    if (worst := on_worst_preset(stats, lambda r: parry_heavy_stun(r, scale))) is not None:
        return worst
    buildups, how = hit_mix(stats, scale)
    evade, _ = boss_hits.evade_block(stats)
    full = sum(w for w, b in buildups if b >= 1)
    chance = full * (1 - evade)
    return chance, (f"a parried hit Heavy Stuns you when it fills the bar alone ({how}; your threshold x{scale:.2f} while "
                    f"parrying): {full:.0%} of the boss's hits do"
                    + (f", less {evade:.0%} Evasion's chance to avoid the buildup" if evade > 0 else "")
                    + f": {chance:.0%} of parries, {PLAYER_HEAVY_STUN_SECONDS:g} s each with no attacking, Block or "
                    "Evasion; the bar empties between parries 5 s apart (2 s delay, then 50% a second)")


def heavy_stun_scale(texts: list[str], support: dict | None, parry: bool = False, raised: bool = False,
                     channel: bool = False) -> tuple[float, list[str]]:
    """(your Stun Threshold's multiplier during the action, what) from the lines and the action skill's support stats."""
    scale, what = 1.0, []
    if parry:
        scale *= PARRY_STUN_THRESHOLD
        what.append("x0.6 Parry's own -40% final")
        inc = sum(float(m.group(1)) for t in texts if (m := PARRY_THRESHOLD_INC.match(t.strip())))
        if inc:
            scale *= 1 + inc / 100
            what.append(f"x{1 + inc / 100:.2f} from {inc:g}% increased while Parrying")
    if raised and any(RAISED_DOUBLE.match(t.strip()) for t in texts):
        scale *= 2
        what.append("x2 while the shield is raised")
    support = support or {}
    if (u := _num(support.get(UNBREAKABLE_HEAVY))) > 0:
        scale *= 1 + u / 100
        what.append(f"x{1 + u / 100:.2f} Unbreakable")
    if (k := _num(support.get(KNIGHTS_LEGACY_HEAVY))) > 0:  # (COV70: Styrn's Mountain, KNIGHTS_LEGACY_HEAVY's note)
        scale *= 1 + k / 100
        what.append(f"x{1 + k / 100:.2f} Styrn's Mountain")
    if channel and (s := _num(support.get(STEADFAST_CHANNEL))) > 0:
        scale *= 1 + s / 100
        what.append(f"x{1 + s / 100:.2f} Steadfast while channelling")
    return scale, what


def _heavy_stun_reads(build, skill: str) -> tuple[dict, dict, list[str]]:
    """(PoB's stats with the boss named, the action skill's support stats, the build's lines) for the two readers below."""
    boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None)
    stats = dict(build.call("stats", fields=[*HEAVY_STUN_FIELDS, "Tribute"]))  # (MISSING13, U251: DECAY_FASTER_TRIBUTE)
    if boss:
        stats["_boss"] = boss
    raw = build.call("activeSkills", supportStats=list(HEAVY_STUN_SUPPORT_STATS))["skills"]
    from builder.search import models

    found = models.main_entry(build, skill, raw)  # (MECHR46: the main group's copy first, not the first by name)
    texts = [line["text"].strip() for line in build.call("sourceLines")["lines"]]
    return stats, dict((found or {}).get("supportStats") or {}), texts


def parry_stun_of(build) -> tuple[float, str]:
    """(chance a parry Heavy Stuns you, how) for models.parry_plan, from the build's own Stun Threshold and lines."""
    stats, support, texts = _heavy_stun_reads(build, "Parry")
    scale, what = heavy_stun_scale(texts, support, parry=True)
    chance, how = parry_heavy_stun(stats, scale)
    how += _biggest_row(stats, lambda s: parry_heavy_stun(s, scale)[0], lambda c: f"{c:.0%} of parries")
    return chance, how + f" (threshold: {', '.join(what)})"


def channel_stun_of(build, main: str | None) -> tuple[float, float, str]:
    """(share of the fight Heavily Stunned, Heavy Stuns a second, how) when the main skill is an active-block channel
    (ACTIVE_BLOCK_CHANNELS); (0, 0, "") otherwise."""
    if main not in ACTIVE_BLOCK_CHANNELS:
        return 0.0, 0.0, ""
    stats, support, texts = _heavy_stun_reads(build, main)
    from builder.search import missing7

    if missing7.cannot_block(texts):  # (MISSING7 2)
        return 0.0, 0.0, f"no Heavy Stun from {main}'s Blocks: {missing7.CANNOT_BLOCK_HOW}"
    scale, what = heavy_stun_scale(texts, support, raised=True, channel=True)
    share, rate, how = channel_heavy_stun(stats, scale)
    how += _biggest_row(stats, lambda s: channel_heavy_stun(s, scale)[0], lambda v: f"{v:.0%} of the fight")
    return share, rate, how + (f" (threshold: {', '.join(what)})" if what else "")


# Refutation (MECHC30, leftover (b)): "Spends all your Runic Ward to gain a short-duration Buff that causes you to Block all
# Blockable Hits ... This Buff is removed if you are Heavy Stunned. While this Buff is active, you cannot be Light Stunned,
# but Blocking too much damage may Heavy Stun you" (ActiveSkills refutation). RefutationPlayer: base_skill_effect_duration
# 4000, runic_fortress_stun_threshold_+%_final -50 ("50% less Stun Threshold while Buff is active") and
# runic_fortress_stun_threshold_+%_final_per_10_ward_spent 5 ("5% more Stun Threshold while Buff is active per 10 Runic
# Ward spent"; PoB's refutation.lua stat descriptions): the threshold x0.5 x (1 + 5% x Ward / 10), the Ward spent being
# PoB's Ward (all of it; the per-10 count taken as one "more" scaled by the count, as such stats usually read: MEDIUM).
# The buff isn't an action (RefutationPlayer has no active_skill_does_not_decay_heavy_stun_during_action), but the bar
# waits 2 s after a hit before decaying, and the boss's hits come far closer than that, so it builds through the buff.
# After the buff the bar empties (2 s + at most 2 s) long before the next cast (Refutation's cooldown doesn't recover
# during the buff). A stun at t s into the buff ends the buff there and costs 3 s.
REFUTATION_THRESHOLD, REFUTATION_PER_10_WARD = 0.5, 0.05
REFUTATION_BUFF_SECONDS = 4.0
# Raise Shield taps (MECHC34; MECHC30's leftover (c)): Bastion of Light's taps (models.raised_plan: one tap of RAISE_TAP
# 0.55 s per Blind duration, 4 s at base) raise the shield, which Blocks all Blockable hits, "but Blocking too much damage
# may Heavy Stun you. You cannot Evade while your Shield is raised, but Evasion instead grants an equal chance to avoid this
# Heavy Stun buildup" (ActiveSkills shield_block). The bar empties between taps (2 s delay, then 50% a second: empty 4 s
# after a full bar; taps 4 s apart at base), so a tap stuns only on a blocked hit that fills the bar alone (as
# parry_heavy_stun), threshold x2 with Dionadair (heavy_stun_scale raised). Hits within a tap: the Blockable share of the
# boss's hits, one every enemySkillTime, at random (Poisson): P(one or more) = 1 - e^(-0.55 x rate). Each stun costs 3 s
# of the main skill. Not counted: a stunned tap's lost Block and Evasion in the defence floors; shorter Blind durations
# leaving bar between taps (LOW).
RAISED_TAP_SECONDS = 0.55  # (= models.RAISE_TAP)


def raised_tap_heavy_stun(stats: dict, scale: float, taps: float, tap: float = RAISED_TAP_SECONDS) -> tuple[float, str]:
    """(share of the fight Heavily Stunned by Raise Shield taps, how): the comment above RAISED_TAP_SECONDS."""
    from builder.search import boss_hits

    if taps <= 0:
        return 0.0, ""
    if (worst := on_worst_preset(stats, lambda r: raised_tap_heavy_stun(r, scale, taps, tap),
                                 lambda v: f"{v:.1%}")) is not None:
        return worst
    buildups, how = hit_mix(stats, scale)
    unavoidable, evadable = boss_hits.shares(stats)
    evade, _ = boss_hits.evade_block(stats)
    every = _num(stats.get("enemySkillTime")) or 0.7
    blockable = max(1 - unavoidable - evadable, 0.0)
    caught = 1 - math.exp(-tap * blockable / every)
    full = sum(w for w, b in buildups if b >= 1)
    chance = caught * full * (1 - evade)
    share = min(1.0, taps * chance * PLAYER_HEAVY_STUN_SECONDS)
    return share, (f"each {tap:g} s Raise Shield tap ({taps:.2f} a second) blocks a boss hit {caught:.0%} of the time "
                   f"(the {blockable:.0%} that are Blockable, one hit every {every:g} s, at random); it Heavy Stuns you "
                   f"when that hit fills the bar alone ({how}): {full:.0%} of the boss's hits do"
                   + (f", less {evade:.0%} Evasion's chance to avoid the buildup" if evade > 0 else "")
                   + f": {chance:.1%} of taps, {PLAYER_HEAVY_STUN_SECONDS:g} s each, {share:.1%} of the fight off the main "
                   "skill (MEDIUM-LOW; the bar taken as empty at each tap)")


def raised_tap_stun_of(build, taps: float) -> tuple[float, str]:
    """(share of the fight Heavily Stunned by the build's Raise Shield taps, how) for Assumptions (models.raised_plan)."""
    if taps <= 0:
        return 0.0, ""
    stats, support, texts = _heavy_stun_reads(build, "Raise Shield")
    from builder.search import missing7

    if missing7.cannot_block(texts):  # (MISSING7 2)
        return 0.0, f"no Heavy Stun from Raise Shield taps: {missing7.CANNOT_BLOCK_HOW}"
    scale, what = heavy_stun_scale(texts, support, raised=True)
    share, how = raised_tap_heavy_stun(stats, scale, taps)
    how += _biggest_row(stats, lambda s: raised_tap_heavy_stun(s, scale, taps)[0], lambda v: f"{v:.1%} of the fight")
    return share, how + (f" (threshold: {', '.join(what)})" if what else "")


def refutation_heavy_stun(stats: dict, scale: float, buff: float = REFUTATION_BUFF_SECONDS) -> tuple[float, str]:
    """(seconds into Refutation's buff at which its blocks Heavy Stun you, 0.0 when they don't within the buff; how)."""
    from builder.search import boss_hits

    buildups, how = hit_mix(stats, scale)
    unavoidable, evadable = boss_hits.shares(stats)
    evade, _ = boss_hits.evade_block(stats)
    every = _num(stats.get("enemySkillTime")) or 0.7
    blocked = max(1 - unavoidable - evadable, 0.0) * (1 - evade) / every
    mean = sum(w * b for w, b in buildups)
    if blocked <= 0 or mean <= 0:
        return 0.0, f"Refutation: no blocked boss hit builds Heavy Stun ({how})"
    hits = max(1.0, hits_to_fill(buildups))
    at = hits / blocked
    if at >= buff:
        return 0.0, (f"Refutation's blocks fill {mean * blocked * buff:.0%} of the bar in its {buff:g} s buff ({how}; "
                     f"{blocked:.2f} blocked hits a second): no Heavy Stun")
    return at, (f"Refutation's blocks Heavy Stun you {at:.1f} s into its {buff:g} s buff (every {hits:.2f} blocked hits on average, "
                f"{blocked:.2f} a second; {how}): the buff ends there and the stun takes {PLAYER_HEAVY_STUN_SECONDS:g} s")


def refutation_stun_of(build) -> tuple[float, str]:
    """(seconds into Refutation's buff of its Heavy Stun, 0.0 for none; how) for models.parry_plan."""
    stats, support, texts = _heavy_stun_reads(build, "Refutation")
    from builder.search import missing7

    if missing7.cannot_block(texts):  # (MISSING7 2)
        return 0.0, f"Refutation: no Heavy Stun from its Blocks: {missing7.CANNOT_BLOCK_HOW}"
    ward = max(_num(build.call("stats", fields=["Ward"]).get("Ward")), 0.0)
    scale = REFUTATION_THRESHOLD * (1 + REFUTATION_PER_10_WARD * ward / 10)
    at, how = refutation_heavy_stun(stats, scale)
    how += _biggest_row(stats, lambda s: refutation_heavy_stun(s, scale)[0],
                        lambda t: f"Heavy Stun {t:.1f} s into the buff" if t > 0 else "no Heavy Stun in the buff")
    return at, how + (f" (threshold x{scale:.2f}: Refutation's 50% less, 5% more per 10 of the {ward:,.0f} Runic Ward "
                      "spent)")


# A channelled skill on a cooldown pays its per-minute cost only while channelled (MECHC33; GEM15's find via the manager,
# 16 Nov 10:02: "Flameblast's per-minute cost may be charged all fight despite its cooldown", UNVERIFIED until probed).
# PoB turns a per-minute cost straight into <Resource>PerSecondCost (CalcOffence 2300-2316: the PerMinute costs become
# PerSecond, never times a use rate) and charges it all fight, while its damage counts one release per cooldown (Speed =
# 1 / cooldown). The skills it touches: the main skill with SkillTypes Channel and Cooldown and a per-second cost (in
# PoB's Data/Skills today: Flameblast, Flame Breath (Rage per minute), Runic Tempering, Temper Weapon; PoB's data only,
# the game files not searched, but the check reads the skill's types, so any other such skill is covered). Share of the fight
# channelled = PoB's ChannelTime (the stages it channels per release, at the build's cast speed) / the cycle. The cycle:
# the cooldown starts at RELEASE by default (MECHC34; RESEARCH28 R28-14, channel-cooldown-start.md, HIGH: the game stat
# channelled_skill_do_not_go_on_cooldown_on_finishing_channel, which moves it to the channel's start, is on Flame Breath
# only (RESEARCH28's check of the stat sets; 0.4.0c moved Flame Breath's to the start), so cycle = channel + cooldown
# (Flameblast, Meditate, Runic Tempering, Temper Weapon), and max(cooldown, channel) for COOLDOWN_AT_CHANNEL_START; the
# other reading a row. (MECHC33 had max() for all, as the cautious side for a cost: an overcount of Flameblast's cost.) Applied as the skill's own <Type>Cost MORE (PoB scales the per-second cost by it,
# CalcOffence 2313-2316), only when the skill has no upfront cost of that type (Flame Breath's upfront Mana stays whole;
# its Rage per minute is scaled). No ChannelTime from PoB (Temper Weapon, Runic Tempering: no stage multiplier): kept
# whole, said in the note. The rest of each cycle the build casts other skills, whose own costs aren't the main skill's.
CHANNEL_COST_FIELDS = ("ChannelTime", "Cooldown", "Speed")


COOLDOWN_AT_CHANNEL_START = frozenset({"Flame Breath"})


def channel_cost_share(stats: dict, skill: str = "") -> tuple[float, float, str]:
    """(share of the fight the main skill channels (headline), the other reading, how) from PoB's ChannelTime and
    Cooldown; (1.0, 1.0, how) when PoB gives no channel time or no cooldown."""
    channel, cooldown = _num(stats.get("ChannelTime")), _num(stats.get("Cooldown"))
    if channel <= 0 or cooldown <= 0:
        return 1.0, 1.0, ("its per-minute cost counted all fight (PoB gives no channel time or cooldown for it: an "
                          "overcount of the cost if it rests between channels; LOW)")
    at_start = min(1.0, channel / max(cooldown, channel))
    at_release = channel / (channel + cooldown)
    if skill in COOLDOWN_AT_CHANNEL_START:
        head, other, when, rest = at_start, at_release, "starts with the channel (its own stat)", "at release"
    else:
        head, other, when, rest = at_release, at_start, "starts at release (the game's default)", "with the channel"
    return head, other, (f"channelled {channel:.2f} s a release on its {cooldown:.2f} s cooldown, which {when}: its "
                         f"per-minute cost runs {head:.0%} of the fight (RESEARCH28 R28-14, HIGH), {other:.0%} if the "
                         f"cooldown started {rest}; PoB counts it all fight (without this: 100%)")


# Twister's hits on one boss per cast (MECHC33; RESEARCH28 R28-10, twister-hits-on-boss.md; MECHC35: the HEADLINE is the
# twister-count reading since the USER's answer, 16 Nov ~21:10, relayed by the manager 21:16: "I don't use the twister
# build, but I've seen other people play it and they can get a pretty huge number of twisters up that all bounce around
# and definitely hit more than once. I think the real answer is 'it depends on the number of twisters'").
# TwisterPlayer (game files): base_skill_effect_duration 3000, active_skill_base_area_of_effect_radius 5 (0.5 m),
# twister_hit_interval_ms 660 ("Twisters fired at the same time can Hit the same target no more than once every 0.66
# seconds": HIGH, shared by the group: MEDIUM-HIGH), projectile speed 7.5 m/s (poe2vault: MEDIUM; COV82: 3.0 m/s, see TWISTER_SPEED). Cap k = floor(D /
# 0.66) + 1. HEADLINE (the user's observation, MEDIUM-LOW): the twisters bounce around a roam space A = pi x 6^2 m^2
# (TWISTER_ROAM, LOW, RESEARCH28's named assumption: the one number neither the build nor the boss gives):
# hits = 1 + (k - 1)(1 - e^(-N x 2 rho x v x 0.66 / A)), rho = the twister's radius (PoB's AreaOfEffectRadiusMetres,
# else 0.5 m x sqrt(area modifier)) + the boss's hit radius (bosses.hit_radius), v = 7.5 m/s x PoB's ProjectileSpeedMod,
# N = PoB's ProjectileCount (the twisters fired together, from the build), D = PoB's Duration. It rises with N, D, the
# area and the speed and never passes k. LOWER ROW, an open arena: a straight pass overlaps the boss for 2 (R + r) / v,
# 0.2-0.4 s, under one window, so 1 hit a cast (PoB's number: PoB maps neither the interval nor the duration to hits,
# act_dex.lua TwisterPlayer). Assumptions.models scales the main skill's DPS by the headline (PoB scores one hit a use).
# Each hit rolls the build's on-hit lines (R26-45 (d), ASSUMED), but the tool's on-hit readers (charges, ailment
# buildup) read PoB's casts a second and stay at one hit a cast: an UNDERCOUNT for those, said in the note. Twisters made
# by Whirlwinds or Barrage repeats as separate groups: UNVERIFIED, not counted.
TWISTER = "Twister"
TWISTER_FIELDS = ("ProjectileCount", "ProjectileSpeedMod", "Duration", "AreaOfEffectRadiusMetres", "AreaOfEffectMod")
# (COV82; RESEARCH104 R104-20, MEDIUM; the coverage template twister_base_movement_speed, 4.5) The twisters' own speed
# is TwisterPlayer's twister_base_movement_speed 30 = 3.0 m/s (skill-object speeds at 10 units a metre: storms 25,
# Shield Charge 90); 7.5 m/s was the generic Projectiles row (ProjectileSpeed 750), an OVERCOUNT of the pass term (at
# N 3, 1.5 m reach, 0.66 s, k 5: 2.30 -> 1.58 hits a cast). Projectile Speed scaling it stays (LOW-MEDIUM: the 0.5
# Gemling line "20% more Projectile Speed" for Twister; Projectiles.ApplyProjectileSpeedToAuxiliarySpeed).
TWISTER_SPEED_STAT = "twister_base_movement_speed"
TWISTER_SPEED, TWISTER_RADIUS, TWISTER_INTERVAL, TWISTER_DURATION = 3.0, 0.5, 0.66, 3.0
TWISTER_ROAM = 6.0  # metres: the roam space radius (LOW, RESEARCH28's named assumption)
# 1.0 (R10 MECHBB1; 1.0.0 line 1021, an OVERCOUNT before: "Twister: Twister's fired at the same time can Hit the same
# target no more than once every 1 second (previously no more than once every 0.66 seconds)"): the cap k = floor(D / 1)
# + 1 (the base 3 s: k 5 at 0.66 s, k 4 at 1 s) and the pass term's window both read twister_interval().
TWISTER_INTERVAL_1_0 = 1.0


def twister_interval() -> float:
    """Seconds between one group's hits on a target: 0.66 (0.5), 1.0 (1.0, line 1021)."""
    from builder import rules10

    return TWISTER_INTERVAL_1_0 if rules10.on() else TWISTER_INTERVAL


def twister_stay(boss: dict | None, duration: float) -> tuple[float, float, str]:
    """(MECHC68) (the share of a twister group's extra hits the boss is still in their roam space for: the headline,
    the every-move-its-mean-length row, how): bosses.stay_share(boss, TWISTER_ROAM, D), MECHD9's reader rule (the
    manager 26 Nov 06:30; GEM47's cb052241 the pattern). See TWISTER_STAY's note."""
    from builder.search import bosses  # (lazy: bosses imports nothing of this module, but keep the load order free)

    share, how = bosses.stay_share(boss, TWISTER_ROAM, duration)
    fixed, _ = bosses.stay_share(boss, TWISTER_ROAM, duration, moves="fixed")
    return share, fixed, how


# The boss walks out of the twisters' roam space (MECHC68; MECHD9's "boss stands still" survey, MECH-D's
# scratch/mechd9/survey.md, MECH-C section; the manager's READER RULE, 26 Nov 06:30: the site's damage x
# bosses.stay_share(stats, R, T); rows: the boss standing still (the reading before) and every move its mean length).
# The headline's extra hits (hits - 1: the twisters bouncing back through the boss) come over each group's D s life
# inside the TWISTER_ROAM space around the boss; a boss that relocates further than the space's radius plus its own hit
# radius leaves them behind (an OVERCOUNT before: the boss taken to stand in it all D). The first hit (the cast aimed at
# the boss) is kept. T = D, not the recast interval: a recast sends a NEW group at the boss's new place but doesn't move
# the earlier group, whose extra hits still come only over its own life (the rule's "shorter of the duration and the
# recast interval" is for an effect a recast re-places on the boss). The extra hits are spread over [0, D], so their mean
# share is stay_share over D (as GEM47's uniform wait). R = TWISTER_ROAM (the roam space, LOW, R28-10's named
# assumption), the space taken as centred on the boss (the reading that keeps the most hits).
TWISTER_STAY = os.environ.get("POE2_TWISTER_STAY", "1") != "0"  # (POE2_TWISTER_STAY=0: the old reading, a probe)


def twister_hits(stats: dict, boss_radius: float, boss: dict | None = None) -> tuple[float, float, str]:
    """(hits on the boss a cast: the headline from the twister count, the open-arena row 1, how) from PoB's Twister
    outputs. (MECHC68) `boss` (a stats dict naming the boss, {"_boss": name}): when given, the extra hits x
    twister_stay's share (the boss walking out of the roam space); None: the boss standing still (the old reading)."""
    duration = _num(stats.get("Duration")) or TWISTER_DURATION
    interval = twister_interval()  # (R10 MECHBB1: 1.0's 1 s, line 1021)
    k = math.floor(duration / interval + 1e-9) + 1
    count = max(_num(stats.get("ProjectileCount")), 1.0)
    speed = TWISTER_SPEED * (_num(stats.get("ProjectileSpeedMod")) or 1.0)
    own = _num(stats.get("AreaOfEffectRadiusMetres")) or TWISTER_RADIUS * math.sqrt(_num(stats.get("AreaOfEffectMod")) or 1.0)
    rho = own + max(boss_radius, 0.0)
    area = math.pi * TWISTER_ROAM ** 2
    still = 1 + (k - 1) * (1 - math.exp(-count * 2 * rho * speed * interval / area))
    stay = ""
    if boss is not None and TWISTER_STAY and still > 1 + 1e-9:
        share, fixed, stay_how = twister_stay(boss, duration)
        head = 1 + (still - 1) * share
        stay = (f"; the boss is still in their roam space for {share:.0%} of the extra hits ({stay_how}; MECHC68, "
                f"MECHD9's reader rule, LOW): {head:.2f} a cast. Rows: the boss standing still {still:.2f}; every move "
                f"its mean length {1 + (still - 1) * fixed:.2f}")
    else:
        head = still
    return head, 1.0, (
        f"{still:.2f} hits a cast from your {count:g} twister(s) fired together (the user's observation, 16 Nov: many "
        f"twisters bounce around and hit more than once, \"it depends on the number of twisters\"; MEDIUM-LOW): "
        f"1 + ({k} - 1) x (1 - e^(-{count:g} x 2 x {rho:.2f} m x {speed:.1f} m/s x {interval:g} s / "
        f"{area:.0f} m^2)), at most {k} ({duration:.2f} s / {interval:g} s + 1, shared by the group: HIGH / "
        f"MEDIUM-HIGH); the roam space a {TWISTER_ROAM:g} m radius (LOW, a named assumption); in an open arena 1 a cast "
        f"(a pass crosses the boss in 2 x ({own:.2f} + {boss_radius:.2f}) m / {speed:.1f} m/s = {2 * rho / speed:.2f} s, "
        f"under one {interval:g} s window: PoB's number). On-hit charges and ailment buildup still read one hit "
        f"a cast (an UNDERCOUNT for those)" + stay)


# Sprinting between boss attacks (MECHC34; RESEARCH26 R26-22, sprint-between-boss-attacks.md, ASSUMED MEDIUM for the
# shape; MECHC33's scoping). HEADLINE: 0 sprint time: players sprint only to reposition (patch 0.3.0: sprint is made for
# travel; it ends when you use a skill; a hit while sprinting knocks you down), so every "while Sprinting" line stays at 0
# in the headline (PoB's Condition:Sprinting box is never set). A PLAY ROW only for a build carrying a sprint line (the
# Evasion / Movement Speed "while Sprinting" passives, the Cultivated "(100-150)% increased Evasion Rating while
# Sprinting", Running Assault, the boots Soul Cores Emergent Protection / Emergent Possibility / Carved Tenacity /
# Guatelitzi's Thesis, the Rune of the Hunt) that can sprint: it sprints after each boss reposition, as such a build plays
# to use them (CLAUDE.md's play-strategy rule):
# - repositions a second: the preset's dash / leap / charge uses (bosses.MOVING_CEILING's skills, each off cooldown) plus
#   one teleport skill off its shortest cooldown (RESEARCH22 #122's table): a CEILING (the AI also picks its many
#   cooldown-0 skills), LOW; which Atziri phase owns which teleport is my reading (LOW); the King's 3 s TeleportFlee (a
#   flee from a close player) left out; the worst-case preset reads the Arbiter of Ash's row (bosses.WORST's rule for
#   MECH-C tables keyed by name), the highest of them.
# - each reposition is crossed by sprinting SPRINT_GAP metres (the 6 m roam-space radius TWISTER_ROAM names: LOW) at
#   3.7 m/s (Character.ot base_speed 37, MEDIUM) x (PoB's MovementSpeedMod + (50 + the build's "N% increased Movement
#   Speed while Sprinting") / 100): Character.ot's sprint_movement_speed_+% = 50 (HIGH), added to the other increases as
#   PoB adds the "while Sprinting" lines (MovementSpeed INC; the additive reading with PoB's "more" folded in: MEDIUM-LOW).
# - the sprint share s = min(1, repositions/s x time a sprint) comes off the main skill (sprinting ends on any skill use).
# - gains in the row: "N% increased Evasion Rating while Sprinting" on the boss hits landing in s; Emergent Protection's
#   Guard = min(cap, N% x seconds sprinted) x (1 + "increased Guard gained") of maximum Life (the cap taken after the
#   increase: the lower reading for a defence, UNVERIFIED; before it the other row) for its 4 s after each stop, covering
#   min(1, repositions/s x 4 s) of the fight; "Cannot be Heavy Stunned while Sprinting", "Unaffected by Slows while
#   Sprinting", Ward regeneration while sprinting: named. Costs: "Lose N% of maximum Life per second while Sprinting"
#   (Guatelitzi's Thesis) per sprint, and s of main-skill time.
# (checked: every Stats id holding "sprint" in game build 26650308 over Mods, PassiveSkills, GrantedEffectStatSets(+
# PerLevel) and SoulCoreStats: the sources above, plus Ab Aeterno's Slows line and the "cannot_sprint" uniques; PoB's
# ModCache: the Evasion / Movement Speed / Heavy Stun lines parse under Condition:Sprinting, the Guard, Ward, Life-loss and
# Slows lines aren't parsed; `git grep -i sprint builder engine`: nothing read them before this; second source: the patch
# notes 0.3.0 / 0.3.0c / 0.4.0 / 0.5.0 sprint entries and PoB's ModRunes.lua rows, which match the game text.)
SPRINT_LINE = re.compile(r"\bSprint(?:ing|ed)?\b", re.I)
CANNOT_SPRINT_05 = re.compile(r"^(?:You cannot Sprint|Cannot Dodge Roll or Sprint)$", re.I)
# (MECHC103, R10, 1.0.0 line 834) Unwavering Stance reworked: "Cannot be Light Stunned", "Hits you take while Sprinting
# build up 35% Heavy Stun instead of Heavily Stunning" and "Sprint bonus is halved": its 0.5 "Cannot Dodge Roll or
# Sprint" is gone, so under 1.0 only "You cannot Sprint" blocks the sprint row, and the keystone (its 0.5 line in
# today's tree data, or 1.0's "Sprint bonus is halved") halves the sprint's own 50% (UNSTANCE_SPRINT_SHARE; the
# Heavy Stun build-up while sprinting is a defence row's matter, not read: the headline holds 0 sprint time).
CANNOT_SPRINT_10 = re.compile(r"^You cannot Sprint$", re.I)
UNSTANCE_LINE = re.compile(r"^(?:Cannot Dodge Roll or Sprint|Sprint bonus is halved)$", re.I)
UNSTANCE_SPRINT_SHARE = 0.5  # (1.0.0 line 834: "Sprint bonus is halved")


class _CannotSprint:
    """CANNOT_SPRINT by the rules switch (the note above)."""

    def match(self, text, *args):
        from builder import rules10
        return (CANNOT_SPRINT_10 if rules10.on() else CANNOT_SPRINT_05).match(text, *args)


CANNOT_SPRINT = _CannotSprint()
SPRINT_SPEED = re.compile(r"^(\d+(?:\.\d+)?)% increased Movement Speed while Sprinting$", re.I)
SPRINT_EVASION = re.compile(r"^(\d+(?:\.\d+)?)% increased Evasion Rating while Sprinting$", re.I)
# (ITEMS13; Gloomform's 1.0 line) a row only, as every "while Sprinting" line: the headline holds 0 sprint time
SPRINT_EVASION_DOUBLED = re.compile(r"^Evasion Rating is doubled while Sprinting$", re.I)
SPRINT_GUARD = re.compile(r"^When you stop Sprinting, gain Guard equal to (\d+(?:\.\d+)?)% of maximum Life per second "
                          r"spent Sprinting, up to a maximum of (\d+(?:\.\d+)?)%, for (\d+(?:\.\d+)?) seconds$", re.I)
GUARD_GAINED = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Guard gained$", re.I)
SPRINT_LIFE_LOSS = re.compile(r"^Lose (\d+(?:\.\d+)?)% of maximum Life per second while Sprinting$", re.I)
SPRINT_NAMED = (("Your speed is Unaffected by Slows while Sprinting", "Slows don't slow the sprint"),)
# (COVP2: "Cannot be Heavy Stunned while Sprinting" and the Runic Ward regeneration line are valued by
# models.sprint_line_values, its note)
SPRINT_BASE_SPEED, SPRINT_OWN_INC, SPRINT_GAP = 3.7, 50.0, 6.0
SPRINT_REPOSITIONS: dict[str, tuple[float, str]] = {  # uses a second, each skill off cooldown (a ceiling, LOW)
    "Arbiter of Ash": (0.55, "Dash Slash x3 / Jump Slam Combo 0.45 + Teleport 10 s"),
    "Arbiter of Divinity": (0.089, "Swoop Slam / Blink Slam 0.06 + Storm Blink 35 s"),
    "Xesht, We That Are One": (0.1, "Teleport 10 s"),
    "The King in the Mists": (0.197, "four dashes on one 6 s timer, first form (0.072) + Teleport 8 s"),
    "Zarokh, the Temporal": (0.133, "teleport 7.5 s"),
    "The Raven Trickster": (0.125, "teleport 8 s"),
    "The Bodach": (0.067, "Reposition (burrow) 15 s"),
    "Olroth, Origin of the Fall": (0.25, "three dashes, 12 s each"),
    "The Aberration": (0.214, "three leaps, 14 s each"),
    "Vessel of Kulemak": (0.09, "Head Charge 20 s + Teleport Slam 25 s"),
    "Atziri, the Red Queen": (0.117, "Lightning Dash 20 s + Blood Warp 15 s (phase owner: LOW)"),
    "Atziri, the Fell Serpent": (0.258, "Beast Dash 12 s, Dash Arc 8 s + Beast Teleport 20 s (phase owner: LOW)"),
}


def sprint_row(texts: list[str], stats: dict, boss: str) -> dict | None:
    """The play guide's optional sprint row (a note dict) for a build with a sprint line, else None. The headline keeps
    0 sprint time."""
    lines = [t.strip() for t in texts]
    if not any(SPRINT_LINE.search(t) and not CANNOT_SPRINT.match(t) for t in lines):
        return None
    head = ("headline: no time sprinting (players sprint only to reposition: patch 0.3.0 made sprint for travel, it "
            "ends on any skill use and a hit knocks you down; RESEARCH26 R26-22, MEDIUM), so your 'while Sprinting' "
            "lines count 0 in every number")
    if any(CANNOT_SPRINT.match(t) for t in lines):
        return {"label": "Sprinting to reposition (a play row)*", "value": "0 (you can't sprint)",
                "basis": head + "; you can't sprint (Unwavering Stance or 'You cannot Sprint'), so no row",
                "confidence": "HIGH"}
    reps, reps_how = SPRINT_REPOSITIONS.get(boss) or SPRINT_REPOSITIONS["Arbiter of Ash"]
    who = boss if boss in SPRINT_REPOSITIONS else f"{boss} (the Arbiter of Ash's row, the highest)"
    from builder import rules10

    own = SPRINT_OWN_INC * (UNSTANCE_SPRINT_SHARE if rules10.on() and any(UNSTANCE_LINE.match(t) for t in lines) else 1.0)
    inc = own + sum(float(m.group(1)) for t in lines if (m := SPRINT_SPEED.match(t)))
    speed = SPRINT_BASE_SPEED * ((_num(stats.get("MovementSpeedMod")) or 1.0) + inc / 100)
    # (MECHC96; COVU2's note via the manager: the row ignored every Slow on you) PoB's EffectiveMovementSpeedMod is
    # MovementSpeedMod x ActionSpeedMod (CalcDefence 1930), and ActionSpeedMod carries the boss's Chill on you
    # (boss_hits.chill_and_freeze_on_you's BossChill ActionSpeed) and the build's own Slows; "Your speed is Unaffected by
    # Slows while Sprinting" keeps only the action speed above 1 (a Slow is what takes it below)
    action = _num(stats.get("ActionSpeedMod")) or 1.0
    unslowed = any("unaffected by slows while sprinting" in t.lower() for t in lines)
    speed *= max(action, 1.0) if unslowed else action
    each = SPRINT_GAP / speed
    share = min(1.0, reps * each)
    gains, costs = [], [f"{share:.1%} of the fight off your main skill (sprinting ends on any skill use)"]
    if action < 1.0:  # (MECHC96: the Slows on you, above)
        (gains if unslowed else costs).append(
            f"Slows on you (action speed x{action:.2f}: the boss's Chill and your own) "
            + ("don't slow the sprint (Unaffected by Slows while Sprinting)" if unslowed else "slow the sprint"))
    evasion = sum(float(m.group(1)) for t in lines if (m := SPRINT_EVASION.match(t)))
    if evasion:
        gains.append(f"{evasion:g}% increased Evasion Rating on the boss hits landing in that {share:.1%}")
    if any(SPRINT_EVASION_DOUBLED.match(t) for t in lines):  # (ITEMS13: Gloomform, 1.0; the headline sprints 0)
        gains.append(f"Evasion Rating doubled (Gloomform) on the boss hits landing in that {share:.1%}")
    guard_inc = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                    for t in lines if (m := GUARD_GAINED.match(t)))
    for t in lines:
        if m := SPRINT_GUARD.match(t):
            per, cap, last = float(m.group(1)), float(m.group(2)), float(m.group(3))
            # ("Buffs on you expire N% slower", MECHC36: Guard is in the game's Buff category, RESEARCH29: x the factor)
            expiry, expiry_how = stats.get("_buff_expiry") or (1.0, "")
            last *= expiry
            low = min(cap, per * each * (1 + guard_inc / 100))
            high = min(cap, per * each) * (1 + guard_inc / 100)
            other = (f" (the cap taken after 'increased Guard gained': UNVERIFIED; before it {high:.1f}%)"
                     if abs(high - low) > 0.05 else "")
            gains.append(f"Guard of {low:.1f}% of maximum Life for {last:.3g} s after each sprint{other}"
                         + (f" ({expiry_how})" if expiry != 1.0 else "") + f", up {min(1.0, reps * last):.0%} of the fight")
        if m := SPRINT_LIFE_LOSS.match(t):
            costs.append(f"{float(m.group(1)) * each:.1f}% of maximum Life lost each sprint")
    from builder.search import models  # (COVP2: models.SPRINT_NO_HEAVY_STUN's note)
    more_gains, more_costs = models.sprint_line_values(lines, each, share, reps, {**stats, "_boss": boss})
    gains, costs = gains + more_gains, costs + more_costs
    gains += [what for line, what in SPRINT_NAMED if any(line.lower() in t.lower() for t in lines)]
    how = (f"{head}. Row: you sprint {SPRINT_GAP:g} m (a named roam space, LOW) after each boss reposition, {reps:g} a "
           f"second against {who} ({reps_how}; each off cooldown: a ceiling, LOW), at {speed:.1f} m/s (3.7 m/s x "
           f"(MovementSpeedMod + {inc:g}% sprint increases), MEDIUM-LOW): {each:.2f} s a sprint, {share:.1%} of the "
           f"fight. Gains: {'; '.join(gains) or 'none modelled'}. Costs: {'; '.join(costs)}")
    return {"label": "Sprinting to reposition (a play row)*", "value": f"0 headline ({share:.1%} in the row)",
            "basis": how, "confidence": "MEDIUM (the 0 headline) / LOW (the row)",
            "play": (f"without it: you never sprint and the sprint lines do nothing; with it: sprint to each spot the "
                     f"boss moves to ({each:.2f} s, {share:.1%} of the fight off your main skill)"
                     + (f", gaining {'; '.join(gains)}" if gains else ""))}


# Overencumbrance from your own dodge rolls (MECHC35; COV38's downside sweep, the manager 21:50 16 Nov). Ab Aeterno's
# CURRENT variant (patch 0.5.0, the newest note: "no longer grant 10% less Movement and Skill Speed per Dodge Roll in the
# past 20 seconds ... now has ... Gain Overencumbrance for 4 seconds when you Dodge Roll"; PoB's boots.lua 279-281 tags the
# old line {variant:1,2}, and PoB equips the last variant by default, Item.lua 409 / 1794, so the old line never reaches a
# league-obtainable item: nothing to model for it; checked: the stat unique_movement_speed_and_skill_speed_-%_final_per_
# number_of_times_dodge_rolled_in_past_20_seconds is on one Mods row, UniqueSpeedPerDodgeRoll20Seconds1, and no passive,
# stat set or Soul Core, game 26650308). PoB parses the Overencumbrance line to nothing (ModCache 7787: leftover text).
# KeywordPopups Overencumbered: "Slows by 10%, reapplying this Debuff stacks and refreshes it's duration" (stat
# overencumbered_action_speed_+%_final; the only Mods row granting it is UniqueOverencumbranceOnDodge1, checked over
# Mods / PassiveSkills / stat sets by its stat ids). Rolls: the build's own pace (assumptions.ROLL_RELIANT's rule:
# models.DODGE_EVERY for a build that relies on rolling, else models.PARRY_EVERY, one per telegraphed boss hit), the
# Overencumbrance line itself not counted as a reason to roll. A pace of T >= 4 s keeps one stack up 4 / T of the time.
# Faster than every 4 s the stacks refresh each other and grow with every roll, with no cap in the files we have
# (UNVERIFIED: no buff table extracted): so the wearer plays to roll at most every 4 s (CLAUDE.md's play-strategy rule):
# one stack all the time. x the build's "Slowing Potency of Debuffs on You" lines (PoB parses none, ModCache 1763 ...);
# "Your speed is unaffected by Slows" (slows_have_no_potency_on_you, unconditional) cancels it. Into PoB as ActionSpeed INC (PoB's own slow path, which its
# UnaffectedBySlows flag skips; the game's "final" and PoB's INC agree while no other Slow is on you: PoB sets none).
OVERENCUMBRANCE = re.compile(r"^Gain Overencumbrance for (\d+(?:\.\d+)?) seconds? when you Dodge Roll$", re.I)
OVERENCUMBERED_SLOW = 10.0  # % a stack (KeywordPopups Overencumbered: "Slows by 10%")
SLOW_POTENCY = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Slowing Potency of Debuffs on You$", re.I)
NO_SLOW_POTENCY = re.compile(r"^Your speed is unaffected by Slows$", re.I)  # (slows_have_no_potency_on_you)
# (MECHC95; the coverage audit's open affix row 4.5, the Ulaman belt suffix AbyssModBeltUlamanSuffixReducedSlowPotency
# SelfIfCharmedRecently, (17-25)%; an UNDERCOUNT of Slow resistance for a charm user) "N% reduced Slowing Potency of
# Debuffs on You if you've used a Charm Recently": PoB parses none of it (ModCache 3112: the whole text left over). Read
# as the plain SLOW_POTENCY line x the share of the fight with a charm used in the past 4 s ("Recently"), from the
# build's charm uses a second u (flasks.uses_per_second over its equipped charms): 1 - e^(-4u), uses at random times (a
# charm fires on its own event; MEDIUM-LOW), row min(1, 4u) (evenly spaced). Its readers: SLOW_POTENCY's (the boss's
# Chill on you, Overencumbrance). No charm: 0.
CHARM_SLOW_POTENCY = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Slowing Potency of Debuffs on You if you've used "
                                r"a Charm Recently$", re.I)
RECENTLY_SECONDS = 4.0


def charm_recent_share(uses: float) -> tuple[float, float]:
    """(CHARM_SLOW_POTENCY's note) (the share of the fight with a charm used in the past 4 s at `uses` a second, at random
    times; the row with them evenly spaced)."""
    if uses <= 0:
        return 0.0, 0.0
    return 1 - math.exp(-RECENTLY_SECONDS * uses), min(1.0, RECENTLY_SECONDS * uses)


def charm_slow_potency(texts: list[str], share: float) -> list[str]:
    """(CHARM_SLOW_POTENCY's note) the build's lines with each charm-conditioned Slowing Potency line turned into the plain
    SLOW_POTENCY line at `share` of its value (dropped at 0)."""
    out = []
    for t in texts:
        if m := CHARM_SLOW_POTENCY.match(t.strip()):
            if share > 0:
                out.append(f"{float(m.group(1)) * share:g}% {m.group(2)} Slowing Potency of Debuffs on You")
            continue
        out.append(t)
    return out


def overencumbrance_slow(texts: list[str], reliant: bool) -> tuple[float, str]:
    """(the average Slow on you, %, how) from "Gain Overencumbrance for N seconds when you Dodge Roll" at the build's own
    roll pace (`reliant`: a build relying on rolling), 0 without the line."""
    from builder.search import models

    lines = [t.strip() for t in texts]
    seconds = next((float(m.group(1)) for t in lines if (m := OVERENCUMBRANCE.match(t))), 0.0)
    if seconds <= 0:
        return 0.0, ""
    if any(NO_SLOW_POTENCY.match(t) for t in lines):
        return 0.0, "Overencumbrance on each dodge roll: no effect (your speed is unaffected by Slows)"
    potency = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                  for t in lines if (m := SLOW_POTENCY.match(t)))
    every = models.DODGE_EVERY if reliant else models.PARRY_EVERY
    played = max(every, seconds)
    per_stack = OVERENCUMBERED_SLOW * max(1 + potency / 100, 0.0)
    slow = per_stack * min(1.0, seconds / played)
    pace = ("a roll every %g s (the build relies on rolling)" % every if reliant else
            "a roll every %g s, one per telegraphed boss hit (the manager's ruling on PLANS2)" % every)
    how = (f"Overencumbered ({OVERENCUMBERED_SLOW:g}% Slow a stack, {seconds:g} s, each roll stacks and refreshes it: "
           f"KeywordPopups) at {pace}" + (
               f"; faster than every {seconds:g} s the stacks would grow with each roll (no cap found: UNVERIFIED), so "
               f"you roll at most every {seconds:g} s while wearing it" if every < seconds else "")
           + f": one stack {min(1.0, seconds / played):.0%} of the time" + (
               f", x{1 + potency / 100:.2f} Slowing Potency on you" if potency else "")
           + f" = {slow:.1f}% less action speed on average (PoB applies none: without it 0%; never rolling: 0%)")
    return slow, how


# "You take (8-15)% of damage from Blocked Hits with a raised Shield" (MECHC35; COV38's downside sweep: the Ulaman shield
# suffix AbyssModShieldUlamanSuffixLightningTakenAsPhysAndGlancingWhileActiveBlocking, PoB ModVeiled 199; PoB parses the
# line to nothing, ModCache 9946: leftover text). A Block normally takes no damage; this line makes the hits you Block
# with your shield raised deal the line's share. Only those: the share of your Blocks made with the shield raised is
# t / (t + (1 - t) x b), t = the share of the fight the shield is raised (1 for a main skill that channels it all fight,
# ACTIVE_BLOCK_CHANNELS: "you will Block all incoming Blockable hits"; Raise Shield taps: taps a second x
# RAISED_TAP_SECONDS; else 0: the line does nothing), b = your ordinary Block chance (PoB's EffectiveBlockChance; a
# raised shield Blocks every Blockable hit). Into PoB as its BlockEffect BASE (the same stat PoB gives "You take N% of
# damage from Blocked Hits", ModCache 9947) at line x that share (an average: PoB's BlockEffect is one number).
RAISED_BLOCK_TAKEN = re.compile(r"^You take (\d+(?:\.\d+)?)% of damage from Blocked Hits (?:with a raised Shield|while Blocking)$", re.I)


def raised_block_taken(texts: list[str], raised: float, block: float) -> tuple[float, str]:
    """(PoB BlockEffect BASE to add, how) for the raised-shield line: `raised` the share of the fight the shield is up,
    `block` your ordinary Block chance (0-1); (0.0, "") without the line."""
    taken = sum(float(m.group(1)) for t in texts if (m := RAISED_BLOCK_TAKEN.match(t.strip())))
    if taken <= 0:
        return 0.0, ""
    raised = min(max(raised, 0.0), 1.0)
    block = min(max(block, 0.0), 1.0)
    share = raised / (raised + (1 - raised) * block) if raised > 0 else 0.0
    if share <= 0:
        return 0.0, (f"you take {taken:g}% of damage from Blocked Hits with a raised Shield, but the build never raises "
                     "its shield (no channelled shield skill, no Raise Shield taps): 0")
    return taken * share, (
        f"you take {taken:g}% of damage from the hits you Block with your shield raised: the shield is up {raised:.0%} of "
        f"the fight (Blocking every Blockable hit then) against your {block:.0%} Block chance otherwise, so {share:.0%} of "
        f"your Blocks are raised: {taken * share:.1f}% of each Blocked hit on average (PoB's BlockEffect; without it: 0%)")


# "Stunned Recently" lines (MECHC35; MECHC34's find: PoB's conditionStunnedRecently box and its multiplierStunnedRecently
# count were never set). So PoB applied "N% increased Stun Threshold if you haven't been Stunned Recently" (ModCache 2037
# / 2983 / 3378; the stat stun_threshold_+%_when_not_stunned_recently on 17 passives and two jewel mods) to EVERY build,
# even one the boss Stuns (an OVERCOUNT), and never applied "... if you've been Stunned Recently"
# (energy_shield_delay_-%_if_stunned_recently: "faster start of Energy Shield Recharge"; the Soul Core's
# stun_threshold_+%_if_stunned_recently), Last Stand's "Attack Damage if you have been Heavy Stunned Recently"
# (attack_damage_+%_if_been_heavy_stunned_recently; PoB maps Heavy to the same StunnedRecently condition, ModParser 1924)
# or "Stun Threshold for each time you've been Stunned Recently" (per_number_of_times_stunned_recently): undercounts.
# (checked: every Stats id holding stunned + recently / in_past / times_stunned in game 26650308 over Mods, PassiveSkills,
# GrantedEffectStatSets and SoulCoreStats; PoB ModCache's eight lines and ModParser 1923-1925 / 2016.) Not through PoB's
# box (one condition for both Light and Heavy, and the box's part-time weighing checks floors with it off): each line goes
# on PoB as its own stat at its time-average, the condition stripped: x u for "if you've been", x -u for "if you haven't
# been" (taking that share back off PoB's full bonus), x u_heavy for the Heavy-only line, x the expected count 4 s x r for
# "for each time". u = 1 - e^(-4 s x r): r = the Light Stuns the boss's hits put on you at the DEFENCE cadence
# (stuns_taken at PoB's enemySkillTime: the cautious side, the "haven't" bonus being the overcount; the real boss, not
# gain_floor) plus the build's Heavy Stuns from a channelled raised shield (channel_stun_of); parries', Refutation's and
# Raise Shield taps' Heavy Stuns aren't added (an undercount of u, said). "You cannot be Light Stunned if you've been
# Stunned Recently" (shield35) holds the Light Stuns to r / (1 + 4 r) (4 s without one after each). PoB's StunThreshold
# still holds the whole "haven't" bonus when r is read: one correction step re-reads r with that bonus at (1 - u)
# (LOW: other Stun Threshold increases taken as absent from the scaling).
STUNNED_RECENTLY = re.compile(r"^(\d+(?:\.\d+)?)% (.+?) (if you(?:'ve| have) been (heavy )?stunned recently|"
                              r"if you haven't been stunned recently|for each time you(?:'ve| have) been stunned "
                              r"recently)$", re.I)
NO_LIGHT_AFTER_STUN = re.compile(r"^You cannot be Light Stunned if you've been Stunned Recently$", re.I)
STUNNED_FIELDS = ("StunThreshold", "StunAvoidChance", "enemySkillTime", "EvadeChance", "EffectiveBlockChance", "EffectiveProjectileBlockChance",
                  "DeflectChance", "DeflectEffect", "PhysicalTakenHit", "FireTakenHit", "ColdTakenHit",
                  "LightningTakenHit", "ChaosTakenHit")


def stunned_recently_lines(texts: list[str]) -> list[tuple[float, str, str]]:
    """[(magnitude, the line's stat text written at 1, "have" / "heavy" / "havent" / "each")] of the build's lines."""
    out = []
    for t in texts:
        if m := STUNNED_RECENTLY.match(t.strip()):
            tail = m.group(3).lower()
            kind = ("havent" if "haven't" in tail else "each" if tail.startswith("for each") else
                    "heavy" if m.group(4) else "have")
            out.append((float(m.group(1)), f"1% {m.group(2)}", kind))
    return out


def stunned_recently_mods(texts: list[str], stats: dict, heavy_rate: float) -> tuple[list[dict], str]:
    """(PoB lines at their time-averages, how) for the build's "Stunned Recently" lines (the comment above); `stats` PoB's
    STUNNED_FIELDS and "_boss"; `heavy_rate` the build's own Heavy Stuns a second."""
    lines = stunned_recently_lines(texts)
    if not lines:
        return [], ""
    from builder.search import boss_hits, models, objective  # (objective imports this module)

    _, _, deflect = objective.boss_taken(stats)
    landed = boss_hits.stun_land_share(stats) / (_num(stats.get("enemySkillTime")) or 0.7)  # (MECHD33 turn 5)
    # (MECHC78, an OVERCOUNT of the Light Stuns for an Atziri's Step wearer: DEFLECTED_NO_LIGHT_STUN's note)
    keep, deflect, kept = deflect_stun_split({**stats, "_texts": list(texts)}, deflect)
    landed *= keep
    weights = boss_hits.type_shares(boss_hits.boss_name(stats))
    sizes = light_stun_sizes(stats, deflect)  # (MECHD33 turn 4: each source type's whole hit)
    capped = any(NO_LIGHT_AFTER_STUN.match(t.strip()) for t in texts)
    havent = sum(v for v, text, k in lines if k == "havent" and "stun threshold" in text.lower())
    threshold = _num(stats.get("StunThreshold"))

    def light_at(share: float) -> tuple[float, str]:
        scaled = dict(stats)
        if havent > 0 and threshold > 0:  # (the "haven't" bonus at its share of the fight not Stunned Recently)
            scaled["StunThreshold"] = threshold * (100 + havent * (1 - share)) / (100 + havent)
        rate, how = stuns_taken(scaled, sizes, weights, landed)
        return (rate / (1 + RECENT_STUN_SECONDS * rate) if capped and rate > 0 else rate), how

    def stunned(rate: float) -> float:
        return 1 - math.exp(-RECENT_STUN_SECONDS * rate) if rate > 0 else 0.0

    light, light_how = light_at(0.0)
    share = stunned(light + heavy_rate)
    if havent > 0:
        light, light_how = light_at(share)
        share = stunned(light + heavy_rate)
    heavy = stunned(heavy_rate)
    count = RECENT_STUN_SECONDS * (light + heavy_rate)
    scales = {"have": share, "heavy": heavy, "havent": -share, "each": count}
    rows = {"have": f"x {share:.0%} (Stunned Recently)", "heavy": f"x {heavy:.0%} (Heavy Stunned Recently)",
            "havent": f"x {1 - share:.0%} (not Stunned Recently)", "each": f"x {count:.2f} Stuns in the past 4 s"}
    mods, parts = [], []
    for value, text, kind in lines:
        if abs(scales[kind] * value) > 1e-9:
            mods.append(models.line(text, scales[kind] * value))
        parts.append(f"'{value:g}{text[1:]}' {rows[kind]}")
    how = (f"Stunned Recently {share:.0%} of the fight: {light * 60:.1f} Light Stuns a minute at the boss's defence "
           f"cadence ({light_how}{kept})" + (" (none for 4 s after each: your 'cannot be Light Stunned' line)" if capped else "")
           + f" + {heavy_rate * 60:.1f} Heavy Stuns a minute from a raised-shield channel (parries, Refutation and Raise "
           f"Shield taps not added: an undercount); 1 - e^(-4 s x the rate). " + "; ".join(parts)
           + " (PoB's box was never set: the 'haven't' lines counted all fight, the others never; without this: so)")
    return mods, how


# Runic Reprieve's channel time and Heavy Stun (MECHC35; MECHC34's next step: Assumptions.ward_damaged_share channels it
# into the boss's hits, MECHC15, but took neither its time nor its Heavy Stun off the DPS: an OVERCOUNT of DPS for a build
# playing it). RunicReprievePlayer: channel_start_duration_as_%_of_cast_time 200 (the wind-up, CHANNEL_START_REPRIEVE)
# and active_skill_does_not_decay_heavy_stun_during_action (MECHC29's find): each channel blocks one of the boss's hits
# into Ward, and that hit builds Heavy Stun with no decay during it. Channels come one per paid boss hit
# (ward_damaged_share's `paid`, the "when hit" pace, more than 4 s apart at every preset's cadence: the bar empties
# between them, 2 s delay then 50% a second), so a channel stuns only on a hit that fills the bar alone (as the taps and
# parries); its text gives no Evasion clause (no avoidance). Each stun costs PLAYER_HEAVY_STUN_SECONDS of the main skill;
# each channel at least its wind-up (castTime x 2; the hold after it to the hit isn't added: a lower bound, said).
def reprieve_heavy_stun(stats: dict, scale: float, paid: float) -> tuple[float, str]:
    """(share of the fight Heavily Stunned by Runic Reprieve's channels, how) at `paid` channels a second."""
    if paid <= 0:
        return 0.0, ""
    if (worst := on_worst_preset(stats, lambda r: reprieve_heavy_stun(r, scale, paid), lambda v: f"{v:.1%}")) is not None:
        return worst
    buildups, how = hit_mix(stats, scale)
    full = sum(w for w, b in buildups if b >= 1)
    share = min(1.0, paid * full * PLAYER_HEAVY_STUN_SECONDS)
    return share, (f"each Runic Reprieve channel ({paid:.2f} a second) blocks one boss hit into Ward with no Heavy Stun "
                   f"decay; it Heavy Stuns you when that hit fills the bar alone ({how}): {full:.0%} of the boss's hits "
                   f"do, {PLAYER_HEAVY_STUN_SECONDS:g} s each: {share:.1%} of the fight (MEDIUM-LOW; the bar taken as "
                   "empty at each channel)")


# (COV77; the coverage ranking's active_skill_stun_threshold_+%_while_performing_action on Runic Reprieve, MECHD14's routed
# item) Runic Reprieve's OWN "increased Stun Threshold while performing this action" (RunicReprievePlayer's level stat,
# 5 at level 1 to 100 at 20, +2 a quality: PoB act_str.lua's levels; PoB has no statMap entry for it) raises the
# threshold its channels' blocked hits are measured against, as MECHD14's Light Stun reader reads the same stat on the
# other carriers: x(1 + N%), the upper reading (in the game the N% adds to your other increases: MEDIUM).
def reprieve_own_threshold(level_stats: dict | None) -> tuple[float, str]:
    """(Runic Reprieve's own threshold multiplier, what) from its levelStats (level and quality, as the bridge reports)."""
    from builder.search import models

    own = _num((level_stats or {}).get(models.ACTION_STUN_STAT))
    if own <= 0:
        return 1.0, ""
    return 1 + own / 100, f"x{1 + own / 100:.2f} its own {own:g}% increased while channelling (MEDIUM: the upper reading)"


def reprieve_stun_of(build, paid: float) -> tuple[float, str]:
    if paid <= 0:
        return 0.0, ""
    stats, support, texts = _heavy_stun_reads(build, "Runic Reprieve")
    scale, what = heavy_stun_scale(texts, support, channel=True)
    own_level = next((s.get("levelStats") or {} for s in build.call("activeSkills", levelStats=["Runic Reprieve"])["skills"]
                      if s.get("name") == "Runic Reprieve" and not s.get("disabled")), {})
    own_scale, own_what = reprieve_own_threshold(own_level)
    if own_what:
        scale *= own_scale
        what = [*what, own_what]
    share, how = reprieve_heavy_stun(stats, scale, paid)
    how += _biggest_row(stats, lambda s: reprieve_heavy_stun(s, scale, paid)[0], lambda v: f"{v:.1%} of the fight")
    return share, how + (f" (threshold: {', '.join(what)})" if what else "")


# ---------------------------------------------------------------------------------------------------------------------
# Part-time Guard as a play-guide row (MECHC37; the manager's 17 Nov ruling (b) on MECHC36's question: "the floors count
# only what is up all the time, like every other part-time effect (the user's 9 Nov rule). Show the average-uptime Guard
# as a row"). KeywordPopups Guard: "a buffer against damage from Hits ... until the buff expires or is depleted. You can
# only have a single Guard buff at a time ... Your maximum amount of Guard is equal to 200% of your maximum Life" (HIGH).
# PoB counts no PoE2 Guard (PLANS1's kw-guard plan: nothing sets GuardAbsorbLimit / Rate in PoB-PoE2), and the tool feeds
# none to PoB, so a part-time Guard row moves no defence number (Guard up all fight counts since MECHC38: the ruling (ii)
# note at full_guard_mods).
# Guard is in the game's Buff category (RESEARCH29): "Buffs on you expire N% slower" lengthens it (MECHC36's sprint row).
# - Glowswarm (PATCH_CHECK H2-4; patch 0.5.0 gave it the line, 0.5.3 fixed values other than 100% (Loreweave can roll
#   it): "Using a Mana Flask grants Guard equal to 100% of Flask's recovery amount for 4 seconds"; PoB parses it to
#   nothing). Guard per use = N% x the Mana flask's recovery amount (PoB's manaTotal x the build's increased flask Mana
#   recovery: "recovery amount" read as the amount it recovers, MEDIUM) x (1 + increased Guard gained), capped at 200% of
#   maximum Life; up min(1, uses/s x its seconds) of the fight (uses paced by its charges: flasks.uses_per_second). Two
#   such lines sum as one stat (MEDIUM).
# - Jade Heritage + Encase in Jade (PATCH_CHECK L1-3; PLANS4's kw-jade plan; game 26650308 PassiveSkills
#   AscendancyWarrior2Notable3: max_jade_stacks 10, buildup_jade_every_x_ms 1000, additional_physical_damage_reduction_%
#   _per_jade 1; KeywordPopups Jade: "1% additional Physical Damage Reduction per stack. Maximum of 10"; patch 0.3.0:
#   stacks "no longer lost when taking Physical Damage from a Hit"). PoB parses "Gain a stack of Jade every second" to
#   nothing (ModCache 5656, leftover text), so the 10% has counted nowhere: an UNDERCOUNT. Counted: 10 stacks all fight
#   after the first 10 s (Jade is lost only to Encase in Jade, which the headline doesn't press: its Guard is a row,
#   so pressing it only lowers the counted defence), as PhysicalDamageReduction BASE 10 in PoB. (checked: Stats ids with
#   "jade" in game 26650308: max_jade_stacks / buildup_jade_every_x_ms / additional_physical_damage_reduction_%_per_jade
#   only on Jade Heritage, no Mods row; jade_count / virtual_damage_absorbed_per_jade_consumed / mtx_apply_jade_hit_effect
#   on nothing; maximum_life_%_damage_absorbed_per_jade_consumed only on Encase in Jade; patch notes --history "Jade".)
#   Row, with Encase in Jade pressed at 10 Jade: "Consume all stacks of Jade to grant Guard ... for each Jade consumed.
#   You cannot gain Jade stacks while you have Guard" (PoB's gem text; the 0.2.0 rework): Guard (6 + 0.05 x quality)% of
#   maximum Life a Jade (maximum_life_%_damage_absorbed_per_jade_consumed), for its duration D (4 s at level 1 to 4.95 s
#   at 20; PoB grants it at level 1: ModCache 5714), then 10 s to refill: Guard up D / (10 + D), Jade averaging
#   45 / (10 + D) stacks (the ramp 0..10 over 10 s, none while the Guard lasts). Any Guard stops Jade (RESEARCH31 R31-4,
#   MEDIUM): a Guard up all fight zeroes Jade Heritage (Assumptions.wanted); a part-time one leaves gaps it refills in.
MANA_FLASK_GUARD = re.compile(r"^Using a Mana Flask grants Guard equal to (\d+(?:\.\d+)?)% of (?:the )?Flask's recovery "
                              r"amount for (\d+(?:\.\d+)?) seconds$", re.I)
JADE_LINE = re.compile(r"^Gain a stack of Jade every second$", re.I)
JADE_STACKS, JADE_PER_SECOND, JADE_DR = 10, 1.0, 1.0  # Jade Heritage's stats and KeywordPopups Jade (HIGH)
ENCASE_PER_JADE, ENCASE_PER_QUALITY = 6.0, 0.05  # % of maximum Life a Jade; + per quality (PoB other.lua 5667-5669)
ENCASE_SECONDS = 4.0  # level 1 (PoB grants it at level 1); 4.95 s at level 20
GUARD_CAP = 2.0  # x maximum Life (KeywordPopups Guard)


def _guard_inc(lines: list[str]) -> float:
    return sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
               for t in lines if (m := GUARD_GAINED.match(t.strip())))


# Guard up ALL fight (MECHC38; the manager's ruling (ii), 18 Nov 02:30, on MECHC37's question): "Guard at FULL uptime
# (never down in the model) counts in the floors, by rule (b). Part-time Guard stays a row." Counted in PoB's own Guard
# pool (CalcDefence 3040-3070: GuardAbsorbRate BASE, GuardAbsorbLimit BASE; its hit pools take Guard first, 516-582 and
# 2076-2082), at 100% of each hit (KeywordPopups Guard: "taking the damage before your Life or Energy Shield") up to the
# Guard amount: each hit the floors check meets a full Guard (the model's "never down"; a hit spends Guard until the
# next grant, so two hits within one refill meet less: the ruling's reading, named in the row). From
# conditions.FULL_UPTIME (99.5%) of the fight; under it the row alone. One Guard buff at a time (KeywordPopups): only one
# source counts (Glowswarm's is the one that can be up all fight today; Encase in Jade's cycle never is). Any Guard stops
# Jade Heritage's stacks (RESEARCH31 R31-4, MEDIUM): with Guard up all fight Jade isn't counted (Assumptions.wanted).
GUARD_FULL_UPTIME = 0.995  # conditions.FULL_UPTIME


def full_guard_mods(guard: float, up: float) -> list[dict]:
    """PoB's Guard pool for Guard up all fight (the note above): [] under GUARD_FULL_UPTIME or with no Guard."""
    if guard <= 0 or up < GUARD_FULL_UPTIME:
        return []
    from builder.search import models

    return [models.raw_mod("GuardAbsorbRate", "BASE", 100, tag="FullGuard"),
            models.raw_mod("GuardAbsorbLimit", "BASE", round(guard), tag="FullGuard")]


def mana_flask_guard(texts: list[str], amount: float, uses: float, life: float,
                     expiry: tuple[float, str] | None = None) -> tuple[float, float]:
    """(Guard a use, its share of the fight) for "Using a Mana Flask grants Guard equal to N% of Flask's recovery amount
    for N seconds" (mana_flask_guard_row's numbers); (0, 0) without the line."""
    found = [m for t in texts if (m := MANA_FLASK_GUARD.match(t.strip()))]
    if not found:
        return 0.0, 0.0
    pct = sum(float(m.group(1)) for m in found)
    seconds = max(float(m.group(2)) for m in found) * (expiry or (1.0, ""))[0]
    raw = pct / 100 * max(amount, 0.0) * (1 + _guard_inc(texts) / 100)
    return min(raw, GUARD_CAP * max(life, 0.0)), min(1.0, max(uses, 0.0) * seconds)


def mana_flask_guard_row(texts: list[str], amount: float, uses: float, uses_how: str, life: float,
                         expiry: tuple[float, str] | None = None) -> dict | None:
    """The play row for "Using a Mana Flask grants Guard equal to N% of Flask's recovery amount for N seconds" (see the
    note above), or None without the line. `amount`: the Mana flask's recovery a use; `uses`: its uses a second."""
    found = [m for t in texts if (m := MANA_FLASK_GUARD.match(t.strip()))]
    if not found:
        return None
    pct = sum(float(m.group(1)) for m in found)
    seconds = max(float(m.group(2)) for m in found)
    factor, factor_how = expiry or (1.0, "")
    seconds *= factor
    inc = _guard_inc(texts)
    raw = pct / 100 * max(amount, 0.0) * (1 + inc / 100)
    guard, up = mana_flask_guard(texts, amount, uses, life, expiry)
    whole = bool(full_guard_mods(guard, up))
    capped = f" (capped at 200% of maximum Life (or Energy Shield: R33-6) from {raw:,.0f})" if raw > guard + 0.5 else ""
    if guard <= 0 or up <= 0:
        value = "0: " + ("no Mana flask use against the boss" if up <= 0 else "the Mana flask recovers nothing")
    elif whole:
        value = (f"{guard:,.0f} Guard for {seconds:.3g} s a use, up all fight: in the defences (PoB's Guard pool takes "
                 "each hit first)")
    else:
        value = f"{guard:,.0f} Guard for {seconds:.3g} s a use, up {up:.0%} of the fight ({guard * up:,.0f} on average)"
    if whole:
        return {"label": "Guard from Mana Flask use (up all fight: in the defences)*", "value": value,
                "basis": (f"{pct:g}% of the Mana flask's {amount:,.0f} recovery a use"
                          + (f" x {1 + inc / 100:.2f} (increased Guard gained)" if inc else "") + f" = {guard:,.0f} Guard"
                          + capped + f", for {seconds:.3g} s" + (f" ({factor_how})" if factor != 1.0 else "")
                          + f" after each use; {uses:.3f} uses/s ({uses_how}): up all fight, so counted in the defence "
                          "floors (the manager's 18 Nov ruling (ii)) as PoB's Guard pool: 100% of a hit taken from "
                          f"{guard:,.0f} Guard first. Each hit the floors check meets a full Guard; a hit spends it until "
                          "the next use, so two big hits within one use meet less. Without it: no Guard"),
                "confidence": "MEDIUM (the line's words; the use rate from the flask's charges; full Guard at each hit)",
                "play": (f"use the Mana flask whenever it has charges: {guard:,.0f} Guard after each use, up all fight "
                         "(without it: no Guard)")}
    return {"label": "Guard from Mana Flask use (a row, not in the defences)*", "value": value,
            "basis": (f"{pct:g}% of the Mana flask's {amount:,.0f} recovery a use"
                      + (f" x {1 + inc / 100:.2f} (increased Guard gained)" if inc else "") + f" = {guard:,.0f} Guard"
                      + capped + f", for {seconds:.3g} s" + (f" ({factor_how})" if factor != 1.0 else "")
                      + f" after each use; {uses:.3f} uses/s ({uses_how}): up {up:.0%} of the fight. Guard absorbs hits "
                      "until spent; part-time, so it's in no defence floor and not in PoB's numbers (the manager's 17 Nov "
                      "ruling: floors count only what is up all the time); PoB counts no Guard; without it: none"),
            "confidence": "MEDIUM (the line's words; the use rate from the flask's charges)",
            "play": (f"use the Mana flask whenever it has charges: {guard:,.0f} Guard after each use, up {up:.0%} of "
                     "the fight (without it: no Guard)" if guard > 0 and up > 0 else "")}


# Scold's Bridle (MECHC37; COV40's routed OVERCOUNT): "Take (25-100)% of Mana Costs you pay for Skills as Physical Damage"
# (PoB parses ManaCostAsPhysical with leftover text, ModCache 9577, so it never applies it: LANE_RULES "PoB never applies
# a line it parses only in part"). Counted: N% x PoB's ManaPerSecondCost (the main skill's Mana cost x its uses a second)
# as Physical damage, one loss per use (the main skill's Speed), through Heartbound Loop's path (PoB's Physical degen for
# the totals, Build.added_stats' SelfDamageEvents for the Recharge stops). Other skills' costs not counted (an
# undercount of the damage, named); Armour not applied to a self-inflicted loss (UNVERIFIED, the cautious side).
# (checked: Stats ids holding "mana_cost" with "physical" / "damage" in game 26650308: skills_deal_you_x%_of_mana_cost_
# as_physical_damage on one Mods row, UniquePhysicalDamageOnSkillUse1, no PassiveSkills / SoulCoreStats row (the rest
# are added-damage stats); PoB-PoE2 Uniques: Scold's Bridle only.)
COST_DAMAGE = re.compile(r"^Take (\d+(?:\.\d+)?)% of Mana Costs you pay for Skills as Physical Damage$", re.I)


def cost_damage(texts: list[str], stats: dict) -> tuple[float, float, list[dict]]:
    """(Physical damage a second, losses a second, notes) from COST_DAMAGE lines; zeros without one."""
    pct = sum(float(m.group(1)) for t in texts if (m := COST_DAMAGE.match(t.strip())))
    if pct <= 0:
        return 0.0, 0.0, []
    paid = max(_num(stats.get("ManaPerSecondCost")), 0.0)
    uses = max(_num(stats.get("Speed")), 0.0) if paid > 0 else 0.0
    taken = pct / 100 * paid
    return taken, uses, [{
        "label": "Mana costs taken as Physical damage (Scold's Bridle)*", "value": f"{taken:,.0f} Physical damage a second",
        "basis": (f"{pct:g}% of the {paid:,.1f} Mana a second your main skill's costs take ({uses:.2f} uses a second, one "
                  "loss each, which resets Recharge as a hit does); other skills' costs not counted (an undercount); "
                  "Armour not applied (UNVERIFIED); PoB parses the line only in part and never applies it; without it: 0"),
        "confidence": "MEDIUM (the line's words; the main skill's costs only)",
        "play": (f"every cast costs you {pct:g}% of its Mana cost in Life / Energy Shield: {taken:,.0f} a second"
                 if taken > 0 else "")}]


# Pyromantic Pact's self-hit (MECHC51; plans/un-pyromantic-pact.md (b), an OVERCOUNT of survival: only text in a note
# before). AscendancyWitch1Notable7: "Take maximum Life and Energy Shield as Fire Damage when Infernal Flame reaches
# maximum" (hit_for_%_max_life_es_on_max_infernal_flame 100, game 26650308; PoB parses it only in part, ModCache 7778,
# so it never applies it). Infernal Flame fills with the skill costs (1 Flame a Mana of cost, MEDIUM, models.
# archon_sources' cycle) to 2 x maximum Mana, so one hit of (maximum Life + maximum ES) every 2 x Mana / ManaPerSecondCost
# s (the main skill's costs; other skills' not counted, the lower reading). In PoB as Fire damage taken per second (its
# Fire resistance and damage-over-time-taken modifiers applied, standing in for the hit's mitigation, MEDIUM) and one
# event a cycle for the Recharge stops (Build.added_stats' Fire path, beside Fireflower's). The 0.5.0b Hotfix 2 fix
# ("some sources of damage like Pyromantic Pact would not deal damage within boss arenas") means it lands on a boss.
# Row: pausing near the top (models.FLAME_MANAGED's play row) avoids the reset: no hit. No skill cost: no Flame, no hit.
# (MECHC103, R10, 1.0.0 line 753, an OVERCOUNT under 1.0) "The Pyromantic Pact Ascendancy Passive Skill has been
# reworked, it now grants the Pyromantic Pact Skill, and Gain 5% of Damage as Extra Fire Damage": its 0.5 lines (no Mana
# spent for Skill costs, the Infernal Flame cycle, the self-hit at maximum) are gone in 1.0. Every reader of these two
# patterns (here, Assumptions' cost_pools_replaced / Rite of Restoration / the sustain caps, conditions.SIGIL_PACT,
# models.flame_rules) sees no line under rules10.on(); POE2_RULES=0.5 reads them as before. (checked: Stats ids holding
# infernal_flame / pyromantic over the game export 26744644's Mods, PassiveSkills and every table with a stat column:
# infernal_flame_instead_of_mana_at_%_ratio, lose_%_of_infernal_flame_on_reaching_max, lose_%_of_max_infernal_flame_
# per_minute and hit_for_%_max_life_es_on_max_infernal_flame sit on AscendancyWitch1Notable7 (Pyromantic Pact) alone;
# PoB's ModCache 7777-7780 / 8576 leave every form unparsed; second source: the 1.0.0 line, which reworks that node.)
class Rules05Line:
    """A compiled pattern that matches only under the 0.5 rules (rules10.on() False): for lines 1.0 removed."""

    def __init__(self, pattern: re.Pattern):
        self.pattern = pattern

    def _live(self) -> bool:
        from builder import rules10
        return not rules10.on()

    def search(self, text, *args):
        return self.pattern.search(text, *args) if self._live() else None

    def match(self, text, *args):
        return self.pattern.match(text, *args) if self._live() else None


PACT_NO_MANA = Rules05Line(re.compile(r"Gain Infernal Flame instead of spending Mana for Skill costs", re.I))
PACT_SELF_HIT = Rules05Line(re.compile(r"Take maximum Life and Energy Shield as Fire Damage when Infernal Flame reaches "
                                       r"maximum", re.I))


def pact_self_hit(texts: list[str], stats: dict) -> tuple[float, float, list[dict]]:
    """(Fire damage a second before mitigation, hits a second, notes) for PACT_SELF_HIT; zeros without the line."""
    if not any(PACT_SELF_HIT.search(t) for t in texts):
        return 0.0, 0.0, []
    mana, cost = max(_num(stats.get("Mana")), 0.0), max(_num(stats.get("ManaPerSecondCost")), 0.0)
    pool = max(_num(stats.get("Life")), 0.0) + max(_num(stats.get("EnergyShield")), 0.0)
    cycle = 2 * mana / cost if mana > 0 and cost > 0 else 0.0
    if cycle <= 0 or pool <= 0:
        return 0.0, 0.0, [{
            "label": "Pyromantic Pact: the Fire hit at maximum Infernal Flame*", "value": "none",
            "basis": "the main skill costs no Mana, so no Infernal Flame is gained and the bar never resets",
            "confidence": "MEDIUM", "play": ""}]
    if any(PACT_NO_MANA.search(t) for t in texts) and not any(  # (the Pact's lines read only with the Pact: flame_rules)
            re.match(r"^Lose all Infernal Flame on reaching maximum Infernal Flame$", t.strip(), re.I) for t in texts):
        return 0.0, 0.0, [{  # (MECHC72: no reset line, Flame stays at its maximum: one hit a fight, read as none)
            "label": "Pyromantic Pact: the Fire hit at maximum Infernal Flame*", "value": "once a fight",
            "basis": ("no \"Lose all Infernal Flame on reaching maximum\" line: Flame reaches its maximum once and stays, "
                      "so the hit comes once a fight (not counted as a rate)"), "confidence": "MEDIUM", "play": ""}]
    taken, hits = pool / cycle, 1 / cycle
    return taken, hits, [{
        "label": "Pyromantic Pact: the Fire hit at maximum Infernal Flame*",
        "value": f"a Fire hit of {pool:,.0f} every {cycle:.1f} s ({taken:,.0f} a second before your Fire resistance)",
        "basis": (f"Infernal Flame fills to 2 x {mana:,.0f} Mana at {cost:,.1f} Mana of costs a second (the main skill's; "
                  "1 Flame a Mana, MEDIUM) and resets, dealing your maximum Life and Energy Shield as Fire damage; "
                  "counted as Fire damage taken a second after your Fire resistance, one hit a cycle for Recharge. Row: "
                  "pausing near the top (the play guide's row) avoids it: none. PoB parses the line only in part and "
                  "never applies it"),
        "confidence": "MEDIUM (the cycle; the hit's size HIGH)",
        "play": (f"Pyromantic Pact: at full Infernal Flame you take a Fire hit of your Life and Energy Shield "
                 f"({pool:,.0f}) every {cycle:.1f} s; pause near the top to avoid it")}]


# Reflected Poison (MECHC37; COV40's routed OVERCOUNT: a Vaal-mutated Hand Wraps line, "Poison you inflict is Reflected to
# you"; PoB parses it to nothing, ModCache 8940). Each Poison your main skill inflicts on the boss lands on you too: Chaos
# damage over time on Life only ("Damage from Poison bypasses Energy Shield", KeywordPopups Poison), at PoB's poison
# damage a second against the boss (TotalPoisonDPS, else PoisonDPS: after the boss's own Chaos resistance and damage-taken
# modifiers, where the game's reflected magnitude has neither: the lower reading where the boss resists Chaos, LOW-MEDIUM)
# through Build.added_stats' SelfPoisonPerSecond, then your Chaos damage-over-time multiplier. Other skills' Poisons
# not counted (an undercount, named).
REFLECT_POISON = re.compile(r"^Poison you inflict is Reflected to you$", re.I)
REFLECT_POISON_FIELDS = ("TotalPoisonDPS", "PoisonDPS", "PoisonStackPotential", "PoisonStacksMax", "SelfPoisonDuration",
                         "PoisonAvoidChance")  # (MECHD30: the Poisoned share for Heartstopper, below)


def reflected_poison(texts: list[str], stats: dict) -> tuple[float, list[dict]]:
    """(Chaos damage a second on your Life before your damage-over-time modifiers, notes) from REFLECT_POISON."""
    if not any(REFLECT_POISON.match(t.strip()) for t in texts):
        return 0.0, []
    dps = max(_num(stats.get("TotalPoisonDPS")) or _num(stats.get("PoisonDPS")), 0.0)
    # (MECHD30; Heartstopper's DoTs together, objective.heartstopper_together) the share of the fight you're Poisoned:
    # poisons_on_you's uncapped count n on you on average, P(at least one) = 1 - e^-n (Poisson, LOW-MEDIUM), each
    # Poison's length the base (boss_hits.poison_seconds(): 4 s under 1.0, 2 s under 0.5) x your Poison duration on you; no stack read: no uptime handed out (the DoT alone)
    from builder.search import boss_hits

    count = poisons_on_you(stats)[1]
    hidden = ({boss_hits.DOT_UPTIME_KEY: ("Poison", 1 - math.exp(-count), boss_hits.poison_seconds() * (
        (_num(stats.get("SelfPoisonDuration")) or 100.0) / 100)), boss_hits.DOT_SOURCE_KEY: "you"}
        if dps > 0 and count > 0 else {})  # (MECHD31, A66-100: your own Poison, independent of the boss's)
    return dps, [{**hidden,
        "label": "Your Poisons reflected to you*", "value": f"{dps:,.0f} Chaos damage a second on Life",
        "basis": (f"your main skill's Poison on the boss, {dps:,.0f} a second (PoB's), lands on you too: Life only (Poison "
                  "bypasses Energy Shield), before your Chaos resistance and damage-over-time modifiers; PoB's figure is "
                  "after the boss's Chaos resistance (the lower reading if it resists); other skills' Poisons not "
                  "counted; PoB counts none; without it: 0"),
        "confidence": "LOW-MEDIUM (the magnitude reading)",
        "play": (f"your own Poisons hit you for {dps:,.0f} Chaos damage a second" if dps > 0 else "")}]


# "Per Poison on you" (MECHC43; RESEARCH33 R33-19 cultivated-handwraps-per-poison-frozen.md, MEDIUM-HIGH: OBTAINABLE, narrowly:
# a Vaal Cultivation Orb on a Corrupted Snakebite worn as Fists of Stone, Way of the Stonefist; at most 2 Cultivated
# lines; MECH89's never-on rows; PoB parses the three lines but counts 0: nothing writes multiplierPoisonOnSelf, so its
# Multiplier:PoisonStacks stays 0 (ModCache 1661 Movement Speed, 2290 Damage: AUDIT71 A67-90 / AUDIT72), an
# UNDERCOUNT). The three hand-wraps lines (PoB ModItem 2222-2224:
# HandWrapsUniqueMutatedVaal*) each come with "Poison you inflict is Reflected to you", so the Poisons on you are the
# build's own (no flat rate): the main skill's Poisons on the boss (PoB's PoisonStackPotential x PoisonStacksMax: its
# applications over the Poison's duration), each lasting x your Poison duration on you (PoB's SelfPoisonDuration %),
# capped at your Poisons-at-once limit (PoisonStacksMax: the lower reading, MEDIUM-LOW; MECHC35 took Poisons on you as all
# stacking, here the cap is the headline and the uncapped count a row). Other skills' Poisons not counted (an
# undercount). Reflected Poisons the line avoids (PoB's PoisonAvoidChance) are taken off. Damage: plain "N% increased
# Damage" at the average count, up to the line's maximum. Chaos Resistance: a ROW (a defence from a count that rises and
# falls: the floors count what is up all fight). Movement Speed: a row (no number of ours reads it). Their cost, the
# reflected Poison's damage, is reflected_poison's (above). The fixed Exclusive __1 lines (15% / +1% / 10%) are PoE1
# leftovers (R33-19: UNREACHABLE); the patterns read them too if one ever appears.
PER_POISON_DAMAGE = re.compile(r"^(\d+(?:\.\d+)?)% increased Damage for each Poison on you up to a maximum of "
                               r"(\d+(?:\.\d+)?)%$", re.I)
PER_POISON_SPEED = re.compile(r"^(\d+(?:\.\d+)?)% increased Movement Speed for each Poison on you up to a maximum of "
                              r"(\d+(?:\.\d+)?)%$", re.I)
PER_POISON_CHAOS = re.compile(r"^\+(\d+(?:\.\d+)?)% to Chaos Resistance per Poison on you$", re.I)
PER_POISON_FIELDS = ("PoisonStackPotential", "PoisonStacksMax", "SelfPoisonDuration", "PoisonAvoidChance")


def poisons_on_you(stats: dict) -> tuple[float, float, str]:
    """(Poisons on you, capped; uncapped; how) from your main skill's Poisons reflected (the note above)."""
    most = max(_num(stats.get("PoisonStacksMax")), 0.0)
    potential = max(_num(stats.get("PoisonStackPotential")), 0.0)
    scale = (_num(stats.get("SelfPoisonDuration")) or 100.0) / 100
    kept = 1 - min(max(_num(stats.get("PoisonAvoidChance")), 0.0), 100.0) / 100
    uncapped = potential * most * scale * kept
    capped = min(uncapped, most) if most > 0 else 0.0
    return capped, uncapped, (f"your main skill's Poisons on the boss ({potential * most:.2f} at once: PoB's stack potential "
                              f"x its {most:g} limit) reflected to you, x{scale:.2f} Poison duration on you"
                              + (f", {1 - kept:.0%} avoided" if kept < 1 else "")
                              + f": {uncapped:.2f} on you, capped at your {most:g} Poisons at once: {capped:.2f}")


def per_poison_lines(texts: list[str], stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, rows) for the PER_POISON_* lines (the note above); nothing without one."""
    from builder.search import models

    stripped = [t.strip() for t in texts]
    damage = [(float(m.group(1)), float(m.group(2))) for t in stripped if (m := PER_POISON_DAMAGE.match(t))]
    speed = [(float(m.group(1)), float(m.group(2))) for t in stripped if (m := PER_POISON_SPEED.match(t))]
    chaos = [float(m.group(1)) for t in stripped if (m := PER_POISON_CHAOS.match(t))]
    if not (damage or speed or chaos):
        return [], []
    count, uncapped, how = poisons_on_you(stats)
    reflected = any(REFLECT_POISON.match(t) for t in stripped)
    if not reflected:
        count, uncapped, how = 0.0, 0.0, "no line reflects your Poisons to you and nothing else Poisons you here: 0"
    mods, rows = [], []
    for each, top in damage:
        got, other = min(each * count, top), min(each * uncapped, top)
        if got > 0:
            mods.append(models.line("1% increased Damage", got))
        rows.append({"label": f"{each:g}% increased Damage for each Poison on you (up to {top:g}%)*",
                     "value": f"{got:.1f}% increased Damage", "basis": f"{how}; row, every Poison on you counted (no "
                     f"limit): {other:.1f}%; PoB counts none",
                     "confidence": "MEDIUM-LOW (R33-19 obtainable MEDIUM-HIGH; the count's cap MEDIUM-LOW)",
                     "play": "Keep Poisoning the boss: your Poisons reflect onto you and feed it" if got > 0 else ""})
    for each, top in speed:
        # (COV82; the manager's ruling 10 Dec 03:55: movement speed moves DPS through coverage.MOVEMENT_READERS) applied
        # at the average count, as the Damage line is (before: a row, "movement isn't scored"). (AUDIT71 A67-90) PoB DOES
        # parse it (ModCache 1661: MovementSpeed INC per Multiplier:PoisonStacks, limit 50) but counts 0 because nothing
        # writes multiplierPoisonOnSelf ("# of Poison on You", ConfigOptions 1116, which also implies Poisoned); were
        # that box ever written, this line and the Damage line would count twice
        got = min(each * count, top)
        if got > 0:
            mods.append(models.line("1% increased Movement Speed", got))
        rows.append({"label": f"{each:g}% increased Movement Speed for each Poison on you (up to {top:g}%)*",
                     "value": f"{got:.1f}% increased Movement Speed",
                     "basis": (f"{how}; PoB parses it on Multiplier:PoisonStacks but counts 0 (its '# of Poison on "
                               "You' box is never set); read by the movement models (Volt, the walk back, ...)"),
                     "confidence": "MEDIUM-LOW", "play": ""})
    for each in chaos:
        rows.append({"label": f"+{each:g}% to Chaos Resistance per Poison on you (a row)*",
                     "value": f"+{each * count:.1f}% Chaos Resistance on average",
                     "basis": (f"{how}; the count rises and falls with your Poisons, so it is a row, not in the floors "
                               f"or PoB's numbers (every Poison counted: +{each * uncapped:.1f}%)"),
                     "confidence": "MEDIUM-LOW", "play": ""})
    return mods, rows


def jade_heritage(texts: list[str], life: float, quality: float = 0.0, seconds: float = ENCASE_SECONDS,
                  expiry: tuple[float, str] | None = None) -> tuple[float, dict | None]:
    """(Physical Damage Reduction % counted, the row) for Jade Heritage (see the note above): (0, None) without it."""
    if not any(JADE_LINE.match(t.strip()) for t in texts):
        return 0.0, None
    counted = JADE_STACKS * JADE_DR
    factor, factor_how = expiry or (1.0, "")
    length = seconds * factor
    refill = JADE_STACKS / JADE_PER_SECOND
    cycle = refill + length
    per = ENCASE_PER_JADE + ENCASE_PER_QUALITY * quality
    inc = _guard_inc(texts)
    guard = min(JADE_STACKS * per / 100 * max(life, 0.0) * (1 + inc / 100), GUARD_CAP * max(life, 0.0))
    up = length / cycle
    stacks = (refill * (JADE_STACKS - 1) / 2) / cycle  # (0, 1, ..., 9 stacks a second each while refilling: 45)
    return counted, {
        "label": "Jade Heritage: Jade stacks*", "value": f"{counted:g}% additional Physical Damage Reduction (10 Jade)",
        "basis": (f"a Jade a second up to {JADE_STACKS} (Jade Heritage), {JADE_DR:g}% additional Physical Damage "
                  f"Reduction each (KeywordPopups Jade), kept when hit (patch 0.3.0): {counted:g}% all fight after the "
                  "first 10 s, counted in PoB (it parses the line to nothing). Encase in Jade isn't pressed in the "
                  "headline: its Guard is part-time, so a row only (the manager's 17 Nov ruling), and pressing it spends "
                  f"the Jade. Row, pressing Encase in Jade at {JADE_STACKS} Jade: {guard:,.0f} Guard "
                  f"({per:g}% of maximum Life a Jade" + (f", x {1 + inc / 100:.2f} increased Guard gained" if inc else "")
                  + f") for {length:.3g} s" + (f" ({factor_how})" if factor != 1.0 else "")
                  + f" (level 1, as PoB grants it; 4.95 s at level 20), then {refill:g} s to refill (no Jade while "
                  f"Guarded): Guard up {up:.0%} of the fight, Jade averaging {stacks:.1f} stacks ({stacks * JADE_DR:.1f}% "
                  "reduction)"),
        "confidence": "HIGH (Jade's stats) / MEDIUM (the cycle row)",
        "play": (f"without Encase in Jade (counted): {counted:g}% Physical Damage Reduction all fight; with it pressed "
                 f"every {cycle:.3g} s: {guard:,.0f} Guard up {up:.0%} of the fight, but only {stacks * JADE_DR:.1f}% "
                 "reduction on average")}


# Bulwark (MECHC38; COV40's routed UNDERCOUNT, 18.0): "Take N% less Damage from Hits while Dodge Rolling" (PoB: MORE
# DamageTakenWhenHit under Condition InDodgeRoll, ModCache 9581, which nothing sets). Dodge rolling is part of the fight
# (Search.rolling_share's "Time spent dodge rolling" row), so by the user's 9 Nov rule (floors count only what is up all
# fight) it stays out of the floors and PoB's numbers: a row with the time-weighted figure, rolling share x N% (the hits
# that land while rolling taken as spread evenly over the fight: MEDIUM-LOW). Not rolling: 0.
ROLLING_LESS = re.compile(r"^Take (\d+(?:\.\d+)?)% less Damage from Hits while Dodge Rolling$", re.I)


def rolling_less_row(less: float, rolling: float) -> dict:
    """The play row for ROLLING_LESS at the build's rolling share (0..1)."""
    rolling = min(max(rolling, 0.0), 1.0)
    return {"label": "Less damage from hits while Dodge Rolling (a row, not in the defences)*",
            "value": (f"{less:g}% less while rolling, {rolling:.0%} of the fight: {less * rolling:.1f}% less on average"
                      if rolling > 0 else f"0: the build doesn't dodge roll ({less:g}% less while rolling)"),
            "basis": (f"{less:g}% less damage from hits while Dodge Rolling x the {rolling:.0%} of the fight spent rolling "
                      "(the hits that land while rolling taken as spread evenly); part-time, so in no defence floor and "
                      "not in PoB's numbers (the floors count only what is up all fight); without it: 0"),
            "confidence": "MEDIUM-LOW (the rolling share; the hits' timing)",
            "play": (f"dodge roll through the boss's hits: {less:g}% less damage from those that land while rolling"
                     if rolling > 0 else "")}


# Charms' "Also grants N Guard" (MECHC38; COV41's routed UNDERCOUNT: CharmGuardWhileActive1-6, a charm prefix; PoB parses it
# to nothing, ModCache 6552-6557): N Guard x (1 + increased Guard gained) while the charm's effect is up (the charm's
# own uptime, flasks.uptime: its uses at its charges and its trigger, x its duration), capped at 200% of maximum Life
# (KeywordPopups Guard). Part-time: a row (the manager's 17 Nov ruling (b)); up all fight (99.5%+): in the floors through
# PoB's Guard pool (full_guard_mods, ruling (ii)); with two Guard sources up all fight the larger counts (one Guard buff at
# a time). The Guard lasting exactly the charm's effect is MEDIUM (the line reads as part of the charm's effect).
CHARM_GUARD = re.compile(r"^Also grants (\d+) Guard\s*$", re.I | re.M)


def charm_guard_row(name: str, amount: float, texts: list[str], up: float, life: float) -> tuple[float, dict]:
    """(the Guard while the charm is up, its play row) for CHARM_GUARD (the note above)."""
    inc = _guard_inc(texts)
    raw = amount * (1 + inc / 100)
    guard = min(raw, GUARD_CAP * max(life, 0.0))
    whole = bool(full_guard_mods(guard, up))
    label = ("Guard from a charm (up all fight: in the defences)*" if whole
             else "Guard from a charm (a row, not in the defences)*")
    value = (f"{guard:,.0f} Guard, up all fight: in the defences (PoB's Guard pool takes each hit first)" if whole
             else f"{guard:,.0f} Guard while {name} is up, {up:.0%} of the fight ({guard * up:,.0f} on average)")
    return guard, {"label": label, "value": value,
                   "basis": (f"{name}: Also grants {amount:g} Guard" + (f" x {1 + inc / 100:.2f} (increased Guard gained)"
                                                                         if inc else "")
                             + (f", capped at 200% of maximum Life (or Energy Shield: R33-6) from {raw:,.0f}"
                                if raw > guard + 0.5 else "")
                             + f", while the charm's effect is up ({up:.0%} of the fight, its uses and duration); "
                             + ("up all fight, so counted in the defence floors (the manager's 18 Nov ruling (ii))"
                                if whole else "part-time, so in no defence floor (the manager's 17 Nov ruling (b))")
                             + "; PoB counts none; without it: no Guard"),
                   "confidence": "MEDIUM (the Guard lasting the charm's effect; the charm's uptime)",
                   "play": (f"keep {name} up: {guard:,.0f} Guard while it lasts (without it: no Guard)" if up > 0 else "")}


# Emergent Vigour (MECHC38; COV41's routed UNDERCOUNT, 6.0): the rune's "Gain Maximum Energy Shield equal to 50% of total
# Strength Requirements of Equipped Armour Items" (PoB ModRunes.lua 8697-8724: one trade line, two text lines, neither
# parsed, so it never counts). PoB's own form for Armour ("Gain Armour equal to 150% of total Strength Requirements of
# Equipped Boots, Gloves and Helmet", ModCache 7739) is Armour BASE x its StrRequirementsOn<slot> outputs (CalcPerform
# 1940: each equipped item's Strength requirement after its requirement modifiers); this mirrors it: EnergyShield BASE =
# N% x the sum over the armour slots. Which slots are "Armour Items": Helmet, Body Armour, Gloves, Boots counted; a
# Shield / Buckler / Focus in the off hand not counted (UNVERIFIED whether the game counts them: the lower reading).
VIGOUR_FIRST = re.compile(r"^Gain Maximum Energy Shield equal to (\d+(?:\.\d+)?)% of total(?: Strength Requirements of "
                          r"Equipped Armour Items)?$", re.I)
VIGOUR_SECOND = re.compile(r"^Strength Requirements of Equipped Armour Items$", re.I)
VIGOUR_SLOTS = ("Helmet", "Body Armour", "Gloves", "Boots")
VIGOUR_FIELDS = tuple(f"StrRequirementsOn{slot}" for slot in VIGOUR_SLOTS)
# (MECHC39, R31-13 (b): KeywordPopups EquipArmour, "Armour ... include Helmets, Body Armours, Gloves, Boots, Shields and
# Foci"; Bucklers are Shields: HIGH) the off hand counts when it holds a Shield or Focus
VIGOUR_OFFHAND_FIELD = "StrRequirementsOnWeapon 2"
VIGOUR_OFFHAND_TYPES = ("Shield", "Focus")


def emergent_vigour(texts: list[str], stats: dict, off_hand_armour: bool = False) -> tuple[float, dict | None]:
    """(maximum Energy Shield to add as PoB's EnergyShield BASE, its row) for Emergent Vigour (the note above); (0, None)
    without the line. `stats`: PoB's VIGOUR_FIELDS."""
    lines = [t.strip() for t in texts]
    found = [m for t in lines if (m := VIGOUR_FIRST.match(t))]
    if not found or not (any("Strength Requirements" in m.group(0) for m in found)
                         or any(VIGOUR_SECOND.match(t) for t in lines)):
        return 0.0, None
    pct = sum(float(m.group(1)) for m in found)
    reqs = {slot: max(_num(stats.get(field)), 0.0) for slot, field in zip(VIGOUR_SLOTS, VIGOUR_FIELDS)}
    if off_hand_armour:  # (a Shield or Focus: R31-13 (b))
        reqs["off-hand Shield / Focus"] = max(_num(stats.get(VIGOUR_OFFHAND_FIELD)), 0.0)
    total = sum(reqs.values())
    es = pct / 100 * total
    return es, {"label": "Emergent Vigour: Energy Shield from Strength requirements*",
                "value": f"+{es:,.0f} maximum Energy Shield (base, before your increases)",
                "basis": (f"{pct:g}% of the {total:,.0f} total Strength requirement of your equipped armour ("
                          + ", ".join(f"{slot} {v:,.0f}" for slot, v in reqs.items() if v) + ") = "
                          f"{es:,.0f}, as PoB's own Armour form of the line (EnergyShield BASE, scaled by your increased "
                          "Energy Shield); an off-hand Shield / Focus counts (KeywordPopups EquipArmour: HIGH); PoB parses none of it; "
                          "without it: 0"),
                "confidence": "MEDIUM (the slots; base vs final Energy Shield read as PoB reads the Armour form)",
                "play": ""}


# Soul Mantle (MECHC38; COV40's routed OVERCOUNT, a drawback no model read; RESEARCH31 R31-2,
# research/soul-mantle-totem-curses.md; the manager 02:47 18 Nov): "Inflicts a random Curse on you when your Totems die,
# ignoring Curse limit" (game 26650308 UniqueRandomlyCursedWhenTotemsDie1, randomly_cursed_when_totems_die_curse_level 1;
# PoB parses nothing). Curse LEVEL 1 (HIGH): Enfeeble 20% less damage dealt, Temporal Chains 40% less action speed,
# Elemental Weakness -40% to all Elemental Resistances, Vulnerability -16 Armour, Despair -35% Chaos Resistance, 6 s each
# (GrantedEffectStatSetsPerLevel level 1); the pool isn't in the data: the five, equally likely (MEDIUM-LOW); they stack.
# A totem expiring or being replaced counts as dying (MEDIUM): deaths a second from the shared rate (MECHC41:
# assumptions.totem_deaths / models.totem_deaths, MECHB39: every totem skill's totems up over their own durations,
# re-placed as they expire or at the search's chosen press rate); Splinter Totem's dying splinters not counted (an
# undercount of the drawback, named); boss kills of totems not counted (LOW, no source). Each
# curse up 1 - e^(-deaths x D / 5), D = 6 s x your "Duration of Curses on you", x your "effect of Curses on you"; immune
# to Curses: none. Counted (the manager's ruling: "curses land" is the HEADLINE): the average in the headline (Damage /
# ActionSpeed MORE, the resistances and Armour BASE), each curse up 7%+ IN FULL in the defence floors (ruling (i)'s
# reading for a harm, the same floor-only switch as the boss's Shock: Assumptions.ledger_part_time under
# SOUL_MANTLE_FLOOR_KEY); "N% increased (Totem) Damage per Curse on you" at the expected count (PoB's
# Multiplier:CurseOnSelf). Row: since 0.3.0 a level-1 curse "does not apply to enemies above level 20"; if that gate also
# holds for curses on a player above level 20, the drawback is 0 (UNVERIFIED either way).
SOUL_MANTLE = re.compile(r"^Inflicts a random Curse on you when your Totems die(?:, ignoring Curse limit)?$", re.I)
SOUL_MANTLE_FLOOR_KEY = "SoulMantleCursesInFullForTheFloors"
# (ITEMS30, an OVERCOUNT in 417489783) Dreamer's Benediction under Way of the Stonefist: "A random Curse is inflicted on you
# when you use a Skill, ignoring Curse Limit" (game 27491293 and 27643583 HandWrapsUniqueReducedLocalAttributeRequirements7,
# stat randomly_curse_self_on_skill_use 1; poe2db the same words). Read as Soul Mantle's, one random curse a skill use. Its
# curses' LEVEL isn't in the data: level 1, as Soul Mantle's (UNVERIFIED; a higher level would cost more).
SKILL_CURSE = re.compile(r"^A random Curse is inflicted on you when you use a Skill(?:, ignoring Curse limit)?$", re.I)


def random_curses(texts: list[str]) -> str:
    """The items whose line puts random Curses on you ("" for none): Soul Mantle, Dreamer's Benediction."""
    lines = [t.strip() for t in texts]
    return " and ".join(name for name, line in (("Soul Mantle", SOUL_MANTLE), ("Dreamer's Benediction", SKILL_CURSE))
                        if any(line.match(t) for t in lines))


SOUL_CURSES = (  # (name, PoB mod name, kind, value at level 1, what)
    ("Enfeeble", "Damage", "MORE", -20.0, "20% less damage dealt"),
    ("Temporal Chains", "ActionSpeed", "MORE", -40.0, "40% less action speed"),
    ("Elemental Weakness", "ElementalResist", "BASE", -40.0, "-40% to all Elemental Resistances"),
    ("Vulnerability", "Armour", "BASE", -16.0, "-16 Armour"),
    ("Despair", "ChaosResist", "BASE", -35.0, "-35% Chaos Resistance"),
)
SOUL_CURSE_SECONDS = 6.0
CURSE_EFFECT_ON_YOU = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) effect of Curses on you$", re.I)
CURSE_DURATION_ON_YOU = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Duration of Curses on you$", re.I)
CURSE_IMMUNE = re.compile(r"^(?:You are )?(?:Immune to Curses|Unaffected by Curses)$", re.I)
PER_CURSE_ON_YOU = re.compile(r"per Curse on you$", re.I)


def soul_mantle(texts: list[str], deaths: float, deaths_how: str, full: bool = False) -> tuple[list[dict], float, list[dict]]:
    """(PoB mods, the share of the fight the most-up curse is on you (for the floors' switch; 0 under 7%), rows) for Soul
    Mantle (the note above). `full`: the floors' recalculation (each curse up 7%+ in full). (ITEMS30) And for Dreamer's
    Benediction, whose curses come at your skill uses: `deaths` is the curses landing on you a second, whichever brings them."""
    from builder.search import models

    lines = [t.strip() for t in texts]
    item = random_curses(lines)
    if not item:
        return [], 0.0, []
    totems = item == "Soul Mantle"

    def signed(pattern) -> float:
        return sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                   for t in lines if (m := pattern.match(t)))

    effect = max(1 + signed(CURSE_EFFECT_ON_YOU) / 100, 0.0)
    seconds = SOUL_CURSE_SECONDS * max(1 + signed(CURSE_DURATION_ON_YOU) / 100, 0.0)
    immune = any(CURSE_IMMUNE.match(t) for t in lines)
    k = len(SOUL_CURSES)
    up = 0.0 if immune or deaths <= 0 else 1 - math.exp(-deaths * seconds / k)
    whole = 0.07 <= up < 0.995
    scale = 1.0 if (full and whole) else up
    mods = [models.raw_mod(name, kind, value * effect * scale, tag="SoulMantle")
            for _, name, kind, value, _ in SOUL_CURSES if up > 0]
    count = k * up
    if count > 0 and any(PER_CURSE_ON_YOU.search(t) for t in lines):
        mods.append(models.raw_mod("Multiplier:CurseOnSelf", "BASE", count, tag="SoulMantle"))
    each = "; ".join(f"{c} {what}" for c, _, _, _, what in SOUL_CURSES)
    if immune:
        value = "none: you're immune to Curses"
    elif up <= 0:
        value = f"none: no totem dies ({deaths_how})" if totems else f"none: no skill used ({deaths_how})"
    else:
        value = (f"each of 5 curses on you {up:.0%} of the fight ({count:.2f} on average): {20 * effect * up:.1f}% less "
                 f"damage, {40 * effect * up:.1f}% less action speed, {40 * effect * up:.0f}% lower elemental and "
                 f"{35 * effect * up:.0f}% lower Chaos resistance on average"
                 + ("; the defence floors read each in full" if whole else ""))
    when = ("when your totems die" if totems else "when your totems die and when you use a Skill" if " and " in item
            else "when you use a Skill")
    events = (f"{deaths:.3f} totem deaths a second ({deaths_how}; expiry and replacement count as dying, MEDIUM, R31-2)" if totems
              else f"{deaths:.3f} curses a second ({deaths_how}; their level isn't in the game's data, UNVERIFIED)")
    rows = [{"label": f"{item}: random Curses on you {when}*", "value": value,
             "basis": (f"{events}, each a random level-1 curse of five, equally likely (MEDIUM-LOW: {each}), "
                       f"{seconds:g} s each, x{effect:.2f} effect on you; they stack (ignoring the Curse limit): each up "
                       f"1 - e^(-{deaths:.3f} x {seconds:g} / 5) = {up:.0%}; counted at the average in the headline"
                       + (", in full in the defence floors (a harm at its worst, ruling (i)'s reading)" if whole else "")
                       + ("; Splinter Totem's splinters' deaths not counted; without it: none" if totems else "; without it: none")),
             "confidence": "MEDIUM-LOW (the pool; expiry as death MEDIUM)",
             "play": ((f"each totem that expires or is replaced curses you ({deaths:.2f} a second)" if totems else
                       f"these uses curse you ({deaths:.2f} a second)")
                      + ": a curse-immunity source "
                      f"or reduced Curse effect / duration on you cuts it; without {item}: no curses"
                      if up > 0 else "")},
            {"label": f"{item}: if the level gate blocks the curses*",
             "value": "0 curses on you (a reading, not counted)",
             "basis": ("since 0.3.0 a level-1 curse 'does not apply to enemies above level 20' "
                       "(skill_curses_cannot_apply_to_targets_above_level 20); whether that holds for a curse on a "
                       "player above level 20 is UNVERIFIED (0.5 guides imply the curses land: R31-2); the headline counts "
                       "them landing (the manager's ruling)"),
             "confidence": "UNVERIFIED", "play": ""}]
    return mods, (up if whole else 0.0), rows



# Divinity (MECHC39; Immaculate Adherence, the manager's ruling 18 Nov 02:47 "MODEL IT DIRECTLY, no plan needed";
# RESEARCH31 R31-3, research/divinity-immaculate-adherence.md). KeywordPopups Divinity (game 26650308): "Divinity can be
# spent for skills, similar to Mana. Divinity inherently Regenerates at a rate of 25% per second." The amulet (current,
# poe2db = PoB Uniques/amulet.lua): "Cannot have Energy Shield", "Convert 100% of maximum Energy Shield to maximum
# Divinity", "(0-100)% increased maximum Divinity", "20% reduced maximum Divinity per Corrupted Item Equipped", "Skills
# Cost Divinity instead of Mana or Life", "100% of Damage is taken from Mana before Life". Its only player source
# (checked by RESEARCH31: every Stats id holding "divinity" (25) and their users in Mods, PassiveSkills, ActiveSkills;
# poe2db's current page; "You gain Divinity ... Divine Charges" is PoE1's buff, a separate thing in conditions.py).
# What PoB does: "Cannot have Energy Shield" (EnergyShield 0; MaximumEnergyShield keeps the pre-cap value, CalcDefence
# 1460-1464) and the Mana-before-Life buffer; the conversion, the increase and the cost line are unparsed (nil, or {}
# with leftover text, so never applied: ModCache 1866, 3080, 7000, 9365; the joined "... per Corrupted Item Equipped
# Skills Cost Divinity ..." key, ModCache 3081, reads Mana INC -20 but with leftover text, so PoB never applies it either,
# and the bridge's sourceLines sends every item line on its own). So in PoB the skills still cost Mana or Life.
# Modelled: maximum Divinity = PoB's MaximumEnergyShield x N% converted x (1 + (increased - 20 x Corrupted items
# equipped) / 100) (the two read as adding, MEDIUM; Corrupted: PoB's CorruptedItem count, items other than jewels,
# flasks and charms); regeneration 25% of it a second in 0.5, 13.33% of the maximum in 1.0 (DIVINITY_REGEN_10 below, THE USER's measurement; 0.5: no player modifier exists, checked by RESEARCH31; Mana /
# Energy Shield recovery read as not refilling it, MEDIUM-LOW). Every Mana and Life cost goes to Divinity 1:1 (MEDIUM):
# PoB's ManaCost and LifeCost MORE -100 (tag Divinity), so the Mana pool stays full (Archmage, "while on Full Mana"),
# the sustain floor sees no cost, a Life cost resets no recharge, and the Mana-spent feeds (Arcane Surge, Mana Tempest,
# Archon of the Storm, "per N Mana spent") read 0: the manager's headline ("Mana-spent feeds 0 as the HEADLINE and the
# old feed as a row"; R32-1: not Mana spent, MEDIUM: the game tracks its own divinity_spent_per_minute
# stat apart). The cost the main skill would pay a second (PoB's ManaPerSecondCost + LifePerSecondCost without
# the tag) against the regeneration: above it, the main skill is held to the share Divinity pays (DPS MORE, the Runic
# Ward hold's form; the starting pool's burst not counted, a fight-long average). (ROLES18, REFBUILD1's ask, an OVERCOUNT)
# The other skills' costs come out of the same Divinity: the amulet's line names your Skills, not one skill (its words
# above). `sides` pays them by press_charge.pay_order (Assumptions.divinity_presses), each held to what is left as under
# Mana, and the main skill gets the rest. POE2_DIVINITY_SIDES=0: the main skill's alone, as before.
DIVINITY_COST = re.compile(r"^Skills Cost Divinity instead of Mana or Life$", re.I)
DIVINITY_CONVERT = re.compile(r"^Convert (\d+(?:\.\d+)?)% of maximum Energy Shield to maximum Divinity$", re.I)
DIVINITY_INC = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) maximum Divinity$", re.I)
DIVINITY_PER_CORRUPTED = re.compile(
    r"^(\d+(?:\.\d+)?)% (increased|reduced) maximum Divinity per Corrupted Item Equipped$", re.I)
DIVINITY_REGEN = 0.25  # of maximum Divinity a second (KeywordPopups Divinity; HIGH): the 0.5 rules
# 1.0 (1.0.0 line 437, Immaculate Adherence: "Divinity Regeneration rate is now 8% of Base Divinity (previously 25%)"):
# 8% a second of BASE Divinity, read as the pool before its increased / reduced modifiers (the Energy Shield converted;
# the wording rule's "Base X": MEDIUM); the other reading (8% of maximum Divinity) is a row. A pool reduced to nothing
# (50% reduced per Corrupted item in 1.0) stores no cost: nothing paid. The 1.0 KeywordPopups text replaces this at the
# 11 Dec export (the 0.5 export says "inherently Regenerates at a rate of 25% per second").
# (GAP3, GAP2 numbers.tsv row DIVINITY_REGEN: checked) the installed 1.0 (27312575) KeywordPopups Divinity: "Divinity
# inherently Regenerates at a rate of 8% per second": the 8% confirmed; it names neither base nor maximum Divinity, so the
# base headline (the note's "of Base Divinity") and the maximum row stay as they are.
# (MECHR17, the manager 17 Dec 04:19: a USER-CONFIRMED fact, memory user-confirmed-game-facts; an UNDERCOUNT x0.6 of the
# income, more where a Corrupted item shrank the pool below the base) THE USER's recording (17 Dec, S:\Recordings
# 2026-12-17 04-14-07): 21/68 -> 68/68 Divinity over 17.3-22.4 s, a straight 9.2/s from the first frame: 13.33% of
# MAXIMUM Divinity a second, with NO start delay; the game constant Misc.lua DivinityInherentRegenPercentPerMinute 800
# (game-27434897) = 13.33%/s. The measurement wins over the patch note's "8% of Base Divinity" and KeywordPopups' "8% per
# second" (both kept here as text only). So the regeneration is 800 / 60 % of the pool AFTER its increased / reduced
# modifiers, from the fight's start (no delay: this model never had one; the starting pool's burst not counted).
DIVINITY_REGEN_PER_MINUTE_10 = 800.0  # Misc.lua DivinityInherentRegenPercentPerMinute (game-27434897)
DIVINITY_REGEN_10 = DIVINITY_REGEN_PER_MINUTE_10 / 60 / 100
# (AUDIT66 A66-1) 1.0.0 line 437: "now grants 50% reduced maximum Divinity per Corrupted Item Equipped (previously 20%)",
# no "existing items" clause: under 1.0 a matched per-Corrupted line takes 50 in place of the 0.5 export's 20 (the item
# text scored is 0.5's). (A66-2) The headline regeneration is the LOWER of the two readings (8% of base, 8% of maximum:
# a Corrupted item makes the maximum smaller than the base), the other a row; both UNVERIFIED until the 1.0 KeywordPopups.
# (MECHR17) A66-2's two readings are superseded by THE USER's measurement above: 13.33% of the maximum, one reading.
DIVINITY_PER_CORRUPTED_10 = 50.0
DIVINITY_REGEN_PATCH_10 = 0.08  # (1.0.0 line 437's "8% of Base Divinity": text only, the measurement above wins)
DIVINITY_TAG = "Divinity"
DIVINITY_COST_FIELDS = ("ManaPerSecondCost", "LifePerSecondCost")
DIVINITY_FIELDS = ("MaximumEnergyShield",)
# (MECHR17, the same USER-CONFIRMED fact, memory user-confirmed-game-facts: "max Divinity = (item ES + flat ES) x (1 + the
# amulet's roll) (global % ES doesn't count: the Stat Conversion rule)"; THE USER's panel: 68 = (30 ES boots + ~5 other ES)
# x 1.95) PoB's MaximumEnergyShield holds the global increases (CalcDefence: each slot's and the global base x (1 + INC
# "EnergyShield" + "Defences") x MORE; an item's local % is already in its own Energy Shield). So the converted Energy
# Shield is PoB's maximum / (1 + those global INC / 100): before, a build with global % Energy Shield got that much more
# Divinity and regeneration (an OVERCOUNT). MORE kept (no player "more Energy Shield" reading taken off: UNVERIFIED).
DIVINITY_INC_FIELDS = ("ModSum:INC:EnergyShield", "ModSum:INC:Defences")


def has_divinity(texts: list[str]) -> bool:
    return any(DIVINITY_COST.match(t.strip()) for t in texts)


def corrupted_items(slots: dict) -> int:
    """PoB's CorruptedItem count (CalcSetup 1694-1712: items other than jewels, flasks and charms) from bridge.equipped's
    raw texts: a slot whose item has a line "Corrupted". Weapon-swap slots left out (not in hand in the fight)."""
    count = 0
    for slot, raw in (slots or {}).items():
        if slot.startswith(("Flask", "Charm", "Jewel")) or "Swap" in slot or not isinstance(raw, str):
            continue
        if any(line.strip() == "Corrupted" for line in raw.splitlines()):
            count += 1
    return count


def _signed(m: re.Match) -> float:
    return float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)


def divinity(texts: list[str], max_es: float, corrupted: int, mana_cost: float, life_cost: float,
             main: str | None, es_inc: float = 0.0, sides=None) -> tuple[list[dict], list[dict], float]:
    """(PoB mods, rows, maximum Divinity) for "Skills Cost Divinity instead of Mana or Life" (the note above); ([], [], 0)
    without it. `max_es`: PoB's MaximumEnergyShield; `mana_cost` / `life_cost`: the main skill's costs a second without
    this model's own mods; `main`: the main skill, held to the share Divinity pays; `es_inc`: PoB's global increased
    Energy Shield (DIVINITY_INC_FIELDS' sum, percent), taken off: global % Energy Shield doesn't convert (THE USER);
    `sides`: a call (regeneration, the main's cost, both a second) -> (what the other skills' costs take first, the cost of
    those sharing the main's pace, words) (ROLES18), None: the main skill's costs alone."""
    from builder.search import models

    lines = [t.strip() for t in texts]
    if not any(DIVINITY_COST.match(t) for t in lines):
        return [], [], 0.0
    pob_es = max(max_es, 0.0)
    es_inc = float(es_inc or 0.0)
    max_es = pob_es / (1 + es_inc / 100) if es_inc > -100 else pob_es  # (MECHR17: global % ES doesn't convert)
    convert = sum(float(m.group(1)) for t in lines if (m := DIVINITY_CONVERT.match(t)))
    inc = sum(_signed(m) for t in lines if (m := DIVINITY_INC.match(t)))
    from builder import rules10

    per = sum((DIVINITY_PER_CORRUPTED_10 * (1 if m.group(2).lower() == "increased" else -1) if rules10.on()
               else _signed(m)) for t in lines if (m := DIVINITY_PER_CORRUPTED.match(t)))  # (A66-1: 50 in 1.0)
    total_inc = inc + per * corrupted
    pool = max(max(max_es, 0.0) * convert / 100 * (1 + total_inc / 100), 0.0)

    base = max(max_es, 0.0) * convert / 100
    if rules10.on():  # (MECHR17: 13.33% of MAXIMUM Divinity a second, THE USER's measurement; no base reading)
        rate, of = DIVINITY_REGEN_10, "maximum"
        regen = DIVINITY_REGEN_10 * pool
    else:
        rate, of = DIVINITY_REGEN, "maximum"
        regen = other = DIVINITY_REGEN * pool
    mana_cost, life_cost = max(mana_cost, 0.0), max(life_cost, 0.0)
    cost = mana_cost + life_cost
    mods = [models.raw_mod("ManaCost", "MORE", -100.0, tag=DIVINITY_TAG),
            models.raw_mod("LifeCost", "MORE", -100.0, tag=DIVINITY_TAG)]
    first, beside, side_how = sides(regen, cost) if sides is not None else (0.0, 0.0, "")  # (ROLES18)
    left, asked = max(regen - first, 0.0), cost + beside
    paid = 1.0 if cost <= 0 or left >= asked else left / asked
    if paid < 1.0 and main:
        mods.append(models.raw_mod("DPS", "MORE", 100 * (paid - 1), main, tag=DIVINITY_TAG))
    scale = ""
    if total_inc:
        scale = (f" x (1 {'+' if total_inc >= 0 else '-'} {abs(total_inc):g}%: {inc:+g}% increased"
                 + (f", {per:+g}% x {corrupted} Corrupted item(s)" if per and corrupted else "") + ")")
    es_how = (f"PoB's {pob_es:,.0f} maximum Energy Shield without its {es_inc:+g}% global increases (they don't "
              f"convert, THE USER's measurement) = {max_es:,.0f}" if es_inc else f"PoB's {max_es:,.0f} maximum Energy Shield")
    pool_how = (f"{es_how} x {convert:g}% converted{scale} = {pool:,.0f} maximum "
                f"Divinity, regenerating {rate:.2%} of {of} Divinity ({pool:,.0f}) a second "
                f"= {regen:,.0f}/s")
    if rules10.on():
        pool_how += (f" (1.0: measured on THE USER's recording, 17 Dec 2026: 13.33% of maximum Divinity a second "
                     f"from the start, no delay; the game constant DivinityInherentRegenPercentPerMinute 800; the patch "
                     f"note's \"8% of Base Divinity\" ({DIVINITY_REGEN_PATCH_10 * base:,.0f}/s) does not match the game; "
                     f"{DIVINITY_PER_CORRUPTED_10:g}% reduced "
                     f"per Corrupted item in 1.0, not the 0.5 text's 20% (A66-1)"
                     + (", and a pool reduced to nothing stores no cost: 0 paid" if pool <= 0 < base else "") + ")")
    if cost <= 0:
        value = f"{pool:,.0f} maximum Divinity; the main skill costs nothing"
    elif paid >= 1.0:
        value = f"{cost:,.1f} cost a second from {regen:,.0f} Divinity a second: all paid"
    else:
        value = (f"{cost:,.1f} cost a second from {regen:,.0f} Divinity a second: {paid:.0%} paid, "
                 f"{main or 'the main skill'} held to that share")
    if first + beside > 0:
        value += f" (your other skills' costs take {first + beside * paid:,.1f} a second of it)"
    rows = [{"label": "Divinity pays your skill costs*", "value": value,
             "basis": (pool_how + f"; the main skill's Mana + Life costs ({mana_cost:,.1f} + {life_cost:,.1f} a second, "
                       "PoB) paid 1:1 in Divinity (MEDIUM), so Mana and Life pay nothing (PoB: ManaCost / LifeCost 100% "
                       "less) and the Mana pool stays full; Mana / Energy Shield recovery read as not refilling Divinity "
                       "(MEDIUM-LOW); " + (side_how or "other skills' costs: none counted") + "; you have no Energy Shield (PoB applies it). "
                       "Without the model: PoB charges the costs to Mana / Life as if the amulet had no cost line"),
             "confidence": "MEDIUM (costs 1:1; the increases adding)" + (" (RE-CHECK at 1.0)" if rules10.on() else ""),
             "play": ""},
            {"label": "Mana-spent effects under Divinity*", "value": "0: no Mana is spent or cost",
             "basis": ("Divinity spent is not Mana spent (R32-1 / R31-8b, MEDIUM: the game tracks divinity_spent_per_minute apart and bridges another resource into Mana spent only with its own stat or wording; none for Divinity). So "
                       "Arcane Surge, Archon of the Storm and \"per N Mana spent\" lines get nothing; Incinerate gains no fuel; "
                       "Mana Tempest Empowers only Mana-costing Spells, so none; and \"% of Mana Cost\" / \"Spells that cost Mana\" "
                       "lines (Manaweave, Arc / Crackling Lance, Forbidden Rite / Dark Pact) read the zeroed Mana cost (UNVERIFIED). "
                       f"The other reading (Divinity spent counts): {cost:,.1f} spent a second, as without the amulet's cost line"),
             "confidence": "MEDIUM (not Mana spent); UNVERIFIED (the Mana-cost lines)", "play": ""}]
    return mods, rows, pool



# "... per Rune Socketed in Equipped Items" and the other weapon set (MECHC40; COV42 / RESEARCH R31-14, UNVERIFIED whether
# the inactive set's Runes count; "Equipped" in KeywordPopups doesn't address weapon sets). The HEADLINE counts the active
# set only (PoB's item list, bridge setAugmentCounts' RunesInEquipment: the lower count); this row gives the count with
# the other set's Runes too. A Rune is a socketed augment whose name holds the word "Rune" (PoB writes each socket as
# "Rune: <name>" in an item's text; Soul Cores, Idols, Abyssal Eyes and the Raven-Touched Shard don't: MEDIUM).
PER_RUNE_LINE = re.compile(r"\bRune Socketed in Equipped Items$", re.I)  # (also the game's wrapped second line)
SOCKET_LINE = re.compile(r"^Rune: (.+)$", re.M)
SWAP_SLOTS = ("Weapon 1 Swap", "Weapon 2 Swap")


def swap_runes_row(texts: list[str], slots: dict) -> dict | None:
    """The play-guide row for "per Rune Socketed in Equipped Items" lines with the other weapon set's Runes (the comment
    above), None without such a line. `slots`: bridge.equipped's {slot: raw}."""
    lines = [t.strip() for t in texts if PER_RUNE_LINE.search(t.strip())]
    if not lines:
        return None
    runes = [m.group(1).strip() for slot in SWAP_SLOTS for m in SOCKET_LINE.finditer(slots.get(slot) or "")
             if re.search(r"\bRune\b", m.group(1)) and m.group(1).strip() != "None"]
    return {"label": "With the other weapon set's Runes*",
            "value": (f"+{len(runes)} Rune{'s' if len(runes) != 1 else ''} for: " + "; ".join(sorted(set(lines)))
                      if runes else "+0: no Rune in the other weapon set"),
            "basis": ("counted: the active weapon set's Runes only (the lower count); whether the inactive set's Runes "
                      "count is UNVERIFIED (RESEARCH R31-14)" + (f"; the other set holds {', '.join(runes)}" if runes
                                                                   else "")),
            "confidence": "UNVERIFIED", "play": ""}



# Guard from events (MECHC40; the manager 17:55: "the Guard skills PoB computes nothing for (an UNDERCOUNT of defences):
# do them, by impact"; PoB sets no Guard pool from any skill: checked, grep GuardAbsorb over its src, only CalcDefence /
# CalcSections read it). Each source gives a Guard per event G (x "increased Guard gained", capped at 200% of maximum
# Life: KeywordPopups Guard), lasting D s (x "Buffs on you expire N% slower": Guard is a Buff), at the build's own event
# rate r (CLAUDE.md: no flat rates; no source, 0). Its share of the fight: min(1, r x D) for paced events (a cooldown,
# a timer, flask uses), 1 - e^(-r x D) for random ones (the boss's hits, stuns). Part-time Guard is a row (the manager's
# 17 Nov ruling (b)); up all fight (99.5%+) it counts in the floors through PoB's Guard pool (ruling (ii)), the largest
# such source only (one Guard buff at a time). A hit spends Guard until the next grant (named in the rows).
# - Fortifying Cry (ActiveSkills FortifyingCryPlayer; PoB's stat text "Grants {0} Guard for every 5 enemy Power in range,
#   counting up to {1} Power", shielding_cry_grant_X_guard_per_5_mp, cap 20; "Guard duration is {0} seconds",
#   base_secondary_skill_effect_duration 4000): a lone Unique boss's 20 Power (models.boss_power) gives 4 x X, at the
#   cry's own uses (its cooldown, or the search's press rate; with K2-9's bypass in PoB's cooldown).
# - Vanguard I / II (SupportVanguardPlayer / Two: gain_X_guard_on_heavy_stun_per_10_strength 4 / 6,
#   gain_X_guard_on_stun_per_10_strength 2, guard_on_stun_guard_duration_ms 4000): on the supported skill's Heavy Stuns
#   of the boss (models.heavy_stun_rate, when Vanguard supports the main skill; a side skill isn't rated: 0, said).
#   The plain-stun stat isn't counted: the models give no light-stun rate on a boss (an UNDERCOUNT kept, said).
# - Carved Mischief's "Gain Guard equal to 10% of maximum Life for 4 seconds on taking Savage Hit" (KeywordPopups
#   SavageHit: "a Hit that removes at least 15% of Maximum Life"): the boss's landed hits of each type whose size after
#   your mitigation (PoB's <type>TakenHit) reaches 15% of maximum Life.
# - Heavy Drinker's "Life Flasks applied to you grant Guard for 4 seconds equal to 8% of the Life Recovery per Second
#   they apply": the Life flask's recovery over its duration, at its uses (flasks.uses_per_second).
# - Warding Rune of Protection's "Every 4 seconds, gain Guard equal to 20% of maximum Runic Ward for 2 seconds": PoB's
#   Ward, every N s for D s (a timer: D / N of the fight).
FORTIFYING_CRY = "Fortifying Cry"
FORTIFY_GUARD_STAT, FORTIFY_POWER_STEP, FORTIFY_POWER_CAP, FORTIFY_SECONDS = "shielding_cry_grant_X_guard_per_5_mp", 5, 20, 4.0
VANGUARD = {"Vanguard I": (4.0, 2.0), "Vanguard II": (6.0, 2.0)}  # (Guard per 10 Strength on Heavy Stun, on Stun)
VANGUARD_SECONDS = 4.0
# (MECHC103, R10, 1.0.0 lines 1369-1370) Vanguard I / II "Now scales with the level of the parent gem. It now grants 10-66
# Guard when you Stun an enemy (previously 2 per 10 Strength), and 10-200 (I) / 15-300 (II) Guard when heavy Stunning
# (previously 4 / 6 per 10 Strength)". The note gives the ends only: read linearly from parent gem level 1 to 20 (LOW,
# UNVERIFIED: the 11 Dec export's per-level table replaces vanguard_10_amounts), held at the level-20 value above 20 (the
# lower reading); the Heavy Stun amount ADDS to the Stun amount, as the 0.5 text's "additional" (MEDIUM).
VANGUARD_10 = {"Vanguard I": ((10.0, 66.0), (10.0, 200.0)), "Vanguard II": ((10.0, 66.0), (15.0, 300.0))}
# (RECHECK3C, 11 Dec; RECHECK3's MECHC103 verdict "DIFFERENT shape") THE 1.0 EXPORT (data/snapshot-27312575):
# SupportVanguardPlayer / ...Two gain_X_guard_on_stun 10 + 2 a level to 30 at 11, then + 4 a level (66 at 20, 146 at 40),
# the same for both; gain_X_guard_on_heavy_stun 10 x level (I) / 15 x level (II) at every level 1-40 (200 / 300 at 20).
# The note's ends are right; the linear stand-in was up to 23% high on the Stun amount mid-range (38 at 10.5 vs 29), and
# holding 20's values above 20 UNDERCOUNTED (40: 146 / 400 / 600). FLAT amounts, not per 10 Strength: the stats lost 0.5's
# _per_10_strength and gem_stat_descriptions.csd reads "Gain {1} [Guard] when you [Stun] an Enemy / Gain an additional {0}
# [Guard] if [HeavyStun|Heavy Stunning]": the HEAVY AMOUNT ADDS to the Stun amount (the 1.0 file keeps "additional";
# AUDIT66 A66-25's "the Heavy amount alone" read the notes' wording, which drops it: now the row).


def _vanguard_stun_10(level: int) -> float:
    return 10.0 + 2.0 * (min(level, 11) - 1) + 4.0 * max(level - 11, 0)


VANGUARD_HEAVY_PER_LEVEL_10 = {"Vanguard I": 10.0, "Vanguard II": 15.0}


# (GAP4, 11 Dec; GAP2's VANGUARD rows) the 1.0 game files hold the per-level table (27312575 GrantedEffectStatSetsPer-
# Level, SupportVanguardPlayer / Two: gain_X_guard_on_stun 10 / 18 / 28 / 46 / 66 at levels 1 / 5 / 10 / 15 / 20, 146 at
# 40; gain_X_guard_on_heavy_stun 10 a level for I (200 at 20, 400 at 40), 15 a level for II (300 / 600)): read from the
# newest export at the gem's level (support10_data.support_level_stats), and ABOVE 20 too (the file goes on growing: the
# 20 hold was an UNDERCOUNT; the linear 1-20 guess overstated the Stun amount mid-range, e.g. 38 for the file's 28 at 10).
# VANGUARD_10's ends stay only as the fallback where the export lacks the 1.0 stats (a 0.5 export).


def vanguard_10_amounts(name: str, level: float) -> tuple[float, float]:
    """(Guard on a Stun, the additional Guard on a Heavy Stun) at the parent gem's `level` (1-40, whole levels; the
    export's table above)."""
    at = int(min(max(_num(level) or 1.0, 1.0), 40.0))
    return _vanguard_stun_10(at), VANGUARD_HEAVY_PER_LEVEL_10[name] * at
SAVAGE_GUARD = re.compile(r"^Gain Guard equal to (\d+(?:\.\d+)?)% of maximum Life for (\d+(?:\.\d+)?) seconds on taking "
                          r"Savage Hit$", re.I)
SAVAGE_SHARE = 0.15  # KeywordPopups SavageHit (HIGH)
DRINKER_GUARD = re.compile(r"^Life Flasks applied to you grant Guard for (\d+(?:\.\d+)?) seconds equal to (\d+(?:\.\d+)?)% "
                           r"of the Life Recovery per Second they apply$", re.I)
WARD_TIMER_GUARD = re.compile(r"^Every (\d+(?:\.\d+)?) seconds, gain Guard equal to (\d+(?:\.\d+)?)% of maximum Runic Ward "
                              r"for (\d+(?:\.\d+)?) seconds$", re.I)
# (MECHC41, the bigger sources by the audit's impact)
# - Duality (Warding Quarterstaff; Mods UniqueGainXGuardPerComboLostUsingSkills1,
#   unique_gain_x_guard_for_500_ms_per_combo_lost_using_skills 500-1000): "Gain (500-1000) Guard for 0.5 seconds per
#   Combo expended when using Skills". Read as X Guard lasting 0.5 s for each Combo the use expends (the duration scales
#   with the Combo, as its twin line "Gain Finality for 0.5 seconds per Combo expended" can only mean; MEDIUM-LOW: "X
#   Guard per Combo for 0.5 s" is the other reading, said in the row). The Combo a use expends: the Combo skill's own
#   requirement (usage.combo_rate's rotation builds that much a use), at combo_rate's uses a second. Paced.
# - Olroth's Resolve (Ultimate Life Flask; Mods UniqueFlaskWardGainedAsGuard1: local_unique_flask_gain_%_of_current_ward_
#   as_guard_when_flask_effect_ends 100, ..._duration_ms 10000): "Gain Guard equal to Current Runic Ward for 10 seconds
#   when Effect ends", at the flask's uses (flasks.uses_per_second). The current Runic Ward: the maximum less the average
#   deficit the build's Ward spends leave (ward_current); nothing spends it, full (KeywordPopups Ward: it regenerates 5%
#   a second; the flask's own "Regenerate N% of maximum Runic Ward per second during Effect" only fills it faster). Its
#   older "Excess Life Recovery added as Guard" line is on the pre-0.5.0 versions only (PoB's Uniques/flask.lua versions
#   1-2; patch 0.4.0 changed it to 20 s); a build carrying it isn't counted (said in no row: PoB's current item lacks it).
# - Hollow Shell gives YOU no Guard: "Pulse spends 100% of your Runic Ward to grant Allies Guard equal to {0}% of Runic
#   Ward spent" (its stat description, PoB hollow_shell.lua 24 / the game's hollow_shell.csd), and KeywordPopups Allies:
#   "You do not count as your own Ally" (checked: both game files; the skill's own text "grants nearby Allies Guard",
#   ActiveSkills hollow_shell). Its Guard goes to your minions (a minion defence, not modelled), so no row here.
# - Decree of Flight (Ancient Leggings; Mods UniqueGuardFromMissingEnergyShieldOnDodge1, gain_guard_equal_to_%_of_your_
#   missing_energy_shield_for_4_seconds_on_dodge_roll 10-20, and UniqueMaximumGuardBasedOnEnergyShield1): "Gain Guard
#   equal to (10-20)% of missing Energy Shield for 4 seconds when you Dodge Roll" and "Maximum amount of Guard is based on
#   maximum Energy Shield instead" (the cap 200% of maximum Energy Shield). The rolls: the build relies on rolling (its
#   line is assumptions.ROLL_RELIANT's "when you Dodge Roll"). How many (MECHC100, MECHR44): assumptions.defence_rolls, the
#   fight's moves (THE USER's 30 Nov ruling) or the build's own time-charged rolling (rolling_now, the "Time spent dodge
#   rolling" notes) where more, so it follows the search's roll pace, ROLL_PACE_NONE included (no rolls on purpose: the
#   fight's moves only); models.DODGE_EVERY is only the old flat row in the note.
#   The Energy Shield missing at a roll: none while on Full Energy Shield (full_es_share, MEDIUM); below full, half of it
#   on average (the ES left spread from 0 to full, as conditions.current_es_percent's other reading; MEDIUM-LOW); so only
#   the rolls below full grant it (event_guard's `share`). Rows: missing all of it below full (the upper reading), none.
DECREE_GUARD = re.compile(r"^Gain Guard equal to (\d+(?:\.\d+)?)% of missing Energy Shield for (\d+(?:\.\d+)?) seconds when "
                          r"you Dodge Roll$", re.I)
DECREE_CAP = re.compile(r"^Maximum amount of Guard is based on maximum Energy Shield instead$", re.I)


def guard_cap_base(texts: list[str], life: float, es: float) -> float:
    """The pool GUARD_CAP multiplies: maximum Energy Shield with "Maximum amount of Guard is based on maximum Energy Shield
    instead" (RESEARCH33 R33-6, every Guard source: MEDIUM), else maximum Life."""
    return es if any(DECREE_CAP.match(t.strip()) for t in texts) else life
# - Morrigan's Insight (MECHC41; a Lineage support, PoB SupportMorrigansInsight: "trigger Nature's Exchange when
#   consuming Freeze on enemies"; consume_enemy_freeze_to_trigger_morrigan_ward; its supported skill never Freezes):
#   Nature's Exchange (TriggeredMorrigansInsightPlayer: cooldown 8 s, one stored use; base_skill_effect_duration 8000,
#   "Buff duration is {0} seconds"; morrigan_ward_gain_X_guard "Grants {0} Guard", 531 at level 20) at each Freeze of
#   the boss the supported skill consumes: the boss's Freezes a second (models.buildup_rate: the main skill's and the
#   other groups' buildup, MECH-A's) held to the cooldown (/ PoB's cooldown recovery), taken as consumed by the
#   supported skill's next hit when it's the main skill (MEDIUM); on a side skill its hits on the Frozen boss aren't
#   rated: 0, said. Paced. Its Cold Thorns and 50% more damage vs Frozen are not this row (PoB reads the latter).
MORRIGANS_INSIGHT, NATURES_EXCHANGE = "Morrigan's Insight", "Nature's Exchange"
NATURES_GUARD_STAT, NATURES_COOLDOWN, NATURES_SECONDS = "morrigan_ward_gain_X_guard", 8.0, 8.0
# - Helbrym's Hide (MECHC41; a Lineage support for Shapeshift skills, SupportHelbrymsHidePlayer: soak 2000 ms, Guard
#   4000 ms, 50% of damage taken as Guard, 3% as Rage). KeywordPopups HelbrymsComposure: "While you have this Buff,
#   damage you take is stored. When the Buff expires, you gain Guard equal to 50% of the stored damage and Rage equal to
#   3% of the stored damage"; the gem: granted "when Supported Skills cause you to Shapeshift", and "Shapeshifting into a
#   different form before the Buff expires causes it to be removed without effect". So one per shift into the supported
#   skill's form, at the build's form changes a second h (conditions.human_shifts: the shifts into and back out of a
#   form come at the same rate), kept only if no other shift comes within the 2 s soak: shifts taken as random,
#   e^(-2h) (RESEARCH33 R33-7: Human form is "a different form", MEDIUM; animal to animal too, HIGH, so h counts every
#   change out of the form, conditions.human_shifts(any_form=True); the row without the loss gives h). Stored:
#   the boss's damage a second after your mitigation (objective.boss_taken) x 2 s. (MECHC44, an UNDERCOUNT of Rage
#   before) its Rage, 3% of the stored damage (support_hide_of_helbrym_gain_rage_from_%_of_damage_taken 3, PoB's
#   sup_str.lua and the keyword), at the same kept grants a second, feeds conditions.rage_held as a gain
#   (stats["_helbrym_rage"]; the Rage maximum caps it there). Conditions.helbrym_composure gives both. A build that never
#   shifts (no other-form skill pressed): 0, said.
HELBRYMS_HIDE = "Helbrym's Hide"
HELBRYM_SOAK, HELBRYM_SECONDS, HELBRYM_SHARE, HELBRYM_RAGE_SHARE = 2.0, 4.0, 0.50, 0.03
# "Prevent +5% of Damage from Deflected Hits if you've Deflected no Hits Recently" (MECHC41; MECHC38 / MECHC39's
# rows-only leftover; the body-armour Idol in PoB's ModRunes.lua 10047-10051, base_damage_%_deflected_if_you_have_not_
# deflected_recently; PoB parses nothing of it, so no overcount). Recently = the last 4 s (KeywordPopups Recently). A
# Deflected Hit meets it when no other was Deflected in the 4 s before: the boss's landed hits a second x your Deflect
# chance d, taken as random, so e^(-4 d) of them (MEDIUM). Part-time, so a row (the manager's 17 Nov ruling (b)), not
# in the floors.
DEFLECT_RESTED = re.compile(r"^Prevent \+(\d+(?:\.\d+)?)% of Damage from Deflected Hits if you've Deflected no Hits "
                            r"Recently$", re.I)
DEFLECT_RESTED_SECONDS = 4.0


def deflect_rested_row(texts: list[str], landed: float, chance: float, effect: float) -> dict | None:
    """The row for DEFLECT_RESTED (the note above): `landed` the boss's landed hits a second, `chance` your Deflect
    chance %, `effect` PoB's DeflectEffect %; None without the line."""
    joined = [t.strip() for t in texts]
    # (PoB's item text may split it across two lines: "... if you've" / "Deflected no Hits Recently")
    joined += [f"{a} {b}" for a, b in zip(joined, joined[1:]) if b.lower() == "deflected no hits recently"]
    found = [m for t in joined if (m := DEFLECT_RESTED.match(t))]
    if not found:
        return None
    pct = sum(float(m.group(1)) for m in found)
    d = max(landed, 0.0) * min(max(chance, 0.0), 100.0) / 100
    share = math.exp(-DEFLECT_RESTED_SECONDS * d) if d > 0 else 0.0
    return {"label": "Deflection after none Recently (a row, not in the defences)*",
            "value": (f"+{pct:g}% of a Deflected Hit's damage prevented ({effect:g}% -> {effect + pct:g}%) on {share:.0%} "
                      "of your Deflected Hits" if d > 0 else "0: no hit is Deflected"),
            "basis": (f"the boss's {landed:.2f} landed hits a second x your {chance:.0f}% Deflect chance = {d:.2f} Deflected "
                      f"a second; a Deflected Hit with none in the {DEFLECT_RESTED_SECONDS:g} s before: e^(-4 x {d:.2f}) = "
                      f"{share:.0%} (random hits, MEDIUM); part-time, so in no defence floor (the manager's 17 Nov ruling "
                      "(b)); PoB counts none; without it: none"),
            "confidence": "MEDIUM", "play": ""}


# - Citaqualotl's Thesis (MECHC41; RESEARCH33 R33-1, the manager 01:05 19 Nov): a Soul Core whose Boots line is
#   "Sacrifice 10% of maximum Life to gain that much Guard when you Dodge Roll" (HIGH): Guard = N% of maximum Life on
#   every roll, no cooldown; PoB reads none of it. Its duration is in no source (UNVERIFIED): every comparable "gain
#   Guard when ..." line says 4 s, Decree of Flight's roll line included, so 4 s is the headline (MEDIUM-LOW) with 2 s
#   and 10 s as rows. The rolls: the build relies on rolling (assumptions.ROLL_RELIANT's "when you Dodge Roll"), as many
#   as assumptions.defence_rolls gives (MECHC100, MECHR44: the fight's moves, or the time-charged rolling at the search's
#   roll pace where more; ROLL_PACE_NONE: the fight's moves only; models.DODGE_EVERY only the note's old row). The Life sacrificed is a cost per roll, not damage taken (KeywordPopups Sacrifice: "does
#   not count as taking damage", and it can't take you below 1 Life): N% x maximum Life x rolls a second, as the NEGATIVE
#   recovery field LifeSacrificed (life_sacrifice_income), which the sustain and recovery floors net off.
CITAQUALOTL_GUARD = re.compile(r"^Sacrifice (\d+(?:\.\d+)?)% of maximum Life to gain that much Guard when you Dodge Roll$",
                               re.I)
CITAQUALOTL_SECONDS, CITAQUALOTL_ROWS = 4.0, (2.0, 10.0)


# (MECHC47; COV48's MECH-C row 11.8) Igniferis' "Every 4 seconds, Recover 1 Life for every 0.2 Life Recovery per second
# from Regeneration" beside its "Life Recovery from Regeneration is not applied": PoB applies the second (ModCache 8493,
# UnaffectedByLifeRegen: LifeRegenRecovery 0, CalcDefence 1752) but not the first (ModCache 7414, nil), so the floors
# read no Life from Regeneration at all, an UNDERCOUNT. PoB still gives the regeneration it would have (output LifeRegen,
# CalcDefence 1742), so the bursts are LifeRegen / 0.2 Life every 4 s: LifeRegen x 1.25 a second (LifeOnEventRecovery;
# Life Recovery rate modifiers not applied again to the burst: checked, MECHD23: PoB's LifeRegen already carries
# LifeRecoveryRateMod, CalcDefence 1721, and its flat "Recover" gains take no rate, CalcOffence 4539-4553). HIGH for the
# arithmetic; the bursts' timing against the boss's hits isn't modelled (the floors are per-second rates).
REGEN_BURST = re.compile(r"^Every (\d+(?:\.\d+)?) seconds, Recover (\d+(?:\.\d+)?) Life for every (\d+(?:\.\d+)?) Life "
                         r"Recovery per second from Regeneration$", re.I)


# (MECHC103, R10, 1.0.0 line 267) 1.0: "Recover 4 Life for every 0.5 Life Recovery per second from Regeneration (previously
# 1 life for every 0.2). This change affects existing versions": under the 1.0 rules a copy still showing 0.5's 1 per 0.2
# is read as the 1.0 line; a 1.0 copy's own numbers are read as they are.
# (RECHECK1, 11 Dec: the 1.0 export, data/snapshot-27312575 Mods UniqueRecoverLifeBasedOnRegen1 = "Every 4 seconds,
# Recover 4 Life for every 0.2 Life Recovery per second from Regeneration": its stat
# recover_4_life_per_x_life_regeneration_per_minute_every_4_seconds = 12 per minute = 0.2 a second. The notes' "0.5" is
# not the game's: 4 per 0.2 (x4 the 0.5 burst; the notes' reading was x1.6, an UNDERCOUNT). Data wins for numbers.)
REGEN_BURST_05, REGEN_BURST_10 = (1.0, 0.2), (4.0, 0.2)
# (RECHECK7; GGG's 1.0.0 Hotfix 5, 12 Dec 2:31 AM, post 2941; an OVERCOUNT before) "Igniferis now once again recovers 1
# Life for every 0.2 Life Recovery per second from Regeneration every 4 seconds ... intended to be 4 Life every 0.5
# seconds, but was actually 4 Life every 0.2 seconds. This is a temporary change until we can correct both values."
# The live game reads 1 per 0.2 again, whatever the copy's text or the export says (the newest export, 27335028 of
# 12 Dec 02:10, predates the hotfix and still has recover_4_life_per_x_..., 4 per 0.2: the notes are newer). TEMPORARY:
# when GGG ships the corrected values (4 per 0.5, or new ones), set this to them or to None (None: the copy's own
# numbers, with REGEN_BURST_10's remap above). The line comes from one mod only, UniqueRecoverLifeBasedOnRegen1
# (checked: every 27335028 table row whose stat columns name the stat, PassiveSkills included: Mods only; Mods.json of
# 27312575; PoB's ModItemExclusive / Uniques, 0.5 and the 1.0 overlay: Igniferis only; second source: GGG's notes).
# (ITEMS22, 16 Dec; the manager 22:42) 1.0.0c ships the corrected values: game-27434897 Mods UniqueRecoverLifeBasedOnRegen1
# now carries recover_4_life_per_30_life_regeneration_per_minute_every_4_seconds (4 Life per 30 a minute = 0.5 a second;
# second source: PoB's 1.0.0c overlay b11e678f, Uniques/amulet.lua and ModItemExclusive, "4 ... for every 0.5"). Every
# copy reads them (the stat changed under existing items, as the hotfix said "until we can correct both values"):
# x1.6 the hotfix's 1 per 0.2 (an UNDERCOUNT before), x0.4 the 1.0.0 export's 4 per 0.2.
REGEN_BURST_LIVE_10: tuple[float, float] | None = (4.0, 0.5)


def regen_burst_income(income: "Income", texts: list[str], regen: float) -> None:
    """Igniferis' Life bursts from the build's Life Regeneration (REGEN_BURST's note), into LifeOnEventRecovery."""
    from builder import rules10

    for t in texts:
        if (m := REGEN_BURST.match(t.strip())) and regen > 0:
            every, amount, per = float(m.group(1)), float(m.group(2)), float(m.group(3))
            if rules10.on() and (amount, per) == REGEN_BURST_05:
                amount, per = REGEN_BURST_10  # (1.0.0 line 267: existing copies change too)
            if rules10.on() and REGEN_BURST_LIVE_10:
                amount, per = REGEN_BURST_LIVE_10  # (RECHECK7 / FIXUP6: the live value, 1.0.0c's 4 per 0.5, every copy)
            if every > 0 and per > 0:
                income.add("LifeOnEventRecovery", regen / per * amount / every,
                           f"Recover {amount:g} Life every {every:g} s per {per:g} Life Regeneration ({regen:,.1f}/s, "
                           "PoB's LifeRegen before its 'not applied' line): Igniferis")


# (MECHC103, R10, 1.0.0 line 384, an UNDERCOUNT; Bristleboar) "Rage Grants 1 Life Regenerated Per second" (the note's
# words; the 1.0 item text waits for the export, read loosely): N Life a second per Rage held, the Rage held the
# conditions give PoB (multiplierRage: the Rage model's average, MECH-C2's), as "Regenerate N Life per second" for PoB
# (Life Recovery rate modifiers then apply, as to any regeneration: MEDIUM). No Rage held (e.g. Valour: valour.py): 0.
# A line on 0.5 data can't exist (new in 1.0): no switch needed, the text decides.
# (MECHC103; MECHCB1 09 Dec) also the Legacy of Bristleboar rune's 1.0 wording (1.0.0 line 1399): "Every Rage also grants
# 1 Life Regeneration per second" (before, unmatched: rune builds read 0, an UNDERCOUNT)
RAGE_LIFE_REGEN = re.compile(r"^(?:every )?rage (?:also )?grants (\d+(?:\.\d+)?) life regenerat(?:ed|ion) per second\.?$",
                             re.I)


def rage_life_regen(texts: list[str], rage_held: float) -> tuple[float, str]:
    """(Life regenerated a second, how) from RAGE_LIFE_REGEN's lines at `rage_held`; (0, "") without one."""
    per = sum(float(m.group(1)) for t in texts or () if (m := RAGE_LIFE_REGEN.match(str(t).strip())))
    if per <= 0:
        return 0.0, ""
    regen = per * max(rage_held, 0.0)
    return regen, f"{per:g} Life a second per Rage x {max(rage_held, 0.0):.1f} Rage held = {regen:,.1f} Life a second"


# (MECHC47; COV48's MECH-C row 13.4) Demon Stitcher's "Sacrifice (5-15)% of maximum Life to gain that much Energy Shield
# when you Cast a Spell" (PoB's Uniques/gloves.lua 174; PoB leaves it unparsed): each Spell cast moves N% of maximum Life
# into Energy Shield (KeywordPopups Sacrifice: not damage taken). Read at the main skill's casts when it is a Spell, at
# its share of the fight (other Spells' casts not read: an undercount of both sides, said); the Life as LifeSacrificed
# (negative), the Energy Shield as EnergyShieldOnEventRecovery (the floors read both). The ES gained past its maximum
# isn't held (the gain is income for the floors, as the other event sources). MEDIUM.
STITCHER_ES = re.compile(r"^Sacrifice (\d+(?:\.\d+)?)% of maximum Life to gain that much Energy Shield when you Cast a "
                         r"Spell$", re.I)


def life_sacrifice_income(income: "Income", texts: list[str], life: float, rolls: float, casts: float = 0.0,
                          cast_how: str = "") -> None:
    """Citaqualotl's Thesis' Life sacrificed a second into LifeSacrificed (negative), and Demon Stitcher's (STITCHER_ES:
    `casts` Spell casts a second, the Energy Shield it gains too); nothing without the lines."""
    pct = sum(float(m.group(1)) for t in texts if (m := CITAQUALOTL_GUARD.match(t.strip())))
    drain = pct / 100 * max(life, 0.0) * max(rolls, 0.0)
    if drain > 0:
        income.rates["LifeSacrificed"] -= drain
        income.parts.append(f"Life sacrificed for Guard: {pct:g}% of {life:,.0f} a Dodge Roll x {rolls:.2f} rolls/s: "
                            f"-{drain:,.1f}/s (Citaqualotl's Thesis)")
    pct = sum(float(m.group(1)) for t in texts if (m := STITCHER_ES.match(t.strip())))
    if pct <= 0:
        return
    moved = pct / 100 * max(life, 0.0) * max(casts, 0.0)
    if moved <= 0:
        income.parts.append(f"Sacrifice {pct:g}% of maximum Life for Energy Shield on each Spell cast: the main skill "
                            f"casts no Spell ({cast_how or 'not a Spell'}), 0")
        return
    income.rates["LifeSacrificed"] -= moved
    income.rates["EnergyShieldOnEventRecovery"] += moved
    income.parts.append(f"Life sacrificed for Energy Shield: {pct:g}% of {life:,.0f} a Spell cast x {casts:.2f} casts/s "
                        f"({cast_how}): -{moved:,.1f} Life/s, +{moved:,.1f} Energy Shield/s (Demon Stitcher; other Spells' "
                        "casts not read)")


# The Black Doubt (POBAFIX3; POBA4C rank 940, an OVERCOUNT): "While not on Full Life, Sacrifice 10% of maximum Mana per
# Second to Recover that much Life". PoB (ModParser 2565) gives ManaDegenPercent N and LifeRecovery N% of maximum Mana
# (x LifeRecoveryRateMod, CalcDefence 1749), both off Full Life, with no cap at the Mana there is; KeywordPopups
# Sacrifice: a resource you don't have can't be sacrificed. So in a state where the build is NOT on Full Life (PoB's
# conditionFullLife box off, no Chaos Inoculation) the Mana it can give is what is left after the build's own Mana
# spending: F = its Mana refill without the drain - the Skill costs it pays (x MainCostShare, + totem placing) - the
# boss's damage Mind over Matter sends to Mana; sacrificed S = min(D, F), D = N% x maximum Mana. Skills paid FIRST is the
# reading counted (MEDIUM: the game takes the sacrifice each second and a Skill cost when you use it; neither starves
# the other by rule); the other, the drain first (PoB's: the full drain, skills short), is a row. Corrections, kept out
# of event income (NEGATIVE_FIELDS): ManaSacrificeCapped = D - S back to Mana, LifeSacrificeCapped = -L x (1 - S / D)
# off Life. The headline's state (on Full Life at the box's share) has no sacrifice in PoB and gets none here; the floors
# read the Life benefit off anyway (objective.NEGATED_BOX_LINES' note), so the cap moves the Mana floor. PoB's "ManaDegen"
# INC / MORE modifiers on the drain aren't read (none known on a 0.5 item: UNVERIFIED).
BLACK_DOUBT = re.compile(r"^While not on Full Life, Sacrifice (\d+(?:\.\d+)?)% of (?:maximum )?Mana per Second to Recover "
                         r"that much Life$", re.I)


def black_doubt_cap(income: "Income", texts: list[str], stats: dict, full_life: bool) -> list[dict]:
    """The Black Doubt's sacrifice held to the Mana left after the build's spending (BLACK_DOUBT's note), into
    ManaSacrificeCapped / LifeSacrificeCapped; the "drain first" reading as a row. Nothing on Full Life or without the line.
    `stats`: PoB's recovery outputs (objective.RECOVERY_INPUTS, Mana, ManaPerSecondCost, LifeRecoveryRateMod) with the
    search's added fields and the income so far."""
    from builder.search import objective

    pct = sum(float(m.group(1)) for t in texts or () if (m := BLACK_DOUBT.match(str(t).strip())))
    if pct <= 0 or full_life:
        return []
    drain = pct / 100 * max(_num(stats.get("Mana")), 0.0)
    if drain <= 0:
        return []
    life = drain * (_num(stats.get("LifeRecoveryRateMod")) or 1.0)
    refill = refill_rate(stats, "Mana")[0] + drain  # (PoB's ManaRegenRecovery already nets the drain off)
    paid = _num(stats.get(objective.MAIN_COST_SHARE)) if objective.MAIN_COST_SHARE in stats else 1.0
    # (R10 MODEL14) the hits' Mana through Mind over Matter: only what passes Energy Shield (mom_mana_drain; before:
    # MoM x all landed hits, an overcount of the spend where Energy Shield takes hits)
    spend = (max(_num(stats.get("ManaPerSecondCost")), 0.0) * paid + _num(stats.get(objective.TOTEM_PLACING_MANA))
             + mom_mana_drain(stats)[0])
    free = max(refill - spend, 0.0)
    kept = min(drain, free)
    how = (f"The Black Doubt: {pct:g}% of {_num(stats.get('Mana')):,.0f} Mana = {drain:,.1f} Mana/s for {life:,.1f} "
           f"Life/s off Full Life; Mana refill {refill:,.1f}/s without it, spent {spend:,.1f}/s first")
    if kept < drain:
        income.rates["ManaSacrificeCapped"] += drain - kept
        income.rates["LifeSacrificeCapped"] -= life * (1 - kept / drain)
        income.parts.append(f"{how}: only {kept:,.1f} Mana/s is left to sacrifice, so {life * kept / drain:,.1f} Life/s "
                            f"(PoB's {drain:,.1f} / {life:,.1f} capped)")
    else:
        income.parts.append(f"{how}: the whole drain is there to take")
    return [{"label": "The Black Doubt's sacrifice, drain first (not counted)*",
             "value": f"{drain:,.1f} Mana/s -> {life:,.1f} Life/s",
             "basis": f"{how}. Counted: skills paid first, {kept:,.1f} Mana/s sacrificed for {life * kept / drain:,.1f} "
                      f"Life/s. The other reading (PoB's): the drain takes its whole {drain:,.1f} Mana/s first and the "
                      f"skills go short by {max(spend - (refill - drain), 0.0):,.1f} Mana/s. The game doesn't say which "
                      "comes first (MEDIUM)",
             "confidence": "MEDIUM",
             "play": "Off Full Life The Black Doubt eats your Mana: keep enough Mana regeneration for your skills"}]


def life_sacrifice_spend(texts: list[str], life: float, rolls: float, casts: float = 0.0) -> tuple[float, str]:
    """(MECHC100, models.LIFE_COST_SPLIT's note) The Life a second Citaqualotl's Thesis (a Dodge Roll's sacrifice) and
    Demon Stitcher (a Spell cast's) take, as life_sacrifice_income charges them, and how; (0, "") without the lines."""
    parts, total = [], 0.0
    pct = sum(float(m.group(1)) for t in texts if (m := CITAQUALOTL_GUARD.match(t.strip())))
    drain = pct / 100 * max(life, 0.0) * max(rolls, 0.0)
    if drain > 0:
        total += drain
        parts.append(f"{drain:,.0f}/s for Guard on Dodge Roll (Citaqualotl's Thesis)")
    pct = sum(float(m.group(1)) for t in texts if (m := STITCHER_ES.match(t.strip())))
    moved = pct / 100 * max(life, 0.0) * max(casts, 0.0)
    if moved > 0:
        total += moved
        parts.append(f"{moved:,.0f}/s for Energy Shield on Spell casts (Demon Stitcher)")
    return total, ", ".join(parts)


COMBO_GUARD = re.compile(r"^Gain (\d+(?:\.\d+)?) Guard for (\d+(?:\.\d+)?) seconds per Combo expended when using Skills$",
                         re.I)
WARD_END_GUARD = re.compile(r"^Gain Guard equal to Current Runic Ward for (\d+(?:\.\d+)?) seconds when Effect ends$", re.I)
# (MECHC103, R10, 1.0.0 lines 468-469: Olroth's Resolve) 1.0's line: "Lose 50% of Current Runic Ward when effect ends to
# gain 200% of that amount as Guard for 10 seconds" (the note's words; the exact item text waits for the 11 Dec export, so
# "its" / "Effect" / "the" are optional). The Guard: lost% x gain% of the current Runic Ward at the end (1.0 x current, as
# 0.5's line gave), and the Ward lost is a spend at the flask's uses (ward_end_spend: the current Ward then lower for
# this Guard; other Ward readers don't see the loss yet: an overcount of their Ward, small at a Life flask's pace,
# named). 1.0 also drops "Regenerate N% of maximum Runic Ward per second during Effect" (no reader here: ward_current
# reads the Ward recovery PoB gives, from the item's own lines). A 0.5 copy keeps 0.5's line (read by WARD_END_GUARD).
WARD_END_GUARD_10 = re.compile(r"^Lose (\d+(?:\.\d+)?)% of (?:your )?Current Runic Ward when (?:its |the )?Effect ends to "
                               r"gain (\d+(?:\.\d+)?)% of that amount as Guard for (\d+(?:\.\d+)?) seconds$", re.I)


def ward_end_spend(sustain: dict, rate: float, lost_pct: float, pool: float) -> dict:
    """`sustain` (build.ward_sustain's form) with the flask's Ward loss at its end added as a spend: `rate` uses a second,
    each `lost_pct`% of the Ward then (taken at the pool, the upper bound of the spend: the lower Ward reading)."""
    out = dict(sustain or {})
    if rate > 0 and lost_pct > 0 and pool > 0:
        out["Olroth's Resolve (Ward lost at its end)"] = (rate, rate, lost_pct / 100 * pool)
    return out


# (FIX3, U412; AUD1, 31 Dec: an OVERCOUNT of survival, 16 to 18% of what builds 0125 and 0149 can lose) Runic Ward that skills spend protected
# you in full: PoB's {Type}TotalHitPool and {Type}MaximumHitTaken hold the maximum, and nothing asked how much of it is there. Now the
# survival numbers read the Ward there is on average (ward_current; models.pool_missing takes the rest off), and Wardbound Minions, "Spend all
# your Runic Ward to summon Temporary Wardbound Casters", empty it at each use: it comes back at the income the other skills leave, so at p
# uses a second it is income / (2 p) on average, none of it is left as recovery against the boss (lived_hits.ward_income: the damage
# side gives every bit of it to extra minions, models.wardbound_extra), and it counts as Low Runic Ward while it refills
# (assumptions.ward_low_shares). Runic Ward no skill spends: as before. POE2_WARD_SPENT=0: the full Ward, as before.
WARD_SPENT = os.environ.get("POE2_WARD_SPENT", "1") != "0"


def ward_emptied(pool: float, sustain: dict) -> tuple[float, float] | None:
    """(uses a second, Runic Ward a second it refills at) of a skill that spends ALL your Runic Ward (Wardbound Minions); None without
    one in use, or where the Ward-cost skills outrun the Ward anyway."""
    from builder.search import models

    row = (sustain or {}).get(models.WARDBOUND)
    if not WARD_SPENT or pool <= 0 or not isinstance(row, (tuple, list)) or len(row) != 3 or _num(row[1]) <= 0:
        return None
    others = sum(_num(v[1]) * _num(v[2]) for k, v in sustain.items() if k != models.WARDBOUND and not k.startswith("_")
                 and isinstance(v, (tuple, list)) and len(v) == 3)
    left = _num(sustain.get("WardRecoveryPerSecond")) - others
    return (_num(row[1]), left) if left > 0 else None


def ward_missing(pool: float, sustain: dict) -> float:
    """(U412) The Runic Ward the build doesn't have on average, of its maximum `pool`."""
    return max(pool - ward_current(pool, sustain or {})[0], 0.0) if WARD_SPENT and pool > 0 else 0.0


def ward_current(pool: float, sustain: dict) -> tuple[float, str]:
    """(the average current Runic Ward, how): the maximum less each spend's average deficit while it refills (a spend c
    at p a second refilled at the build's Ward recovery R leaves p x c^2 / (2 R) missing on average; spends taken one at
    a time from full, a lower bound where they overlap); 0 when the spends outrun the recovery (held near empty)."""
    income = _num(sustain.get("WardRecoveryPerSecond"))
    uses = [(v[1], v[2]) for k, v in sustain.items() if not k.startswith("_") and k != "WardRecoveryPerSecond"
            and isinstance(v, (tuple, list)) and len(v) == 3 and v[1] > 0 and v[2] > 0]
    spent = sum(p * c for p, c in uses)
    if pool <= 0:
        return 0.0, "no Runic Ward"
    if emptied := ward_emptied(pool, sustain):  # (U412)
        rate, left = emptied
        back = left / rate
        now = back / 2 if back <= pool else pool - rate * pool ** 2 / (2 * left)
        return now, (f"Wardbound Minions spend all of it, {rate:.2f} times a second, and {left:,.1f} a second comes back: {min(back, pool):,.0f} of "
                     f"{pool:,.0f} by the next use, {now:,.0f} on average")
    if spent <= 0:
        return pool, f"nothing spends it: full, {pool:,.0f}"
    if income <= spent:
        return 0.0, f"spends {spent:,.1f} Ward/s against {income:,.1f} recovered: held near empty, 0"
    deficit = sum(p * min(c, pool) ** 2 / (2 * income) for p, c in uses)
    now = max(0.0, pool - deficit)
    return now, (f"{pool:,.0f} maximum less {deficit:,.0f} missing on average (spends {spent:,.1f} Ward/s, "
                 f"{income:,.1f} recovered): {now:,.0f}")


def event_guard(source: str, amount: float, rate: float, seconds: float, texts: list[str], life: float, how: str,
                paced: bool = True, expiry: float = 1.0, share: float = 1.0) -> tuple[float, float, dict]:
    """(Guard, its share of the fight, its row) for one event-driven Guard source (the note above). `life`: the pool its
    cap is 200% of; `share`: the share of the fight its events grant it at all (Decree of Flight: below full ES)."""
    inc = _guard_inc(texts)
    raw = max(amount, 0.0) * (1 + inc / 100)
    guard = min(raw, GUARD_CAP * max(life, 0.0))
    length = max(seconds, 0.0) * expiry
    r = max(rate, 0.0)
    up = (min(1.0, r * length) if paced else 1 - math.exp(-r * length)) if guard > 0 else 0.0
    up *= min(1.0, max(share, 0.0))
    whole = bool(full_guard_mods(guard, up))
    basis = (f"{how}; {guard:,.0f} Guard" + (f" (x {1 + inc / 100:.2f}, increased Guard gained)" if inc else "")
             + (f", capped at 200% of maximum Life (or Energy Shield: R33-6) from {raw:,.0f}" if raw > guard + 0.5 else "")
             + f" for {length:.3g} s" + (f" (x {expiry:.2f}, Buffs expire slower)" if expiry != 1 else "")
             + f" at {r:.3g} a second: up {up:.0%} of the fight ("
             + ("paced: rate x duration" if paced else "random events: 1 - e^(-rate x duration)") + "); "
             + ("up all fight, so counted in the defence floors through PoB's Guard pool (the manager's 18 Nov ruling "
                "(ii)); a hit spends Guard until the next grant" if whole
                else "part-time, so in no defence floor (the manager's 17 Nov ruling (b))")
             + "; PoB counts none; without it: no Guard")
    row = {"label": f"Guard from {source}" + (" (up all fight: in the defences)*" if whole
                                               else " (a row, not in the defences)*"),
           "value": (f"{guard:,.0f} Guard, up all fight" if whole else
                     f"{guard:,.0f} Guard, up {up:.0%} of the fight ({guard * up:,.0f} on average)" if up > 0
                     else "0: no event grants it here"),
           "basis": basis, "confidence": "MEDIUM (the event rate; the Guard's timing)",
           "play": f"{source}: {guard:,.0f} Guard while it lasts" if up > 0 else ""}
    return guard, up, row


# "while Frozen" / "while Bleeding" lines on you (MECHC42; MECH89's never-on rows, UNDERCOUNTS: PoB parses them under
# Condition Frozen / Bleeding, which only their configuration boxes set). Carriers (checked: every Stats id holding
# while_frozen / while_bleeding / when_frozen / if_frozen, and their Mods, PassiveSkills, skill stat sets and Soul Core
# users, game 26650308): physical_damage_reduction_rating_while_frozen (Flesh Withstands: "+500 to Armour while Frozen"),
# armour_+%_while_bleeding (Unfettered, Vale Dweller, the "Armour while Bleeding" smalls, a jewel-domain unique mod),
# life_regeneration_per_minute_%_while_frozen (Exclusive LifeRegenerationWhileFrozenUnique__1 and the mutated Vaal
# hand-wraps suffix: whether either can be got in a new league is UNVERIFIED, a research question; the model reads the
# text, so it counts only if the search offers it). The share Frozen is boss_hits.boss_freeze_on_you's, Bleeding
# boss_hits.bleeding_on_you's.
# - Armour: part-time, so a row only (the floors count only what is up all fight: the user's 9 Nov rule, as Bulwark).
# - Life Regeneration while Frozen: averaged over the fight, handed to PoB as plain "Regenerate N% of maximum Life per
#   second" x the Frozen share (as passive_models' flask-used regen; MEDIUM).
# Not modelled (said): "20% increased Movement Speed while Bleeding" (movement only), "Gain a Frenzy Charge on Hit while
# Bleeding" and "N% increased Physical Damage while Frozen" (no PoB unique carries either: Exclusive mods only; and a
# Frozen player doesn't hit), "Cannot be Shocked while Frozen" (the Shock while Frozen is a sliver of the fight).
FROZEN_ARMOUR = re.compile(r"^\+(\d+(?:\.\d+)?) to Armour while Frozen$", re.I)
BLEEDING_ARMOUR = re.compile(r"^(\d+(?:\.\d+)?)% increased Armour while Bleeding$", re.I)
FROZEN_REGEN = re.compile(r"^Regenerate (\d+(?:\.\d+)?)% of maximum Life per second while Frozen$", re.I)


def frozen_bleeding_lines(texts: list[str], frozen: float, bleeding: tuple[float, str]) -> tuple[list[dict], list[dict]]:
    """(mods, rows) for the build's "while Frozen" / "while Bleeding" lines (the note above). `frozen`: the share of the
    fight Frozen; `bleeding`: (share Bleeding, how)."""
    from builder.search import models

    lines = [t.strip() for t in texts]
    flat = sum(float(m.group(1)) for t in lines if (m := FROZEN_ARMOUR.match(t)))
    inc = sum(float(m.group(1)) for t in lines if (m := BLEEDING_ARMOUR.match(t)))
    regen = sum(float(m.group(1)) for t in lines if (m := FROZEN_REGEN.match(t)))
    mods, rows = [], []
    if flat > 0:
        rows.append({"label": f"+{flat:g} to Armour while Frozen (a row, not in the defences)*",
                     "value": f"+{flat:g} Armour {frozen:.0%} of the fight",
                     "basis": (f"Frozen {frozen:.0%} of the fight (the boss's Freezes on you); part-time, so not in the "
                               "defence floors (they count only what is up all fight); PoB counts none (its box is off)"),
                     "confidence": "MEDIUM-LOW (the Freeze share)", "play": ""})
    share, how = bleeding
    if inc > 0:
        rows.append({"label": f"{inc:g}% increased Armour while Bleeding (a row, not in the defences)*",
                     "value": f"{inc:g}% increased Armour {share:.0%} of the fight",
                     "basis": (f"{how}; part-time, so not in the defence floors (they count only what is up all "
                               "fight); PoB counts none (its box is off)" if share > 0 else
                               f"never Bleeding: {how}; without a Bleed source it adds nothing"),
                     "confidence": "MEDIUM (the Bleed share)", "play": ""})
    if regen > 0:
        if frozen > 0:
            mods.append(models.line("Regenerate 1% of maximum Life per second", regen * frozen))
        rows.append({"label": f"Regenerate {regen:g}% of maximum Life per second while Frozen*",
                     "value": f"{regen * frozen:.2f}% of maximum Life a second on average (Frozen {frozen:.0%} of the fight)",
                     "basis": "the line x the share of the fight the boss's Freezes hold you, averaged over the fight; "
                              "PoB counts none (its box is off)",
                     "confidence": "MEDIUM-LOW (the Freeze share)", "play": ""})
    return mods, rows


# "if you've Killed Recently" lines and "Lose N% of maximum Mana / Energy Shield on Kill" (MECHC42; MECH89's never-on
# rows; the manager's 10:55 ruling: each line on its own, never through PoB's KilledRecently box, which also switches on
# Onslaught on Kill, Phasing, the "Gain N Life on Kill per Level" lines and others: ModCache holds 25 lines under it).
# PoB's own parses stay off (its box is never set). Kills are the build's own (models.kill_rate: the boss preset's adds,
# 0 against a lone boss, whose death ends the fight; plus your own minions Killed, counted as Kills by lines that don't say
# "enemy": the ruling on A17-4, LOW). "Recently" is the past 4 s (KeywordPopups Recently); kills taken as random: on
# 1 - e^(-4 k) of the fight (MEDIUM). Carriers (checked: PoB's ModCache keys holding "Killed Recently" and "on Kill"
# under Condition KilledRecently; the never-on audit's rows): Primal Growth / its small (Area of Effect), Adrenaline Rush
# (Attack Speed; its Movement Speed and the other Movement Speed lines not modelled: movement only), the crit smalls
# (Critical Hit Chance), Arvil's Wheel and the Exclusive UniqueMaximumManaOnKillPercent (Mana lost), the Energy Shield
# twin (Exclusive). Not here: Bond of the Wolf's Companion Onslaught on Kill (a companion's kills, MECH-B's), "You have
# Phasing if you've Killed Recently" (evasion-side, no number our floors read), the "for each Shocked Enemy you've Killed
# Recently" and "Killed a Cursed Enemy Recently" lines (PoE1 leftovers / other conditions: not checked here, UNVERIFIED).
#
# (POBA4, the manager's 10 Dec 00:00 order (2): EVERY "Killed Recently" / "killed in the past N seconds" wording at the
# build's own Kills, still each line on its own.) The wordings with a PoE2 carrier (checked: every Stats id of 26650308
# holding "kill" with recent / past_N / last_N / _seconds / _ms, and its users in Mods, PassiveSkills, SoulCoreStats and
# GrantedEffectStatSets; display texts from stat_descriptions.csd; scratch/poba4/probe/killinv.py; second source PoB's
# ModCache keys holding "Killed"):
# - "N% increased <stat> if you've Killed Recently": Area of Effect (area_attacks26, the Vaal-mutated unique), Attack
#   Speed (movement_speed11), Critical Hit Chance (criticals4 / 6), Movement Speed (movement_speed6 / 8_ / 11, two
#   uniques: now read too, movement at its share);
# - "N% increased Armour and Evasion Rating if you've killed a Taunted Enemy Recently" (a unique): Kills of Taunted
#   enemies, so the share of the Kills Taunted: 1 when the build has a Taunt source (an enabled gem or line naming
#   Taunt), else 0 (no source: 0, said; LOW);
# - "N% increased Elemental Damage if you've Killed a Cursed Enemy Recently" (a unique): the Kills Cursed: 1 with an
#   enabled curse gem (its area over the adds by the boss, LOW), else 0;
# - "Adds N to M Lightning Damage for each Shocked Enemy you've Killed Recently" (a unique): the mean count of Shocked
#   Kills in the past 4 s, 4 k s (a sliding window's time average, exact for random Kills), s the share of Kills Shocked
#   taken as the main skill's Shock chance a hit (PoB's ShockChancePerHit; LOW: the add's Shock before the killing hit);
# - "You take N Chaos Damage per second for T seconds on Kill" (deaths_oath_debuff_on_kill_duration_ms, Death's Oath;
#   POBA4 rank 958): a Kill in the past T s, 1 - e^(-T k), the debuff refreshed (UNVERIFIED whether it stacks: the
#   lower reading for a downside would be stacking; named), as PoB's ChaosDegen BASE x that share;
# - "You have Phasing if you've Killed Recently" and any other body with no number: a FLAG (no share of a flag), a row
#   only, as before.
# - (MECHR32; MECHR26 unread rows 580 / 581 / 1152 / 1153, an UNDERCOUNT wherever the build kills) "N% <stat> per Enemy
#   killed Recently, up to a maximum of M%" (1.0 tree: Ripping Blade "2% increased Attack Speed with Swords ...,
#   up to a maximum of 20%", Heavy Blade "Sword Skills have 3% increased Area of Effect ..., up to a maximum of 30%";
#   the only 1.0 carriers of a per-kill-capped stat (checked: every game-27491293 table row whose stats hold
#   killed_recently, scratch/mechr32/statrefs.py; poe2db not checked, UNVERIFIED there). PoB's pattern wants "up to N%",
#   so the line keeps an unparsed remainder and PoB applies none of it (Item.lua 2761 skips a line with .extra;
#   POE2T32480: supported false). Read as the mean of min(N x n, M) over a 4 s window of the build's ENEMY Kills at
#   random (n ~ Poisson(4 k), k = models.kill_rate's enemies a second: the boss preset's adds, or a mapping request's
#   packs at the build's clear speed, packs.kill_stats; own minions Killed don't count: the line says Enemy). A lone
#   boss: 0, said. Kills in packs come in bursts, which a Poisson window spreads out (MEDIUM-LOW, named).
# The rest of the Killed Recently stats ("haven't Killed Recently", "+N maximum Totems if
# you or your Totems have Killed in the past 8 seconds", the minions' lines ...) have no carrier in 26650308 (users 0 in
# the tables above; PoE1 leftovers); a "haven't" line would need PoB's own parse cancelled (its box is off, so PoB
# counts it all fight): not handled here, named. The text of each read line is the line without its condition; PoB
# parses it (POE2T18301, killprobe.py: the same mods, no condition tag; on Lightning Arrow at 0.25 Kills/s each
# delta is the share x PoB's own line with its box on), scaled by the share (models.line).
# (AUDIT73 A67-94) "Enemy" or 1.0's "Target" (the 1.0 rename, as the ledger's matches take both; whether 1.0 rewords these
# uniques is UNVERIFIED: either wording reads the same)
KILLED_RECENTLY = re.compile(r"^(?P<body>.+?) if you(?:'ve| have)? (?:killed|Killed)(?P<kind> an Enemy| a Target|"
                             r" a Taunted (?:Enemy|Target)| a Cursed (?:Enemy|Target))? Recently$", re.I)
KILLED_EACH = re.compile(r"^(?P<body>.+?) for each (?P<kind>Shocked) (?:Enemy|Target) you've Killed Recently$", re.I)
KILLED_PAST = re.compile(r"^You take (\d+(?:\.\d+)?) Chaos Damage per second for (\d+(?:\.\d+)?) seconds on Kill$", re.I)
KILLED_CAPPED = re.compile(r"^(?P<pre>.*?)(?P<num>\d+(?:\.\d+)?)%(?P<post> (?:increased|reduced) .+?) per (?:Enemy|Target) "
                           r"killed Recently, up to a maximum of (?P<cap>\d+(?:\.\d+)?)%$", re.I)

# PoB's parser has no "Sword Skills have N% increased Area of Effect" (POE2T32481: the bridge refused the line), so that
# body goes in as PoB's AreaOfEffect INC on its Sword weapon flag, how PoB scopes "with Swords" (ModParser 1016).
KILLED_CAPPED_SCOPED = {("sword skills have", "increased area of effect"): ("AreaOfEffect", "Sword")}


def capped_kill_mean(step: float, cap: float, mean_kills: float) -> float:
    """(MECHR32, KILLED_CAPPED) E[min(step x n, cap)] for n ~ Poisson(mean_kills)."""
    if step <= 0 or cap <= 0 or mean_kills <= 0:
        return 0.0
    full = math.ceil(cap / step - 1e-9)  # (n at or past this many Kills gives the cap)
    p, below, total = math.exp(-mean_kills), 0.0, 0.0
    for n in range(full):
        total += p * step * n
        below += p
        p *= mean_kills / (n + 1)
    return total + cap * max(0.0, 1.0 - below)
KILLED_FLAGS = re.compile(r"^[^\d]*$")  # (a body with no number is a flag, e.g. "You have Phasing": a row, no share)
# (POBAFIX4, POBA4 rank 449) Life too: the game's maximum_life_%_lost_on_kill and a negative recover_%_maximum_life_on_kill
# both print "Lose N% of maximum Life on Kill" (stat_descriptions.csd 59571-59593, game 26650308)
KILL_LOSS = re.compile(r"^Lose (\d+(?:\.\d+)?)% of maximum (Life|Mana|Energy Shield) on Kill$", re.I)
KILL_PCT_BODY = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) (.+)$", re.I)


def killed_recently_share(kills: float, seconds: float = 4.0) -> float:
    """The share of the fight with a Kill in the past `seconds` (4 s: Recently) at `kills` a second (random)."""
    return 1 - math.exp(-seconds * kills) if kills > 0 else 0.0


def killed_recently_match(text: str) -> bool:
    """Whether `text` is a line killed_recently_lines reads."""
    t = text.strip()
    return bool(KILLED_RECENTLY.match(t) or KILLED_EACH.match(t) or KILLED_PAST.match(t) or KILLED_CAPPED.match(t))


# (AUDIT69 A67-67) a line that APPLIES Taunt, by the game's stats (26650308 Stats ids with "taunt": chance_to_taunt_on_hit_%,
# attacks_ / minion_ / totemified_skills_ / raised_zombie_ chance to Taunt, taunt_on_projectile_hit_chance_%,
# local_flask_taunt_enemies_on_use_radius, totems_taunt_enemies_around_them..., display_nearby_enemies_are_taunted): not a
# line that only READS Taunted enemies ("Taunted enemies take N% more damage", "... if you've Killed a Taunted Enemy").
# A Taunt from a skill gem's own stats isn't read here (LOW, UNVERIFIED which 1.0 skills Taunt: the "0" row stands).
TAUNT_SOURCE = re.compile(r"\b(?:chance to Taunt|Taunts? (?:Enemies|nearby|on)|Enemies (?:are|have been) Taunted|"
                          r"Taunt Enemies)\b", re.I)


def kill_kinds(texts: list[str], cursing: bool, shock_chance) -> dict[str, tuple[float, str]]:
    """{kind: (share of the Kills of that kind, how)} for killed_recently_lines (the note above; LOW): Taunted 1 with a
    Taunt source among the build's lines (other than a Killed Recently line), Cursed 1 with an enabled curse gem, Shocked
    the main skill's Shock chance a hit (`shock_chance`: a callable, read only when a Shocked line is there)."""
    lines = [t.strip() for t in texts]
    taunt = any(TAUNT_SOURCE.search(t) and not killed_recently_match(t) for t in lines)
    # (AUDIT69 A67-67) the build decides the share; where we can't read it (the Taunt's chance per add, the curse's area
    # against the preset's adds' spread) the reading is a LOW "taken 1" with the "0" row beside it, not a silent 100%
    out = {"Taunted": (1.0, "a line of yours applies Taunt (LOW: taken to Taunt every add you kill; rows: taken 1 / 0 "
                            "if the adds you kill aren't Taunted)") if taunt else
                      (0.0, "no line of yours applies Taunt: 0"),
           "Cursed": (1.0, "an enabled curse gem (LOW: its area taken to cover every add you kill; rows: taken 1 / 0 "
                           "if the curse stays on the boss)") if cursing else
                     (0.0, "no curse gem: 0")}
    if any(KILLED_EACH.match(t) for t in lines):
        chance = min(max(float(shock_chance() or 0.0), 0.0), 100.0) / 100
        out["Shocked"] = (chance, f"the main skill's Shock chance a hit {chance:.0%} (LOW)")
    return out


def killed_recently_lines(texts: list[str], kills: tuple,
                          kinds: dict[str, tuple[float, str]] | None = None) -> tuple[list[dict], list[dict]]:
    """(mods, rows) for the build's Killed Recently lines at its own kills (the note above). `kills`: models.kill_rate's
    (enemies/s, all/s, how); `kinds`: {"Taunted" / "Cursed" / "Shocked": (share of the Kills that are, how)}, 0 when
    absent."""
    from builder.search import models

    kinds = kinds or {}
    enemies, total = float(kills[0] or 0.0), float(kills[1] or 0.0)
    how = kills[2] if len(kills) > 2 else ""
    pct: dict[str, float] = {}  # (the old form: "N% increased <stat>" summed per stat, then "1% increased <stat>" x N s)
    mods, rows = [], []

    def row(label: str, value: str, basis: str, play: str = "") -> None:
        rows.append({"label": label + "*", "value": value, "basis": basis, "play": play,
                     "confidence": "LOW (the boss preset's add kills; own minions Killed counted, LOW)"})

    for raw in texts:
        t = raw.strip()
        if m := KILLED_RECENTLY.match(t):
            body, kind = m.group("body"), (m.group("kind") or "").strip()
            enemy_only = bool(kind)
            k = enemies if enemy_only else total
            part, part_how = 1.0, ""
            for name in ("Taunted", "Cursed"):
                if name in kind:
                    part, part_how = kinds.get(name, (0.0, f"no {name} source: 0"))
                    part_how = f"; {part:.0%} of the Kills {name} ({part_how})"
            share = killed_recently_share(k * part)
            if KILLED_FLAGS.match(body):
                row(t, f"{share:.0%} of the fight (a flag: a row only, not in the score)",
                    f"{k:.3f} Kills a second ({how}){part_how}: 1 - e^(-4 k)")
                continue
            if (p := KILL_PCT_BODY.match(body)) and not kind:
                sign = 1.0 if p.group(2).lower() == "increased" else -1.0
                key = p.group(3)
                pct[key] = pct.get(key, 0.0) + sign * float(p.group(1))
                continue
            if share > 0:
                mods.append(models.line(body, share))
            row(t, f"{share:.0%} of the fight (a Kill{' of a ' + kind.split()[-2] + ' enemy' if kind and len(kind.split()) > 2 else ''} in the past 4 s)",
                (f"{k:.3f} Kills a second ({how}){part_how}, at random: 1 - e^(-4 k); PoB counts none (its box is never "
                 "set)") if share > 0 else f"no such Kills before the boss dies ({how}{part_how}): 0",
                f"Kill the boss's adds to keep it on: with them {share:.0%} of the fight, without them 0." if share > 0 else "")
        elif m := KILLED_EACH.match(t):
            part, part_how = kinds.get("Shocked", (0.0, "no Shock: 0"))
            count = 4.0 * enemies * part
            if count > 0:
                mods.append(models.line(m.group("body"), count))
            row(t, f"{count:.2f} Shocked Kills in the past 4 s on average",
                f"4 s x {enemies:.3f} enemy Kills a second ({how}) x {part:.0%} of them Shocked ({part_how}): the "
                "time-average count of a 4 s window; PoB counts none (its count box is never set)")
        elif m := KILLED_CAPPED.match(t):  # (MECHR32: KILLED_CAPPED's note)
            step, cap = float(m.group("num")), float(m.group("cap"))
            mean = capped_kill_mean(step, cap, 4.0 * enemies)
            if mean > 0 and (scoped := KILLED_CAPPED_SCOPED.get((m.group("pre").strip().lower(),
                                                                  m.group("post").strip().lower()))):
                stat, flag = scoped  # (PoB parses no "<Weapon> Skills have ..." line: KILLED_CAPPED_SCOPED's note)
                mods.append(models.raw_mod(stat, "INC", mean, mod_flags=[flag]))
            elif mean > 0:
                mods.append(models.line(f"{m.group('pre')}1%{m.group('post')}", mean))
            row(t, f"{mean:.1f}% on average (up to {cap:g}%)",
                (f"{4.0 * enemies:.2f} enemy Kills in the past 4 s on average ({enemies:.3f}/s, {how}), at random: the "
                 f"mean of min({step:g}% x Kills, {cap:g}%); PoB reads none of the line (its count box is never set)")
                if mean > 0 else f"no enemy Kills ({how}): 0",
                (f"Kill the adds or packs to feed it: with them {mean:.1f}% on average, without them 0." if mean > 0
                 else ""))
        elif m := KILLED_PAST.match(t):
            dps, seconds = float(m.group(1)), float(m.group(2))
            share = killed_recently_share(total, seconds)
            if share > 0:
                mods.append(models.raw_mod("ChaosDegen", "BASE", dps * share, tag="KilledPast"))
            row(t, f"{dps * share:,.0f} Chaos Damage a second on average ({share:.0%} of the fight)",
                (f"a Kill in the past {seconds:g} s at {total:.3f} Kills a second ({how}): 1 - e^(-{seconds:g} k); the "
                 "debuff refreshed, not stacked (UNVERIFIED); PoB counts none (its box is never set)") if share > 0 else
                f"no Kills before the boss dies ({how}): 0")
    share = killed_recently_share(total)
    for what, value in pct.items():
        if share > 0:
            mods.append(models.line(f"1% increased {what}", value * share))
        word = "increased" if value >= 0 else "reduced"
        row(f"{abs(value):g}% {word} {what} if you've Killed Recently",
            f"{value * share:.2f}% on average (a Kill in the past 4 s {share:.0%} of the fight)",
            (f"{total:.3f} Kills a second ({how}) x 4 s, kills at random: 1 - e^(-4 k); PoB counts none (its box is "
             "never set)") if share > 0 else f"no Kills before the boss dies ({how}): 0",
            ("Kill the boss's adds (or your own minions, LOW) to keep it on: with them "
             f"{value * share:.2f}% on average, without them 0.") if share > 0 else "")
    return mods, rows


def kill_loss_income(income: "Income", texts: list[str], mana: float, es: float, kills: tuple,
                     life: float = 0.0, main_kills: float = 0.0) -> list[dict]:
    """Arvil's Wheel's "Lose N% of maximum Mana on Kill" into ManaLostOnKill (NEGATIVE) at all the build's Kills (a
    downside: the cautious side counts own minions Killed too), and (POBAFIX4, POBA4 rank 449) the Life twin into
    LifeLostOnKill (PoB's own negative LifeOnKill is added back in on_kill, so the loss counts once); the Energy Shield
    twin a row only (the Energy Shield recovery pool doesn't read event fields yet). Returns its rows."""
    total, how = float(kills[1] or 0.0), kills[2] if len(kills) > 2 else ""
    rows = []
    for t in texts:
        if not (m := KILL_LOSS.match(t.strip())):
            continue
        pct, pool = float(m.group(1)), m.group(2).title()
        size = {"Mana": mana, "Life": life}.get(pool, es)
        lost = pct / 100 * max(size, 0.0) * max(total, 0.0)
        if pool in ("Mana", "Life") and lost > 0:
            income.rates[f"{pool}LostOnKill"] -= lost
            if main_kills > 0 and total > 0:  # (R10 MODEL18: the main's own Kills' part, MAIN_HIT_INCOME; the cap keeps
                # a loss fixed, models.main_hit_income clamps it out, so only survival reads it)
                income.main_hit[f"{pool}LostOnKill"] = (income.main_hit.get(f"{pool}LostOnKill", 0.0)
                                                         - lost * min(main_kills / total, 1.0))
            income.parts.append(f"{pool} lost on Kill: {pct:g}% of {size:,.0f} x {total:.3f} Kills/s: -{lost:,.1f}/s")
        rows.append({"label": f"Lose {pct:g}% of maximum {pool} on Kill*",
                     "value": f"-{lost:,.1f} {pool} a second" if lost > 0 else "0: no Kills before the boss dies",
                     "basis": (f"{pct:g}% of your {size:,.0f} maximum {pool} x {total:.3f} Kills a second ({how})"
                               + (f"; counted in the {pool} sustain" if pool in ("Mana", "Life") else
                                  "; a row only: the Energy Shield recovery doesn't read on-Kill events yet")),
                     "confidence": "LOW (the boss preset's add kills)", "play": ""})
    return rows


# Immaterial (MECHC42; MECH89's never-on row, 3.0): "50% increased Evasion Rating if Energy Shield Recharge has started in
# the past 2 seconds" (PoB: Condition EnergyShieldRechargePastTwoSec, set only by its box; the stat evasion_rating_+%_if_
# energy_shield_recharge_started_in_past_2_seconds has the one carrier, checked: Stats ids holding recharge_started /
# begin_es_recharge and their users in every table, game 26650308; PoB's ModCache: this line only). Recharge starts after
# PoB's EnergyShieldRechargeDelay with no hit: with the boss's landed hits at random (h a second, boss_hits.landing_hits)
# each hit is followed by a start when the next comes after the delay d, so starts come at h e^(-h d) a second, and one
# has started in the past 2 s on 1 - e^(-2 h e^(-h d)) of the fight (MEDIUM; the item / charm starts of flasks.
# es_recharge_starts not added: the lower reading). No Energy Shield, or no landed hit: 0. Part-time, so a row only (the
# floors count only what is up all fight).
RECHARGE_STARTED_EVASION = re.compile(r"^(\d+(?:\.\d+)?)% increased Evasion Rating if Energy Shield Recharge has "
                                      r"started in the past 2 seconds$", re.I)


def recharge_started_row(texts: list[str], stats: dict) -> dict | None:
    """Immaterial's row (the note above); None without the line."""
    from builder.search import boss_hits

    value = sum(float(m.group(1)) for t in texts if (m := RECHARGE_STARTED_EVASION.match(t.strip())))
    if value <= 0:
        return None
    es = max(float(stats.get("EnergyShield") or 0.0), 0.0)
    delay = float(stats.get("EnergyShieldRechargeDelay") or 0.0) or 4.0
    hits = boss_hits.landing_hits(stats) if es > 0 else 0.0
    starts = hits * math.exp(-hits * delay) if hits > 0 else 0.0
    share = 1 - math.exp(-2.0 * starts) if starts > 0 else 0.0
    return {"label": f"{value:g}% increased Evasion Rating after Energy Shield Recharge starts (a row, not in the defences)*",
            "value": f"{value:g}% increased Evasion Rating {share:.0%} of the fight",
            "basis": (f"{hits:.2f} landed boss hits a second, each followed by a Recharge start when the next comes after "
                      f"your {delay:.2f} s delay: {starts:.3f} starts a second, one in the past 2 s on {share:.0%} of the "
                      "fight (item and charm starts not added: the lower reading); part-time, so not in the defence "
                      "floors; PoB counts none (its box is off)" if es > 0 else "no Energy Shield: never Recharges, 0"),
            "confidence": "MEDIUM (random hits)", "play": ""}


# The raised-Block rune (MECHC42; MECHC38 / MECHC39's rows-only leftover): "+N% to maximum Block chance if you've Blocked
# with a raised Shield Recently" (the Soul Core's additional_maximum_block_%_if_blocked_with_active_block_recently, its
# one carrier: checked, every Stats id holding active_block / raised / shield_raised and their users in every table, game
# 26650308; PoB's ModCache has no key for it: unparsed, so no overcount). Raised Blocks a second: the boss's hits (one
# every enemySkillTime) x the share of the fight the shield is raised (1 for a channelled shield skill, ACTIVE_BLOCK_
# CHANNELS; Raise Shield taps x RAISED_TAP_SECONDS; else 0), every Blockable hit Blocked while raised (as raised_block_
# taken); a raised Block in the past 4 s on 1 - e^(-4 r) of the fight (MEDIUM-LOW). Part-time, and it moves Block only
# where Block chance reaches its maximum: a row only.
RAISED_MAX_BLOCK = re.compile(r"^\+(\d+(?:\.\d+)?)% to maximum Block chance if you've Blocked with a raised Shield "
                              r"Recently$", re.I)


def raised_max_block_row(texts: list[str], raised: float, every: float, block: float, block_max: float) -> dict | None:
    """The rune's row (the note above): `raised` the share of the fight the shield is up, `every` the boss's seconds
    between hits, `block` / `block_max` PoB's Block chance and its maximum (%); None without the line."""
    value = sum(float(m.group(1)) for t in texts if (m := RAISED_MAX_BLOCK.match(t.strip())))
    if value <= 0:
        return None
    rate = min(max(raised, 0.0), 1.0) / (every or 0.7)
    share = 1 - math.exp(-4.0 * rate) if rate > 0 else 0.0
    capped = block_max > 0 and block >= block_max
    return {"label": f"+{value:g}% to maximum Block chance after a Block with your shield raised (a row)*",
            "value": f"+{value:g}% maximum Block {share:.0%} of the fight",
            "basis": ((f"{rate:.2f} raised Blocks a second (the shield up {raised:.0%} of the fight, every Blockable hit "
                       f"Blocked then), one in the past 4 s on {share:.0%} of the fight" if share > 0 else
                       "the build never raises its shield (no channelled shield skill, no Raise Shield taps): 0")
                      + f"; your Block chance {block:g}% against its {block_max:g}% maximum: "
                      + ("at the maximum, so this would raise it" if capped else "below the maximum, so it adds nothing now")
                      + "; part-time, so not in the defence floors; PoB doesn't read the line"),
            "confidence": "MEDIUM-LOW (the raised share from the build's own shield use)",
            "play": ("Raise your shield into the boss's hits to keep it on" if share > 0 and capped else "")}


# Sacrifice of Blood (MECHC43; MECH89's never-on rows, an UNDERCOUNT: PoB parses it under Multiplier:LifeSpentRecently,
# ModCache 9222, set only by the Configuration box multiplierLifeSpentRecently, which the optimizer never sets; that box
# also feeds "if you've spent Life recently" lines and an Arcane Surge grant (ModParser 2047 / 4447), so it stays off):
# "Regenerate 1 Life per second per 16 Life spent in the past 4 seconds" (a Timeless jewel's conquered passive, PoB
# LegionPassives abyss_keystone_4; the model reads the text, wherever it comes from). The Life spent in the past 4 s:
# 4 s x PoB's LifePerSecondCost, the main skill's Life cost a second at its use rate (other skills' Life costs aren't
# counted: the lower reading, an UNDERCOUNT named in the row), steady. A plain "Regenerate N Life per second" for PoB.
LIFE_SPENT_REGEN = re.compile(r"^Regenerate (\d+(?:\.\d+)?) Life per second per (\d+) Life spent in the past 4 seconds$",
                              re.I)


def life_spent_regen(texts: list[str], life_cost: float) -> tuple[list[dict], list[dict]]:
    """(mods, rows) for the LIFE_SPENT_REGEN lines at `life_cost` (Life spent a second); nothing without a line."""
    from builder.search import models

    found = [(float(m.group(1)), float(m.group(2))) for t in texts if (m := LIFE_SPENT_REGEN.match(t.strip()))]
    if not found:
        return [], []
    spent = 4.0 * max(life_cost, 0.0)
    regen = sum(each * (spent / per) for each, per in found if per > 0)
    mods = [models.line("Regenerate 1 Life per second", regen)] if regen > 0 else []
    return mods, [{
        "label": "Regenerate Life per Life spent in the past 4 seconds*",
        "value": f"{regen:.1f} Life per second",
        "basis": (f"{spent:.0f} Life spent in the past 4 s (the main skill's {life_cost:.1f} Life cost a second x 4, "
                  "steady; other skills' Life costs not counted: the lower reading)" if spent > 0 else
                  "the main skill costs no Life: 0 (other skills' Life costs not counted)")
                 + "; PoB's box for it is never set",
        "confidence": "MEDIUM (the main skill's costs only)",
        "play": ("Keep using your Life-costing skill: without it 0 regeneration" if regen > 0 else "")}]



# (MECHC77; the coverage audit's open unique row 15.0, 6 of NINJA1's codes; an UNDERCOUNT of Deflection) Forgotten
# Warden: "+(70-100) to Deflection Rating per 50 missing Energy Shield" (stat
# +_deflection_rating_per_50_missing_maximum_energy_shield, Mods UniqueDeflectionRatingPerMissingEnergyShield1; checked:
# the Stats ids holding both "deflection" and "energy_shield" in game 26650308: that one; its carriers in Mods: that one
# unique; no PassiveSkills row). PoB parses it only in part (ModCache 259 / 1227: DeflectionRating BASE with "per 50
# missing Energy Shield" left over), so it applies nothing (PLANS3: a line with leftover text is never applied). The
# missing Energy Shield: none while on Full Energy Shield (full_es_share, MEDIUM); below full, half of the maximum on
# average (the Energy Shield left spread from 0 to full: Decree of Flight's reading, MEDIUM-LOW). "Missing" read as the
# maximum less the current (MECHC79, RESEARCH73's R73-10, MEDIUM-HIGH: the game's helper stats
# track_missing_energy_shield_in_chunks_of_50 / amount_of_missing_50_energy_shield_chunks count the deficit in WHOLE
# chunks: floor(missing / 50), averaged over the missing spread evenly from 0 to the maximum: warden_chunks). Rows:
# missing all of it below full (the upper reading); on full all fight (none). Defence only (Deflection lowers hits'
# damage).
WARDEN_DEFLECTION = re.compile(r"^\+(\d+(?:\.\d+)?) to Deflection Rating per (\d+(?:\.\d+)?) missing Energy Shield$",
                               re.I)
WARDEN_ENTRY = "model-mechc77-deflection-per-missing-es"


def warden_chunks(es: float, every: float) -> float:
    """(MECHC79, R73-10) The average of floor(X / every) for X spread evenly from 0 to `es`: whole chunks only."""
    if es <= 0 or every <= 0:
        return 0.0
    k, rest = divmod(es, every)
    return (every * k * (k - 1) / 2 + k * rest) / es


def warden_deflection(texts: list[str], es: float, full: float, full_how: str,
                      forbidden: set | frozenset = frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Forgotten Warden's line (WARDEN_DEFLECTION's note): `es` maximum Energy Shield, `full` the share
    of the fight on Full Energy Shield (full_es_share) and its how."""
    from builder.search import models

    found = [(float(m.group(1)), float(m.group(2))) for t in texts if (m := WARDEN_DEFLECTION.match(t.strip()))]
    if not found:
        return [], []
    label = "Deflection Rating per missing Energy Shield (Forgotten Warden)*"
    if WARDEN_ENTRY in forbidden:
        return [], [{"label": label, "value": "not counted", "entry": WARDEN_ENTRY, "confidence": "LOW",
                     "basis": f"the request switches off ledger entry {WARDEN_ENTRY}: as in PoB, none"}]
    per = sum(n / every for n, every in found if every > 0)
    below = min(max(1.0 - full, 0.0), 1.0)
    missing = below * max(es, 0.0) / 2
    # (MECHC79, R73-10: whole chunks of 50, warden_chunks; was per x the average missing)
    rating = below * sum(n * warden_chunks(max(es, 0.0), every) for n, every in found if every > 0)
    upper = below * sum(n * (max(es, 0.0) // every) for n, every in found if every > 0)
    if rating <= 0:
        return [], [{"label": label, "value": "0", "entry": WARDEN_ENTRY, "confidence": "MEDIUM",
                     "basis": (f"no Energy Shield missing on average ({es:,.0f} maximum; on Full Energy Shield "
                               f"{1 - below:.0%} of the fight: {full_how}); PoB applies none of the line")}]
    return [models.raw_mod("DeflectionRating", "BASE", rating)], [{
        "label": label, "value": f"+{rating:,.0f} Deflection Rating on average", "entry": WARDEN_ENTRY,
        "confidence": "MEDIUM-LOW",
        "basis": (f"{per * 50:g} per 50 Energy Shield missing; below Full Energy Shield {below:.0%} of the fight "
                  f"({full_how}), half your {es:,.0f} missing on average then (MEDIUM-LOW, Decree of Flight's reading): "
                  f"{missing:,.0f} missing on average, counted in whole chunks of 50 (R73-10, MEDIUM-HIGH). Rows: all of "
                  f"it missing below full: +{upper:,.0f}; on "
                  "full all fight: none. PoB parses the line only in part and applies none of it"),
        "play": "Its Deflection grows as your Energy Shield is spent: it counts only below Full Energy Shield"}]


# Wildwood Persistence (MECHC82; MECHC79's open row, a defence UNDERCOUNT: 0 before): "10% increased Life Recovery rate
# per 5% missing Unreserved Life" (stat life_recovery_rate_+%_per_5%_missing_life; checked: the only Stats id holding
# life_recovery_rate with missing, game 26650308; poe2db not checked, UNVERIFIED there). PoB's ModCache 1634 parses it with
# "per 5% missing Unreserved Life" left over, so it applies none of it (PLANS3: a part-parsed line is never applied).
# The missing Life: each landed boss hit takes h Life (life_flows: the hits reaching Life after Energy Shield's refill and
# Mind over Matter, over the landed hits a second, objective.boss_taken), then the build's recovery refills it, so while
# below Full Life the missing Life runs from h down to 0, spread evenly (a sawtooth: the refill's rate sets how long, not
# the spread), counted per WHOLE 5% (as R73-10's chunks: warden_chunks) of Unreserved Life (PoB's LifeUnreserved), per
# damage type (its own TakenHit x the share reaching Life, each type weighted by the time its dips take to refill: whole
# steps averaged over the mean hit read 0 where every real hit passes a step). The
# bonus counts only while below Full Life, which is the only time Life recovery does anything (at full it is wasted):
# so the headline is the below-full average, applied as "increased Life Recovery rate" (PoB then scales regeneration,
# leech, flasks and recoup with it; MEDIUM). Rows: the whole-fight average (x the share below full: lower); a hit landing
# before the last one is refilled (Life missing more than h: higher) isn't followed (the lower reading). Caveats
# checked: what moves the missing Life: the boss's landed hits (the preset's cadence and sizes after mitigation, evade,
# block and Deflection: boss_taken), Energy Shield in front (life_flows' spill), Mind over Matter, Life reserved (the
# Unreserved share: PoB's LifeUnreserved), Chaos Inoculation (Life 1: 0), Life costs (not added to h: lower).
WILDWOOD = re.compile(r"^(\d+(?:\.\d+)?)% increased Life Recovery rate per (\d+(?:\.\d+)?)% missing Unreserved Life$",
                      re.I)
WILDWOOD_ENTRY = "model-mechc82-recovery-per-missing-life"
WILDWOOD_FIELDS = ("LifeUnreserved",)


def wildwood_persistence(texts: list[str], stats: dict,
                         forbidden: set | frozenset = frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for WILDWOOD's line (the note above); `stats` as full_life_share's with LifeUnreserved."""
    from builder.search import models, objective

    found = [(float(m.group(1)), float(m.group(2))) for t in texts if (m := WILDWOOD.match(t.strip()))]
    if not found:
        return [], []
    label = "Life Recovery rate per 5% missing Unreserved Life (Wildwood Persistence)*"
    if WILDWOOD_ENTRY in forbidden:
        return [], [{"label": label, "value": "not counted", "entry": WILDWOOD_ENTRY, "confidence": "LOW",
                     "basis": f"the request switches off ledger entry {WILDWOOD_ENTRY}: as in PoB, none"}]
    if _num(stats.get("ChaosInoculation")) > 0:
        return [], [{"label": label, "value": "0", "entry": WILDWOOD_ENTRY, "confidence": "MEDIUM",
                     "basis": "Chaos Inoculation: Life is 1, never missing"}]
    pool = _num(stats.get("LifeUnreserved")) or _num(stats.get("Life"))
    hits = objective.boss_taken(stats)[1]
    hit_life = life_flows(stats)[1]
    full, full_how = full_life_share(stats)
    below = min(max(1.0 - full, 0.0), 1.0)
    if pool <= 0 or hits <= 0 or hit_life <= 0 or below <= 0:
        return [], [{"label": label, "value": "0", "entry": WILDWOOD_ENTRY, "confidence": "MEDIUM",
                     "basis": f"no Life missing on average ({full_how}); PoB applies none of the line"}]
    # each damage type's own hit (its TakenHit after Deflection, boss_taken's taken / (hits x its share)), x the part of
    # the boss's damage that reaches Life (life_flows: after Energy Shield and Mind over Matter), each type's dips weighted
    # by the time they take to refill (their Life a second): whole steps are averaged per hit size, not over the mean hit
    from builder.search import boss_hits

    taken = objective.boss_taken(stats)[0]
    weights = boss_hits.taken_weights(stats)  # (MECHD33: boss_taken's own weights, so each TakenHit comes back)
    total = sum(taken.values())
    to_life = hit_life / total if total > 0 else 0.0
    sizes = {t: min(v / (hits * weights[t]) * to_life, pool) for t, v in taken.items() if v > 0 and weights.get(t)}
    per_hit = hit_life / hits
    share = 100 * min(per_hit, pool) / pool
    bonus = sum(taken[t] * sum(n * warden_chunks(100 * size / pool, every) for n, every in found if every > 0)
                for t, size in sizes.items()) / total if total > 0 else 0.0
    if bonus <= 0:
        return [], [{"label": label, "value": "0", "entry": WILDWOOD_ENTRY, "confidence": "MEDIUM",
                     "basis": (f"each landed hit takes {per_hit:,.0f} Life, {share:.1f}% of your {pool:,.0f} "
                               f"Unreserved Life: under one whole step; PoB applies none of the line")}]
    return [models.line("1% increased Life Recovery rate", bonus)], [{
        "label": label, "value": f"{bonus:.1f}% increased Life Recovery rate while below Full Life",
        "entry": WILDWOOD_ENTRY, "confidence": "MEDIUM",
        "basis": (f"each landed boss hit takes {per_hit:,.0f} Life on average ({hit_life:,.1f} Life/s over {hits:.3f} "
                  f"landed hits/s; by type: " + ", ".join(f"{t} {v:,.0f}" for t, v in sizes.items())
                  + f"), {share:.1f}% of your {pool:,.0f} Unreserved Life on average, refilled back to full: the "
                  f"missing share runs evenly from each hit's down to 0 while below full, counted in whole steps per hit "
                  f"type (weighted by the time each type's dips take to refill); it counts only "
                  f"below Full Life (below {below:.0%} of the fight: {full_how}), when recovery does anything (MEDIUM). "
                  f"Rows: the whole-fight average {bonus * below:.1f}% (lower); hits stacking before a refill not "
                  f"followed (lower). PoB parses the line only in part and applies none of it"),
        "play": "Its recovery grows as you lose Life: it counts while you're below Full Life"}]


# Devour's Life (MECHC93; the coverage slice's open row wyvern_devour_life_restoration, an UNDERCOUNT of Life recovery:
# PoB reads it nowhere (checked: SkillStatMap / Modules, no "wyvern_devour"), nor did recovery.py). The game (PoB act_str.lua
# WyvernDevourPlayer = ActiveSkills: "devour a Corpse or Cullable enemy, and additional nearby Corpses. For each enemy or
# corpse devoured, you regenerate life and gain a Power Charge"; wyvern_devour.csd "Regenerates {0} life per enemy or
# Corpse consumed over 1 second": 10 at level 1, 337 at 20, 391 at 22). Read: one target a use (a corpse, or a Hollow Focus
# bell, assumptions' BELL_EATERS; its extra nearby Corpses only where corpses lie together: not counted, the lower
# reading, said), at Devour's own uses a second (the main skill at its share of the fight; a side group at its use rate,
# conditions.skill_use_rate), which corpse_model already holds to its targets (0 with none: needs_a_target_note). The Life
# comes over 1 s: as a rate, the value x uses a second. Caveats checked (by meaning: every Stats id holding devour,
# game 26650308: wyvern_devour_life_restoration and wyvern_devour_flask_charm_charge_gain_chance_% (its quality, a
# charge chance) on WyvernDevourPlayer only; poe2db not checked).
DEVOUR, DEVOUR_LIFE_STAT = "Devour", "wyvern_devour_life_restoration"


def devour_life(value: float, uses: float, uses_how: str) -> tuple[float, str]:
    """(Life a second, how) from Devour's regeneration per target (see above)."""
    value, uses = max(_num(value), 0.0), max(_num(uses), 0.0)
    if value <= 0 or uses <= 0:
        return 0.0, ""
    return value * uses, (f"Devour regenerates {value:,.0f} Life a target over 1 s x {uses:.3f} targets/s ({uses_how}; "
                          "one a use: its extra nearby Corpses not counted)")


# Extra income from other lanes' models (MECHC94; the manager's held note of 5 Dec 14:18, from MECHD15: recovery templates
# with no reader (Mana Drain, Feast of Flesh, Righteous Descent's fragments, Navira, Mother's Ward, Essence Harvest's Mana
# on minion death, Healing Runes) had nowhere to plug in). ONE input to the sustain and pool checks: build.extra_income, a
# list of ExtraIncome (or dicts with the same keys), EMPTY by default (no number moves until a model fills it). Each source
# is Life, Mana or EnergyShield a second WHILE it runs, times its own uptime (0-1), with a label for the note. Its amount
# goes into the pool's {pool}ExtraIncome field (FIELDS above), so the note, Income.pool, the search's sustain and recovery
# floors (objective.ADDED_RECOVERY reads every FIELDS entry) and the restricting lines (restrict) all see it.
# kind: "" (plain recovery), "regeneration" (kept under Indigon's "Mana Recovery other than Regeneration cannot Recover
# Mana") or "leech" (kept under Vaal Pact's "Cannot Recover Life other than from Leech"); anything else counts as plain.
# A model that fills it sets build.extra_income BEFORE Assumptions.life_mana_income runs (it rebuilds recovery_sources each
# settle); a negative amount or uptime counts 0 (losses keep their own NEGATIVE_FIELDS).
EXTRA_POOLS = ("Life", "Mana", "EnergyShield")
EXTRA_KEPT = {"Mana": "regeneration", "Life": "leech"}


@dataclass
class ExtraIncome:
    pool: str  # "Life", "Mana" or "EnergyShield"
    per_second: float  # while the source runs
    uptime: float = 1.0  # its share of the fight (0-1)
    label: str = ""  # what the note says it is (the model, its rate's source)
    kind: str = ""  # "", "regeneration" or "leech" (see above)
    main: float = 0.0  # the share the main skill's own hits make (Income.add's `main`)


def extra_income(income: Income, sources) -> list[str]:
    """Add build.extra_income's sources (see above) to `income`; returns the sources it skipped and why."""
    skipped = []
    for source in sources or ():
        get = source.get if isinstance(source, dict) else (lambda k, d=None, s=source: getattr(s, k, d))
        pool, label = str(get("pool", "") or ""), str(get("label", "") or "an extra source")
        if pool not in EXTRA_POOLS:
            skipped.append(f"{label}: pool {pool!r} is not one of {', '.join(EXTRA_POOLS)}")
            continue
        rate, uptime = max(_num(get("per_second", 0.0)), 0.0), min(max(_num(get("uptime", 1.0)), 0.0), 1.0)
        amount = rate * uptime
        if amount <= 0:
            continue
        income.add(f"{pool}ExtraIncome", amount, f"{label} ({rate:,.1f}/s x {uptime:.0%} uptime)",
                   main=_num(get("main", 0.0)))
        if EXTRA_KEPT.get(pool) == str(get("kind", "") or "").lower():
            income.extra_kept[pool] = income.extra_kept.get(pool, 0.0) + amount
    return skipped


# The player's Stun Bar through the fight (MECHC94; MECH135's routed item via the manager 5 Dec 13:39: models.STUN_BAR_STAT
# was never set, so Retaliate I / II's "up to 40% more Attack Damage, scaling up as your Stun Bar increases" read 0).
# KeywordPopups HeavyStunPlayer (above, MECHC30): a player's bar fills ONLY while taking the actions that mention it
# (raising a Shield, Parrying, Resonating Shield's channel, Refutation's buff, Runic Reprieve, Hazardous Holdout); after
# one it waits 2 s, then empties 50% of the bar a second; a full bar Heavy Stuns you and starts over. So the bar's
# average fill comes from the build's own actions, each at its own rate (no flat rate; caveats checked below):
# - Parry: one parried boss hit every PARRY_EVERY s (models.PARRY_EVERY, the user's cadence of telegraphed hits) less
#   the parries that Heavy Stun you (parry_heavy_stun); that hit adds b of the bar (heavy_buildups at Parry's x0.6
#   threshold and the build's lines, by the boss's hit types; Evasion's equal chance to avoid the buildup), held 2 s,
#   then gone after 2b s more: 2b + b^2 bar-seconds a parry (b < 1; a hit that fills the bar Heavy Stuns and counts 0).
#   5 s apart, a parry's bar is always gone before the next (b < 1 empties within 4 s), so the shares simply add.
# - Refutation (cast on its cooldown when the build has Runic Ward): its buff blocks every Blockable boss hit for 4 s
#   (refutation_heavy_stun's rate and threshold), the bar climbing to B (or to full at the stun, which ends the buff),
#   then held 2 s and emptied: B x 4 / 2 + 2B + B^2 bar-seconds a cycle of cooldown + 4 s.
# The supported attack's uses are taken as spread evenly over the fight, so it sees the time-average (MEDIUM-LOW: a
# player who attacks most right after a parry sees more; the attack's hits aren't timed here). A player who takes
# Retaliate plays to feed it (CLAUDE.md's play-strategy rule), so the headline parries / casts Refutation as above; the
# row "without parrying or Refutation" is 0. Caveats checked (by meaning: KeywordPopups HeavyStunPlayer; Stats ids holding
# poise / heavy_stun with player, decay, action; GrantedEffectStatSets' active_skill_does_not_decay_heavy_stun_during_action
# (ShieldBlockPlayer, ResonatingShieldPlayer, ParryPlayer, HazardousHoldoutPlayer, RunicReprievePlayer), game 26650308):
# NOT counted, each a labelled GAP (an undercount): Raise Shield held or tapped on purpose (Bastion of Light's taps are
# MECHC34's raised_plan, not read here), Resonating Shield as the main channel (the supported attack isn't used while
# channelling), Runic Reprieve and Hazardous Holdout channels, and the faster-decay lines (they lower it: Defender's
# Resolve, the Amanamu suffix, Resolute Reprisal; their carriers would read lower: an OVERCOUNT for those, rare).
# (MECHD22; the re-check of COVP2's no-effect-covp2-heavy-stun-empties-per-tribute, whose "the decay constants have no
# reader" no longer held: _bar_seconds reads them) "Your Heavy Stun buildup empties N% faster" (passives, Defender's
# Resolve; PoB leaves it as text, ModCache 9969-9971) speeds the emptying (50% a second x (1 + N%); the 2 s hold read
# unchanged, LOW), so the bar holds less: Retaliate's fill falls (an OVERCOUNT before, for its carriers). "... if you've
# successfully Parried Recently": on when the bar is filled by parrying (a parry every PARRY_EVERY s keeps it Recent
# through each bar's 4 s; MEDIUM-LOW), off with Refutation alone. "... per M Tribute" (Dreadful Fortitude, one of the 30 Undying Hate
# can give): x the whole tens of the build's Tribute (MISSING13, U251; before 0, an OVERCOUNT of the bar where a known outcome holds it).
DECAY_FASTER = re.compile(r"^Your Heavy Stun buildup empties (\d+(?:\.\d+)?)% faster$", re.I)
DECAY_FASTER_PARRIED = re.compile(
    r"^Your Heavy Stun buildup empties (\d+(?:\.\d+)?)% faster if you've successfully Parried Recently$", re.I)


DECAY_FASTER_TRIBUTE = re.compile(r"^Your Heavy Stun buildup empties (\d+(?:\.\d+)?)% faster per (\d+) Tribute$", re.I)


def decay_faster(texts: list[str], parried: bool, tribute: float = 0.0) -> float:
    """The build's "Heavy Stun buildup empties N% faster" percent (DECAY_FASTER's note); `parried`: the bar is filled
    by parrying, so the Parried-Recently form is on."""
    total = sum(float(m.group(1)) for t in texts if (m := DECAY_FASTER.match(t.strip())))
    total += sum(float(m.group(1)) * (max(_num(tribute), 0.0) // max(float(m.group(2)), 1.0))
                 for t in texts if (m := DECAY_FASTER_TRIBUTE.match(t.strip())))
    if parried:
        total += sum(float(m.group(1)) for t in texts if (m := DECAY_FASTER_PARRIED.match(t.strip())))
    return total


def _bar_seconds(buildups: list[tuple[float, float]], avoid: float, faster: float = 0.0) -> float:
    """Expected bar-seconds one blocked or parried hit leaves (held 2 s, then 50% a second x (1 + `faster`%)), below a
    full bar."""
    held, rate = HEAVY_DECAY_DELAY, HEAVY_DECAY_PER_SECOND * (1 + max(faster, 0.0) / 100)
    return sum(w * (1 - avoid) * (b * held + b * b / (2 * rate)) for w, b in buildups if b < 1)


def stun_bar_fill(stats: dict, *, parries: float = 0.0, parry_scale: float = PARRY_STUN_THRESHOLD,
                  refutation_period: float = 0.0, refutation_scale: float = 0.0,
                  refutation_buff: float = REFUTATION_BUFF_SECONDS, texts: list[str] | None = None
                  ) -> tuple[float, str]:
    """(the bar's average fill 0-1, how) from `parries` a second and Refutation cast every `refutation_period` s (see
    above); stats as heavy_buildups / refutation_heavy_stun read them; `texts` the build's lines (DECAY_FASTER)."""
    from builder.search import boss_hits

    fill, parts = 0.0, []
    evade, _ = boss_hits.evade_block(stats)
    faster = decay_faster(texts or [], parries > 0, _num(stats.get("Tribute")))
    if faster > 0:
        parts.append(f"your Heavy Stun buildup empties {faster:g}% faster (the build's lines; the 2 s hold unchanged, LOW)")
    if parries > 0:
        buildups, how = hit_mix(stats, parry_scale)
        each = _bar_seconds(buildups, evade, faster)
        if each > 0:
            fill += parries * each
            parts.append(f"Parry: {parries:.3f} parries/s, each leaving {each:.2f} bar-seconds ({how}; held 2 s, then 50% "
                         "a second" + (f"; {evade:.0%} Evasion's chance to avoid the buildup" if evade > 0 else "") + ")")
    if refutation_period > 0 and refutation_scale > 0:
        at, how = refutation_heavy_stun(stats, refutation_scale, refutation_buff)
        buildups, _ = hit_mix(stats, refutation_scale)
        unavoidable, evadable = boss_hits.shares(stats)
        every = _num(stats.get("enemySkillTime")) or 0.7
        blocked = max(1 - unavoidable - evadable, 0.0) * (1 - evade) / every
        mean = sum(w * b for w, b in buildups)
        if at > 0:  # climbs to full and Heavy Stuns you: the buff ends, the bar starts over
            area = at / 2
        else:
            top = min(mean * blocked * refutation_buff, 1.0)
            area = (top * refutation_buff / 2 + top * HEAVY_DECAY_DELAY
                    + top * top / (2 * HEAVY_DECAY_PER_SECOND * (1 + faster / 100)))
        if area > 0:
            fill += area / refutation_period
            parts.append(f"Refutation every {refutation_period:.1f} s: {area:.2f} bar-seconds a cast ({how})")
    fill = min(fill, 1.0)
    return fill, ("; ".join(parts) or "no action that fills your Stun Bar (Parry, Refutation)") + (
        f": your Stun Bar averages {fill:.0%} through the fight (the supported attack's uses spread evenly, MEDIUM-LOW; "
        "not counted: Raise Shield held on purpose, Resonating Shield / Runic Reprieve / Hazardous Holdout channels; row "
        "without them: 0)" if fill > 0 else "")


# (MECHC98; AUDIT60 A60-74, an OVERCOUNT: before, Parry's parries and Refutation's casts filled the bar whenever the
# skill was in the build, though models.parry_plan (where parrying is CHOSEN and its time charged: the Parried box,
# Swift Interruption's Recently, Frenzied Riposte) may not use it) only the plan's CHOSEN option fills the bar
# (plan.how "Parry the boss ..." / "Refutation cast ..."); the unchosen fill is a row. The plan weighs the Parried
# box's 50% more, not Retaliate's gain (an undercount where that would tip it, said).
PARRY_CHOSEN, REFUTATION_CHOSEN = "Parry the boss", "Refutation cast"


def parry_chosen(plan) -> tuple[bool, bool]:
    """(Parry chosen, Refutation chosen) by a models.ParryPlan; (True, True) with no plan (an old caller)."""
    if plan is None:
        return True, True
    how = str(getattr(plan, "how", "") or "")
    return how.startswith(PARRY_CHOSEN), how.startswith(REFUTATION_CHOSEN)


def stun_bar_of(build, found, main=None, plan=None) -> tuple[float, str]:
    """(the player's Stun Bar's average fill, how) for models.STUN_BAR_STAT, from the build's Parry / Refutation;
    `plan` the build's models.ParryPlan: only its chosen option counts (A60-74's note above), the other a row."""
    fill, how = _stun_bar_of(build, found, main, *parry_chosen(plan))
    if plan is None or fill > 0 and all(parry_chosen(plan)):
        return fill, how
    unchosen, _ = _stun_bar_of(build, found, main, True, True)
    if unchosen > fill + 1e-9:
        how += (f". Row: if you parried / cast Refutation anyway, {unchosen:.0%} (the parry plan doesn't use them: "
                f"{str(getattr(plan, 'how', '') or 'no plan')[:160]})")
    return fill, how


def _stun_bar_of(build, found, main=None, parry_on: bool = True, refute_on: bool = True) -> tuple[float, str]:
    from builder.search import models

    names = {s.name: s for s in found}
    if main is not None and main.name in ACTIVE_BLOCK_CHANNELS:
        return 0.0, f"the main skill {main.name} channels all fight, so the supported attack isn't used while the bar fills"
    parries, parry_scale, stats, texts = 0.0, PARRY_STUN_THRESHOLD, None, None
    if "Parry" in names and parry_on:
        stats, support, texts = _heavy_stun_reads(build, "Parry")
        parry_scale, _ = heavy_stun_scale(texts, support, parry=True)
        stunned, _ = parry_heavy_stun(stats, parry_scale)
        parries = (1 - min(max(stunned, 0.0), 1.0)) / models.PARRY_EVERY
    period, scale = 0.0, 0.0
    if (ref := names.get("Refutation")) is not None and _num(ref.cooldown) > 0 and refute_on:
        ward = max(_num(build.call("stats", fields=["Ward"]).get("Ward")), 0.0)
        if ward > 0:
            if stats is None:
                stats, _, texts = _heavy_stun_reads(build, "Refutation")
            from builder.search import missing7

            if missing7.cannot_block(texts or ()):  # (MISSING7 2: its buff Blocks nothing, so it fills no bar)
                return 0.0, f"Refutation fills no Stun Bar: {missing7.CANNOT_BLOCK_HOW}"
            period = _num(ref.cooldown) / (ref.cooldown_recovery or 1.0) + REFUTATION_BUFF_SECONDS
            scale = REFUTATION_THRESHOLD * (1 + REFUTATION_PER_10_WARD * ward / 10)
    if stats is None:
        return 0.0, ("no action that fills your Stun Bar (Parry, Refutation)" if parry_on and refute_on else
                     "the parry plan uses neither Parry nor Refutation, so nothing fills your Stun Bar")
    return stun_bar_fill(stats, parries=parries, parry_scale=parry_scale, refutation_period=period,
                         refutation_scale=scale, texts=texts)  # (MECHD22: DECAY_FASTER)


# Healing Runes (MECHC94; the coverage ranking's three open support stats, MECHC81's named Ward GAP: an OVERCOUNT of Ward
# where carried). SupportHealingRunesPlayer (PoB other.lua; game 26650308 gem_stat_descriptions): "Supports Persistent Buff
# Skills, causing you to lose Runic Ward and heal nearby allies based on the Ward lost. Healing done is split between
# allies who are not on full Life"; "Lose up to {10}% of your maximum Runic Ward every {5} seconds to heal nearby allies
# for a total of {200}% of the amount of Ward lost" (support_healing_runes_maximum_ward_spent_per_pulse_% 10,
# _healing_pulse_interval_ms 5000, _healing_per_ward_spent_% 200; constant at every level). PoB maps none of them
# (checked: SkillStatMap / Modules, no "healing_runes"). Read: each supported Persistent Buff pulses on its own (two
# carriers, two pulses: MEDIUM), losing min(10% of the maximum, what is there): over the fight the Ward a second it takes is
# min(10% x maximum / 5 s, the Ward income), taken off the Ward income every Ward reader uses (Assumptions._ward_income)
# and floored at 0. Headline: it loses Ward at every pulse (the defence-cautious reading); row: only when an ally is below
# full Life (UNVERIFIED: the text splits the healing between hurt allies and doesn't say what happens with none: a
# RESEARCH question). Its heal on allies (200% of the Ward lost a second, split between hurt minions) is returned for the
# minion heal readers (MECH-B's models.minion_heal_rates; not fed yet: routed, an UNDERCOUNT of minion Life there).
# Caveats checked (by meaning: Stats ids holding healing_runes, game 26650308: the three above only; carriers: the
# support's own stat set only; poe2db not checked).
HEALING_RUNES, HEALING_RUNES_ENTRY = "Healing Runes", "model-mechc94-healing-runes-ward"
HEALING_RUNES_STATS = ("support_healing_runes_maximum_ward_spent_per_pulse_%", "support_healing_runes_healing_pulse_interval_ms",
                       "support_healing_runes_healing_per_ward_spent_%")


def healing_runes(pulses: list[dict], pool: float, income: float) -> tuple[float, float, str]:
    """(Ward a second lost, ally healing a second, how) from each supported buff's support stats (`pulses`), the maximum
    Runic Ward `pool` and the Ward income a second before it (see above)."""
    pool, income = max(_num(pool), 0.0), max(_num(income), 0.0)
    asked, heal_pct = 0.0, 0.0
    for stats in pulses:
        pct, every = _num(stats.get(HEALING_RUNES_STATS[0])), _num(stats.get(HEALING_RUNES_STATS[1])) / 1000
        if pct > 0 and every > 0:
            asked += pct / 100 * pool / every
            heal_pct = max(heal_pct, _num(stats.get(HEALING_RUNES_STATS[2])))
    if asked <= 0:
        return 0.0, 0.0, ""
    lost = min(asked, income) if income > 0 else 0.0
    # (with no income the pool is lost once and stays empty: no Ward a second over the fight)
    heal = lost * heal_pct / 100
    return lost, heal, (f"Healing Runes takes {lost:,.1f} Runic Ward a second ({len(pulses)} pulse(s) of up to "
                        f"{asked:,.1f}/s: 10% of your {pool:,.0f} maximum every 5 s, held to the {income:,.1f}/s the "
                        f"build regains) to heal allies {heal:,.1f} Life a second (split between hurt minions; not fed to "
                        "their Life yet). Rows: it loses Ward only while an ally is below full Life (UNVERIFIED): 0 lost "
                        "without minions")


# Rip (MECHC94; the coverage ranking's three open Rip stats, MECHD15's route; an UNDERCOUNT of Life recovery on the boss
# presets with adds). SupportRipPlayer (PoB sup_str.lua; gem_stat_descriptions, game 26650308): "Supports Melee Attack
# Skills you use or Trigger yourself. Killing Blows with Supported Skills on Bleeding enemies create a Blood Remnant";
# create_life_remnant_on_melee_kill_bleeding_enemy_% 100, base_remnant_duration_ms 8000, "Remnants created this way
# increase Life regeneration rate by {10}% for {5} seconds when collected, up to a maximum of 100%"
# (rip_support_life_regeneration_rate_+% 10, rip_support_buff_base_duration 5000), "created within a {1.5} metre radius
# of the slain Enemy" (rip_support_life_remnant_creation_radius 15: assumptions.TARGET_SPREAD's reading of where kill
# Remnants appear, so collected as the other kill Remnants are). PoB maps none of them (checked: no statMap in sup_str.lua's
# entry, none of the ids in SkillStatMap / Modules). Read: the Remnants a second = the enemies the build kills a second
# (build.kills: the boss preset's adds; 0 on a lone boss: no source, 0) x the supported skill's Bleed chance a hit (PoB's
# BleedChancePerHit, held to 1: a kill counts when the add Bleeds, LOW: every add taken as killed by the supported skill,
# as Runic Extraction's) x the support's chance; each buff runs 5 s, so the average increase = min(100%, 10% x Remnants a
# second x 5 s) (each buff its own timer: MEDIUM-LOW; collected: MEDIUM-LOW, the kill Remnants' reading). It goes to PoB as
# "N% increased Life Regeneration rate" (LifeRegen INC). Caveats checked (by meaning: Stats ids holding rip_support /
# blood remnant / life_remnant_on ... kill, game 26650308: the five above on SupportRipPlayer only; poe2db not checked).
RIP, RIP_ENTRY = "Rip", "model-mechc94-rip-regeneration"
RIP_STATS = ("create_life_remnant_on_melee_kill_bleeding_enemy_%", "rip_support_life_regeneration_rate_+%",
             "rip_support_buff_base_duration")
RIP_CAP = 100.0


def rip_regen(kills: float, kills_how: str, bleed: float, stats: dict) -> tuple[float, str]:
    """(average % increased Life Regeneration rate, how) from Rip (see above)."""
    chance = min(max(_num(stats.get(RIP_STATS[0])) or 100.0, 0.0), 100.0) / 100
    each, seconds = _num(stats.get(RIP_STATS[1])) or 10.0, (_num(stats.get(RIP_STATS[2])) or 5000.0) / 1000
    bleed, kills = min(max(_num(bleed), 0.0), 1.0), max(_num(kills), 0.0)
    if kills <= 0:
        return 0.0, f"Rip: no enemy killed ({kills_how or 'a lone boss'}): no Blood Remnant"
    if bleed <= 0:
        return 0.0, "Rip: the supported skill doesn't Bleed, so its kills make no Blood Remnant"
    remnants = kills * bleed * chance
    inc = min(RIP_CAP, each * remnants * seconds)
    return inc, (f"Rip: {remnants:.3f} Blood Remnants a second ({kills:.3f} enemies killed/s, {kills_how}; {bleed:.0%} "
                 f"Bleed a hit; every add taken as killed by the supported skill, LOW; each collected, MEDIUM-LOW), each "
                 f"{each:g}% increased Life Regeneration rate for {seconds:g} s: {inc:.0f}% on average (at most 100%)")


# Fluke / Ixchel's Torment's cost recovery (MECHC94; the coverage ranking's two open support_randomise_*_recover_%_cost_on_use
# stats, MECHD15's question "do meta-triggered skills have a cost to recover?"). SupportFlukePlayer / ...PlayerTwo (PoB
# sup_int.lua; gem_stat_descriptions, game 26650308): "Supports Skills which Trigger other Skills. Skills Triggered by
# Supported Skills ... recovering a random amount of their cost when Triggered"; "Skills Triggered by Supported Skills
# recover between {0}% and {20}% of cost on use". A skill a Meta gem triggers PAYS its own Mana cost (RESEARCH70 R70-12,
# MEDIUM-HIGH: assumptions.SIDE_MANA's note), so the recovery is real Mana income. Read as the middle of the range (the
# manager's ruling of 12 Nov for Fluke's damage roll, supports-translated.yaml: an even spread, LOW: the game rolls it):
# 10% of each triggered skill's Mana cost a trigger, at its triggers a second (the main skill at PoB's Speed x its share
# of the fight; a triggered side one at PoB's trigger rate, its Speed (COV76-V23); another at conditions.skill_use_rate's reading, 0 where that has no source: an UNDERCOUNT, said).
# Life / other costs of triggered skills: not read (Mana only; said). Fed through build-side ExtraIncome into
# ManaExtraIncome (plain recovery: Indigon's line stops it). PoB maps neither stat (checked: SkillStatMap / Modules, no
# "support_randomise"). Caveats checked (by meaning: Stats ids holding recover with cost / cost_on_use, game 26650308: the
# two Fluke stats on SupportFlukePlayer / ...PlayerTwo; the item / passive "N% chance to recover ... cost" lines are
# other stats PoB parses; poe2db not checked).
FLUKES = ("Fluke", "Ixchel's Torment")
FLUKE_RECOVER = ("support_randomise_lower_recover_%_cost_on_use", "support_randomise_higher_recover_%_cost_on_use")
FLUKE_RECOVER_RANGE = (0.0, 20.0)  # (both gems' constants, PoB sup_int.lua; the stats when the bridge gives none)


def fluke_refund(triggered: list[tuple[str, float, float, str]], low: float = FLUKE_RECOVER_RANGE[0],
                 high: float = FLUKE_RECOVER_RANGE[1], main: str | None = None) -> list[ExtraIncome]:
    """ExtraIncome rows (Mana) from (name, Mana cost a trigger, triggers a second, how) of each skill a Fluke-supported
    meta triggers (see above)."""
    share = max((low + high) / 2, 0.0) / 100
    # (R10 MODEL18; the manager 03:41 (c)) the main skill's own row moves with its pace: tagged (ExtraIncome.main, so
    # MAIN_HIT_TAGS: the cost cap scales it with the pace, survival keeps its paid share, objective.MAIN_HIT_INCOME)
    return [ExtraIncome("Mana", cost * rate * share, 1.0, f"Fluke: {share:.0%} of {name}'s {cost:,.1f} Mana cost back a "
                        f"trigger (the middle of {low:g}-{high:g}%, LOW) x {rate:.3g}/s ({how})",
                        main=1.0 if main is not None and name == main else 0.0)
            for name, cost, rate, how in triggered if cost > 0 and rate > 0 and share > 0]


# Barkskin (MECHC95; the coverage audit's open gem-stat row 12.0, barkskin_armour_to_gain_as_%_of_energy_shield_lost_to_
# enemy_hits, 43-62% by level (+0.25% a quality point); an UNDERCOUNT of Armour for a build with Energy Shield and it):
# "While active, taking Hit damage from enemies to your Energy Shield causes you to gain Armour for a short duration.
# Armour gained from multiple Hits can stack. The total Armour gained from this Skill cannot exceed the Item Armour on your
# Equipped Armour Items" (its description; base_skill_effect_duration 6000). So the Armour held on average is N% x the
# Energy Shield the boss's landed hits take a second (es_hit_loss) x the duration (steady hits, MEDIUM-LOW, as Guatelitzi's
# Thesis above), capped at PoB's ArmourOnAllArmourItems (the equipped armour items' own Armour), into PoB as Armour BASE.
# The skill's duration increases aren't read (its base 6 s: the lower reading, said). PoB maps the stat nowhere (BarkskinPlayer's
# statSets carry no statMap). (checked: Stats ids holding barkskin, game 26650308: this one on BarkskinPlayer; poe2db not
# checked.) Read from the Energy Shield lost before this Armour (its own mitigation lowers the loss: a little high).
BARKSKIN = "Barkskin"
BARKSKIN_STAT = "barkskin_armour_to_gain_as_%_of_energy_shield_lost_to_enemy_hits"
BARKSKIN_DURATION_STAT = "base_skill_effect_duration"
BARKSKIN_FIELDS = ("ArmourOnAllArmourItems",)


def barkskin_armour(pct: float, seconds: float, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Barkskin (BARKSKIN's note): `pct` its stat, `seconds` its duration, `stats` as life_flows reads
    them with ArmourOnAllArmourItems."""
    from builder.search import models

    if pct <= 0:
        return [], []
    label = "Barkskin: Armour from Energy Shield lost to Hits*"
    lost = es_hit_loss(stats)
    cap = max(_num(stats.get("ArmourOnAllArmourItems")), 0.0)
    raw = pct / 100 * lost * seconds
    armour = min(raw, cap)
    if armour <= 0:
        why = ("no Energy Shield, or no boss hit reaches it" if lost <= 0 else
               "no Item Armour on your equipped armour items, the cap")
        return [], [{"label": label, "value": "0", "confidence": "MEDIUM", "basis": f"{why}: no Armour from it; PoB "
                     "applies none of the skill's stat"}]
    return [models.raw_mod("Armour", "BASE", armour)], [{
        "label": label, "value": f"+{armour:,.0f} Armour on average", "confidence": "MEDIUM-LOW",
        "basis": (f"{lost:,.1f} Energy Shield a second lost to the boss's landed hits x {pct:g}% x {seconds:g} s "
                  f"= {raw:,.0f}" + (f", capped at your armour items' {cap:,.0f} Item Armour" if raw > cap else
                                     f" (under the {cap:,.0f} Item Armour cap)")
                  + "; steady hits, from the loss before this Armour; PoB applies none of it"),
        "play": "Barkskin's Armour grows with the Energy Shield the boss's hits take"}]


# Charged Shots I (MECHC95; the coverage audit's open gem-stat row 8.0, support_charged_shots_recover_%_mana_cost_on_use;
# an UNDERCOUNT of Mana income for a Bow build with it): "Every third shot with Supported Skills restores a portion of its
# Mana cost" (its description); SupportChargedShotsPlayer's constants (PoB sup_dex.lua): support_charged_shots_applies_
# every_X_shots 3, support_charged_shots_recover_%_mana_cost_on_use 100. So the supported Bow Attack gets 100% of its Mana
# cost back every third use: cost x uses a second / 3 x 100%, as Mana income (ExtraIncome; the cost is useRates' manaCost,
# what a use pays). PoB maps neither stat (its statMap holds only the Lightning gain, div 3). Charged Shots II restores
# nothing (its description). (checked: Stats ids holding charged_shots, game 26650308: the three on Charged Shots I, the
# Lightning gain and its X-shots on II; poe2db not checked.)
CHARGED_SHOTS = "Charged Shots I"
CHARGED_SHOTS_EVERY, CHARGED_SHOTS_BACK = "support_charged_shots_applies_every_X_shots", "support_charged_shots_recover_%_mana_cost_on_use"
CHARGED_SHOTS_DEFAULTS = {CHARGED_SHOTS_EVERY: 3.0, CHARGED_SHOTS_BACK: 100.0}


def charged_shots_refund(supported: list[tuple[str, float, float, str]], every: float = 3.0,
                         back: float = 100.0, main: str | None = None) -> list[ExtraIncome]:
    """(Charged Shots I's note) ExtraIncome rows (Mana) from (name, Mana cost a use, uses a second, how) of each Bow
    Attack it supports: `back`% of the cost on every `every`-th use."""
    if every <= 0 or back <= 0:
        return []
    return [ExtraIncome("Mana", cost * rate / every * back / 100, 1.0,
                        f"Charged Shots I: {back:g}% of {name}'s {cost:,.1f} Mana cost back every {every:g}th shot x "
                        f"{rate:.3g} uses/s ({how})",
                        # (R10 MODEL19, A67-181: an OVERCOUNT where the cap binds) the main's own row moves with its
                        # pace: tagged as Fluke's (MAIN_HIT_TAGS: the cap scales it, survival keeps its paid share)
                        main=1.0 if main is not None and name == main else 0.0)
            for name, cost, rate, how in supported if cost > 0 and rate > 0]


# Guatelitzi's Thesis (MECHC94; the coverage ranking's open rune row 6.0, PoB ModRunes.lua: "Gain Armour equal to 35% of
# Life Lost from Hits in the past 8 seconds"; PoB ignores the line). The Life the boss's landed hits take a second
# (life_flows: after Energy Shield's refill and Mind over Matter) x the window = the Life lost in the past N s on average
# (steady hits, MEDIUM-LOW), x N% as Armour (PoB's Armour BASE, which its own mitigation then reads). Read from the Life
# lost before this Armour; its own mitigation lowers that loss, so a little high (said), and a lone big hit's spike isn't
# followed (the average). Caveats checked (by meaning: Stats ids holding armour with life_lost / life_loss, game 26650308:
# the rune's stat only; poe2db not checked). Defence only.
LIFE_LOST_ARMOUR = re.compile(r"^Gain Armour equal to (\d+(?:\.\d+)?)% of Life Lost from Hits in the past (\d+(?:\.\d+)?) "
                              r"seconds$", re.I)
LIFE_LOST_ARMOUR_ENTRY = "model-mechc94-armour-from-life-lost"


def life_lost_armour(texts: list[str], stats: dict, forbidden: set | frozenset = frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the "Gain Armour equal to N% of Life Lost from Hits in the past S seconds" lines (see above);
    `stats` as life_flows reads them."""
    from builder.search import models

    found = [(float(m.group(1)), float(m.group(2))) for t in texts if (m := LIFE_LOST_ARMOUR.match(t.strip()))]
    if not found or LIFE_LOST_ARMOUR_ENTRY in forbidden:
        return [], []
    label = "Armour from Life Lost to Hits Recently (Guatelitzi's Thesis)*"
    hit_life = max(life_flows(stats)[1], 0.0)
    armour = sum(pct / 100 * hit_life * seconds for pct, seconds in found)
    if armour <= 0:
        return [], [{"label": label, "value": "0", "entry": LIFE_LOST_ARMOUR_ENTRY, "confidence": "MEDIUM",
                     "basis": "no boss hit reaches your Life on average: no Armour from it; PoB applies none of the line"}]
    return [models.raw_mod("Armour", "BASE", armour)], [{
        "label": label, "value": f"+{armour:,.0f} Armour on average", "entry": LIFE_LOST_ARMOUR_ENTRY,
        "confidence": "MEDIUM-LOW",
        "basis": (f"{hit_life:,.1f} Life a second lost to the boss's landed hits x "
                  + " + ".join(f"{pct:g}% over {seconds:g} s" for pct, seconds in found)
                  + ", from the Life lost before this Armour (its own mitigation lowers the loss: a little high); the "
                  "average, not one big hit's spike. PoB applies none of the line"),
        "play": "Its Armour grows with the Life the boss's hits take from you"}]


# Sorcery Ward's barrier against the boss's elemental hits (MECHC96; the manager's ruling 1, 5 Dec; the coverage ranking's
# gem-stat row aegis_recharge_delay_ms, 12.0). The gem (game 26650308 stat descriptions sorcery_ward; poe2db Sorcery_Ward,
# checked 5 Dec): "Elemental Damage from Hits is taken from the Barrier before your Life, Mana or Energy Shield"; "Barrier
# can take Elemental Damage equal to 30% of your Armour and Evasion Rating, up to a maximum of 32,000" (1.0: 5,000,
# 1.0.0 line 632; MECHR60: PoB held no maximum at all, bridge.lua puts the 1.0 data's on its two modifiers) (PoB's
# ElementalAegisValue, output sharedElementalAegis; with Ceremonial Ablution it covers every type instead: AegisValue,
# output sharedAegis, poe2db 0.4.0 "Sorcery Ward also protects against Physical and Chaos Damage"); "Barrier recharges after
# {aegis_recharge_delay_ms} seconds" (8 s at level 1 down to 6.1 at 20 and 4.6 at 40); poe2db's description:
# "The barrier instantly recharges to its full value a short time after it stops taking damage or is fully depleted".
# PoB counts the barrier only in its max-hit pool (CalcDefence 3644), never against the sustained hits recovery reads: an
# OVERCOUNT of the elemental damage a Sorcery Ward build takes over a fight (its sustain share, Energy Shield recharge).
# The sustained model (a renewal over refills, Poisson hits, the boss preset's elemental hits at boss_taken's landed pace):
# a cycle starts full; each landed elemental hit (mean size x after mitigation) takes from the barrier; a gap of D seconds
# with no hit refills it (a cycle that absorbed j < K hits); the K-th hit (K = ceil(B / x)) depletes it and it refills D
# seconds later whatever lands meanwhile (the depleted barrier takes no damage, so nothing restarts its timer: the
# description's "or is fully depleted"). Absorbed share = E[absorbed a cycle] / E[cycle length] / (rate x size).
# Rows: 'refills on schedule' (evenly spaced hits, the same cycle without Poisson clumping) and 'never refills in the fight'
# (one barrier over the fight). Caveats checked (by meaning: Stats ids holding aegis, game 26650308: aegis_recharge_delay_ms,
# aegis_unique_shield_max_value_from_%_armour_evasion, the display stats; Mods: Ceremonial Ablution's
# (TriggeredElementalAegisSkillUnique__1_ is unreachable, ledger unreachable_unique_mods.json); PoB ModParser: none adds to
# the delay): the delay is read from the gem's level where the caller gives it, else level 20's 6.1 s (MEDIUM: higher
# levels refill sooner, lower later); the barrier's quality and Armour / Evasion come in through PoB's value. A hit bigger
# than the whole barrier loses only the barrier (the rest goes on to Life / ES), as the description says.
AEGIS_FIELDS = ("sharedElementalAegis", "sharedAegis")
AEGIS_ELEMENTS = ("Fire", "Cold", "Lightning")
AEGIS_ALL = ("Physical", "Fire", "Cold", "Lightning", "Chaos")
AEGIS_DELAY_LEVEL_20 = 6.1
AEGIS_ENTRY = "model-mechc96-sorcery-ward"


def aegis_delay(level: int | float | None = None) -> float:
    """Sorcery Ward's "Barrier recharges after N seconds" at gem `level` (PoB's level table, poe2db's: 8000 ms at 1, 100 ms
    less a level to 5100 at 30, then 50 ms a level to 4600 at 40); level 20's 6.1 s with no level."""
    if not level:
        return AEGIS_DELAY_LEVEL_20
    level = min(max(int(level), 1), 40)
    return 8.0 - 0.1 * (min(level, 30) - 1) - 0.05 * max(level - 30, 0)


def aegis_absorbed_share(barrier: float, delay: float, rate: float, size: float, schedule: str = "random",
                         fight: float = 60.0) -> float:
    """The share of the covered hits' damage a barrier of `barrier` absorbs, refilled `delay` s after its last hit or its
    depletion, against hits of mean `size` landing `rate` a second. `schedule`: 'random' (Poisson, the headline),
    'even' (evenly spaced hits: 'refills on schedule'), 'never' (one barrier over a `fight` of s seconds)."""
    if barrier <= 0 or rate <= 0 or size <= 0:
        return 0.0
    incoming = rate * size
    if schedule == "never":
        return min(barrier / (incoming * max(fight, 1e-9)), 1.0)
    k = max(math.ceil(barrier / size - 1e-9), 1)  # the hit that depletes it
    if schedule == "even":
        gap = 1 / rate
        if gap >= delay:  # it refills before every hit
            return min(barrier, size) / size
        # k hits drain it (k-1 gaps), then the refill lands `delay` after the depleting hit; the next hit at the next slot
        cycle = (k - 1) * gap + math.ceil(delay / gap) * gap
        return min(barrier / (cycle * incoming), 1.0)
    q = 1 - math.exp(-rate * delay)  # a gap shorter than the delay: no refill between two hits
    short_gap = (1 / rate - delay * math.exp(-rate * delay) / q) if q > 1e-12 else 0.0  # E[gap | gap < delay]
    absorbed = time = 0.0
    for j in range(1, k):  # refilled by a long gap after j hits (j < k): probability q^(j-1)(1-q)
        p = q ** (j - 1) * (1 - q)
        absorbed += p * j * size
        time += p * (1 / rate + (j - 1) * short_gap + delay)
    p = q ** (k - 1)  # depleted by the k-th hit
    absorbed += p * barrier
    time += p * (1 / rate + (k - 1) * short_gap + delay)
    return min(absorbed / time / incoming, 1.0) if time > 0 else 0.0


def aegis_taken(stats: dict, taken: dict[str, float], hits: float, level: int | float | None = None,
                schedule: str = "random") -> dict[str, float]:
    """objective.boss_taken's `taken` (per type, per second) after Sorcery Ward's barrier (see above): the covered types'
    damage less the share the barrier absorbs; `hits` is boss_taken's landed hits a second. Unchanged without a barrier
    (PoB's sharedElementalAegis / sharedAegis 0 or missing). The covered hits are the types' shares of `hits` (each type's
    `taken` is its full hit size x its share x `hits`)."""
    shared = _num(stats.get("sharedAegis"))
    barrier, kinds = (shared, AEGIS_ALL) if shared > 0 else (_num(stats.get("sharedElementalAegis")), AEGIS_ELEMENTS)
    covered = sum(max(taken.get(t, 0.0), 0.0) for t in kinds)
    if barrier <= 0 or hits <= 0 or covered <= 0:
        return taken
    from builder.search import boss_hits

    # (MECHD33 turn 4) the hits carrying a covered part after "taken as" (a Physical hit taken partly as Fire meets the
    # Elemental barrier too: boss_hits.kinds_share); with no shift the covered types' shares, as before
    share_of_hits = boss_hits.kinds_share(stats, kinds)
    if share_of_hits <= 0:
        return taken
    rate = hits * share_of_hits
    keep = 1 - aegis_absorbed_share(barrier, aegis_delay(level), rate, covered / rate, schedule)
    return {t: (v * keep if t in kinds else v) for t, v in taken.items()}


# Meditate (MECHC96; the manager's ruling 3, 5 Dec; the coverage ranking's gem-stat row
# meditate_energy_shield_recharge_rate_+%_final, 12.0). The skill (Invoker's "Grants Skill: Meditate"; PoB other.lua
# MeditatePlayer): "Channel to Recharge Energy Shield and allow that Recharge to Overflow. Channelling ends when you take
# damage or your Energy Shield is fully Overflowed"; KeywordPopups Overflow (game 26650308): "Recovery which Overflows its
# maximum can be recovered up to 1.5 times that maximum"; its stat meditate_energy_shield_recharge_rate_+%_final is 24% more
# Recharge at level 1 .. 100% at 20 (+0.5% a quality); cooldown 7 s at 1 .. 5.1 at 20. PoB maps the stat nowhere and
# models no Overflow. The ruling: channelled BEFORE the pull it costs no fight time, so the fight starts with Energy Shield
# at 1.5x its maximum; while above the maximum you are on Full Energy Shield, and only the boss's landed hits on Energy
# Shield and your own steady loss take it down (recovery adds nothing above the maximum), so "while on Full Energy Shield"
# lines (Mysticism, the full_es_share readers) hold for the first 0.5 x ES / loss seconds before the steady share takes
# over. Rows: 'not channelled before the fight' (the steady share) and 'channelled mid-fight' (its channel seconds at
# Recharge x (1 + the stat), the odds no landed hit breaks it, and the attack time it costs a cooldown). Caveats checked
# (by meaning: Stats ids holding meditate (the one stat above) and overflow (KeywordPopups Overflow; Stats ids with
# "overflow": energy shield / life / mana recovery overflow lines on other sources, read where those models are); Mods:
# no item grants Meditate (checked: game 26650308 Mods.json holds no Meditate; GrantedEffects MeditatePlayer; PoB's
# ModCache 8122 "Grants Skill: Meditate" is the tree node's (TreeData 0_5 skill 12876); Uniques: none; poe2db not checked)): the build's own losses and the boss preset's hits set the hold (no flat rate); the
# overflow ABOVE 100% isn't read by the current-Energy-Shield box (named in conditions' CURRENT_ES note).
MEDITATE_LINE = re.compile(r"^Grants Skill: Meditate$", re.I)
OVERFLOW_MAX = 1.5  # (KeywordPopups Overflow)
# (MECHC97; RESEARCH94, research/meditate-granted-level-r94.md, MEDIUM-HIGH) the tree grants it at the CHARACTER's level as
# every tree-granted skill (R40-7: the highest gem level whose requirement the character meets, models.apparition_level:
# 20 at 90+, 19 at 84-89); PoB's ModCache 8122 ExtraSkill level=1 is a parser default (an UNDERCOUNT of the mid-fight row).
# Values (0.3.0 "24-100% more ES Recharge Rate at Gem levels 1-20", cooldown "7-5.1 seconds"; R94: +4% and -0.1 s a level
# to 30, then -0.05 s a level; level 40: 180%, 3.6 s, so +4% a level all the way). "+N to Level of
# all Skills" reaching it: R32-4 MEDIUM, not added (the lower reading). Row: level 1 (PoB's).
MEDITATE_MORE, MEDITATE_COOLDOWN = 24.0, 7.0  # (level 1)


def meditate_level_values(level: int) -> tuple[float, float]:
    """(meditate_energy_shield_recharge_rate_+%_final, cooldown s) at gem `level` (1..40; see above)."""
    level = min(max(int(level or 1), 1), 40)
    more = MEDITATE_MORE + 4.0 * (level - 1)
    cooldown = MEDITATE_COOLDOWN - 0.1 * (min(level, 30) - 1) - 0.05 * max(level - 30, 0)
    return more, round(cooldown, 3)
MEDITATE_ENTRY = "model-mechc96-meditate"


def meditate_full_es(stats: dict, share: float, how: str, fight: float, mode: str = "pre",
                     level: int = 1) -> tuple[float, str]:
    """(share of the fight on Full Energy Shield, how) with Meditate (see above), from full_es_share's (`share`, `how`) on
    the same `stats` over a `fight` of s seconds. `mode`: 'pre' (channelled before the pull: the headline), 'none'
    (not channelled: unchanged). `level` (MECHC97): the granted gem level (models.apparition_level of the character's)."""
    es = _num(stats.get("EnergyShield"))
    if mode == "none" or es <= 0 or fight <= 0 or _num(stats.get(EVERLASTING_FIELD)) > 0:
        return share, how
    dips, back, recharged, steady = _es_flows(stats)
    loss = dips + steady
    extra = (OVERFLOW_MAX - 1) * es
    held = extra / loss if loss > 0 else math.inf
    new = 1.0 if held >= fight else (held + (fight - held) * share) / fight
    rate, hits = _num(stats.get("EnergyShieldRecharge")), 0.0
    try:
        from builder.search import objective

        hits = objective.boss_taken(stats)[1]
    except Exception:  # (a stats dict without the boss fields: no mid-fight odds)
        hits = 0.0
    more, cooldown = meditate_level_values(level)
    channel = extra / (rate * (1 + more / 100)) if rate > 0 else math.inf
    if math.isfinite(channel):
        unbroken = math.exp(-hits * channel)
        cycle = max(cooldown, channel + min(held, fight))
        low = extra / (rate * (1 + MEDITATE_MORE / 100))
        mid = (f"channelled mid-fight: {channel:.1f} s of channel (no attacks) from full to 1.5x at Recharge "
               f"{rate:,.0f}/s x {1 + more / 100:g} (gem level {level} from the character's level, R94 / R40-7; "
               f"{cooldown:g} s cooldown), unbroken by a landed hit {unbroken:.0%} of tries, {channel / cycle:.0%} of "
               f"attack time a {cycle:.1f} s cycle (at PoB's level 1: {low:.1f} s of channel, {MEDITATE_COOLDOWN:g} s)")
    else:
        mid = "channelled mid-fight: no Energy Shield Recharge read, so it can't Overflow"
    hold = "all fight" if held >= fight else f"{held:.1f} s of the {fight:.0f} s fight"
    return new, (f"Meditate channelled before the pull (no fight time): Energy Shield starts at 1.5x ({extra:,.0f} over "
                 f"its {es:,.0f} maximum, KeywordPopups Overflow), held on Full Energy Shield {hold} against "
                 f"{loss:,.1f}/s of landed hits and own loss, then the steady {share:.0%}: {new:.0%} of the fight "
                 f"(MEDIUM). Rows: not channelled before the fight {share:.0%} ({how}); {mid}")


# The pre-fight Overflow input (MECHC97; COVU3's note via the manager, 5 Dec 16:48: "the Ward pool readers need a 'current
# can exceed maximum' input; a MORE on maximum Ward would OVERCOUNT the %-of-maximum spends"; one input Meditate's Energy
# Shield and Runic Ward's Ward both feed). KeywordPopups Overflow (game 26744644): "Recovery which Overflows its maximum
# can be recovered up to 1.5 times that maximum." The pool's MAXIMUM stays PoB's (every "% of maximum" spend / gain reads
# it unchanged); only the CURRENT pool at the pull starts above it: start_overflow gives that factor. Sources (checked, by
# meaning: Stats ids holding overflow / overcap (Stats.json 26744644: ward_can_overcap, life_leech_can_overcap_life,
# life_flask_recovery_can_overcap_life, mana_flask_recovery_can_overcap_mana, local_unique_flask_mana_flask_recovery_can_
# overcap_mana_during_flask_effect, keystone_kurgals_ambition's text, overcapping_energy_shield_recharge_from_meditate);
# their Mods: ward_can_overcap only on WaistgateVerisiumImplicitRunicWardCanOverflow1, a belt base's implicit; second
# source: the coverage audit's affix row "Runic Ward recovery can Overflow maximum Runic Ward", poe2db not checked):
# - Runic Ward: "Runic Ward recovery can Overflow maximum Runic Ward": Ward regenerates out of combat (KeywordPopups Ward:
#   5% a second), so the build walks into the fight at 1.5x (MEDIUM: regeneration is recovery; the pre-fight wait is a
#   play, no fight time). Animus Exchange's "Runic Ward recovered by this Skill can Overflow" is mid-fight only (the
#   skill's own Ward; not a start: MECHC93's model).
# - Energy Shield: Meditate channelled before the pull (MEDITATE_LINE; meditate_full_es reads the factor).
# - Life / Mana: their Overflow lines overflow only from Leech / flasks / Mana Regeneration DURING the fight (OVERFLOW_LINES'
#   play rows): no start factor (a pre-fight Mana Regeneration Overflow for Kurgal's Ambition would be one: UNVERIFIED,
#   left at 1: its readers are the play rows).
# Readers: models.ward_spend_added's start bank (the Warding Rune of Annihilation; before, the start pool wasn't counted
# at all, MECHC76's own note: an UNDERCOUNT), assumptions.ward_low_shares' Low / Missing Ward shares (the headroom above
# the maximum takes each spend first), assumptions.full_es_meditated / Conditions._full_life (Meditate). Not read:
# MECH-B's models.ward_plan (it counts no start pool, its note), so a Ward-cost skill's share doesn't see the bank.
WARD_OVERFLOW_LINE = re.compile(r"^Runic Ward recovery can Overflow maximum Runic Ward$", re.I)
OVERFLOW_ENTRY = "model-mechc97-start-overflow"


def start_overflow(texts: list[str], pool: str) -> tuple[float, str]:
    """(the current pool at the pull over its maximum, how) for `pool` "Ward" or "EnergyShield" (comment above)."""
    lines = [(t or "").strip() for t in texts]
    if pool == "Ward" and any(WARD_OVERFLOW_LINE.match(t) for t in lines):
        return OVERFLOW_MAX, ("Runic Ward recovery can Overflow: it regenerates past its maximum before the pull, to "
                              f"{OVERFLOW_MAX:g}x (KeywordPopups Overflow; MEDIUM)")
    if pool == "EnergyShield" and any(MEDITATE_LINE.match(t) for t in lines):
        return OVERFLOW_MAX, f"Meditate channelled before the pull: Energy Shield at {OVERFLOW_MAX:g}x (KeywordPopups Overflow)"
    return 1.0, ""


# ---------------------------------------------------------------------------------------------------------------------
# Navira's Embrace, a play row (MECHC98; COV72's minion-skill templates water_djinn_water_bubble_absorb_damage_%_enemy_
# outside_bubble and water_djinn_water_bubble_health_per_100_mana_on_target; MECHC97's part 7). "Grants Skill: Navira, the
# Last Mirage" (Disciple of Varashta) gives the Command CommandWaterDjinnBubblePlayer (PoB Gems.lua 9186,
# additionalGrantedEffectId1); Navira then casts WaterBubbleWaterDjinn (game 26744644 GrantedEffectStatSets 7385; PoB
# minion.lua 1604-1650): "Command Navira to create a bubble shield which absorbs a portion of the damage dealt by enemies
# standing outside the shield. The maximum amount of damage that can be absorbed is based on your maximum Mana. If the
# shield is destroyed by damage, it collapses into a patch of Chilled Ground." djinn_bubble.csd: "Absorbs {0}% of damage
# dealt by enemies outside the bubble" (70), "Bubble has {0} maximum Life per 100 of your maximum Mana" (60), "Bubble
# duration is {0} seconds": base_skill_effect_duration 5000 constant + 0 at actor level 1 to 10000 at 100 (per-level,
# interpolated); poe2db's page shows 11.77 s (5 + 6.77: the per-level part added, at actor level ~68: MEDIUM, a summary
# read of the page); cooldown 15 s, radius 2.5 m (active_skill_base_area_of_effect_radius 25). PoB maps neither stat
# (SkillStatMap has no entry; the skill carries base_deal_no_damage).
# Counted: a ROW only, 0 in the headline and the floors: the bubble is part-time (duration D below its 15 s cooldown
# until actor level 100) and breaks once it has absorbed its Life, so it's never "up all the time" (the manager's 17 Nov
# ruling (b): floors count only what is up all the time; MECHC37's Guard rows). The djinn's level is taken as the
# character's (LOW; COVP1's navira_rows reads it the same way). Absorbs only hits from a boss standing OUTSIDE the
# bubble: the bubble taken as centred on you (UNVERIFIED: the page doesn't say where it's placed), so a boss within
# 2.5 m (melee) gets nothing ("without it" row) and one farther off gets 70% of each hit until the bubble's Life is spent.
# Moves no DPS and no defence number (a press the search doesn't choose).
NAVIRA_LINE = re.compile(r"^Grants Skill: Navira, the Last Mirage$", re.I)
NAVIRA_EMBRACE = {"absorb": 70.0, "life_per_100_mana": 60.0, "base_seconds": 5.0, "level_seconds": (0.0, 10.0),
                  "cooldown": 15.0, "radius": 2.5}
NAVIRA_EMBRACE_ENTRY = "model-mechc98-navira-embrace"


def navira_embrace_seconds(level: int) -> float:
    """The bubble's duration at the djinn's actor level (5 s + 0..10 s linear over levels 1..100; see above)."""
    lo, hi = NAVIRA_EMBRACE["level_seconds"]
    level = min(max(int(level or 1), 1), 100)
    return NAVIRA_EMBRACE["base_seconds"] + lo + (hi - lo) * (level - 1) / 99


def navira_embrace_row(texts: list[str], mana: float, level: int, metres: float) -> dict | None:
    """The play row for Navira's Embrace (the note above), or None without "Grants Skill: Navira, the Last Mirage".
    `mana`: maximum Mana; `level`: the character's level (the djinn's, LOW); `metres`: the boss's distance from you."""
    if not any(NAVIRA_LINE.match((t or "").strip()) for t in texts):
        return None
    e = NAVIRA_EMBRACE
    seconds = navira_embrace_seconds(level)
    up = min(1.0, seconds / e["cooldown"])
    life = e["life_per_100_mana"] / 100 * max(_num(mana), 0.0)
    outside = metres > e["radius"]
    value = (f"with it: absorbs {e['absorb']:g}% of each boss hit until {life:,.0f} damage is absorbed, for {seconds:.2f} s "
             f"every {e['cooldown']:g} s (up to {up:.0%} of the fight)" if outside else
             f"0: the boss fights within the bubble's {e['radius']:g} m ({metres:.1f} m), so none of its hits are absorbed")
    return {"label": "Navira's Embrace (a row, not in the defences)*", "value": value,
            "basis": (f"Navira's bubble: {e['absorb']:g}% of damage from enemies outside it, Life {e['life_per_100_mana']:g} "
                      f"per 100 maximum Mana ({max(_num(mana), 0.0):,.0f}: {life:,.0f}), {seconds:.2f} s at djinn level "
                      f"{level} (5 s + up to 10 s by level; the character's level taken as the djinn's: LOW), cooldown "
                      f"{e['cooldown']:g} s; the bubble taken as centred on you, radius {e['radius']:g} m (UNVERIFIED); "
                      "part-time and broken by damage, so in no defence floor (the manager's 17 Nov ruling); PoB reads "
                      "neither stat; without it: nothing absorbed"),
            "confidence": "LOW (the bubble's placement and the djinn's level)", "entry": NAVIRA_EMBRACE_ENTRY,
            "play": (f"Command Navira's Embrace on cooldown while the boss is more than {e['radius']:g} m away: "
                     f"{life:,.0f} of its hits absorbed per bubble (without it: none)" if outside else "")}


# (MECHC103, R10, 1.0.0 line 1228) Derange 1.0: ONE OWNER, GEM77's data patch (gems 737037791, engine/bridge.lua's
# load-time block: PoB's own Derange Dot MORE reads 30 with no per-Intelligence tag, gain_energy_shield_cost_equal_to_
# intelligence removed, ManaCostAsEnergyShieldCost 100 added). The tool-side layer that stood here (derange_10, ac7b9c68e)
# assumed PoB still held the 0.5 numbers, so the two together gave x1.30 x 1.30 / (1 + 0.0008 Int) on non-Ailment DoT
# and an ES cost of 2 x Mana cost - Int: retired (AUDIT66 A66-35; the manager's ruling, 8 Dec 23:13). It had no 0.5-only
# part. PoB keeps ailments out itself: its ailment damage is the hit's source damage (CalcOffence calcAilmentDamage 5111,
# the DPS at 5355-5357), and nothing there sums a Damage MORE on the ailment's Dot config (checked: CalcOffence
# 5111-5420, every Sum / More on dotCfg is the enemy's DamageTaken, AilmentEffect or a duration), so PoB's Dot MORE never
# reaches Ignite / Bleed / Poison. The old note here said it did: wrong.


# (MECHC103, R10, 1.0.0 line 833) Pain Attunement reworked: "Deal 20% more Damage for 8 seconds when you are Hit by an
# Enemy when on Low Life" and "Hits against you have 50% more Critical Damage Bonus". PoB (0.5 tree, node lines "30% less
# Critical Damage Bonus when on Full Life" / "30% more Critical Damage Bonus when on Low Life", ModCache: CritMultiplier
# MORE on Condition FullLife / LowLife) still applies the 0.5 keystone; under 1.0 both are cancelled (a MORE of
# 1 / 0.7 - 1 and 1 / 1.3 - 1 on the same conditions) and the 1.0 buff given as Damage MORE 20 x its uptime: the boss's
# landed hits a second (boss_hits.landing_hits) x the share of the fight on Low Life, each starting 8 s
# (1 - e^(-rate x 8), Poisson hits: MEDIUM). On Low Life: all fight when the build's unreserved Life is at most 35% of its
# maximum (KeywordPopups Low Life; a reserved-Life build) or it has a "count as on Low Life" line; otherwise 0 (the tool
# keeps you healthy in a fight; no flat rate), with a row naming that. The 50% more Critical Damage Bonus against you:
# not read (an undercount of damage taken, LOW: boss crit rates aren't modelled), named in the row.
PAIN_05_LINES = ("30% less Critical Damage Bonus when on Full Life", "30% more Critical Damage Bonus when on Low Life")
PAIN_10_LINE = re.compile(r"^Deal (\d+(?:\.\d+)?)% more Damage for (\d+(?:\.\d+)?) seconds when you are Hit by an "
                          r"(?:Enemy|Target) when on Low Life$", re.I)
PAIN_MORE_10, PAIN_SECONDS_10 = 20.0, 8.0  # (1.0.0 line 833)
PAIN_COUNT_LOW = re.compile(r"\byou count as (?:being )?on Low Life\b", re.I)
PAIN_FIELDS = ("Life", "LifeUnreserved", "EvadeChance", "EffectiveBlockChance", "EffectiveProjectileBlockChance", "enemySkillTime")


def pain_attunement_10(texts: list[str], stats: dict) -> tuple[list[dict], list[dict]]:
    """(PoB mods, rows) for 1.0's Pain Attunement (the note above); ([], []) under the 0.5 rules or without the keystone.
    `stats`: PAIN_FIELDS and "_boss"."""
    from builder import rules10
    from builder.search import boss_hits, models

    lines = [str(t).strip() for t in texts or ()]
    old = all(x in lines for x in PAIN_05_LINES)
    new = [m for t in lines if (m := PAIN_10_LINE.match(t))]
    if not rules10.on() or not (old or new):
        return [], []
    more, seconds = (float(new[0].group(1)), float(new[0].group(2))) if new else (PAIN_MORE_10, PAIN_SECONDS_10)
    mods = []
    if old:
        mods += [models.raw_mod("CritMultiplier", "MORE", 100 * (1 / 0.7 - 1), tag="PainAttunement10", condition="FullLife"),
                 models.raw_mod("CritMultiplier", "MORE", 100 * (1 / 1.3 - 1), tag="PainAttunement10", condition="LowLife")]
    # (LOWLIFE1) the one Low Life reading, lowlife.all_fight: the build's own threshold ("instead" lines), a plain
    # count-as line, a cross-pool line only when its other pool is reserved down (was: a fixed 35% and ANY "count as on
    # Low Life" line, the Mana-conditional one too). stats["_low_life"]: the caller's (bool, how) when it read it.
    from builder.search import lowlife

    held, why = stats.get("_low_life") or lowlife.all_fight(lines, stats)["Life"]
    low = 1.0 if held else 0.0
    rate = boss_hits.landing_hits(stats) * low
    up = 1 - math.exp(-rate * seconds) if rate > 0 else 0.0
    if up > 0:  # (a 1.0 tree's line too: PoB isn't relied on to parse it, the model gives it)
        mods.append(models.raw_mod("Damage", "MORE", more * up, tag="PainAttunement10"))
    how = (f"on Low Life all fight ({why})" if low else
           f"not on Low Life all fight ({why}): 0, the tool keeps you healthy")
    return mods, [{"label": "Pain Attunement (1.0): more Damage when Hit on Low Life*",
                   "value": f"{more * up:.1f}% more Damage on average ({up:.0%} up)",
                   "basis": (f"1.0.0 line 833: {more:g}% more Damage for {seconds:g} s when Hit on Low Life; {how}; the "
                             f"boss's landed hits {rate:.2f}/s (Poisson, MEDIUM). PoB's 0.5 Critical Damage Bonus lines "
                             "cancelled. Not read: 'Hits against you have 50% more Critical Damage Bonus' (LOW)"),
                   "confidence": "MEDIUM (RE-CHECK at 1.0)", "play": "Fight on Low Life (reserve Life) and take hits to keep it up"}]


# (MECHC103, R10, 1.0.0 lines 1289-1290) Mysticism I / II reworked: "You have Mysticism while on full Energy Shield while
# a Supported Skill is active. Mysticism is a buff that grants 15% more Spell Damage and Mana costs are Converted to Energy
# Shield costs"; II adds "35% increased effect of Mysticism" (15 x 1.35 = 20.25% more). PoB (0.5 data, sup_int.lua
# 7149-7216) gives 30% / 40% increased Spell Damage on Condition:FullEnergyShield as a Buff of the supported skill. Under
# 1.0 that INC is cancelled and the MORE given on the same condition (both PoB lines: "while on Full Energy Shield"), so
# the Full Energy Shield share (full_es_share, set as PoB's box by Conditions) weighs both. The conversion: while
# Mysticism is up, the main skill's Mana cost is paid from Energy Shield (ManaCost MORE -100 and ESCostNoMult BASE its
# Mana cost a use, on the same condition), which takes you off full. RESEARCH101 R101-37 (MEDIUM-HIGH): paying a cost from
# Energy Shield DOES restart Recharge's delay ("Further loss of Energy Shield resets this delay"). So the first cast on
# full pays c from Energy Shield and the casts after it pay Mana until the shield is full again: a refill cycle of
# T = min(c / regeneration, delay + c / (Recharge + regeneration)) (PoB's EnergyShieldRechargeDelay, EnergyShieldRecharge
# and EnergyShieldRegenRecovery: the build's recharge modifiers and regeneration), one buffed cast in each 1 + uses x T
# casts (mysticism_cycle; MEDIUM: Recharge taken as filling the shield only when nothing else interrupts it). That factor
# multiplies the share the boss's hits leave on full (full_es_share without the costs). Without Recharge or regeneration:
# one cast at the opening, then never (0). A spell-spamming build gets about one buffed cast per refill: the build's own
# numbers, no flat rate. (Before R101-37: a fluid s = (r - d) / (r + C), which counted every cast while full: an
# OVERCOUNT.) The cancel of PoB's 0.5 INC applies only while the supported Persistent Buff is up (an enabled non-support
# gem in the Mysticism gem's group: AUDIT66 A66-30; PoB gives the INC only then).
# Not read: "increased effect of buffs on you" on Mysticism (UNVERIFIED whether it applies; an undercount if it does),
# other skills' costs than the main skill's (the share uses PoB's ManaPerSecondCost, the main skill's). The supports'
# legality (still Persistent Buff skills in 1.0?) is GEM77's (the 11 Dec export). 0.5 rules: PoB's reading.
MYSTICISM_10 = {"Mysticism I": 15.0, "Mysticism II": 15.0 * 1.35}  # (1.0.0 lines 1289-1290)
MYSTICISM_INC_05 = {"Mysticism I": 30.0, "Mysticism II": 40.0}  # (PoB sup_int.lua constantStats, 0.5)
MYSTICISM_COST_KEY = "_mysticism_cost"  # (Conditions' Full Energy Shield read: (the main skill's Mana cost a use, uses a second))
MYSTICISM_CYCLE_FIELDS = ("ManaCost", "Speed", "EnergyShieldRechargeDelay", "EnergyShieldRecharge",
                          "EnergyShieldRegenRecovery")
ES_RECHARGE_DELAY = 4.0  # (KeywordPopups Energy Shield Recharge: 4 s; PoB's own figure read first)


def mysticism_cycle(stats: dict, cost: float, uses: float) -> tuple[float, str]:
    """(the share of the main skill's casts on Full Energy Shield paid from it, how) for Mysticism 1.0 (the note above)."""
    from builder.search import objective

    if cost <= 0 or uses <= 0:
        return 1.0, "Mysticism (1.0): no Mana cost a cast, nothing taken off Energy Shield"
    delay = _num(stats.get("EnergyShieldRechargeDelay")) or ES_RECHARGE_DELAY
    recharge, regen = max(_num(stats.get("EnergyShieldRecharge")), 0.0), _num(stats.get("EnergyShieldRegenRecovery"))
    # (FIXUP3, the manager 16 Dec 08:52: an OVERCOUNT) a NEGATIVE Energy Shield regeneration (a "Lose N Energy Shield per
    # second" line, PoB's EnergyShieldRegenRecovery < 0: objective.negative_regen) drains while Recharge refills, so it
    # comes off Recharge's rate; it was rounded up to 0 here, refilling faster than the build does
    refill = min(cost / regen if regen > 0 else float("inf"),
                 delay + cost / (recharge + regen) if recharge + regen > 0 else float("inf"))
    # (FIXUP4, AUDIT99 A67-382; an OVERCOUNT) KeywordPopups 253: "Further loss of Energy Shield resets this delay,
    # interrupting Recharge". A net negative Energy Shield regeneration is a continual loss, so Recharge never starts and
    # the cast's cost is never refilled: the headline is 0 (objective.regen_steady_loss's reading; RESEARCH116 E4 YES,
    # MEDIUM-HIGH). The other reading (the drain only slows Recharge: FIXUP3's refill above) is kept in the row.
    if regen < 0 and objective.regen_steady_loss(stats, "EnergyShield") > 0:
        other = (f"refilled in {refill:.2f} s, 1 cast in {1 + uses * refill:.1f} buffed (x{1 / (1 + uses * refill):.3f})"
                 if refill != float("inf") else "never refilled either")
        return 0.0, (f"Mysticism (1.0): each buffed cast pays {cost:,.1f} from Energy Shield, and your own steady loss of "
                     f"{-regen:,.1f} Energy Shield/s keeps resetting Recharge's delay (KeywordPopups 253: 'Further loss of "
                     "Energy Shield resets this delay'), so it never refills: one buffed cast at the opening, then never "
                     f"(0; MEDIUM-HIGH, RESEARCH116 E4. If the drain only slowed Recharge: {other})")
    if refill == float("inf"):
        return 0.0, (f"Mysticism (1.0): a {cost:,.1f} Energy Shield cost and no Recharge or regeneration to refill it: "
                     "one buffed cast at the opening, then never (0)")
    factor = 1 / (1 + uses * refill)
    return factor, (f"Mysticism (1.0): each buffed cast pays {cost:,.1f} from Energy Shield and restarts Recharge's "
                    f"{delay:.2f} s delay (RESEARCH101 R101-37); refilled in {refill:.2f} s (Recharge {recharge:,.1f}/s, "
                    f"regeneration {regen:,.1f}/s), so 1 cast in {1 + uses * refill:.1f} at {uses:.2f} casts/s is buffed "
                    f"(x{factor:.3f}, MEDIUM)")
MYSTICISM_FIELDS = ("ManaCost",)


def mysticism_10(stats: dict, main: str | None, gems: list[str]) -> tuple[list[dict], list[dict]]:
    """(PoB mods, rows) for 1.0's Mysticism I / II (the note above); ([], []) under the 0.5 rules or without them.
    `gems`: the Mysticism supports on an enabled group with an enabled skill."""
    from builder import rules10
    from builder.search import models

    have = [g for g in MYSTICISM_10 if g in gems]
    if not rules10.on() or not main or not have:
        return [], []
    best = max(have, key=lambda g: MYSTICISM_10[g])
    # (GAP4, 11 Dec) the 0.5 increased is cancelled only while PoB's data is 0.5's (models.pob_data_05): the 1.0 PoB data
    # overlay's Mysticism I / II carry no support_spell_damage_spirit_cost_spell_damage_+%_on_full_energy_shield (checked:
    # data/pob-data-1_0/game-27312575/Data/Skills/sup_int.lua, skill_mysticism_effect_+% / _lingers_x_ms instead), so the
    # cancel would take off 30-40% increased that PoB never applied there (an UNDERCOUNT)
    old05 = models.pob_data_05()
    mods = [models.line("1% increased Spell Damage while on Full Energy Shield", -MYSTICISM_INC_05[g], tag="Mysticism10")
            for g in have if old05]
    mods.append(models.line("1% more Spell Damage while on Full Energy Shield", MYSTICISM_10[best], tag="Mysticism10"))
    mana_cost = max(_num(stats.get("ManaCost")), 0.0)
    if mana_cost > 0:
        mods += [models.raw_mod("ManaCost", "MORE", -100.0, main, tag="Mysticism10", condition="FullEnergyShield"),
                 models.raw_mod("ESCostNoMult", "BASE", mana_cost, main, tag="Mysticism10", condition="FullEnergyShield")]
    return mods, [{"label": f"{best} (1.0)*", "value": f"{MYSTICISM_10[best]:g}% more Spell Damage and Mana costs "
                   f"({mana_cost:,.1f} a use) paid from Energy Shield, while on Full Energy Shield",
                   "basis": ("1.0.0 lines 1289-1290; " + ("PoB's 0.5 reading (" + ", ".join(
                       f"{MYSTICISM_INC_05[g]:g}% increased" for g in have) + " Spell Damage on Full Energy Shield) "
                             "replaced" if old05 else "PoB's 1.0 data has no 0.5 increased to replace")
                             + "; one buffed cast per Energy Shield refill cycle (recovery.mysticism_cycle)"),
                   "confidence": ("MEDIUM; an Energy Shield cost restarts Recharge's delay (RESEARCH101 "
                                  "R101-37, MEDIUM-HIGH) (RE-CHECK at 1.0)"),
                   "play": "Stay on full Energy Shield: each spell's cost comes off it"}]


# (MECHC103, R10, 1.0.0 lines 280-283) Lifesprig reworked: "No longer has Leeches 1% of maximum Life when you Cast a
# Spell. Now grants (5-10) Life Regeneration per second if you've used a spell recently" (and "After spending 200 Mana
# your next plant skill will be Overgrown": not read, a plant-skill mechanic outside this lane, named). PoB's 0.5 item
# (Data/Uniques/wand.lua 48-56) still has the Leech line, and the rune Legacy of Lifesprig (ModRunes.lua 8329-8341)
# carries the same line as its bonded mod, which the notes don't change: so only an equipped item named Lifesprig whose
# text still has the 0.5 line is switched (the item's 1% taken off the cast Leech, hit_income), and its 1.0 regeneration
# given at the roll's low end, 5 (the roll isn't on the 0.5 item: the lower reading for a gain, named; 10 at the top)
# while the build casts a spell at all (its casts a second > 0: "used a spell recently", Recently being 4 s, holds all
# fight for any build that casts more than once per 4 s; a slower caster holds it min(1, 4 x casts) of the fight). The 1.0
# export's item text (11 Dec) replaces this: its line is then PoB's to parse (a probe then). 0.5 rules: unchanged.
LIFESPRIG = "Lifesprig"
LIFESPRIG_LEECH_05 = 1.0  # (% of maximum Life a cast, the 0.5 line)
LIFESPRIG_REGEN_10 = 5.0  # (1.0.0 line 282: (5-10); the low end)
RECENTLY_S = 4.0


def lifesprig_10(lifesprigs: int, casts: float) -> tuple[float, str]:
    """(Life a second, how) of 1.0's Lifesprig regeneration for `lifesprigs` items still carrying the 0.5 Leech line;
    (0, "") under the 0.5 rules or without one."""
    from builder import rules10

    if not rules10.on() or lifesprigs <= 0:
        return 0.0, ""
    share = min(1.0, RECENTLY_S * max(casts, 0.0))
    regen = LIFESPRIG_REGEN_10 * lifesprigs * share
    if regen <= 0:
        return 0.0, "Lifesprig (1.0): its Leech on cast gone, its Life Regeneration needs a spell used recently: none cast"
    return regen, (f"Lifesprig (1.0): {LIFESPRIG_REGEN_10:g} Life Regeneration a second (the (5-10) roll's low end; "
                   f"10 at the top; UNVERIFIED, RE-CHECK at 1.0, the manager's 8 Dec ruling until RESEARCH101 answers) while you've used a spell recently ({share:.0%} of the fight at {casts:.2f} casts/s), "
                   f"its 0.5 Leech of 1% of maximum Life a cast gone")


# (MECHC103, R10, 1.0.0 line 831) the new keystone Indomitable Will: "Modifiers which add a percentage of maximum Energy
# Shield to your Stun or Ailment Threshold add a percentage of maximum Mana instead". PoB's readings of those modifiers
# (ModParser 5333-5338: "gain N% of maximum energy shield as additional <stun / ailment> threshold" and "gain additional
# <X> threshold equal to N% of maximum energy shield", a BASE PercentStat EnergyShield; 5431: "N% of your energy shield is
# added to your stun threshold", ESToStunThresholdPercent): under the keystone each is moved from Energy Shield to Mana
# (a <X>Threshold BASE of N% x (Mana - Energy Shield)). Not moved: "Stun Threshold is based on N% of your Energy Shield
# instead of Life" (it replaces the base rather than adding: UNVERIFIED whether the keystone counts it; named in the row).
# The keystone isn't in PoB's 0.5 tree: this reads its line once the 1.0 tree (11 Dec) gives it. 0.5 rules: nothing.
# (GAP6, AUDIT83 A80-33, an UNDERCOUNT: the 1.0 wording is "Modifiers which add a percentage of maximum Energy Shield to
# your Stun or Ailment Threshold add a percentage of maximum Mana to your Stun or Ailment Threshold instead" (1.0
# passive_skill_stat_descriptions.csd, keystone_add_mana_to_thresholds_instead_of_energy_shield; the 1.0 tree's node
# passive_keystone_indominatable_will, statmap_tree10_special.tsv 584); the old pattern wanted "maximum mana instead" and
# never matched it.)
INDOMITABLE_WILL = re.compile(r"add a percentage of maximum energy shield to your stun or ailment threshold.*"
                              r"maximum mana(?: to your stun or ailment threshold)? instead", re.I)
ES_THRESHOLD_LINES = (
    re.compile(r"gain (?P<pct>\d+(?:\.\d+)?)% of maximum energy shield as additional (?P<kind>stun|ailment) threshold", re.I),
    re.compile(r"gain additional (?P<kind>stun|ailment) threshold equal to (?P<pct>\d+(?:\.\d+)?)% of maximum energy shield",
               re.I),
    re.compile(r"(?P<pct>\d+(?:\.\d+)?)% of your energy shield is added to your (?P<kind>stun) threshold", re.I))
# (GAP6) 1.0's own wording of those lines: "Add N% of maximum Energy Shield to your Stun Threshold" / "... to your Ailment
# Threshold" (1.0 stats add_%_maximum_energy_shield_to_stun_threshold / _to_ailment_threshold: the 1.0 tree's notables
# Dampening Shield, Self Mortification, Hallowed and small nodes, Stone Runes, jewel and Heart suffixes). PoB parses NONE
# of them (checked: vendor ModParser has no "add N% of maximum energy shield" pattern, only the three above; the 1.0
# tree's statmap_tree10_special.tsv rows 453-458 / 709-717 "unmatched"; mods / runes "supported": false in
# coverage.json), so PoB counts 0 for each. Under the 1.0 rules each is given to PoB here: N% of maximum Energy Shield,
# or N% of maximum Mana with Indomitable Will. Not read: "Small Passive Skills in Radius also grant Add N% ..." (the
# jewel's radius line; the nodes it grants aren't in the build's lines: a small UNDER) and the Freeze Threshold twin
# (add_%_maximum_energy_shield_to_freeze_threshold: the keystone names Stun or Ailment only, and Freeze Threshold
# isn't scored).
ES_THRESHOLD_LINES_10 = re.compile(
    r"^add (?P<pct>\d+(?:\.\d+)?)% of maximum energy shield to your (?P<kind>stun|ailment) threshold$", re.I)
INDOMITABLE_FIELDS = ("EnergyShield", "Mana")


def es_threshold_texts(texts: list[str]) -> bool:
    """True when a line indomitable_will reads is in the build: the keystone, or a 1.0 "Add N% ..." line."""
    return any(INDOMITABLE_WILL.search(t) or ES_THRESHOLD_LINES_10.search(t.strip()) for t in texts)


def es_threshold_rewritten(text: str, source: str, by_source: dict[str, set[str]]) -> str | None:
    """"tree" / "item" where the ledger's rewrite of a 1.0 "Add N% of maximum Energy Shield to your ... Threshold" line really
    reaches PoB (FIXUP14, TRAIN187 gap6): a passive line through the bridge's gap route (context.passive_corrections,
    translate(tree=True)); an item line only where its stand-in sits beside it on the same source. The item routes
    (ledger.items.corrected_item, context's unique / pasted routes) add the stand-in only where coverage.json lists the
    template as unparsed: under PoB's 0.5 data (pob_data_05) that list holds 0.5's wording, so the 1.0 line gets no
    stand-in and PoB reads none of it (real PoB POE2T35630: LEDGER = BARE = 1243); None there. by_source: source -> its
    stripped texts; source "" (texts with no source) is matched against every text the build has."""
    from builder import ledger

    tree = source.startswith("passive:")
    got = ledger.translate(text, tree=True) if tree else ledger.translate(text)
    if not got or not got[1]:
        return None
    if tree:
        return "tree"
    if not got[0].on_items:
        return None
    have = by_source.get(source, set()) if source else set().union(*by_source.values()) if by_source else set()
    return "item" if any(x.strip() in have for x in ledger.item_lines(got[1])) else None


def indomitable_will(texts: list[str], stats: dict, lines: list[dict] | None = None) -> tuple[list[dict], list[dict]]:
    """(PoB mods, rows) for Indomitable Will and 1.0's "Add N% of maximum Energy Shield to your Stun / Ailment Threshold"
    lines (the notes above); ([], []) under the 0.5 rules or with neither in the build. `lines`: the build's sourceLines
    ({'text', 'source'}), which tell an item line whose ledger stand-in PoB reads from one it doesn't
    (es_threshold_rewritten); without them each text is matched against the texts given."""
    from builder import rules10
    from builder.search import models

    if not rules10.on():
        return [], []
    keystone = any(INDOMITABLE_WILL.search(t) for t in texts)
    es, mana = max(_num(stats.get("EnergyShield")), 0.0), max(_num(stats.get("Mana")), 0.0)
    pct = {"Stun": 0.0, "Ailment": 0.0}      # PoB's own readings (on Energy Shield): moved with the keystone
    pct10 = {"Stun": 0.0, "Ailment": 0.0}    # 1.0's lines PoB doesn't read: given here
    if lines is not None:
        sourced = [(str(e.get("text") or "").strip(), str(e.get("source") or "")) for e in lines]
    else:
        sourced = [(t.strip(), "") for t in texts]
    by_source: dict[str, set[str]] = {}
    for t, source in sourced:
        by_source.setdefault(source, set()).add(t)
    tens = [(t, source) for t, source in sourced if ES_THRESHOLD_LINES_10.search(t)]
    if lines is not None:  # (a text the caller gave that the lines lack: no source known)
        tens += [(t.strip(), "") for t in texts if ES_THRESHOLD_LINES_10.search(t.strip())
                 and not any(t.strip() == x for x, _ in sourced)]
    for t, source in tens:
        m = ES_THRESHOLD_LINES_10.search(t)
        # (MECHR42, a DOUBLE MODEL: OVER) where the ledger's tree10-c tread3-es-to-stun / -ailment-threshold rewrite
        # reaches PoB ("Gain N% of maximum Energy Shield as additional ... Threshold"), PoB already counts it on Energy
        # Shield: read as PoB's own (moved with the keystone), not given again. (FIXUP14, TRAIN187 gap6: an UNDER) only
        # there: under PoB's 0.5 data no item route rewrites it, and it is given here (es_threshold_rewritten). An item
        # line's stand-in is itself a build line ("Gain N% ...", ES_THRESHOLD_LINES below reads it as PoB's own), so the
        # 1.0 line adds nothing more (no double move with the keystone); a passive's rewrite has no line of its own
        how = es_threshold_rewritten(t, source, by_source)
        if how == "item":
            continue
        (pct if how == "tree" else pct10)[m.group("kind").capitalize()] += float(m.group("pct"))
    for t in texts:
        if ES_THRESHOLD_LINES_10.search(t.strip()):
            continue
        for pattern in ES_THRESHOLD_LINES:
            if m := pattern.search(t):
                pct[m.group("kind").capitalize()] += float(m.group("pct"))
    pool = mana if keystone else es
    value = {kind: (pct[kind] / 100 * (mana - es) if keystone else 0.0) + pct10[kind] / 100 * pool for kind in pct}
    mods = [models.raw_mod(f"{kind}Threshold", "BASE", v, tag="IndomitableWill")
            for kind, v in value.items() if v != 0]
    rows = []
    if keystone:
        moved = ", ".join(f"{pct[k] + pct10[k]:g}% to {k} Threshold" for k in pct if pct[k] + pct10[k] > 0) \
            or "none of your lines"
        rows.append({"label": "Indomitable Will (1.0)*", "value": f"{moved}: from Energy Shield ({es:,.0f}) to Mana "
                     f"({mana:,.0f})", "basis": ("1.0.0 line 831; the 1.0 keystone text (A80-33). PoB's ES-to-threshold "
                                                 "lines moved to Mana; 1.0's 'Add N% of maximum Energy Shield to your "
                                                 "Stun / Ailment Threshold' (PoB reads none) given as N% of Mana. 'Stun "
                                                 "Threshold is based on N% of Energy Shield instead of Life' not moved "
                                                 "(UNVERIFIED whether the keystone counts it; the manager's 8 Dec "
                                                 "ruling until RESEARCH101 answers)"),
                     "confidence": "MEDIUM (RE-CHECK at 1.0)", "play": ""})
    elif any(pct10.values()):
        added = ", ".join(f"{pct10[k]:g}% to {k} Threshold" for k in pct10 if pct10[k] > 0)
        rows.append({"label": "Energy Shield to Stun / Ailment Threshold (1.0)*",
                     "value": f"{added} of maximum Energy Shield ({es:,.0f})",
                     "basis": ("1.0's 'Add N% of maximum Energy Shield to your Stun / Ailment Threshold' lines, which "
                               "PoB doesn't read (no ModParser pattern), given to PoB as a BASE threshold"),
                     "confidence": "HIGH", "play": ""})
    return mods, rows



# (GAP6, RECHECK6; 1.0.0 line 911, an OVER / UNDERCOUNT of the spend with PoB's 0.5 data) "Crossbow Ammo Skills now pay
# their costs on skill use (previously on reload)." PoB's 0.5 data costs a crossbow skill once a RELOAD: the Ammo
# effect's cost (CalcOffence 1276 copies it onto the firing effect) at a use rate of 1 / (TotalFiringTime +
# EffectiveReloadTime) (CalcOffence 6208). 1.0 charges the firing effect's own cost EVERY SHOT, and changed the numbers
# (1.0 export / overlay: Armour Piercing Rounds 55 a reload -> 17 a shot at level 20, Ice Shards 85 -> 9, Rapid Shot 186
# -> 10; Explosive Shot / Plasma Blast / Siege Cascade the same number, now a shot). The per-level costs of both versions
# are ONE table, builder/data/crossbow_shot_cost_1_0.json (tools/crossbow_shot_cost_10.py; gems matched by gameId, so
# 1.0's swapped Galvanic / Shockburst names are right), shared with the overlay-ON side (PBEXPORT3's bridge change).
# Here (1.0 rules over PoB's 0.5 data only: pob_data_05) the main skill's cost gets a MORE of new / PoB's per-second
# spend = (shot cost x PoB's Speed, the shots a second after reloads) / (reload cost / (firing + reload time)), so every
# per-second reader sees 1.0's spend. A single use's cost then reads the spend of one PoB "use" (a clip), not one shot:
# the per-use readers (cost vs the pool) read it high (LOW, named in the row; as the totem cost's A66-21). The build's
# cost modifiers scale both the same, so the ratio is of the base costs. Over PoB's 1.0 data: nothing here (PoB costs
# 0 there: the bridge side's).
CROSSBOW_COST_FILE = Path(__file__).resolve().parents[1] / "data" / "crossbow_shot_cost_1_0.json"
CROSSBOW_COST_FIELDS = ("Speed", "TotalFiringTime", "EffectiveReloadTime")
CROSSBOW_COST_TAG = "CrossbowShotCost10"


@functools.cache
def crossbow_cost_table() -> dict:
    """{0.5 firing effect id: {"perReload05": {level: Mana}, "perShot10": {level: Mana}, ...}} (the note above)."""
    try:
        return json.loads(CROSSBOW_COST_FILE.read_text(encoding="utf-8")).get("skills") or {}
    except (OSError, ValueError):
        return {}


def _at_level(costs: dict, level: int) -> float:
    if not costs:
        return 0.0
    have = sorted(int(k) for k in costs)
    pick = max([k for k in have if k <= level] or [have[0]])
    return float(costs[str(pick)])


def crossbow_shot_cost_10(skill: dict, stats: dict) -> tuple[list[dict], list[dict]]:
    """(PoB mods, rows) for 1.0's per-shot crossbow costs on the main skill (`skill`: its activeSkills row, skillId /
    gemLevel / name; `stats`: CROSSBOW_COST_FIELDS); ([], []) under the 0.5 rules, over PoB's 1.0 data, or for a skill
    not in the table."""
    from builder import rules10
    from builder.search import models

    row = crossbow_cost_table().get(skill.get("skillId") or "")
    if not rules10.on() or not models.pob_data_05() or not row or skill.get("byTotem"):
        return [], []
    level = int(_num(skill.get("gemLevel")) or 20)
    reload_cost, shot_cost = _at_level(row["perReload05"], level), _at_level(row["perShot10"], level)
    speed = max(_num(stats.get("Speed")), 0.0)
    cycle = max(_num(stats.get("TotalFiringTime")), 0.0) + max(_num(stats.get("EffectiveReloadTime")), 0.0)
    if reload_cost <= 0 or speed <= 0 or cycle <= 0 or not math.isfinite(cycle):
        return [], []
    times = max(pob_round(shot_cost * speed * cycle / reload_cost), TOTEM_COST_FLOOR)
    name = skill.get("name")
    mods = [models.raw_mod("ManaCost", "MORE", 100 * (times - 1), name, tag=CROSSBOW_COST_TAG)] if times != 1 else []
    return mods, [{
        "label": f"{name}: Mana paid every shot (1.0)*",
        "value": f"{shot_cost:g} Mana a shot x {speed:.2f} shots/s (x{times:.2f} of PoB's {reload_cost:g} a reload)",
        "basis": (f"1.0.0 line 911: ammo skills pay on use, not on reload; the 1.0 data's per-shot cost ({row['name10']}, "
                  f"level {level}) against PoB 0.5's per-reload one; PoB's Speed after reloads and its reload cycle "
                  f"{cycle:.2f} s. A single use's cost reads a clip's spend (per-use readers high, LOW)"),
        "confidence": "MEDIUM", "play": ""}]


# (MECHC103, R10, 1.0.0 line 868, an UNDERCOUNT of the cost under 1.0) "The costs of skills used by Totems now must be
# spent by the player each time they are used." PoB (0.5) charges a totem skill's cost once per PLACEMENT (CalcOffence
# 6203: useSpeed = the totem placement speed). Under 1.0 the player pays it at every use of every totem: cost per use x
# one totem's uses a second (PoB's Speed for a totem skill) x the totems up (PoB's TotemsSummoned, the totem models' own
# count). Given to PoB as a MORE on the main skill's ManaCost / LifeCost by the ratio new / PoB's per-second cost, so
# every sustain reader (ManaPerSecondCost / LifePerSecondCost, 66 readers) sees the 1.0 spend. The cost a use then reads
# that much higher too (AUDIT66 A66-21: an OVERCOUNT in the readers of a SINGLE use's cost, which this moves: objective's
# cost-vs-pool warnings (ManaCost / LifeCost against the unreserved pool), conditions' Full-Mana share (FULL_MANA_FIELDS),
# Mysticism's ES cost a cast, Pyromantic Pact's, and assumptions' Mana-cost readers at ~12996 / ~14569 / ~15017 / ~15661;
# LOW, named in the row). Placing the totems keeps its own cost (PoB's per-placement figure, added to the uses' cost:
# A66-21 / CLAUDE.md rule 5, "costs nothing to place" is UNVERIFIED, so not zeroed; small: placements are rare).
# (MECHBB4, ported here from r10-mechc2 b67cae893 + 547197b98: their context isn't on r10-mechb2; the manager 07:21)
# `ratio`: Assumptions.mana_cap's own {pool: 1.0 spend / PoB's per-second cost} for the totem mains it reads
# (build.totem_cost_ratio): the uses at one totem's speed (the count models' speed lines divided out) x the totems kept up
# BEFORE the Mana cut, capped at one cooldown's rate (line 869: totems use your cooldowns), and the placements' own cost
# at the REPLACEMENT rate (totems re-placed as they expire, not placing nonstop as PoB's figure). With it the formula
# above isn't used: PoB's Speed there already holds the count models' extra totems (more speed) and their Mana cut, so
# Speed x TotemsSummoned would count the totems twice and feed the cut back.
TOTEM_COST_FIELDS = ("ManaCost", "LifeCost", "ManaPerSecondCost", "LifePerSecondCost", "Speed", "TotemsSummoned",
                     "TotemPlacementSpeed")
TOTEM_COST_TAG = "TotemCost10"


# (MECHBB5: a totem cost ratio of 0 read as this, so the MORE stays invertible. MECHBB6, AUDIT66 A66-99: 0.01, not
# 1e-4. PoB ROUNDS a MORE product to 2 decimals (ModList.lua 187, round(modResult, 2); ManaCost / LifeCost aren't in
# data.highPrecisionMods), so 1e-4 was a factor of 0.00 inside PoB: the cost erased, nothing to divide back (real PoB
# POE2T14431: ManaCost 0 and ManaCostRaw 0 for a 104-Mana Fireball in a Spell Totem; the next pass lost the per-use
# spend, x0.583 against the settled x0.313). 0.01 is the least factor PoB keeps. The readers take the MORE out of PoB's
# UNROUNDED ManaCostRaw (totem_own_cost below); Life has no Raw field, so a Life cost's read-back is off by up to 1 / the
# factor a use (PoB's ceil, CalcOffence 2321-2330): <= 100 at the floor. PoB charges ceil(0.01 x the cost) at the floor,
# 1 Mana a use up to a cost of 100)
TOTEM_COST_FLOOR = 0.01


def pob_round(value: float, places: int = 2) -> float:
    """PoB's round (Common.lua: floor(value x 10^places + 0.5) / 10^places), as ModList:More applies to a MORE product."""
    power = 10 ** places
    return math.floor(value * power + 0.5) / power


def totem_flat_cost(mods: list | None, main: str) -> dict[str, float]:
    """(MECHBB6, the manager 10 Dec 02:05 (4)) {pool: the flat cost PoB adds AFTER a ManaCost / LifeCost MORE} on the main
    skill in `mods` (the installed ones): BASE ManaCost / LifeCost / Cost lines (PoB's totalCost, CalcOffence 2316-2330:
    added to the cost the MORE has scaled), not our own TotemCost10 lines. Our pact10 PACT_TAG line is one (PoB's ModCache
    holds no such line: totem_own_cost's note)."""
    flat = {"Mana": 0.0, "Life": 0.0}
    for mod in mods or []:
        if (not isinstance(mod, dict) or mod.get("skill") != main or mod.get("tag") == TOTEM_COST_TAG
                or mod.get("type") != "BASE" or mod.get("name") not in ("ManaCost", "LifeCost", "Cost")):
            continue
        for pool in (("Mana", "Life") if mod["name"] == "Cost" else (mod["name"][:-4],)):
            flat[pool] += _num(mod.get("value"))
    return flat


def totem_cost_10(stats: dict, main: str | None, ratio: dict | None = None,
                  mods_in: list | None = None, free_placer: str | None = None) -> tuple[list[dict], list[dict]]:
    """(PoB mods, rows) for 1.0's per-use totem costs on a totem main skill (the note above); ([], []) under the 0.5
    rules, for a non-totem main, or a skill with no cost.
    (RECHECK3E) `free_placer`: models.totem_free_placer's name, where the totem's placer costs nothing in 1.0: the
    fallback (no `ratio`) then charges the uses alone, not PoB's per-placement figure too.
    (MECHBB6, the manager 10 Dec 02:05 (4): the MORE scales PoB's base cost only; a flat cost line PoB adds after it, a
    Pyromantic Pact's, stayed x1 where the ratio is of the whole cost (an UNDERCOUNT of the pact's spend under 1.0, an
    OVERCOUNT below a ratio of 1). So each pool's flat cost in `mods_in` (the installed mods, totem_flat_cost) gets a
    tagged BASE line of flat x (factor - 1) beside the MORE: PoB's cost then reads factor x (base + flat).)"""
    from builder import rules10
    from builder.search import models

    if not rules10.on() or not main or _num(stats.get("TotemPlacementSpeed")) <= 0:
        return [], []
    speed, totems = max(_num(stats.get("Speed")), 0.0), max(_num(stats.get("TotemsSummoned")), 1.0)
    mods, parts = [], []
    flat = totem_flat_cost(mods_in, main)

    def flat_line(pool: str, times: float) -> None:  # (MECHBB6: the flat cost scaled as the MORE scales the base)
        if flat[pool] > 0 and times != 1.0:
            mods.append(models.raw_mod(f"{pool}Cost", "BASE", flat[pool] * (times - 1), main, tag=TOTEM_COST_TAG))

    for pool in ("Mana", "Life"):
        each, per_second = _num(stats.get(f"{pool}Cost")), _num(stats.get(f"{pool}PerSecondCost"))
        if each <= 0 or per_second <= 0:
            continue
        if ratio is not None:  # (MECHBB4: mana_cap's spend, the note above)
            # (MECHBB5, POE2T14382: a ratio of 0 is a spend of 0, e.g. Ancestral Warrior Totem's 1.0 placement (line 952)
            # or no placement made: not skipped, which left PoB's whole cost for objective.sustain. Floored at
            # TOTEM_COST_FLOOR, not 0: mana_cap / totem_use_spend divide the last pass's MORE out to read PoB's own cost,
            # POE2T14384's ZeroDivisionError at x0)
            if pool not in ratio:
                continue
            # (MECHBB6, A66-99: rounded as PoB rounds the MORE product, so the factor the readers divide out is the
            # one PoB applied)
            times = max(pob_round(_num(ratio.get(pool))), TOTEM_COST_FLOOR)
            mods.append(models.raw_mod(f"{pool}Cost", "MORE", 100 * (times - 1), main, tag=TOTEM_COST_TAG))
            flat_line(pool, times)
            parts.append(f"{pool}: x{times:.3f} of PoB's per-placement figure (the uses at one totem's rate x the "
                         "totems kept up, + the placements' own cost at the replacement rate: Assumptions.mana_cap)")
            continue
        if free_placer:  # (RECHECK3E, the manager 14:06 ruling 3: as mana_cap, RECHECK3D 6d15745e4)
            uses = each * speed * totems
            times = max(uses / per_second, TOTEM_COST_FLOOR)
            mods.append(models.raw_mod(f"{pool}Cost", "MORE", 100 * (times - 1), main, tag=TOTEM_COST_TAG))
            flat_line(pool, times)
            parts.append(f"{pool}: {each:,.1f} a use x {speed:.2f} uses/s x {totems:g} totems = {uses:,.1f}/s; PoB's "
                         f"per-placement {per_second:,.1f}/s not charged: {free_placer} places for no cost in 1.0 "
                         "(the 1.0 export: CostTypes [])")
            continue
        new = each * speed * totems + per_second  # (A66-21: the placements' own cost kept, PoB's per_second)
        mods.append(models.raw_mod(f"{pool}Cost", "MORE", 100 * (new / per_second - 1), main, tag=TOTEM_COST_TAG))
        flat_line(pool, new / per_second)
        parts.append(f"{pool}: {each:,.1f} a use x {speed:.2f} uses/s x {totems:g} totems = {new:,.1f}/s "
                     f"+ PoB's per-placement {per_second:,.1f}/s kept (UNVERIFIED whether placing still costs)")
    if not parts:
        return [], []
    return mods, [{"label": "Totem skill costs paid by you each use (1.0)*", "value": "; ".join(parts),
                   "basis": ("1.0.0 line 868: the costs of skills used by Totems must be spent by the player each time "
                             "they are used; PoB charged once per placement. Given as a MORE on the skill's cost (a single "
                             "use's cost then reads high: an OVERCOUNT for the single-use readers named in "
                             "recovery.totem_cost_10's note, LOW)"),
                   "confidence": "MEDIUM (RE-CHECK at 1.0)", "play": ""}]  # (MECHC103 682a7fd6b's label; TRAIN 172 merge)


TOTEM_OWN_FIELDS = ("ManaCost", "ManaCostRaw", "LifeCost", "ManaPerSecondCost", "LifePerSecondCost")


def totem_own_cost(own: dict, mods: list | None, main: str) -> dict[str, tuple[float, float, float]]:
    """(MECHBB6, AUDIT66 A66-99) {pool: (PoB's own cost a use, its own cost a second, the TotemCost10 MORE factor taken
    out)} for a totem main, read under the last pass's totem_cost_10 MORE (`mods`: the installed ones). PoB ROUNDS the
    cost AFTER that MORE (CalcOffence 2321-2330: ceil(more x cost) below 1, floor above), so the rounded ManaCost over a
    small factor read 1 / factor a use (10,000 Mana a use at the old 1e-4 floor, for a cost of 91 or 50 alike). So:
    - Mana: PoB's ManaCostRaw (2316: the same cost, no rounding) with the factor divided out. Its flat part, PoB's
      totalCost (BASE ManaCost / Cost lines, added AFTER the MORE, so not scaled by it: our own pact10 PACT_TAG line is
      one; PoB's ModCache holds no such line, checked: grep 'ManaCost'/'"Cost"' BASE in ModCache.lua / ModParser.lua,
      only ManaCostBase / BaseManaCostAsLifeCost, which feed the base cost the MORE does scale) is the BASE lines of
      `mods` on the skill, taken off before and put back after.
    - Life: no Raw field in PoB (only the Mana cost table carries baseCostRaw, CalcOffence 2197): the rounded LifeCost,
      off by up to 1 / factor a use (<= 100 at TOTEM_COST_FLOOR; LOW, Life costs on totem mains are rare).
    - The cost a second: that cost a use x PoB's own uses a second for it (its cost a second / its cost a use, both
      under the MORE).
    - The factor: our MOREs' product rounded to 2 decimals, as PoB applies it (ModList.lua 187; real PoB POE2T14430:
      x0.16683 applied as 0.17, ManaCostRaw 17.68 = 104 x 0.17). Another ManaCost MORE in the same modifier list (an
      item's) rounds together with it: not read (LOW, small: 0.005 of the product).
    With no MORE installed (factor 1) PoB's own figures as they are."""
    held = {"Mana": 1.0, "Life": 1.0}
    extra = {"Mana": 0.0, "Life": 0.0}  # (MECHBB6: totem_cost_10's own flat x (factor - 1) BASE lines)
    flat = totem_flat_cost(mods, main)
    for mod in mods or []:
        if not isinstance(mod, dict) or mod.get("skill") != main or mod.get("tag") != TOTEM_COST_TAG:
            continue
        if mod.get("name") in ("ManaCost", "LifeCost"):
            if mod.get("type") == "BASE":
                extra[mod["name"][:-4]] += _num(mod.get("value"))
            else:
                held[mod["name"][:-4]] *= 1 + _num(mod.get("value")) / 100
    out = {}
    for pool in ("Mana", "Life"):
        each, per_second = _num(own.get(f"{pool}Cost")), _num(own.get(f"{pool}PerSecondCost"))
        factor = pob_round(held[pool]) if held[pool] != 1.0 else 1.0
        if factor != 1.0 and factor > 0 and each > 0:
            raw = own.get(f"{pool}CostRaw")
            seen = _num(raw) if isinstance(raw, (int, float)) and raw > 0 else each
            fixed = min(flat[pool], seen)
            scaled = min(flat[pool] + extra[pool], seen)  # (the flat as PoB charged it, with our scaling line)
            rate = per_second / each
            each = (seen - scaled) / factor + fixed
            per_second = each * rate
        out[pool] = (each, per_second, factor)
    return out
