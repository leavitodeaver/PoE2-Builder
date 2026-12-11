"""The 1.0 Pyromantic Pact (MECHC103, R10 row 1.0.0 line 753). MECH-C1's module.

1.0.0 line 753: "The Pyromantic Pact Ascendancy Passive Skill has been reworked, it now grants the Pyromantic Pact Skill,
and Gain 5% of Damage as Extra Fire Damage. The Skill causes your Non-Channelling Spells to cost additional Mana based on
your maximum Mana and deal extra Fire damage based on your current Mana, both doubled while you have High Mana."
The skill (poe2db 1.0, 8 Dec 2026, provisional; https://poe2db.tw/us/Pyromantic_Pact, "Buff / Persistent, Fire, Level 13"):
"Non-Channelling Spells Gain 4% of Damage as extra Fire damage for each 100 current Mana you have", "Non-Channelling Spells
cost an additional 6.8% of your maximum Mana", "Effects are Doubled while you have High Mana". The 0.5 node's lines (no
Mana spent, the Infernal Flame cycle, the self-hit) are switched off under 1.0 by recovery.Rules05Line / models.flame_rules.

Modelled (each number ONE constant, replaced by the 11 Dec export):
- The node's "Gain 5% of Damage as Extra Fire Damage": DamageGainAsFire BASE 5 while today's data still carries the 0.5
  node text (the Pact found by its 0.5 line); once the 1.0 text is in the data, the line is the build's own and PoB's
  standard "Gain N% of Damage as Extra Fire Damage" parse carries it (not added twice).
- The skill, on the MAIN skill when it is a non-Channelling Spell (side spells not read: the lower reading). Its Mana
  a second: the main skill's casts x 6.8% of maximum Mana (x2 at High Mana), on top of PoB's ManaPerSecondCost, against
  the build's whole Mana income (recovery.refill_rate: regeneration, leech, on-hit, flasks, recoup and the search's
  added sources; AUDIT66 A66-18: before, regeneration alone, an UNDERCOUNT for a build with other Mana income); below,
  "regeneration" means that income:
  (a) regeneration pays the doubled cost: Mana stays full, High all fight: 4% x 2 per 100 maximum Mana;
  (b) it pays the single cost only: Mana hovers at the High edge, doubled for the share s regeneration pays past the
      single cost: 4% x (1 + s) per 100 Mana at the edge (HIGH_MANA x maximum);
  (c) it can't pay the single cost: Mana runs dry, the skill gives no Fire (current Mana near 0: the lower reading).
  The extra cost goes to PoB as the main skill's ManaCost BASE (so the sustain floors and holds see it). The player
  turns the buff off when it costs more than it gives: the search reads the better of on / off by
  (share paid) x (1 + Fire gained / 100) (a choice; the off reading's Fire 0), said in the row.
- HIGH_MANA: no High Mana keyword in the 0.5 export (checked: KeywordPopups 26744644 terms with "High": only High Infernal
  Flame, 65%); read at 65% (RESEARCH101 R101-39, MEDIUM-LOW: "above" vs "at least" UNVERIFIED until the 1.0
  KeywordPopups).
- The skill's Spirit: none given by poe2db (UNVERIFIED; not charged).
"""
from __future__ import annotations

import re

PACT_NODE_FIRE = 5.0  # (1.0.0 line 753) % of Damage as Extra Fire from the node
PACT_FIRE_PER_100 = 4.0  # (poe2db 1.0, 8 Dec 2026, provisional) % as extra Fire per 100 current Mana
PACT_COST_OF_MAX = 0.068  # (poe2db 1.0, 8 Dec 2026, provisional) additional cost, share of maximum Mana a cast
# (RECHECK3B, 11 Dec; RECHECK3's MECHC103 verdict "DIFFERENT from 6.8%" narrowed) The 1.0 export's PyromanticPactPlayer
# pyromantic_pact_max_mana_permyriad_to_add_to_non_channelled_spell_mana_cost runs 800 (level 1) down 10 a level to 610
# (20) and 410 (40): 6.8% is exactly level 13's, the level poe2db's 1.0 page shows. The level the ascendancy node grants
# (PassiveSkills AscendancyWitch1Notable9, GrantedSkill 753) is in no exported field (UNVERIFIED; the same open question
# as Blood Reservoir's, RECHECK5); per level: 8.0% - 0.1% x (level - 1). PACT_COST_OF_MAX is no longer read.
# (the manager's ruling, 11 Dec 10:57) The level now comes from granted_level.granted_skill_level (PoB's rule: the
# highest gem level the character level allows, UNVERIFIED for 1.0), and the cost from the export's table by level.


def pact_cost_share(gem_level: int) -> float:
    """The 1.0 export's extra cost (share of maximum Mana a cast) at a Pact gem level (8.0% at 1, -0.1% a level)."""
    return (800 - 10 * (min(max(int(gem_level), 1), 40) - 1)) / 10000
PACT_HIGH_DOUBLE = 2.0  # (1.0.0 line 753: "both doubled while you have High Mana")
HIGH_MANA = 0.65  # MEDIUM-LOW (RESEARCH101 R101-39): the note above
PACT_TAG = "PyromanticPact10"
PACT_05_NODE = re.compile(r"Gain Infernal Flame instead of spending Mana for Skill costs", re.I)
PACT_10_GRANT = re.compile(r"^Grants Skill:(?: Level \d+)? Pyromantic Pact$", re.I)


def has_pact(texts: list[str]) -> bool:
    """The Pyromantic Pact node: its 0.5 line (today's data) or its 1.0 grant."""
    return any(PACT_05_NODE.search(str(t)) or PACT_10_GRANT.match(str(t).strip()) for t in texts or ())


def pact_10(texts: list[str], max_mana: float, regen: float, cost: float, casts: float, spell: bool,
            main: str | None, char_level: int = 0) -> tuple[list[dict], list[dict]]:
    """(PoB mods, rows) for the 1.0 Pact (the note above); ([], []) without the node or under the 0.5 rules.
    `max_mana`, `regen` (Mana a second), `cost` (the main skill's ManaPerSecondCost), `casts` (its uses a second): PoB's;
    `spell`: the main skill is a non-Channelling Spell; `char_level` the character's (the granted level)."""
    from builder import rules10
    from builder.search import models

    if not rules10.on() or not has_pact(texts):
        return [], []
    from builder.search import granted_level

    level = granted_level.granted_skill_level(char_level)
    cost_share = pact_cost_share(level)
    level_how = (f"gem level {level} at character level {int(char_level)}" if char_level else
                 f"gem level {level} (character level unread)") + f": {granted_level.GRANTED_LEVEL_LABEL}"
    mods, rows = [], []
    if any(PACT_05_NODE.search(str(t)) for t in texts):
        mods.append(models.raw_mod("DamageGainAsFire", "BASE", PACT_NODE_FIRE, tag=PACT_TAG))
    if not (spell and main and casts > 0 and max_mana > 0):
        rows.append({"label": "Pyromantic Pact (1.0)*", "value": f"{PACT_NODE_FIRE:g}% of Damage as extra Fire",
                     "basis": ("1.0.0 line 753: the node's Gain 5% of Damage as Extra Fire; its skill helps only "
                               "non-Channelling Spells, and the main skill isn't one (or casts nothing): off"),
                     "confidence": "HIGH (the note's number)", "play": ""})
        return mods, rows
    single = casts * cost_share * max_mana
    regen, cost = max(regen, 0.0), max(cost, 0.0)
    if regen >= cost + PACT_HIGH_DOUBLE * single:
        share, held, case = 1.0, max_mana, "regeneration pays the doubled cost: Mana full, High all fight"
    elif regen >= cost + single:
        share = (regen - cost - single) / ((PACT_HIGH_DOUBLE - 1) * single)
        held, case = HIGH_MANA * max_mana, f"Mana hovers at the High edge, doubled {share:.0%} of the time"
    else:
        share, held, case = 0.0, 0.0, "regeneration can't pay even the single cost: Mana runs dry, no Fire"
    double = 1 + (PACT_HIGH_DOUBLE - 1) * share
    fire = PACT_FIRE_PER_100 * held / 100 * double if held > 0 else 0.0
    extra = single * double
    paid_on = min(1.0, regen / (cost + extra)) if cost + extra > 0 else 1.0
    paid_off = min(1.0, regen / cost) if cost > 0 else 1.0
    on = paid_on * (1 + fire / 100) >= paid_off
    if on:
        mods.append(models.raw_mod("ManaCost", "BASE", cost_share * max_mana * double, main, tag=PACT_TAG))
        if fire > 0:
            mods.append(models.raw_mod("DamageGainAsFire", "BASE", fire, main, tag=PACT_TAG))
    rows.append({"label": "Pyromantic Pact (1.0): Mana for Fire*",
                 "value": (f"on: {fire:.1f}% of {main}'s Damage as extra Fire, +{cost_share * double:.1%} of "
                           f"maximum Mana a cast" if on else "off: its extra cost outweighs its Fire"),
                 "basis": (f"{case} (the build's {regen:,.1f} Mana income a second against {cost:,.1f} cost + "
                           f"{casts:.2f} casts x {cost_share:.1%} of {max_mana:,.0f} maximum Mana ({level_how}); High Mana read "
                           f"at {HIGH_MANA:.0%}, MEDIUM-LOW: RESEARCH101 R101-39). Numbers: poe2db 1.0, provisional. On / off chosen by share paid x "
                           f"(1 + Fire): on {paid_on:.0%} x {1 + fire / 100:.3f}, off {paid_off:.0%}. Plus the node's "
                           f"{PACT_NODE_FIRE:g}% of Damage as extra Fire (1.0.0 line 753)"),
                 "confidence": "MEDIUM (provisional numbers; High Mana MEDIUM-LOW) (RE-CHECK at 1.0)",
                 "play": ("Keep Pyromantic Pact's buff on" + (" and Mana above High" if share > 0 else "") if on
                          else "Leave Pyromantic Pact's buff off")})
    return mods, rows
