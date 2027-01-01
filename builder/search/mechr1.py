"""1.0 mechanics that move damage and that nothing in the tool read (MECHR1, 16 Dec 2026; rows found by UI14's catalog
sweep, ledger/mechanics/catalog.yaml's "1.0 terms" section; PLAN_R10 rule 4: new mechanics in a module of one's own).

Each function reads one 1.0 line family from the build's item / tree line texts and returns (PoB mods, notes), as the
other R10 modules do; every one is on only under the 1.0 rules (builder.rules10.on()). Rates come from the build's own
sources (CLAUDE.md: no flat rates; no source = 0 with a note).
"""
from __future__ import annotations

import math
import os
import re

from builder import rules10
from builder.search.models import Skill, number, raw_mod

# --- Bow Rain Skills fire N% increased number of Projectiles (the 1.0 Artillery Bow / Obliterator Bow implicit, and
# Fairgraves' Curse; mod BowImplicitRainSkillArrows1, stat bow_rain_skills_number_of_arrows_+%; an UNDERCOUNT) ---------
# r10_mechb3.rain_projectiles reads the crossbows' "Rain Skills fire an additional Projectile" only (its regex wants
# "additional"). PoB has no INCREASED form of ProjectileCount (CalcOffence 1451-1453: BASE sum x MORE product; ModParser
# has no "increased number of projectiles" pattern), so the line is given as ProjectileCount MORE N on the main skill
# when it is a Bow Rain skill (SkillType Rain AND SkillType Bow: Rain of Arrows, Tornado Shot, Toxic Growth, Lightning
# Rod, Vine Arrow, Blazing Vortex in the 1.0 data). MORE equals INCREASED here because no other "increased number of
# Projectiles" stat exists to add with (checked: grep of every 1.0 PoB data file (Mods*, Uniques, Bases, Skills,
# StatDescriptions) for "(increased|reduced|more|less) number of Projectiles": only this stat, 16 Dec; RoA's own
# per-Frenzy multiplier is PoB's MORE already). What PoB then does with the count (Rain of Arrows' per-target hit rate
# cap, Tornado Shot's hits) is PoB's. The game rounds a projectile count to whole arrows somewhere: where is
# UNVERIFIED, so PoB's fractional count is kept (e.g. 3 x 1.5 = 4.5, not 4 or 5). Not read on a Rain SIDE skill (named).
BOW_RAIN_INCREASED = re.compile(r"^Bow Rain Skills fire (\d+(?:\.\d+)?)% (increased|reduced) number of Projectiles$",
                                re.I)
BOW_RAIN_ENTRY = "model-mechr1-bow-rain-projectiles"


def bow_rain_projectiles(texts: list[str], main: Skill | None, main_types: set[str]) -> tuple[list[dict], list[dict]]:
    """(MECHR1) ProjectileCount MORE N on a Bow Rain main skill for the build's "Bow Rain Skills fire N% increased /
    reduced number of Projectiles" lines, summed (see above). Off under the 0.5 rules (0.5 has no such line)."""
    if not rules10.on():
        return [], []
    pct = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
              for t in texts if (m := BOW_RAIN_INCREASED.match(t.strip())))
    if not pct or main is None:
        return [], []
    if not ("Rain" in main_types and "Bow" in main_types):
        return [], [{"label": f"Bow Rain Skills fire {pct:+g}% number of Projectiles: not the main skill's",
                     "value": 0, "confidence": "HIGH", "entry": BOW_RAIN_ENTRY,
                     "basis": f"{main.name} isn't a Bow Rain skill (SkillType Rain and Bow; a Rain side skill isn't read)"}]
    return [raw_mod("ProjectileCount", "MORE", pct, main.name, tag=BOW_RAIN_ENTRY)], [{
        "label": f"{main.name}: {pct:+g}% number of Projectiles (Bow Rain Skills line)", "value": f"x{1 + pct / 100:g}",
        "confidence": "MEDIUM", "entry": BOW_RAIN_ENTRY,
        "basis": ("1.0 bow implicit (Artillery / Obliterator Bow, Fairgraves' Curse): PoB has no increased form of "
                  "ProjectileCount, given as MORE (no other increased-number stat to add with); whole-arrow rounding "
                  "UNVERIFIED, PoB's fractional count kept")}]


# --- "+N to maximum number of Summoned Totems which cast Spells / use Attacks / use Melee Attacks" (1.0 stats
# additional_spell_casting_totems_allowed / additional_attacking_totems_allowed / additional_melee_attacking_totems_
# allowed; an UNDERCOUNT for a totem build of that kind) -------------------------------------------------------------
# PoB ignores all three wordings (the overlay's coverage-report: status none; ModParser's "maximum number of summoned
# totems" form has no "which ..." tag). Carriers in the 1.0 data: the Ulaman's prefixes (AbyssModAllMacesUlamanPrefix
# MaximumMeleeAttackTotems on maces, AbyssModFocusUlamanPrefixMaximumSpellTotems on foci), the tree's Ancestral Artifice
# (Melee), and AdditionalAttackTotemsUnique__1 (Attacks; no 1.0 unique text carries it: checked grep of the 1.0 PoB
# Uniques, 16 Dec). The tree's Melee line is already read by TREAD3's ledger entry tread3-melee-totem-limit (a passive
# replace on condition TreadMeleeTotem), so it is NOT read here (no double count); the item lines are (a ledger `if:`
# line applies on passives only).
# Which totems are of which kind: the game's own summon flags in the 1.0 skill data (data/pob-data-1_0/game-27404403,
# 16 Dec): base_skill_summons_spell_casting_totems (Dark Effigy, Burning Effigy, Spell Totem), base_skill_summons_
# melee_attacking_totems (Shockwave Totem; RECHECK2 11 Dec: its one carrier), base_skill_summons_ballista_totems
# (Artillery Ballista, Siege Ballista, Mortar Cannon), base_skill_summons_ancestor_totems (Ancestral Warrior Totem:
# non_modifiable_totem_limit, so no line raises it), base_skill_summons_generic_totems (Izaro's Prototype). "Use
# Attacks" = the melee-attacking and ballista totems (MEDIUM: ballistae fire Attacks, and the game gives ballistae their
# own additional_ballista_totems_allowed too; the generic Izaro's Prototype is left out, UNVERIFIED which kind it is).
# Given to PoB as ActiveTotemLimit BASE +N tagged to each such totem skill in the build AND the skills in its group (a
# Spell Totem's spell carries the limit PoB reads; SkillName tags match one skill each, so nothing doubles); the totem
# count model (models.totem_count_model) then counts the totems the build keeps up from it.
TOTEM_KIND_LINE = re.compile(r"^\+(\d+) to maximum number of Summoned Totems which "
                             r"(cast Spells|use Attacks|use Melee Attacks)$", re.I)
TOTEM_KINDS = {
    "cast spells": ("Dark Effigy", "Burning Effigy", "Spell Totem"),
    "use melee attacks": ("Shockwave Totem",),
    "use attacks": ("Shockwave Totem", "Artillery Ballista", "Siege Ballista", "Mortar Cannon"),
}
TOTEM_KIND_ENTRY = "model-mechr1-totem-limit-by-kind"


def totem_kind_limits(source_lines: list[dict], skills: list[Skill]) -> tuple[list[dict], list[dict]]:
    """(MECHR1) ActiveTotemLimit +N on the build's totem skills of the kind each "+N to maximum number of Summoned Totems
    which ..." line names (see above). `source_lines`: bridge.sourceLines' {source, text}; the Melee wording is read
    from items only (the tree's is the ledger's). Off under the 0.5 rules."""
    if not rules10.on():
        return [], []
    added: dict[str, float] = {}
    for e in source_lines or []:
        m = TOTEM_KIND_LINE.match(str(e.get("text") or "").strip())
        if not m:
            continue
        kind = m.group(2).lower()
        if kind == "use melee attacks" and not str(e.get("source") or "").startswith("item:"):
            continue  # (the tree's Ancestral Artifice: tread3-melee-totem-limit reads it)
        added[kind] = added.get(kind, 0.0) + float(m.group(1))
    mods: list[dict] = []
    notes: list[dict] = []
    for kind, n in added.items():
        totems = [s for s in skills if s.name in TOTEM_KINDS[kind]]
        if not totems:
            notes.append({"label": f"+{n:g} Summoned Totems which {kind}: no such totem", "value": 0,
                          "confidence": "HIGH", "entry": TOTEM_KIND_ENTRY,
                          "basis": f"the build has none of {', '.join(TOTEM_KINDS[kind])}"})
            continue
        names = sorted({s.name for s in totems}
                       | {o.name for t in totems if t.group is not None for o in skills if o.group == t.group})
        mods += [raw_mod("ActiveTotemLimit", "BASE", n, name, tag=TOTEM_KIND_ENTRY) for name in names]
        notes.append({"label": f"+{n:g} Totem Limit for Totems which {kind}", "value": f"+{n:g}",
                      "confidence": "MEDIUM" if kind == "use attacks" else "HIGH", "entry": TOTEM_KIND_ENTRY,
                      "basis": (f"{', '.join(sorted({s.name for s in totems}))}: the game's summon flag of that kind "
                                "(1.0 skill data); PoB ignores the line, given as ActiveTotemLimit; the totems kept up "
                                "are the totem count model's")})
    return mods, notes


# --- Surpassing Chance to Rearm past 100% (traps' "Traps have (15-25)% Surpassing Chance to Rearm" Ulaman's prefix and
# the Ancient Rune of Mechanism's 15% on top of the Lead / Heavy Trap implicit's 100%, Rearm I / II's 25 / 35%, the
# jewels' "Hazards have N%"; an UNDERCOUNT past 100%) -------------------------------------------------------------------
# The lines reach PoB already (traps.py's parse hook reads any "Traps have N% Surpassing Chance to Rearm" while a trap
# weapon is held; the overlay's coverage audit, which runs without that hook, calls the affix status none). But PoB caps
# the sum at 100 (CalcOffence 1648: DPS MORE min(sum, 100)), and every 1.0 rearm stat is a SURPASSING chance (checked:
# every rearm text in the 1.0 StatDescriptions, 16 Dec: all "Surpassing Chance to Rearm" save "Trap Rearm time");
# KeywordPopups Surpassing: one event per 100%, then the rest as a chance, so a Hazard goes off 1 + sum/100 times on
# average. bridge.activeSkills reports PoB's uncapped sum (hazardRearmRaw, only past 100); the missing factor is
# (1 + raw/100) / 2 on the main skill. The 4 s trap re-arm time stays traps.py's reading (the boss stays on the trap).
REARM_ENTRY = "model-mechr1-surpassing-rearm"


def surpassing_rearm(main: Skill | None, raw: float | None) -> tuple[list[dict], list[dict]]:
    """(MECHR1) DPS MORE on the main skill for its Hazards' rearm chance past PoB's 100 cap (see above). `raw`: the
    bridge's hazardRearmRaw for the main skill (None or <= 100: nothing). Off under the 0.5 rules (0.5's rearm was a
    plain chance, which PoB's cap fits)."""
    if not rules10.on() or main is None or not raw or raw <= 100:
        return [], []
    factor = (1 + raw / 100) / 2
    return [raw_mod("DPS", "MORE", 100 * (factor - 1), main.name, tag=REARM_ENTRY)], [{
        "label": f"{main.name}: {raw:g}% Surpassing Chance to Rearm (past PoB's 100% cap)", "value": f"x{factor:.3f}",
        "confidence": "HIGH", "entry": REARM_ENTRY,
        "basis": (f"{raw:g}% Surpassing: each Hazard goes off {1 + raw / 100:.2f} times on average (KeywordPopups "
                  f"Surpassing); PoB caps the chance at 100 (x2), so x{factor:.3f} more on top")}]


# --- Traps Triggered by breaking Stealth: Careful Planning, Devastating Devices, Prospero's Pact (MECHR31; MECHR26's
# unread rows 573-578 / 658-660; an UNDERCOUNT) --------------------------------------------------------------------------
# 1.0 tree notables (statmap_tree10_special node shadow_traps2 / trap17 / trap18, the game's wording): "Traps Triggered by
# breaking Stealth grant bonuses to the skills they Trigger based on order Triggered:" then
#   Careful Planning:    "First Trap: 50% increased Damage" / "Second Trap: 50% increased Immobilisation Buildup" /
#                        "Third Trap: 50% increased Magnitude of Non-Damaging Ailments";
#   Devastating Devices: "First / Second / Third Trap: +10 / +20 / +40% Surpassing chance to Rearm";
#   Prospero's Pact:     "First / Second / Third Trap: 11 / 33 / 66% chance for Damage with Hits to be Lucky".
# PoB parses none of the nine lines and nothing moves (screen POE2T32232, Fire Trap, 1.0 overlay: each line unsupported,
# no stat, condition or note changed), and no reader (checked: git grep -i "breaking_stealth|breaking Stealth|First Trap|
# Devastating Devices|Prospero's Pact|Careful Planning|lucky_damage|surpassing_rearm" over builder / engine on mech-r1,
# gem-10 and parse-3, 18 Dec: only gem-10's Chain Reaction (r10_gemr1.chain_reaction_for, GEMR20 a441dea1b) models the
# same Stealth trap sequence, for its support's own 10% per trap; models.HAZARD_REARM_LINE is anchored on "Hazards have",
# so the "First Trap:" rearm lines don't reach it; poe2db not consulted: UNVERIFIED there).
# KeywordPopups Trap (1.0): "Traps will not Trigger while you are in Stealth, but throwing a Trap does not break Stealth
# ... If multiple Traps would Trigger at the same time (such as when you break Stealth), they Trigger in the order in which
# they were placed"; Stealth: "Skill Cooldowns do not recover while in Stealth".
# Model (no flat rate: the build's own Stealth entries and the main trap's throws; the player who takes these plays to
# feed them): the same sequence as GEMR20's chain_reaction_factor (gem-10; to be unified at the merge): Stealth entries a
# second E (stealth.ambush_model's published build.stealth_entries: Shroud, Duplicity, the Assassin's, Curtain Call, at
# their own rates); traps a sequence N = min(Trap Limit, the main's stored uses, its throws per Stealth cycle U / E, at
# least 1); the share of throws in a sequence S = min(1, N E / U). Trap k (k = 1, 2, 3) of a sequence is a share
# w_k = S / N of the throws when N >= k (else 0). Each bonus is on ITS trap's Trigger only, so its mean over the throws:
#   increased Damage / Immobilisation Buildup / Magnitude of Non-Damaging Ailments: INC at value x w_k on the main
#     (exact for the mean, as damage is linear in the increased sum; the ailments' magnitude: PoB's EnemyShockMagnitude /
#     EnemyChillMagnitude / EnemyFreezeBuildup, its own map of "magnitude of non-damaging ailments", ModParser 820);
#   Lucky: PoB's LuckyHitsChance BASE at the summed chance x w_k on the main's Hits (linear in the chance up to PoB's
#     100 cap);
#   Surpassing rearm: trap k goes off 1 + (R + p_k) / 100 times where R is the main's own rearm sum (bridge
#     hazardRearmSum; 0 when PoB has none); the rearmed Trigger isn't one "Triggered by breaking Stealth" (no bonus on
#     it). DPS MORE (1 + sum_k w_k p_k / 100) / (1 + R / 100) (the boss staying on the trap through the re-arm time:
#     traps.py's reading, LOW).
# Not counted (labelled): other Trap skills of the same sequence (only the main's traps: an UNDERCOUNT); the use regained
# on entering Stealth; Immobilisation Buildup and the ailments' magnitude move the boss's state only through PoB's own
# readers of those stats.
STEALTH_TRAP_ENTRY = "model-mechr31-stealth-trap-notables"
# (TRAIN195, beside U216; an UNDERCOUNT) The live tree starts these lines with a list bullet, and bridge.sourceLines gives them as
# they stand: the model never saw one there (its tests had the lines without it).
STEALTH_TRAP_LINE = re.compile(r"^(?:\u2022\s*)?(First|Second|Third) Trap: (.+)$", re.I)
STEALTH_TRAP_ORDER = {"first": 1, "second": 2, "third": 3}
STEALTH_TRAP_BONUS = (  # (pattern on the text after "<Nth> Trap: ", kind)
    (re.compile(r"^(\d+(?:\.\d+)?)% increased Damage$", re.I), "damage"),
    (re.compile(r"^(\d+(?:\.\d+)?)% increased Immobilisation Buildup$", re.I), "immobilise"),
    (re.compile(r"^(\d+(?:\.\d+)?)% increased Magnitude of Non-Damaging Ailments$", re.I), "ailments"),
    (re.compile(r"^\+?(\d+(?:\.\d+)?)% Surpassing chance to Rearm$", re.I), "rearm"),
    (re.compile(r"^(\d+(?:\.\d+)?)% chance for Damage with Hits to be Lucky$", re.I), "lucky"),
)
STEALTH_TRAP_LIMIT = 5.0  # (KeywordPopups Trap: "Your Trap Limit is 5"; GEMR20's TRAP_LIMIT)


def stealth_trap_bonuses(texts) -> dict[tuple[int, str], float]:
    """{(order 1-3, kind): summed value} from the build's "<First|Second|Third> Trap: ..." lines (see above)."""
    out: dict[tuple[int, str], float] = {}
    for t in texts or ():
        m = STEALTH_TRAP_LINE.match(str(t or "").strip())
        if not m:
            continue
        for pattern, kind in STEALTH_TRAP_BONUS:
            if b := pattern.match(m.group(2).strip()):
                key = (STEALTH_TRAP_ORDER[m.group(1).lower()], kind)
                out[key] = out.get(key, 0.0) + float(b.group(1))
                break
    return out


def stealth_trap_sequence(uses: float, entries: float, limit: float, stored: float) -> tuple[float, float]:
    """(traps a sequence N, share of throws in a sequence S): GEMR20's chain_reaction_factor's N and S (above)."""
    if uses <= 0 or entries <= 0:
        return 0.0, 0.0
    n = max(1.0, min(max(limit, 1.0), max(stored, 1.0), uses / entries))
    return n, min(1.0, n * entries / uses)


def stealth_trap_notables(texts, name: str, uses: float, entries: float, entries_how: str, limit: float,
                          stored: float, rearm: float = 0.0) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the "Traps Triggered by breaking Stealth" notables' bonuses on the main Trap skill `name` (see
    above). `uses` its throws a second at its share, `entries` Stealth entries a second, `rearm` its own rearm sum %."""
    bonus = stealth_trap_bonuses(texts)
    if not bonus or not rules10.on():
        return [], []
    label = f"{name}: Traps Triggered by breaking Stealth (order bonuses)*"
    lines = ", ".join(f"trap {k} {kind} {v:g}" for (k, kind), v in sorted(bonus.items()))
    n, share = stealth_trap_sequence(uses, entries, limit, stored)
    if n <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": STEALTH_TRAP_ENTRY,
                     "basis": (f"the build enters no Stealth (no Shroud, Duplicity, Assassin entry or Curtain Call at "
                               f"its own rate) or doesn't throw {name}, so no trap is Triggered by breaking Stealth: 0 "
                               f"({lines})"),
                     "play": f"These pay only when you throw {name} in Stealth and then break it: add a Stealth skill"}]
    w = {k: (share / n if n >= k else 0.0) for k in (1, 2, 3)}
    mods: list[dict] = []
    total = lambda kind: sum(v * w[k] for (k, kd), v in bonus.items() if kd == kind)
    if (d := total("damage")) > 0:
        mods.append(raw_mod("Damage", "INC", d, name, tag=STEALTH_TRAP_ENTRY))
    if (d := total("immobilise")) > 0:
        mods.append(raw_mod("EnemyImmobilisationBuildup", "INC", d, name, tag=STEALTH_TRAP_ENTRY))
    if (d := total("ailments")) > 0:
        mods += [raw_mod(stat, "INC", d, name, tag=STEALTH_TRAP_ENTRY)
                 for stat in ("EnemyShockMagnitude", "EnemyChillMagnitude", "EnemyFreezeBuildup")]
    if (d := total("lucky")) > 0:
        mods.append(raw_mod("LuckyHitsChance", "BASE", d, name, tag=STEALTH_TRAP_ENTRY, hit_only=True))
    rearm_more = 1.0
    if (d := total("rearm")) > 0:
        rearm_more = (1 + max(rearm, 0.0) / 100 + d / 100) / (1 + max(rearm, 0.0) / 100)
        mods.append(raw_mod("DPS", "MORE", 100 * (rearm_more - 1), name, tag=STEALTH_TRAP_ENTRY))
    parts = [f"{kind} +{total(kind):.2f}{'%' if kind != 'rearm' else '% rearm'} on average"
             for kind in ("damage", "immobilise", "ailments", "lucky", "rearm") if total(kind) > 0]
    return mods, [{"label": label, "value": "; ".join(parts) + (f" (x{rearm_more:.3f} DPS)" if rearm_more > 1 else ""),
                   "confidence": "MEDIUM-LOW", "entry": STEALTH_TRAP_ENTRY,
                   "basis": (f"Stealth entries {entries:.3f}/s ({entries_how}); {name} {uses:.3f} throws/s, {stored:g} "
                             f"stored uses (cooldowns don't recover in Stealth), Trap Limit {limit:g}: {n:.2f} traps a "
                             f"sequence, {share:.0%} of throws in one; trap k is {share / n:.1%} of throws (k <= "
                             f"{min(n, 3):.0f}); its bonus on its own Trigger only ({lines}); own rearm {rearm:g}% (the "
                             "rearmed Trigger carries no bonus). PoB parses none of these lines (POE2T32232). Not "
                             "counted: other Trap skills in the same sequence (an UNDERCOUNT), the use regained on "
                             "entering Stealth"),
                   "play": (f"Throw {name}'s stored uses while in Stealth, then break it: the first {min(n, 3):.0f} "
                            "go off in order with these bonuses. Without the sequence: none of them")}]


# --- Entering Stealth: Traps regain a Cooldown Use (MECHR37; RESEARCH127 E1; MECHR31 / 36's named rest, an UNDERCOUNT) ---
# KeywordPopups Trap (104, game-27491293): "Traps will not Trigger while you are in Stealth, but throwing a Trap does not
# break Stealth. Entering Stealth causes Traps to regain a cooldown use"; Stealth (1098): cooldowns don't recover while
# in Stealth. Nothing read it (checked: git grep "regain" / "Cooldown Use" over builder / engine / ledger on mech-r1:
# MECHR31's stealth_trap_notables names it "not counted"; traps.scrap_model is Ordnance's bypass, a separate source).
# Stored uses recharge ONE at a time (RESEARCH127 E1, MEDIUM-HIGH), so "+N Cooldown Use" adds no sustained throws of its
# own (its opening stock is fight_ramp's RAMP5 burst, PoB's StoredUses); a regained use is a throw the cooldown didn't
# give, taken at once by a cooldown-bound trap main (its uses are spent as they come, so the regain is never lost to a
# full stock). Read: the main's throws a second = min(its uncapped use rate (conditions.one_use_rate: one throw's
# time), PoB's cooldown-capped Speed + E x (1 - t / C)), E the build's own Stealth entries a second (stealth.ambush_model's
# build.stealth_entries: Shroud, Duplicity, the Assassin's entries, Curtain Call, at their own rates), t one throw's time
# (the throw made in Stealth; the cooldown paused meanwhile: t / C of a use lost a entry), C its cooldown. As a DPS MORE
# on the main (its throws). A trap main its cooldown doesn't bind (PoB's Speed at its use rate): x1 (no throw is
# waiting on a use). No Stealth source: 0, with the play row. Not counted (named): side Trap skills' regained uses;
# Catalytic Trigger's "N% chance per Ailment on Enemies you kill to gain a Cooldown use of your Traps" (kills: since
# MISSING6's U118 in missing6.catalytic_trigger, on top of this one's throws); Rending Dash's (the unique's) "Recovers a Cooldown Use after causing a total of N
# Wind Blades to activate" (not a trap: read since MECHR38 in wind_blade_model, WIND_BLADE_REFILL_STAT).
STEALTH_REGAIN_ENTRY = "model-mechr37-stealth-trap-regain"


# (MECHR41, RESEARCH128 F1(a) HIGH, an OVERCOUNT) The cooldown is paused for the WHOLE time in Stealth, not one throw's:
# KeywordPopups Stealth (1098, game-27491293) "Skill Cooldowns do not recover while in Stealth, though Traps regain one
# cooldown use upon entering Stealth"; "Dealing or taking Hit damage or using a Skill also breaks Stealth, including if
# your Minions or Totems Hit an enemy. Traps and Marks are exceptions which do not break Stealth, and Traps will not be
# Triggered by enemies while you are in Stealth". So a Trap main's Stealth lasts its throws made in it (stealth_trap_time:
# the regained use, plus the stored uses the "Traps Triggered by breaking Stealth" sequence banks: stealth_trap_sequence's
# N) and then the wait for whatever breaks it: none when the build has a skill that breaks it (the player uses it at
# once: stealth_breaker), else the boss's next landing Hit (duplicity.boss_hit_rate, the boss preset's cadence). The
# pause reaches EVERY cooldown skill (stealth_cooldown_pause: the Stealth share of the fight S = E x T as a global
# Cooldown Recovery MORE -100 S, Shadowstep's TicksCooldownInStealth given it back), and this regain then adds a whole use
# an entry over PoB's cut rate (`held`: the S PoB holds from the last round, taken back out of its Speed).
def stealth_trap_regain(name: str, trap: bool, row: dict, entries: float, entries_how: str,
                        seconds: float | None = None, seconds_how: str = "", held: float = 0.0,
                        paused: bool = False) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the Cooldown Use a Trap main regains on each Stealth entry (see above). `row`: the main's useRates
    row (speed: PoB's cooldown-capped Speed; castRate; cooldown), `entries` Stealth entries a second, `seconds` the time
    in Stealth an entry (stealth_trap_time; None: one throw's), `held` the Stealth share PoB's Cooldown Recovery holds
    (stealth_cooldown_pause's mod from the last round, already in `speed`), `paused`: that mod is applied this round
    too (PoB's Speed then raw x (1 - share): the factor is over that; else over `speed`, MECHR37's reading)."""
    from builder.search import conditions

    if not trap or not rules10.on():
        return [], []
    label = f"{name}: a Cooldown Use regained on entering Stealth*"
    cooldown, speed = number(row.get("cooldown")), number(row.get("speed"))
    uncapped = conditions.one_use_rate(row)
    if entries <= 0:
        return [], [{"label": label, "value": "x1.000", "confidence": "MEDIUM", "entry": STEALTH_REGAIN_ENTRY,
                     "basis": "the build enters no Stealth (no Shroud, Duplicity, Assassin entry or Curtain Call at its "
                              "own rate): 0",
                     "play": f"Entering Stealth gives {name} a Cooldown Use back: a Stealth skill adds throws past its "
                             "cooldown. Without one x1.000"}]
    held = min(max(float(held or 0.0), 0.0), 0.95)
    raw = speed / (1 - held) if speed > 0 else 0.0
    if cooldown <= 0 or speed <= 0 or uncapped <= raw * (1 + 1e-6):
        return [], [{"label": label, "value": "x1.000", "confidence": "MEDIUM", "entry": STEALTH_REGAIN_ENTRY,
                     "basis": (f"{name}'s cooldown doesn't hold its throws back ({speed:.3f}/s, its use rate "
                               f"{uncapped:.3f}/s, cooldown {cooldown:g} s): a regained use adds no throw")}]
    t = 1.0 / uncapped if seconds is None else max(float(seconds), 0.0)
    share = min(1.0, entries * t)
    new = min(uncapped, raw * (1 - share) + entries)
    base = raw * (1 - share) if paused else speed
    k = new / base
    return ([raw_mod("DPS", "MORE", 100 * (k - 1), name, tag=STEALTH_REGAIN_ENTRY)] if abs(k - 1) > 1e-9 else []), [{
        "label": label, "value": f"x{k:.3f} throws", "confidence": "MEDIUM-LOW", "entry": STEALTH_REGAIN_ENTRY,
        "basis": (f"Stealth entries {entries:.3f}/s ({entries_how}), each a Cooldown Use back (KeywordPopups Trap); "
                  f"the cooldown paused the whole {t:.2f} s in Stealth an entry ({seconds_how or 'one throw'}; "
                  f"KeywordPopups Stealth, RESEARCH128 F1(a)): {share:.1%} of the fight, so {raw:.3f} -> "
                  f"{raw * (1 - share):.3f} throws/s off the cooldown, + {entries:.3f} regained = {new:.3f}/s over "
                  f"{'the paused' if paused else 'PoB'}'s {base:.3f}/s (its use rate {uncapped:.3f}/s caps it; cooldown {cooldown:g} s, recharged one use at "
                  f"a time: RESEARCH127 E1). Extra Cooldown Uses add a burst only (the opening stock); side traps not "
                  f"counted"),
        "play": (f"Throw {name} as soon as you enter Stealth, then break it: each entry gives a Cooldown Use back. "
                 f"Without Stealth: {raw:.3f} throws/s; with it {new:.3f}/s")}]


# --- How long a Trap main's Stealth lasts, and the pause on every cooldown (MECHR41; RESEARCH128 F1(a), an OVERCOUNT) ---
# See stealth_trap_regain's note. Breakers (KeywordPopups Stealth): using a Skill, dealing or taking Hit damage, a
# Minion's or Totem's Hit; not Traps, Marks, or a skill PoB types DoesNotBreakStealth (the 1.0 overlay: Parry, Blink,
# Shadowstep, Curtain Call, Into the Shadows, the Load Ammunition skills, ...). Persistent, Triggered and Stealth-granting
# skills aren't counted as a press that breaks it (a Triggered one's Hit would: UNVERIFIED when it lands, not counted).
# Not counted (named): a Channelling skill that "does not break Stealth until channelling ends" (Snipe, Perfect Draw:
# their channel time would add to the pause; an OVERCOUNT where such a build enters Stealth, size UNVERIFIED); the boss
# detecting you (unique monsters' "extremely large Detection Ranges": a game-decided time, no data; it only shortens a
# wait with no breaker); a non-Trap main (its next use breaks Stealth at once: no pause beyond the gap, 0); side Trap skills
# thrown in Stealth; totem-used skills' cooldowns (whether the totem's cooldown pauses with you: UNVERIFIED, cut with the rest).
STEALTH_PAUSE_ENTRY = "model-mechr41-stealth-cooldown-pause"
STEALTH_NO_BREAK = frozenset({"ThrowsTrap", "Trapped", "TriggeredByTrap", "Mark", "DoesNotBreakStealth", "Persistent",
                              "Triggered", "GrantsStealth", "Aura", "Meta"})
TICKS_IN_STEALTH = "TicksCooldownInStealth"  # (read by type, any skill; the 1.0 overlay types ShadowstepPlayer so, and the
# stat skill_ticks_cooldown_in_stealth has no carrier in Mods / PassiveSkills / stat sets: RESEARCH128 F1(a); poe2db not
# checked: a source this misses is cut with the rest, an OVERCOUNT of the pause, UNVERIFIED)


def stealth_breaker(skills: list[tuple[str, list[str], bool]]) -> str | None:
    """The first of the build's other enabled skills [(name, PoB skill types, minion)] that breaks Stealth when used (a
    minion's Hit breaks it too), or None (see above)."""
    for name, types, minion in skills or ():
        kinds = set(types or ())
        if minion or (kinds and not kinds & STEALTH_NO_BREAK):
            return name
    return None


def stealth_trap_time(throws: float, throw_time: float, breaker: str | None, boss_hits: float,
                      boss_how: str = "") -> tuple[float, str]:
    """(seconds in Stealth an entry, how) for a Trap main: `throws` made in it x `throw_time`, then broken at once by
    `breaker` (a skill the build uses), else after the boss's next landing Hit (`boss_hits` a second; 0: no wait read)."""
    n, t = max(float(throws), 1.0), max(float(throw_time), 0.0)
    own = n * t
    how = f"{n:.2f} throw{'s' if n != 1 else ''} x {t:.2f} s"
    if breaker:
        return own, f"{how}, then broken by using {breaker}"
    if boss_hits > 0:
        return own + 1 / boss_hits, (f"{how}, then {1 / boss_hits:.2f} s for the boss's next landing Hit to break it "
                                     f"(no skill in the build breaks it: {boss_how})")
    return own, (f"{how}; no skill in the build breaks it and no boss Hit read (detection not modelled: the wait "
                 f"UNVERIFIED, not counted)")


def stealth_cooldown_pause(entries: float, seconds: float, how: str, ticking: list[str]
                           ) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, share): every cooldown recovers only outside Stealth, `entries` a second x `seconds` each of the fight
    (see above): Cooldown Recovery MORE -100 x share on all skills, given back to the `ticking` ones
    (TicksCooldownInStealth)."""
    if not rules10.on() or entries <= 0 or seconds <= 0:
        return [], [], 0.0
    share = min(entries * seconds, 0.95)
    mods = [raw_mod("CooldownRecovery", "MORE", -100 * share, tag=STEALTH_PAUSE_ENTRY)]
    mods += [raw_mod("CooldownRecovery", "MORE", 100 * (1 / (1 - share) - 1), name, tag=STEALTH_PAUSE_ENTRY)
             for name in dict.fromkeys(ticking or ())]
    return mods, [{
        "label": "Skill Cooldowns paused in Stealth*", "value": f"x{1 - share:.3f} recovery",
        "confidence": "MEDIUM-LOW", "entry": STEALTH_PAUSE_ENTRY,
        "basis": (f"Stealth entries {entries:.3f}/s x {seconds:.2f} s in Stealth each ({how}) = {share:.1%} of the fight "
                  f"with no cooldown recovering (KeywordPopups Stealth; RESEARCH128 F1(a) HIGH): every cooldown skill's "
                  f"Cooldown Recovery x{1 - share:.3f}"
                  + (f", except {', '.join(dict.fromkeys(ticking))} (TicksCooldownInStealth)" if ticking else "")),
        "play": ("Break Stealth as soon as your traps are down (use any other skill): every second in Stealth stops all "
                 f"your cooldowns. Without Stealth: x1.000; with it x{1 - share:.3f}")}], share


# --- "N% increased Spell Damage while wielding a Martial Weapon" (MECHR31; MECHR26's unread row 42, an UNDERCOUNT) -----
# 1.0 tree: Spell Damage with Martial Weapons (small, 15%), Conjurer's Catalyst (30%), Spellblade (40%)
# (statmap_tree10_special, spell_damage_+%_while_wielding_martial_weapon). PoB has no pattern for it (checked: ModParser
# "martial weapon": only two other lines) and moves nothing (POE2T32236, Spark: 23.70 both ways; the plain "40% increased
# Spell Damage" 33.09); nothing read it (checked: git grep -i "martial weapon" over builder / engine on mech-r1: gear's
# dual-wield / Feral rules, alloys, essences, flasks' grenades only; gem-10 / parse-3 not searched: UNVERIFIED there).
# KeywordPopups MartialWeapon (game-27464856 row 228): "Axes, Bows, Claws, Crossbows, Daggers, Flails, Maces,
# Quarterstaves, Spears, Swords, Talismans and Traps are Martial Weapons". Read: PoB's own "N% increased Spell Damage"
# while Weapon 1 or Weapon 2 is one of those (a Quarterstaff is PoB's Staff with sub-type Warstaff; a caster Staff,
# Wand, Sceptre, Focus, Shield or Quiver is not). The weapon swap isn't read (named).
MARTIAL_SPELL_LINE = re.compile(r"^(\d+(?:\.\d+)?)% increased Spell Damage while wielding a Martial Weapon$", re.I)
MARTIAL_TYPES = frozenset({"One Hand Axe", "Two Hand Axe", "Bow", "Claw", "Crossbow", "Dagger", "Flail", "One Hand Mace",
                           "Two Hand Mace", "Spear", "One Hand Sword", "Two Hand Sword", "Talisman", "TrapTool"})
MARTIAL_SPELL_ENTRY = "model-mechr31-martial-spell-damage"


def martial_weapon(item_type: str | None, sub_type: str | None) -> bool:
    """A Martial Weapon by its PoB type (KeywordPopups MartialWeapon; a Quarterstaff: Staff / Warstaff)."""
    return item_type in MARTIAL_TYPES or (item_type == "Staff" and sub_type == "Warstaff")


def martial_spell_mods(texts, weapons) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the build's "N% increased Spell Damage while wielding a Martial Weapon" as PoB's plain Spell Damage
    line when any of `weapons` [(type, sub_type)] (Weapon 1 / Weapon 2) is a Martial Weapon (see above)."""
    from builder.search import models

    value = sum(float(m.group(1)) for t in texts or () if (m := MARTIAL_SPELL_LINE.match(str(t or "").strip())))
    if value <= 0:
        return [], []
    held = [t for t, s in weapons or () if martial_weapon(t, s)]
    label = f"{value:g}% increased Spell Damage while wielding a Martial Weapon*"
    if not held:
        return [], [{"label": label, "value": 0, "confidence": "HIGH", "entry": MARTIAL_SPELL_ENTRY,
                     "basis": "no Martial Weapon in Weapon 1 / 2 (KeywordPopups MartialWeapon): 0"}]
    return [models.line("1% increased Spell Damage", value, tag=MARTIAL_SPELL_ENTRY)], [{
        "label": label, "value": f"+{value:g}%", "confidence": "HIGH", "entry": MARTIAL_SPELL_ENTRY,
        "basis": f"wielding {held[0]} (a Martial Weapon): PoB's own Spell Damage line, which PoB doesn't parse here "
                 "(POE2T32236)"}]


# --- "N% increased effect of Intimidate" (MECHR32; MECHR26's unread row 1384, an UNDERCOUNT) ---------------------------
# Crushing Fear 10% / Grandstanding 20%, the only carriers of base_intimidate_effect_+% (checked: every game-27491293
# table row with it).
# KeywordPopups Intimidate (game-27491293 row 284): "a Debuff that inflicts 10% increased damage taken and 10% reduced
# damage dealt". PoB holds exactly those two under the enemy's Intimidated condition (CalcSetup.lua 75-78) and has no
# effect scaling: the line half-parses and is dropped (POE2T32486: supported false). Read as the debuff's own 10s x N%:
# the boss's DamageTaken INC 10 x N / 100 and its Damage INC -10 x N / 100, under its Intimidated condition (the
# resolver's conditionEnemyIntimidated box at the build's own Intimidate uptime; no Intimidate source: 0). For Justice's
# "... inflicted by Boosted Skills" (row 1503) isn't this line: boosted_intimidate_mods below (MECHR33).
INTIMIDATE_EFFECT_LINE = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) effect of Intimidate$", re.I)
INTIMIDATE_BASE = 10.0  # (KeywordPopups Intimidate: 10% increased damage taken, 10% reduced damage dealt)
INTIMIDATE_EFFECT_ENTRY = "model-mechr32-intimidate-effect"


def intimidate_effect_mods(texts) -> tuple[list[dict], list[dict]]:
    """(mods, notes) "N% increased effect of Intimidate" as the debuff's own 10% / 10% scaled, under the boss's
    Intimidated condition."""
    from builder.search import models

    effect = 0.0
    for t in texts or ():
        if m := INTIMIDATE_EFFECT_LINE.match(str(t or "").strip()):
            effect += float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
    if not effect:
        return [], []
    extra = INTIMIDATE_BASE * effect / 100
    return [models.raw_mod("DamageTaken", "INC", extra, enemy=True, enemy_condition="Intimidated",
                           tag=INTIMIDATE_EFFECT_ENTRY),
            models.raw_mod("Damage", "INC", -extra, enemy=True, enemy_condition="Intimidated",
                           tag=INTIMIDATE_EFFECT_ENTRY)], [{
        "label": f"{effect:+g}% effect of Intimidate*",
        "value": f"{INTIMIDATE_BASE + extra:g}% / {INTIMIDATE_BASE + extra:g}%",
        "confidence": "MEDIUM", "entry": INTIMIDATE_EFFECT_ENTRY,
        "basis": (f"Intimidate's 10% increased damage taken and 10% reduced damage dealt (KeywordPopups) x "
                  f"{1 + effect / 100:g}: {INTIMIDATE_BASE + extra:g}% each while the boss is Intimidated (the "
                  "Intimidated box, at the build's "
                  "own Intimidate uptime; no Intimidate source: 0). PoB has no effect scaling for it"),
        "play": "Intimidate the boss to feed it: without an Intimidate source x1.00"}]


# --- For Justice: "N% increased effect of Intimidate inflicted by Boosted Skills" (MECHR33; MECHR26's unread row 1503,
# an UNDERCOUNT) ------------------------------------------------------------------------------------------------------
# PassiveSkills 4477 For Justice is the only carrier of effect_of_initimidate_applied_by_boosted_skills_+% (checked:
# every game-27491293 table row with the stat, scratch/mechr33/statrefs.py); the same notable holds "Boosted Skills have a
# 50% chance to Intimidate on hit". PoB parses neither (statmap_tree10_special "unmatched"). The extra effect counts only
# while the boss carries an Intimidate a Boosted Skill inflicted: the conditions resolver publishes that share
# (build.boosted_intimidate: the BOOSTED_SUBJECT Intimidate lines' own uptime, conditions._debuff_source at the main's
# Boosted share; a round behind). Read as the debuff's 10% / 10% x N% over that share: the boss's DamageTaken INC
# 10 x N / 100 x u_B and Damage INC -10 x N / 100 x u_B (an average over the fight, exact for these linear increases;
# a Boosted Intimidate taken to outrank a plain one while both hold, the stronger debuff: UNVERIFIED). Lower reading,
# named: an Intimidate a Boosted use inflicts through a generic "Intimidate on Hit" line is not counted Boosted (only the
# Boosted-subject lines are). No Boost source or no Boosted Intimidate: 0, said.
BOOSTED_INTIMIDATE_EFFECT = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) effect of Intimidate inflicted by "
                                       r"Boosted Skills$", re.I)
BOOSTED_INTIMIDATE_ENTRY = "model-mechr33-boosted-intimidate-effect"


def boosted_intimidate_mods(texts, boosted_up) -> tuple[list[dict], list[dict]]:
    """(mods, notes) For Justice's Boosted Intimidate effect at u_B, the share of the fight the boss carries a Boosted
    Skill's Intimidate (`boosted_up` = (u_B, how) from build.boosted_intimidate, or None)."""
    from builder.search import models

    effect = 0.0
    for t in texts or ():
        if m := BOOSTED_INTIMIDATE_EFFECT.match(str(t or "").strip()):
            effect += float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
    if not effect:
        return [], []
    up, how = boosted_up or (0.0, "the Boosted Intimidate uptime isn't read yet (a round behind): 0")
    up = min(max(float(up or 0.0), 0.0), 1.0)
    label = f"{effect:+g}% effect of Intimidate from Boosted Skills*"
    if up <= 0:
        return [], [{"label": label, "value": "x1.000", "confidence": "MEDIUM", "entry": BOOSTED_INTIMIDATE_ENTRY,
                     "basis": f"no Intimidate inflicted by a Boosted Skill ({how}): 0",
                     "play": "needs a Boost source for the main skill and a Boosted Intimidate (For Justice's own "
                             "chance): without one x1.000"}]
    extra = INTIMIDATE_BASE * effect / 100 * up
    return [models.raw_mod("DamageTaken", "INC", extra, enemy=True, tag=BOOSTED_INTIMIDATE_ENTRY),
            models.raw_mod("Damage", "INC", -extra, enemy=True, tag=BOOSTED_INTIMIDATE_ENTRY)], [{
        "label": label, "value": f"+{extra:.2f}% damage taken / -{extra:.2f}% damage dealt (fight average)",
        "confidence": "MEDIUM", "entry": BOOSTED_INTIMIDATE_ENTRY,
        "basis": (f"Intimidate's 10% / 10% (KeywordPopups) x {effect:+g}% while the boss carries a Boosted Skill's "
                  f"Intimidate, {up:.0%} of the fight ({how}). PoB parses none of it"),
        "play": f"Boost the main skill to feed it: without a Boosted Intimidate x1.000; here {up:.0%} of the fight"}]


# --- The Shade notables (MECHR33; MECHR26's unread rows 1505 / 1506, UNDERCOUNTS) ------------------------------------
# Both are the only carriers of their stats (checked: every game-27491293 table row with your_shades_are_spectral /
# enemies_in_2m_of_your_shades_are_haunted: PassiveSkills 4923 Veil Beyond Death, 4942 Whispers from the Dark); PoB has no
# Shade and no Haunted (checked: "haunt" over PoB's Modules and ModParser: none).
# - Veil Beyond Death "Your Shades are Spectral": KeywordPopups SpectralShade (1150) "Spectral Shades have 100% of Physical
#   damage converted to Chaos damage". A Shade's only damage is its Echo of your Ambushing Melee Attack (KeywordPopups
#   Shade 1108), the Shades' part of each Ambush stealth's build.ambush_hit "shade_each" (over a plain use) at the Ambush
#   share. The Echo's Physical part (PoB's PhysicalHitAverage over the summed type averages) meets the boss's Chaos
#   mitigation instead of its Physical: infiltrator.chaos_against_physical, as Spectral Impale reads it (A67-54): Chaos
#   (1 - the boss's Chaos resistance) x its Chaos damage taken against Physical (its Armour at one Shade's Echo hit,
#   PoB's 1 - A / (A + 10 x hit)) x its Physical damage taken (PoB's EffMult fields exist only in its CALCS mode, so
#   POE2T32493 / 32494 read none). The Echo's raw Physical hit: PoB's PhysicalHitAverage over the Ambush more (the
#   model's own, read back from the hit) and the Physical taken, PoB's Armour formula inverted, x one Shade's part
#   (shade_each / shades). The player's Armour / Chaos penetration isn't counted. Not a "more Damage" line: that grew
#   the hit itself, so PoB's Armour let more of it through (POE2T32499: 18.4% installed, Physical x1.32), its ailments
#   with it (POE2T32495: BleedDPS 197 -> 254). MECHR33 gave it as PoB's final DPS MORE (DpsMultiplier, CalcOffence 4065),
#   which still raises ailment stack potential (CalcOffence 5254) and Impale's hit rate (POE2T32500: TotalDPS x1.191,
#   BleedDPS x1.049): an OVERCOUNT on Bleed and Impale. (MECHR37, RESEARCH127 E7a, MEDIUM-HIGH: the Echo's hit, all
#   Chaos, has no Physical left, so it can't Bleed (KeywordPopups Bleeding 11: Physical hit damage) nor store a Physical
#   Impale.) Now: the hit change is an ADDED source following the main skill's TotalDPS (models.added_input, x the
#   factor: PoB's own hit DPS untouched, so no ailment or Impale lift), and the Echoes' Physical comes OUT of Bleed and
#   Impale: AilmentMagnitude MORE on the Bleed keyword and ImpaleEffect MORE (bridge LedgerImpaleEffect reads it),
#   both -(Echoes' share of a use's average Physical) = -share x shade_each / (1 + the Ambush more). The Echo's Chaos
#   may Poison: not counted (an UNDERCOUNT, small; the lower reading). Converted damage scales with Chaos and generic
#   modifiers, not Physical ones (RESEARCH127 E7a, HIGH, KeywordPopups Conversion 273). (MECHR38; MECHR37's RE-CHECK, an
#   OVER on a Physical build) the Echo's Chaos is re-scaled from PoB's Physical-scaled hit by (1 + Damage + Chaos
#   increased) / (1 + Damage + Physical increased), the main skill's sums as PoB applies them (bridge.mainDamageInc's
#   physical / chaos); typed MORE multipliers not re-scaled (named; the lower move). No sums read: x1, said. No Shade Echo: 0. Against a boss whose armour
#   cuts Physical less than its Chaos resistance cuts Chaos, it is a loss, said as such (the notable is then a choice).
# - Whispers from the Dark "Enemies within 2 metres of your Shades are Haunted": KeywordPopups Haunted (1139) "Damaging
#   Ailments inflicted on Haunted enemies deal 10% more damage over time" (BuffDefinitions 3628 Haunted:
#   damaging_ailment_effect_on_self_+%_final_from_haunted). A Shade stands where you stood (Shade: "Shades cannot move"),
#   so the boss is within 2 m of one when you fight within 2 m of it (PoB's enemyDistance, the conditions' choice; unset:
#   the melee 2 m) while one stands (stealth.shade_presence, build.ambush_hit "shade_up"). Given as 10% x that share more
#   AilmentMagnitude on Bleeding, Poison and Ignite (PoB PoE2 builds a damaging ailment from the hit and scales it by
#   AilmentMagnitude with its own keyword, CalcOffence 5204-5213 / 5353: a Damage mod doesn't reach it, POE2T32493; one
#   mod per keyword, so Shock / Chill magnitudes aren't touched). Minions' ailments not counted (the lower reading).
SPECTRAL_SHADES = re.compile(r"^Your Shades are Spectral$", re.I)
SHADE_HAUNTED = re.compile(r"^(?:Enemies|Targets) within (\d+(?:\.\d+)?) metres? of your Shades are Haunted$", re.I)
HAUNTED_MORE = 10.0  # (KeywordPopups Haunted 1139)
SHADE_FIELDS = ("PhysicalHitAverage", "FireHitAverage", "ColdHitAverage", "LightningHitAverage", "ChaosHitAverage",
                "TotalDPS")  # (MECHR37: the hit DPS the added Echo source follows; the sums read [:5])
DAMAGING_AILMENT_KEYWORDS = ("Bleed", "Poison", "Ignite")
SPECTRAL_ENTRY, SHADE_HAUNTED_ENTRY = "model-mechr33-spectral-shades", "model-mechr33-shade-haunted"


def spectral_shade_mods(texts, hit: dict | None, stats: dict, main_name: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes) Veil Beyond Death: the Shades' Echoes' Physical part at the boss's Chaos mitigation (see above).
    `hit`: stealth's build.ambush_hit; `stats`: SHADE_FIELDS of the main skill and the boss's "_chaos_resist",
    "_armour", "_chaos_taken", "_phys_taken" (PoB's config and enemyTaken)."""
    from builder.preview.infiltrator import chaos_against_physical
    from builder.search import models

    if not any(SPECTRAL_SHADES.match(str(t or "").strip()) for t in texts or ()):
        return [], []
    hit = hit or {}
    label = f"Spectral Shades (Veil Beyond Death)*"
    shade_each, rate = max(models.number(hit.get("shade_each")), 0.0), models.number(hit.get("rate"))
    uses = models.number(stats.get("_uses"))
    share = min(1.0, rate / uses) if uses > 0 else 0.0
    if shade_each <= 0 or share <= 0:
        return [], [{"label": label, "value": "x1.000", "confidence": "MEDIUM", "entry": SPECTRAL_ENTRY,
                     "basis": "no Shade Echoes your Ambushes (no Ambushing Melee Attack with a Shade in range): 0",
                     "play": "Ambush with a Melee Attack beside your Shades: without that x1.000"}]
    total = sum(max(models.number(stats.get(f)), 0.0) for f in SHADE_FIELDS[:5])
    phys = max(models.number(stats.get("PhysicalHitAverage")), 0.0)
    p = phys / total if total > 0 else 0.0
    armour, phys_taken = models.number(stats.get("_armour")), models.number(stats.get("_phys_taken")) or 1.0
    landed = phys / (1 + max(models.number(hit.get("more")), 0.0)) / phys_taken  # (one plain use's, after Armour)
    raw = (10 * landed + math.sqrt(100 * landed ** 2 + 40 * landed * armour)) / 20 if armour > 0 else landed
    echo_hit = raw * shade_each / max(models.number(hit.get("shades")), 1.0)  # (one Shade's Echo, before Armour)
    ce, pe = chaos_against_physical(models.number(stats.get("_chaos_resist")), models.number(stats.get("_chaos_taken"))
                                    or 1.0, armour, echo_hit)
    pe *= phys_taken
    r = ce / pe
    inc = stats.get("_damage_inc") or {}
    scale, scale_how = 1.0, "the Echo's Chaos at its Physical-scaled amount (no increased sums read)"
    if inc.get("found") and inc.get("physical") is not None and inc.get("chaos") is not None:
        ip, ic = models.number(inc.get("physical")), models.number(inc.get("chaos"))
        if 1 + ip / 100 > 0:
            scale = max(1 + ic / 100, 0.0) / (1 + ip / 100)
            scale_how = (f"the Echo's Chaos scaled by Chaos + generic increases ({ic:+.0f}%), not Physical ones "
                         f"({ip:+.0f}%): x{scale:.3f} (RESEARCH127 E7, KeywordPopups Conversion)")
    delta = share * shade_each * p * (r * scale - 1)
    more = models.number(hit.get("more"))
    x = delta / (1 + more) if 1 + more > 0 else 0.0
    hit_dps = max(models.number(stats.get("TotalDPS")), 0.0)
    mods = [models.added_input("SpectralShades", x * hit_dps, field="TotalDPS", factor=x)] if abs(x) > 1e-9 else []
    # (MECHR37) the Echoes' Physical out of Bleed and Impale (their share of a use's average Physical hit)
    gone = min(max(share * shade_each / (1 + more), 0.0), 1.0) if 1 + more > 0 and p > 0 else 0.0
    if gone > 1e-9:
        mods += [models.raw_mod("AilmentMagnitude", "MORE", -100 * gone, main_name, keywords=["Bleed"],
                                tag=SPECTRAL_ENTRY),
                 models.raw_mod("ImpaleEffect", "MORE", -100 * gone, main_name, tag=SPECTRAL_ENTRY)]
    return mods, [{
        "label": label, "value": f"x{1 + x:.3f} on hits", "confidence": "MEDIUM-LOW", "entry": SPECTRAL_ENTRY,
        "chaos_scale": scale,  # (MECHR38)
        "basis": (f"the Shades' Echoes are {share * shade_each:.1%} of a use on average ({hit.get('how') or ''}); "
                  f"{p:.0%} of the hit is Physical, which as Chaos meets the boss's Chaos resistance and damage taken "
                  f"x{ce:.3f} instead of its Armour (at an Echo's {echo_hit:.0f} Physical) and Physical damage taken "
                  f"x{pe:.3f} (x{r:.2f}); {scale_how}; added beside PoB's hit DPS; the Echoes' Physical ({gone:.1%} "
                  f"of a use's) no longer Bleeds or Impales (all Chaos: RESEARCH127 E7a); their Chaos may Poison (not "
                  f"counted); your penetration not counted"),
        "play": ("Spectral Shades pay against armour: " if r > 1 else "Spectral Shades cost damage here (the boss's "
                 "Chaos resistance cuts more than its armour): ") + f"x{1 + x:.3f} on hits; Bleed and Impale x{1 - gone:.3f} (the "
                 "Echoes are all Chaos: they can't Bleed or Impale)"}]


def shade_haunted_mods(texts, hit: dict | None, distance: float | None) -> tuple[list[dict], list[dict]]:
    """(mods, notes) Whispers from the Dark: Haunted (10% more ailment damage over time) at the share of the fight a
    Shade stands within its radius of the boss (see above). `distance`: your distance from the boss in metres."""
    from builder.search import models
    from builder.search.conditions import MELEE_DISTANCE

    radius = max((float(m.group(1)) for t in texts or () if (m := SHADE_HAUNTED.match(str(t or "").strip()))),
                 default=0.0)
    if radius <= 0:
        return [], []
    label = f"Haunted near your Shades (Whispers from the Dark)*"
    up, how = (hit or {}).get("shade_up") or (0.0, "no Ambush model ran (no Stealth source or not an Attack main)")
    at = distance if distance and distance > 0 else MELEE_DISTANCE
    near = at <= radius
    u = min(max(models.number(up), 0.0), 1.0) if near else 0.0
    if u <= 0:
        return [], [{"label": label, "value": "x1.000", "confidence": "MEDIUM", "entry": SHADE_HAUNTED_ENTRY,
                     "basis": (f"you fight {at:g} m from the boss, beyond {radius:g} m of your Shades (they stand where "
                               "you stood): 0" if not near else f"no Shade stands ({how}): 0"),
                     "play": f"Make Shades and fight within {radius:g} m of the boss: without that x1.000"}]
    value = HAUNTED_MORE * u
    return [models.raw_mod("AilmentMagnitude", "MORE", value, keywords=[k], tag=SHADE_HAUNTED_ENTRY)
            for k in DAMAGING_AILMENT_KEYWORDS], [{
        "label": label, "value": f"+{value:.1f}% more ailment damage on average", "confidence": "MEDIUM-LOW",
        "entry": SHADE_HAUNTED_ENTRY,
        "basis": (f"Haunted's 10% more damage over time from Damaging Ailments (KeywordPopups) while a Shade stands "
                  f"within {radius:g} m of the boss: you fight {at:g} m away, and {how}. Minions' ailments not counted"),
        "play": f"Fight within {radius:g} m of the boss and keep a Shade standing: without one x1.000"}]


# (OLD1, U481; an UNDERCOUNT: nothing read it) The gloves' Bloodforged suffix "Inflict Haunted for 6 seconds on Blinding an enemy"
# (apply_haunted_for_x_ms_on_blind). Each Blind of yours puts Haunted on for its own seconds, longer than Blind's 4. The boss's Blinded
# share is the build's own (Build.enemy_shares, a round behind; no Blind source: 0). With b of the fight Blinded and Blinds that come at
# random, 1 - (1 - b)^(6 s / the Blind's seconds) of it is Haunted. The boss is Haunted once: the Shades' share is taken out, and
# missing11's Killstreak takes this one out. Minions' Ailments aren't counted (the lower reading).
BLIND_HAUNTED = re.compile(r"^Inflict Haunted for (\d+(?:\.\d+)?) seconds? on Blinding (?:an enemy|a target|enemies|targets)$", re.I)
BLIND_HAUNTED_ENTRY = "model-old1-blind-haunted"


def blind_haunted_mods(texts, blinded: float, shades: float = 0.0) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, the share of the fight it adds) of the gloves' line: `blinded` the boss's Blinded share, `shades` the share the
    Shades already keep the boss Haunted."""
    from builder.search import models
    from builder.search.conditions import BLOOD_LINES

    seconds = max((float(m.group(1)) for t in texts or () if (m := BLIND_HAUNTED.match(str(t or "").strip()))), default=0.0)
    if seconds <= 0 or not BLOOD_LINES:
        return [], [], 0.0
    label = "Haunted by your Blinds (the gloves' line)*"
    b = min(max(models.number(blinded), 0.0), 1.0)
    blind_for = models.BLIND_SECONDS * models.duration_scale(list(texts), "blind")
    up = (1 - (1 - b) ** max(seconds / blind_for, 0.0)) * (1 - min(max(models.number(shades), 0.0), 1.0)) if blind_for > 0 else 0.0
    if up <= 0:
        return [], [{"label": label, "value": "x1.000", "confidence": "MEDIUM", "entry": BLIND_HAUNTED_ENTRY,
                     "basis": "nothing in the build Blinds the boss" if b <= 0 else "the Shades keep the boss Haunted already",
                     "play": "Blind the boss to feed it: without a Blind x1.000"}], 0.0
    value = HAUNTED_MORE * up
    return [models.raw_mod("AilmentMagnitude", "MORE", value, keywords=[k], tag=BLIND_HAUNTED_ENTRY)
            for k in DAMAGING_AILMENT_KEYWORDS], [{
        "label": label, "value": f"+{value:.1f}% more ailment damage on average", "confidence": "MEDIUM", "entry": BLIND_HAUNTED_ENTRY,
        "basis": (f"Haunted's 10% more damage over time from Damaging Ailments (KeywordPopups) for {seconds:g} s from each Blind: the "
                  f"boss is Blinded {b:.0%} of the fight ({blind_for:g} s each), so Haunted {up:.0%}"
                  + (" beside your Shades'" if shades > 0 else "") + ". Minions' ailments not counted"),
        "play": f"Keep Blinding the boss: without a Blind x1.000; here Haunted {up:.0%} of the fight"}], up


# --- Goldshaper's Molten Gold (OLD1, U482; both ways: nothing read it) ------------------------------------------------------
# "Inflicts Molten Gold on Hit if you have Heavy Stunned a target in the past 10 seconds" (unique_goldshaper_apply_molten_gold_on_hit_
# if_heavy_stunned_an_enemy_in_past_10_seconds; poe2db Goldshaper). KeywordPopups MoltenGold (27643583): "a Debuff which lasts 8 seconds.
# Afflicted targets ... take 50% of Physical, Cold and Lightning Damage from hits as Fire Damage". A weapon's own line: the Hits of an
# Attack put it on. After a Heavy Stun of the boss it is there for the 10 s, and 8 s more from the last Hit in them; so 18 s from each,
# the Heavy Stuns the build's own (models.heavy_stun_rate; none: 0). What it does to a Hit is the bridge's (takenAsFire): a gain where
# his Fire Resistance, after your Exposure and penetration, cuts less than his Armour or other resistance, else a loss. Your penetration
# is taken to count for the part taken as Fire (MEDIUM). Your Minions' Hits are left out (an UNDERCOUNT or an OVERCOUNT as above).
MOLTEN_GOLD = re.compile(r"^Inflicts Molten Gold on Hit if you have Heavy Stunned a target in the past (\d+(?:\.\d+)?) seconds$", re.I)
MOLTEN_GOLD_ENTRY = "model-old1-molten-gold"
MOLTEN_SECONDS, MOLTEN_SHARE = 8.0, 50.0  # (KeywordPopups MoltenGold)


def molten_gold_mods(texts, main, stuns: tuple[float, str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes) of Goldshaper's line: `stuns` the build's Heavy Stuns of the boss a second, and how."""
    from builder.search import models

    past = max((float(m.group(1)) for t in texts or () if (m := MOLTEN_GOLD.match(str(t or "").strip()))), default=0.0)
    if past <= 0 or main is None:
        return [], []
    note = {"label": "Goldshaper's Molten Gold: Hits taken as Fire*", "entry": MOLTEN_GOLD_ENTRY, "confidence": "MEDIUM"}
    rate, how = max(models.number(stuns[0]), 0.0), stuns[1]
    if not main.attack or rate <= 0:
        why = f"{main.name} isn't an Attack, so it doesn't Hit with the weapon" if not main.attack else f"no Heavy Stun of the boss ({how})"
        return [], [{**note, "value": 0, "basis": f"{why}: 0", "play": "Heavy Stun the boss and keep hitting him with the weapon to put it on"}]
    up = min(1.0, rate * (past + MOLTEN_SECONDS))
    return [models.raw_mod("LedgerHitTakenAsFire", "BASE", MOLTEN_SHARE * up, main.name, tag=MOLTEN_GOLD_ENTRY)], [{
        **note, "value": f"{MOLTEN_SHARE:g}% of each Physical, Cold and Lightning Hit, {up:.0%} of the fight",
        "basis": (f"a Heavy Stun of the boss lets your Hits put it on for {past:g} s, and it lasts {MOLTEN_SECONDS:g} s more: {rate:.3f} "
                  f"Heavy Stuns a second ({how}), so {up:.0%} of the fight. That part meets his Fire Resistance instead of his Armour or "
                  "other resistance; your Minions' Hits not counted"),
        "play": "Lower his Fire Resistance (Exposure, a Curse, penetration): then Molten Gold pays, else it costs you damage"}]


# --- Might of the Ossuary: "Hits ignore Physical Damage Reduction of Pinned Enemy Monsters" (MECHR32; MECHR26's unread
# row 1763, an UNDERCOUNT for Pin builds against an armoured boss) ---------------------------------------------------------
# 1.0 tree notable (hits_ignore_enemy_monster_physical_damage_reduction_against_pinned_enemies; its only carrier, checked:
# every game-27491293 table row with the stat, scratch/mechr32/statrefs.py; poe2db not checked). No reader on mech-r1,
# parse-3, gem-10 or items-17 (git grep "Physical Damage Reduction of Pinned" / the stat / the node). Read as PoB's own
# ChanceToIgnoreEnemyPhysicalDamageReduction 100 on Hits while the boss is Pinned (the enemy's Pinned condition, which
# the resolver's conditionEnemyPinned box sets at the build's own Pin uptime and weighs by it; no Pin source: 0). PoB
# applies it as its own Bloodstalker / "Hits ignore enemy physical damage reduction" (CalcOffence 4304-4316).
OSSUARY_LINE = re.compile(r"^Hits ignore Physical Damage Reduction of Pinned (?:Enemy Monsters|Enemies|Targets)$", re.I)
OSSUARY_ENTRY = "model-mechr32-might-of-the-ossuary"


def ossuary_mods(texts) -> tuple[list[dict], list[dict]]:
    """(mods, notes) Might of the Ossuary's line as PoB's ignore-Physical-Damage-Reduction on Hits against a Pinned boss."""
    from builder.search import models

    if not any(OSSUARY_LINE.match(str(t or "").strip()) for t in texts or ()):
        return [], []
    return [models.raw_mod("ChanceToIgnoreEnemyPhysicalDamageReduction", "BASE", 100, hit_only=True,
                           enemy_condition="Pinned", tag=OSSUARY_ENTRY)], [{
        "label": "Might of the Ossuary: Hits ignore the Pinned boss's Physical Damage Reduction*", "value": "while Pinned",
        "confidence": "MEDIUM", "entry": OSSUARY_ENTRY,
        "basis": ("PoB's own ignore-Physical-Damage-Reduction on Hits, under the boss's Pinned condition: the Pinned box "
                  "weighs it by the build's own Pin uptime (no Pin source: 0)"),
        "play": "Pin the boss to feed it: without a Pin x1.00; with it, Physical Hits ignore its Armour while Pinned"}]


# --- Blistering Sandstorm: "N% increased Physical Damage per Blinded Enemy in your Presence" (MECHR31; MECHR26's unread
# row 665, an UNDERCOUNT) ------------------------------------------------------------------------------------------------
# 1.0 tree notable (statmap_tree10_special; physical_damage_+%_per_blind_enemy_in_your_presence). PoB half-parses it and
# moves nothing (screen POE2T32241: unsupported, one mod, no change); no reader (checked: git grep -i "Blinded Enemy in
# your Presence|per_blind_enemy" over builder / engine on mech-r1, only a parse1 ledger note; gem-10 / parse-3 not
# searched: UNVERIFIED there). On a lone boss the count is 1 while the boss is Blinded and stands in your Presence, so the
# line is PoB's own "N% increased Physical Damage against Blinded Enemies" (ModParser's "against blinded enemies" tag:
# the enemy's Blinded condition, which the resolver sets at the build's own Blind uptime; no Blind source: 0) while the
# fight distance is within your Presence (PoB's PresenceRadius); beyond it 0, a note. Adds (a pack) aren't counted.
BLINDED_PRESENCE = re.compile(r"^(\d+(?:\.\d+)?)% increased Physical Damage per Blinded Enemy in your Presence$", re.I)
BLINDED_PRESENCE_ENTRY = "model-mechr31-blinded-in-presence"


def blinded_presence_mods(texts, metres: float, presence: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes): BLINDED_PRESENCE lines on the lone boss (see above). `metres` the fight distance, `presence` PoB's
    Presence radius in metres."""
    from builder.search import models

    value = sum(float(m.group(1)) for t in texts or () if (m := BLINDED_PRESENCE.match(str(t or "").strip())))
    if value <= 0:
        return [], []
    label = f"{value:g}% increased Physical Damage per Blinded Enemy in your Presence*"
    if presence <= 0 or metres > presence:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": BLINDED_PRESENCE_ENTRY,
                     "basis": f"the boss stands {metres:g} m away, outside your {presence:g} m Presence: 0"}]
    return [models.line("1% increased Physical Damage against Blinded Enemies", value, tag=BLINDED_PRESENCE_ENTRY)], [{
        "label": label, "value": f"+{value:g}% while the boss is Blinded", "confidence": "MEDIUM",
        "entry": BLINDED_PRESENCE_ENTRY,
        "basis": (f"one enemy, the boss, {metres:g} m away within your {presence:g} m Presence: PoB's 'against Blinded "
                  "Enemies' line, weighed by the resolver's Blinded uptime (no Blind source: 0). Adds not counted")}]


# --- Shield Skill damage: "N% increased Damage with Shield Skills" (Colossal Shield and the tree's small nodes) and
# Mighty Tower's "N% increased Damage with Shield Skills per 2% Chance to Block Attack Damage" (MECHR31; MECHR26's
# unread rows 582 / 583, an UNDERCOUNT for shield-skill builds) -----------------------------------------------------------
# PoB parses neither (screen POE2T32249, Shield Charge: unsupported, nothing moves); nothing reads them (checked: git grep
# -i "Damage with Shield Skills|with_shield_skills" over builder/search, builder/preview and engine on mech-r1, gem-10,
# parse-3, items-17 and main, 18 Dec: no hit; poe2db not checked: UNVERIFIED there). A Shield Skill: no KeywordPopups
# entry (checked: "shield" in KeywordPopups game-27464856: Shields / Energy Shield only); PoB's own word for them is the
# RequiresShield skill type (ModParser "cannot use shield skills" = SkillType.RequiresShield), carried by Shield Charge,
# Shield Wall, Resonating Shield ... So: Damage INC on every enabled skill of the build with RequiresShield; Mighty
# Tower's per 2% at PoB's Attack Block chance (BlockChance), floor(block / 2) x N.
# (MECHR42, a DOUBLE MODEL on the tree: OVER) The ledger's tree10-c tread3-shield-skill-damage rewrites the TREE's line
# to "if:TreadShieldSkillMain N% increased Damage" (build-wide while the MAIN is a Shield Skill; an `if:` line applies on
# passives only, never items). So with a Shield Skill main both counted a tree line (MECHR31's "nothing reads them"
# grepped "with_shield_skills" / the line's words, not the ledger's entries). A tree line the ledger rewrites is left to
# it while its condition holds (`main` among the Shield Skills); item lines, and every line beside a non-Shield main
# (the ledger off: a side Shield Skill's own credit), stay read here.
SHIELD_SKILL_DAMAGE = re.compile(r"^(\d+(?:\.\d+)?)% increased Damage with Shield Skills$", re.I)
SHIELD_SKILL_PER_BLOCK = re.compile(r"^(\d+(?:\.\d+)?)% increased Damage with Shield Skills per 2% Chance to Block Attack "
                                    r"Damage$", re.I)
SHIELD_SKILL_ENTRY = "model-mechr31-shield-skill-damage"


def shield_skill_mods(texts, shield_skills, block: float, tree_texts=(), main: str | None = None
                      ) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the Shield Skill damage lines (see above) on each of `shield_skills` (names with RequiresShield);
    `block` PoB's Attack Block chance %; `tree_texts` the passive tree's lines among `texts` and `main` the main skill's
    name (MECHR42: a tree line the ledger rewrites is left to it while the main is a Shield Skill)."""
    from builder import ledger

    texts = [str(t or "").strip() for t in texts or ()]
    left = 0
    if main is not None and main in set(shield_skills or ()):
        for t in (str(x or "").strip() for x in tree_texts or ()):
            if ((SHIELD_SKILL_DAMAGE.match(t) or SHIELD_SKILL_PER_BLOCK.match(t)) and ledger.translate(t, tree=True)
                    and t in texts):
                texts.remove(t)
                left += 1
    flat = sum(float(m.group(1)) for t in texts or () if (m := SHIELD_SKILL_DAMAGE.match(str(t or "").strip())))
    per = sum(float(m.group(1)) for t in texts or () if (m := SHIELD_SKILL_PER_BLOCK.match(str(t or "").strip())))
    if flat <= 0 and per <= 0:
        if not left:
            return [], []
        return [], [{"label": "Damage with Shield Skills (tree lines PoB doesn't parse)*", "value": 0,
                     "confidence": "HIGH", "entry": SHIELD_SKILL_ENTRY,
                     "basis": (f"{left} tree line(s) read by the ledger's tread3-shield-skill-damage (the main is a "
                               "Shield Skill): one reader, 0 here (MECHR42)")}]
    steps = int(max(block, 0.0) // 2)
    total = flat + per * steps
    label = "Damage with Shield Skills (tree lines PoB doesn't parse)*"
    names = sorted(set(shield_skills or ()))
    if not names:
        return [], [{"label": label, "value": 0, "confidence": "HIGH", "entry": SHIELD_SKILL_ENTRY,
                     "basis": "no Shield Skill (PoB's RequiresShield type) in the build: 0"}]
    mods = [raw_mod("Damage", "INC", total, name, tag=SHIELD_SKILL_ENTRY) for name in names if total > 0]
    return mods, [{"label": label, "value": f"+{total:g}% on {', '.join(names)}", "confidence": "MEDIUM",
                   "entry": SHIELD_SKILL_ENTRY,
                   "basis": (f"{flat:g}% flat" + (f" + {per:g}% x {steps} (Attack Block {block:g}%, per full 2%)"
                                                  if per > 0 else "")
                             + "; Shield Skills = PoB's RequiresShield type (no game keyword)")}]


# --- Shredding Force: "N% increased Critical Damage Bonus for each Enemy you've Pinned in the past 8 seconds, up to M%"
# (MECHR31; MECHR26's unread row 628, an UNDERCOUNT) ------------------------------------------------------------------
# PoB half-parses it and moves nothing (screen POE2T32248); no reader (checked: git grep "Pinned in the past|Enemy you've
# Pinned|per_enemy_pinned" over builder/search on mech-r1 and gem-10 (only statmap tables); parse-3 not searched:
# UNVERIFIED there). On a lone boss the count is 1 while the boss was Pinned in the past 8 s: the share of the fight
# min(1, 8 x the build's Pins a second) (Conditions' build.pin_rate, the main skill's own Pins; regular Pins, MEDIUM; a
# round behind, as its other readers). No Pin: 0. Crit Damage Bonus INC at N x that share (the cap is above one enemy's).
SHREDDING_FORCE = re.compile(r"^(\d+(?:\.\d+)?)% increased Critical Damage Bonus for each Enemy you've Pinned in the past "
                             r"(\d+(?:\.\d+)?) seconds(?:, up to (\d+(?:\.\d+)?)%)?$", re.I)
SHREDDING_ENTRY = "model-mechr31-shredding-force"


def shredding_force_mods(texts, pins_per_second: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes): SHREDDING_FORCE lines on the lone boss at the build's Pins a second (see above)."""
    total, notes, mods = 0.0, [], []
    for t in texts or ():
        if not (m := SHREDDING_FORCE.match(str(t or "").strip())):
            continue
        share = min(1.0, float(m.group(2)) * max(pins_per_second, 0.0))
        value = min(float(m.group(1)), float(m.group(3) or m.group(1))) * share
        total += value
        notes.append({"label": f"{m.group(1)}% Critical Damage Bonus per Enemy Pinned in the past {m.group(2)} s*",
                      "value": f"+{value:.1f}%", "confidence": "MEDIUM", "entry": SHREDDING_ENTRY,
                      "basis": (f"one enemy, the boss, Pinned in the past {m.group(2)} s {share:.0%} of the fight "
                                f"(your {pins_per_second:.3f} Pins a second; none: 0)")})
    if total > 0:
        mods.append(raw_mod("CritMultiplier", "INC", total, tag=SHREDDING_ENTRY))
    return mods, notes


# --- Kaom's Roar: "Your Warcries cause your Molten Fissures to Aftershock" (MECHR31; MECHR26's unread row 640, an
# UNDERCOUNT) -----------------------------------------------------------------------------------------------------------
# 1.0 tree notable Kaom's Roar (statmap_tree10_special; stat warcries_cause_molten_fissures_to_aftershock). PoB parses
# nothing (screen POE2T32241: unsupported, nothing moves); no reader (checked: git grep -i "Warcries cause|Molten
# Fissures to Aftershock|warcries_cause_molten" over builder / engine on mech-r1; gem-10 / parse-3 not searched:
# UNVERIFIED there). GEM68 / GEM69's models.molten_aftershock_model sets off every lying Fissure for each Slam use of
# the build (its makers' own excepted); with the line, each Warcry use of the build (at its own rate, as the Slams':
# the main's Speed, the search's chosen presses or its press scale; a triggered one at PoB's rate) is one more such use
# (Assumptions.molten_aftershock adds the Warcries to its Slam list). No Warcry: nothing (no flat rate).
KAOMS_ROAR = re.compile(r"^Your Warcries cause your Molten Fissures to Aftershock$", re.I)


# --- "Ambushing Strikes are Lunaris Boosted" (the 1.0 dagger implicit; an UNDERCOUNT where a Stealth source feeds the
# Ambushes) ---------------------------------------------------------------------------------------------------------
# 1.0 KeywordPopups LunarisBoost (export 27404403): "Lunaris Boosted Strikes: Convert 100% of their Physical damage to
# Cold damage; Inflict 100% increased Freeze buildup; Allow Freeze they inflict to be Consumed 1 additional time before
# being removed." KeywordPopups Ambushing: an Attack used in Stealth that breaks it. The share of the main Strike's uses
# that Ambush is stealth.ambush_model's (its Stealth sources at their own rates: Shroud, Duplicity, the Assassin's
# entries; no source = 0), published as build.ambush_share. On that share s: PhysicalDamageConvertToCold BASE 100 s and
# EnemyFreezeBuildup INC 100 s on the main skill (MEDIUM: PoB's conversion is linear in the share while the build's own
# conversions stay under 100%; past 100 PoB scales them all down, as the game does, so the mix is close, not exact). The
# extra Freeze consumption isn't counted (named: it feeds the consume models only). The Boost itself counts for the
# "Boosted Skills ..." lines (r10_models10.main_boosted_share reads build.ambush_share for it).
LUNARIS_AMBUSH = re.compile(r"^Ambushing Strikes are Lunaris Boosted$", re.I)
LUNARIS_CONVERT, LUNARIS_FREEZE = 100.0, 100.0
LUNARIS_ENTRY = "model-mechr1-lunaris-ambush"


def lunaris_line(texts) -> bool:
    return any(LUNARIS_AMBUSH.match(str(t or "").strip()) for t in texts or ())


def lunaris_ambush(texts: list[str], main_name: str | None, strike: bool, share: float,
                   how: str = "") -> tuple[list[dict], list[dict]]:
    """(MECHR1) Lunaris Boost's conversion and Freeze buildup on the main Strike at its Ambush share (see above)."""
    if not rules10.on() or not main_name or not lunaris_line(texts):
        return [], []
    s = min(max(float(share or 0.0), 0.0), 1.0) if strike else 0.0
    if s <= 0:
        return [], [{"label": f"{main_name}: Lunaris Boost on Ambushing Strikes*", "value": 0, "confidence": "MEDIUM",
                     "entry": LUNARIS_ENTRY,
                     "basis": ("the main skill isn't a Strike: 0" if not strike else
                               "no Ambush from the build's Stealth sources (Shroud, Duplicity, the Assassin's entries): "
                               "0, no flat rate"),
                     "play": "Ambush with a Strike from Stealth (Shroud) to Lunaris Boost it."}]
    return [raw_mod("PhysicalDamageConvertToCold", "BASE", LUNARIS_CONVERT * s, main_name, tag=LUNARIS_ENTRY),
            raw_mod("EnemyFreezeBuildup", "INC", LUNARIS_FREEZE * s, main_name, tag=LUNARIS_ENTRY)], [{
        "label": f"{main_name}: Lunaris Boost on Ambushing Strikes*", "value": f"{s:.0%} of uses",
        "confidence": "MEDIUM", "entry": LUNARIS_ENTRY,
        "basis": (f"{how or 'its Ambushes'}: those uses are Lunaris Boosted (KeywordPopups LunarisBoost, 1.0): 100% of "
                  f"their Physical converted to Cold and 100% increased Freeze buildup, given as {LUNARIS_CONVERT * s:.0f}% "
                  f"conversion and {LUNARIS_FREEZE * s:.0f}% increased buildup over all uses; the extra Freeze "
                  "consumption isn't counted"),
        "play": "Without Stealth: no Lunaris Boost; with it: every Ambushing Strike converts to Cold."}]


# --- (AUDIT97 A67-328) Tawhoa's Overgrowth's "Skills used by Overgrown Totems have:" block ----------------------------
# bridge.sourceLines gives each of a node's description lines as its own passive line, so the block's "Fissures Branch an
# additional time" (and its Splash / Aftershock lines) reached the player's own skills as bare lines. They belong to an
# Overgrown Totem's skills only: for the readers of the player's lines, every line of a source AFTER that header is left
# out (the header's own source only; other sources untouched).
OVERGROWN_HEADER = re.compile(r"^Skills used by Overgrown Totems have:?$", re.I)


def outside_overgrown(source_lines: list[dict]) -> list[str]:
    """The build's line texts without the lines that follow an Overgrown-Totem header in the same source (see above)."""
    out, held = [], set()
    for e in source_lines or []:
        text, source = str(e.get("text") or ""), e.get("source")
        if OVERGROWN_HEADER.match(text.strip()):
            held.add(source)
            continue
        if source in held:
            continue
        out.append(text)
    return out


# --- Wind Blades (1.0; nothing read them: an UNDERCOUNT for every build inflicting them) ------------------------------
# 1.0 KeywordPopups WindBlades (export 27404403): "a Debuff inflicted by Hits, which stores 20% of the Pre-mitigation
# Physical Hit damage of the Hit that inflicts it. A maximum of 10 Wind Blades can be on a target at once. Wind Blades on
# a target activate after a default 2 second delay, which is reset if any new Wind Blades are added. When activating,
# they deal unscalable Hit damage to the target equal to the stored damage, and are then removed."
# Inflicters (checked: every GrantedEffectStatSets / Mods / PassiveSkills use of the 20 wind_blade stat ids in game
# 27404403, 16 Dec): the Wind Blades support (apply_x_wind_blade_stacks_on_hit 1: read here on the main skill's group);
# Slicing Winds' buff on Sword Attacks (the same stat on its sets; its buff uptime is not read here: an UNDERCOUNT for a
# Slicing Winds build, named); Sand Disks (the Master at Arms' Maraketh node, UniqueSandDisksApplyWindBlades1: a separate
# skill's hits, not read); armour_and_evasion42_ (main hand; not on the 1.0 tree export); UniqueAdditionalWindBladeAgainst
# UniqueEnemies1 "+1 Wind Blade on Unique targets" (read: a boss is Unique). Consumers (Siege of Sands / Time, Rending
# Dash: "activate ... as though they stored N% more damage") are not read here (named: FOR their skill models).
# Model on the lone boss, the main skill's hits at r a second (PoB: TotalDPS / AverageHit), k blades a hit, each storing
# 20% of the hit's Physical (taken after the boss's mitigation as Impale's is: PoB's PhysicalHitAverage / CritAverage,
# MEDIUM; "unscalable": nothing of the build scales it again). Hits slower than one per 2 s: each hit's blades go off
# alone, 0.2 k P a hit. Faster: the blades pile up to 10 and go off 2 s after the last one added; READING (MEDIUM-LOW,
# RE-CHECK): at the cap a hit adds no blade, so it doesn't reset the delay: a cycle of 10 / (k r) + 2 s holds 10 blades.
# The other reading (a hit at the cap still resets the delay, so continuous hitting never sets them off) gives ~0: a row.
# Given to PoB as DPS MORE on the main skill (the blades' DPS over its hit DPS), a round's ratio.
WIND_BLADE_STORED, WIND_BLADE_MAX, WIND_BLADE_DELAY = 0.20, 10, 2.0
WIND_BLADE_STAT = "apply_x_wind_blade_stacks_on_hit"
WIND_BLADE_UNIQUE = re.compile(r"^Hits which inflict Wind Blades on Unique (?:targets|enemies) inflict \+(\d+) Wind "
                               r"Blades?$", re.I)
WIND_BLADE_ENTRY = "model-mechr1-wind-blades"
WIND_BLADE_FIELDS = ["TotalDPS", "AverageHit", "CritChance", "PhysicalHitAverage", "PhysicalCritAverage",
                     "MainHand.AverageHit", "MainHand.CritChance", "MainHand.PhysicalHitAverage",
                     "MainHand.PhysicalCritAverage"]


def _field(row: dict, name: str) -> float:
    value = row.get(name)
    value = value if value is not None else row.get(f"MainHand.{name}")
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def wind_blade_dps(rate: float, per_hit: float, physical: float) -> float:
    """Wind Blade damage a second (see above): `rate` hits a second, `per_hit` blades a hit, `physical` a hit's
    Physical damage after the boss's mitigation."""
    if rate <= 0 or per_hit <= 0 or physical <= 0:
        return 0.0
    each = WIND_BLADE_STORED * physical
    if 1 / rate >= WIND_BLADE_DELAY:
        # (MECHR13, RESEARCH120 B21, HIGH: KW 754 "A maximum of 10 Wind Blades can be on a target at once", one debuff
        # for every source: the support, a Unique's +N, Slicing Winds' buff (all summed in `per_hit`); capped here too)
        return rate * min(per_hit, WIND_BLADE_MAX) * each
    cycle = WIND_BLADE_MAX / (per_hit * rate) + WIND_BLADE_DELAY
    return WIND_BLADE_MAX * each / cycle


def wind_blades_activated(rate: float, per_hit: float) -> float:
    """(MECHR2, for GEMR3's Dismember II) Wind Blades ACTIVATED on the boss a second, by wind_blade_dps's cycle:
    every hit's blades 2 s later when hits come 2 s or more apart, else 10 every (10 / blades a second + 2 s) (the same
    READING at the cap). Published as build.wind_blades_activated (the main's support / Unique blades only)."""
    if rate <= 0 or per_hit <= 0:
        return 0.0
    if 1 / rate >= WIND_BLADE_DELAY:
        return rate * min(per_hit, WIND_BLADE_MAX)
    return WIND_BLADE_MAX / (WIND_BLADE_MAX / (per_hit * rate) + WIND_BLADE_DELAY)


# (MECHR8; UI14's catalog 'dash-only damage stats', Rending Dash's half; an UNDERCOUNT: nothing read it) The Wind Blade
# CONSUMERS. 1.0 skill_stat_descriptions (27404403) active_skill_consume_wind_blade_with_magnitude_+%_final_on_hit: "Hits
# immediately activate Wind Blades on targets, as though they stored {0}% more damage". Its users (checked: every 1.0
# act_*.lua / other.lua skill holding the stat, 16 Dec): RendingDashPlayer (375 at gem level 20, levelStats),
# UniqueRendingDashPlayer (400, a constant; the same name "Rending Dash"), SiegeOfSandsPlayer / SiegeOfTimePlayer (250) and
# their Sand Mirages' "Sand Dash" (250: they come after your own dash, which has already set the blades off: not counted
# again). Rending Dash itself carries cannot_apply_wind_blade (a main Rending Dash pops nothing of its own: not read).
# Second source: poe2db Rending_Dash (UNVERIFIED: not fetched this turn; the game text above is the 1.0 export's).
# The model (the build's own rates): the main skill's blades (wind_blade_dps: B = k x r a second, 10 at most, 2 s delay)
# and a consumer used u times a second (its cooldown, else the search's press: conditions.skill_use_rate). THE PLAY (the
# player who takes the consumer feeds it; CLAUDE.md): dash while the blades wait, so a dash pops the blades piled since
# the last one:
#   fast hits (under 2 s apart): F = 10 / B s to fill, C = F + 2 s a natural cycle, T = 1 / u. T <= C: no natural
#   activation, each dash pops min(10, B T) at x(1 + m); T > C: the natural cycles go on, and one of them per dash is
#   popped by the dash at x(1 + m) (10 blades) instead of going off at x1 (MEDIUM-LOW).
#   slow hits (2 s or more apart): each hit's k blades wait 2 s; a dash right after a hit pops them: min(u, r) x k a
#   second at x(1 + m) instead of x1.
# Row (cautious, timing not played): a dash at a random moment pops the blades on the boss on average ((5 F + 20) / C
# when T > C; k r 2 for slow hits). Several consumers: one stream, uses summed, magnitude weighted by uses.
WIND_BLADE_CONSUME_STAT = "active_skill_consume_wind_blade_with_magnitude_+%_final_on_hit"
WIND_BLADE_CONSUMERS = {"Rending Dash": 375.0, "Siege of Sands": 250.0, "Siege of Time": 250.0}  # (gem level 20)
# (MECHR38; MECHR37's named UNDER) The unique Rending Dash (UniqueRendingDashPlayer, the gem variant
# SkillGemUniqueRendingDash) also carries the constant gain_cooldown_charge_after_activating_x_wind_blades 50,
# skill_stat_descriptions: "Recovers a Cooldown Use after causing a total of {0} Wind Blades to activate" (checked: grep
# of every 1.0 overlay Data file (Skills, Mods, Gems, StatDescriptions, game-27491293) for the stat id and the text: that
# skill alone; the gem RendingDashPlayer has none; poe2db not fetched: UNVERIFIED second source). READING (MEDIUM):
# "causing ... to activate" = the blades the dash's own hits set off (the lower reading; the blades going off by
# themselves 2 s after the last are not caused by it: the upper reading, named). A cooldown-bound dash (a cooldown skill
# is used on its cooldown, conditions.skill_use_rate) used u a second pops P(u) blades a second (dash_popped, the same
# cycle as wind_blade_dash_dps), so its uses are the fixed point U = u + P(U) / N, at most its own use rate (one dash's
# time). The extra dashes' own hit damage is not added (named: an UNDER, small).
WIND_BLADE_REFILL_STAT = "gain_cooldown_charge_after_activating_x_wind_blades"


def dash_popped(rate: float, per_hit: float, uses: float) -> float:
    """(MECHR38) Wind Blades a second the consumer's hits set off (wind_blade_dash_dps's cycle): slow hits, each hit's
    k blades a dash right after it (min(uses, rate) x k); fast hits, min(10 a dash, the blades inflicted) when dashes
    come before a natural cycle ends, else 10 a dash."""
    if rate <= 0 or per_hit <= 0 or uses <= 0:
        return 0.0
    if 1 / rate >= WIND_BLADE_DELAY:
        return min(uses, rate) * min(per_hit, WIND_BLADE_MAX)
    blades = per_hit * rate
    if 1 / uses <= WIND_BLADE_MAX / blades + WIND_BLADE_DELAY:
        return min(WIND_BLADE_MAX * uses, blades)
    return WIND_BLADE_MAX * uses


def refilled_uses(rate: float, per_hit: float, uses: float, refill: float, cap: float) -> float:
    """(MECHR38) A cooldown-bound consumer's uses a second with a Cooldown Use back for every `refill` blades it sets
    off: U = uses + dash_popped(U) / refill (a contraction: at most 10 / refill <= 1 of a use a use), at most `cap` (its
    own use rate) when given."""
    if refill <= 0 or uses <= 0:
        return uses
    u = uses
    for _ in range(200):
        nxt = uses + dash_popped(rate, per_hit, u) / refill
        if cap > 0:
            nxt = min(nxt, max(cap, uses))
        if abs(nxt - u) < 1e-12:
            break
        u = nxt
    return u


def wind_blade_dash_dps(rate: float, per_hit: float, physical: float, uses: float,
                        magnitude: float) -> tuple[float, float, float]:
    """(Wind Blade DPS with the consumer played, blades activated a second, the cautious random-timing row's DPS) for
    the main's hits (wind_blade_dps's `rate`, `per_hit`, `physical`) and a consumer used `uses` a second whose hits set
    them off as though they stored `magnitude`% more (see above)."""
    plain = wind_blade_dps(rate, per_hit, physical)
    if rate <= 0 or per_hit <= 0 or physical <= 0:
        return 0.0, 0.0, 0.0
    if uses <= 0 or magnitude <= 0:
        return plain, wind_blades_activated(rate, per_hit), plain
    each, m = WIND_BLADE_STORED * physical, magnitude / 100
    if 1 / rate >= WIND_BLADE_DELAY:
        k = min(per_hit, WIND_BLADE_MAX)
        played = plain + min(uses, rate) * k * each * m
        row = plain + uses * min(WIND_BLADE_MAX, per_hit * rate * WIND_BLADE_DELAY) * each * m
        return played, rate * k, row
    blades = per_hit * rate
    fill = WIND_BLADE_MAX / blades
    cycle = fill + WIND_BLADE_DELAY
    gap = 1 / uses
    if gap <= cycle:
        n = min(WIND_BLADE_MAX, blades * gap)
        return n * each * (1 + m) / gap, n / gap, n * each * (1 + m) / gap
    played = WIND_BLADE_MAX * each / cycle + uses * WIND_BLADE_MAX * each * m
    waiting = (WIND_BLADE_MAX / 2 * fill + WIND_BLADE_MAX * WIND_BLADE_DELAY) / cycle
    return played, WIND_BLADE_MAX / cycle, WIND_BLADE_MAX * each / cycle + uses * waiting * each * m


# (MECHR8; UI14's 'dash-only damage stats', Rending Dash's other half; an UNDERCOUNT: nothing read it) Rending Dash
# Consumes the boss's Blood Loss. 1.0 KeywordPopups BloodLoss (27404403): "All Physical damage over time taken by a target
# (including Bleeding) is accumulated as Blood Loss. A target can never have more Blood Loss than the amount of Life it's
# missing." Rending Dash (RendingDashPlayer and UniqueRendingDashPlayer, act_str.lua / other.lua): sword_dash_consume_%_of_
# blood_loss 100, sword_dash_%_consumed_blood_loss_to_deal_as_life_loss 50, sword_dash_blood_loss_percent_of_max_life_
# consumed_to_apply_1_sec_life_loss 10; skill_stat_descriptions 1724: "Consumes {0}% of Blood Loss on the target to cause
# it to Lose Life equal to {1}% of consumed Blood Loss at a rate of {2}% of maximum Life per second" (10% of a boss's
# Life a second: the loss is dealt long before the next dash). Its own hit can't Bleed (cannot_cause_bleeding).
# Model: the Blood Loss piles up between dashes and each dash Consumes it, so at any use rate above 0 the boss loses
# consume% x as_loss% of its Blood Loss inflow (the inflow as models.blood_hunt_model reads it: PoB's Best Bleed DPS, whole
# here (Rending Dash doesn't Consume the Bleed), + the "causes Blood Loss" lines' share of the main's Physical hit DPS).
# READING (MEDIUM-LOW, RE-CHECK at 1.0): Blood Loss stays on the boss until Consumed (no decay is written anywhere:
# checked KeywordPopups BloodLoss, BuffDefinitions blood_loss_tracker / track_enemy_blood_loss, which carry no duration
# stat). If it decays, a dash every few seconds catches less: the use rate would then matter. Life Loss bypasses
# mitigation (KeywordPopups LifeLoss, as Blood Hunt's model). Not read (named): a Blood Hunt main (it Consumes the same
# Blood Loss on every hit first: 0 here, cautious), a main Rending Dash, other Physical DoT than Bleeding that PoB
# doesn't put in Best Bleed DPS (Corrupted Blood), (Blood of the Arena: read since MECHR9, arena_blood_loss
# below). Second source: poe2db Rending_Dash (UNVERIFIED: not fetched).
RENDING_DASH = "Rending Dash"
DASH_CONSUME_STAT = "sword_dash_consume_%_of_blood_loss"
DASH_LOSS_STAT = "sword_dash_%_consumed_blood_loss_to_deal_as_life_loss"
DASH_CONSUME, DASH_LOSS = 100.0, 50.0  # (both Rending Dash skills' constants, 1.0)
DASH_BLOOD_ENTRY = "model-mechr8-rending-dash-blood-loss"


def dash_blood_loss(main_name: str, dashes: list[tuple[str, float, dict]], bleed_dps: float, phys_hit_dps: float,
                    hit_share: float) -> tuple[float, list[dict]]:
    """(Life Loss a second, notes) from Rending Dash Consuming the boss's Blood Loss (see above). `dashes`: [(name,
    uses a second, levelStats)] of the side Rending Dash groups."""
    if not dashes:
        return 0.0, []
    label = f"{RENDING_DASH}: the boss's Blood Loss as Life Loss*"
    used = [(n, u, lv) for n, u, lv in dashes if number(u) > 0]
    if main_name == "Blood Hunt":
        return 0.0, [{"label": label, "value": "0", "confidence": "MEDIUM", "entry": DASH_BLOOD_ENTRY,
                      "basis": "Blood Hunt, the main skill, Consumes the boss's Blood Loss on every hit first: 0 here "
                               "(cautious)"}]
    if not used:
        return 0.0, [{"label": label, "value": "0", "confidence": "MEDIUM", "entry": DASH_BLOOD_ENTRY,
                      "basis": f"{RENDING_DASH} isn't used (no cooldown or press rate): 0",
                      "play": f"Dash with {RENDING_DASH} now and then: it turns the boss's Blood Loss into Life Loss"}]
    level = used[0][2] or {}
    consume = number(level.get(DASH_CONSUME_STAT)) or DASH_CONSUME
    as_loss = number(level.get(DASH_LOSS_STAT)) or DASH_LOSS
    bleed = max(bleed_dps, 0.0)
    hits = max(phys_hit_dps, 0.0) * max(hit_share, 0.0)
    inflow = bleed + hits
    if inflow <= 0:
        return 0.0, [{"label": label, "value": "0", "confidence": "MEDIUM", "entry": DASH_BLOOD_ENTRY,
                      "basis": "no Blood Loss on the boss (no Bleeding in PoB's Best Bleed DPS, no line making Blood "
                               "Loss from hits): 0"}]
    dps = inflow * consume / 100 * as_loss / 100
    uses = sum(number(u) for _n, u, _l in used)
    return dps, [{
        "label": label, "value": f"{dps:,.0f} DPS", "confidence": "MEDIUM-LOW", "entry": DASH_BLOOD_ENTRY,
        "basis": (f"Blood Loss {inflow:,.0f}/s (" + "; ".join(
            ([f"Bleeding {bleed:,.0f}/s, PoB's Bleed DPS (the main's, or the Best among Full DPS)"] if bleed else [])
            + ([f"{hit_share:.0%} of {phys_hit_dps:,.0f} Physical hit DPS"] if hits else []))
                  + f"), Consumed {consume:g}% at each dash ({uses:.2f}/s) and lost as Life at {as_loss:g}%: "
                  f"{dps:,.0f}/s (READING, RE-CHECK at 1.0: Blood Loss stays until Consumed, so any dash rate takes it "
                  "all; Life Loss bypasses mitigation). 1.0 KeywordPopups BloodLoss; Rending Dash's sword_dash stats"),
        "play": (f"Dash with {RENDING_DASH} on cooldown while the boss Bleeds (without it: 0; with it: {dps:,.0f} "
                 "DPS of Life Loss)")}]


# (MECHR9; an UNDERCOUNT: dash_blood_loss's note named it) Blood of the Arena, the 1.0 Master at Arms' "Pit Fighter"
# ("Grants Skill: Blood of the Arena"; WeaponmasterBloodLossReservationPlayer, other.lua): a Persistent buff whose
# constant skill_grants_%_of_physical_hit_damage_you_deal_causes_additional_blood_loss 20 (+0.25 a quality) reads
# "{0}% of Physical damage dealt by your Hits causes Blood Loss" (skill_stat_descriptions 33003): the very text
# models.HIT_BLOOD_LOSS reads on items, but as a SKILL stat it never reaches the build's line texts, so both Blood Loss
# consumers (Blood Hunt's explosions, Rending Dash's Consume) left it out. Read here: an enabled Blood of the Arena that
# PoB built, at its own level stats (its constant where they don't show); or, where PoB didn't build it, the grant line
# among the build's texts at the constant (a Persistent buff is kept up: the player who takes the node runs it). Its
# Spirit reservation is PoB's where built. (checked: nothing read the skill stat: git grep of the stat id, "Blood of the
# Arena" and WeaponmasterBloodLoss over builder / engine / ledger on main and 9 lane tips, 16 Dec; the item twin
# %_of_physical_hit_damage_you_deal_causes_additional_blood_loss reaches HIT_BLOOD_LOSS as text.)
ARENA = "Blood of the Arena"
ARENA_STAT = "skill_grants_%_of_physical_hit_damage_you_deal_causes_additional_blood_loss"
ARENA_PCT = 20.0
ARENA_GRANT = re.compile(r"^Grants Skill: (?:Level \d+ )?Blood of the Arena$", re.I)


def arena_blood_loss(skills: list[dict], texts: list[str]) -> tuple[float, str]:
    """(MECHR9) (the share of Physical hit damage Blood of the Arena turns into Blood Loss, 0-1, how): `skills` the
    bridge's activeSkills rows (levelStats asked for ARENA), `texts` the build's line texts (see above)."""
    if not rules10.on():
        return 0.0, ""
    built = [s for s in skills or [] if s.get("name") == ARENA]
    if built:
        live = [s for s in built if not s.get("disabled")]
        if not live:
            return 0.0, f"{ARENA} is in the build but disabled: 0"
        pct = number((live[0].get("levelStats") or {}).get(ARENA_STAT)) or ARENA_PCT
        return pct / 100, f"{ARENA} (PoB's skill): {pct:g}% of Physical hit damage as Blood Loss"
    if any(ARENA_GRANT.match((t or "").strip()) for t in texts or ()):
        return ARENA_PCT / 100, (f"{ARENA} (granted by Pit Fighter; PoB built no skill for it, kept up): {ARENA_PCT:g}% "
                                 "of Physical hit damage as Blood Loss")
    return 0.0, ""


# (MECHR8; an UNDERCOUNT: mechr1's own note named it) Slicing Winds' buff: "causing your Sword Attacks to apply Wind
# Blades" (1.0 act_str.lua SlicingWindsPlayer, Buff set: apply_x_wind_blade_stacks_on_hit 1). Its uptime is gem-10's
# (r10_gemr1.slicing_winds: the Frenzy Charges it consumes x 6 s each, published as build.slicing_winds_up); here the main
# skill's blades a hit gain uptime x 1 when the main is a Sword Attack (the time-averaged blades a hit: MEDIUM-LOW, the
# 10-blade cap is reached a little sooner while up and not at all while down, not split).
SLICING_WINDS_BLADES = 1.0


def slicing_winds_uptime(build, main, stats: dict) -> float:
    """(MECHR13, AUDIT100 A67-393) Slicing Winds' buff uptime (0..1) for THIS models() pass. gem-10's writer
    (r10_gemr1.slicing_winds, which resets then sets build.slicing_winds_up) runs later in Assumptions.models() than the
    Wind Blade reader (a trial merge of mech-r1 + gem-10: reader ~9595, writer ~14389), so reading the attribute gave the
    PREVIOUS pass's value (another candidate's or a rejected trial's). Here the writer is run first, for its uptime
    only (its mods are the later call's; the call is idempotent: same build, main and stats, so both calls agree), and
    the uptime it publishes is read. Without gem-10's module (mech-r1 alone) nothing writes it: 0, never a stale
    attribute."""
    try:
        from builder.search import r10_gemr1
    except ImportError:
        return 0.0
    writer = getattr(r10_gemr1, "slicing_winds", None)
    if writer is None:
        return 0.0
    writer(build, main, stats)
    return min(1.0, max(0.0, number(getattr(build, "slicing_winds_up", 0.0))))


def is_sword_attack(build, main) -> bool:
    """(MECHR8) Whether the main skill is an Attack and the main hand (Weapon 1) holds a Sword (its item type).
    False when unknown."""
    if main is None or not getattr(main, "attack", False):
        return False
    equipped = getattr(build, "equipped", None) or {}
    item = equipped.get("Weapon 1") if isinstance(equipped, dict) else None
    return "sword" in str(getattr(item, "type", "") or "").lower()


# (U298, an OVERCOUNT of x1.2 on a mace) the Wind Blades support "Supports Melee Attacks that Hit and are made with Bladed weapons" (the
# gem, 27643583; poe2db Wind_Blades, 31 Dec 2026, the same words); KeywordPopups Bladed: "Swords, Axes, and Daggers have blades".
BLADED = ("sword", "axe", "dagger")


def bladed_share(build) -> float:
    """The share of the main skill's Hits that a Bladed weapon makes: of the hands that hit (PoB's per-hand hits), those that hold one.
    1 where the build tells no weapon (a stand-in)."""
    equipped = getattr(build, "equipped", None) or {}
    held = {hand: str(getattr(equipped.get(slot), "type", "") or "").lower()
            for hand, slot in (("MainHand", "Weapon 1"), ("OffHand", "Weapon 2"))} if isinstance(equipped, dict) else {}
    if not any(held.values()):
        return 1.0
    hits = build.call("stats", fields=["MainHand.AverageHit", "OffHand.AverageHit"])
    hitting = [hand for hand in held if number(hits.get(f"{hand}.AverageHit")) > 0] or ["MainHand"]
    return sum(any(kind in held[hand] for kind in BLADED) for hand in hitting) / len(hitting)


# (MECHR34, an UNDERCOUNT: nothing read it) "Hits from your Sand Disks inflict N Wind Blade(s)": the Master at Arms'
# Maraketh Artefacts (node 37 on data/pob-tree-1_0; virtual TRADITION_LINES) and Edge of Confluence (Arced Blade; the
# same text, with "+1 Wind Blade on Unique targets" beside it). Carriers of the stat: UniqueSandDisksApplyWindBlades1
# (the mod both use; MECHR1's sweep of the 20 wind_blade stat ids above; poe2db not checked here: UNVERIFIED there). Read:
# every Sand Disk HIT on the boss the build makes (disk_blade_sources: the main's own disk set at build.sand_disks's
# hits a second, a round behind, its Physical hit from PoB's set row; the Master at Arms' Sand of the Dunes, a disk a
# Heavy Stun hitting every 0.15 s for 1.4 s at the main's hit x 47% / its own multiplier, as master_at_arms.dunes_dps)
# joins the main's blades as ONE stream on the boss (one debuff, 10 at most, KW 754): the hit events add, the blades a
# hit and the Physical a blade stores are the streams' blade-weighted means. Not read (an UNDERCOUNT, named): a SIDE
# skill's disks (Sand Scour / Prowess / Sandblast / Blade Plunge beside another main), and disks of a non-Attack main.
WIND_BLADE_SAND = re.compile(r"^Hits from your Sand Disks inflict (\d+) Wind Blades?$", re.I)


def sand_disk_blades(texts: list[str]) -> float:
    """Wind Blades a Sand Disk hit inflicts (the sum of every WIND_BLADE_SAND line; 0 without one)."""
    return sum(float(m.group(1)) for t in texts or () if (m := WIND_BLADE_SAND.match(str(t).strip())))


def disk_blade_sources(main_name: str | None, sand_disks: tuple | None, sets: list[dict],
                       dunes: tuple[float, float, str] | None = None) -> list[tuple[float, float, str]]:
    """[(Sand Disk hits a second on the boss, a disk hit's Physical after mitigation, how)] of the build's disks (see
    above). `sand_disks`: build.sand_disks (disk hits a second on the boss, max hits, how, its main); `sets`: PoB's
    setRates rows of the main (each with label, CritChance, PhysicalHitAverage / PhysicalCritAverage); `dunes`: Sand of
    the Dunes' (disk hits a second, Physical a hit, how), or None."""
    out = []
    hits, _most, how, owner = (tuple(sand_disks or ()) + (0.0, 0.0, "", None))[:4]
    if number(hits) > 0 and owner == main_name:
        row = next((r for r in sets or () if "sand disk" in str(r.get("label", "")).lower()), None)
        if row is not None:
            c = min(number(row.get("CritChance")), 100.0) / 100
            physical = (1 - c) * number(row.get("PhysicalHitAverage")) + c * number(row.get("PhysicalCritAverage"))
            if physical > 0:
                out.append((number(hits), physical, f"{main_name}'s {row.get('label')} ({how})"))
    if dunes is not None and number(dunes[0]) > 0 and number(dunes[1]) > 0:
        out.append((number(dunes[0]), number(dunes[1]), str(dunes[2])))
    return out


def side_disk_blade_sources(sides: list[tuple[str, float, list[dict]]], sand_left: tuple | None,
                            frenzy: dict[str, tuple[float, str]], lines: list[str], boss_r: float
                            ) -> list[tuple[float, float, str]]:
    """(MECHR35, row 2: MECHR34's named UNDERCOUNT) disk_blade_sources' entries for Sand Disks a SIDE skill makes:
    `sides` [(skill, its uses a second, its setRates rows)] of the enabled groups beside the main (copies of the main
    left out by the caller). The disks a second are the ones the Eroding Sands reading already gives a side skill:
    Sand Scour / Gladiator's Prowess at the Frenzy Charges reaching it (frenzy_disks; `frenzy` {skill: (charges a second,
    how)}), Sword Slash / Perforate / Blade Plunge at the Sand Stance entries the main leaves (side_stance_disks;
    `sand_left` = build.sand_left, shared out in group order as take_stance_share does: a played order, LOW), each disk
    at its path's hits on the boss (path_disk_hits, `boss_r` the boss's radius); a disk hit's Physical from the side
    group's own Sand Disk set row. They join the main's stream (wind_blade_model: one debuff, 10 max)."""
    left, how = (tuple(sand_left or ()) + (0.0, ""))[:2]
    left = max(number(left), 0.0)
    out: list[tuple[float, float, str]] = []
    for name, uses, sets in sides or ():
        if name in FRENZY_DISKS:
            got = frenzy_disks(name, uses, *(tuple(frenzy.get(name) or (0.0, "")) + (0.0,))[:3])
        elif name in SIDE_STANCE_DISKS:
            got = side_stance_disks(name, uses, left, str(how))
            left = max(left - min(max(number(uses), 0.0), left), 0.0)
        else:
            continue
        if number(got[0]) <= 0:
            continue
        got = path_disk_hits(got, name, lines, boss_r)
        out += disk_blade_sources(name, (*got[:3], name), sets)
    return out


def wind_blade_model(main_name: str | None, attack: bool, support_blades: float, texts: list[str],
                     row: dict, consumers: list[tuple[str, float, float]] = (),
                     slicing_up: float = 0.0, disks: list[tuple[float, float, str]] = ()
                     ) -> tuple[list[dict], list[dict]]:
    """(MECHR1) The main skill's Wind Blades as DPS MORE (see above). `support_blades`: the main group's
    apply_x_wind_blade_stacks_on_hit (the Wind Blades support); `row`: PoB stats (WIND_BLADE_FIELDS); `consumers`
    (MECHR8): [(name, uses a second, magnitude %)] of the side Wind Blade consumers (WIND_BLADE_CONSUMERS); `disks`
    (MECHR34): disk_blade_sources, whose hits inflict sand_disk_blades(texts) each."""
    per_disk = sand_disk_blades(texts)
    disks = [d for d in disks or () if per_disk > 0 and number(d[0]) > 0 and number(d[1]) > 0]
    if not rules10.on() or not main_name or not attack or (support_blades <= 0 and not disks):
        return [], []
    extra = sum(float(m.group(1)) for t in texts or () if (m := WIND_BLADE_UNIQUE.match(str(t).strip())))
    k_main = support_blades + extra if support_blades > 0 else 0.0
    k_disk = per_disk + extra if disks else 0.0
    average = _field(row, "AverageHit")
    rate_main = _field(row, "TotalDPS") / average if average > 0 and k_main > 0 else 0.0
    c = min(_field(row, "CritChance"), 100.0) / 100
    physical_main = (1 - c) * _field(row, "PhysicalHitAverage") + c * _field(row, "PhysicalCritAverage")
    # (MECHR34) one stream on the boss: hit events add, blades a hit and the Physical a blade stores are blade-weighted
    disk_hits = sum(number(h) for h, _p, _w in disks)
    blades = k_main * rate_main + k_disk * disk_hits
    rate = rate_main + disk_hits
    k = blades / rate if rate > 0 else 0.0
    physical = ((k_main * rate_main * physical_main + sum(k_disk * number(h) * number(p) for h, p, _w in disks)) / blades
                if blades > 0 else 0.0)
    dps = wind_blade_dps(rate, k, physical)
    activated = wind_blades_activated(rate, k)
    consumers = [tuple(c) + (0.0, 0.0)[:max(0, 5 - len(c))] for c in consumers or ()]  # (MECHR38: refill, cap)
    eaten = [(n, u, mg) for n, u, mg, _r, _c in consumers if n != main_name and number(u) > 0 and number(mg) > 0]
    refills = []  # (MECHR38) (name, uses before, after, N)
    if eaten:
        refill_of = {c[0]: (number(c[3]), number(c[4])) for c in consumers}
        grown = []
        for n, u, mg in eaten:
            refill, cap = refill_of.get(n, (0.0, 0.0))
            new_u = refilled_uses(rate, k, number(u), refill, cap) if refill > 0 else number(u)
            if new_u > number(u) + 1e-9:
                refills.append((n, number(u), new_u, refill))
            grown.append((n, new_u, mg))
        eaten = grown
    uses = sum(number(u) for _n, u, _m in eaten)
    magnitude = sum(number(u) * number(mg) for _n, u, mg in eaten) / uses if uses > 0 else 0.0
    plain, eaten_row = dps, dps
    if eaten:
        dps, activated, eaten_row = wind_blade_dash_dps(rate, k, physical, uses, magnitude)
    idle = [n for n, u, _m, _r, _c in consumers if n != main_name and number(u) <= 0]
    total = _field(row, "TotalDPS")
    if dps <= 0 or total <= 0:
        return [], [{"label": f"{main_name}: Wind Blades*", "value": 0, "confidence": "MEDIUM", "entry": WIND_BLADE_ENTRY,
                     "inflicted": blades, "activated": activated,
                     "basis": "its hits deal no Physical damage (Wind Blades store 20% of the Physical hit): 0"}]
    more = 100 * dps / total
    return [raw_mod("DPS", "MORE", more, main_name, tag=WIND_BLADE_ENTRY)], [{
        "label": f"{main_name}: Wind Blades on the boss*", "value": f"{dps:,.0f} DPS (x{1 + more / 100:.3f})",
        "confidence": "MEDIUM-LOW", "entry": WIND_BLADE_ENTRY, "inflicted": blades,  # (MECHR2: for Sand-Ingrained)
        "activated": activated,  # (MECHR2: for GEMR3's Dismember II; MECHR8: the consumers' pops in it)
        "basis": ((f"{k_main:g} Wind Blade(s) a hit (" + ("the Wind Blades support" if support_blades > slicing_up else "")
                   + (f"{', ' if support_blades > slicing_up else ''}Slicing Winds' buff up {slicing_up:.0%}"
                      if slicing_up > 0 else "") + (f", +{extra:g} on a Unique boss" if extra else "")
                   + f") at {rate_main:.2f} hits/s" if k_main > 0 else f"{main_name}'s own hits inflict none")
                  + (f"; Sand Disk hits inflict {k_disk:g} each (\"Hits from your Sand Disks inflict {per_disk:g} Wind "
                     f"Blade\"" + (f", +{extra:g} on a Unique boss" if extra else "") + "; MECHR34): "
                     + "; ".join(f"{number(h):.2f} hits/s of {w} at {number(p):,.0f} Physical" for h, p, w in disks)
                     + f"; one stream of {rate:.2f} hits/s, {k:.2f} blades a hit" if disks else "")
                  + f", each blade storing 20% of the {physical:,.0f} Physical hit (after mitigation, as Impale): " + ("each hit's blades go off 2 s later" if rate and 1 / rate >= WIND_BLADE_DELAY else
                                    f"10 pile up and go off 2 s after the last, a cycle of "
                                    f"{WIND_BLADE_MAX / (k * rate) + WIND_BLADE_DELAY:.2f} s (READING: at the cap a hit "
                                    "adds none, so it doesn't reset the delay; the other reading, a reset at the cap, "
                                    "sets them off only when you pause: ~0, a row; RE-CHECK at 1.0)")
                  + ". KeywordPopups WindBlades (1.0)"
                  + (f". Set off by {', '.join(n for n, _u, _m in eaten)} ({uses:.2f} uses/s, as though they stored "
                     f"{magnitude:g}% more; MECHR8, MEDIUM-LOW): {plain:,.0f} -> {dps:,.0f} DPS played (the dash while "
                     f"the blades wait); a dash at a random moment: {eaten_row:,.0f}" if eaten else "")
                  + "".join(f". {n}'s \"Recovers a Cooldown Use after causing a total of {r:g} Wind Blades to "
                            f"activate\" (the unique's; MECHR38, MEDIUM: the blades its own hits set off): {u0:.3f} -> "
                            f"{u1:.3f} uses/s (without it {u0:.3f})" for n, u0, u1, r in refills)
                  + (f". {', '.join(idle)} would set them off as though they stored more damage, but it isn't used "
                     "(no cooldown or press rate): 0" if idle else "")
                  + (". Slicing Winds' buff not up (its uptime: gem-10's model)" if slicing_up <= 0 else "")
                  + ("" if disks else ". Sand Disk hits inflict none here (no \"Hits from your Sand Disks inflict\" "
                                      "line, or no disk the main or Sand of the Dunes makes)")),
        "play": f"Keep hitting with {main_name}: its Wind Blades go off between bursts."
                + (f" Use {' / '.join(n for n, _u, _m in eaten)} while blades wait on the boss (without it: "
                   f"{plain:,.0f} DPS of blades; with it: {dps:,.0f})" if eaten else "")}]


# --- Stealth extras: Corrupted Blood on Ambushing Hits, Surprise on breaking Stealth (1.0) ----------------------------
# (checked: every Mods / GrantedEffectStatSets / PassiveSkills / BuffDefinitions user of the ambush / stealth stat ids in
# game 27404403, 16 Dec; poe2db not yet checked: UNVERIFIED second source.)
# Corrupted Blood: ambushing_strikes_inflict_corrupted_blood_%_damage_dealt ("Ambushing Hits inflict Corrupted Blood
# equal to N% of Damage": the Assassin's Malice mastery AssassinCoinWeaponMasteryMalice2, the 1.0 tree node
# AscendancyDuelist1Style3Choice1Notable2_ 30%, the unique dagger ConquerorsDaggerAmbushingCorruptedBlood1) and the local
# dagger implicit DaggerImplicitCorruptedBloodFromStealth1 ("Ambushing Hits with this Weapon inflict Corrupted Blood on
# Hit equal to (21-37)% of Damage dealt", two lines in the item text). At 100 the game words it "Ambushing Hits (with
# this Weapon) are Corrupting" (KeywordPopups Corrupting: "inflict Corrupted Blood equal to 100% of the Damage dealt"),
# read too. The stat ids say "strikes"; the text says "Hits" (read as every Ambushing Hit of the main attack, MEDIUM).
# Corrupted Blood (KeywordPopups CorruptedBlood): a pool on the boss, up to half its Life, each point removed by Life
# lost doubling that loss: models.corrupted_blood_extra over the ONE pool (the other sources' cb_inflict beside it, as
# models.bloodbarrier_10). Inflicted a second: N% x the main skill's damage a use (PoB TotalDPS / Speed) x the player's
# Ambush multiplier (Darkness etc., stealth.ambush_more without the Shades) x the build's Ambushes a second
# (stealth.ambush_model's cycle). Summed over lines (MEDIUM).
# (MECHR3, RESEARCH115 A5, MEDIUM-HIGH; an UNDERCOUNT before) each Shade's Echo of a Melee Ambush is an Ambushing Hit
# dealt by you (KeywordPopups 1108 Shade: "Ambushing with a Melee Attack will cause your Shades to Echo that Attack";
# 1147 Echo: "deals 50% less damage, but is otherwise identical ... part of the same Skill use. Any damage dealt is dealt
# by you"; 1099: "Any Hit from an Ambushing Attack is an Ambushing Hit"), so it inflicts N% of ITS damage: the Echoes'
# part of an Ambush, stealth's build.ambush_hit "shade_each" (the Shades alive and in range at an Ambush from the build's
# own Shade makers, 50% less each, with its Darkness / Ambushing damage), adds to "each". A "with this Weapon" line rides
# the Echo with the same hand weight (Shades use your active Weapon Set, KW 1108; MEDIUM: "with this weapon" on an
# Echo is not spelled out).
AMBUSH_BLOOD = re.compile(r"^Ambushing Hits(?: with this Weapon)? inflict Corrupted Blood (?:on Hit )?equal to "
                          r"(\d+(?:\.\d+)?)% of Damage(?: dealt)?$", re.I)
AMBUSH_CORRUPTING = re.compile(r"^Ambushing Hits(?: with this Weapon)? are Corrupting$", re.I)
AMBUSH_BLOOD_ENTRY = "model-mechr1-ambush-corrupted-blood"


# (MECHR2, the manager's A67-332: parse-3's two improvements adopted; parse-3 removed its copy, 20576320c)
# - The two-line join is made per SOURCE (as parse-3's parse4_lines.joined_entries, e83ca2a43): the dagger's "...
#   Corrupted Blood on" / "Hit equal to N% ..." pair is joined only when both lines come from the same item.
# - A "with this Weapon" line counts for the hits of ITS hand only (parse-3's hand_weights): 1 where the main skill hits
#   with that weapon alone, 0.5 with both (alternating, or both at once under PoB's DualWieldDoubleHits: A67-353) (each its
#   own line: two such daggers give 0.5 x each, summed), 0 where the main skill doesn't hit with it (PoB reads no
#   MainHand / OffHandHitChance for that hand). Global lines (the mastery, the tree, the Conquerors' suffix) count 1.
# - PoB's TotalDPS already holds the Ambush DPS MORE the last pass installed (stealth.ambush_model's "1% more Damage" x
#   its average more, Assumptions.apply: each pass reads PoB under the last pass's mods; AUDIT97 404p): a plain use is
#   TotalDPS / Speed / (1 + that more), the Ambushing use that x the player's own Ambush multiplier (a round behind).
HAND_FIELDS = ["MainHandHitChance", "OffHandHitChance", "DualWieldDoubleHits"]
HAND_OF = {"Weapon 1": "MainHandHitChance", "Weapon 2": "OffHandHitChance"}
WEAPON_LOCAL = re.compile(r"\bwith this weapon\b", re.I)


def joined_entries(entries: list[dict]) -> list[dict]:
    """sourceLines entries ({'text', 'source'}) with a split "... Corrupted Blood on" / "Hit equal to ..." pair from the
    same source joined."""
    out: list[dict] = []
    for e in entries or ():
        t = str(e.get("text") or "").strip()
        if (out and out[-1]["text"].lower().endswith("corrupted blood on") and t.lower().startswith("hit equal to")
                and out[-1].get("source") == e.get("source")):
            out[-1] = {**out[-1], "text": f"{out[-1]['text']} {t}"}
        else:
            out.append({**e, "text": t})
    return out


def joined_lines(texts: list[str]) -> list[str]:
    """`texts` with an item line split after "... Corrupted Blood on" joined to its next line ("Hit equal to ...")."""
    return [e["text"] for e in joined_entries([{"text": t, "source": None} for t in texts or ()])]


def hand_weight(source: str | None, hands: dict | None) -> float:
    """A "with this Weapon" line's weight by the hand the main skill hits with (see above); 1 with no hand read."""
    slot = str(source or "")[5:] if str(source or "").startswith("item:") else ""
    if hands is None or slot not in HAND_OF:
        return 1.0
    used = [s for s in HAND_OF if hands.get(HAND_OF[s]) is not None]
    if slot not in used:
        return 0.0
    # (AUDIT98 A67-353, an OVERCOUNT up to x2) both hands at once: per_use holds BOTH weapons' damage, and a local line
    # rides only its own weapon's hits: its share of a use's damage, taken as half (LOW: the hands' damage split not
    # read); alternating: half the uses
    return 1.0 if len(used) < 2 else 0.5


def ambush_blood_parts(entries: list[dict], hands: dict | None = None) -> tuple[float, list[str]]:
    """(the summed N% weighted by hand, a part per line) of "Ambushing Hits (with this Weapon) inflict Corrupted Blood
    equal to N% of Damage" (Corrupting: 100) over sourceLines entries."""
    total, parts = 0.0, []
    for e in joined_entries(entries):
        t = e["text"]
        if m := AMBUSH_BLOOD.match(t):
            n = float(m.group(1))
        elif AMBUSH_CORRUPTING.match(t):
            n = 100.0
        else:
            continue
        w = hand_weight(e.get("source"), hands) if WEAPON_LOCAL.search(t) else 1.0
        total += n * w
        parts.append(f"{n:g}%" + (f" (this weapon, {e.get('source')}: x{w:g} by its hand)" if WEAPON_LOCAL.search(t)
                                  else ""))
    return total, parts


def ambush_cb_hit_dps(stats: dict, hit: dict | None) -> float:
    """(MECHR22, the manager 08:03) The damage a second of the main skill's Ambushing uses (their own hits inflict the
    Corrupted Blood, so can't remove it: KeywordPopups CorruptedBlood): a plain use (PoB's TotalDPS / Speed without the
    installed Ambush more) x (its Ambush factor + the Shades' Echoes) x Ambushes a second (at most one a use); 0 without
    an Ambush."""
    from builder.search import models
    rate = float((hit or {}).get("rate") or 0.0)
    speed = models.number(stats.get("Speed"))
    if rate <= 0 or speed <= 0:
        return 0.0
    per_use = models.number(stats.get("TotalDPS")) / speed / (1 + max(float(hit.get("more") or 0.0), 0.0))
    each = float(hit.get("each") or 1.0) + max(float(hit.get("shade_each") or 0.0), 0.0)
    return per_use * each * min(rate, speed)


def hit_dps(stats: dict) -> tuple[float, str]:
    """(MECHR22) (the hit part of the build's Full DPS, how): FullDPS x the main skill's hit share (TotalDPS /
    CombinedDPS), capped at PoB's own SkillDPS entries with no ailment source when `stats` holds them (POE2T31852: the
    share alone counted half of Viper Strike's Poison as hits). (FIX3, U505) At the scales the score leaves of those entries."""
    from builder.search import models
    from builder.search.passive_models import hit_share
    if (real := models.blood_damage(stats, hits=True)) is not None:
        return real, "PoB's own hit entries as the build really uses them"
    share = number(stats.get("FullDPS")) * hit_share(stats)
    entries = stats.get("SkillDPS")
    if isinstance(entries, list) and entries:
        own = sum(number(e.get("dps")) for e in entries if not e.get("source"))
        if own < share:
            return own, "PoB's own skill entries"
    return share, "the main skill's hit share"


def ambush_blood_pct(texts: list[str]) -> float:
    """The build's summed "Ambushing Hits inflict Corrupted Blood equal to N% of Damage" (Corrupting: 100), unweighted."""
    return ambush_blood_parts([{"text": t, "source": None} for t in texts or ()])[0]


def ambush_corrupted_blood(texts: list[str], stats: dict, hit: dict | None, name: str | None,
                           other_inflict: float = 0.0, entries: list[dict] | None = None,
                           hands: dict | None = None) -> tuple[list[dict], list[dict]]:
    """(MECHR1) Corrupted Blood from the main skill's Ambushing Hits (see above) as added DPS over the boss's pool.
    `hit`: stealth.ambush_model's build.ambush_hit ({'rate', 'each', 'more', 'how'}); `stats`: FullDPS, TotalDPS, Speed,
    Life and the boss; `other_inflict`: the build's other Corrupted Blood a second (one pool); (MECHR2) `entries` the
    sourceLines entries (for the hand of a "with this Weapon" line; else `texts`), `hands` PoB's HAND_FIELDS."""
    from builder.search import bosses, models
    from builder.search import conditions as conditions_mod

    pct, pct_parts = ambush_blood_parts(entries if entries is not None else
                                        [{"text": t, "source": None} for t in texts or ()], hands)
    if not rules10.on() or not pct_parts or not name:
        return [], []
    rate = float((hit or {}).get("rate") or 0.0)
    speed = models.number(stats.get("Speed"))
    if pct <= 0:
        return [], [{"label": f"{name}: Corrupted Blood on Ambushing Hits*", "value": 0, "confidence": "MEDIUM",
                     "entry": AMBUSH_BLOOD_ENTRY, "basis": f"{' + '.join(pct_parts)}: {name} doesn't hit with that "
                                                           "weapon (PoB reads no hit chance for its hand): 0",
                     "play": "Ambush with an Attack that hits with the weapon that carries the line."}]
    if rate <= 0 or speed <= 0:
        return [], [{"label": f"{name}: Corrupted Blood on Ambushing Hits*", "value": 0, "confidence": "MEDIUM",
                     "entry": AMBUSH_BLOOD_ENTRY, "basis": f"{pct:g}% of an Ambushing Hit's damage, but the build has "
                                                           "no Stealth source to Ambush from: 0"}]
    installed = max(float(hit.get("more") or 0.0), 0.0)
    per_use = models.number(stats.get("TotalDPS")) / speed / (1 + installed)
    each = float(hit.get("each") or 1.0)
    echoes = max(float(hit.get("shade_each") or 0.0), 0.0)  # (MECHR3: the Shades' Echoes, RESEARCH115 A5)
    ambushes = min(rate, speed)
    inflict = pct / 100 * per_use * (each + echoes) * ambushes
    no_echo = pct / 100 * per_use * each * ambushes
    boss = bosses.of(stats)
    pool = conditions_mod.boss_pool(boss.name)
    part = bosses.life_share_of_pool(boss.name)
    # (MECHR22, A67-415) the Ambushing hits inflict the Corrupted Blood, so their own damage can't remove it (KeywordPopups
    # CorruptedBlood): the drain is FullDPS less those hits; under Blood Fever (blood_fever_pct) damage over time can't
    # remove it either, so only the hit part (passive_models.hit_share, MEDIUM: the main's split) less those hits
    own_hits = inflict * 100.0 / pct
    full = models.blood_damage(stats)  # (FIX3, U505: the damage the build really does)
    fever = blood_fever_pct(texts) > 0
    dps = max((hit_dps(stats)[0] if fever else full) - own_hits, 0.0)  # (MECHR22: PoB's own hit entries under Fever)
    k = 1 + models.anaemia_10(texts, stats)[0] / 100
    both, how = models.corrupted_blood_extra(other_inflict + inflict, dps, pool * part, pool * (1 - part), k)
    alone = (models.corrupted_blood_extra(other_inflict, dps, pool * part, pool * (1 - part), k)[0]
             if other_inflict > 0 else 0.0)
    drain_how = (f"; it is removed by {dps:,.0f} DPS: {'the hit part of ' if fever else ''}your damage {full:,.0f} less the "
                 f"Ambushing hits' own {own_hits:,.0f} (hits that inflict Corrupted Blood can't remove it"
                 + ("; under Blood Fever damage over time can't either" if fever else "") + ")")
    added = max(both - alone, 0.0)
    return ([models.added_input("AmbushCorruptedBlood", added)] if added > 0 else []), [{
        "label": f"{name}: Corrupted Blood on Ambushing Hits (1.0)*", "value": f"+{added:,.0f} DPS",
        "confidence": "MEDIUM", "entry": AMBUSH_BLOOD_ENTRY, "cb_inflict": inflict, "cb_hit_dps": own_hits,
        "basis": (f"{' + '.join(pct_parts)} = {pct:g}% of an Ambushing use's damage ({per_use:,.0f} a plain use, PoB's "
                  f"TotalDPS / Speed without the installed Ambush more x{1 + installed:.3f}, x {each:.2f}, the Ambush's "
                  f"Darkness / Ambushing damage"
                  + (f", + {echoes:.2f} the Shades' Echoes ({float(hit.get('shades') or 0):.3g} Shade(s) in range, 50% "
                     "less each: Ambushing Hits by you, RESEARCH115 A5)" if echoes > 0 else ", no Shade Echoes")
                  + f") at {ambushes:.3f} Ambushes a second ({hit.get('how')}): {inflict:,.0f} Corrupted Blood a second"
                  + (f" (without the Echoes {no_echo:,.0f})" if echoes > 0 else "")
                  + (f" beside the build's other {other_inflict:,.0f} in one pool" if other_inflict > 0 else "")
                  + f"{drain_how}; {how}"),
        "play": "Ambush the boss as the Ambush row says: each Ambush fills its Corrupted Blood pool; without Stealth 0."}]


# Surprise (UniqueSurpriseEnemiesOnStealthLost1 "Surprise enemies in your Presence when you break Stealth": stat
# surprise_enemies_in_presence_when_you_lose_stealth, its only carrier in game 27404403 (checked: Mods / stat sets /
# PassiveSkills / BuffDefinitions, 16 Dec)). KeywordPopups Surprised: "causes Critical Hit chance against the target to
# be Lucky. This is removed when the affected target receives a Hit". The Ambush breaks Stealth as it is used, so its
# first hit lands on a Surprised boss (READING, MEDIUM-LOW: the order of break and hit; the boss taken as in your
# Presence). Crit chance c -> 1 - (1 - c)^2 on that hit: the hit's value x (1 + c'(M - 1)) / (1 + c(M - 1)), PoB's
# CritChance / CritMultiplier (the Ambush's own crit lines are averaged into PoB's c: MEDIUM). As DPS MORE on the main.
SURPRISE_ON_BREAK = re.compile(r"^Surprise enemies in your Presence when you break Stealth$", re.I)
SURPRISE_ENTRY = "model-mechr1-surprise-on-break"


def surprise_on_break(texts: list[str], stats: dict, hit: dict | None, name: str | None) -> tuple[list[dict], list[dict]]:
    """(MECHR1) The Ambush's first hit Lucky to crit (see above), as DPS MORE on the main skill."""
    from builder.search import models

    if not rules10.on() or not name or not any(SURPRISE_ON_BREAK.match(str(t).strip()) for t in texts or ()):
        return [], []
    rate = float((hit or {}).get("rate") or 0.0)
    total = models.number(stats.get("TotalDPS"))
    average = models.number(stats.get("AverageHit"))
    c = min(models.number(stats.get("CritChance")), 100.0) / 100
    mult = models.number(stats.get("CritMultiplier"))
    if rate <= 0 or total <= 0 or average <= 0 or c <= 0 or mult <= 1:
        return [], [{"label": f"{name}: Surprised on breaking Stealth*", "value": 0, "confidence": "MEDIUM-LOW",
                     "entry": SURPRISE_ENTRY,
                     "basis": "no Ambush (no Stealth source) or no Critical Hit chance: Lucky crits add nothing: 0"}]
    lucky = 1 - (1 - c) ** 2
    gain = (lucky - c) * (mult - 1) / (1 + c * (mult - 1))
    ambushes = min(rate, models.number(stats.get("Speed")) or rate)
    added = ambushes * average * float(hit.get("each") or 1.0) * gain
    more = 100 * added / total
    return [raw_mod("DPS", "MORE", more, name, tag=SURPRISE_ENTRY)], [{
        "label": f"{name}: Surprised on breaking Stealth*", "value": f"x{1 + more / 100:.4f}",
        "confidence": "MEDIUM-LOW", "entry": SURPRISE_ENTRY,
        "basis": (f"each Ambush's first hit Lucky to crit: {c:.1%} -> {lucky:.1%} at a x{mult:.2f} crit, x{1 + gain:.3f} "
                  f"on that hit, at {ambushes:.3f} Ambushes a second ({(hit or {}).get('how')}). READING: the break "
                  "comes before the hit lands; the boss within your Presence"),
        "play": "Break Stealth next to the boss: your Ambush's first hit is Lucky to crit."}]


# --- Blood-Soaked (1.0) on top of the Ready Stance share (r10_models10.readied_share, R10 MODEL13) ------------------
# KeywordPopups BloodSoaked (27404403): "If you are not in Blood Stance, Skills that have extra effects when used in Blood
# Stance will Consume Blood-Soaked to behave as if you were." ReadyStance: Blood / Sand Stance "count as Ready Stance".
# So a consumed Blood-Soaked turns a use that wasn't from Ready Stance into one that counts as from it: the readied share
# r of the main skill's uses rises, and with it the Readied lines and "used a skill from Ready Stance Recently". The
# skills' own Blood Stance payoffs (blood waves, Perforate's Blood Nova, Worldcutter's Blood Ground ...) are scored by
# the stance-variant model below (AUDIT98's NIT: this said NOT scored, stale since 3b124ddfe); before it, NOT scored
# anywhere (PoB's 1.0 stat sets "Blood Waves" etc. aren't read as the main skill's; checked: grep of builder / engine,
# 16 Dec): an UNDERCOUNT for those skills, named; a Ready Stance payoff row for the manager.
# Consumers: the 1.0 skills whose text gives a Blood Stance effect (checked: the 1.0 overlay's Skills descriptions for
# "Blood Stance" / "blood wave", 16 Dec): Cyclone, Arctic Cyclone, Blade Plunge, Perforate, Worldcutter, the Sword Slash
# default attacks; Bloodied Blade and Gladiator's Prowess enter the stance themselves (r = 1 already).
# Sources (checked: Mods / stat sets / PassiveSkills / BuffDefinitions users of always_coated_in_blood,
# gain_coated_in_blood_after_readied_skill_use, apply_coated_in_blood_on_killing_a_bleeding_enemy, game 27404403):
# - "You are Blood-Soaked" (UniqueAlwaysCoatedInBlood1): always: every use counts (r = 1);
# - Blood Harvest's buff (blood_harvest: "makes you Blood-Soaked", KeywordPopups BloodHarvest): r + (1 - r) h, h its
#   share of the fight (build.blood_harvest, r10_models10.blood_harvest_share, a round behind);
# - "Gain Blood-Soaked after using a Skill from Ready Stance" (UniqueDomhanSevira5): one per Readied use, spent on a later
#   non-Readied use: min(1, 2r) (READING, MEDIUM-LOW; if an "as if Blood Stance" use counts as a Ready Stance use again,
#   it chains to 1 once r > 0: a row). (MECHR2, AUDIT97 NIT A67-335) A soak gained while Blood Harvest already keeps you
#   Blood-Soaked adds nothing: r x (1 - h) of the uses gain one that counts;
# - the Blood Coating support's "on killing a Bleeding target" (SupportBloodCoatingPlayer): coat_kill_gains (MECHR4: the adds killed a second, a lone boss 0).
# Read elsewhere: "Attacks that consume Blood-Soaked deal 3 to 6 Added Physical Damage per 10 Blood Loss on you"
# (UniqueBloodLossAppliesToBloodiedSkillsDamage1): parse-3 650ffa614, parse11_lines.blood_loss_added (PARSE20, 18 Dec).
BLOOD_SOAKED_SKILLS = frozenset({"Cyclone", "Arctic Cyclone", "Blade Plunge", "Perforate", "Worldcutter", "Sword Slash"})
SOAKED_ALWAYS = re.compile(r"^You are Blood-Soaked$", re.I)
SOAKED_AFTER_READY = re.compile(r"^Gain Blood-Soaked after using a Skill from Ready Stance$", re.I)
BLOOD_SOAKED_ENTRY = "model-mechr1-blood-soaked"


# (MECHR2) Sand-Ingrained, Blood-Soaked's Sand twin (KeywordPopups SandIngrained 701: "If you are not in Sand Stance,
# Skills that have extra effects when used in Sand Stance will Consume Sand-Ingrained to behave as if you were"); nothing
# read it (checked: grep of builder / engine / ledger for Sand-Ingrained / coated_in_sand, 16 Dec; UI14's catalog lists
# it as not read). Sources (checked: Mods / stat sets / PassiveSkills / BuffDefinitions users of always_coated_in_sand,
# gain_coated_in_sand_after_readied_skill_use, gain_sand_ingrained_after_applying_x_wind_blades,
# apply_coated_in_sand_on_killing_a_blinded_enemy, base_is_coated_in_sand, game 27404403; the 1.0 overlay's
# ModItemExclusive texts, 16 Dec; poe2db not checked: UNVERIFIED second source):
# - "You are Sand-Ingrained" (UniqueAlwaysCoatedInSand1, UniqueAlwaysCoatedInTimeSand1): every use;
# - "Gain Sand-Ingrained after using a Skill from Ready Stance" (UniqueGainCoatedInSandOnReadiedSkillUse1): one a Readied
#   use;
# - "Gain Sand-Ingrained after inflicting a total of 50 Wind Blades" (UniqueSandIngrainedAfterApplyingWindBlades1): the
#   main's Wind Blades a second (wind_blade_model's blades: the support's, the Unique +1, Slicing Winds' buff (MECHR8)
#   and (MECHR34) the main's / Sand of the Dunes' Sand Disk hits under "Hits from your Sand Disks inflict N Wind Blade";
#   a side skill's disks not counted, an undercount) / 50 (READING: a blade inflicted at the cap of 10 counts);
# - the Sand Coating support's "on killing a Blinded enemy" (SupportSandCoatedPlayer): coat_kill_gains (MECHR4).
# Consumers: the same skills as Blood-Soaked's (each 1.0 text gives a Sand Stance effect beside the Blood one).
# (MECHR2) Both coats are read as a CHANCE a use finds one: a coat is consumed by the next consumer use not already in
# that stance, which includes a plain Ready Stance use (the popup says "not in Blood / Sand Stance"; Ready Stance isn't),
# so a Readied use with Blood-Soaked becomes a Blood use and a Blood use with Sand-Ingrained a Blood-and-Sand use
# (coat_shares). Before, MECHR1 spent a soak only on a non-Readied use: min(1, 2r) for the after-Ready line, now
# r + (1 - r) r (a soak taken by a Readied use raises no Readied share, it turns it Blood). Per-use chances:
# Blood pb = 1 (always), else h + (1 - h) x min(1, r) with the after-Ready line (A67-335: none gained under Blood
# Harvest's h counts), else h; Sand ps = 1 (always), else min(1, (r u [after-Ready] + blades / 50) / u). MEDIUM-LOW.
SAND_ALWAYS = re.compile(r"^You are Sand-Ingrained$", re.I)
SAND_AFTER_READY = re.compile(r"^Gain Sand-Ingrained after using a Skill from Ready Stance$", re.I)
SAND_WIND = re.compile(r"^Gain Sand-Ingrained after inflicting a total of (\d+) Wind Blades$", re.I)


def coat_chances(texts: list[str], main_name: str | None, r: float, harvest: float = 0.0, uses: float = 0.0,
                 blades: float = 0.0, kills: tuple = (0.0, 0.0, ())) -> tuple[float, float, list[str]]:
    """(pb, ps, parts): the chance a use of the main skill finds Blood-Soaked / Sand-Ingrained (see above); `uses` its
    uses a second, `blades` the Wind Blades it inflicts a second; `kills` (MECHR4) coat_kill_gains' (Blood gains a
    second, Sand gains a second, parts) from killing Bleeding / Blinded adds."""
    r = min(max(float(r or 0.0), 0.0), 1.0)
    if not rules10.on() or main_name not in BLOOD_SOAKED_SKILLS:
        return 0.0, 0.0, []
    texts = [str(t).strip() for t in texts or ()]
    parts: list[str] = []
    h = min(max(float(harvest or 0.0), 0.0), 1.0)
    if any(SOAKED_ALWAYS.match(t) for t in texts):
        pb = 1.0
        parts.append("You are Blood-Soaked: every use")
    else:
        pb = h
        if h > 0:
            parts.append(f"Blood Harvest {h:.0%} of the fight")
        if any(SOAKED_AFTER_READY.match(t) for t in texts):
            pb = h + (1 - h) * r
            parts.append(f"Blood-Soaked after each Readied use ({r:.0%} of uses" + (
                f", {(1 - h) * r:.0%} outside Blood Harvest" if h > 0 else "") + ")")
    u = max(float(uses or 0.0), 0.0)
    kb, ks, kparts = (tuple(kills or ()) + (0.0, 0.0, ()))[:3]
    parts.extend(kparts or ())
    if pb < 1.0 and float(kb or 0.0) > 0 and u > 0:  # (MECHR4: Blood Reave's coats from Bleeding adds' kills)
        pb = pb + (1 - pb) * min(1.0, float(kb) / u)
    if any(SAND_ALWAYS.match(t) for t in texts):
        ps = 1.0
        parts.append("You are Sand-Ingrained: every use")
    else:
        gain = 0.0
        if any(SAND_AFTER_READY.match(t) for t in texts):
            gain += r * u
            parts.append(f"Sand-Ingrained after each Readied use ({r:.0%} of uses)")
        need = min((float(m.group(1)) for t in texts if (m := SAND_WIND.match(t))), default=0.0)
        if need > 0:
            got = max(float(blades or 0.0), 0.0) / need
            gain += got
            parts.append(f"Sand-Ingrained every {need:g} Wind Blades ({float(blades or 0.0):.2f} a second: "
                         f"{got:.3f}/s" + ("; no Wind Blades source: 0" if got <= 0 else "") + ")")
        gain += max(float(ks or 0.0), 0.0)  # (MECHR4: Sand and Death's coats from Blinded adds' kills)
        ps = min(1.0, gain / u) if u > 0 else 0.0
    return pb, ps, parts


# (MECHR2, AUDIT98 A67-347, an OVERCOUNT) a CHANNEL (Cyclone): a coat is consumed at a channel's START and enhances its
# window (CHANNEL_WINDOW, 6 s), so a coat's share of the channel's TIME is min(1, coated starts a second x 6 s), not the
# per-use chance (the spin rate isn't channel starts). Coated starts a second: "You are Blood-Soaked / Sand-Ingrained":
# one every 6 s, the player restarting the channel each window (a play strategy, said in the play guide: time 1);
# Blood Harvest h: its share h the same way; the after-Ready lines: one coat per Ready Stance use a second (`used`,
# r10_models10.readied_share's), Blood's outside Blood Harvest; Wind Blades: blades / 50 a second. Before, "You are
# Blood-Soaked" made the whole channel enhanced with no restart, the long-channel overcount the window fixed.
def channel_coat_shares(texts: list[str], main_name: str | None, window: float, used: float, harvest: float = 0.0,
                        blades: float = 0.0, kills: tuple = (0.0, 0.0, ())) -> tuple[float, float, list[str]]:
    """(blood, sand, parts): the shares of a channelled main skill's time a Blood-Soaked / Sand-Ingrained start
    enhances (see above)."""
    if not rules10.on() or main_name not in BLOOD_SOAKED_SKILLS or window <= 0:
        return 0.0, 0.0, []
    texts = [str(t).strip() for t in texts or ()]
    used, h = max(float(used or 0.0), 0.0), min(max(float(harvest or 0.0), 0.0), 1.0)
    parts: list[str] = []
    if any(SOAKED_ALWAYS.match(t) for t in texts):
        tb = 1.0
        parts.append(f"You are Blood-Soaked: restart the channel every {window:g} s")
    else:
        tb = h
        if h > 0:
            parts.append(f"Blood Harvest {h:.0%} of the fight (restarting each {window:g} s in it)")
        if any(SOAKED_AFTER_READY.match(t) for t in texts):
            tb = min(1.0, h + window * used * (1 - h))
            parts.append(f"Blood-Soaked after each Ready Stance use ({used:.3f}/s, {window:g} s each)")
    kb, ks, kparts = (tuple(kills or ()) + (0.0, 0.0, ()))[:3]  # (MECHR4: coats from killing Bleeding / Blinded adds)
    parts.extend(kparts or ())
    if tb < 1.0 and float(kb or 0.0) > 0:
        tb = min(1.0, tb + window * float(kb) * (1 - tb))
    if any(SAND_ALWAYS.match(t) for t in texts):
        ts = 1.0
        parts.append(f"You are Sand-Ingrained: restart the channel every {window:g} s")
    else:
        starts = used if any(SAND_AFTER_READY.match(t) for t in texts) else 0.0
        if starts > 0:
            parts.append(f"Sand-Ingrained after each Ready Stance use ({used:.3f}/s)")
        need = min((float(m.group(1)) for t in texts if (m := SAND_WIND.match(t))), default=0.0)
        if need > 0:
            starts += max(float(blades or 0.0), 0.0) / need
            parts.append(f"Sand-Ingrained every {need:g} Wind Blades ({float(blades or 0.0):.2f} a second)")
        starts += max(float(ks or 0.0), 0.0)
        ts = min(1.0, window * starts)
    return tb, ts, parts


def coat_shares(shares: dict[str, float], pb: float, ps: float) -> dict[str, float]:
    """The stance kinds after the coats (see above): each use not in Blood Stance finds Blood-Soaked at pb, each not in
    Sand Stance Sand-Ingrained at ps (independent): plain / ready -> blood, sand or both; blood -> both at ps; sand ->
    both at pb."""
    pb, ps = min(max(pb, 0.0), 1.0), min(max(ps, 0.0), 1.0)
    out = {"plain": 0.0, "ready": 0.0, "both": 0.0, "blood": 0.0, "sand": 0.0}
    for kind, w in shares.items():
        if w <= 0:
            continue
        if kind in ("plain", "ready"):
            out["both"] += w * pb * ps
            out["blood"] += w * pb * (1 - ps)
            out["sand"] += w * ps * (1 - pb)
            out[kind] += w * (1 - pb) * (1 - ps)
        elif kind == "blood":
            out["both"] += w * ps
            out["blood"] += w * (1 - ps)
        elif kind == "sand":
            out["both"] += w * pb
            out["sand"] += w * (1 - pb)
        else:
            out[kind] = out.get(kind, 0.0) + w
    return out


def blood_soaked_share(texts: list[str], main_name: str | None, r: float, harvest: float = 0.0,
                       uses: float = 0.0, blades: float = 0.0, kills: tuple = (0.0, 0.0, ())
                       ) -> tuple[float, float, str]:
    """(r', chained r', how): the main skill's share of uses counting as from Ready Stance with Blood-Soaked and (MECHR2)
    Sand-Ingrained (coat_chances: r' = 1 - (1 - r)(1 - pb)(1 - ps)); r' == r with no source or a main that doesn't
    consume them. `chained` (a row): an 'as if' use granting the after-Ready coats again: 1 once r' > 0."""
    r = min(max(float(r or 0.0), 0.0), 1.0)
    pb, ps, parts = coat_chances(texts, main_name, r, harvest, uses, blades, kills)
    if not parts:
        return r, r, ""
    out = 1 - (1 - r) * (1 - pb) * (1 - ps)
    texts = [str(t).strip() for t in texts or ()]
    chained = (1.0 if out > 0 else 0.0) if any(p.match(t) for t in texts for p in (SOAKED_AFTER_READY,
                                                                                  SAND_AFTER_READY)) else out
    return out, chained, (f"Blood-Soaked / Sand-Ingrained ({'; '.join(parts)}: a use finds Blood-Soaked {pb:.0%}, "
                          f"Sand-Ingrained {ps:.0%}) make {main_name} act as from Blood Stance / Sand Stance, which count as "
                          f"Ready Stance: {r:.0%} -> {out:.0%} of its uses Readied (row: an 'as if' use granting it "
                          f"again: {chained:.0%}); their Blood / Sand payoffs in the stance-variant row")


# (MECHR31, AUDIT104 A67-426, an UNDERCOUNT on the mapping clear; for the merge with parse-3's
# models.blood_stance_ground) Blade Plunge / Worldcutter make their Blood Ground only from Blood Stance (their 1.0 texts),
# and Blood-Soaked makes a use act as from it (KeywordPopups BloodSoaked: "Skills that have extra effects when used in
# Blood Stance will Consume Blood-Soaked to behave as if you were"). parse-3 counts the stance ENTRIES only (one use from
# Blood Stance an entry, on the one payoff skill whose ground covers most). This adds the coats, read by the existing
# coat model (coat_chances: "You are Blood-Soaked", Blood Harvest, the after-Ready line, Blood Coating's kills), not a
# second reader (AUDIT104 10:01): the chosen payoff's uses outside its entries find a coat at pb: min(u, e + (u - e) pb);
# each other payoff with pb > 0 gets its own entry at u x pb. Sand-Ingrained isn't read here (no Sand payoff in
# blood_stance_ground). Upper reading where two consumer skills share one non-permanent coat (each read as finding it
# at its own pb; "You are Blood-Soaked" and Blood Harvest's time share don't split): named in the how.
def soaked_stance_ground(stance: dict[str, tuple], grounds: dict[str, tuple], soaked: dict[str, tuple]
                         ) -> dict[str, tuple]:
    """(MECHR31, A67-426) parse-3's blood_stance_ground output `stance` {"<skill> (from Blood Stance)": (uses a second,
    how, seconds, radius m)} with the Blood-Soaked uses added: `grounds` {payoff skill: (its uses a second, its ground's
    seconds, radius m)} for every payoff (the values blood_stance_ground read), `soaked` {skill: (pb, how)} from
    coat_chances. Entries keep the 4-tuple form (radius last)."""
    out = dict(stance or {})
    chosen = None
    for key in out:
        if key.endswith(" (from Blood Stance)"):
            chosen = key[: -len(" (from Blood Stance)")]
    for name, (uses, seconds, radius) in (grounds or {}).items():
        pb, how = (soaked or {}).get(name, (0.0, ""))
        pb, uses = min(max(float(pb or 0.0), 0.0), 1.0), max(float(uses or 0.0), 0.0)
        if pb <= 0 or uses <= 0:
            continue
        shared = "; another coat consumer's uses not taken off (the upper reading)" if pb < 1 else ""
        if name == chosen:
            key = f"{name} (from Blood Stance)"
            rate, why, secs, rad = out[key]
            got = min(uses, rate + (uses - rate) * pb)
            out[key] = (got, f"{why}; Blood-Soaked on the rest at {pb:.0%} ({how}): {rate:.3f} -> {got:.3f}/s{shared}",
                        secs, rad)
        else:
            out[f"{name} (Blood-Soaked)"] = (uses * pb, f"its {uses:.2f} uses/s acting as from Blood Stance at {pb:.0%} "
                                             f"(Blood-Soaked: {how}){shared}", seconds, radius)
    return out


# (MECHR31, MECHR26's unread list rows 43 / 91, an UNDERCOUNT) Opening Blow damage lines. KeywordPopups OpeningBlow: "A
# Hit is considered an Opening Blow if the enemy hit is above a certain life threshold ... Unique at 95%". The passive
# tree's 1.0 lines "Opening Blows deal N% increased Damage" (24 / 60) and "Opening Blows have N% increased Critical Damage
# Bonus" (30 / 45), and UniqueDomhanMonk6's "Opening Blows deal 50% increased Damage": PoB parses none (screened on real
# PoB, POE2T32221: 0 mods each, no DPS moved, though the resolver's Opening Blow window turned the Full Life box on), and
# no code read them (checked: git grep of the open tips' builder / engine / ledger for the stat ids, "Opening Blow" and the
# lines' words: only conditions.OPENING_BLOW_TEXT, the window, and assassin.py's undefined-term note). Read here as PoB
# mods under the enemy's FullLife condition (PoB's Full Life box sets enemy Condition:FullLife, ConfigOptions 1681), so
# conditions' existing Opening Blow window (opening_blow_share: a Unique's shield and the top 5% of its Life) weighs them;
# the damage line on Hits only (an Opening Blow is a Hit; its ailments' share of the bonus not read: the lower side).
# Not read here (named): "N% increased Opening Blow Threshold" (UniqueDomhanMonk4: the window's size; which way the
# threshold moves the 95% is UNVERIFIED), "Freezes / Heavy Stuns targets with Opening Blows", "Gain N Life on dealing an
# Opening Blow", "N% increased Magnitude of Damaging Ailments you inflict with Opening Blows".
# (MECHR42, a DOUBLE MODEL: OVER) The ledger already rewrites both lines for PoB: tree10-b tread-b-opening-blows-damage
# ("... increased Damage with Hits against Enemies on Full Life", TREAD2 2acf80530, 10 Dec) and tree10-c's Critical
# Damage Bonus entry, on the tree and, where PoB ignores the line, on items (context.corrected_raw: an unconditional
# rewrite). MECHR31's screen (POE2T32221) put the line on a ring, where no rewrite runs, so it read "PoB parses none".
# Real PoB POE2T34652 (Boneshatter, First Approach + two Opening Strike Damage, the enemy Full Life box forced on):
# FullDPS 24.93 without the nodes, 82.74 with them and this model off (the ledger alone), 155.21 with it on (both).
# So a line a ledger rewrite covers (ledger.translate, tree or item) is left to it (a 0 row); this reads only a line
# no entry covers (e.g. a decimal value, which the entries' integer patterns don't match).
OPENING_BLOW_DAMAGE = re.compile(r"^Opening Blows deal (\d+(?:\.\d+)?)% increased Damage$", re.I)
OPENING_BLOW_CRIT = re.compile(r"^Opening Blows have (\d+(?:\.\d+)?)% increased Critical Damage Bonus$", re.I)
OPENING_BLOW_ENTRY = "model-mechr31-opening-blows"


def opening_blow_mods(texts: list[str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the Opening Blow damage lines (the note above); ([], []) without one or under 0.5."""
    if not rules10.on():
        return [], []
    from builder import ledger

    texts = [str(t).strip() for t in texts or ()]
    ours = [t for t in texts if OPENING_BLOW_DAMAGE.match(t) or OPENING_BLOW_CRIT.match(t)]
    covered = [t for t in ours if ledger.translate(t, tree=True) or ledger.translate(t)]
    texts = [t for t in texts if t not in covered]
    dmg = sum(float(m.group(1)) for t in texts if (m := OPENING_BLOW_DAMAGE.match(t)))
    crit = sum(float(m.group(1)) for t in texts if (m := OPENING_BLOW_CRIT.match(t)))
    if dmg <= 0 and crit <= 0:
        if not covered:
            return [], []
        return [], [{"label": "Opening Blows: their damage lines*", "value": 0, "confidence": "HIGH",
                     "entry": OPENING_BLOW_ENTRY,
                     "basis": (f"{len(covered)} line(s) read by the ledger's rewrite (tread-b-opening-blows-damage / "
                               "tree10-c's Critical Damage Bonus entry: PoB's Full Life Hit lines): one reader, 0 here "
                               "(MECHR42)")}]
    mods = ([raw_mod("Damage", "INC", dmg, enemy_condition="FullLife", hit_only=True)] if dmg > 0 else []) + (
        [raw_mod("CritMultiplier", "INC", crit, enemy_condition="FullLife", hit_only=True)] if crit > 0 else [])
    parts = ([f"{dmg:g}% increased Damage"] if dmg > 0 else []) + (
        [f"{crit:g}% increased Critical Damage Bonus"] if crit > 0 else [])
    return mods, [{"label": "Opening Blows: their damage lines*", "value": ", ".join(parts), "confidence": "MEDIUM",
                   "entry": OPENING_BLOW_ENTRY,
                   "basis": ("PoB reads none of these lines; applied to Hits against an enemy on Full Life, which the "
                             "Opening Blow window weighs (a Unique boss: its shield and its Life above 95%, KeywordPopups "
                             "OpeningBlow). Not read: the Opening Blow Threshold line, Freeze / Heavy Stun / Life on "
                             "Opening Blows, and the bonus on the ailments those Hits inflict"),
                   "play": "Open on the boss with your hardest Hit: the bonus counts only while it is above 95% of its Life"}]


# --- Greentusk (1.0 unique sword, GreentuskUnique, one stat over three lines; the overlay's ModItemExclusive 6378) ------
# "Hits do not remove the Parried Debuff while in your Main Hand": a main skill that consumes Parried (models.
# PARRY_CONSUMERS) keeps it on for its hits with the main hand. Read as models.parried_keep's chance not to consume,
# raised to 1 - (1 - keep)(1 - w), w the main hand's share of the main skill's hits (hand_weight: 1 alone, 0.5
# alternating: the off hand's hits still consume; 0 both at once, A67-367), capped at parried_keep's 0.99. Only when Greentusk is the
# Weapon 1 item ("while in your Main Hand"). "All Hits count as Consuming the Parried Debuff while in your Main Hand" (FIX3,
# U442): every main-hand hit on a Parried boss feeds what asks for a use of Parried. Engage, Disengage, Bloodied Blade,
# Gladiator's Prowess and the Frenzied Riposte support had that already, by this chance alone (consume_gain at the plan's share
# of their hits); Ancestral Advantage was held to one a Parried (greentusk_consumes lifts it; its own 2 s stands). A second
# Greentusk in the off hand (FIX6, U442, 1 Jan 2027: counted since MECHR4, which the notes denied): its Engage puts Parried on and
# this chance, 50% with alternating hands, gives each Parried two consuming uses instead of one (greentusk_engage_option's `keep`).
# Not read (named): whether a hit "counted as Consuming" starts the 1 s of immunity (UNVERIFIED). "Engage applies Parried on
# Hit while in Off-hand": greentusk_engage below. MEDIUM. (checked: the Parried stat ids in game 27404403: consume_parried_on_hit
# and chance_to_not_consume_parried_% are the skills' own; Greentusk's stat is its own line, 16 Dec.)
GREENTUSK_KEEP = re.compile(r"^Hits do not remove the Parried Debuff while in your Main Hand$", re.I)
GREENTUSK_CONSUMES = re.compile(r"^All Hits count as Consuming the Parried Debuff while in your Main Hand$", re.I)
GREENTUSK_ALL = os.environ.get("POE2_GREENTUSK_CONSUMES", "1") != "0"


def greentusk_consumes(build) -> float:
    """(FIX3, U442) The share of the main skill's hits that count as Consuming Parried whether they remove it or not: its
    main-hand hits with Greentusk there (hand_weight); 0 without it."""
    if not GREENTUSK_ALL or not rules10.on():
        return 0.0
    try:
        lines = [e for e in build.call("sourceLines")["lines"] if e.get("source") == "item:Weapon 1"
                 and GREENTUSK_CONSUMES.match(str(e.get("text") or "").strip())]
        return max((hand_weight(e["source"], build.call("stats", fields=HAND_FIELDS)) for e in lines), default=0.0)
    except (KeyError, TypeError, AttributeError):  # (a stand-in build without the reads)
        return 0.0


def greentusk_keep(entries: list[dict], hands: dict | None, keep: float) -> float:
    """parried_keep's chance raised by Greentusk in the main hand (see above)."""
    if not rules10.on():
        return keep
    w = max((hand_weight(e.get("source"), hands) for e in entries or ()
             if GREENTUSK_KEEP.match(str(e.get("text") or "").strip()) and e.get("source") == "item:Weapon 1"),
            default=0.0)
    # (MECHR3, AUDIT98 A67-367, an OVERCOUNT: keep 0.99 under both hands at once) both hands hitting together: the off
    # hand's simultaneous hit consumes and removes Parried, so the main hand keeps nothing (KW 176 Consume: "Only one
    # Consumption benefit can occur at once"): weight 0 there; alternating hands keep their 0.5
    from builder.search.models import number

    if w > 0 and number((hands or {}).get("DualWieldDoubleHits")) > 0 and (hands or {}).get("OffHandHitChance") is not None:
        w = 0.0
    return min(0.99, 1 - (1 - min(max(keep, 0.0), 1.0)) * (1 - w)) if w > 0 else keep


# --- Ready / Blood / Sand Stance variant stat sets (1.0; the manager 16 Dec 05:21) ---------------------------------
# PoB's 1.0 overlay gives the Sword skills a stat set per stance effect; the search scores ONE set (the best: maybe a
# variant on every use, an OVERCOUNT, or the plain set, the stance effects lost, an UNDERCOUNT). Here the main skill's
# uses are split by stance, from the build's own rates (r10_models10: readied_share r, the share of its uses from Ready
# Stance; stance_entries' Blood / Sand entries a second, each capped within r; Blood-Soaked's added share counted as
# Blood), and each kind of use is scored from its sets (setRates: a set's per-use damage = TotalDPS / Speed, its use time
# 1 / Speed), the average over the uses against the scored set's TotalDPS, as DPS MORE on the main.
# Each kind: (the set the use performs, [sets it adds]); from the skills' 1.0 texts (overlay Skills descriptions) and
# the sets' stats (checked 16 Dec):
# - Sword Slash (the default Sword attacks): "Fires a shockwave if used in Ready Stance, a blood wave from Blood Stance,
#   or a sand disk from Sand Stance": the Strike plus that one set.
# - Perforate: "Using this Skill from Ready Stance immediately performs the Final Strike, and ... the drill's first Hit
#   against each enemy ... a Blood Nova if you are in Blood Stance" (+ Sand Disks from Sand Stance, is_sand_disk_stat_set):
#   Drill, + Blood Waves / Sand Disks. A plain use: a third of its three-use series (MISSING6, strikes.SERIES; was the
#   scored set), and the Final Strike's own Hit with the drill's.
# - Haemorrhage: "The Final Strike ... is performed immediately if you use this Skill from Ready Stance": Final Strike.
# - Charged Slash: "If used from Ready Stance, instead perform a spinning slash that creates Chaining Projectiles":
#   Readied Spin + Projectiles.
# - Cyclone / Arctic Cyclone: "Using this Skill from Blood or Sand Stances causes blood waves or sand disks to fly out for
#   the first few seconds of Channelling": the Blood- / Sand-Enhanced set for the use (LOW: the whole channel taken as
#   enhanced; "the first few seconds" of a long channel would be less: an OVERCOUNT there, named). Plain Ready: no effect.
# - Worldcutter: "Using this Skill from Blood or Sand Stances creates Blood Ground or a damaging wall of wind": the
#   Blood-Enhanced set (the Strike + its ground) / the Strike + the Sand-Enhanced wall (MECHR28: PoB's Sand-Enhanced set
#   is the wall alone).
# Not read here: Blade Plunge's Blood Ground / Sand Disks (its channel / Buried Blade combo; MECHR14:
# plunge_blood_ground scores its Blood Ground, plunge_disks counts its disks), Gladiator's
# Prowess's and Bloodied Blade's sets (they enter the stance). No double count with buried.py: its disk_supply counts
# disks and scores none (checked: no caller outside buried.py, 16 Dec).
STANCE_VARIANTS: dict[str, dict[str, tuple[str | None, tuple[str, ...]]]] = {
    "Sword Slash": {"ready": (None, ("Shockwave",)), "blood": (None, ("Blood Wave",)), "sand": (None, ("Sand Disk",))},
    "Perforate": {"ready": ("Drill", ()), "blood": ("Drill", ("Blood Waves",)), "sand": ("Drill", ("Sand Disks",))},
    "Haemorrhage": {"ready": ("Final Strike", ()), "blood": ("Final Strike", ()), "sand": ("Final Strike", ())},
    "Charged Slash": {k: ("Readied Spin", ("Projectiles",)) for k in ("ready", "blood", "sand")},
    # (MECHR2, AUDIT98 A67-345) Cyclone's Blood- / Sand-Enhanced sets are the blood wave / sand disk sets, not the spin:
    # an enhanced second is the spin PLUS the added set at its own spawn rate (ADD_EVERY), not the added set alone at
    # the spin's Speed (POE2T30112 printed Speed 2.60 for all three sets)
    "Cyclone": {"blood": (None, ("Blood-Enhanced",)), "sand": (None, ("Sand-Enhanced",))},
    "Arctic Cyclone": {"blood": (None, ("Blood-Enhanced",)), "sand": (None, ("Sand-Enhanced",))},
    # (MECHR28 row 4; an UNDERCOUNT before) a Sand Stance use is the Strike PLUS the wall: PoB's Sand-Enhanced set is the
    # wall's one hit alone (POE2T32019: AverageDamage 9.5 against the Strike's 86.2; its levels' "Attack Damage" 24-37%,
    # poe2db Worldcutter, 17 Dec), so reading it as the set the use performs dropped the Strike. Blood-Enhanced is the
    # Strike's hit + the Blood Ground (POE2T32019: TotalDPS equal to the Strike's, TotalDot 126): it stays the use's set.
    "Worldcutter": {"blood": ("Blood-Enhanced", ()), "sand": (None, ("Sand-Enhanced",))},
}
# (MECHR4, the manager 16 Dec 10:51; a possible OVER / UNDER before) Sand Scour as the main skill: PoB scores ONE of its
# two sets ("Strike" or "Sand Disks") on every use, but its disks come only from a use that Consumes a Frenzy Charge (1.0
# ActiveSkills channelled_sand_scour: "Consumes a Frenzy Charge if possible to additionally fire Sand Disks"; its Sand
# Disks set: sand_disk_base_number_of_disks_to_create 3, a hit every 0.15 s for 1.4 s). Here each use is the Strike, and
# a Frenzy use adds the Sand Disks set x3 (PoB's set is one disk's hit: nothing in the overlay maps the disk count,
# checked grep outside Data/Skills, 16 Dec), at f = min(1, Frenzy Charges reaching it / its uses) (frenzy_shares); one
# hit a disk on the boss (LOW, as Eroding Sands' reading). No Frenzy source: every use the Strike alone.
FRENZY_VARIANTS: dict[str, dict[str, tuple[str | None, tuple[str, ...]]]] = {
    "Sand Scour": {"frenzy": (None, ("Sand Disks",))},
}
ADD_COUNT = {"Sand Scour": {"Sand Disks": 3.0}}  # (sets a use adds more than once: the disks a Frenzy use fires)


def add_count(main: str, added: str, more: float = 0.0) -> float:
    """How often one use adds the set `added` (ADD_COUNT; `more`: missing6.more_disks)."""
    count = ADD_COUNT.get(main, {}).get(added)
    return 1.0 if count is None else count + max(more, 0.0)




def frenzy_shares(uses: float, frenzy: float) -> dict[str, float]:
    """{'plain', 'frenzy'}: the share of a FRENZY_VARIANTS main's uses that Consume a Frenzy Charge."""
    u = max(float(uses or 0.0), 0.0)
    f = min(1.0, max(float(frenzy or 0.0), 0.0) / u) if u > 0 else 0.0
    return {"plain": 1.0 - f, "frenzy": f}


STANCE_BASE = {"Sand Scour": "Strike", "Sword Slash": "Strike", "Perforate": "Strikes", "Haemorrhage": "Normal Strikes", "Charged Slash": "Base",
               "Cyclone": "Cyclone", "Arctic Cyclone": "Arctic Cyclone", "Worldcutter": "Strike"}
STANCE_VARIANT_ENTRY = "model-mechr1-stance-variants"


# (MECHR2, AUDIT97 A67-341) Gladiator's Prowess with a Frenzy Charge enters Blood AND Sand Stance at once: its text
# "automatically enter Blood and Sand Stance" and the 1.0 buff blood_and_sand_stance ("You are in Blood and Sand Stance",
# BuffDefinitions 3586, beside blood_stance 1203 / sand_stance 1204; checked: game 27404403 BuffDefinitions and the 1.0
# overlay's act_str.lua GladiatorsProwess description, 16 Dec). So its entries are ONE kind of use, "both" (the Blood and
# the Sand payoff on the same use), not some Blood and the rest Sand; its uses without a charge stay plain Ready (its
# Parried / Heavy Stun routes not read: an undercount, as r10_models10.stance_entries says). Its other uses before were
# Sand (the OVERCOUNT: r - blood went to Sand).
BOTH_STANCES = frozenset({"Gladiator's Prowess"})


def both_entries(entering: dict[str, tuple[float, float, str]]) -> float:
    """Blood-and-Sand Stance entries a second among r10_models10.stance_entries' `entering` (BOTH_STANCES' skills: the
    Frenzy Charges reaching them, capped at their uses); stance_entries counts each in its Sand AND its Blood total."""
    out = 0.0
    for name, (uses, frenzy, *_) in (entering or {}).items():  # (MECHR26: a 4th, its Parried consumes, not a both-stance entry)
        if name in BOTH_STANCES and float(uses or 0) > 0:
            out += min(max(float(frenzy or 0), 0.0), float(uses))
    return out


# (A67-345) the added sets' spawn intervals, seconds (1.0 data: cyclone_blood_coating_wave_frequency_ms 620,
# cyclone_sand_coating_disk_frequency_ms 333 on CyclonePlayer / ArcticCyclonePlayer, the overlay's act_str.lua; a set's
# per-"use" damage taken as one wave / one disk, LOW)
# (TRAIN195 U213, an UNDERCOUNT before: the interval was fixed) the waves' interval falls with the build's Attack Speed, the disks' does
# not. Two sources: the game's own text (27643583, statdescriptions .../cyclone/statset_2.csd, stat cyclone_blood_wave_scale_display_stat,
# on both skills' Blood-Enhanced sets): "Modifiers to Attack Speed also apply to wave creation rate"; poe2db.tw/us/Cyclone: the same line
# under "Sends out 1 wave every 0.62 seconds in a spiral". The disks' set has no such line (checked: statset_1.csd whole; poe2db's page).
# The factor is PoB's own speed divisor for the skill (the bridge's useRates speedMod: increased x more), so what it leaves out isn't
# counted: the gem's 330% of base, the weapon's own rate (a local "increased Attack Speed" is in that) and Action Speed. Our hand mods that
# carry time lost as less Speed are in it, as they are in the spin's own rate: no wave leaves you while you don't spin.
# While Dual Wielding both gems have "35% less Attack Speed" (active_skill_attack_speed_+%_final_while_dual_wielding -35, every set): a
# modifier to Attack Speed by its words, so it's in; whether the game counts the gem's own line for the waves is UNVERIFIED, a row says it.
ADD_EVERY = {m: {"Blood-Enhanced": 0.62, "Sand-Enhanced": 0.333} for m in ("Cyclone", "Arctic Cyclone")}
AT_ATTACK_SPEED = frozenset({"Blood-Enhanced"})
DUAL_WIELD_SPEED = {"Cyclone": 0.65, "Arctic Cyclone": 0.65}


def add_every(name: str, speed: dict | None = None) -> dict[str, float]:
    """ADD_EVERY's seconds for `name` at the build's Attack Speed modifiers: `speed`, the skill's useRates row (its speedMod; none read: x1)."""
    x = float((speed or {}).get("speedMod") or 0.0)
    return {a: s / x if a in AT_ATTACK_SPEED and x > 0 else s for a, s in ADD_EVERY.get(name, {}).items()}


def wave_speed_text(name: str, speed: dict | None = None) -> str:
    """The words for a row whose waves the build's Attack Speed moved; "" where nothing changed."""
    base, now = ADD_EVERY.get(name, {}).get("Blood-Enhanced"), add_every(name, speed).get("Blood-Enhanced")
    if not base or abs(now - base) < 1e-9:
        return ""
    own = DUAL_WIELD_SPEED.get(name) if (speed or {}).get("weapons") in ("both", "alternate") else None
    return f"{base:g} s at your Attack Speed modifiers x{base / now:.2f}" + (
        f", its own {1 - own:.0%} less while Dual Wielding in it; if that line doesn't slow the waves, UNVERIFIED, one every {now * own:.3g} s" if own else "")
# (MECHR3, AUDIT99 A67-371, a possible UNDERCOUNT, LOW) a sand disk lives base_skill_effect_duration 1200 ms and hits
# every sand_disk_hit_frequency_ms 150 (the Sand-Enhanced set's constantStats): up to 8 hits on a target it stays on.
# The headline reads ONE hit a disk (PoB's set is one hit): how long a disk flying out stays on the boss is UNVERIFIED
# (no travel speed in the data); a row gives the 8-hit reading. Recheck: r10/recheck/MECHR3.md.
# (MECHR7, the manager 16 Dec 13:12 row 1; RESEARCH117 A7) the row for EVERY moving disk a stance / Frenzy use adds, by
# main skill: the most hits a disk can land = its hits at 0, 150, 300 ... ms before it ends = ceil(duration / 150)
# (a hit at 0 ms counted here, UNVERIFIED; the headline stays ONE hit a moving disk). 1.0 GrantedEffectStatSets
# (game 27404403; MECHR6's scan, poe2db agrees on the 150 ms): MeleeReadiedSlashSandPlayer (Sword Slash's "Sand Disk")
# 1400 ms -> 10; PerforateFinalStrikeMiniSandPlayer (Perforate's "Sand Disks") 400 ms -> 3; ChannelledSandScourSandSlash
# (Sand Scour's "Sand Disks") 1400 ms -> 10; Cyclone / Arctic Cyclone's Sand-Enhanced 1200 ms -> 8. None of these sets
# carries sand_disks_do_not_move (they fly), so no headline above 1 without a travel speed the data doesn't give.
DISK_MAX_HITS = {"Sword Slash": {"Sand Disk": 10}, "Perforate": {"Sand Disks": 3}, "Sand Scour": {"Sand Disks": 10},
                 "Cyclone": {"Sand-Enhanced": 8}, "Arctic Cyclone": {"Sand-Enhanced": 8},
                 # (MECHR28 row 4, GEMR28's note) Worldcutter's sandstorm ("a damaging wall of wind"): WorldcutterPlayer
                 # set 3 base_skill_effect_duration 1200, world_cutter_sand_hit_frequency_ms 150 (its own stat, not
                 # sand_disk_hit_frequency_ms; the 1.0 overlay act_str.lua; poe2db: "Sandstorm duration is 1.2 seconds",
                 # "Sandstorm hits every 0.15 seconds"). Whether it moves: UNVERIFIED (neither source says), so the
                 # headline stays ONE hit as a flying disk's, the row every hit. Its duration line reads
                 # skill_effect_duration (worldcutter_statset_2), so Skill Effect Duration may add hits (not read: LOW).
                 "Worldcutter": {"Sand-Enhanced": 8}}
DISK_HITS_MAX = {"Sand-Enhanced": 1200 // 150}  # (MECHR3's name, kept for its readers: Cyclone's row)
# (MECHR7; the manager's RULING 16 Dec 15:35; RESEARCH118 V1, scratch/research118/answers.txt) THE HEADLINE for a
# moving disk: its hits on the boss from its path. LOW-MEDIUM: measured from 2 clips. A disk decelerates evenly to a stop
# over its life L: x(t) = x0 + D (2u - u^2), u = t / L, D = 2.6 m (RESEARCH118's base, range 2.0-3.5 m, over a 1.4 s life;
# other lives at the same mean speed, LOW) x (1 + the build's own increased Sand Disk Travel Distance). Its radius grows
# r0 x sqrt(1 + 1.5 u) (sand_disk_final_area_of_effect_+%_final 150; r0 the set's active_skill_base_area_of_effect_radius
# / 10; the build's area lines not read, a cautious reading). Aimed at a boss of hit radius r_b whose centre is r_b + 1 m
# away (melee), it hits at each 150 ms tick t = 0, 0.15 ... < L with |x - (r_b + 1)| <= r + r_b. Skill Effect Duration
# is NOT taken to lengthen a disk's life (UNVERIFIED, RESEARCH118). 1.0 sets (game 27404403): {main: {set: (life s,
# r0 m, spawn ahead x0 m)}}; x0 1.0 m for Sand Scour (RESEARCH118 clip 2) and Perforate (its final strike lands ahead
# of the character, LOW, unmeasured), else 0.
DISK_TRAVEL_BASE_M, DISK_TRAVEL_LIFE_S, DISK_AREA_GROWTH, DISK_TICK_S = 2.6, 1.4, 1.5, 0.15
DISK_PATH = {"Sword Slash": {"Sand Disk": (1.4, 1.4, 0.0)}, "Perforate": {"Sand Disks": (0.4, 0.5, 1.0)},
             "Sand Scour": {"Sand Disks": (1.4, 0.7, 1.0)}, "Gladiator's Prowess": {"Sand Disks": (1.4, 0.7, 1.0)},
             "Cyclone": {"Sand-Enhanced": (1.2, 0.9, 0.0)}, "Arctic Cyclone": {"Sand-Enhanced": (1.2, 0.9, 0.0)}}
# (MECHR30, the RESEARCH125 B4 answer, 17 Dec, MEDIUM-LOW, video queued: RE-CHECK) Worldcutter's sandstorm ("a damaging
# wall of wind", WorldcutterPlayer set 3: 1.2 s, world_cutter_sand_hit_frequency_ms 150) has no movement or projectile
# stat, so it STAYS where it forms: the headline lands every hit, ticks at 0, 0.15 ... s before its end (8 at 1.2 s);
# its duration reads skill_effect_duration, which the build's Skill Effect Duration lengthens (HIGH, the standard stat:
# PoB's DurationMod for the main skill), so more hits. The row: one hit a storm (the moving reading, MECHR28's headline).
# (MECHR30, the manager 17 Dec item 5) Eroding Sands does NOT reach the storm: it needs SkillType.CreatesSandDisk, and
# WorldcutterPlayer lacks it in every 1.0 data drop (checked: requireSkillTypes in sup_str.lua 9881 / sup_dex.lua 6592;
# the type sits only on Blade Plunge, Sand Scour, Cyclone, Arctic Cyclone, Perforate, Gladiator's Prowess, Sandblast, the
# Sword Slash variants and SandDiskPlayer, games 27312575-27464856, no addSkillTypes adds it; poe2db Eroding_Sands' 11
# supported entries omit Worldcutter and its page calls it a Sandstorm, 17 Dec). So variant_disks gives it no disks
# and the storm's duration moves only its own damage (here and side_stance_more), not Eroding Sands.
# An UNDERCOUNT before for a Worldcutter whose Sand use forms the storm at the boss (melee).
STATIONARY_STORM = {"Worldcutter": {"Sand-Enhanced": 1.2}}


def stationary_hits(life: float, duration_mod: float = 1.0) -> int:
    """Hits a stationary storm of base `life` s lands on a target inside it, at 0, 0.15 ... s before it ends."""
    span = max(float(life), 0.0) * max(float(duration_mod or 1.0), 0.0)
    return max(1, math.ceil(span / DISK_TICK_S - 1e-9))


DISK_TRAVEL_LINE = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Sand Disk Travel Distance$", re.I)


def disk_travel_pct(lines: list[str]) -> tuple[float, str]:
    """(the build's increased Sand Disk Travel Distance, %, how): every "N% increased / reduced Sand Disk Travel
    Distance" line summed (RESEARCH118's sources: tree, jewels, the Domhan soul)."""
    total, seen = 0.0, []
    for line in lines or ():
        m = DISK_TRAVEL_LINE.match(str(line).strip())
        if m:
            v = float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
            total += v
            seen.append(f"{v:+g}%")
    return total, (" ".join(seen) if seen else "none")


def disk_path_hits(life: float, r0: float, x0: float, travel_pct: float, boss_r: float) -> int:
    """A moving disk's hits on the boss from its path (see DISK_PATH above)."""
    dist = DISK_TRAVEL_BASE_M * life / DISK_TRAVEL_LIFE_S * max(0.0, 1 + travel_pct / 100)
    centre, n, k = boss_r + 1.0, 0, 0
    while k * DISK_TICK_S < life - 1e-9:
        u = k * DISK_TICK_S / life
        x, r = x0 + dist * (2 * u - u * u), r0 * math.sqrt(1 + DISK_AREA_GROWTH * u)
        n += abs(x - centre) <= r + boss_r + 1e-9
        k += 1
    return n


def boss_hit_radius(build) -> float:
    """The scored boss's hit radius in metres (bosses.hit_radius of the request's boss, else DEFAULT), as
    Assumptions.spread_boss_radius reads it."""
    from builder.search import bosses
    boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
    return bosses.hit_radius({"_boss": boss})[0]


def path_disk_hits(got: tuple, main: str | None, lines: list[str], boss_r: float) -> tuple:
    """(MECHR7, the manager 16 Dec 16:11 row 2: Eroding Sands with Sand Scour / Gladiator's Prowess as the main read
    one hit a disk, an UNDERCOUNT) frenzy_disks' (disks a second, a disk's max hits, how) as disk HITS on the boss a
    second: each disk at its path's hits (disk_path_model)."""
    rate, most, how = got[:3]
    n = next(iter(disk_path_model(main, lines, boss_r)[0].values()), 1)
    if float(rate or 0.0) <= 0 or n == 1:
        return got
    return (rate * n, most, f"{how} x {n} hit(s) a disk on the boss from its path (LOW-MEDIUM, RESEARCH118)",
            *got[3:])


def disk_path_model(main: str | None, lines: list[str], boss_r: float, duration_mod: float = 1.0
                    ) -> tuple[dict[str, int], str]:
    """({set: hits a disk on the boss}, how) for the main skill's moving disks; {} for a main with none. (MECHR30) A
    stationary storm (STATIONARY_STORM): every hit over its life x `duration_mod` (PoB's DurationMod)."""
    storm = STATIONARY_STORM.get(main or "") or {}
    if storm:
        hits = {a: stationary_hits(life, duration_mod) for a, life in storm.items()}
        return hits, (f"{', '.join(f'{a} {n} hit(s)' for a, n in hits.items())} a sandstorm: it stays where it forms "
                      f"(RESEARCH125 B4: no movement stat, MEDIUM-LOW, RE-CHECK), a hit every {DISK_TICK_S:g} s over "
                      f"its {next(iter(storm.values())):g} s x{float(duration_mod or 1.0):.3g} Skill Effect Duration")
    path = DISK_PATH.get(main or "") or {}
    if not path:
        return {}, ""
    pct, how = disk_travel_pct(lines)
    hits = {a: disk_path_hits(life, r0, x0, pct, boss_r) for a, (life, r0, x0) in path.items()}
    return hits, (f"{', '.join(f'{a} {n} hit(s)' for a, n in hits.items())} a disk from its path (LOW-MEDIUM: "
                  f"measured from 2 clips, RESEARCH118: {DISK_TRAVEL_BASE_M:g} m base x (1 {pct:+g}% Sand Disk Travel "
                  f"Distance: {how}), decelerating over its life, against the boss's {boss_r:g} m hit radius in melee)")


def stance_shares(r: float, u: float, blood: float, sand: float, soaked: float = 0.0, both: float = 0.0
                  ) -> dict[str, float]:
    """{'plain', 'ready', 'both', 'blood', 'sand'}: the main skill's uses by stance. `r` its Readied share (with
    Blood-Soaked's); `u` its uses a second; `blood` / `sand` Blood / Sand Stance entries a second (stance_entries' totals,
    `both` included in each); `both` Blood-and-Sand entries a second (both_entries); `soaked` the part of r Blood-Soaked
    added (as Blood)."""
    r = min(max(r, 0.0), 1.0)
    per = (lambda x: max(x, 0.0) / u) if u > 0 else (lambda x: 0.0)
    both = min(max(both, 0.0), blood, sand)
    bs = min(r, per(both))
    b = min(r - bs, per(blood - both) + soaked)
    s = min(r - bs - b, per(sand - both))
    return {"plain": 1 - r, "ready": r - bs - b - s, "both": bs, "blood": b, "sand": s}


# (MECHR1, the manager 16 Dec 05:35) Cyclone / Arctic Cyclone: "Using this Skill from Blood or Sand Stances causes blood
# waves or sand disks to fly out for the first few seconds of Channelling": the 1.0 data's cyclone_empower_duration_ms
# 6000 on CyclonePlayer / ArcticCyclonePlayer (export 27404403; its stat text "Blood and Sand enhancements last {0}
# seconds" gives the number (AUDIT98 A67-344's NIT: an earlier note here said no text did);
# whether Skill Effect Duration stretches it is UNVERIFIED, taken as fixed). One stance entry enhances at most 6 s of
# channelling, so the enhanced share is of TIME, not of uses: Blood min(1, Blood entries a second x 6 s + Blood-Soaked's
# share), Sand min(the rest, Sand entries a second x 6 s); the channel before the next entry is plain (the build's own
# channel length: 1 / entries a second). Worldcutter has no window (its text: "creates Blood Ground or a damaging wall
# of wind" per use: the per-use share stays).
CYCLONE_WINDOW_S = 6.0  # cyclone_empower_duration_ms
CHANNEL_WINDOW = {"Cyclone": CYCLONE_WINDOW_S, "Arctic Cyclone": CYCLONE_WINDOW_S}
# (MECHR1, the manager 16 Dec 05:35) each kind of use weighed by its TOTAL damage: the hit (TotalDPS) and the ailments /
# DoT the set's own calculation gives (BleedDPS, IgniteDPS, PoisonDPS, TotalDot: setRates), each per use (/ Speed). The
# hits go on as PoB's DPS MORE (a repeat-style multiplier: it moves the ailments only partly, POE2T30104: CombinedDPS
# +6.7% for +17% hits); the ailments as their own Damage MORE on damage over time (ModFlag.Dot, which PoB's ailment cfg
# carries, CalcOffence 5212; a Hit-flag Damage MORE would not do: PoB builds ailments from the stored hit,
# calcMinMaxUnmitigatedAilmentSourceDamage), each at its own ratio, up or down (MEDIUM-LOW: the DPS MORE's partial
# ailment push counted on top, small). (POE2T30106: folding an ailment fall into the hit MORE clamped Perforate's hits to
# -100%: replaced by this split.)
AILMENT_FIELDS = ("BleedDPS", "IgniteDPS", "PoisonDPS", "TotalDot")
# (FIX5, U500; AUD1's find of 31 Dec 2026, both ways: Perforate x1.7 too high on one recorded build) That Damage MORE with the Dot flag
# never reached Bleeding, Ignite or Poison: PoB builds them from the stored hit x AilmentMagnitude x AilmentEffect x their rate x how many
# stand (CalcOffence 5040-5063, 5349-5406) and asks no "Damage" line for them; it moves a skill's OWN damage over time alone (6109).
# Our own real runs say the same (POE2T14121: Fireball's Ignite unmoved by a Dot line; POE2T31346). So the Bleeding stayed the scored
# set's, whatever the stances did, and side_stance_more even lifted the hits to make up for a cut that never came. Now each ailment
# gets its own line, "AilmentEffect" under its keyword (what PoB asks for Bleeding, Ignite and Poison there and nowhere else: checked,
# grep over its src/Modules; Shock and Chill ask "AilmentMagnitude"), from the scored set's ailment to the average's. PoB's DPS MORE
# itself moves an ailment only where its stacks aren't full (5254): that part is taken out by the set's own StackPotential. The skill's
# own damage over time keeps the Dot line, and the DPS MORE moves it only where it stacks (6139). POE2_STANCE_AILMENTS=0: as before.
STANCE_AILMENTS = os.environ.get("POE2_STANCE_AILMENTS", "1") != "0"
AILMENTS_OF = {"BleedDPS": "Bleed", "IgniteDPS": "Ignite", "PoisonDPS": "Poison"}
# (FIX6, U852; U500's rest, found on real PoB: build 1029's Bleeding stood at 67 where its uses' average is 51) An ailment whose stacks are
# full still grows with the DPS MORE: PoB counts that line into the stacks, and the more of them compete, the better the strongest one's
# roll (RollAverage, CalcOffence 5140-5148) and the likelier it is a critical's (5187). Neither can be worked out from a row (it lacks the
# hit's two ends), so the engine is asked for the scored set with that line on it (bridge.setRates' `only` and `dps`), only where the
# stacks go past full. POE2_STANCE_STACKS=0: the cap alone, as in 09cc88f24
STANCE_STACKS = os.environ.get("POE2_STANCE_STACKS", "1") != "0"
AT_DPS = "_at_dps"  # (a setRates row's key: the set's row with the DPS MORE of x times on it)


def stance_sets(build, index: int, active: int, tag: str) -> list[dict]:
    """(U500, U852) The setRates rows of the skill's sets without the lines of `tag`, each able to ask the engine for itself at x times the
    DPS (AT_DPS)."""
    def at_dps(label: str):
        return lambda x: next(iter(build.call("setRates", index=index, active=active, without=[tag], only=label,
                                              dps=round(100 * (x - 1), 4))["sets"]), None) or {}

    sets = build.call("setRates", index=index, active=active, without=[tag])["sets"]
    return [{**s, AT_DPS: at_dps(s["label"])} if s.get("label") else s for s in sets] if STANCE_STACKS else sets


def ailment_lines(skill: str | None, tag: str, was: dict[str, float], now: dict[str, float], dps: float,
                  row: dict) -> tuple[list[dict], float]:
    """(U500) (mods that bring `skill`'s damage a second by AILMENT_FIELDS from `was` (the scored set's) to `now` beside a DPS MORE
    of x`dps`, what no line can bring because the scored set has none of it). `row`: the scored set's own setRates row."""
    mods, rest, lifted = [], 0.0, None
    for field in AILMENT_FIELDS:
        a, b = max(float(was.get(field) or 0.0), 0.0), max(float(now.get(field) or 0.0), 0.0)
        if field == "TotalDot":
            moved = dps if row.get("DotCanStack") else 1.0
        else:
            full = float(row.get(f"{AILMENTS_OF[field]}StackPotential") or 0.0)
            moved = min(1.0, full * dps) / min(1.0, full) if full > 0 else dps
            if a > 0 and full * max(dps, 1.0) > 1 + 1e-9 and abs(dps - 1) > 1e-9 and callable(row.get(AT_DPS)):  # (U852)
                lifted = row[AT_DPS](dps) if lifted is None else lifted
                if float(lifted.get(field) or 0.0) > 0 and float(row.get(field) or 0.0) > 0:
                    moved = float(lifted[field]) / float(row[field])
        if a <= 0 or moved <= 0:
            rest += b
            continue
        if abs(b / a / moved - 1) < 1e-9:
            continue
        more = max(-100.0, 100 * (b / a / moved - 1))
        mods.append(raw_mod("Damage", "MORE", more, skill, tag=tag, mod_flags=["Dot"]) if field == "TotalDot" else
                    raw_mod("AilmentEffect", "MORE", more, skill, tag=tag, keywords=[AILMENTS_OF[field]]))
    return mods, rest


def channel_shares(window: float, blood: float, sand: float, soaked: float = 0.0, both: float = 0.0
                   ) -> dict[str, float]:
    """{'plain', 'both', 'blood', 'sand'} shares of a channelled main skill's TIME enhanced (see above; `both` as in
    stance_shares, inside `blood` and `sand`)."""
    both = min(max(both, 0.0), max(blood, 0.0), max(sand, 0.0))
    bs = min(1.0, both * window)
    b = min(1.0 - bs, max(blood - both, 0.0) * window + max(soaked, 0.0))
    s = min(1.0 - bs - b, max(sand - both, 0.0) * window)
    return {"plain": 1.0 - bs - b - s, "both": bs, "blood": b, "sand": s}


# --- Boosted by Blood Ground (OLD1, U449 and U450; UNDERCOUNTS: nothing read either) --------------------------------------------
# KeywordPopups BloodGroundBoost (27643583): "Skills which can be boosted by Blood Ground are granted benefits when passing over Blood
# Ground ... Tornado: Deals 100% more Physical damage. Twister / Whirling Slash / Whirlwind Lance: Gains 50% of damage as extra Physical
# damage. Cyclone: Becomes Blood-Enhanced" (poe2db Boosted_by_Blood_Ground, read 31 Dec, the same; Arctic Cyclone isn't in the list).
# - Cyclone by its own words (ActiveSkills cyclone: "spinning over Blood Ground causes it to become Blood-Enhanced"): its plain time
#   over your Blood Ground throws the blood waves too, as the 6 s from Blood Stance do. Time in Sand Stance stays what it is (whether
#   both hold at once isn't in the files: the lower reading).
# - The other four only with the Bloodforged amulet line (stat skills_boosted_by_elemental_ground_effects_can_also_be_boosted_by_blood_
#   ground; its one carrier in Mods, PassiveSkills, the stat sets and SoulCoreStats of 27643583 is ConquerorsAmuletBloodGroundBoost1;
#   poe2db Bloodmarks: an amulet suffix). Counted for the main skill and for side ones.
# Where your Blood Ground lies: under the boss (assumptions.boss_blood_grounds, Blood Fever's list: Sevira's Devotion, Blade Plunge, the
# Vaal Standard, the Bat Idol's trail) and at your feet (satiated_inputs: a Life Flask's Blood Nova, the trail). Cyclone, Twister and
# Whirling Slash start at you, so both count for them (independent in time, MEDIUM); Tornado and Whirlwind Lance are made at the boss:
# his ground alone. With the Bat Idol in the boots a Cyclone moves by itself and drops the ground that it spins over: always (MEDIUM; a
# player's account says the same, kami-labs.fr, 27 Dec). Not counted: Blood Pools where Sand Disks end (row in gem-10's note), a
# Cyclone beside the main skill.
BLOOD_BOOST = os.environ.get("POE2_BLOOD_BOOST", "1") != "0"
BLOOD_BOOST_LINE = re.compile(r"Skills which can be boosted by Elemental Ground Surfaces can\s+also be Boosted by Blood Ground", re.I)
BLOOD_BOOST_ENTRY = "model-old1-boosted-by-blood-ground"
BLOOD_BOOST_GAIN = {"Twister": 50.0, "Whirling Slash": 50.0, "Whirlwind Lance": 50.0}  # (% of damage as extra Physical)
BLOOD_BOOST_MORE = {"Tornado": 100.0}  # (% more Physical damage)
BLOOD_BOOST_AT_BOSS = ("Whirlwind Lance", "Tornado")


def blood_ground_share(at_boss, under, skill: str, drops: bool = False) -> tuple[float, str]:
    """(the share of its time that `skill` passes over your own Blood Ground, how): `at_boss` [(maker, share, how)], `under`
    satiated_inputs' sources [(maker, made every s, lasting s, how)], `drops` the boots drop it as you move."""
    if skill == "Cyclone" and drops:
        return 1.0, "it moves by itself and your boots drop Blood Ground as you move, so it always spins over it"
    ups = {n: (min(max(number(u), 0.0), 1.0), "under the boss") for n, u, _ in at_boss or ()}
    if skill not in BLOOD_BOOST_AT_BOSS:
        for n, every, seconds, _ in under or ():
            up = min(1.0, seconds / every) if every > 0 else 0.0
            if up > ups.get(n, (0.0, ""))[0]:
                ups[n] = (up, "at your feet")
    ups = {n: v for n, v in ups.items() if v[0] > 0}
    return 1.0 - math.prod(1.0 - u for u, _ in ups.values()), ", ".join(f"{n} {u:.0%} of the time {w}" for n, (u, w) in ups.items())


def spun_over_blood(shares: dict[str, float], ground: float) -> dict[str, float]:
    """(U449) Cyclone's channel_shares with its plain time over Blood Ground (the share `ground`) Blood-Enhanced."""
    ground = min(max(ground, 0.0), 1.0)
    moved = {k: shares.get(k, 0.0) * ground for k in ("plain", "ready")}
    return {**shares, **{k: shares[k] - v for k, v in moved.items() if k in shares}, "blood": shares.get("blood", 0.0) + sum(moved.values())}


def blood_boost_mods(texts, skills: list[str], share_of) -> tuple[list[dict], list[dict]]:
    """(U450; mods, notes) of the amulet's line for the wind skills in `skills`; `share_of(skill)`: blood_ground_share's answer."""
    from builder.search import models

    names = [n for n in dict.fromkeys(skills) if n in BLOOD_BOOST_GAIN or n in BLOOD_BOOST_MORE]
    if not (BLOOD_BOOST and rules10.on()) or not BLOOD_BOOST_LINE.search(" ".join(str(t or "").strip() for t in texts or ())):
        return [], []
    mods, notes = [], []
    for name in names:
        share, how = share_of(name)
        gain = BLOOD_BOOST_GAIN.get(name)
        what = f"{gain:g}% of damage as extra Physical" if gain else f"{BLOOD_BOOST_MORE[name]:g}% more Physical damage"
        if share > 0:
            mods.append(models.line("Gain 1% of Damage as Extra Physical Damage" if gain else "1% more Physical Damage",
                                    (gain or BLOOD_BOOST_MORE[name]) * share, skill=name))
        notes.append({"label": f"{name}: boosted by your Blood Ground*", "entry": BLOOD_BOOST_ENTRY, "confidence": "MEDIUM",
                      "value": f"{what}, {share:.0%} of its time" if share > 0 else 0,
                      "basis": (f"the amulet lets Blood Ground boost it: {what} while it passes over it; {how}" if share > 0 else
                                f"the amulet lets Blood Ground boost it ({what}), but the build lays none that it passes over: 0"),
                      "play": (f"Keep Blood Ground where {name} passes: without it {what.split(' ')[0]} less" if share > 0 else
                               "Lay Blood Ground where it passes (Sevira's Devotion on an attack, the Bat Idol in your boots)")})
    return mods, notes


def _kind_sets(variants: dict, kind: str, plain: str, rows: dict) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
    """(the set a use of `kind` performs, the sets it adds, the sets whose gain over `plain` it adds). "both" (Blood and
    Sand Stance, BOTH_STANCES): the Blood use with the Blood and the Sand adds (each once), plus the Sand use's gain over
    the plain set where the two perform different sets (Cyclone / Worldcutter: Blood-Enhanced + (Sand-Enhanced - plain));
    READING, MEDIUM-LOW: the two payoffs taken as both landing, as the buff holds both stances."""
    if kind == "plain":
        return plain, (), ()
    if kind == "both":
        bu, ba = variants.get("blood", (None, ()))
        su, sa = variants.get("sand", (None, ()))
        bu = bu if bu in rows else plain
        su = su if su in rows else plain
        adds = tuple(dict.fromkeys(a for a in (*ba, *sa) if a in rows))
        return bu, adds, ((su,) if su != bu and su != plain else ())
    use, adds = variants.get(kind, (None, ()))
    return (use if use in rows else plain), tuple(a for a in adds if a in rows), ()


def stance_variant_model(main: str | None, scored: str | None, sets: list[dict], shares: dict[str, float],
                         how: str = "", by_time: bool = False, path: tuple[dict[str, int], str] | None = None,
                         more_disks: float = 0.0, dual: bool = False, echo: float = 1.0,
                         wave_speed: dict | None = None) -> tuple[list[dict], list[dict]]:
    """(TRAIN195 U213: `wave_speed`, add_every's useRates row)
    (MISSING12, U203: `echo`, what the ancestral spirits multiply its Hits by (missing10.spirits_held): not the parts a use sends out
    once, missing10.ONCE_A_USE)
    (MISSING6: `dual`, two weapons, for the Hits a use of Charged Slash's Readied Spin, strikes.count)
    (MECHR1) The main skill's average over its uses (or, `by_time`, its channel time) by stance (see above): DPS
    MORE for the hits, an added input for a rise in its ailments, against the scored set. `path` (MECHR7,
    disk_path_model): each moving disk's hits on the boss for the headline; None: one hit a disk."""
    path_hits, path_how = path or ({}, "")
    from builder.search import missing10, strikes
    from builder.search.models import added_input

    once = missing10.ONCE_A_USE.get(main or "") or frozenset() if echo > 1 else frozenset()
    either = missing10.EITHER_WAY.get(main or "") or frozenset() if echo > 1 else frozenset()
    spared = 0.0  # (U203: what the spirits would add if each sent out its own)
    doubted, whose = 0.0, set()  # (A67-661: what they add to the parts read as each one's own, and those parts)

    variants = STANCE_VARIANTS.get(main or "") or FRENZY_VARIANTS.get(main or "")
    if not rules10.on() or not variants:
        return [], []
    rows: dict[str, tuple[float, float, float]] = {}  # label: (hit a use, ailments a use, use time)
    kinds: dict[str, dict[str, float]] = {}  # (U500: the ailments a use, each by its kind)
    raws: dict[str, dict] = {}
    for s in sets or ():
        label, speed = s.get("label"), float(s.get("Speed") or 0)
        if label and label not in rows and speed > 0:
            ail = sum(float(s.get(f) or 0) for f in AILMENT_FIELDS)
            rows[label] = (float(s.get("TotalDPS") or 0) / speed, ail / speed, 1 / speed)
            kinds[label], raws[label] = {f: float(s.get(f) or 0) / speed for f in AILMENT_FIELDS}, s
    base = scored if scored in rows else STANCE_BASE.get(main or "")
    if base not in rows or scored not in rows:
        return [], [{"label": f"{main}: its Ready / Blood / Sand Stance sets*", "value": "not counted",
                     "confidence": "theory", "entry": STANCE_VARIANT_ENTRY,
                     "basis": "PoB gives the scored set no speed or damage: its one set kept"}]
    plain = STANCE_BASE.get(main or "") if STANCE_BASE.get(main or "") in rows else base
    s_hit, s_ail = rows[scored][0] / rows[scored][2], rows[scored][1] / rows[scored][2]
    s_by, avg_by = {f: x / rows[scored][2] for f, x in kinds[scored].items()}, dict.fromkeys(AILMENT_FIELDS, 0.0)
    series_how = ""
    if (steps := strikes.series_kinds(main, sets, dual)) is not None:  # (MISSING6: strikes.SERIES, the three-use series)
        final = (variants.get("ready") or (None, ()))[0]
        rows[plain], kinds[plain] = steps[0], steps[2]
        if final in rows and final != plain:
            rows[final], kinds[final] = steps[1], steps[3]
        series_how = (". A plain use is a third of the three-use series (never broken: LOW), a use from Ready Stance its Final "
                      "Strike" + (" with ONE of the drill's Hits (it Hits every 0.15 s, how long isn't in the data: an "
                                  "UNDERCOUNT)" if main in strikes.SERIES_ADDS else ""))
    hit = ail = seconds = 0.0
    hit_max = ail_max = 0.0  # (A67-371: each disk's every hit landing, the row)
    hit_one = ail_one = 0.0  # (MECHR7: one hit a disk, the cautious row, when the path gives the headline)
    parts = []
    for kind, w in shares.items():
        if w <= 0:
            continue
        use, adds, delta = _kind_sets(variants, kind, plain, rows)
        every = add_every(main or "", wave_speed)  # (A67-345: an added set at its own spawn rate, per use of `use`)
        k = {a: (rows[use][2] / every[a] if a in every else 1.0) * add_count(main or "", a, more_disks) for a in adds}
        times = strikes.count(main, use, dual)  # (MISSING6: the Readied Spin's three Hits; its ailments stay one Hit's)
        added = {a: rows[a][0] / (echo if a in once else 1.0) for a in adds}
        h = (times * rows[use][0] + sum(k[a] * added[a] for a in adds)
             + sum(rows[d][0] - rows[plain][0] for d in delta))
        a_ = rows[use][1] + sum(k[a] * rows[a][1] for a in adds) + sum(rows[d][1] - rows[plain][1] for d in delta)
        t = rows[use][2]
        weight = w / t if by_time else w  # (time shares: w of the time = w / t uses a second of each)
        extra_n = {a: max(DISK_MAX_HITS.get(main or "", {}).get(a, 1),
                          path_hits.get(a, 1) if a in STATIONARY_STORM.get(main or "", {}) else 1) - 1
                   for a in adds}  # (A67-371; MECHR7: every disk; MECHR30: a storm lengthened past DISK_MAX_HITS)
        hit_max += weight * (h + sum(n * k[a] * added[a] for a, n in extra_n.items()))
        ail_max += weight * (a_ + sum(n * k[a] * rows[a][1] for a, n in extra_n.items()))
        hit_one, ail_one = hit_one + weight * h, ail_one + weight * a_
        more_n = {a: min(max(path_hits[a], 1), extra_n.get(a, 0) + 1) - 1 for a in adds if a in path_hits}
        h += sum(n * k[a] * added[a] for a, n in more_n.items())
        spared += weight * sum(k[a] * (1 + more_n.get(a, 0)) * (rows[a][0] - added[a]) for a in adds)
        doubted += weight * sum(k[a] * (1 + more_n.get(a, 0)) * rows[a][0] * (1 - 1 / echo) for a in adds if a in either)
        whose |= either & set(adds)
        a_ += sum(n * k[a] * rows[a][1] for a, n in more_n.items())
        for f in AILMENT_FIELDS:  # (U500)
            avg_by[f] += weight * (kinds[use][f] + sum((1 + more_n.get(a, 0)) * k[a] * kinds[a][f] for a in adds)
                                   + sum(kinds[d][f] - kinds[plain][f] for d in delta))
        hit, ail, seconds = hit + weight * h, ail + weight * a_, seconds + weight * t
        parts.append(f"{w:.0%} {kind} (" + (f"{times:g} x " if times != 1 else "") + use + "".join(f" + {x}" for x in adds)
                     + "".join(f" + ({d} - {plain})" for d in delta) + f": {h:,.0f} hit + {a_:,.0f} ailments a use)")
    if seconds <= 0:
        return [], []
    avg_hit, avg_ail = hit / seconds, ail / seconds
    if s_hit <= 0:
        return [], []
    more = 100 * (avg_hit / s_hit - 1)
    mods: list[dict] = []
    if abs(more) > 1e-9:
        mods.append(raw_mod("DPS", "MORE", more, main, tag=STANCE_VARIANT_ENTRY))
    # (MECHR2, AUDIT98 HOLD A67-344) PoB's DPS MORE already scales TotalDot and the ailments' stacks (CalcOffence 6139 /
    # 5254 / 5399), so the Dot MORE carries only what's left: (avg_ail / s_ail) / (avg_hit / s_hit). Before, both applied
    # and the ailments came out x(avg_hit / s_hit) too high (Perforate's Drill Bleed up to ~x1.17). Above an ailment's
    # stack cap the DPS MORE moves it less (POE2T30104: +6.7% CombinedDPS for +17% hits), so there this reads LOW (an
    # undercount where capped).
    fac = avg_hit / s_hit
    if STANCE_AILMENTS:  # (U500: each ailment by its own line)
        own, rest = ailment_lines(main, STANCE_VARIANT_ENTRY, s_by, {f: x / seconds for f, x in avg_by.items()}, fac, raws[scored])
        mods += own + ([added_input("StanceVariantAilments", rest)] if rest > 0 else [])
    elif s_ail > 0 and fac > 0 and abs(avg_ail / s_ail / fac - 1) > 1e-9:
        mods.append(raw_mod("Damage", "MORE", max(-100.0, 100 * (avg_ail / s_ail / fac - 1)), main,
                            tag=STANCE_VARIANT_ENTRY, mod_flags=["Dot"]))
    elif s_ail <= 0 < avg_ail:  # (the scored set has no ailment for a MORE to scale: the variants' as an added input)
        mods.append(added_input("StanceVariantAilments", avg_ail))
    if not mods:
        return [], []
    total, s_total = avg_hit + avg_ail, s_hit + s_ail
    return mods, [{
        "label": (f"{main}: its uses that Consume a Frenzy Charge fire Sand Disks*" if main in FRENZY_VARIANTS
                  else f"{main}: its uses by stance (Ready / Blood / Sand sets)*"),
        "value": f"x{total / s_total:.3f} total (hits x{avg_hit / s_hit:.3f})" if s_total > 0 else "-",
        "confidence": "LOW", "entry": STANCE_VARIANT_ENTRY,
        "basis": (f"{'; '.join(parts)}" + (" (shares of the channel's time)" if by_time else "")
                  + f": {avg_hit:,.0f} hit + {avg_ail:,.0f} ailment DPS against PoB's {scored} set alone "
                  f"({s_hit:,.0f} + {s_ail:,.0f}). Shares: {how or 'the Ready Stance model'}. LOW: each variant read "
                  "from the skill's text (STANCE_VARIANTS)" + series_how
                  + (f". A blood wave every {every['Blood-Enhanced']:.3g} s: {waves}"
                     if shares.get("blood", 0) + shares.get("both", 0) > 0 and (waves := wave_speed_text(main or "", wave_speed))
                     else "")
                  + (f". The ancestral spirits send out none of these again (an Echo is part of your use); row: if each sent its own, "
                     f"UNVERIFIED, x{(hit + spared + ail) / seconds / s_total:.3f} total" if spared > 0 and s_total > 0 else "")
                  + (f". The ancestral spirits' {' and '.join(sorted(whose))} are counted (the text gives them to the Hit or the slash, and "
                     f"theirs are yours); row: if they come once a use, UNVERIFIED, x{(hit - doubted + ail) / seconds / s_total:.3f} total"
                     if doubted > 0 and s_total > 0 else "")
                  + (f". Sand disks: {path_how}; rows: ONE hit a disk x{(hit_one + ail_one) / seconds / s_total:.3f} "
                     f"total, every disk's hits landing (up to "
                     f"{max(DISK_MAX_HITS.get(main or '', {}).values(), default=1)}) "
                     f"x{(hit_max + ail_max) / seconds / s_total:.3f}"
                     if path_hits and seconds > 0 and s_total > 0 else
                     f". A sand disk read as ONE hit on the boss (it hits every 0.15 s for its duration: up to "
                     f"{max(DISK_MAX_HITS.get(main or '', {}).values(), default=1)} while it stays on a target; how long "
                     f"a flying disk stays on the boss is UNVERIFIED, no travel speed in the data); row, every disk's "
                     f"hits landing: x{(hit_max + ail_max) / seconds / s_total:.3f} total"
                     if hit_max > hit + 1e-9 and seconds > 0 and s_total > 0 else "")),
        "play": ((f"Restart the {main} channel every {CHANNEL_WINDOW.get(main or '', 0):g} s to spend each stance "
                  "entry / coat on a fresh window; " if by_time else "")
                 + f"Enter Ready / Blood / Sand Stance before {main} as the shares say; with no stance entry every use is "
                 f"plain ({plain})")}]


# --- Fidelio's Curtain Call: a Stealth source (MECHR3; PARSE7's FOR the Stealth owner, the manager 16 Dec 07:49) --------
# UniqueCurtainCall1 "Trigger Curtain Call when your Marks Activate" (the 1.0 overlay's ModItemExclusive 6411, Fidelio).
# CurtainCallPlayer (overlay Skills/other.lua 40702): "Triggers when your Marks activate to create a burst of smoke which
# Blinds nearby audience members, grants you Stealth, and leaves a Shade where you stood"; skill types GrantsStealth,
# CreatesShades, DoesNotBreakStealth; cooldown 0.5 s, 1 stored use at every level. So each Mark Activation is a Stealth
# entry (and a Shade), at most one per cooldown; "Skill Cooldowns do not recover while in Stealth" (KeywordPopups 1098),
# and the Stealth lasts until the next skill use (the main's, 1 / Speed): at most 1 / (0.5 s + 1 / Speed) a second.
# Activations: models.mark_activations over the build's Marks (the same reader PARSE7's Lucky Deflect uses), with Eternal
# Mark's second Activation. MEDIUM: the 2 s grace period (skill_stealth_grace_period_override_ms 2000) isn't read
# (what it guards is UNVERIFIED); Cooldown Recovery isn't read (LOW, the 0.5 s floor); a Mark mark_activations doesn't
# model gives 0 (named there). Not read here: the Blind on the boss (conditions' Blinded box).
CURTAIN_CALL = re.compile(r"^Trigger Curtain Call when your Marks Activate$", re.I)
CURTAIN_CALL_COOLDOWN = 0.5  # (CurtainCallPlayer levels 1-40: cooldown 0.5, storedUses 1)


def curtain_call_entries(texts: list[str], activations: list[tuple[float, str]], speed: float) -> tuple[float, str]:
    """(Stealth entries a second, how) from Curtain Call: `activations` the build's Marks' (Activations a second, how)
    (models.mark_activations), `speed` the main skill's uses a second (the Stealth's length: until its next use)."""
    if not rules10.on() or not any(CURTAIN_CALL.match(str(t).strip()) for t in texts or ()):
        return 0.0, ""
    rate = sum(max(float(r), 0.0) for r, _ in activations or ())
    if rate <= 0:
        return 0.0, ("Curtain Call on Mark Activation, but " + ("; ".join(h for _, h in activations if h)
                                                                 if activations else "the build has no Mark") + ": 0")
    cap = 1 / (CURTAIN_CALL_COOLDOWN + (1 / speed if speed > 0 else 0.0))
    entries = min(rate, cap)
    return entries, (f"Curtain Call at the Mark Activations, {rate:.3f}/s ("
                     + "; ".join(h for _, h in activations if h) + ")"
                     + (f", capped by its {CURTAIN_CALL_COOLDOWN:g} s cooldown, which doesn't recover in Stealth: "
                        f"{entries:.3f}/s" if entries < rate else ""))


# --- The 1.0 Parried consumers' Explosion sets (MECHR3; models.PARRIED_SETS' note) -------------------------------------
# Bloodied Blade's Explosion also comes on every hit of a use that spends a Frenzy Charge (its 1.0 text; the skill is
# SkillConsumesFrenzyChargesOnUse, so a use spends one whenever one is there: the share of its uses that find one = the
# Frenzy Charges reaching it a second (conditions.charges_reaching, the charge model's, a round behind) over its uses a
# second, capped at 1). Either route makes the explosion: 1 - (1 - Parried share)(1 - that share). No Frenzy source: the
# Parried share alone; no Parry either: 0 (the plain set, shock_set_model's steer). MEDIUM.
FRENZY_EXPLOSION = frozenset({"Bloodied Blade"})


def explosion_share(name: str | None, parried: float, frenzy: float, uses: float, how: str = "") -> tuple[float, str]:
    """(the share of `name`'s hits that make its Explosion, how): `parried` the parry plan's share, `frenzy` Frenzy
    Charges reaching it a second, `uses` its uses a second."""
    p = min(max(float(parried or 0.0), 0.0), 1.0)
    if name not in FRENZY_EXPLOSION or not rules10.on() or uses <= 0 or frenzy <= 0:
        return p, how
    f = min(1.0, max(frenzy, 0.0) / uses)
    share = 1 - (1 - p) * (1 - f)
    return share, (f"{how}; or a spent Frenzy Charge: {frenzy:.3f} reach it a second over its {uses:.2f} uses, "
                   f"{f:.0%} of uses explode on every hit (its text): {share:.1%} in all")


# --- "Parried (Debuff) lasts for an additional +N second(s)" (MECHR4; an UNDERCOUNT before: nothing read it) ----------
# The 1.0 sources (overlay game-27404403): the Sanctuary / Mortuary Sword implicits (SwordImplicitBaseParryDuration1/2,
# Bases/sword.lua), the Legacy of Greentusk rune (ModRunes), the Master at Arms' Determination mastery, all statOrder
# 9900 "Parried Debuff lasts for an additional +1 second"; Greentusk's own UniqueAdditionalParryDebuffDurationSeconds1
# (statOrder 4517, "Parried lasts for an additional +(1-2) second"). PoB reads neither form (checked: vendor ModParser /
# ModCache hold no "Parried ... lasts for an additional"; its ParryDebuffDuration is skillData.parryDebuffDuration x
# calcLib.mod, INC / MORE only, CalcOffence 6319), and nothing in builder / engine / the ledger / the open lane tips
# did (checked: git grep "lasts for an additional" / "Parried Debuff lasts" on every tip, 16 Dec; models' Raise Shield
# note named it unread). Read as added to the base before the build's increased / more Duration (the game's usual
# order, MEDIUM): each Parried seconds PoB gave (bridge.parriedDuration, base x modifiers) x (base + added) / base,
# with models.PARRIED_SECONDS (2 s, ParryPlayer's base_parry_duration_ms) as base.
# (MECHR31, FIXUP11 18 Dec: an UNDERCOUNT, x1.95 at gem level 20) Refutation's parry_duration_ms_+ is NOT 0: a per-level
# stat on RefutationPlayer, 0 at level 1, 400 / 900 / 1400 / 1900 ms at 5 / 10 / 15 / 20 (... 3050 at 40; checked by
# FIXUP11: game-27464856 GrantedEffectStatSetsPerLevel, all 40 rows; overlay Skills/other.lua lists it), its text
# "Parried Debuff lasts for an additional {0} seconds" (stat_descriptions), and PoB maps it nowhere (no SkillStatMap
# entry). Read from the built skill's levelStats (REFUTATION_ADDED_STAT) and added to ITS base only, the same order.
REFUTATION_ADDED_STAT = "parry_duration_ms_+"
PARRIED_ADDED = re.compile(r"^Parried(?: Debuff)? lasts for an additional \+?(\d+(?:\.\d+)?) seconds?$", re.I)


def parried_added_seconds(texts) -> float:
    """The build's "Parried (Debuff) lasts for an additional +N second(s)" lines summed (see above)."""
    return sum(float(m.group(1)) for t in texts or () if (m := PARRIED_ADDED.match(str(t or "").strip())))


def with_parried_added(got: tuple[dict, str], texts, names=("Parry", "Refutation"),
                       own: dict[str, float] | None = None) -> tuple[dict, str]:
    """mecha2.parried_seconds' ({skill: Parried seconds}, how) with the added seconds (see above); `names` without a
    PoB value get the base + the added seconds. `own` {skill: its own added seconds} (MECHR31, FIXUP11: Refutation's
    parry_duration_ms_+ / 1000 at its level) on that skill's base only."""
    from builder.search.models import PARRIED_SECONDS, number

    add = parried_added_seconds(texts)
    own = {k: max(float(v or 0.0), 0.0) for k, v in (own or {}).items() if float(v or 0.0) > 0}
    seconds, how = got if isinstance(got, tuple) and len(got) == 2 else ({}, "")
    if add <= 0 and not own:
        return dict(seconds or {}), how
    out = {}
    for k, v in (seconds or {}).items():
        extra = add + own.get(k, 0.0)
        out[k] = number(v) * (PARRIED_SECONDS + extra) / PARRIED_SECONDS if number(v) > 0 else PARRIED_SECONDS + extra
    for name in names:
        out.setdefault(name, PARRIED_SECONDS + add + own.get(name, 0.0))
    parts = ([f"+{add:g} s added to the {PARRIED_SECONDS:g} s base before the Duration modifiers (\"Parried lasts for "
              f"an additional\" lines, MEDIUM): x{(PARRIED_SECONDS + add) / PARRIED_SECONDS:.2f}"] if add > 0 else []) + [
        f"{k}'s own +{v:g} s at its level (its parry_duration_ms_+, which PoB doesn't map; FIXUP11)" for k, v in own.items()]
    return out, (how + "; " if how else "") + "; ".join(parts)


# --- Greentusk in the off hand: "Engage applies Parried on Hit while in Off-hand" (MECHR4; an UNDERCOUNT before) -------
# Greentusk's first line (GreentuskUnique, off_hand_unique_greentusk; Engage carries base_cannot_apply_parried in 1.0,
# EngagePlayer's set, and the line lifts it). Nothing read it (checked: git grep "applies Parried" / "Engage applies" /
# "apply_parr" on builder, engine, the ledger and every open lane tip, 16 Dec; real PoB, MECHR3's screen POE2T30117: PoB
# doesn't parse the line and nothing moved). With Greentusk as the Weapon 2 item and Engage in the build, Engage is a
# Parried source beside Parry / Refutation: models.parry_plan's "Engage (Greentusk)" option, fed through the Parried
# seconds dict every parry_plan caller already passes (build.parried_seconds, a round behind like the rest):
#   GREENTUSK_ENGAGE_KEY: the seconds Engage's Parried lasts (Parried's 2 s base + the added seconds, x the build's
#     "increased Parried Debuff Duration": models.raised_parried_base's reading; PoB gives no value for Engage);
#   GREENTUSK_ENGAGE_USE: Engage's seconds a use (1 / PoB's Speed for the main, its useRates speed when pressed);
#   GREENTUSK_ENGAGE_MAIN: 1 when Engage is the main skill.
# How it plays (MEDIUM-LOW; the order of Consume and apply inside one hit is UNSETTLED): Engage itself consumes Parried
# (consume_parry_debuff_on_hit_to_gain_X_frenzy_charges), and a Consume leaves the boss immune to Parried for 1 s (KW 176
# Consume). So an Engage MAIN alternates: a use on an unParried boss applies it, the next use consumes it (Explosion,
# Frenzy Charge, the 50% more), the uses inside the 1 s immunity do neither: 1 / (1 + m) of its uses consume, m =
# ceil(1 s / its use time) (0 if Parried runs out before the next use). Another main skill: Engage pressed each time
# Parried runs out (a play strategy; the press's time is lost to the main skill): a non-consuming main attacks a Parried
# boss all the time; a consuming main eats it on its next hit, then the 1 s immunity passes before the next press.
# Not read (named): Engage's own hits / Explosion as a pressed side skill, and Parry beside it (the plan
# takes the best one source). 1.0 only (the item is 1.0's).
GREENTUSK_ENGAGE = re.compile(r"^Engage applies Parried on Hit while in Off-?hand$", re.I)
GREENTUSK_ENGAGE_KEY = "Engage (Greentusk)"
GREENTUSK_ENGAGE_USE = "Engage (Greentusk) use"
GREENTUSK_ENGAGE_MAIN = "Engage (Greentusk) main"
PARRIED_IMMUNE_S = 1.0  # KW 176 Consume: "Consuming a Debuff on an enemy causes the enemy to be immune to that Debuff for 1 second"


def greentusk_engage(build, main_name: str | None, texts) -> tuple[dict, str]:
    """({GREENTUSK_ENGAGE_KEY: seconds, GREENTUSK_ENGAGE_USE: seconds, GREENTUSK_ENGAGE_MAIN: 0/1}, how) for a build with
    Greentusk in the off hand and Engage enabled (see above); ({}, why) otherwise."""
    from builder.search import models

    if not rules10.on():
        return {}, ""
    try:
        lines = build.call("sourceLines")["lines"]
    except (KeyError, TypeError, AttributeError):
        return {}, ""
    if not any(GREENTUSK_ENGAGE.match(str(e.get("text") or "").strip()) and e.get("source") == "item:Weapon 2"
               for e in lines):
        return {}, ""
    engage = next((s for s in build.call("activeSkills")["skills"] if s["name"] == "Engage" and not s.get("disabled")), None)
    if engage is None:
        return {}, "Greentusk in the off hand, but no Engage in the build: no Parried from it"
    seconds = models.raised_parried_base(list(texts or ()))[0]
    try:
        if main_name == "Engage":
            speed = models.number(build.call("stats", fields=["Speed"]).get("Speed"))
        elif engage.get("group") is None:
            speed = 0.0
        else:
            rows = build.call("useRates", indices=[engage["group"]])["rates"]
            row = next((r for r in rows if str(r.get("name") or "").startswith("Engage")), None) or {}
            speed = models.number(row.get("speed"))
    except (KeyError, TypeError, AttributeError):  # (a stand-in build without the reads)
        speed = 0.0
    if speed <= 0:
        return {}, "Greentusk in the off hand: PoB gave Engage no speed, so its Parried isn't counted"
    return ({GREENTUSK_ENGAGE_KEY: seconds, GREENTUSK_ENGAGE_USE: 1 / speed,
             GREENTUSK_ENGAGE_MAIN: 1.0 if main_name == "Engage" else 0.0},
            f"Greentusk in the off hand: Engage's hits apply Parried for {seconds:g} s, {1 / speed:.2f} s a use")


def greentusk_engage_option(lasts: dict, hps: float, consumes: bool, keep: float, more: float):
    """(gain, box, lost, how, Parried applications a second) of parry_plan's "Engage (Greentusk)" option (see above),
    or None without the source (MECHR27: the applications, for a Parried consumer beside the main skill)."""
    import math

    lasting, use = float(lasts.get(GREENTUSK_ENGAGE_KEY) or 0.0), float(lasts.get(GREENTUSK_ENGAGE_USE) or 0.0)
    if lasting <= 0 or use <= 0:
        return None
    per = 1 / (1 - min(max(keep, 0.0), 0.99)) if consumes else 1.0
    tail = ("; the order of Consume and apply inside one hit is UNSETTLED, MEDIUM-LOW (RE-CHECK at 1.0); Engage's own "
            "pressed hits and Parry beside it aren't read")
    if lasts.get(GREENTUSK_ENGAGE_MAIN):
        if use >= lasting:
            return 1.0, 0.0, 0.0, (f"Engage (Greentusk in the off hand): its uses come every {use:.2f} s, after the "
                                   f"{lasting:g} s Parried ends, so none finds the boss Parried" + tail), 1.0 / use
        m = max(1, math.ceil(PARRIED_IMMUNE_S / use - 1e-9))
        eaten = min(per, max(1.0, math.floor(lasting / use)))
        box = eaten / (eaten + m)
        return 1 + more * box, box, 0.0, (
            f"Engage (Greentusk in the off hand) applies Parried on a use that finds the boss without it and consumes it "
            f"on the next ({eaten:g} use(s) a Parried), then the boss is immune {PARRIED_IMMUNE_S:g} s (KW Consume): "
            f"{m} use(s) of {use:.2f} s pass before it applies again, so {box:.0%} of its uses hit a Parried boss" + tail
        ), 1.0 / ((eaten + m) * use)
    if not consumes:
        period = lasting + use / 2  # (pressed again as the Parried from its mid-use hit runs out)
        lost = use / period
        return (1 + more) * (1 - lost), 1.0, lost, (
            f"Engage pressed (Greentusk in the off hand) each time its {lasting:g} s Parried runs out: the main skill "
            f"attacks a Parried boss all the time, each {use:.2f} s press takes {lost:.0%} of its time" + tail), 1.0 / period
    if hps <= 0:
        return None
    period = use + 1 / hps + PARRIED_IMMUNE_S  # (the press, the main's next hit consumes it, the 1 s immunity)
    lost = use / period
    box = min(1.0, per / (hps * (period - use)))
    return (1 + more * box) * (1 - lost), box, lost, (
        f"Engage pressed (Greentusk in the off hand): its Parried is consumed by the main skill's next hit ({per:.2f} "
        f"hit(s) a Parried), then {PARRIED_IMMUNE_S:g} s of immunity (KW Consume) before the next press: {box:.0%} of "
        f"the main skill's hits on a Parried boss, each {use:.2f} s press {lost:.0%} of its time" + tail), 1.0 / period


# --- Void Illusion's Shade: its own seconds (MECHR4, the manager's row 2 from GEMR4; an UNDERCOUNT before) -------------
# Row 2 asked for the Shades' Life (and Resilient Shades'): REJECTED as moving no build. 1.0's text (ActiveSkills
# void_illusion, game 27404403): "creates a short-lived Shade whenever you dodge roll. Shades created this way have 1
# Life, and Trigger an explosion if destroyed by an enemy Hit"; VoidIllusionSpawnPlayer carries no
# skill_shade_base_maximum_life (the Shade skills that do: Scapegoat and the act_dex Shade makers). So at most 1 Life x
# every "Shades have N% increased maximum Life" (shade_maximum_life_+%: the 1.0 tree's Shade Life nodes, Substitution,
# coins, jewels, the Kurgal dagger mod) x Resilient Shades' 50% more: a few Life, which any damaging boss Hit takes
# (checked: Stats ids holding "shade" and their users, ActiveSkills void_illusion, the overlay's VoidIllusionSpawnPlayer,
# 16 Dec; second source: the same 1.0 description on the skill; poe2db not fetched: UNVERIFIED there). What DID move it:
# how long the Shade stands, read at the 2 s base before (models.void_illusion_model's "skill-duration mods aren't read"):
# - PoB's own duration for the copy skill (its useRates row: base_skill_effect_duration 2000 x the build's Skill Effect
#   Duration modifiers; KW 1108 Shade: "affected by modifiers to Skill Effect Duration"), else the 2 s base;
# - x the build's "N% increased Shade duration" (stealth.shade_inputs' ShadeDuration total, which PoB can't read; summed
#   apart from PoB's Duration increases, a small overcount against adding them, MEDIUM; FIX3, U703: in one sum with them);
# - "Shade duration is infinite" (UniqueShadesDoNotExpire1, shades_do_not_expire): the Shade stands until destroyed.
# 1.0 only (0.5's copy isn't a Shade).
SHADES_NEVER_EXPIRE = re.compile(r"^Shade duration is infinite$|^Shades do not expire$", re.I)


def void_shade_seconds(build, row: dict | None) -> tuple[float, str]:
    """(seconds a Void Illusion Shade stands, how) (see above); (2.0, "") under 0.5 or on a stand-in build."""
    import math

    from builder.search.models import VOID_COPY_SECONDS, number

    if not rules10.on():
        return VOID_COPY_SECONDS, ""
    try:
        lines = [str(e.get("text") or "").strip() for e in build.call("sourceLines")["lines"]]
    except (KeyError, TypeError, AttributeError):
        return VOID_COPY_SECONDS, ""
    if any(SHADES_NEVER_EXPIRE.match(t) for t in lines):
        return math.inf, "Shade duration is infinite: it stands until destroyed"
    pob = number((row or {}).get("duration"))
    base = pob if pob > 0 else VOID_COPY_SECONDS
    from builder.preview import stealth

    shade_s, _, how = stealth.shade_inputs(build)
    scale = shade_s / stealth.SHADE_SECONDS if stealth.SHADE_SECONDS > 0 else 1.0
    # (FIX3, U703) PoB's seconds hold the build's Skill Effect Duration already: the Shade lines join that sum, once
    if pob > 0 and (mods := stealth.duration_mods(build)) != (0.0, 1.0):
        scale /= mods[1] * (1 + mods[0] / 100) if mods[1] > 0 and mods[0] > -100 else 1.0
    seconds = base * scale
    parts = [f"PoB's {pob:.2f} s with the build's Skill Effect Duration" if pob > 0 and abs(pob - VOID_COPY_SECONDS) > 1e-6
             else "", f"x{scale:.2f} from {how}" if abs(scale - 1) > 1e-9 else ""]
    return seconds, ", ".join(p for p in parts if p)


# --- Parry from two one-hand Swords (MECHR4; found on row 4, an UNDERCOUNT before: nothing read it) ----------------
# 1.0 grants Parry to a character holding a One Hand Sword in each hand: CharacterMeleeSkills (overlay game-27404403,
# Data/CharacterMeleeSkills.lua: One Hand Sword + One Hand Sword -> SkillGemPlayerDefaultSwordSword and
# SkillGemParrySword); KW 473 Parry: "granted by Bucklers, Targes and dual wielded Swords". Its skill ParrySwordPlayer
# (ActiveSkills parry_sword: "Ready your Sword to parry the next Hit ...") has the buckler Parry's stats (the same
# GrantedEffectStatSets implicit / constant stats, base_skill_applies_parry, cast time 1000, game 27404403). PoB's 1.0
# overlay has no such skill (no ParrySwordPlayer in Data/Skills or Gems), so the parry plan never saw a dual-sword
# Parry: every Gladiator's Prowess build (DualWieldOnly, swords) and every dual-sword Engage / Bloodied Blade build read 0%
# Parried (checked: git grep ParrySword / parry_sword / "dual wielded Swords" on builder, engine, ledger and every open
# lane tip, 16 Dec; real PoB POE2T30121: Prowess with two swords and an added Parry group read "no Parry"). Read here as
# the buckler Parry for the plan: SWORD_PARRY_KEY in build.parried_seconds (Parried's 2 s base with the build's added
# seconds and increased Parried Debuff Duration, models.raised_parried_base), parry_plan treating it as "Parry" when no
# Parry skill is in the build. Not read: its retaliation sweep's damage (PoB has no skill to rate; an UNDERCOUNT), the
# dagger / two-hand sword Parry skills (ParryDaggerPlayer, ParrySwordTwoHandPlayer exist in GrantedEffects but nothing in
# CharacterMeleeSkills grants them: UNVERIFIED how they're granted, not counted). 1.0 only; Weapon 1 / Weapon 2 (the
# active set; the swap set not read).
SWORD_PARRY_KEY = "Parry (dual Swords)"


def sword_parry(build, texts) -> tuple[dict, str]:
    """({SWORD_PARRY_KEY: Parried seconds}, how) with a One Hand Sword in both hands under 1.0; ({}, "") otherwise."""
    from builder.search import models

    if not rules10.on():
        return {}, ""
    equipped = getattr(build, "equipped", None) or {}
    types = [str(getattr(equipped.get(slot), "type", "") or "") for slot in ("Weapon 1", "Weapon 2")]
    if types != ["One Hand Sword", "One Hand Sword"]:
        return {}, ""
    seconds = models.raised_parried_base(list(texts or ()))[0]
    return {SWORD_PARRY_KEY: seconds}, f"two One Hand Swords grant Parry (1.0 CharacterMeleeSkills): Parried {seconds:g} s"


# --- Cleaving Stance (MECHR4 row a, from GEMR5; an UNDERCOUNT before: nothing read it) -------------------------------
# 1.0 support SupportWideStancePlayer "Cleaving Stance" (overlay game-27404403 Data/Skills/sup_dex.lua; requireSkillTypes
# ReadiedStance / EntersReadiedStance): constant stat support_next_skill_used_from_readied_gains_area_of_effect_+% 25,
# "Skills used from Supported Ready Stance have 25% increased Area of Effect" (gem_stat_descriptions). PoB maps the stat
# to nothing (checked: grep of the overlay outside Data/Skills and of builder / engine / ledger, 16 Dec: no reader), so
# it counted 0. Ready Stance itself (ReadiedStancePlayer) is hidden: it is entered by holding a skill typed
# EntersReadiedStance (r10_models10.READY_ENTERS), so the support sits on one of those. Read: the main skill's uses made
# from a stance a SUPPORTED skill entered, r10_models10.readied_share's r split by the entries' sources:
#   share = r x (supported entries a second / all entries a second), where the main's own uses count as its entries when
#   it enters the stance itself (readied_share's "each use ends in it");
#   then "N% increased Area of Effect" on the main skill at N x share (models.line, linear over its uses, as MODEL13's
#   Readied area line). Area moves DPS where PoB's calc reads the skill's area; elsewhere x1.000 (said in the note).
# One gem in the family, one value (checked: gemFamily CleavingStance on the 1.0 overlay has this one gem, constant 25).
CLEAVING_STANCE = "Cleaving Stance"
CLEAVING_STAT = "support_next_skill_used_from_readied_gains_area_of_effect_+%"
CLEAVING_AREA = 25.0


def cleaving_supported(build, enters) -> set[str]:
    """The entering skills sharing an enabled group with an enabled Cleaving Stance."""
    out: set[str] = set()
    for g in (build.groups() if hasattr(build, "groups") else ()):
        if g.get("enabled") is False:
            continue
        names = {x.get("name") for x in g.get("gems") or [] if x.get("enabled", True)}
        if CLEAVING_STANCE in names:
            out |= names & set(enters)
    return out


def cleaving_stance_mods(main_name: str | None, main_uses: float, r: float, entering: dict[str, tuple[float, str]],
                         supported: set[str], area: float = CLEAVING_AREA) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Cleaving Stance's area on the main skill's uses made from a supported Ready Stance (comment above).
    `entering` {other entering skill: (uses a second, how)}; `r` readied_share's share for the main skill."""
    from builder.search import r10_models10
    from builder.search.models import line

    if not supported or not main_name:
        return [], []
    u = max(float(main_uses or 0.0), 0.0)
    ent = {n: max(float(v or 0.0), 0.0) for n, (v, _) in (entering or {}).items()}
    if main_name in r10_models10.READY_ENTERS:
        ent[main_name] = u
    total = sum(ent.values())
    sup = sum(v for n, v in ent.items() if n in supported)
    share = max(0.0, min(1.0, r)) * (sup / total if total > 0 else 0.0)
    mods = [line("1% increased Area of Effect", area * share, skill=main_name)] if share > 0 else []
    note = {"label": "Cleaving Stance (1.0 support)*",
            "value": (f"{area * share:+.1f}% Area of Effect on {main_name} ({area:g}% x {share:.0%} of its uses from a "
                      f"supported Ready Stance)"),
            "confidence": "MEDIUM",
            "basis": (f"supported: {', '.join(sorted(supported))}; {sup:.2f} of {total:.2f} Ready Stance entries/s; "
                      f"{r:.0%} of the main's uses Readied (r10_models10.readied_share). 1.0 sup_dex.lua "
                      f"SupportWideStancePlayer {CLEAVING_STAT} {area:g}; PoB maps it to nothing. Area moves DPS only "
                      f"where PoB reads the skill's area"),
            "play": (f"Hold {', '.join(sorted(supported))} after it ends, then use {main_name} from the stance. "
                     f"Without it: +0%; with it: {area * share:+.1f}% Area of Effect.")}
    return mods, [note]


# --- Sand Disks a second and Eroding Sands (MECHR4 row b, from GEMR5; an UNDERCOUNT before: nothing read the support) --
# 1.0 support SupportErodingSandsPlayer "Eroding Sands" (overlay game-27404403 Data/Skills/sup_str.lua; requireSkillTypes
# CreatesSandDisk): support_sand_disk_break_X_armour_on_hit by gem level (1 at 1, 279 at 15, 820 at 20; PoB maps it to
# nothing: checked grep of the overlay outside Data/Skills and of builder / engine / ledger, 16 Dec). Its Armour Break is
# per Sand Disk HIT, so it needs the disks a second the supported skill makes, from the build's own rates (no flat rate):
# - Sand Scour (ChannelledSandScourPlayer: "Consumes a Frenzy Charge if possible to additionally fire Sand Disks"; its
#   Sand Disks set sand_disk_base_number_of_disks_to_create 3) and Gladiator's Prowess (GladiatorsProwessPlayer: "Consumes
#   a Frenzy Charge if possible to ... send out Sand Disks on use"; 3): 3 x min(its uses, the Frenzy Charges reaching it)
#   a second (conditions.charges_reaching; none: 0). (buried.disk_supply read Sand Scour's 3 as "a use from Sand
#   Stance", poe2db 8 Dec; settled on the 1.0 text, buried.disk_supply now counts them here too: MECHR4.)
# - the Sand Stance variant sets (STANCE_VARIANTS: Sword Slash "Sand Disk" 1, Perforate "Sand Disks" 1 a use from Sand
#   Stance; Cyclone / Arctic Cyclone one every 0.333 s of the Sand-Enhanced window): the main's uses a second x its
#   Sand (+ Blood-and-Sand) share, or the window's time share / 0.333 (stance_shares / channel_shares, the stance
#   model's own), a round behind (assumptions sets build.sand_disks; conditions reads it).
# Each disk hits every sand_disk_hit_frequency_ms 150 for its duration (1.4 s Sand Scour / Prowess / Sword Slash, 1.2 s
# Cyclone, 0.4 s Perforate): how many of those hits land on the boss is UNVERIFIED (the disks fly; no travel speed in the
# data): read as ONE hit a disk (as MECHR3's DISK_HITS_MAX headline, LOW), the max named in the note. Not read (named):
# Blade Plunge's and Sandblast's disks (MECHR4: read since, below), a supported skill beside the main for the variant
# sets (MECHR5: read since, SIDE_STANCE_DISKS). Sand of the Dunes (the Master at Arms' granted skill) can't take Eroding
# Sands: its 1.0 ActiveSkillTypes lack CreatesSandDisk and nothing adds the type (checked: MECHR5 row 3, the ledger's
# model-mechr4-eroding-sands; poe2db Eroding_Sands' supported list, 16 Dec).
ERODING_SANDS = "Eroding Sands"
ERODING_STAT = "support_sand_disk_break_X_armour_on_hit"
ERODING_LINE = "Hits from Sand Disks created by Supported Skills Break {} Armour"  # (gem_stat_descriptions)
ERODING_RE = re.compile(r"\bhits from sand disks created by supported skills break ([\d,.]+) armour\b", re.I)
FRENZY_DISKS = {"Sand Scour": (3.0, 1.4), "Gladiator's Prowess": (3.0, 1.4)}  # (disks a Frenzy use, a disk's seconds)
VARIANT_DISKS = {"Sword Slash": (1.0, 1.4), "Perforate": (1.0, 0.4)}  # (disks a Sand-Stance use, seconds)
WINDOW_DISK_S = {"Cyclone": (0.333, 1.2), "Arctic Cyclone": (0.333, 1.2)}  # (a disk every N s, seconds)
DISK_HIT_S = 0.15


def disk_max_hits(seconds: float) -> float:
    """(MECHR7) The most hits one disk of `seconds` duration can land: at 0, 150, 300 ... ms before it ends (a 0 ms hit
    counted, UNVERIFIED): ceil(seconds / 0.15) (Perforate's 0.4 s mini disk: 3; a 1.4 s disk: 10; 1.2 s: 8)."""
    import math

    return float(math.ceil(max(float(seconds or 0.0), 0.0) / DISK_HIT_S - 1e-9))


def frenzy_disks(name: str, uses: float, frenzy: float, how: str = "", more: float = 0.0) -> tuple[float, float, str]:
    """(disks a second, a disk's max hits, how) of Sand Scour / Gladiator's Prowess: 3 a use with a Frenzy Charge, and `more`
    (missing6.more_disks: their alternate quality)."""
    per, secs = FRENZY_DISKS.get(name, (0.0, 0.0))
    per += max(more, 0.0) if per > 0 else 0.0
    used = min(max(float(uses or 0.0), 0.0), max(float(frenzy or 0.0), 0.0))
    if per <= 0:
        return 0.0, 0.0, ""
    return per * used, disk_max_hits(secs), (f"{name}: {per:g} disks a use that Consumes a Frenzy Charge x "
                                           f"{used:.3f}/s (its {float(uses or 0):.2f} uses/s, Frenzy reaching it "
                                           f"{float(frenzy or 0):.3f}/s{': ' + how if how else ''})")


def variant_disks(main_name: str | None, uses: float, shares: dict[str, float], by_time: bool = False
                  ) -> tuple[float, float, str]:
    """(disks a second, a disk's max hits, how) of the main's Sand Stance variant set (STANCE_VARIANTS)."""
    sand = max(float((shares or {}).get("sand", 0.0)), 0.0) + max(float((shares or {}).get("both", 0.0)), 0.0)
    if main_name in WINDOW_DISK_S and by_time:
        every, secs = WINDOW_DISK_S[main_name]
        return sand / every, disk_max_hits(secs), (f"{main_name}: a disk every {every:g} s for {sand:.0%} of the "
                                                 f"channel (Sand-Enhanced)")
    if main_name in VARIANT_DISKS:
        per, secs = VARIANT_DISKS[main_name]
        rate = per * sand * max(float(uses or 0.0), 0.0)
        return rate, disk_max_hits(secs), (f"{main_name}: {per:g} disk a use from Sand Stance x {sand:.0%} of its "
                                         f"{float(uses or 0):.2f} uses/s")
    return 0.0, 0.0, ""


def eroding_break(text: str, stats: dict) -> tuple[float, float, float, str] | None:
    """conditions._armour_break_source's reading of ERODING_LINE: Armour a disk hit x stats['_sand_disks'] (disk hits a
    second on the boss, a disk's max hits, how); None for any other line."""
    m = ERODING_RE.search(text or "")
    if not m:
        return None
    per = float(m.group(1).replace(",", ""))
    disks, most, how = (stats.get("_sand_disks") or (0.0, 0.0, ""))[:3]
    if float(disks or 0.0) <= 0:
        return 0.0, 0.0, 0.0, (f"{per:,.0f} Armour a Sand Disk hit: the supported skill makes no Sand Disks here "
                               f"({how or 'no Frenzy Charge reaching Sand Scour / Prowess, no use from Sand Stance'}): 0")
    # (MECHR7) the first number is Sand Disk HITS a second on the boss: a stance main's moving disk at its path's hits
    # (disk_path_model, the manager's ruling 16 Dec 15:35; the how says so), Sand Scour / Prowess's at one a disk (the
    # cautious reading, frenzy_disks: an UNDERCOUNT, named), a sitting disk's own hits (Sandblast, Blade Plunge)
    return per * disks, 0.0, 0.0, (f"{per:,.0f} Armour a Sand Disk hit x {disks:.2f} disk hits/s on the boss ({how})"
                                   + ("" if "from its path" in how else
                                      f"; a moving disk read as one hit (LOW: up to {most:.0f} if it stays on the boss)"))


# --- The dual-sword Parry's retaliation sweep (MECHR4, the manager 16 Dec 10:51; an UNDERCOUNT before) ----------------
# ParrySwordPlayer (1.0 game 27404403: ActiveSkills parry_sword "retaliating with a quick sweep", GrantedEffectStatSets
# 604: global_always_hit, is_area_damage; GrantedEffectStatSetsPerLevel BaseMultiplier -6000 at 1 .. +16400 at 40, i.e.
# 40% .. 264% of the weapon's damage; the buckler Parry's is 65% .. at its own table). PoB's overlay has no such skill
# (sword_parry's note), so nothing rates its hit. Read: PoB's dual-sword Sword Slash average hit with the same two
# swords (MeleeSwordSwordPlayer, the overlay's other.lua: 100% at 1 .. 828% at 40), x the sweep's multiplier / Sword
# Slash's at the same level (LOW: the Strike's own and the sweep's area / Parry tags' modifiers are taken alike; the
# level a character-granted Parry has is taken as Sword Slash's, UNVERIFIED), x its hit chance, once a successful parry
# (models.parry_retaliation, the plan's parries). Without a Sword Slash row: 0, said.
SWORD_PARRY_MULT = (0.4, 0.44, 0.48, 0.53, 0.57, 0.61, 0.65, 0.69, 0.72, 0.75, 0.79, 0.82, 0.86, 0.9, 0.94, 0.98, 1.02,
                    1.07, 1.11, 1.16, 1.21, 1.26, 1.31, 1.37, 1.43, 1.49, 1.55, 1.61, 1.68, 1.75, 1.82, 1.9, 1.98, 2.06,
                    2.15, 2.24, 2.34, 2.43, 2.54, 2.64)
SWORD_SLASH_MULT = (1.0, 1.1, 1.21, 1.32, 1.42, 1.53, 1.64, 1.74, 1.82, 1.91, 2.01, 2.11, 2.22, 2.33, 2.44, 2.57, 2.69,
                    2.83, 2.97, 3.12, 3.27, 3.44, 3.61, 3.79, 3.98, 4.18, 4.39, 4.61, 4.84, 5.08, 5.33, 5.6, 5.88, 6.18,
                    6.48, 6.81, 7.15, 7.51, 7.88, 8.28)
SWORD_SLASH = "Sword Slash"


# (MECHR7, the manager 16 Dec 13:12 row 3; RESEARCH117 A8) the sweep is its OWN skill, ParrySwordPlayer (CharacterMeleeSkills'
# dual-sword pair; HIGH), and its level is no item's field: PoB levels such weapon skills ("Default Attack" source,
# CalcSetup getGrantedSkillLevel 678-701) at the highest level whose levelRequirement <= the character level, up to its
# natural max 20 (MEDIUM: the engine's rule, no game text; ParrySwordPlayer's GrantedEffectsPerLevel gives no player
# level requirement, read as the standard gem table, which Sword Slash's MeleeSwordSwordPlayer levels also hold: the
# overlay's other.lua 0, 3, 6 ... 90). So: granted_level.granted_skill_level(character level), the ONE shared rule.
# Sword Slash's own level (its gem's, as PoB scored its hit) still divides its own multiplier out. Character level
# unread: the project's level-20 rule (granted_level), said.
def sword_parry_level(char_level) -> int:
    """The dual-sword Parry's (ParrySwordPlayer's) level at `char_level` (see above)."""
    from builder.search.granted_level import granted_skill_level

    return granted_skill_level(int(char_level or 0))


def sword_parry_hit(slash_hit: float, level: float, parry_level: float | None = None) -> tuple[float, str]:
    """(the dual-sword Parry sweep's hit, how) from PoB's Sword Slash average hit at its level `level`, with the sweep's
    own multiplier at `parry_level` (MECHR7: sword_parry_level, the character's; None: Sword Slash's level, the old
    reading)."""
    lv = int(min(max(round(float(level or 1)), 1), len(SWORD_SLASH_MULT))) - 1
    pl = lv if parry_level is None else int(min(max(round(float(parry_level or 1)), 1), len(SWORD_PARRY_MULT))) - 1
    ratio = SWORD_PARRY_MULT[pl] / SWORD_SLASH_MULT[lv]
    hit = max(float(slash_hit or 0.0), 0.0) * ratio
    return hit, (f"the dual-sword Parry's sweep (ParrySwordPlayer, its own skill): Sword Slash's "
                 f"{float(slash_hit or 0):,.0f} average hit x {SWORD_PARRY_MULT[pl]:.0%} (the sweep at level {pl + 1}"
                 + (", the character level's: PoB's rule, MEDIUM" if parry_level is not None else "")
                 + f") / {SWORD_SLASH_MULT[lv]:.0%} (Sword Slash at level {lv + 1}); LOW")


def is_strike(ctx, name: str | None, types) -> bool:
    """(MECHR5, real PoB POE2T30131 / 30132) Whether a skill is a Strike: its types, or its gem's "strike" tag. The tool's
    gem data gives Sword Slash (the character's sword attack) no "Strike" type, though the 1.0 skill (overlay other.lua
    MeleeSwordSwordPlayer) has SkillType.Strike and the gem the strike tag (r10_models10.main_boosted_share reads the
    tag the same way).
    (MECHR6) Root cause: the bridge names every skill type by PoB's name, and the 1.0 overlay's Global.lua has the game's
    Strike as an alias of MeleeSingleTarget (Strike = 21, SkillTypeAlias), so the types say "MeleeSingleTarget" for every
    Strike, never "Strike": both names count here. The gem is looked up in ctx.gems, then ctx.any_gems (a Strike a form,
    item or weapon grants isn't in ctx.gems). FIXUP2's context.is_strike (fixup-2 5984a541f) is the same rule; once both
    are on main this one may call it."""
    if {"Strike", "MeleeSingleTarget"} & set(types or ()):
        return True
    gem = ((getattr(ctx, "gems", None) or {}).get(name or "")
           or (getattr(ctx, "any_gems", None) or {}).get(name or "") or {})
    if {"Strike", "MeleeSingleTarget"} & set(gem.get("skillTypes") or ()):
        return True
    tags = gem.get("tags") or []
    return "strike" in {str(t).lower() for t in (tags if isinstance(tags, (list, tuple, set)) else list(tags))}


def sword_slash_row_hit(row: dict, gems: list[dict]) -> tuple[float, float, str]:
    """(Sword Slash's average hit, its gem level, how) for sword_parry_hit from its useRates row and its group's gems.
    (MECHR5, real PoB POE2T30128 / 30129: an UNDERCOUNT, the sweep was always 0) A dual-wield attack's useRates row
    carries no top-level AverageHit, only MainHand.AverageHit / OffHand.AverageHit, so the sweep read 0; and
    models.Skill has no level, so the level read 1. Now: AverageHit, else the main hand's (one sweep with the main-hand
    sword, LOW; the off hand's alike on two equal swords, UNVERIFIED which the sweep uses), at the group's Sword Slash
    gem level (1 when not given)."""
    hit = float((row or {}).get("AverageHit") or 0.0)
    how = "its average hit"
    if hit <= 0:
        hit = float((row or {}).get("MainHand.AverageHit") or 0.0)
        how = "its main hand's average hit (a dual-wield row; one sweep with the main-hand sword, LOW)"
    level = next((float(g.get("level") or 0.0) for g in gems or [] if g.get("name") == SWORD_SLASH), 0.0) or 1.0
    return max(hit, 0.0), level, how


# --- Sandblast's and Blade Plunge's Sand Disks for Eroding Sands (MECHR4, the manager 16 Dec 10:51; UNDER before) -----
# - Sandblast (1.0 ActiveSkills sandblast: "When you have maximum Glory, whip up a deadly Sand Disk that remains centred
#   on you for a duration, dealing damage to nearby enemies at an interval. Creating additional Sand Disks while the disk
#   is attached to you extends its duration"; its Sand Disk set: base_skill_effect_duration 10000, a hit every
#   sand_disk_hit_frequency_ms 150, radius 3 m): the disk is on you, so on a boss you stand at, it hits every 0.15 s
#   while up: up = min(1, its uses a second x 10 s) (a new disk extends the one up), hits a second = up / 0.15 (LOW: you
#   at the boss, within 3 m; the extension cap and Skill Effect Duration not read). Its uses are the build's Glory-gated
#   rate (PoB's / the press rate the caller reads).
# - Blade Plunge (blade_plunge: "Using this Skill from ... Sand Stance creates ... sand disks around the Buried Blades,
#   damaging nearby enemies for as long as you hold the Skill"; its Sand Disks set: 1 a Blade, sand_disks_do_not_move,
#   a hit every 0.15 s): a disk at each of its own Buried Blades (buried.PLUNGE_BLADES, 3 a plunge) on a use from Sand
#   Stance, ONE hit a disk on the boss (LOW, as the others; while held a disk at the boss hits every 0.15 s: named), the
#   other makers' Blades not counted (an UNDERCOUNT, named).
#   (MECHR7, the manager 16 Dec 13:12 row 1; an UNDERCOUNT before, and an OVERCOUNT of 3 disks a plunge all on the boss)
#   Its disks DON'T MOVE and hit while the Skill is HELD: the set's base_skill_effect_duration is 150 ms, the same as its
#   sand_disk_hit_frequency_ms 150 (poe2db Blade_Plunge's Sand Disks tab, 16 Dec: "Disks Hit every 0.15 seconds", "Disk
#   duration is 0.15 seconds", "sand disks do not move"), while its text says the disks damage "for as long as you hold
#   the Skill" (the Blood Ground set's own 4000 ms equals base_maximum_channel_time_ms). So a disk is kept (or re-made)
#   every 0.15 s while the channel goes on (READING, MEDIUM: "re-made" vs "refreshed" give the same hits; no data says
#   which). Hits = the time each Blade's disk is held / 0.15 s, in the channel plunge.best_channel picks (n plunges, each
#   an attack time; Blades up to the Limit): a Blade from plunge k is held (n - k) attack times, so max(1, floor((n - k)
#   x attack time / 0.15)) hits (no 0 ms hit: cautious; the row adds it). On the boss: the aimed fissure's Blade only
#   (plunge.AIMED_SHARE, 1 of 3, as the explosions' headline; was all 3); the row: all 3. The other makers' Blades near
#   the boss: made through the channel, held half of it on average: max(1, floor(n x attack time / 2 / 0.15)) hits.
SANDBLAST = "Sandblast"
SANDBLAST_SECONDS = 10.0
# (MECHR64, the manager 22 Dec 09:50; an OVERCOUNT of the disk's damage, of its Decay ticks and of the Glory they feed) The
# disk was read up 100% of the fight, "once per its duration, to keep it up". Sandblast is a Glory skill, and "You cannot
# gain Glory for a Skill while any instance of that Skill is active unless that Skill is a Banner" (KeywordPopups Glory,
# game-27491293): no Glory toward the next use comes while its disk is up. Its 1.0 record carries no exception stat
# (active_skill_can_generate_glory_even_if_an_instance_of_this_skill_is_active; checked: every place that stat stands in
# the 1.0 overlay's skill files: Defiance, Dread and War Banner, Liberator's Chariot; second source poe2db Sandblast, its
# current entry, 22 Dec: no line lets it gain Glory while the disk is up; the disk as the skill's "instance" is
# our reading, MEDIUM-HIGH). So a cycle is the disk's life, then the refill (models.GLORY_INSTANCE, glory_plan), and the
# disk is up life / (life + refill). Its life is longer than its Duration: "Disk gains 10% more duration per 1.0 metre
# radius of Sand Disks created during effect, up to 100% more" (sandblast statset_1.csd,
# sand_vortex_duration_+%_final_per_newly_created_disk_radius 10, its maximum 100): the build's other Sand Disks a second
# (buried.disk_supply: Sand Scour, Gladiator's Prowess, Cyclone from Sand Stance, Sand of the Dunes) x each one's radius as
# it is made (RESEARCH126's: SAND_DISK_EXPIRY_RADIUS' note; the build's Area of Effect not read: an UNDERCOUNT). No other
# maker: its plain Duration. Not counted: a Sand Stance variant main's disks and Blade Plunge's (an UNDERCOUNT). A MAIN
# Sandblast's disk is counted the same way (MECHR65: sandblast_main_model).
# POE2_SANDBLAST_INSTANCE=0: as before.
SANDBLAST_INSTANCE = os.environ.get("POE2_SANDBLAST_INSTANCE", "1") != "0"
DISK_MADE_RADIUS = {"Sand Scour": 0.7, "Gladiator's Prowess": 0.7, "Cyclone": 0.9, "Sand of the Dunes": 1.5}
DISK_EXTENDS_PER_METRE, DISK_EXTENDS_MOST = 0.10, 1.0


def sandblast_life(duration: float, makers: list[tuple]) -> tuple[float, str]:
    """(seconds one Sandblast disk lasts, how) from its Duration and the build's other Sand Disk `makers` [(name, disks a
    second, how)]: SANDBLAST_INSTANCE's note. The disks made during the longer life count too: D' = D x (1 + 10% x m D')."""
    d = max(float(duration or 0.0), 0.0)
    named = [(n, r, DISK_MADE_RADIUS.get(n, 0.7)) for n, r, *_ in makers or [] if r > 0]
    metres = sum(r * m for _n, r, m in named)
    if d <= 0 or metres <= 0:
        return d, "no other Sand Disks made while it is up: its Duration alone"
    grow = DISK_EXTENDS_PER_METRE * metres * d
    more = DISK_EXTENDS_MOST if grow >= 1 else min(DISK_EXTENDS_MOST, 1.0 / (1.0 - grow) - 1.0)
    return d * (1 + more), (f"its {d:.2f} s Duration x {1 + more:.2f}: 10% more a metre of radius of the Sand Disks made "
                            "while it is up, at most 100% ("
                            + ", ".join(f"{n} {r:.2f} disks/s of {m:g} m" for n, r, m in named) + ")")


def sandblast_held(build, uses: float, duration: float) -> tuple[float, float, str]:
    """(uses a second at most what its Glory pays for, seconds a use's disk lasts, how) for a Sandblast beside the main, from
    the last Glory plan (Assumptions.glory_caps: build.glory_pays, build.sandblast_life); as given where none was read."""
    life = getattr(build, "sandblast_life", None) if SANDBLAST_INSTANCE else None
    if not life or life[0] <= 0:
        return uses, duration, ""
    pays = (getattr(build, "glory_pays", None) or {}).get(SANDBLAST)
    return (uses if pays is None else min(uses, pays)), life[0], life[1]
BLADE_PLUNGE = "Blade Plunge"
PLUNGE_DISKS = 3.0


def sandblast_disks(uses: float, seconds: float = SANDBLAST_SECONDS) -> tuple[float, float, str]:
    """(Sand Disk hits a second on the boss, 1, how) of Sandblast's disk on you (see above), each lasting `seconds`."""
    u, seconds = max(float(uses or 0.0), 0.0), float(seconds or SANDBLAST_SECONDS)
    up = min(1.0, u * seconds)
    return up / DISK_HIT_S, 1.0, (f"Sandblast's disk on you {up:.0%} of the fight ({u:.3f} uses/s x {seconds:.4g} s), a hit every "
                                  f"0.15 s on the boss you stand at (LOW)")


# --- Sandblast's own damage: its disk's hits, not one hit a use (REFBUILD1 row k, the manager 19 Dec 20:39; an UNDERCOUNT
# before: next to nothing on a private build, THE USER: "sandblast is also pretty damaging") ------------------------------
# PoB scores Sandblast's Sand Disk set as one hit a use at the skill's attack rate (its Full DPS entry: TotalDPS = the
# disk's average damage a hit x Speed, the skill used nonstop), and the press model counts that entry at the uses the
# player's time grants (press_scales; "once per its duration, to keep it up"). But a use makes ONE disk that stays on you
# for its Duration and hits every 0.15 s (the 1.0 Sand Disk set, act_str.lua SandblastPlayer statset 2:
# base_skill_effect_duration 10000, sand_disk_hit_frequency_ms 150, sand_disks_attach_to_source_object_instead; its Base
# set carries base_deal_no_damage; the gem text above). So while the disk is up it hits the boss you stand at 1 / 0.15 =
# 6.67 times a second whatever the presses (one disk at a time: a new one extends it, the text). The model:
#   up = min(1, uses x Duration) (PoB's Duration for the Sand Disk set: the build's Skill Effect Duration read; the
#   extension's cap not read), hits = up / 0.15 (a hit every 0.15 s while up),
#   disk DPS = hits x the disk's damage a hit (PoB's TotalDPS / Speed for the set: AverageHit x HitChance),
#   added = disk DPS - what the press already counts (PoB's Full DPS entry x its press scale), never below 0.
# LOW-MEDIUM: the boss taken within the disk's radius all the time it is up (you stand at a melee boss; the catch-up
# share isn't taken off); one disk, its hits not raised by attack speed (the frequency is fixed in the data);
# sand_disks_use_both_hands_while_dual_wielding left at PoB's hit (UNVERIFIED how the two hands combine: FOR mech-r1 row
# n); its Ignite / Bleed from the disk hits not counted (an UNDERCOUNT, named). No uses (not pressed): 0, said.
SANDBLAST_DISK_ENTRY = "model-refbuild1-sandblast-disk-hits"
# (MECHR52 row 3; RESEARCH131 Q3, an UNDERCOUNT up to x2 while dual wielding) the disk set carries
# sand_disks_use_both_hands_while_dual_wielding (game-27491293 GrantedEffectStatSets SandblastSandDiskPlayer
# ImplicitStats; also BladePlungeSandDisksPlayer and PlungingBladeSandDisksRogueExileDuelist1; checked 21 Dec: every
# GrantedEffectStatSets, Mods, PassiveSkills, SoulCoreStats and BuffDefinitions row for Stats ids holding both_hands
# (none in the last four); poe2db Sandblast 21 Dec shows it only as the raw stat line, no text). It has no stat description and
# no PoB map (checked: the 1.0 overlay and vendor SkillStatMap), so PoB alternates the hands on it: its hit is
# (main hand + off hand) / 2 (bridge useRates weapons "alternate"; CalcOffence combineStat). Reading (MEDIUM, from the
# stat's name): each disk tick uses BOTH weapons. Whether as one combined hit or as two separate hits isn't in the data
# (LOW-MEDIUM; the disk set's IgnoredStats drop the "both weapons Hit separately" display, but Sand Scour's and
# Gladiator's Prowess' sand sets drop it too without the stat, so that tells nothing; poe2db's Blade Plunge disks show
# "both weapons Hit separately with 30% less damage", Sandblast's show no such line); a tick's damage is the two hands'
# sum either way, so the headline is x2 PoB's alternating hit, and the disk's Ignite / Bleed read two hits a tick (the
# separate-hits reading: the lower for a strongest-only Ignite, where one combined hit would make a bigger instance).
# Row: one hand a tick (PoB's alternation), named in the note. A weapons "both" row already holds both. Off with
# POE2_DISK_BOTH_HANDS=0.
DISK_BOTH_HANDS = os.environ.get("POE2_DISK_BOTH_HANDS", "1") != "0"


def disk_hands(row: dict | None) -> float:
    """(MECHR52) PoB-hits a Sand Disk tick deals for a disk set row whose stat uses both hands (DISK_BOTH_HANDS' note):
    2 where PoB alternates the hands, else 1."""
    return 2.0 if DISK_BOTH_HANDS and (row or {}).get("weapons") == "alternate" else 1.0


# (MECHR67, the manager 24 Dec 05:50; an UNDERCOUNT x2 from 1.0.1's data on) Game 27643583 gives SandblastSandDiskPlayer
# display_skill_hits_with_both_weapons_when_dual_wielding (27491293 doesn't; checked: every non-monster GrantedEffectStatSets
# row of both exports: it and ArcticCyclonePlayer gained it, none lost it; its text, "both weapons Hit separately", is MECHR52's
# two-hits reading above; second source UNVERIFIED), so PoB doubles the disk itself (row weapons "both":
# its "DPS" MORE 100, its ailments' stacks with it; its Speed stays the uses). disk_hands is then 1: the DAMAGE is counted
# once a weapon, as before. The HITS are two a tick on either data, so what counts hits (Decay, a Shock's / Ignite's chance
# a hit, a main's on-hit readers, Glory) reads disk_hits.
def disk_hits(row: dict | None) -> float:
    """(MECHR67) the hits a Sand Disk tick lands: 2 while dual wielding (each weapon its own), whether PoB alternates the
    hands on the set ("alternate") or doubles them itself ("both"), else 1. For its damage: disk_hands."""
    return 2.0 if DISK_BOTH_HANDS and (row or {}).get("weapons") in ("alternate", "both") else 1.0


def sandblast_disk_model(uses: float, duration: float, hit: float, counted: float, hands: float = 1.0,
                         life_how: str = "", both: float = 1.0) -> tuple[float, dict | None]:
    """(added DPS, note or None) for Sandblast's own disk (see above): `uses` its uses a second (the press rate the
    ledger grants), `duration` its Sand Disk's Duration (s, PoB's), `hit` the disk's damage a hit on the boss (PoB's
    TotalDPS / Speed for the Sand Disk set), `counted` what Full DPS already counts for it (its entry x press scale),
    `hands` (MECHR52: disk_hands) PoB's hits a tick deals: 2 while dual wielding, both weapons a tick. `life_how`
    (MECHR64, sandblast_held): `duration` is the disk's whole life, worked out so. `both` (MECHR67: disk_hits / hands): the
    hits already summed in `hit`, 2 where PoB doubles the disk itself; for the note."""
    u, d = max(uses or 0.0, 0.0), max(duration or 0.0, 0.0)  # (MISSING11, U182: no float(), which would drop whose reading it is)
    one, c = max(hit or 0.0, 0.0), max(counted or 0.0, 0.0)
    k = max(float(hands or 1.0), 1.0)
    h = one * k
    if h <= 0:
        return 0.0, None
    up = min(1.0, u * d)
    hits = up / DISK_HIT_S
    disk = hits * h
    added = max(0.0, disk - c)
    if u <= 0:
        return 0.0, {"label": "Sandblast: its Sand Disk's hits*", "value": "0 DPS (not used)", "confidence": "LOW-MEDIUM",
                     "entry": SANDBLAST_DISK_ENTRY,
                     "basis": (f"Sandblast isn't used (its press is 0), so its disk never hits; used once per its "
                               f"{d:.2f} s Duration it would hit {1 / DISK_HIT_S:.2f} times a second at {h:,.0f}: "
                               f"{h / DISK_HIT_S:,.0f} DPS")}
    return added, {
        "label": "Sandblast: its Sand Disk's hits*", "value": f"{disk:,.1f} DPS ({added:+,.1f} on the press's count)",
        "confidence": "LOW-MEDIUM", "entry": SANDBLAST_DISK_ENTRY,
        "basis": (f"one disk a use stays on you for its {d:.2f} s Duration and hits every 0.15 s (the 1.0 Sand Disk set: "
                  f"sand_disk_hit_frequency_ms 150; PoB scores one hit a use): {u:.3f} uses a second x {d:.2f} s = up "
                  f"{up:.0%} of the fight, {hits:.2f} hits a second on the boss you stand at x {h:,.0f} a hit (PoB's "
                  f"average damage for the set, hit chance in) = {disk:,.1f} DPS, where the press counted {c:,.1f}. LOW-"
                  "MEDIUM: the boss within the disk's radius all the time it is up"
                  + (f"; the disk's life: {life_how}; no Glory toward the next one comes while it is up (KeywordPopups "
                     f"Glory), so it is down while its Glory refills; row, up all fight (as read before): "
                     f"{h / DISK_HIT_S:,.1f} DPS" if life_how else "")
                  + (f"; dual wielding, each tick uses both weapons (sand_disks_use_both_hands_while_dual_wielding, "
                     f"MEDIUM; combined or two hits: LOW-MEDIUM, the same sum): {k:g} x PoB's alternating hit "
                     f"{one:,.0f}; row, one hand a tick (PoB's alternation): {hits * one:,.1f} DPS" if k > 1 else "")
                  + (f"; dual wielding, both weapons hit separately each tick (the disk's own stat), {both:g} hits summed in "
                     f"that number: {hits * both:.2f} hits a second" if both > 1 else "")),
        "play": (f"Keep a Sand Disk up: use Sandblast when its Glory is full and stay at the boss; with it up "
                 f"{up:.0%} of the fight {disk:,.0f} DPS, without it 0")}


# (MECHR65, the manager 22 Dec 13:50, MECHR64's named gap; a large UNDERCOUNT) A MAIN Sandblast: PoB scores its Sand Disk set
# at the trigger rate Assumptions.glory_main gives it (its Glory's uses a second), ONE hit a use (POE2T37240: 18.8 a hit x
# 0.058 uses/s = 1.09 DPS). A use's disk is the side disk above: one on you for its life, a hit every 0.15 s, both weapons
# a tick while dual wielding (disk_hands: x2 on PoB's alternating hit, once). Its uses wait out the disk and then refill
# (models.glory_plan, KeywordPopups Glory), so it is up min(1, uses x life). The line: "DPS" MORE x k on the main's own group,
# k = up / 0.15 x hands / uses, the hits a use. PoB multiplies its ailments' stacks by the same line (CalcOffence 5089: the
# chance x DpsMultiplier x duration x Speed), so its Ignite / Bleed / Poison are those hits' too, at PoB's own caps, and
# its leech and hit recovery rates (3899). Its Speed stays the uses (its cost); its on-hit readers take the hits from
# models.SPREAD_KEY. LOW-MEDIUM, as the side disk: you stand at the boss all the time it is up. No Glory source: 0 uses, 0.
# POE2_SANDBLAST_MAIN=0: one hit a use, as before.
def sandblast_main_hits(uses: float, life: float, hands: float = 1.0) -> tuple[float, float]:
    """(share of the fight a main Sandblast's disk is up, PoB-hits a use) from its uses a second and one disk's life (s);
    `hands`: disk_hands. (0, 0) with no use."""
    u, d = max(float(uses or 0.0), 0.0), max(float(life or 0.0), 0.0)
    up = min(1.0, u * d)
    return (up, up / DISK_HIT_S * max(float(hands or 1.0), 1.0) / u) if up > 0 else (0.0, 0.0)


DISK_AILMENT_SECONDS = {"Ignite": 4.0, "Bleed": 5.0, "Poison": 2.0}  # (PoB's Data bases, where the row has no duration)


def disk_window(uses: float, life: float, ailment: str, row: dict | None = None) -> float:
    """The most of the fight an ailment of Sandblast's disk can be on the boss: min(1, uses x (its life + the ailment's
    duration)), since nothing hits between two disks; the duration from PoB's `row` (useRates), else the base."""
    lasts = float((row or {}).get(f"{ailment}Duration") or 0.0) or DISK_AILMENT_SECONDS[ailment]
    return min(1.0, max(float(uses or 0.0), 0.0) * (max(float(life or 0.0), 0.0) + lasts))


def sandblast_main_model(uses: float, life: float, life_how: str, hands: float, hit: float,
                         both: float = 1.0) -> tuple[float, dict | None]:
    """(PoB-hits a use, note or None) for a main Sandblast (the note above): `uses` its Glory's uses a second, `life` one disk's
    seconds (sandblast_life), `hands` disk_hands, `hit` PoB's average damage a hit for the set (one alternating hit; the sum
    of both weapons' where PoB doubles it: `both` 2, MECHR67, disk_hits / hands). Its hits a use: that x `both`."""
    up, k = sandblast_main_hits(uses, life, hands)
    if k <= 0:
        return 0.0, None
    one = max(float(hit or 0.0), 0.0) / both
    a_second = k * both * uses
    return k, {
        "label": "Sandblast: its Sand Disk's hits (the main skill)*",
        "value": f"{k * both:.1f} hits a use ({a_second:.2f} a second)",
        "confidence": "LOW-MEDIUM", "entry": SANDBLAST_DISK_ENTRY,
        "basis": (f"one disk a use stays on you {life:.2f} s ({life_how}) and hits every 0.15 s (the 1.0 Sand Disk set: "
                  f"sand_disk_hit_frequency_ms 150; PoB scores one hit a use): {uses:.3f} uses a second (its Glory; none comes "
                  f"while the disk is up, KeywordPopups Glory) = up {up:.0%} of the fight, {a_second:.2f} hits a second on the "
                  f"boss you stand at x {one:,.0f} a hit (PoB's average damage for the set); its ailments and on-hit effects "
                  f"at the same hits. LOW-MEDIUM: the boss within the disk's radius all the time it is up. Rows: one hit a "
                  f"use (as before) x{1 / k:.4f}; the disk up all fight x{1 / up:.2f}"
                  + (f"; dual wielding, each tick uses both weapons (sand_disks_use_both_hands_while_dual_wielding, MEDIUM; "
                     f"combined or two hits: LOW-MEDIUM, the same sum), {hands:g} x PoB's alternating hit; one hand a tick "
                     f"(PoB's alternation) x{1 / hands:g}" if hands > 1 else "")
                  + ("; dual wielding, both weapons hit separately each tick (the disk's own stat)" if both > 1 else "")),
        "play": (f"Use Sandblast as soon as its Glory is full and stay at the boss: its disk is up {up:.0%} of the fight. "
                 "Keep hitting with your other skills once it ends: they make the Glory for the next one.")}


def plunge_disks(uses: float, sand: float, others: float = 0.0, limit: int = 10) -> tuple[float, float, str]:
    """(Sand Disk hits a second on the boss, a disk's max hits, how) of Blade Plunge's Sand Stance uses (`sand` their
    share of its uses; `uses` its plunge attacks a second); `others` (MECHR4, the manager 11:09) the other makers' Buried
    Blades a second near the boss (buried.blade_supply: Earthrend, Rain of Steel; each lives until the next release,
    R101-52), each with a disk on a Sand Stance plunge; `limit` the Buried Blade Limit. (MECHR7) Each disk hits every
    0.15 s while the channel is held (see above)."""
    import math

    from builder.preview import plunge as plunge_preview

    s = min(max(float(sand or 0.0), 0.0), 1.0)
    u = max(float(uses or 0.0), 0.0)
    more = max(float(others or 0.0), 0.0)
    n, _ = plunge_preview.best_channel(u, int(limit))
    if s <= 0 or u <= 0 or n <= 0:
        return 0.0, 1.0, (f"Blade Plunge: no use from Sand Stance ({s:.0%} of its {u:.2f} uses/s): no disks")
    t = 1.0 / u
    fis = plunge_preview.FISSURES
    made = [min(fis, max(0, int(limit) - fis * (k - 1))) for k in range(1, n + 1)]
    held = [max(1, math.floor((n - k) * t / DISK_HIT_S + 1e-9)) for k in range(1, n + 1)]
    own_every = sum(m * h for m, h in zip(made, held)) / n * u  # (every Blade's disk on the boss: the row)
    own = own_every * plunge_preview.AIMED_SHARE
    other_hits = max(1, math.floor(n * t / 2 / DISK_HIT_S + 1e-9))
    rate = s * (own + more * other_hits)
    most = math.floor((n - 1) * t / DISK_HIT_S + 1e-9) + 1
    row = s * (own_every + more * other_hits)
    return rate, float(most), (
        f"Blade Plunge: a disk at each Buried Blade on a use from Sand Stance ({s:.0%} of its {u:.2f} plunges/s), "
        f"hitting every 0.15 s while held (disks don't move): a channel of {n} plunge(s) ({t:.2f} s each), "
        f"{'/'.join(str(h) for h in held)} hits for plunge 1..{n}'s Blades, the aimed Blade's disk on the boss (1 of "
        f"{fis}; row, all {fis}: {row:.2f} hits/s) + the other makers' {more:.2f} Blades/s near the boss, "
        f"{other_hits} hits each (held half the channel on average); MEDIUM-LOW")


# --- Blade Plunge's Blood Ground from Blood Stance (MECHR14, the manager 17 Dec 01:41 row 1, from GEMR19; RESEARCH120 B33,
# MEDIUM: Blood Ground from several makers doesn't stack, only the strongest applies) ------------------------------------
# 1.0 text (overlay 27434897 BladePlungePlayer): "Using this Skill from Blood Stance ... creates Blood Pools ... around the
# Buried Blades, damaging nearby enemies for as long as you hold the Skill". Its "Blood Ground" stat set (set 4:
# base_physical_damage_to_deal_per_minute, radius 2 m, base_skill_effect_duration 4000 = base_maximum_channel_time_ms,
# so read as lasting while held, as the Sand Disks set's, MEDIUM) is PoB's own: the search scores it only when it picks
# that set as the main's, and then at full uptime on every use (PoB's DoT, no stance gate). Before this nothing scored it
# from the Blood Stance uses (the STANCE_VARIANTS note: "Not read: Blade Plunge's Blood Ground"), and nothing published
# it, so gem-10's blood_ground_dps (the strongest ground, never the sum) couldn't see it beside Blood Pool / Vaal
# Standard's Blood Fields (an OVERCOUNT after the merge where both are under the boss).
# Uptime on the boss: the share s of its plunges from Blood Stance (stance_shares' blood + both, the same share
# plunge_disks reads for Sand), and within such a channel of n plunges (plunge.best_channel) the pool round the aimed
# fissure's Blade (plunge.AIMED_SHARE's headline: the aimed Blade at the boss, LOW) stands from the first plunge's Blade to
# the release: (n - 1) / n of the channel (pools of later Blades overlap it: one ground). Headline s x (n - 1) / n; the
# row: s (a pool at the boss from the channel's start, or the set's 4 s lingering past the release). Not read (named):
# (MECHR25: Blood-Soaked uses now counted, coat_shares in the caller), a Blade Plunge BESIDE the main on that set (its Full DoT entry at full
# uptime: an OVERCOUNT where Full DPS adds it).
PLUNGE_BLOOD_SET = "Blood Ground"
PLUNGE_BLOOD_ENTRY = "model-mechr14-plunge-blood-ground"


def plunge_blood_ground(sets: list[dict], uses: float, blood: float, scored: str | None = None, limit: int = 10,
                        scale: tuple[float, str] = (1.0, "")) -> tuple[float, tuple[float, float, float] | None, list[dict]]:
    """(added DPS, (DoT a second, uptime 0..1, PoB's counted DPS) or None, notes) of Blade Plunge's Blood Ground on the
    boss: `sets` the main group's setRates sets, `uses` its plunges a second, `blood` the share of them from Blood Stance
    (blood + both), `scored` the main's scored set label (PoB counts the DoT at full uptime when it is this set), `limit`
    the Buried Blade Limit, (MECHR21) `scale` (factor, how) on the DoT PoB doesn't apply (Coagulation: coagulation_scale).
    Added = DoT x factor x uptime - PoB's counted (see above)."""
    from builder.preview import plunge as plunge_preview

    row = next((s for s in sets or [] if s.get("label") == PLUNGE_BLOOD_SET), None)
    if row is None:
        return 0.0, None, []
    raw = max(float(row.get("TotalDot") or 0.0), 0.0)
    dot = raw * max(float(scale[0]), 0.0)  # (MECHR21: Coagulation; PoB scores the raw DoT)
    s = min(max(float(blood or 0.0), 0.0), 1.0)
    u = max(float(uses or 0.0), 0.0)
    n, _ = plunge_preview.best_channel(u, int(limit))
    up = s * (n - 1) / n if n > 0 else 0.0
    counted = raw if scored == PLUNGE_BLOOD_SET else 0.0
    added = dot * up - counted
    if dot <= 0 or (s <= 0 and counted <= 0):
        return 0.0, (dot, 0.0, counted), []
    return added, (dot, up, counted), [{
        "label": "Blade Plunge: Blood Pools from Blood Stance*", "value": f"{dot * up:,.1f} DPS",
        "confidence": "LOW", "entry": PLUNGE_BLOOD_ENTRY,
        "basis": (f"{dot:,.1f} Physical a second (PoB's Blood Ground set) x up {up:.0%}: {s:.0%} of its {u:.2f} "
                  f"plunges/s from Blood Stance, the pool round the aimed fissure's Blade at the boss (LOW) from the first "
                  f"plunge to the release of a {n}-plunge channel ({max(n - 1, 0)}/{n}); row, the whole channel: "
                  f"{dot * s:,.1f}. "
                  + (f"{scale[1]}. " if scale[1] else "")
                  + (f"PoB scores this set at full uptime ({counted:,.1f}), so {added:+,.1f} is added. " if counted else "")
                  + "Only the strongest Blood Ground applies on the boss (RESEARCH120 B33): other makers (Blood Pool, "
                  "Vaal Standard's Blood Fields) add only beyond it (build.plunge_blood_ground)"),
        "play": (f"Enter Blood Stance before you channel Blade Plunge, aim a fissure at the boss and hold: Blood Pools "
                 f"stand round the Blades while held. Without Blood Stance: 0; as built: {dot * up:,.1f} DPS")}]


# --- A stance-only set is no choice with no use in that stance (MECHR25, the manager's CROSS-LANE CHECK 17 Dec 09:43 from
# PARSE17; an OVERCOUNT of the clear half) ---------------------------------------------------------------------------
# The 1.0 texts (overlay 27464856 act_str.lua descriptions): Blade Plunge "Using this Skill from Blood Stance ... Blood
# Pools ... from Sand Stance ... sand disks"; Worldcutter "Using this Skill from Blood or Sand Stances creates Blood
# Ground or a damaging wall of wind"; Cyclone / Arctic Cyclone "from Blood or Sand Stances causes blood waves or sand
# disks"; Sword Slash "a blood wave from Blood Stance, or a sand disk from Sand Stance"; Perforate "a Blood Nova if you
# are in Blood Stance" (+ its Sand Disks from Sand Stance). Each such set happens only on a use in that stance (or one
# that finds Blood-Soaked / Sand-Ingrained: coat_shares, counted in the shares). The boss DPS of such a set is already
# gated (plunge_blood_ground; stance_variant_model averages the uses by stance), but with NO use in its stance the set
# stayed a choice, and the chooser's clear value counted its area at every use (GEM60's finding; MECHR15 POE2T31230 the
# same for an Ambush set): an OVERCOUNT. Now its share 0 makes it set_never (gems.never_sets), with a note.
STANCE_ONLY_SETS: dict[str, dict[str, tuple[str, ...]]] = {
    "Blade Plunge": {"Blood Ground": ("blood", "both"), "Sand Disks": ("sand", "both")},
    "Worldcutter": {"Blood-Enhanced": ("blood", "both"), "Sand-Enhanced": ("sand", "both")},
    "Cyclone": {"Blood-Enhanced": ("blood", "both"), "Sand-Enhanced": ("sand", "both")},
    "Arctic Cyclone": {"Blood-Enhanced": ("blood", "both"), "Sand-Enhanced": ("sand", "both")},
    "Sword Slash": {"Blood Wave": ("blood", "both"), "Sand Disk": ("sand", "both")},
    "Perforate": {"Blood Waves": ("blood", "both"), "Sand Disks": ("sand", "both")},
}
STANCE_SET_ENTRY = "model-mechr25-stance-only-sets"


def stance_set_never(main_name: str | None, shares: dict[str, float], labels=None) -> list[dict]:
    """The note making each STANCE_ONLY_SETS set of the main no choice when its stance kinds' `shares` (stance_shares /
    channel_shares after coat_shares) sum to 0; `labels` the skill's set labels (None: all listed). [] otherwise."""
    gated = STANCE_ONLY_SETS.get(main_name or "") or {}
    have = set(labels) if labels is not None else set(gated)
    gone = [label for label, kinds in gated.items()
            if label in have and sum(max(float(shares.get(k) or 0.0), 0.0) for k in kinds) <= 0]
    if not gone:
        return []
    return [{"label": f"{main_name}: its stance-only sets*", "value": f"no choice: {', '.join(gone)}",
             "confidence": "MEDIUM", "entry": STANCE_SET_ENTRY, "set_never": gone,
             "basis": (f"{', '.join(gone)} happen{'s' if len(gone) == 1 else ''} only on a use from Blood / Sand Stance "
                       f"(the skill's 1.0 text); the build has no such use (its stance entries and Blood-Soaked / "
                       f"Sand-Ingrained coats give a share of 0), so the set is not a way to play (its clear area was "
                       f"counted on every use before: an OVERCOUNT). Without a stance entry: 0"),
             "play": (f"Enter the stance before {main_name} (Bloodied Blade / Gladiator's Prowess spending a Frenzy "
                      "Charge, a Sand Stance entry) to use these sets")}]


# --- Charged Buried Blades need Chaining Lightning beams (MECHR14, the manager 17 Dec 01:47 row 1; an OVERCOUNT before) -
# The game (ActiveSkills triggered_blade_pillar / _on_hit / _from_frenzy_charge and KeywordPopups BuriedBlade, 27434897):
# "Blades can be charged by Chaining Lightning beams, causing them to fire their own Chain Lightning at nearby targets";
# weaponmaster_triggered_blade_pillar (Blades of the Blackguard) the same. Blade Plunge's "Lightning Bolts" set is its
# charged Blades' explosions (blade_plunge_statset_1: "Charged Blade explosions Convert {0}% of Physical damage to
# Lightning damage and fire lightning bolts at nearby enemies"). PoB scores such a set on EVERY use when the search picks
# it (POE2T31214: Blade Plunge's Lightning Bolts 177.1 vs its plunge 133.1), with no beam in the build.
# The beam makers: every 1.0 skill one of whose sets carries is_source_of_chaining_lightning_damage (the overlay's
# Skills/*.lua, read here, so a new one counts by itself; 17 Dec: Lightning Arrow, Arc, Ball Lightning, Ember Fusillade's
# Beam, Orb of Storms, Living Lightning's bolts, Galvanic Rounds, Valako's Charge, Charged Slash, Charged Arc Bolts, Voltaic
# Beam, Voltaic Trap Conduit's beam, Brinerot's two, the Skeletal Storm Mage's Arc (a minion's, through Minions.lua), and
# the charged Blades' own sets, which need a charge first, so not a maker). Second source: ActiveSkills' texts naming
# Chaining Lightning beams (Lightning Arrow, Galvanic Rounds, Voltaic Beam; Stormblast Bolts' "if a Lightning beam has
# chained to it") are all in that set (checked 17 Dec, scratch/mechr14/q_beams.py); whether the stat is exactly what
# charges a Blade is a READING (MEDIUM: the stat names the damage as a chaining-lightning source, and the texts' makers
# all carry it). Not read (named): a Spectre's chaining lightning (spectre.lua), a Companion's.
# So: no maker in the build: the set is never a choice (set_never, gems.never_sets) and the note says why (0, labelled).
# With one: the set stays PoB's (LOW: every use taken as from charged Blades, an OVERCOUNT where the beams don't reach
# the Blades; a row for the manager).
CHARGED_SETS = {"Blade Plunge": "Lightning Bolts", "Buried Blade": "Charged Blades",
                "Blades of the Blackguard": "Charged Blades"}
CHAIN_SOURCE_STAT = "is_source_of_chaining_lightning_damage"
CHARGED_ONLY = re.compile(r"^(Weaponmaster)?TriggeredBladePillar")  # (a charged Blade's own sets: need a charge first)
CHARGED_ENTRY = "model-mechr14-charged-blades"
_CHAIN_SOURCES: dict[str, frozenset[str]] = {}  # (by the data folder read)


def chain_sources(texts: dict[str, str] | None = None) -> frozenset[str]:
    """PoB skill ids that make Chaining Lightning (see above): a set with CHAIN_SOURCE_STAT, or a minion with such a skill
    (`texts`: {file: lua text} for a test; None: the active data's Skills/*.lua and Minions.lua, cached)."""
    default, folder = texts is None, None
    if default:
        from builder.pob import data10

        folder = data10.pob_data_file("Skills/act_str.lua").parent
        if str(folder) in _CHAIN_SOURCES:
            return _CHAIN_SOURCES[str(folder)]
        texts = {p.name: p.read_text(encoding="utf-8") for p in sorted(folder.glob("*.lua"))}
        minions = data10.pob_data_file("Minions.lua")
        texts["Minions.lua"] = minions.read_text(encoding="utf-8") if minions.is_file() else ""
    own, summons = set(), {}
    for name, text in texts.items():
        if name == "Minions.lua":
            continue
        for sid, body in re.findall(r'^skills\["([^"]+)"\] = \{\n(.*?)^\}', text, re.S | re.M):
            if f'"{CHAIN_SOURCE_STAT}"' in body and not CHARGED_ONLY.match(sid):
                own.add(sid)
            listed = re.search(r"\bminionList = \{(.*?)\}", body, re.S)
            if listed:
                summons[sid] = re.findall(r'"([^"]+)"', listed.group(1))
    minion_skills = {mid: re.findall(r'"([^"]+)"', m.group(1)) for mid, body in re.findall(
        r'^minions\["([^"]+)"\] = \{\n(.*?)^\}', texts.get("Minions.lua", ""), re.S | re.M)
        if (m := re.search(r"\bskillList = \{(.*?)\}", body, re.S))}
    via = {sid for sid, mids in summons.items() if any(s in own for m in mids for s in minion_skills.get(m, ()))}
    found = frozenset(own | via)
    if default:
        _CHAIN_SOURCES[str(folder)] = found
    return found


def beam_makers(groups: list[dict], sources: frozenset[str] | None = None) -> list[str]:
    """The build's enabled skills (in enabled groups) that make Chaining Lightning (chain_sources)."""
    sources = chain_sources() if sources is None else sources
    found = []
    for g in groups or []:
        if g.get("enabled") is False:
            continue
        ids = [(x.get("name"), x.get("skillId")) for x in g.get("gems") or [] if x.get("enabled", True)]
        ids += [(x.get("name"), x.get("id")) for x in g.get("skills") or []]
        for n, sid in ids:
            if sid in sources and n and n not in found:
                found.append(n)
    return found


def charged_set_note(main_name: str | None, makers: list[str], scored: str | None = None) -> list[dict]:
    """The note for a CHARGED_SETS main: with no beam maker, set_never (gems.never_sets drops the set as a choice)."""
    label = CHARGED_SETS.get(main_name or "")
    if not label:
        return []
    if makers and main_name == BLADE_PLUNGE:  # (MISSING10 U73: the bolts are added to the plunge, never in its place)
        return [{"label": f"{main_name}: '{label}' needs charged Blades*", "value": "added to the plunge",
                 "confidence": "MEDIUM", "entry": CHARGED_ENTRY, "set_never": [label],
                 "basis": (f"a charged Blade's explosion fires them; the build's beams come from {', '.join(makers)}. As the "
                           "skill's own damage PoB would score one at every plunge and drop the plunge's hit, so the set isn't "
                           "a choice: the explosions' own row adds the bolts of the Blades charged"),
                 "play": f"Hit near your Buried Blades with {makers[0]} so its beams charge them before you release"}]
    if makers:
        return [{"label": f"{main_name}: '{label}' needs charged Blades*", "value": ", ".join(makers),
                 "confidence": "LOW", "entry": CHARGED_ENTRY,
                 "basis": (f"Blades are charged by Chaining Lightning beams; the build makes them ({', '.join(makers)}). "
                           f"{('the charged share from their beams a second: the zaps note' if main_name in ZAP_SETS else 'PoB scores the set on every use (LOW: every Blade taken as charged, an OVERCOUNT where the beams do not reach the Blades)') if scored == label else 'not the scored set'}"),
                 "play": f"Hit near your Buried Blades with {makers[0]} so its beams charge them"}]
    return [{"label": f"{main_name}: '{label}' needs charged Blades*", "value": "0 (no beam maker)",
             "confidence": "MEDIUM", "entry": CHARGED_ENTRY, "set_never": [label],
             "basis": ("Buried Blades are charged only by Chaining Lightning beams (the game's Buried Blade text); the "
                       "build has no skill that makes them (every 1.0 skill with is_source_of_chaining_lightning_damage, "
                       "incl. minions' and item skills'; a Spectre's or Companion's not read), so this set never happens "
                       "and is not a choice. Without beams: 0"),
             "play": "Add a Chaining Lightning skill (Lightning Arrow, Arc, Orb of Storms, Charged Slash ...) to charge "
                     "the Blades"}]


# --- Charged Blades zap for the whole charge (MECHR23, the manager 17 Dec 08:15 row 1; RESEARCH122 X13; an UNDERCOUNT) --
# The 1.0 sets (the overlay game-27464856: TriggeredBladePillarPlayer / OnHit / HighLimit and Weaponmaster
# TriggeredBladePillarPlayer, set "Charged Blades"): base_secondary_skill_effect_duration 4000 (the charge; poe2db
# Earthrend: "Blades charge for 4 s when Hit by Lightning Beams"), blade_pillar_beam_frequency_ms 800 ("Zaps every 0.8
# seconds"), blade_pillar_number_of_beams_to_create 3 ("Zaps 3 targets"), radius 35 (3.5 m), base_skill_effect_duration
# 8000 (the Blade), base_maximum_number_of_blade_pillars_allowed 10 (15 for Rain of Steel's HighLimit Blades). PoB reads
# neither the frequency nor the beams (checked: no blade_pillar_* reader in PoB's Modules, the overlay's Data, nor any
# lane tip's builder / engine / ledger, 17 Dec): it scores the set as ONE hit a Blade at the set's own Speed (POE2T31866:
# Earthrend's Buried Blade, Charged Blades 24.1 a hit x 0.864 a second = 20.8 DPS).
# So a charged Blade zaps the boss charge / 0.8 s times (5 at base; RESEARCH122 X13: "~5 zap hits per charge on a lone
# boss within 3.5 m"), one hit a zap: the 3 targets / the chains find no second target on a lone boss (MEDIUM). The
# charge scales with the Blade's duration modifiers (PoB's DurationSecondary, POE2T31869: 4.026 s;
# without it 4 s x PoB's Duration / 8 s, MEDIUM); the 0.8 s is taken as fixed (no speed stat names it, MEDIUM). Blades past the
# limit replace the oldest: a Blade lives min(its duration, limit / Blades a second) and zaps only while it lives. How
# long a Blade is charged comes from the beam makers' own rates (MECHR24, below: blade_beam_rate / blade_charged_time;
# MECHR23 had every Blade charged once, A67-421). The boss taken within the 3.5 m (the Blades erupt at the target;
# MEDIUM; row: 0 if they stand away from it). PoB's Blade rate stays (LOW, as above: the set's own Speed, not the
# parent's uses; a row).
ZAP_SETS = {"Buried Blade": "Charged Blades", "Blades of the Blackguard": "Charged Blades"}
ZAP_CHARGE = 4.0  # s, base_secondary_skill_effect_duration 4000 (the overlay's Charged Blades sets)
ZAP_BLADE = 8.0  # s, base_skill_effect_duration 8000 (the same sets)
ZAP_EVERY = 0.8  # s, blade_pillar_beam_frequency_ms 800
ZAP_LIMIT = 10  # base_maximum_number_of_blade_pillars_allowed (Rain of Steel's HighLimit Blades: ZAP_LIMIT_HIGH)
ZAP_LIMIT_HIGH = 15
ZAP_HIGH_LIMIT_PARENTS = ("Rain of Steel",)  # (its Blades are TriggeredBladePillarPlayerHighLimit, Gems.lua)
ZAP_ENTRY = "model-mechr23-blade-zaps"


def blade_zap_limit(gem_names: list[str]) -> int:
    """The Blade limit of a group holding these gems (ZAP_LIMIT_HIGH with Rain of Steel)."""
    from builder.search import live_stats  # (REL10: 12 from patch 1.0.1; Rain of Steel's as the newest export has it)

    if any(n in ZAP_HIGH_LIMIT_PARENTS for n in gem_names or []):
        return int(live_stats.value("TriggeredBladePillarPlayerHighLimit", "base_maximum_number_of_blade_pillars_allowed",
                                    ZAP_LIMIT_HIGH))
    return int(live_stats.blade_limit(ZAP_LIMIT))


# (MECHR23 turn 2, the manager 08:31 row 2: PoB rates a Buried Blade set at the set's OWN Speed (castTime 1 x the
# weapon's attacks: POE2T31866 0.864 a second), not at the Blades its maker makes: Earthrend 0.73 uses a second there, an
# OVERCOUNT of ~19%; Blade Plunge 3 a plunge, an UNDERCOUNT.) The Blades a second from the maker in the same group, its
# own set's PoB Speed (the group's first skill; the main is the Buried Blade): Earthrend one a use ("a blade to erupt at
# its terminus"; the Ready Stance series along the fissure: count not in the data, a row, UNDERCOUNT), each living its
# Duration; Blade Plunge 3 a plunge (base_number_of_fissures 3; plunge.FISSURES) up to the Limit within the channel
# plunge.best_channel picks, each Blade exploding at the channel's release ("All Buried Blades explode after you finish
# Channelling"), so living half the channel on average (as buried.blade_supply reads it). Other makers (Rain of Steel's
# Glory-gated swords, Blade Eruption's hits, Blades of the Blackguard's slam area): PoB's own rate stays (LOW, named).
BLADE_PARENTS = {"Earthrend": "Earthrend", "Blade Plunge": "Blade Plunge"}  # (maker: its set's label)
BLADE_RATE_ENTRY = "model-mechr23-blade-rate"


def blade_parent_rate(parent: str | None, rows: list[dict] | None, limit: float = ZAP_LIMIT,
                      blade: float = ZAP_BLADE) -> tuple[float, float, str] | None:
    """(Blades a second, a Blade's average life in s, how) from the group's maker (see above), or None to keep PoB's."""
    label = BLADE_PARENTS.get(parent or "")
    if not label:
        return None
    row = next((r for r in rows or [] if r.get("label") == label), None) or ((rows or [None])[0] or {})
    speed = max(number(row.get("Speed")), 0.0)
    if speed <= 0:
        return None
    if parent == "Earthrend":
        return speed, blade, f"Earthrend's {speed:.3f} uses a second (PoB's '{label}' set), one Blade a use"
    from builder.preview import plunge as plunge_preview

    n, _ = plunge_preview.best_channel(speed, int(limit))
    if n <= 0:
        return None
    channel = n / speed
    made = min(limit, plunge_preview.FISSURES * n)
    life = min(blade, channel / 2)
    return made / channel, life, (f"Blade Plunge: {plunge_preview.FISSURES} Blades a plunge up to {limit:g}, {n} "
                                  f"plunge(s) a {channel:.2f} s channel at {speed:.3f} a second, every Blade exploding at "
                                  f"the release: {made / channel:.3f} a second, each living {life:.2f} s on average")


def blade_rate_model(main_name: str | None, scored: str | None, row: dict | None,
                     blades: tuple[float, float, str] | None) -> tuple[list[dict], list[dict]]:
    """(mods, notes): a Buried Blade set (not the charged one: blade_zap_model takes the rate in there) at the maker's
    Blades a second instead of PoB's own Speed (see above)."""
    if main_name not in ZAP_SETS or blades is None or scored == ZAP_SETS[main_name]:
        return [], []
    speed = max(number((row or {}).get("Speed")), 0.0)
    if speed <= 0:
        return [], []
    k = blades[0] / speed
    mods = [raw_mod("DPS", "MORE", 100 * (k - 1), main_name, tag=BLADE_RATE_ENTRY)] if abs(k - 1) > 1e-9 else []
    return mods, [{"label": f"{main_name}: Blades a second from their maker*", "value": f"x{k:.3f}",
                   "confidence": "MEDIUM", "entry": BLADE_RATE_ENTRY,
                   "basis": (f"{blades[2]}: {blades[0]:.3f} Blades a second, where PoB rates the '{scored}' set at its "
                             f"own {speed:.3f} (castTime 1): x{k:.3f}")}]


# (MECHR24, A67-421 an OVERCOUNT + the re-charged Blades row an UNDERCOUNT, the manager 17 Dec 09:15 row 1) A Blade is
# charged only when a Chaining Lightning beam reaches it ("Blades can be charged by Chaining Lightning beams"; Lightning
# Arrow's text: "any Chaining Lightning beams can Chain to it": a Blade is a chain target). So the charged share comes
# from the build's own beam makers' uses, not "every Blade charged once": a maker in another group fires `uses` a second
# (Assumptions._side_rows: its trigger rate, cooldown, duration or the search's press choice; none: 0), hits the boss
# and Chains to up to ChainMax more targets (PoB's own ChainMax on its row: the Blades erupting at the boss, MEDIUM-LOW;
# a maker that can't chain reaches none: 0). With A Blades alive (the maker's Blades a second x their life, at most the
# limit), a use reaches a given Blade with chance min(1, ChainMax / max(A, 1)), so each Blade is charged at
# lam = sum(uses x that chance) a second, the charges spread evenly (Poisson, MEDIUM), each (re)setting the charge c.
# A Blade living L is charged for blade_charged_time(L, c, lam) of it (at t it is charged iff a beam came in
# [t - c, t]): about lam x L^2 / 2 at a slow rate, its whole life at a fast one (re-charged all its life). Rows (named):
# a maker in the Blade's own group has no separate rate (0, listed); Orb of Storms / Lightning Arrow's own beams fire
# from the orb / arrow at nearby targets (their use rate, not their bolts: an UNDERCOUNT there); a beam also needs the
# Blade within its chain range (taken as yes: the Blades erupt at the boss).
def blade_charged_time(life: float, charge: float, lam: float) -> float:
    """Seconds of a Blade's `life` it is charged, charges at `lam` a second (Poisson), each lasting `charge` s."""
    if life <= 0 or charge <= 0 or lam <= 0:
        return 0.0
    if life <= charge:
        return life - (1 - math.exp(-lam * life)) / lam
    return charge - (1 - math.exp(-lam * charge)) / lam + (life - charge) * (1 - math.exp(-lam * charge))


def beam_maker_row(row: dict, uses: float, why: str, orb_bolts: dict | None = None
                   ) -> tuple[str, float, float | None, str]:
    """(MECHR28; MECHR24's named UNDERCOUNT) a beam maker's (name, beams a second, targets a beam event reaches, how) for
    blade_beam_rate from its useRates row and its uses a second (Assumptions._side_rows):
    - Orb of Storms: its bolts a second (build.orb_bolt_groups: models.side_orbs / orb_cycle, the timer bolts and the
      casts near it), not its casts (one cast every ~12 s fires several bolts); no cycle read: its casts, as before;
    - Lightning Arrow: on hitting, each arrow "will fire Chaining Lightning beams at nearby enemies" (1.0 text), up to
      lightning_arrow_maximum_number_of_extra_targets (2-5 by level on its Projectile set, the 1.0 overlay; the bridge's
      beamTargets, read from every set) an arrow: reach = max(its arrows a use (PoB's projectileCount) x that, PoB's
      ChainMax: the Beam set's number_of_chains 2, POE2T32025). Each beam's own Chains on top aren't added: the lower
      reading (named);
    - else PoB's ChainMax, as before."""
    name = row.get("name") or "a beam maker"
    bolts = (orb_bolts or {}).get(row.get("index"))
    if name == "Orb of Storms" and bolts is not None and number(bolts) > 0:
        return name, number(bolts), row.get("ChainMax"), f"its {number(bolts):.3f} bolts a second (models.side_orbs)"
    targets = number(row.get("beamTargets"))
    if targets > 0:
        arrows = max(number(row.get("projectileCount")), 1.0)
        return (name, uses, max(arrows * targets, number(row.get("ChainMax"))),
                f"{why}; {arrows:g} arrow(s) x {targets:g} beam target(s) an arrow")
    return name, uses, row.get("ChainMax"), why


def blade_beam_rate(beams: list[tuple[str, float, float | None, str]] | None, alive: float) -> tuple[float, str]:
    """(charges a Blade gets a second, how) from `beams` [(maker, uses a second, PoB's ChainMax or None, why)] with
    `alive` Blades up at a time (see above)."""
    lam, parts = 0.0, []
    for name, uses, chains, why in beams or []:
        uses, reach = max(number(uses), 0.0), max(number(chains), 0.0)
        p = min(1.0, reach / max(alive, 1.0))
        lam += uses * p
        parts.append(f"{name} {uses:.3f} uses a second ({why}) x {reach:g} chain(s) over {max(alive, 1.0):.2f} Blades "
                     f"= {uses * p:.3f}" + (" (it can't chain: reaches none)" if reach <= 0 else ""))
    return lam, "; ".join(parts) or "no beam maker with a use rate: no Blade is charged (0)"


def blade_zap_model(main_name: str | None, scored: str | None, row: dict | None, makers: list[str],
                    limit: float = ZAP_LIMIT, blades: tuple[float, float, str] | None = None,
                    beams: list[tuple[str, float, float | None, str]] | None = None, taken: float = 0.0
                    ) -> tuple[list[dict], list[dict]]:
    """(mods, notes): a ZAP_SETS main on its charged set zaps every 0.8 s while charged (see above); `row` is the set's
    setRates entry (Speed: PoB's Blades a second; Duration: the Blade's, with the build's modifiers); `blades`
    (blade_parent_rate) the maker's Blades a second and their life, else PoB's Speed (LOW); `beams` the beam makers'
    rates (blade_beam_rate; None or none with a rate: 0 zaps, the set scores 0); `taken`: the times a second something
    takes a Blade's charge (missing10.slash_beams)."""
    label = ZAP_SETS.get(main_name or "")
    if not label or scored != label or not makers:
        return [], []
    row = row or {}
    speed = max(number(row.get("Speed")), 0.0)
    if speed <= 0:
        return [], []
    rate, rate_how = (blades[0], blades[2] + " (MEDIUM)") if blades else (speed, "PoB's own rate: LOW")
    if rate <= 0:
        return [], []
    blade = number(row.get("Duration")) or ZAP_BLADE
    charge = number(row.get("DurationSecondary")) or ZAP_CHARGE * blade / ZAP_BLADE  # (PoB's own charge length if read)
    life = min(blade, blades[1]) if blades else blade
    life = min(life, limit / rate) if limit > 0 else life
    alive = rate * life
    lam, beam_how = blade_beam_rate(beams, alive)
    from builder.search import missing10  # (U57: Charged Slash's Readied Spins take the charge)

    charged = missing10.charged_time(life, charge, lam, taken)
    zaps = charged / ZAP_EVERY
    k = zaps * rate / speed
    mods = [raw_mod("DPS", "MORE", 100 * (k - 1), main_name, tag=ZAP_ENTRY)] if abs(k - 1) > 1e-9 else []
    capped = f"; a Blade lives {life:.2f} s (its maker / the limit of {limit:g})" if life < blade else ""
    once = min(charge, life) / ZAP_EVERY
    return mods, [{
        "label": f"{main_name}: charged Blades zap while charged*", "value": f"{zaps:.2f} zaps a Blade, x{k:.2f}",
        "confidence": "MEDIUM", "entry": ZAP_ENTRY,
        "basis": (f"a charged Blade zaps every {ZAP_EVERY:g} s while charged, each charge {charge:.2f} s (PoB's "
                  f"secondary duration, else {ZAP_CHARGE:g} s x the Blade's {blade:.2f} s / {ZAP_BLADE:g} s){capped}. "
                  f"Charges come from the beams: {beam_how}: {lam:.3f} a Blade a second, evenly spread, so a Blade "
                  f"is charged {charged:.2f} s of its {life:.2f} s ({once:.2f} zaps if charged once at birth, "
                  f"{life / ZAP_EVERY:.2f} if all its life): {zaps:.2f} zaps, one hit each on a lone boss (3 targets, "
                  f"no second one), at {rate:.3f} Blades a second ({rate_how}) where PoB scores one hit a Blade at "
                  f"{speed:.3f}: x{k:.3f}. The boss and the Blades taken within the zaps' 3.5 m and the beams' chain "
                  f"range (the Blades erupt at it; MEDIUM)"),
        "play": (f"Hit the boss with {makers[0]} while your Blades stand by it so its chains charge them: "
                 f"{zaps:.1f} zaps a Blade. Without beams: 0; with a beam on every Blade all its life: "
                 f"{life / ZAP_EVERY:.1f}")}]


# --- Coursing Energy: Lightning Hits on a boss on Shocked Ground build Electrocute (MECHR23, the manager 17 Dec 08:15
# row 2; an UNDERCOUNT for Lightning builds that make Shocked Ground) ---------------------------------------------------
# The notable Coursing Energy (shock_mitigation8_, 1.0 tree; stat all_lightning_damage_to_enemies_on_shocked_ground_can_
# electrocute): "Lightning Damage from Hits against enemies on Shocked Ground Contributes to Electrocution Buildup". Its
# only carrier in 27434897's PassiveSkills / Mods / stat sets / SoulCoreStats / BuffDefinitions / UtilityFlaskBuffs
# (checked by MECHR22: scratch/mechr21/uses.py; poe2db not consulted: UNVERIFIED there); the TEXT is read here, so a new
# carrier with the same words is read too. Unread before (checked 17 Dec: not in PoB's ModCache (vendor) nor ModParser,
# which has no Electrocute-buildup line; the statmap marks it "unmatched"; no reader by text or stat on any lane tip's
# builder / engine / ledger).
# PoB's Electrocute buildup (CalcOffence 5068-5099, 5571-5585): the sum over the damage types that can Electrocute
# (canDoAilment: LightningCanElectrocute, SkillStatMap's base_lightning_damage_can_electrocute) of each type's hit x
# MORE "<Type>ElectrocuteBuildup", linear in each type. So the line, on the share g of the fight the boss stands on the
# build's Shocked Ground (build.shocked_ground_up: the build's own Shocked Ground sources, 0 without one), gives the main
# skill's Lightning damage that ability with its contribution x g: PoB's own flag LightningCanElectrocute + a
# LightningElectrocuteBuildup MORE of (g - 1) x 100%, both on the main skill (hits taken as spread evenly over the fight:
# the average buildup, MEDIUM). Where the main's Lightning already builds Electrocute (its own stat or another line;
# PoB's ElectrocuteLightningMax on the scored set without this model's own mods), the line adds nothing. Not read
# (named, an UNDERCOUNT): other skills' Lightning hits (only the main's).
COURSING_ENERGY = re.compile(r"^Lightning Damage from Hits against (?:Enemies|Targets) on Shocked Ground Contributes to "
                             r"Electrocution Buildup$", re.I)
COURSING_ENTRY = "model-mechr23-coursing-energy"


def top_or_hands(stats: dict, field: str) -> float:
    """(MECHR28, POE2T32028) `field` from a bridge stats read: its top-level value, else the mean of the hands'
    ("MainHand.<field>" / "OffHand.<field>", read with it): PoB writes an Attack's per-type hit averages in its hands'
    passes only, so a top-level read gives an Attack 0."""
    top = number((stats or {}).get(field))
    if top:
        return top
    hands = [number(stats.get(f"{h}.{field}")) for h in ("MainHand", "OffHand") if (stats or {}).get(f"{h}.{field}") is not None]
    return sum(hands) / len(hands) if hands else 0.0


def coursing_energy_model(texts, main_name: str | None, ground: tuple | None, already: bool,
                          lightning: float = 1.0) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for COURSING_ENERGY (above): `ground` = build.shocked_ground_up (share, how); `already`: the main's
    Lightning builds Electrocute without the line; `lightning`: the main's Lightning hit average (0: nothing to add)."""
    if not main_name or not any(COURSING_ENERGY.match(str(t).strip()) for t in texts or ()):
        return [], []
    share, how = (ground or (0.0, ""))[:2]
    g = min(max(number(share), 0.0), 1.0)
    label = "Coursing Energy: Lightning builds Electrocute on Shocked Ground*"
    if already:
        return [], [{"label": label, "value": "already", "confidence": "MEDIUM", "entry": COURSING_ENTRY,
                     "basis": f"{main_name}'s Lightning damage already builds Electrocute (PoB), so the line adds nothing"}]
    if g <= 0 or number(lightning) <= 0:
        why = ("the main skill deals no Lightning damage" if number(lightning) <= 0 else
               "the build makes no Shocked Ground under the boss (no source: 0)")
        return [], [{"label": label, "value": "0", "confidence": "MEDIUM", "entry": COURSING_ENTRY,
                     "basis": f"{why}. Without Shocked Ground: 0; with it: the main's Lightning hits build Electrocute "
                              "for the share of the fight the boss stands on it",
                     "play": "Make Shocked Ground under the boss to have your Lightning hits build Electrocute"}]
    mods = [raw_mod("LightningCanElectrocute", "FLAG", 1, main_name, tag=COURSING_ENTRY)]
    if g < 1:
        mods.append(raw_mod("LightningElectrocuteBuildup", "MORE", 100 * (g - 1), main_name, tag=COURSING_ENTRY))
    return mods, [{
        "label": label, "value": f"{g:.0%} of the fight", "confidence": "MEDIUM", "entry": COURSING_ENTRY,
        "basis": (f"the boss stands on the build's Shocked Ground {g:.0%} of the fight ({how or 'build.shocked_ground_up'}): "
                  f"{main_name}'s Lightning hit damage builds Electrocute then, so PoB's Electrocute buildup counts its "
                  f"Lightning part x{g:.2f} (PoB's LightningCanElectrocute + LightningElectrocuteBuildup; hits spread "
                  "evenly, MEDIUM). Other skills' Lightning hits: coursing_energy_others, on the boss's one bar"),
        "play": (f"Keep the boss on your Shocked Ground: your Lightning hits then build Electrocute. Without the ground: "
                 f"none from Lightning; as built: {g:.0%} of it")}]


# (MECHR24, the manager 17 Dec 09:15 row 4; MECHR23's named UNDERCOUNT) Coursing Energy on the OTHER skills' Lightning
# hits: the line is the character's ("Lightning Damage from Hits against enemies on Shocked Ground ..."), so every
# skill's Lightning hit builds Electrocute while the boss is on Shocked Ground, not the main's only. The side groups'
# buildup is conditions.buildup_others' (each useRates row's ElectrocuteBuildupAvg x its hits a second, on the boss's one
# bar); a row whose Lightning can't Electrocute gets its Lightning part from the bridge's ElectrocuteFromLightning (PoB's
# own buildup formula for that group's Lightning hit, CalcOffence 5068-5099 / 5568-5585) x g, the boss's share on the
# build's Shocked Ground (build.shocked_ground_up; 0 without a source). A row already Electrocuting with Lightning
# (ElectrocuteLightningMax > 0) gets nothing (PoB counts it). Hits a second as buildup_others (trigger rate, else
# skill_use_rate at the press choices, x hit_fraction x hitsPerUse). MEDIUM (hits spread evenly over the ground share).
def coursing_energy_others(texts, others: dict, rows: dict, main_index, ground: tuple | None,
                           choices: dict | None = None) -> dict:
    """`others` (conditions.buildup_others' dict) with the side rows' Lightning Electrocute under COURSING_ENERGY added
    to "Electrocute" (bars a second) and a "how" part; unchanged without the line, the ground or such a row."""
    if not any(COURSING_ENERGY.match(str(t).strip()) for t in texts or ()):
        return others
    from builder.search import conditions as conditions_mod
    from builder.search import models as models_mod

    g = min(max(number((ground or (0.0, ""))[0]), 0.0), 1.0)
    if g <= 0:
        return others
    out, parts = dict(others or {}), []
    for index, row in sorted((rows or {}).items(), key=lambda kv: str(kv[0])):
        if index == main_index or number(row.get("ElectrocuteLightningMax")) > 0:
            continue
        per = number(row.get("ElectrocuteFromLightning")) / 100
        if per <= 0:
            continue
        if row.get("triggered"):
            uses, why = number(row.get("speed")), "PoB's trigger rate"
        else:
            uses, why, _ = conditions_mod.skill_use_rate(row, choices)
        hits = uses * models_mod.hit_fraction(row) * max(number(row.get("hitsPerUse")) or 1.0, 1.0)
        if hits <= 0:
            continue
        out["Electrocute"] = number(out.get("Electrocute")) + hits * per * g
        parts.append(f"{row.get('name') or 'a skill'} {hits:.2f} hits/s ({why}) x {per:.2%} of the bar from its Lightning "
                     f"x {g:.0%} on Shocked Ground (Coursing Energy)")
    if parts:
        out["how"] = "; ".join(x for x in (str(out.get("how") or ""), *parts) if x)
    return out


# --- Fragmentation Rounds' "Vs Frozen" use (MECHR14, the manager 17 Dec 02:06 row 1; an UNDERCOUNT where the build
# Freezes, an OVERCOUNT where it is scored on every use) ---------------------------------------------------------------
# 1.0 text (FragmentationRoundsPlayer): "Bolts that hit a Frozen enemy Consume the Freeze and cause an explosion of ice
# shards". So a use finds the "Vs Frozen" set only while the boss is Frozen, and that use Consumes the Freeze: at most one
# such use per Freeze the build lands. f = min(1, Freezes a second / uses a second), the Freezes from the build's own
# buildup (Conditions' build.freeze_rate, models.buildup_rate; 0 without a Freeze source -> f 0). A use is then
# (1 - f) x the plain set + f x the Vs Frozen set (PoB's setRates per-use damage, TotalDPS / Speed), against the scored
# set's, as DPS MORE on the main (READING, MEDIUM-LOW: the Vs Frozen set taken as the whole use against a Frozen boss).
# Not read (named): the Consume shortening the Frozen share other readers use.
VS_FROZEN_SETS = {"Fragmentation Rounds": ("Projectile", "Vs Frozen")}
VS_FROZEN_ENTRY = "model-mechr14-vs-frozen"


def vs_frozen_model(main_name: str | None, scored: str | None, sets: list[dict], freezes: float, uses: float
                    ) -> tuple[list[dict], list[dict]]:
    """(mods, notes): a VS_FROZEN_SETS main's uses mixed by the share that finds a Freeze to Consume (see above)."""
    pair = VS_FROZEN_SETS.get(main_name or "")
    if not pair or scored not in pair:
        return [], []
    rows = {s.get("label"): s for s in sets or []}

    def per_use(label: str) -> float:
        r = rows.get(label) or {}
        speed = float(r.get("Speed") or 0.0)
        return float(r.get("TotalDPS") or 0.0) / speed if speed > 0 else 0.0

    plain, frozen, have = per_use(pair[0]), per_use(pair[1]), per_use(scored)
    u = max(float(uses or 0.0), 0.0)
    f = min(1.0, max(float(freezes or 0.0), 0.0) / u) if u > 0 else 0.0
    if have <= 0:
        return [], []
    mix = (1 - f) * plain + f * frozen
    more = mix / have
    mods = [raw_mod("DPS", "MORE", 100 * (more - 1), main_name, tag=VS_FROZEN_ENTRY)] if abs(more - 1) > 1e-9 else []
    return mods, [{
        "label": f"{main_name}: bolts on a Frozen boss*", "value": f"{f:.0%} of uses, x{more:.3f}",
        "confidence": "MEDIUM-LOW", "entry": VS_FROZEN_ENTRY,
        **({"set_never": [pair[1]]} if f <= 0 else {}),  # (MECHR15: no source, no choice: gems.never_sets; the chooser's clear value kept such sets, POE2T31230)
        "basis": (f"a bolt hitting a Frozen boss Consumes the Freeze for the '{pair[1]}' use: {freezes:.3f} Freezes a "
                  f"second from the build's own buildup over {u:.2f} uses a second = {f:.0%} of uses "
                  f"({frozen:,.1f} a use) and the rest '{pair[0]}' ({plain:,.1f}), against the scored '{scored}' "
                  f"({have:,.1f}): x{more:.3f}"),
        "play": "Freeze the boss, then fire: the first bolt into the Freeze explodes. Without a Freeze source: the plain "
                "bolts"}]


# --- An Ambush-only stat set (MECHR14, the manager 17 Dec 01:47 row 2; POE2T31216) --------------------------------------
# Blade of Night (1.0 BladeOfNightPlayer): "When Ambushing, dash to your target and Hit all enemies within a wide swathe":
# its "Ambushing" set (1,047 vs the Normal Strikes' 748 on the skeleton) is the Ambush use only. With no Ambush in the
# build (build.ambush_share, preview.stealth.ambush_model: the build's own Stealth sources; 0 without one) it is not a
# choice (set_never). With Ambushes the set stays PoB's on every use when picked (LOW: an OVERCOUNT by the non-Ambush
# uses, named).
AMBUSH_SETS = {"Blade of Night": "Ambushing"}
AMBUSH_SET_ENTRY = "model-mechr14-ambush-set"


def ambush_set_note(main_name: str | None, share: float) -> list[dict]:
    """The note for an AMBUSH_SETS main: set_never with no Ambush share (see above); a LOW row with one."""
    label = AMBUSH_SETS.get(main_name or "")
    if not label:
        return []
    s = max(float(share or 0.0), 0.0)
    if s > 0:
        return [{"label": f"{main_name}: '{label}' is the Ambush use*", "value": f"{s:.0%} of uses Ambush",
                 "confidence": "LOW", "entry": AMBUSH_SET_ENTRY,
                 "basis": (f"the set is the Ambushing use only; {s:.0%} of uses Ambush, but PoB scores the set on every "
                           "use when it is picked (an OVERCOUNT by the other uses, named)"),
                 "play": "Ambush from Stealth with it"}]
    return [{"label": f"{main_name}: '{label}' is the Ambush use*", "value": "0 (no Ambush)", "confidence": "MEDIUM",
             "entry": AMBUSH_SET_ENTRY, "set_never": [label],
             "basis": ("the set is the Ambushing use only (the skill's text) and the build has no Stealth source to "
                       "Ambush from, so it is not a choice. Without Ambushes: 0"),
             "play": "Add a Stealth source (Shroud, Duplicity ...) to Ambush with it"}]


# --- A Sand Stance skill with Eroding Sands BESIDE the main (MECHR5, the manager 16 Dec 11:17 row 2; an UNDERCOUNT
# before: break_others read 0 disks for it) -----------------------------------------------------------------------------
# 1.0 KeywordPopups 698 Ready Stance (game 27404403): "Using a Skill normally breaks you out of Ready Stance, but
# Warcries and Marks maintain Ready Stance when used"; Blood / Sand Stance "count as Ready Stance". So each Sand Stance
# entry (r10_models10.stance_entries: Sand Scour / Gladiator's Prowess uses that spend a Frenzy Charge) is spent by the
# NEXT skill used. The main's own Sand (and Blood-and-Sand) uses take theirs first (the main's stance_shares before any
# coat: the manager's "the entries left after the main's own Sand uses"; a channelled main, Cyclone, is taken to spend
# every entry, LOW); the rest go to the side skill, used next after an entry on purpose (a play strategy, said in the
# note): its Sand Stance uses a second = min(its own uses, the entries left). Disks: Sword Slash / Perforate 1 a Sand
# Stance use (VARIANT_DISKS), Blade Plunge its own 3 (PLUNGE_DISKS). One hit a disk (LOW, as the main's). Not read
# (UNDERCOUNTS, named): Cyclone / Arctic Cyclone beside the main (a time window, not uses), Blade Plunge's disks at other
# makers' Blades beside the main, Sand-Ingrained uses of the side skill.
SIDE_STANCE_DISKS = {**{n: per for n, (per, _secs) in VARIANT_DISKS.items()}, BLADE_PLUNGE: PLUNGE_DISKS}


def sand_left(sand: float, spent: float, main_name: str | None = None) -> tuple[float, str]:
    """(Sand Stance entries a second left for a skill beside the main, how): the build's entries less the main's own
    Sand Stance uses (see above)."""
    total, took = max(float(sand or 0.0), 0.0), max(float(spent or 0.0), 0.0)
    left = max(total - took, 0.0)
    return left, (f"{total:.3f} Sand Stance entries/s, {min(took, total):.3f} spent by the main skill"
                  f"{' (' + main_name + ')' if main_name and took > 0 else ''}: {left:.3f}/s left")


def side_stance_disks(name: str, uses: float, left: float, how: str = "") -> tuple[float, float, str]:
    """(disks a second, a disk's max hits, how) of a Sand Stance skill beside the main (see above)."""
    per = SIDE_STANCE_DISKS.get(name, 0.0)
    if per <= 0:
        return 0.0, 0.0, ""
    used = min(max(float(uses or 0.0), 0.0), max(float(left or 0.0), 0.0))
    secs = VARIANT_DISKS.get(name, (0.0, DISK_HIT_S))[1]
    return per * used, (disk_max_hits(secs) if name in VARIANT_DISKS else 1.0), (
        f"{name} beside the main: {per:g} disk{'s' if per != 1 else ''} a use from Sand Stance x {used:.3f}/s (its "
        f"{float(uses or 0):.2f} uses/s, the entries left: {how or f'{float(left or 0):.3f}/s'}; play: use it next "
        f"after a Sand Stance entry)")


# --- Blood Reave / Sand and Death: coats from killing Bleeding / Blinded adds (MECHR4, from GEMR5; the manager 16 Dec
# 11:09; an UNDERCOUNT before: read as 0 "no kills on the lone boss") ------------------------------------------------
# 1.0 supports (overlay game-27404403): Blood Reave (SupportBloodCoatingPlayer: "gain Blood-Soaked when they kill a
# Bleeding target but preventing them from inflicting Bleeding": cannot_cause_bleeding,
# apply_coated_in_blood_on_killing_a_bleeding_enemy) and Sand and Death (SupportSandCoatedPlayer: "Grants Sand-Ingrained
# on Killing a Blinded enemy with a Hit from supported Skills": cannot_inflict_blind,
# apply_coated_in_sand_on_killing_a_blinded_enemy). The supported skill can't make the target Bleeding / Blinded
# itself, so another source must. Read, from the build's own rates (no flat rate):
#   kills = packs.kill_stats' KILLS_STAT: the boss preset's killable adds a second (bosses.kills_per_second; a lone
#   boss: 0, said), or a mapping request's map packs at the build's own clear rate (packs.kill_rate);
#   the supported skill makes the kills (LOW: taken as the build's killer; the player plays to feed it);
#   the target is Bleeding / Blinded when the build has another source (a play strategy: Bleed / Blind the pack first):
#   another enabled skill that always does it (checked 16 Dec, the overlay's 1.0 act_*.lua constant stats at 100:
#   Bleeding: Perforate, Rake, Rapid Assault (base_chance_to_inflict_bleeding_% 100), Guillotine (global_bleed_on_hit);
#   Blind: Sand Scour, Black Powder Blitz (global_chance_to_blind_on_hit_% 100)), or a build line that Bleeds / Blinds on
#   Hit; partial-chance skills not read (an UNDERCOUNT, named); none: 0;
#   coats a second = min(kills, the supported skill's uses a second) (one coat a use at most, LOW).
# The coats feed coat_chances as gains a second beside its other sources.
COAT_KILL_SUPPORTS = {"Blood Reave": "blood", "Sand and Death": "sand"}
ALWAYS_BLEED = frozenset({"Perforate", "Rake", "Rapid Assault", "Guillotine"})
ALWAYS_BLIND = frozenset({"Sand Scour", "Black Powder Blitz"})
BLEED_LINE = re.compile(r"\b(?:chance to (?:inflict|cause) Bleeding|Bleeding on Hit|inflict Bleeding on Hit|"
                        r"Attacks? (?:always )?(?:inflict|cause) Bleeding)\b", re.I)
BLIND_LINE = re.compile(r"\b(?:chance to Blind|Blind(?:s)? (?:Enemies|targets|nearby Enemies)? ?on Hit|"
                        r"Blind Enemies)\b", re.I)


def coat_kill_gains(supported: dict[str, tuple[str, float]], others: set[str], texts: list[str], kills: float,
                    kills_how: str = "") -> tuple[float, float, list[str]]:
    """(Blood-Soaked gains a second, Sand-Ingrained gains a second, parts). `supported` {support: (the skill it
    supports, that skill's uses a second)}; `others` the build's other enabled skills (see above)."""
    blood = sand = 0.0
    parts: list[str] = []
    k = max(float(kills or 0.0), 0.0)
    texts = [str(t).strip() for t in texts or ()]
    for support, (skill, uses) in (supported or {}).items():
        kind = COAT_KILL_SUPPORTS.get(support)
        if not kind:
            continue
        pool, pat, what = ((ALWAYS_BLEED, BLEED_LINE, "Bleeding") if kind == "blood" else
                           (ALWAYS_BLIND, BLIND_LINE, "Blinded"))
        src = sorted(n for n in (others or ()) if n in pool and n != skill)
        line = next((t for t in texts if pat.search(t)), None)
        if k <= 0:
            parts.append(f"{support}: no killable adds ({kills_how or 'a lone boss'}): 0")
            continue
        if not src and line is None:
            parts.append(f"{support}: nothing else in the build makes the adds {what} (it stops {skill}'s own): 0")
            continue
        gain = min(k, max(float(uses or 0.0), 0.0))
        parts.append(f"{support} on {skill}: {gain:.3f} coats/s (min of {k:.3f} add kills/s ({kills_how}) and its "
                     f"{float(uses or 0):.2f} uses/s; {what} by {', '.join(src) or repr(line)[:60]}, LOW)")
        if kind == "blood":
            blood += gain
        else:
            sand += gain
    return blood, sand, parts


# --- "Buried Blades are Ancestrally Boosted" (MECHR7, the manager 16 Dec 13:12 row 2; an UNDERCOUNT before: no reader) --
# The Ancestral Sword / Chieftain Sword implicit (1.0 ModItemExclusive SwordImplicitAncestralBoostedBuriedBlades1, stat
# buried_blade_is_ancestrally_boosted; overlay Bases/sword.lua 386 / 514). PoB parses nothing for it (checked: vendor
# ModCache / ModParser hold no "buried blade"; MECHR6: no reader on mech-r1 or 8 open tips, re-checked 16 Dec on 13 heads).
# The effect: 1.0 KeywordPopups 172 AncestralBoost (game 27404403): "Ancestrally Boosted Strikes summon two ancestral
# spirits that Echo the Strike. Other Ancestrally Boosted Skills have 30% more damage and 25% increased area of effect"
# (the 0.x sentence "Triggered Skills cannot be Ancestrally Boosted" is gone in 1.0). The Buried Blades carry
# SkillType.SpecialAncestralBoost and no Strike type (TriggeredBladePillarPlayer: Earthrend's and Blade Plunge's;
# ...HighLimit: Rain of Steel's; WeaponmasterTriggeredBladePillarPlayer: Blades of the Blackguard), so the "other skills"
# effect: 30% more damage on the Blades' OWN hits (the eruption). "Special" may mean a different effect that no table
# states (MECHR6's RESEARCH; poe2db Buried_Blade, 16 Dec: no Boost text on the skill): LOW, the manager's approved
# placeholder, RE-CHECK at 1.0 (an in-game look on THE USER's list). Read where a Blade's eruption is scored:
# Earthrend's (preview/skills.py) and Blades of the Blackguard (preview/master_at_arms.py). NOT boosted: Blade Plunge's
# explosions: they are Blade Plunge's OWN "Explosion" stat set (BladePlungePlayer statset 2: the primed / charged /
# Blood Stance stats sit there; poe2db Blade_Plunge's Explosion tab), not the Blade's skill. Not read (UNDERCOUNTS, named):
# the 25% increased area (moves only area-shaped damage), the Empowered lines on Boosted skills (KW 1094), "Ancestrally
# Boosted Attacks deal N% increased Damage" on the Blades, and the eruptions of Blade Plunge's / Rain of Steel's Blades
# (no reader scores them at all).
# (MECHR13, RESEARCH120 B18, MEDIUM-HIGH, settles the LOW placeholder above) KW 172's "Other Ancestrally Boosted Skills
# have 30% more damage and 25% increased area of effect" is the Blades' effect: 30% more on their own hits AND 25%
# increased AREA (area x1.25, so radius x sqrt(1.25) = x1.118, not radius x1.25). Blades of the Blackguard
# (WeaponmasterTriggeredBladePillarPlayer: skill types BuriedBlade + SpecialAncestralBoost) is boosted too (MEDIUM). Blade
# Plunge's end explosions stay unboosted (its own stat set, MEDIUM). The area moves the Blackguard's Blades reaching the
# boss (master_at_arms.blackguard_dps); Earthrend's one eruption is taken to land on the boss either way.
BURIED_BOOST_LINE = re.compile(r"^Buried Blades are Ancestrally Boosted$", re.I)
BURIED_BOOST_MORE = 30.0  # (KW 172's "30% more damage" for a Boosted non-Strike; RESEARCH120 B18, MEDIUM-HIGH)
BURIED_BOOST_AREA = 25.0  # (KW 172's "25% increased area of effect": the area, not the radius)


def buried_boosted(lines) -> bool:
    """Whether the build's lines make its Buried Blades Ancestrally Boosted (rules10 on)."""
    return rules10.on() and any(BURIED_BOOST_LINE.match(str(t or "").strip()) for t in lines or ())


def buried_boost(lines) -> tuple[float, str]:
    """(the factor on a Buried Blade's own hit, how): 1.3 with the line (rules10 on), else 1."""
    if not buried_boosted(lines):
        return 1.0, ""
    return 1 + BURIED_BOOST_MORE / 100, ("Buried Blades are Ancestrally Boosted (Ancestral / Chieftain Sword): 30% more "
                                         "damage on the Blades' own hits and 25% increased area (1.0 KW 172's rule for "
                                         "a Boosted non-Strike; RESEARCH120 B18, MEDIUM-HIGH)")


def buried_boost_radius(lines) -> float:
    """The factor on a Buried Blade's eruption RADIUS: sqrt(1.25) with the line (25% increased area), else 1."""
    return math.sqrt(1 + BURIED_BOOST_AREA / 100) if buried_boosted(lines) else 1.0


# --- Burning Effigy's Molten Effusion needs an Ignited boss (MECHR15, the manager 17 Dec 02:56 item 1; an OVERCOUNT) ---
# 1.0 (act_int FlameEffigyProjectilePlayer "Molten Effusion", hidden, granted by Burning Effigy only): "Fires one
# Projectile at each nearby Ignited enemy"; Burning Effigy: "Raise a Totem that bombards Ignited enemies with Molten
# Effusion". PoB scores it at its own rate whatever the boss's Ignite: real PoB POE2T31233, a bare Burning Effigy
# skeleton with no Ignite source: Full DPS 56.5, all Molten Effusion. Its entry is held to the boss's Ignited share
# (models.ailment_up_of: the build's own Ignites after the consume cut, a round behind; 0 with none), through
# objective.entry_scales (Full DPS) and main_entry_scale (when it is the calculated skill).
EFFUSION = "Molten Effusion"
EFFUSION_ENTRY = "model-mechr15-molten-effusion-ignited"


def effusion_note(ignited: float, how: str) -> dict:
    """The note (with its full_dps scale) for Molten Effusion at the boss's Ignited share `ignited`."""
    s = min(1.0, max(float(ignited or 0.0), 0.0))
    return {"label": f"{EFFUSION}: fires only at an Ignited boss*", "value": f"x{s:.3f}", "confidence": "MEDIUM",
            "entry": EFFUSION_ENTRY, "full_dps": {EFFUSION: s},
            "basis": (f"Burning Effigy bombards only Ignited enemies (1.0 text); the boss is Ignited {s:.0%} of the fight "
                      f"({how or 'no Ignite source in the build'}): PoB's {EFFUSION} entry x{s:.3f}"),
            "play": "Ignite the boss with another skill: the Effigy fires only at an Ignited target"}


# --- (MECHR19; MECHR18's unread_stats row 111) "Dagger Skills have N% chance to double number of Projectiles fired" ------
# 1.0 stat dagger_skills_%_chance_to_fire_doubled_amount_of_projectiles: the notable Sharpened Storm (20) and the
# desecrated dagger prefix AbyssModDaggerUlamanPrefixDaggerChanceToDoubleProjectiles (15-25) (checked: unread_stats.tsv's
# every-table scan of the stat, game 27434897; ModVeiled.lua of the 1.0 overlay; poe2db not consulted, UNVERIFIED). PoB's
# parse leaves text over ("Dagger Skills have 20% chance to  number of  fired": ProjectileCount MORE 100 on a
# Multiplier, POE2T31418), and PoB drops every mod of a line with text over (PassiveTree.lua 534, Item.lua 2761), so it
# counted 0 (POE2T31417: no stat moved). Nothing on the six lane tips read it (checked: its text, "double number of
# Projectiles" and the stat id on mech-r1, gem-10, parse-3, items-17, roles-1, fixup-2's builder / engine / ledger; only
# the crossbow twin, models.merging_double_model). Read as that twin is: on average x(1 + p) the projectiles a use (lines
# summed, at most 100%), given to PoB as a ProjectileCount MORE on each Dagger Skill of the build that fires Projectiles.
# A Dagger Skill: weaponTypes Dagger only (conditions.dagger_skill; no Dagger skill type: ActiveSkillType and
# KeywordPopups checked, 27434897). The 1.0 ones typed Projectile: Ethereal Knives, Pestilent Volley, Whirling Blades,
# Cobra Lash (the overlay's act_dex.lua, scratch/mechr19/dagger_skills.py). PoB itself scores one projectile a use on one
# target (KeywordPopups 74's group rule), so the count moves what reads it: Ethereal Knives' and Whirling Blades' knives
# "can Hit the same target" (their 1.0 descriptions), and preview.knives.knife_model counts the knives that land from
# PoB's ProjectileCount, so there the extra knives are extra hits (POE2T31419: Ethereal Knives' count 15 -> 18, its DPS
# 47.47 -> 56.97, x1.20); for Pestilent Volley and Cobra Lash the group rule holds and they add no hit on one boss.
DAGGER_DOUBLE = re.compile(r"^Dagger Skills have (\d+(?:\.\d+)?)% chance to double number of Projectiles fired$", re.I)
DAGGER_DOUBLE_ENTRY = "model-mechr19-dagger-double-projectiles"


def dagger_double_model(texts: list[str], skills: list[tuple[str, set[str], dict]]) -> tuple[list[dict], list[dict]]:
    """The "Dagger Skills have N% chance to double number of Projectiles fired" lines (see above). `skills`: (name, PoB
    skill types, gem entry) of the build's active skills."""
    from builder.search.conditions import dagger_skill

    chance = min(sum(float(m.group(1)) for t in texts if (m := DAGGER_DOUBLE.match(str(t or "").strip()))) / 100, 1.0)
    if chance <= 0:
        return [], []
    label = f"{chance:.0%} chance to double Projectiles of Dagger Skills*"
    names = sorted({n for n, types, gem in skills if dagger_skill(gem) and "Projectile" in types})
    if not names:
        return [], [{"label": label, "value": "+0", "confidence": "MEDIUM", "entry": DAGGER_DOUBLE_ENTRY,
                     "basis": "no Dagger Skill that fires Projectiles in the build (1.0: Ethereal Knives, Pestilent "
                              "Volley, Whirling Blades, Cobra Lash)",
                     "play": "the line does nothing without a Dagger Skill that fires Projectiles"}]
    return [raw_mod("ProjectileCount", "MORE", 100 * chance, n, tag=DAGGER_DOUBLE_ENTRY) for n in names], [{
        "label": label, "value": f"x{1 + chance:.2f} projectiles", "confidence": "MEDIUM", "entry": DAGGER_DOUBLE_ENTRY,
        "basis": (f"{', '.join(names)}: on average x{1 + chance:.2f} the projectiles a use (lines summed, at most 100%), "
                  "given to PoB as its projectile count: Ethereal Knives' and Whirling Blades' knives can hit one target "
                  "several times, so the knives that land count it (preview knives model); for the others one "
                  "projectile of a group hits a target (KeywordPopups 74), so on one boss they add no hit; PoB didn't "
                  "read the line (0 before)"),
        "play": f"without it x1; with it x{1 + chance:.2f} the projectiles of {', '.join(names)}"}]


# --- Satiated (MECHR20; the manager 17 Dec 06:50 row 2: a LABELLED model, the build's own Blood Ground) -----------------
# KeywordPopups Satiated (game 27434897): "a Buff that stacks up to 10 times, lasts 8 seconds and grants: Gain 2% of
# Damage as Extra Physical Damage, 1% increased maximum Life" (Misc.lua SatiationBase* 2 / 1 / 10 / 8000). Its only 1.0
# source: Sanguine Rite "Gain 1 Satiated each second while standing on Blood Ground" (stat gain_stack_of_satiated_every_
# X_ms_while_on_blood_ground); Vampiric Embrace "You have Onslaught while at maximum Satiated" (checked: the 1.0 tree,
# every Data/*.lua, Stats / BuffDefinitions of 27434897; poe2db not consulted: UNVERIFIED there). Nothing read either
# (checked "Satiat" on the lane tips). PoB parses neither.
# The Blood Ground under YOU (each maker's placement from its 1.0 skill data / text):
#   - Blood Nova from a Life Flask (TriggeredBloodNovaFromLifeFlaskPlayer: AttackInPlace, "a nova ... leaves a pool of
#     Blood Ground", 1.6 m, 4 s, cooldown 4 s): centred on you, HIGH;
#   - Sevira's Devotion's Blood Nova "from the struck enemy": the pool is centred on the BOSS (1.6 m): under you only if
#     you stand inside it; headline 0 (a melee player stands at the boss's edge, outside 1.6 m of its centre on most
#     bosses: LOW), row: always under you;
#   - Blade Plunge's Blood Ground (its set's nova at the plunged blade, 2 m, 4 s; build.plunge_blood_ground's uptime):
#     (MECHR22, RESEARCH122 X9, an OVERCOUNT closed) the pools stand round the Buried Blades at the END of the fissures,
#     3-8 m from you (BladePlungeBloodGroundPlayer radius 2 m; plunging_blade_minimum_target_distance 3 m), so not under
#     you: 0 in the headline; row: at your feet (MECHR20's earlier reading);
#   - Vaal Standard's Blood Fields (at the banner), Blood Pool (where Sand Disks expire), Worldcutter (ahead of you):
#     not under you, 0 (named).
# Stacks (RESEARCH122 X9, 17 Dec: BuffDefinitions MergeMode 4, the charge model: one timer, all stacks drop 8 s after
# the last gain, MEDIUM-LOW; it confirms MECHR20's best judgment): the headline reads a gain as
# refreshing the buff (every stack lasts 8 s from the newest gain), the only reading in which "maximum Satiated" (10)
# can be reached at 1 a second, so Vampiric Embrace means something; the row: each stack expires on its own (at most 8,
# Vampiric Embrace never).
SATIATED_MAX, SATIATED_SECONDS, SATIATED_PHYS, SATIATED_LIFE = 10, 8.0, 2.0, 1.0
SATIATED_GAIN = re.compile(r"^Gain (\d+) Satiated each (?:(\d+(?:\.\d+)?) )?seconds? while standing on Blood Ground$", re.I)
SATIATED_ONSLAUGHT = re.compile(r"^You have Onslaught while at maximum Satiated$", re.I)


def satiated_gain(texts) -> float:
    """Satiated gained a second while on Blood Ground, from the build's lines (0 without one)."""
    total = 0.0
    for t in texts or ():
        m = SATIATED_GAIN.match(str(t).strip())
        if m:
            total += float(m.group(1)) / (float(m.group(2)) if m.group(2) else 1.0)
    return total


def satiated_stacks(gain: float, every: float, seconds: float) -> tuple[float, float, float]:
    """(average stacks under the refresh reading, share of the fight at maximum, average under the own-expiry row) from
    `gain` a second while on a Blood Ground made under you every `every` s lasting `seconds` (every <= seconds: always
    on). A long fight: the opening ramp is left out."""
    if gain <= 0 or every <= 0 or seconds <= 0:
        return 0.0, 0.0, 0.0
    on = min(seconds, every)
    share = on / every
    own = min(float(SATIATED_MAX), gain * SATIATED_SECONDS * share)  # (each stack 8 s: the gains of the last 8 s)
    own = min(own, gain * SATIATED_SECONDS)
    if every - on < SATIATED_SECONDS:  # (back on Blood Ground before the buff lapses: it climbs to 10 and holds)
        return float(SATIATED_MAX), 1.0, own
    ramp = SATIATED_MAX / gain  # (seconds on ground to reach 10)
    top = min(float(SATIATED_MAX), gain * on)
    climb = min(on, ramp)
    area = gain * climb * climb / 2 + top * (on - climb) + top * SATIATED_SECONDS
    at_max = (on - ramp + SATIATED_SECONDS) if on >= ramp else 0.0
    return area / every, at_max / every, own


def satiated_model(texts, sources: list[tuple[str, float, float, str]], rows: list[tuple[str, float, float, str]]
                   ) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, the share of the fight at maximum Satiated) from the build's Sanguine Rite gain and its Blood Ground
    under you: `sources` (name, made under you every s, lasting s, how) for the headline (the best one counted: the
    makers don't stack under you), `rows` the same for the unknown placements."""
    gain = satiated_gain(texts)
    if gain <= 0:
        return [], [], 0.0
    label = "Satiated (Sanguine Rite: Blood Ground under you)*"
    best = max(((satiated_stacks(gain, e, s), n, e, s, h) for n, e, s, h in sources), key=lambda x: x[0][0],
               default=None)
    row_text = "; ".join(f"if {n}'s Blood Ground were under you ({h}): {satiated_stacks(gain, e, s)[0]:.1f} stacks"
                         for n, e, s, h in rows)
    if best is None or best[0][0] <= 0:
        return [], [{"label": label, "value": 0,
                     "basis": ("no Blood Ground the build makes under you (a Life Flask's Blood Nova, Blade Plunge's "
                               "ground): 0" + (f". Rows: {row_text}" if row_text else "")),
                     "play": "Make Blood Ground at your feet (a Life Flask's Blood Nova, Blade Plunge) and stand in it",
                     "confidence": "LOW"}], 0.0
    (stacks, at_max, own), name, every, seconds, how = best
    mods = [line_mod("1% of Damage as Extra Physical Damage", SATIATED_PHYS * stacks),
            line_mod("1% increased maximum Life", SATIATED_LIFE * stacks)]
    note = {"label": label, "value": round(stacks, 2),
            "basis": (f"{gain:g} Satiated a second on Blood Ground; {name}'s ground under you every {every:.2f} s for "
                      f"{seconds:g} s ({how}): {stacks:.1f} stacks on average, at the maximum {at_max:.0%} of the fight "
                      f"(a gain read as refreshing the buff: BEST JUDGMENT, RE-CHECK at 1.0), +{SATIATED_PHYS * stacks:.1f}% "
                      f"of Damage as Extra Physical, +{SATIATED_LIFE * stacks:.1f}% maximum Life. Row: each stack "
                      f"expiring on its own: {own:.1f} stacks, never the maximum"
                      + (f". Rows: {row_text}" if row_text else "")),
            "play": (f"Stand in {name}'s Blood Ground: without it 0; with it {stacks:.1f} Satiated "
                     f"(+{SATIATED_PHYS * stacks:.0f}% of Damage as Extra Physical)"),
            "confidence": "LOW (the stacking rule and the placements are best judgment)"}
    return mods, [note], at_max


def line_mod(text: str, value: float) -> dict:
    """A bridge Line mod (models.line) for a global line at `value`."""
    from builder.search import models

    return models.line(("Gain " if "Extra" in text else "") + text, value)


BLOOD_NOVA_FLASK = re.compile(r"Blood Nova.*Life Flask|Life Flask.*Blood Nova", re.I)
BLOOD_NOVA_COOLDOWN, BLOOD_GROUND_SECONDS = 4.0, 4.0  # (TriggeredBloodNova(FromLifeFlask)Player: cooldown 4000 ms)
# (MECHR21: the Life Flask nova's OWN ground, TriggeredBloodNovaGroundFromLifeFlaskPlayer, lasts 8000 ms in 27434897;
# Sevira's Devotion's, TriggeredBloodNovaGroundPlayer, 4000 ms. MECHR20 read 4 s for the flask's: an UNDERCOUNT)
BLOOD_FLASK_GROUND_SECONDS = 8.0
SEVIRA, AWAY_MAKERS = "Sevira's Devotion", ("Vaal Standard", "Worldcutter", "Blood Pool")


def satiated_inputs(build, texts) -> tuple[list, list]:
    """(headline sources, rows) for satiated_model from the build: a Life Flask's Blood Nova at the build's own Life
    Flask drinks (cooldown 4 s); rows: Blade Plunge's Blood Ground (3-8 m away, RESEARCH122 X9), Sevira's
    Devotion's pool at the boss (every 4 s, its cooldown; a row: no hit-rate check, AUDIT104 NIT), the away makers at 4 s."""
    from builder.search import flasks

    sources, rows = [], []
    if any(BLOOD_NOVA_FLASK.search(str(t)) for t in texts or ()):
        equipped = getattr(build, "equipped", None) or {}
        life = next((equipped.get(slot) for slot, pool in flasks.FLASK_SLOTS.items() if pool == "Life"), None)
        if life is not None:
            info = build.call("flaskData", raws=[life.raw])["results"][0] or {}
            drinks, how = flasks.uses_per_second(info, flasks.Charges.of(build), life.raw or "", "Life")
            if drinks > 0:
                sources.append(("a Life Flask's Blood Nova", max(BLOOD_NOVA_COOLDOWN, 1 / drinks), BLOOD_FLASK_GROUND_SECONDS,
                                f"centred on you (AttackInPlace, HIGH); {drinks:.3f} drinks a second ({how}), its 4 s "
                                "cooldown, its pool 8 s"))
    plunge = getattr(build, "plunge_blood_ground", None)
    if plunge and number(plunge[1]) > 0:
        up = min(1.0, number(plunge[1]))
        rows.append(("Blade Plunge", BLOOD_GROUND_SECONDS / up, BLOOD_GROUND_SECONDS,
                     f"its Blood Ground up {up:.0%} (MECHR14's model) stands round the Blades 3-8 m from you "
                     "(RESEARCH122 X9): not under you (row: at your feet)"))
    bat = getattr(build, "bat_blood_ground", None)  # (MISSING8: the Bat Idol's trail, dropped at your feet)
    if bat and number(bat[1]) > 0:
        sources.append(("the Bat Idol's trail", BLOOD_GROUND_SECONDS / min(1.0, number(bat[1])), BLOOD_GROUND_SECONDS,
                        "dropped at your feet each time you walk or roll through the boss's spot"))
    names = {g.get("name") for grp in (build.groups() if hasattr(build, "groups") else []) or []
             for g in grp.get("gems") or [] if g.get("enabled", True)}
    if SEVIRA in names:
        rows.append((SEVIRA, BLOOD_NOVA_COOLDOWN, BLOOD_GROUND_SECONDS, "its pool is centred on the struck boss"))
    for name in AWAY_MAKERS:
        if name in names:
            rows.append((name, BLOOD_NOVA_COOLDOWN, BLOOD_GROUND_SECONDS, "placed away from you; a pool every 4 s"))
    return sources, rows


# --- Blood Fever (MECHR21; the manager 17 Dec ~07:20 row 2; scratch/mechr18/unread_stats.tsv 1294, an UNDERCOUNT) -------
# 1.0 notable Sanguinic Corruption (PassiveSkills vampire18_, stat blood_ground_applies_%_target_max_life_as_corrupted_
# blood_per_minute 120 = 2% a second): "Your Blood Ground applies Blood Fever on enemies, causing them to gain 2% of their
# maximum Life as Corrupted Blood per second". KeywordPopups (game 27434897): Blood Fever "a Debuff that causes the target
# to gain Corrupted Blood ... 2% of their maximum Life per second. It also prevents Damage over time from removing
# Corrupted Blood"; Corrupted Blood "Losing Life due to taking damage removes an equal amount of Corrupted Blood to double
# the amount of Life lost ... up to half their maximum Life". It is the only player source of Blood Fever (checked: every
# stat id holding blood_fever / blood_ground_applies over PassiveSkills, Mods, GrantedEffectStatSets, SoulCoreStats,
# BuffDefinitions, UtilityFlaskBuffs of 27434897, scratch/mechr21/uses.py; the other Blood Fever rows are monster skills
# and an unused Karui buff; poe2db not consulted: UNVERIFIED there). Nothing read it (checked: "Blood Fever",
# "Sanguinic", the stat id on the nine lane tips' builder / engine / ledger; PoB has no Blood Fever).
# Model: the boss gains 2% of its Life a second while it stands on the build's own Blood Ground (share `up`, the union
# of the makers below, taken independent: MEDIUM), into the boss's ONE Corrupted Blood pool (models.corrupted_blood_extra,
# beside the build's other sources); only HITS remove it while Blood Fever is on (the keyword), so the removing DPS is
# FullDPS x the main skill's hit share (passive_models.hit_share: MEDIUM, the main's split for the whole build).
# The makers under the BOSS (from the build; none: 0 with a note):
#   - Sevira's Devotion (gem BloodNovaSupport -> TriggeredBloodNovaPlayer: "triggering Blood Nova from the struck enemy",
#     cooldown 4000 ms; its ground TriggeredBloodNovaGroundPlayer 4000 ms, radius 16 = 1.6 m): in the MAIN group, at
#     the main's hits; a new pool every 4 s + half a hit interval; the boss's stay in a 1.6 m pool by conditions.ground_
#     stay. In a side group: a row (an UNDERCOUNT, named);
#   - Blade Plunge's Blood Ground (build.plunge_blood_ground's uptime, MECHR14: round the Blade at the boss);
#   - Vaal Standard's Blood Fields (gem-10's build.vaal_blood_ground (DoT, uptime), read when present).
# Rows, not counted: a Life Flask's Blood Nova (centred on YOU), Perforate's Blood-Stance Blood Nova, Blood Pool (gem-10
# publishes its uptime only in its note), Worldcutter. Blood Fever's stay after the boss leaves the ground isn't in the
# files: read as while on it (the cautious side). The other pool sources' own figures assume damage over time removes
# Corrupted Blood too (a small OVERCOUNT on them while Blood Fever is up, named in the note).
BLOOD_FEVER_LINE = re.compile(r"^Your Blood Ground applies Blood Fever on (?:enemies|targets), causing them to gain "
                              r"(\d+(?:\.\d+)?)% of their maximum Life as Corrupted Blood per second$", re.I)
BLOOD_FEVER_ENTRY = "model-mechr21-blood-fever"
SEVIRA_COOLDOWN, SEVIRA_GROUND_SECONDS, SEVIRA_GROUND_METRES = 4.0, 4.0, 1.6  # (TriggeredBloodNova(Ground)Player)


def blood_fever_pct(texts) -> float:
    """Blood Fever's % of the boss's maximum Life a second from the build's lines (0 without one)."""
    return sum(float(m.group(1)) for t in texts or () if (m := BLOOD_FEVER_LINE.match(str(t).strip())))


def sevira_ground_up(stats: dict, hits: float) -> tuple[float, str]:
    """(the share of the fight the boss stands in Sevira's Devotion's Blood Nova pool, how) at `hits` a second."""
    from builder.search import conditions as conditions_mod

    if hits <= 0:
        return 0.0, "the supported skill doesn't hit: no Blood Nova"
    period = SEVIRA_COOLDOWN + 0.5 / hits
    covered = min(1.0, SEVIRA_GROUND_SECONDS / period)
    stay, _, how = conditions_mod.ground_stay(stats, SEVIRA_GROUND_METRES, SEVIRA_GROUND_SECONDS, 1.0 / period)
    return covered * stay, (f"a pool at the boss every {period:.2f} s (cooldown 4 s + half of a {1 / hits:.2f} s hit "
                            f"interval), {SEVIRA_GROUND_SECONDS:g} s each: {covered:.0%} covered"
                            + (f", {how}" if how else ""))


def sevira_side_grounds(groups: list[dict], side_rows, main_group, stats: dict) -> tuple[list, list[str]]:
    """(MECHR21; the manager 07:18 row 3) (grounds, rows) for blood_fever_model from Sevira's Devotion in groups other
    than the main one: each at its own group's hits a second (conditions' build.side_rows: its pressed or trigger rate
    x hit chance, a round behind); a group with no hits a second: a row (it isn't used)."""
    hits_of = {r.get("index"): number(r.get("hits")) for r in side_rows or []}
    grounds, rows = [], []
    for grp in groups or []:
        if grp.get("index") == main_group or SEVIRA not in {g.get("name") for g in grp.get("gems") or []
                                                             if g.get("enabled", True)}:
            continue
        hits = hits_of.get(grp.get("index"), 0.0)
        if hits > 0:
            up, how = sevira_ground_up(stats, hits)
            grounds.append((f"{SEVIRA} (side group {grp.get('index')}, {hits:.2f} hits/s)", up, how))
        else:
            rows.append(f"{SEVIRA} in side group {grp.get('index')} (not used: no hits a second)")
    return grounds, rows


# (MECHR22, AUDIT104 A67-415, an OVERCOUNT closed) Hits that can't remove Corrupted Blood don't drain the pool: (a) hits
# of a skill carrying hits_cannot_consume_corrupted_blood ("Hit Damage from Supported Skills does not remove Corrupted
# Blood"; its only carrier in game 27434897 is SupportSevirasMalicePlayer's stats (checked: scratch/mechr21/uses.py
# cannot_consume_corrupted over PassiveSkills, Mods, GrantedEffectStatSets, SoulCoreStats, BuffDefinitions,
# UtilityFlaskBuffs; the overlay's sup_int.lua; poe2db not consulted: UNVERIFIED there), read by stat id through the
# bridge's modelSupportStats, not by the gem's name); (b) hits that inflict Corrupted Blood (KeywordPopups CorruptedBlood:
# "Hits that inflict Corrupted Blood cannot also remove Corrupted Blood with their damage"): a note's "cb_hit_dps".
CB_NO_CONSUME_STAT = "hits_cannot_consume_corrupted_blood"


def cb_blocked_hits(skills: list[dict], main_name: str | None, main_group, main_hit_dps: float,
                    skill_dps: list[dict] | None, stats: dict | None = None) -> list[tuple[str, float]]:
    """[(what, hit DPS)] of the build's hits that can't remove Corrupted Blood by CB_NO_CONSUME_STAT (the bridge's
    activeSkills rows' supportStats): the main skill's own hit DPS (PoB's TotalDPS) when it carries it; a side skill's
    PoB SkillDPS entries of its name (its Full DPS part; none: 0, it isn't in Full DPS) once a name. (FIX3, U505) Each at what the
    score leaves of it, where `stats` say."""
    from builder.search import models

    out, seen = [], set()
    left = {} if stats is None else {"main": models.blood_scale(stats, None, main=True)}
    for s in skills or []:
        if s.get("disabled") or number((s.get("supportStats") or {}).get(CB_NO_CONSUME_STAT)) <= 0:
            continue
        name = s.get("name")
        if name == main_name and s.get("group") == main_group:
            scale = left.get("main")
            out.append((f"{name} (main)", max(number(main_hit_dps), 0.0) * (1.0 if scale is None else scale)))
        elif name and name != main_name and name not in seen:
            seen.add(name)
            dps = sum(number(e.get("dps")) for e in skill_dps or [] if e.get("name") == name and not e.get("source"))
            scale = models.blood_scale(stats or {}, name)
            dps *= 1.0 if scale is None else scale
            if dps > 0:
                out.append((name, dps))
    return out


def blood_fever_model(texts, stats: dict, grounds: list[tuple[str, float, str]], rows: list[str],
                      other_inflict: float = 0.0, blocked: list[tuple[str, float]] = ()) -> tuple[float, list[dict]]:
    """(added DPS, notes) of Blood Fever (see above). `grounds`: (maker, share of the fight the boss stands in its Blood
    Ground, how); `rows`: makers named but not counted; `stats`: FullDPS, TotalDPS, CombinedDPS and the boss;
    `other_inflict`: the build's other Corrupted Blood a second into the same pool; (MECHR22, A67-415) `blocked`:
    [(what, hit DPS)] of hits that can't remove Corrupted Blood (cb_blocked_hits; the inflicting hits' cb_hit_dps)."""
    from builder.search import bosses, models
    from builder.search import conditions as conditions_mod
    from builder.search.passive_models import hit_share

    pct = blood_fever_pct(texts)
    if pct <= 0 or not rules10.on():
        return 0.0, []
    label = "Blood Fever (Sanguinic Corruption: your Blood Ground)*"
    tail = (" Not counted: " + "; ".join(rows) + ".") if rows else ""
    ups = [(n, min(max(number(u), 0.0), 1.0), h) for n, u, h in grounds or () if number(u) > 0]
    if not ups:
        return 0.0, [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": BLOOD_FEVER_ENTRY,
                      "basis": "no Blood Ground the build puts under the boss (Sevira's Devotion in the main group, "
                               "Blade Plunge's Blood Stance pools, Vaal Standard's Blood Fields): 0." + tail,
                      "play": "Put Blood Ground under the boss (Sevira's Devotion on your main attack) to feed it"}]
    up = 1.0 - math.prod(1.0 - u for _, u, _ in ups)
    boss = bosses.of(stats)
    pool = conditions_mod.boss_pool(boss.name)
    part = bosses.life_share_of_pool(boss.name)
    life, shield = pool * part, pool * (1 - part)
    inflict = pct / 100 * life * up
    all_hits = hit_dps(stats)[0]  # (MECHR22, POE2T31852: capped at PoB's own hit entries, not the Poison)
    cut = sum(max(number(d), 0.0) for _, d in blocked or ())
    hits = max(all_hits - cut, 0.0)
    cut_how = (f"; less {cut:,.0f} of hits that can't remove it ("
               + ", ".join(f"{n} {number(d):,.0f}" for n, d in blocked if number(d) > 0) + ")") if cut > 0 else ""
    if hits <= 0:
        return 0.0, [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": BLOOD_FEVER_ENTRY,
                      "cb_inflict": inflict,
                      "basis": (f"the boss gains {inflict:,.0f} Corrupted Blood a second on your Blood Ground, but under "
                                f"Blood Fever only Hits remove it and none of the build's can ({all_hits:,.0f} hit "
                                f"DPS{cut_how}): the pool never turns into Life lost: 0.{tail}"),
                      "play": "Other hits (a skill without Sevira's Malice) turn the Corrupted Blood into Life lost"}]
    # (MECHR24: Anaemia's 1.0 boost on the one pool, as every other pool reader takes it: models.anaemia_10; an UNDERCOUNT)
    boost = 1 + models.anaemia_10(texts, stats)[0] / 100
    both, how = models.corrupted_blood_extra(other_inflict + inflict, hits, life, shield, boost)
    alone = models.corrupted_blood_extra(other_inflict, hits, life, shield, boost)[0] if other_inflict > 0 else 0.0
    added = max(both - alone, 0.0)
    makers = "; ".join(f"{n}: up {u:.0%} ({h})" for n, u, h in ups)
    return added, [{
        "label": label, "value": f"+{added:,.0f} DPS", "confidence": "MEDIUM", "entry": BLOOD_FEVER_ENTRY,
        "cb_inflict": inflict,
        "basis": (f"{pct:g}% of the boss's {life:,.0f} Life a second while on your Blood Ground, up {up:.0%} ({makers}): "
                  f"{inflict:,.0f} Corrupted Blood a second; only Hits remove it under Blood Fever ({hits:,.0f} hit DPS, "
                  f"the hit part of Full DPS: PoB's own skill entries, else the main's hit share{cut_how})"
                  + (f", beside the build's other {other_inflict:,.0f} a second in one pool (their own figures still "
                     "let damage over time remove it: a small OVERCOUNT there)" if other_inflict > 0 else "")
                  + f"; {how}.{tail} Blood Fever after the boss leaves the ground: not counted (not in the files)"),
        "play": (f"Keep Blood Ground under the boss: without it x1.00; as built +{added:,.0f} DPS (your hits' Life loss "
                 "doubled while the pool lasts)")}]


# --- Coagulation's first line (MECHR21; the manager 17 Dec ~07:20 row 2; unread_stats.tsv 633, an UNDERCOUNT) ----------
# 1.0 notable Coagulation (stat bleeding_effect_+%_also_applies_to_blood_ground_physical_damage_over_time): "Increases and
# reductions to Magnitude of Bleeding also apply to Blood Ground damage over time". PoB parses no such line (the half-parse
# sweep; statmap_tree10_special "unmatched") and its Blood Ground sets are Physical damage over time, not Bleeding, so its
# Bleed AilmentMagnitude never reaches them. Nothing read it (checked: "Coagulation", "also apply to Blood Ground",
# the stat id on the nine lane tips' builder / engine / ledger). Read: the build's INC AilmentMagnitude under the Bleed
# keyword (the bridge's "ModSum:INC:AilmentMagnitude:Bleed": generic and Bleed-keyword increases and reductions, not MORE)
# multiplies a Blood Ground's DoT by (1 + it / 100), as Magnitude scales an ailment's damage (MEDIUM: whether it adds to
# the ground's own damage increases instead isn't in the text). Readers: Blade Plunge's Blood Ground (plunge_blood_ground);
# gem-10's blood_ground_dps (Blood Pool, Vaal Blood Fields) is that lane's (FOR GEM13 in MECHR21's report).
COAGULATION_LINE = re.compile(r"^Increases and reductions to Magnitude of Bleeding also apply to Blood Ground damage over "
                              r"time$", re.I)
BLEED_MAGNITUDE_INC_FIELD = "ModSum:INC:AilmentMagnitude:Bleed"


def coagulation_scale(texts, inc: float) -> tuple[float, str]:
    """(the factor on the build's Blood Ground DoT, how) from Coagulation's line and the build's `inc` % increased
    Magnitude of Bleeding (BLEED_MAGNITUDE_INC_FIELD); (1.0, "") without the line."""
    if not any(COAGULATION_LINE.match(str(t).strip()) for t in texts or ()):
        return 1.0, ""
    f = max(1.0 + number(inc) / 100.0, 0.0)
    return f, (f"Coagulation: your {number(inc):+g}% Magnitude of Bleeding applies to it (x{f:.2f}; PoB leaves it out, "
               "MEDIUM)")


# --- "N% chance to Crush on Hit" (MECHR22; scratch/mechr18/unread_stats.tsv rank 106, chance_to_crush_on_hit_%; an
# UNDERCOUNT on Physical hits) ---------------------------------------------------------------------------------------
# Carriers (game 27434897, scratch/mechr21/uses.py "crush"): the Essence suffix CrushOnHitChanceEssence1 (15-25%) and
# Anchor Drop's own set (100%, its own hits only: a row, not read here); poe2db not consulted (a full carrier list is
# UNVERIFIED; the model reads the TEXT, so any carrier counts). KeywordPopups Crushed: "lowers Physical Damage
# Reduction by 15%. This can result in Physical Damage Reduction being negative ... It lasts for 4 seconds by default".
# PoB parses no such line (ModParser holds only "crushes enemies on hit", "nearby enemies are crushed", the Mace line and
# the Rage line; POE2T31858: the line moved nothing on Viper Strike) and nothing of ours read it (checked: "chance to
# Crush", "Crush on Hit", the stat id on mech-r1 / gem-10 / parse-3 / fixup-2 / items-17 / roles-1 builder / engine /
# ledger: only conditions.OTHER_CRUSH's always-on lines and Styrn's Ferocity).
# Model: the boss is Crushed 1 - e^(-4 s x chance x hits a second) of the fight (each hit's Crush 4 s, hits random in
# time: Styrn's R30-1 reading, MEDIUM), hits = the main's landing hits (PoB's Speed x HitChance at the main's share) +
# the other pressed groups' (build.side_rows); handed to PoB as EnemyPhysicalDamageReduction BASE -15 x that share
# (PoB adds it to the boss's own: CalcOffence, the same field Styrn's model uses). With Styrn's Ferocity on a side group
# (PoB Crushes all fight, Styrn's hands back +15 x (1 - a)) the two join as independent: -15 x b x (1 - a); an always-on
# Crush (Styrn's on the main group, conditions.OTHER_CRUSH lines): nothing to add. No hits: 0, said.
CRUSH_CHANCE = re.compile(r"^(\d+(?:\.\d+)?)% chance to Crush on Hit$", re.I)
CRUSH_SECONDS = 4.0  # (KeywordPopups Crushed: "4 seconds by default")
CRUSH_ENTRY = "model-mechr22-crush-chance"


def crush_chance(texts) -> float:
    """The build's summed "N% chance to Crush on Hit" (capped at 100%), 0 without one."""
    return min(sum(float(m.group(1)) for t in texts or () if (m := CRUSH_CHANCE.match(str(t).strip()))), 100.0)


def crush_chance_model(texts, hits: float, hits_how: str, other_up: float = 0.0,
                       always: str = "") -> tuple[float, list[dict]]:
    """(EnemyPhysicalDamageReduction BASE to hand PoB (<= 0), notes) for the build's chance to Crush on Hit (above):
    `hits` landing hits a second on the boss, `other_up` the share another partial Crush (Styrn's on a side group) holds,
    `always` the reason the boss is already Crushed all fight ("" if not)."""
    from builder.search import conditions as conditions_mod
    chance = crush_chance(texts)
    if chance <= 0 or not rules10.on():
        return 0.0, []
    label = "Chance to Crush on Hit: the boss Crushed*"
    if always:
        return 0.0, [{"label": label, "value": "100% already", "confidence": "MEDIUM", "entry": CRUSH_ENTRY,
                      "basis": f"{chance:g}% chance to Crush on Hit adds nothing: {always}"}]
    h = max(number(hits), 0.0)
    up = 1.0 - math.exp(-CRUSH_SECONDS * chance / 100.0 * h) if h > 0 else 0.0
    a = min(max(number(other_up), 0.0), 1.0)
    pdr = -conditions_mod.CRUSH_PDR * up * (1.0 - a)
    return pdr, [{
        "label": label, "value": f"{up:.0%}", "confidence": "MEDIUM", "entry": CRUSH_ENTRY,
        "basis": (f"{chance:g}% of {h:.2f} hits a second ({hits_how}) Crush the boss for {CRUSH_SECONDS:g} s (KeywordPopups "
                  f"Crushed): Crushed {up:.0%} of the fight (hits random in time, MEDIUM), -{conditions_mod.CRUSH_PDR:g}% "
                  f"Physical Damage Reduction while Crushed: {pdr:+.1f}% on average"
                  + (f" (beside Styrn's Ferocity's {a:.0%}, joined as independent)" if a > 0 else "")
                  + ("" if h > 0 else ": no hits, nothing Crushed") + ". PoB parses no such line"),
        "play": (f"Hit the boss often: Crushed {up:.0%} as built (without the line: 0); Physical hits take more")}]


# --- Viper Strike's Virulent Burst only on a dash or an Ambush-Empowered attack (MECHR25 row 2; RESEARCH124 U4, HIGH; an
# OVERCOUNT in melee before) -------------------------------------------------------------------------------------------
# 1.0 (overlay 27464856 act_dex.lua ViperStrikePlayer; poe2db the same): "If the target is further away, dash to them and
# Trigger Virulent Burst in addition to the stab. Ambushing a target Empowers your next few Melee Attacks to also Trigger
# Virulent Burst the first time they Hit"; base_melee_dash_range 68 (6.8 m), melee_conditional_step_distance 10 (1 m);
# viper_strike_on_first_hit_from_stealth_empower_the_next_X_melee_attacks_to_trigger_poison_nova 3 at level 1, 5 at 20,
# 6 at 30+. The burst is its own skill (TriggeredViperStrikeNovaPlayer "Virulent Burst", InbuiltTrigger), which PoB
# scores in Full DPS on every use (MECHR15: 412 on the skeleton). Bursts a second, from the build:
#   - dashes: every use when the boss stands beyond melee (PoB's "Distance to enemy" over conditions.MELEE_DISTANCE, the
#     tool's melee play distance; within 6.8 m); a melee main at 2 m: none (stepping back before each use is a play the
#     search doesn't pick: the row, PoB's every use);
#   - Ambushes: the build's own Ambushes a second (preview.stealth's build.ambush_hit rate; none: 0) x the empowered count
#     (the gem level's), capped by Viper Strike's uses (READING, MEDIUM: the empowered attacks are the main's own uses;
#     another melee attack beside it would take some: an OVERCOUNT where one does, named).
# share = dash + (1 - dash) x min(1, ambushes x count / uses): PoB's entry goes to 0 (objective.entry_scales) and its DPS x
# share is added (an added input following the main's TotalDPS), so the main-skill score (which never read the group-mate
# entry: POE2T31893, objective = Viper Strike 9.61 + Best Poison 47.26) counts the real bursts too. HELPER_SKILLS keeps it
# from being the calculated skill.
VIPER = "Viper Strike"
VIRULENT = "Virulent Burst"
VIPER_EMPOWER_STAT = "viper_strike_on_first_hit_from_stealth_empower_the_next_X_melee_attacks_to_trigger_poison_nova"
VIPER_DASH_RANGE = 6.8  # m (base_melee_dash_range 68)
VIRULENT_ENTRY = "model-mechr25-virulent-burst"


def viper_empowered(level: int | None) -> float:
    """The empowered attack count at Viper Strike's gem `level` when PoB gives none (the 1.0 data's: 3 / 5 at 20 / 6 at
    30+; levels between read as the data's steps are not all known: 3 below 20)."""
    lv = int(level or 20)
    return 6.0 if lv >= 30 else 5.0 if lv >= 20 else 3.0


def virulent_burst_note(uses: float, ambushes: float, empowered: float, distance: float, melee: float,
                        how: str = "") -> dict:
    """The note (with its full_dps scale) for Virulent Burst: `uses` Viper Strike's uses a second, `ambushes` the build's
    Ambushes a second, `empowered` the attacks each Empowers, `distance` the boss's distance (m), `melee` the melee play
    distance (m)."""
    u = max(float(uses or 0.0), 0.0)
    d = float(distance or 0.0)
    dash = 1.0 if melee + 1e-9 < d <= VIPER_DASH_RANGE else 0.0
    amb = min(1.0, max(float(ambushes or 0.0), 0.0) * max(float(empowered or 0.0), 0.0) / u) if u > 0 else 0.0
    share = min(1.0, dash + (1.0 - dash) * amb)
    return {"label": f"{VIPER}: {VIRULENT} only on a dash or an Empowered attack*", "value": f"x{share:.3f}",
            "confidence": "MEDIUM", "entry": VIRULENT_ENTRY, "full_dps": {VIRULENT: share},
            "basis": (f"The 1.0 text: the Burst triggers when Viper Strike dashes (the boss beyond melee, within "
                      f"{VIPER_DASH_RANGE:g} m) or on the next {empowered:g} Melee Attacks after an Ambush. The boss "
                      f"{d:g} m away ({'a dash every use' if dash else 'no dash at melee'}); Ambushes "
                      f"{float(ambushes or 0.0):.3f}/s ({how or 'no Ambush source in the build'}) x {empowered:g} over "
                      f"{u:.2f} uses/s = {amb:.0%}: PoB's {VIRULENT} DPS x{share:.3f} (its own entry replaced). Row, PoB's: every "
                      f"use. Its Poisons: only through PoB's Best Poison (the strongest source), not read apart"),
            "play": (f"Ambush (Stealth) to Empower the next {empowered:g} attacks, or dash in from range: without either, "
                     f"no {VIRULENT}; as built x{share:.3f}")}


# (MECHR26, row 1; POE2T32000, an OVERCOUNT: a staff's own Spark out of Full DPS beside a pressed Spark gem read the
# search's Spark press, 0.5 more uses a second whose time was never charged) the bridge's useRates rows carry nameCopy for
# such a group (models.press_choice gives it no press); this is the same rule for readers that walk build.groups()
# instead of useRates (Assumptions' side slam Jagged Ground feeders). A group is a copy when it is out of Full DPS and
# another enabled group with an active skill of the same name is in Full DPS, or is the player's own (not item-granted)
# beside an item-granted one, or, both alike and out of Full DPS, comes first.
def name_copy_groups(groups: list[dict]) -> set[int]:
    """The indices of groups (build.groups() rows) whose same-named active skills take no name-keyed press."""
    def actives(g: dict) -> set[str]:
        return {x["name"] for x in g.get("gems") or [] if x.get("enabled", True) and not x.get("support")}

    live = [g for g in groups if g.get("enabled") is not False]
    out: set[int] = set()
    for g in live:
        if g.get("fullDPS"):
            continue
        names = actives(g)
        for other in live:
            if other is g or not (names & actives(other)):
                continue
            if (other.get("fullDPS") or (g.get("fromItem") and not other.get("fromItem"))
                    or (bool(other.get("fromItem")) == bool(g.get("fromItem")) and other["index"] < g["index"])):
                out.add(g["index"])
                break
    return out


# (MECHR26, GEMR25's 3-step Eviscerate design, step 2; an UNDERCOUNT before: a SIDE consumer's charge read 0, conditions'
# EVENT_GAIN "a consume by a skill that isn't the main one") the side skills that Consume Parried to grant a Frenzy Charge:
# Engage ("Hitting an enemy that has been Parried Consumes the Debuff to cause an explosion around them and grant you a
# Frenzy Charge"), Disengage ("Consumes the Parried Debuff on Hitting enemies to release a shockwave and grant you a Frenzy
# Charge") and the Frenzied Riposte support on a side Attack ("Consume the Parried Debuff on Hit to grant you a Frenzy
# Charge") (checked: every 1.0 skill / support description holding "Parried" in the overlay game-27464856 Skills, the
# other consumers, Fangs of Frost, Bloodied Blade, Gladiator's Prowess, grant no charge; every 1.0 Stats id (game
# 27464856) holding parr / parry with charge, frenzy or consum: consume_parry_debuff_on_hit_to_gain_X_frenzy_charges is
# the one granting a charge; the 1.0 tree's Parried lines (pob-tree-1_0 3a82c1dcabdd) grant none; poe2db not consulted:
# UNVERIFIED there). ONE consumer a Parried (each consume removes the debuff): the main skill's own consumes
# first (a consuming main eats the Parried at its hits x the plan's box x (1 - its keep chance)), then the side consumers
# in group order, each at most its own hits a second (its use rate, the search's press, x its hit chance), from the
# plan's successful Parries a second. A main that doesn't consume keeps its whole Parried window: the side hit is read
# as spent at the window's end (MEDIUM-LOW, a play the player times). Refutation's and Greentusk's Parried applications
# aren't read here (the plan gives parries for Parry only): an UNDERCOUNT kept, said.
PARRIED_CHARGE_SKILLS = ("Engage", "Disengage")
# (MECHR26 turn 2, the manager 10:38 item 1; an UNDERCOUNT before) a SIDE Bloodied Blade / Gladiator's Prowess consuming
# Parried enters Blood Stance (r10_models10.STANCE_PARRIED's note): it takes its place in the same one-consumer split
# (side_parried_consumes), its consumes a second keyed by its description in Build.consume_gains, which
# with_parried_consumes reads for the stance model (their descriptions don't read as a charge GAIN: checked with
# conditions.CHARGE_SOURCE on both 1.0 texts, Frenzy / Power / Endurance, no match)
PARRIED_SIDE_CONSUMERS = PARRIED_CHARGE_SKILLS + ("Bloodied Blade", "Gladiator's Prowess")


def with_parried_consumes(build, entering: dict[str, tuple]) -> dict[str, tuple]:
    """(MECHR26 row 3: r10_models10.STANCE_PARRIED's note) the stance model's {skill: (uses, frenzy, how)} with each
    Parried-route skill's Parried consumes a second appended 5th (its description's Build.consume_gains: the main skill's,
    from the parry plan, a round behind; 0 for one with none: a side Bloodied Blade / Gladiator's Prowess isn't read)."""
    from builder.search import r10_models10  # noqa: PLC0415

    gains = getattr(build, "consume_gains", None) or {}
    gems = getattr(getattr(build, "ctx", None), "all_gems", None) or {}
    out = dict(entering or {})
    for name in r10_models10.STANCE_PARRIED:
        if name in out:
            text = (gems.get(name) or {}).get("description") or ""
            got = gains.get(text) if text else None
            entry = tuple(out[name])  # (TRAIN186: a Heavy Stun route value (GEMR12) keeps the 4th place, else None)
            out[name] = (*entry[:3], entry[3] if len(entry) > 3 else None, number(got[0]) if got else 0.0)
    return out


def side_parried_consumes(parries: float, main_eaten: float, side: list[tuple[str, str, float]]
                          ) -> tuple[dict[str, tuple[float, str]], list[str]]:
    """({consumer description: (consumes a second, how)}, rows) for the side Parried consumers `side` ([(label, its
    description, its hits a second)], in order) from `parries` successful Parries a second, `main_eaten` of them a second
    eaten by the main skill first."""
    left = max(float(parries or 0.0) - max(float(main_eaten or 0.0), 0.0), 0.0)
    out: dict[str, tuple[float, str]] = {}
    rows: list[str] = []
    for label, text, hits in side:
        took = min(max(float(hits or 0.0), 0.0), left)
        left -= took
        rows.append(f"{label} {took:.3f}/s")
        if not text or took <= 0:
            continue
        prev = out.get(text, (0.0, ""))[0]
        out[text] = (prev + took, (f"{took:.3f} Parried a second consumed by {label} (its {float(hits or 0.0):.2f} hits/s; "
                                   f"the plan's {float(parries or 0.0):.3f} parries/s, {max(float(main_eaten or 0.0), 0.0):.3f} "
                                   "eaten by the main skill first; one consumer a Parried, MECHR26, MEDIUM-LOW)"))
    return out, rows


# --- A SIDE Parried consumer's own Explosion (REFBUILD1, the manager 19 Dec 20:39: Gladiator's Prowess's Parried consume;
# an UNDERCOUNT before) -------------------------------------------------------------------------------------------------
# models.PARRIED_SETS' consumers (Gladiator's Prowess / Bloodied Blade "Hitting a Parried target Consumes the Debuff to
# cause an explosion of gore that inflicts Bleeding"; Engage "... Consumes the Debuff to cause an explosion around them";
# the 1.0 overlay act_str.lua: each an "Explosion" stat set beside its plain one) make their Explosion on each Parried
# they consume. As the MAIN skill that set is mixed in at the Parried share (assumptions' GEM19 block); BESIDE the main,
# side_parried_consumes splits the plan's Parried among the side consumers (for their charges / Blood Stance), but the
# Explosion's damage was read nowhere (checked: git grep PARRIED_SETS / Explosion / consume on builder / engine, 19 Dec:
# the main-only GEM19 block and parried_payoff (main only)). Now each side consumer's consumes a second
# (side_parried_takes: the same one-consumer split, in the same order) x its Explosion set's damage a hit on the boss
# (PoB's TotalDPS / Speed for that set, hit chance in) is added. The Frenzy route ("Consumes a Frenzy Charge if possible
# to cause Blood explosions on Hit": Gladiator's Prowess; Bloodied Blade's explosion from a Frenzy use) isn't added here:
# SIDE_FRENZY_ENTRY's row has it (MECHR67). Its Bleeding is in PoB's set damage only if PoB scores it.
SIDE_EXPLOSION_ENTRY = "model-refbuild1-side-parried-explosions"


def side_parried_takes(parries: float, main_eaten: float, hits: list[float]) -> list[float]:
    """Each side consumer's Parried consumes a second, in order (side_parried_consumes' split: at most its own hits a
    second, from what the plan's `parries` a second leave after the main skill's `main_eaten`)."""
    left = max(float(parries or 0.0) - max(float(main_eaten or 0.0), 0.0), 0.0)
    out = []
    for h in hits:
        took = min(max(float(h or 0.0), 0.0), left)
        left -= took
        out.append(took)
    return out


def side_explosion_note(parts: list[tuple]) -> tuple[float, dict | None]:
    """(added DPS, note or None) for the side consumers' Explosions: `parts` [(label, consumes a second, the Explosion
    set's damage a hit, and what its ancestral spirits multiply its Hits by (MISSING12, U203: the row))]."""
    parts = [(*p, 1.0)[:4] for p in parts]
    total = sum(max(t, 0.0) * max(h, 0.0) for _, t, h, _ in parts)
    if total <= 0:
        return 0.0, None
    rows = "; ".join(f"{label}: {t:.3f} Parried consumed a second x {h:,.0f} an Explosion = {t * h:,.1f}"
                     + (f" (one a Parried, whatever its ancestral spirits repeat; if each spirit made its own, UNVERIFIED, x{echo:.2f})"
                        if echo > 1 else "") for label, t, h, echo in parts)
    return total, {
        "label": "Side Parried consumers' Explosions*", "value": f"{total:,.1f} DPS", "confidence": "MEDIUM-LOW",
        "entry": SIDE_EXPLOSION_ENTRY,
        "basis": (f"each Parried a side consumer takes makes its Explosion (its 1.0 text; one consumer a Parried, "
                  f"side_parried_consumes' split): {rows}. PoB's Explosion set damage a hit (hit chance in). Not "
                  "counted here: the Frenzy route's Blood explosions (their own row, SIDE_FRENZY_ENTRY)"),
        "play": "Parry the boss's telegraphed hits and hit it with the consumer while it is Parried: each makes an Explosion"}


# --- WHAT A SIDE USE ADDS WHEN IT SPENDS A FRENZY CHARGE (MECHR67 row 14c; THE USER's build; an UNDERCOUNT) --------------------
# Their 1.0 texts (game 27491293, act_str.lua): Gladiator's Prowess "Consumes a Frenzy Charge if possible to cause Blood
# explosions on Hit, send out Sand Disks on use"; Bloodied Blade "expending a Frenzy Charge to use this Skill causes the
# explosion from every target Hit"; Sand Scour "Consumes a Frenzy Charge if possible to additionally fire Sand Disks". Each has
# those as stat sets of its own beside its plain one. As the main skill they're read (FRENZY_VARIANTS; the consumer
# explosions); beside another main only the plain set was (side_explosion_note names the gap). Now a side use that spends a
# charge adds them: one Explosion a use (two swords or two Strikes might make two: the lower reading), 3 Sand Disks a use
# (sand_disk_base_number_of_disks_to_create 3) at side_disk_path's hits each. The charge-fed uses: the Frenzy Charges reaching
# the skill (conditions.charges_reaching), at most its granted uses; an Explosion a Parried consume already made on the same
# use isn't counted twice. MEDIUM-LOW. Not counted: their Bleeding and Ignite (an UNDERCOUNT, named). The spears that spend
# Frenzy Charges on their own hits (Explosive Spear, Storm Lance, Glacial Lance, Lightning Spear, Spear Throw, Whirlwind
# Lance) aren't read here: whether their side uses are read elsewhere is UNVERIFIED. POE2_SIDE_FRENZY_SETS=0: as before.
SIDE_FRENZY_ENTRY = "model-mechr67-side-frenzy-sets"
FRENZY_USE_SETS: dict[str, dict[str, float]] = {  # {skill: {the set a charge-fed use adds: how many a use}}
    "Gladiator's Prowess": {"Explosion": 1.0, "Sand Disks": 3.0}, "Bloodied Blade": {"Explosion": 1.0},
    "Sand Scour": {"Sand Disks": 3.0}}


def side_frenzy_on() -> bool:
    return os.environ.get("POE2_SIDE_FRENZY_SETS", "1") != "0"


def side_frenzy_use(name: str, scored: str | None, hits: dict[str, float], path: dict[str, int] | None = None,
                    boomed: float = 0.0) -> tuple[float, str]:
    """(the damage one charge-fed use of a side `name` adds, how): `hits` {set: PoB's damage a hit, hit chance in}; `path`
    side_disk_path's hits a disk; `boomed` the share of its uses whose Explosion a Parried consume already counts. The set
    PoB scores it on (`scored`) is in its own entry already: not added."""
    total, parts = 0.0, []
    for label, count in FRENZY_USE_SETS.get(name, {}).items():
        hit = max(float(hits.get(label) or 0.0), 0.0)
        if label == scored or hit <= 0:
            continue
        n = max((path or {}).get(label, 1), 1)
        n_uses = 1.0 - min(max(boomed, 0.0), 1.0) if label == "Explosion" else 1.0
        total += count * n * n_uses * hit
        parts.append(f"{count:g} {label}" + (f" x {n} hits" if n > 1 else "") + (f" x {n_uses:.2f}" if n_uses < 1 else "")
                     + f" x {hit:,.0f}")
    return total, " + ".join(parts)


def side_frenzy_note(parts: list[tuple[str, float, float, str]]) -> tuple[float, dict | None]:
    """(added DPS, note or None): `parts` [(label, charge-fed uses a second, damage a use, how)]."""
    total = sum(max(u, 0.0) * max(d, 0.0) for _, u, d, _ in parts)
    if total <= 0:
        return 0.0, None
    return total, {
        "label": "Side skills' Frenzy Charge uses: their explosions and Sand Disks*", "value": f"{total:,.1f} DPS",
        "confidence": "MEDIUM-LOW", "entry": SIDE_FRENZY_ENTRY,
        "basis": ("; ".join(f"{label}: {u:.3f} uses a second spend a Frenzy Charge x {d:,.0f} ({how})" for label, u, d, how in parts)
                  + ". Each skill's own text and stat sets; one Explosion a use (the lower reading); their Bleeding and Ignite "
                    "not counted. Without a Frenzy Charge: 0"),
        "play": "Use it once you hold a Frenzy Charge: that use adds its explosion and Sand Disks"}


# --- A SIDE skill scored on a stance-only set (MECHR27, the manager 17 Dec 11:31 item 1; MECHR25's row; an OVERCOUNT) --
# PoB scores a group beside the main on its chosen stat set at every use. For STANCE_ONLY_SETS' sets (Worldcutter's /
# Cyclone's Blood- / Sand-Enhanced, Blade Plunge's Blood Ground / Sand Disks, Sword Slash's Blood Wave / Sand Disk,
# Perforate's Blood Waves / Sand Disks) a use performs that set only from Blood / Sand Stance (each skill's 1.0 text,
# STANCE_VARIANTS' note); the main skill's own uses are averaged by stance (stance_variant_model / plunge_blood_ground),
# a side group's were not (only from an import or a kept side set: the search doesn't give a side group such a set).
# Now its share of uses in the set's stance = the entries a second the main leaves (stance_entries less the main's own
# uses in that stance, as sand_left) / its uses a second, at most 1 (one entry a use, as stance_shares); the rest of its
# uses perform its plain set (STANCE_BASE, else its first set that isn't stance-only). Its PoB entry gets a DPS MORE of
# share + (1 - share) x plain / scored, each per use (TotalDPS + its ailments / Speed, as stance_variant_model). Coats
# (Blood-Soaked / Sand-Ingrained) aren't read for a side use: the lower reading (a possible UNDER, named). A channel's
# window (Cyclone) is read per use here (LOW). No entry: every use plain.
SIDE_STANCE_ENTRY = "model-mechr27-side-stance-sets"


def side_stance_groups(groups: list[dict], main_index, copies=()) -> list[tuple[int, str, str, tuple[str, ...], int]]:
    """[(group index, skill, its scored set's label, the stance kinds it needs, its active skill number)] for enabled
    groups beside the main whose active skill is scored on a STANCE_ONLY_SETS set (see above)."""
    out = []
    for g in groups or ():
        if g.get("enabled") is False or g.get("index") == main_index or g.get("index") in set(copies or ()):
            continue
        active = int(g.get("mainActiveSkill") or 1)
        skills = g.get("skills") or []
        if not 0 < active <= len(skills):
            continue
        skill = skills[active - 1] or {}
        labels, at = skill.get("statSets") or [], skill.get("statSet")
        name = skill.get("name")
        gated = STANCE_ONLY_SETS.get(name or "") or {}
        if not gated or not isinstance(at, int) or not 0 < at <= len(labels):
            continue
        label = labels[at - 1]
        if label in gated:
            out.append((g["index"], name, label, gated[label], active))
    return out


def take_stance_share(left: dict[str, float], kind: str, uses: float) -> float:
    """(MECHR28 row 2; an OVERCOUNT before) The share of a side group's `uses` a second in `kind` ("blood" / "sand")
    Stance: min(1, left[kind] / uses); its stance uses a second are taken out of `left` (changed in place), so the next
    side group shares only what is left (before, each side group read the whole of what the main left: two side
    groups on stance-only sets each claimed every entry). One entry is spent by one use (as stance_shares; KeywordPopups
    ReadyStance, game 27404403: "Using a Skill normally breaks you out of Ready Stance, but Warcries and Marks maintain
    Ready Stance"; Blood / Sand Stance "count as" Ready Stance). (MECHR29 row 2) A side skill on a PLAIN set would
    also spend an entry if used inside a stance; not subtracted, on purpose: every entry read here comes from a skill
    the player presses (r10_models10.STANCE_ENTERS: Sand Scour, Bloodied Blade, Gladiator's Prowess), so the player
    orders "enter, then the stance skill" and presses the plain-set skills outside the stance (the play the tool
    assumes; game 27464856 KeywordPopups ReadyStance, same text). Whether a TRIGGERED skill firing inside the stance
    breaks it is UNVERIFIED (RESEARCH: the text says "using a Skill"); not read. The groups
    take the entries in the build's group order (a play order; LOW: the search doesn't pick it by gain). A Blood-and-Sand
    entry (BOTH_STANCES) taken by a Blood use stays counted in the Sand total too, as the main's spend is subtracted
    (the higher reading for the other kind, named)."""
    u = max(float(uses or 0.0), 0.0)
    have = max(float(left.get(kind) or 0.0), 0.0)
    share = min(1.0, have / u) if u > 0 else 0.0
    left[kind] = max(have - share * u, 0.0)
    return share


def side_stance_more(name: str, scored: str, sets: list[dict], share: float, uses: float = 0.0, how: str = "",
                     duration_mod: float = 1.0, path: tuple[dict[str, int], str] | None = None, more_disks: float = 0.0,
                     echo: float = 1.0, wave_speed: dict | None = None) -> tuple[list[dict], dict | None]:
    """(TRAIN195 U213: `wave_speed`, add_every's useRates row)
    (mods for the side skill's PoB entry, its note) for a side `name` scored on the stance-only set `scored`, `share`
    of its `uses` a second in that set's stance (see above). `sets`: its setRates read WITHOUT these mods
    (SIDE_STANCE_ENTRY; probe POE2T32019: read with them, the plain set came back scaled to ~0 and the cut fed on itself).
    The hit part (TotalDPS + its ailments) a DPS MORE; the set's own non-stacking DoT (TotalDot: a ground, which PoB's DPS
    MORE doesn't scale, CalcOffence 6175-6180) a Damage MORE on damage over time, at the ground's uptime under the boss:
    min(1, the uses in the stance a second x the set's Duration) where PoB gives one, else the per-use share (lower).
    (MECHR28, AUDIT104 A67-433) A set whose DoT STACKS (setRates' DotCanStack: PoB's TotalDot = instance x speed x
    duration x DpsMultiplier, CalcOffence 6139) is per use like a hit: its TotalDot joins the hit part's DPS MORE and gets
    no Dot MORE (both would cut it twice). No STANCE_ONLY_SETS set stacks today (checked: no data in vendor PoB src, its
    ModCache / SkillStatMap, or the 1.0 overlay sets the DotCanStack flag, grep 17 Dec; bridge.lua's owndot note says
    the same): a guard for a later PoB.
    (MECHR30, the manager 17 Dec 13:58 item 5; an UNDERCOUNT before) a side Worldcutter's sandstorm (STATIONARY_STORM)
    lands every hit over its life x `duration_mod` (the side group's useRates durationMod), as the main's
    disk_path_model; the one-hit reading stays in the note. `path` (MECHR67, side_disk_path's note): a flying disk's hits.
    `echo` (MISSING12, U203): as stance_variant_model's. ([], None) where PoB gives the sets no speed or damage."""
    from builder.search import missing10

    rows: dict[str, tuple[float, float, float, float]] = {}  # label: (hit a use, DoT, duration, ailments a use)
    speeds: dict[str, float] = {}
    raws: dict[str, dict] = {}  # (U500)
    for s in sets or ():
        label, speed = s.get("label"), float(s.get("Speed") or 0)
        if label and label not in rows and speed > 0:
            speeds[label], raws[label] = speed, s
            stacks = bool(s.get("DotCanStack"))
            ail = sum(float(s.get(f) or 0) for f in AILMENT_FIELDS if f != "TotalDot") / speed
            hit = (float(s.get("TotalDPS") or 0) + sum(float(s.get(f) or 0) for f in AILMENT_FIELDS
                                                       if f != "TotalDot" or stacks)) / speed
            rows[label] = (hit, 0.0 if stacks else float(s.get("TotalDot") or 0), float(s.get("Duration") or 0), ail)
    gated = STANCE_ONLY_SETS.get(name) or {}
    plain = STANCE_BASE.get(name)
    if plain not in rows:
        plain = next((label for label in rows if label not in gated), None)
    if scored not in rows or rows[scored][0] + rows[scored][1] <= 0:
        return [], None
    share = min(max(float(share or 0.0), 0.0), 1.0)
    s_hit, s_dot, lasts, s_ail = rows[scored]
    p_hit, p_dot, _, _ = rows.get(plain, (0.0, 0.0, 0.0, 0.0)) if plain else (0.0, 0.0, 0.0, 0.0)
    mods: list[dict] = []
    parts = []
    dot = 1.0
    if s_dot > 0:
        up = min(1.0, share * max(float(uses or 0.0), 0.0) * lasts) if lasts > 0 else share
        dot = up + (1 - up) * min(p_dot / s_dot, 1.0)
    if s_hit > 0:
        # (MECHR28 row 4; an UNDERCOUNT before) an ADDED set (STANCE_VARIANTS' adds: Worldcutter's wall, Sword Slash's
        # wave / disk, Perforate's Blood Waves / Sand Disks, Cyclone's enhanced sets) is PoB's add alone, so a stance use
        # is the kind's use set (else the plain one) PLUS the add (x its spawns a use, ADD_EVERY / ADD_COUNT; one hit a
        # disk, the main's cautious headline); a replacing set (Worldcutter's Blood-Enhanced ...) is the use itself.
        in_hit, add_note = s_hit, ""
        kind_of = lambda label: {f: float((raws.get(label) or {}).get(f) or 0) / speeds.get(label, 1.0) for f in AILMENTS_OF}  # noqa: E731
        s_by, p_by = kind_of(scored), kind_of(plain)
        in_by = dict(s_by)
        kinds = gated.get(scored) or ()
        use_set, adds = (STANCE_VARIANTS.get(name) or {}).get(kinds[0] if kinds else "", (None, ()))
        if scored in adds:
            use_set = use_set if use_set in rows else plain
            u_hit = rows[use_set][0] if use_set in rows else 0.0
            every = add_every(name, wave_speed).get(scored)
            k = ((1 / speeds[use_set]) / every if every and use_set in speeds else 1.0) * add_count(name, scored, more_disks)
            life = (STATIONARY_STORM.get(name) or {}).get(scored)
            n = stationary_hits(life, duration_mod) if life else 1
            held = max(echo, 1.0) if scored in missing10.ONCE_A_USE.get(name, ()) else 1.0
            one_hit = (s_hit - s_ail) / held + s_ail  # (its Ailments are held at your own already: missing10.spirit_mods)
            in_hit = u_hit + k * n * one_hit
            in_by = {f: x + k * n * s_by[f] for f, x in kind_of(use_set).items()}
            add_note = (f"; a stance use = {use_set or 'no use set'} ({u_hit:,.0f}) + {k:g} x {scored} ({one_hit:,.0f})"
                        + (f", one every {every:.3g} s: {waves}" if every and scored in AT_ATTACK_SPEED and (
                            waves := wave_speed_text(name, wave_speed)) else ""))
            flies = max((path or ({}, ""))[0].get(scored, 1), 1)
            if flies > 1:  # (MECHR67: the disk's further hits, without its ailments)
                in_hit += k * (flies - 1) * max(s_hit - s_ail, 0.0) / held
                add_note += f", {(path or ({}, ''))[1]}"
            if held > 1:
                add_note += (f" (once a use, whatever its ancestral spirits repeat; if each spirit sent its own, UNVERIFIED, x{held:.2f} on "
                             f"the {scored}'s hits)")
            elif echo > 1 and scored in missing10.EITHER_WAY.get(name, ()):  # (A67-661)
                add_note += (f" (its ancestral spirits' own counted; if they come once a use, UNVERIFIED, x{1 / echo:.2f} on the "
                             f"{scored}'s hits)")
            if n != 1:
                add_note += (f" x {n} hits a sandstorm (it stays where it forms, {life:g} s x"
                             f"{float(duration_mod or 1.0):.3g} Skill Effect Duration, a hit every {DISK_TICK_S:g} s; "
                             f"MEDIUM-LOW, RESEARCH125 B4, RE-CHECK; one hit a storm: "
                             f"{share * (u_hit + k * one_hit) + (1 - share) * p_hit:,.0f} a use)")
        avg = share * in_hit + (1 - share) * p_hit
        # (MECHR28 row 3) the Dot MORE below also reaches the set's ailments (PoB's ailment cfg carries ModFlag.Dot,
        # CalcOffence 5211), which the DPS MORE already weighs per use: they'd be cut twice. The DPS MORE is lifted so
        # hits + ailments come out at the per-use weight once: x m (T + A) / (T + dot x A), T the hit, A the ailments a use
        more = avg / s_hit
        ail_note = ""
        if STANCE_AILMENTS:  # (U500: the hits by the DPS MORE, each ailment by its own line; nothing is cut twice)
            avg_by = {f: share * in_by[f] + (1 - share) * p_by[f] for f in AILMENTS_OF}
            t = s_hit - s_ail
            more = max(avg - sum(avg_by.values()), 0.0) / t if t > 0 else 1.0
            own, rest = ailment_lines(name, SIDE_STANCE_ENTRY, {f: x * speeds[scored] for f, x in s_by.items()},
                                      {f: x * speeds[scored] for f, x in avg_by.items()}, more, raws[scored])
            mods += own
            if s_ail > 0:
                ail_note = f"; its ailments {s_ail:,.0f} a use to {sum(avg_by.values()):,.0f}, each by its own line"
            if rest > 0:
                ail_note += (f"; {rest:,.0f} ailment DPS of its other uses not counted: the {scored} set has none for a line to raise "
                             "(an UNDER, named)")
        elif dot < 1 and s_ail > 0:
            t = s_hit - s_ail
            if t + dot * s_ail > 0:
                more = more * s_hit / (t + dot * s_ail)
                ail_note = f"; lifted x{s_hit / (t + dot * s_ail):.3f} so its ailments aren't cut by the ground's share too"
            else:
                ail_note = "; its ailments are cut with the ground too (no hit to lift: an UNDER, named)"
        if abs(more - 1) > 1e-9:
            mods.insert(0, raw_mod("DPS", "MORE", 100 * (more - 1), name, tag=SIDE_STANCE_ENTRY))
        parts.append(f"hits x{more if STANCE_AILMENTS else avg / s_hit:.3f} ({in_hit:,.0f} a use in the stance, {p_hit:,.0f} plain){add_note}"
                     f"{ail_note}")
    if s_dot > 0:
        if abs(dot - 1) > 1e-9:
            mods.append(raw_mod("Damage", "MORE", max(-100.0, 100 * (dot - 1)), name, tag=SIDE_STANCE_ENTRY,
                                mod_flags=["Dot"]))
        parts.append(f"its DoT ({s_dot:,.0f} DPS) x{dot:.3f}: up {up:.0%} of the fight"
                     + (f" ({share * float(uses or 0):.3f} stance uses/s x {lasts:g} s)" if lasts > 0 else
                        " (no duration read: the per-use share, the lower reading)"))
    if not mods:
        return [], None
    return mods, {"label": f"{name} beside the main: its {scored} set only from its stance*",
                  "value": "; ".join(parts), "confidence": "MEDIUM-LOW", "entry": SIDE_STANCE_ENTRY,
                  "basis": (f"PoB scores {name}'s {scored} set at every use; it happens only on a use from Blood / Sand "
                            f"Stance: {share:.0%} of its uses ({how or 'no entry left for it'}), the rest its "
                            f"{plain or 'plain use (no plain set read: 0)'}; coats not read for a side use (the lower "
                            "reading)" + ("" if STANCE_AILMENTS else "; the DoT Damage MORE also reaches the set's ailments, so the "
                                          "DPS MORE is lifted to weigh them once") + ". Without a stance entry: every use plain"),
                  "play": f"Use {name} right after a Blood / Sand Stance entry to get its {scored} set"}


# --- A SIDE CHANNEL scored on its PLAIN set, from Blood / Sand Stance (MECHR48 row B(d); the manager 19 Dec 21:47;
# THE USER: Cyclone "does a ton when I'm in blood and sand stance from using a frenzy charge with gladiator's"; an
# UNDERCOUNT before) ---------------------------------------------------------------------------------------------------
# Cyclone / Arctic Cyclone used from Blood or Sand Stance fly blood waves / sand disks "for the first few seconds of
# Channelling" (CHANNEL_WINDOW's note: cyclone_empower_duration_ms 6000). The main skill's channel takes that share by
# TIME (stance_variant_model, by_time), and a side group scored ON a stance-only set takes its per-use share
# (side_stance_more); a side group scored on its PLAIN set (what PoB scores by default, the search's choice and THE
# USER's build, group 13) took none, whatever entries the build made. Now: the channel's share of the fight c = its uses
# a second / PoB's Speed (each use 1 / Speed, as the time ledger reads a press); each stance entry left by the main and the
# side groups before it enhances at most one window of the channel (CHANNEL_WINDOW s), so it uses at most c / window
# entries a second: Blood-and-Sand entries first (both_entries: both adds at once), then Blood, then Sand; those
# entries' window share of its channel time gets the added sets (ADD_EVERY: a blood wave every 0.62 s, a sand disk every
# 0.333 s; one hit each, LOW, as the main's headline), the rest is plain. A DPS MORE on its entry for the hits, a Dot MORE
# for the rest of the added ailments (as stance_variant_model, AUDIT98 A67-344's split). The play: enter the stance,
# then start (or restart) the channel. Not read: Blood-Soaked / Sand-Ingrained coats for a side channel (the lower
# reading, as side_stance_more); a channel restarted inside a window to spend the next entry sooner (none needed: an
# entry waits for the next channel start, so the cap c / window holds). POE2_SIDE_CHANNEL_STANCE=0: the old reading.
SIDE_CHANNEL_ENTRY = "model-mechr48-side-channel-stance"


def side_channel_on() -> bool:
    import os  # noqa: PLC0415

    return os.environ.get("POE2_SIDE_CHANNEL_STANCE", "1") != "0"


def side_channel_groups(groups: list[dict], main_index, copies=()) -> list[tuple[int, str, str, int]]:
    """[(group index, skill, its scored set's label, its active skill number)] for enabled groups beside the main whose
    active skill has a channel window (CHANNEL_WINDOW) and is scored on a set that ISN'T stance-only (see above)."""
    out = []
    for g in groups or ():
        if g.get("enabled") is False or g.get("index") == main_index or g.get("index") in set(copies or ()):
            continue
        active = int(g.get("mainActiveSkill") or 1)
        skills = g.get("skills") or []
        if not 0 < active <= len(skills):
            continue
        skill = skills[active - 1] or {}
        name = skill.get("name") or ""
        labels, at = skill.get("statSets") or [], skill.get("statSet")
        if name not in CHANNEL_WINDOW or not isinstance(at, int) or not 0 < at <= len(labels):
            continue
        if labels[at - 1] not in (STANCE_ONLY_SETS.get(name) or {}):
            out.append((g["index"], name, labels[at - 1], active))
    return out


# (MECHR67 row 14b, an UNDERCOUNT, up to x7 on the disks) the manager's ruling of 16 Dec 15:35 (DISK_PATH's note) made a flying
# disk's hits on its path THE HEADLINE for the main skill; a side group's disk stayed at one hit ("as the main's headline",
# written before the ruling). The same disk now lands the same hits either way: disk_path_model for the side skill (Cyclone's
# 1.2 s disk: 7 hits on a boss of 0.3 m, LOW-MEDIUM as the main's). Its hits only: the disks' ailments stay at one hit a disk
# (more hits don't make a stronger Ignite; stacks from the extra hits not read, an UNDERCOUNT, named). POE2_SIDE_DISK_PATH=0:
# as before.
def side_disk_path(name: str, lines: list[str], boss_r: float) -> tuple[dict[str, int], str]:
    """disk_path_model for a side skill's flying disks: ({set: hits a disk}, how); ({}, "") for one with none."""
    if os.environ.get("POE2_SIDE_DISK_PATH", "1") == "0" or name not in DISK_PATH:
        return {}, ""
    return disk_path_model(name, lines, boss_r)


def side_channel_stance(name: str, scored: str, sets: list[dict], left: dict[str, float], both: float, uses: float,
                        how: str = "", path: tuple[dict[str, int], str] | None = None, echo: float = 1.0,
                        wave_speed: dict | None = None) -> tuple[list[dict], dict | None, float]:
    """(mods for the side channel's PoB entry, its note, the DPS they add over the fight) for side `name` scored on its
    plain set `scored` (see above). `sets`: its setRates read without these mods; `left`: {"blood", "sand"} entries a
    second left for it (each Blood-and-Sand entry counted in both), changed in place by what it takes; `both`: the
    Blood-and-Sand entries a second among them; `uses`: its uses a second; `path` (MECHR67): side_disk_path, each
    disk's hits on the boss (none: one); `echo` (A67-661), `wave_speed` (U213): as
    stance_variant_model's. ([], None, 0.0) when nothing changes."""
    from builder.search import missing10

    once = missing10.ONCE_A_USE.get(name, frozenset())
    path_hits, path_how = path or ({}, "")
    window = CHANNEL_WINDOW.get(name, 0.0)
    rows: dict[str, tuple[float, float, float]] = {}  # label: (hit a use, ailments a use, Speed)
    raws: dict[str, dict] = {}  # (U500)
    for s in sets or ():
        label, speed = s.get("label"), float(s.get("Speed") or 0)
        if label and label not in rows and speed > 0:
            ail = sum(float(s.get(f) or 0) for f in AILMENT_FIELDS)
            rows[label], raws[label] = (float(s.get("TotalDPS") or 0) / speed, ail / speed, speed), s
    if window <= 0 or scored not in rows:
        return [], None, 0.0
    hit_u, ail_u, speed = rows[scored]
    c = min(1.0, max(float(uses or 0.0), 0.0) / speed)
    blood_l, sand_l = max(float(left.get("blood") or 0.0), 0.0), max(float(left.get("sand") or 0.0), 0.0)
    if c <= 0 or blood_l + sand_l <= 0 or hit_u <= 0:
        return [], None, 0.0
    cap = c / window  # (entries a second it can use: one a window of its channel time)
    bo = min(max(float(both or 0.0), 0.0), blood_l, sand_l)
    t_both = min(bo, cap)
    t_blood = min(blood_l - bo, cap - t_both)
    t_sand = min(sand_l - bo, cap - t_both - t_blood)
    left["blood"] = max(blood_l - t_both - t_blood, 0.0)
    left["sand"] = max(sand_l - t_both - t_sand, 0.0)
    every = add_every(name, wave_speed)
    adds, adds_by = {}, {}  # kind: (hit, ailments) added a second of channel time; (U500) the ailments by their kind
    for kind, sets_k in (("blood", ("Blood-Enhanced",)), ("sand", ("Sand-Enhanced",)),
                         ("both", ("Blood-Enhanced", "Sand-Enhanced"))):
        adds[kind] = (sum(rows[a][0] / (max(echo, 1.0) if a in once else 1.0) * max(path_hits.get(a, 1), 1) / every[a]
                          for a in sets_k if a in rows and every.get(a)),
                      sum(rows[a][1] / every[a] for a in sets_k if a in rows and every.get(a)))
        adds_by[kind] = {f: sum(float(raws[a].get(f) or 0) / rows[a][2] / every[a] for a in sets_k if a in rows and every.get(a))
                         for f in AILMENT_FIELDS}
    shares = {"both": t_both * window / c, "blood": t_blood * window / c, "sand": t_sand * window / c}
    plain_hit, plain_ail = hit_u * speed, ail_u * speed  # (a second of channel time, PoB's own)
    avg_hit = plain_hit + sum(w * adds[k][0] for k, w in shares.items())
    avg_ail = plain_ail + sum(w * adds[k][1] for k, w in shares.items())
    if avg_hit + avg_ail <= plain_hit + plain_ail + 1e-9:
        return [], None, 0.0
    fac = avg_hit / plain_hit
    mods = [raw_mod("DPS", "MORE", 100 * (fac - 1), name, tag=SIDE_CHANNEL_ENTRY)]
    ail_note = ""
    if STANCE_AILMENTS:  # (U500: each ailment by its own line)
        was = {f: float(raws[scored].get(f) or 0) for f in AILMENT_FIELDS}
        own, rest = ailment_lines(name, SIDE_CHANNEL_ENTRY, was,
                                  {f: x + sum(w * adds_by[k][f] for k, w in shares.items()) for f, x in was.items()}, fac, raws[scored])
        mods += own
        if rest > 0:
            ail_note = (f"; {rest:,.0f} ailment DPS of the added sets' (of channel time) not counted: the plain set has none of that "
                        "kind for a line to raise (an UNDER, named)")
            avg_ail -= rest
    elif plain_ail > 0 and abs(avg_ail / plain_ail / fac - 1) > 1e-9:
        mods.append(raw_mod("Damage", "MORE", max(-100.0, 100 * (avg_ail / plain_ail / fac - 1)), name,
                            tag=SIDE_CHANNEL_ENTRY, mod_flags=["Dot"]))
    elif plain_ail <= 0 < avg_ail - plain_ail:
        ail_note = (f"; the added sets' ailments ({avg_ail - plain_ail:,.0f} DPS of channel time) not counted: the "
                    f"plain set has none for a MORE to scale (an UNDER, named)")
        avg_ail = plain_ail
    added = c * (avg_hit + avg_ail - plain_hit - plain_ail)
    spirits = ""
    if echo > 1 and once:
        each = (avg_hit + (echo - 1) * sum(w * adds[k][0] for k, w in shares.items()) + avg_ail) / (plain_hit + plain_ail)
        spirits = (f". The ancestral spirits send out none of these again (an Echo is part of your use); row: if each sent its own, "
                   f"UNVERIFIED, x{each:.3f}")
    parts = [f"{w:.0%} {k} (+{adds[k][0]:,.0f} hit / +{adds[k][1]:,.0f} ailment DPS a channel second)"
             for k, w in shares.items() if w > 0]
    return mods, {
        "label": f"{name} beside the main: its blood waves / sand disks from Blood / Sand Stance*",
        "value": f"x{(avg_hit + avg_ail) / (plain_hit + plain_ail):.3f} of its channel ({added:,.0f} DPS over the fight)",
        "confidence": "MEDIUM-LOW", "entry": SIDE_CHANNEL_ENTRY, "shares": shares,
        "basis": (f"its channel {c:.0%} of the fight ({float(uses):.2f} uses/s at PoB's {speed:.2f}/s); "
                  f"{t_both + t_blood + t_sand:.3f} stance entries/s used (at most one each {window:g} s window of "
                  f"channel, {cap:.3f}/s; {how or 'no entry source'}): " + "; ".join(parts)
                  + f" of its channel time, the rest its {scored} set ({plain_hit:,.0f} hit + {plain_ail:,.0f} "
                  f"ailment DPS); a blood wave every {every.get('Blood-Enhanced', 0):.3g} s"
                  + (f" ({waves})" if (waves := wave_speed_text(name, wave_speed)) else "") + f", a sand disk every "
                  f"{every.get('Sand-Enhanced', 0):g} s, one hit each (LOW, as the main's)"
                  + (f" but the disks: {path_how}, their ailments at one hit a disk" if path_how else "")
                  + "; coats not read for a side "
                  f"channel (the lower reading){ail_note}{spirits}. Without a stance entry: x1.000"),
        "play": (f"Enter Blood / Sand Stance (Gladiator's Prowess with a Frenzy Charge enters both), then start "
                 f"{name}: its first {window:g} s fly blood waves / sand disks; restart it after the next entry")}, added


# --- "Ignites you inflict spread to other Enemies that stay within N metres for T seconds" on MAPPING (MECHR35; THE
# USER's mapping rule: spreading Ignite through packs; an UNDERCOUNT on a mapping request) ---------------------------
# Carriers (by meaning, checked 18 Dec: git grep of every lane tip's builder / engine for "inflict spread" and "ignite ...
# spread", the ledger entry no-effect-spread-to-other-enemies' sources): the Master at Arms' From the Ashes (1.0 tree
# node 29066 / the virtual MAA's FAN_LINES), Cracklecreep / The Searing Touch / Veilpiercer (the entry's sources), and
# the 1.0 Brazier / Arsonist's Trap gems (preview/traps.py: that trap's own Ignites only, so read only on that main).
# Against a boss the ledger's no-effect entry stands (a lone boss has no other enemy, RESEARCH10 #18ab): this is the
# mapping value only, which nothing read before (no reader on any tip). The clear score (objective.clear_estimate) credits
# the main's damage per target x the targets one use reaches; an Ignite spreads past those to the pack members within
# the radius of an Ignited one. With the clear score's own pack (objective.PACK_SIZE monsters in a circle of PACK_RADIUS,
# spread evenly as its area term reads them), a monster the use didn't reach stands within r of a given Ignited one with
# chance p = (r / PACK_RADIUS)^2, so 1 - (1 - p)^targets of the (PACK_SIZE - targets) others catch it. Their Ignite is the
# main's own (the spread copy, PoB's IgniteDPS as the clear score already credits it a target), so the clear-equivalent
# damage a target is IgniteDPS x caught / targets, given as added DPS on a mapping request only (packs.is_mapping_build;
# the boss value stays 0). Readings (MEDIUM-LOW, said in the row): one hop (a spread Ignite spreading again is UNVERIFIED:
# the lower reading); an engaged pack stays within r for the T seconds (monsters walking at you bunch up); the spread
# copy's own remaining duration taken as the source's (its full DPS while it lasts). Several lines: the largest radius
# (taken as not adding: UNVERIFIED). Given as added DPS, it also shows in a mapping request's per-monster DPS row (said).
# (MECHR42) ONE READER: PARSE17's models.ignite_spread_model (parse-3 27545d33c, 17 Dec, on main; Assumptions.models)
# reads the same lines on every mapping request (its regex IGNITE_SPREAD also takes "inflicted with this Weapon"), so
# both credited the pack: an OVERCOUNT (MECHR35's 'no reader on any tip' missed it: a grep for "inflict spread" does not
# match its "(you inflict|inflicted with this Weapon) spread"). A line PARSE17 reads is left to it here (a 0 row naming
# it); this model reads only a line it doesn't. (AUDIT106 A67-447) A reached target is Ignited with the main's chance a
# use (PoB's IgniteChancePerHit x HitChance), so the Ignited sources are targets x chance, not every target. (SEARCHB33)
# The credit goes on the note under objective.CLEAR_ADDED_NOTE (the clear score alone; no boss / per-monster DPS).
IGNITE_SPREAD = re.compile(r"^Ignites you inflict spread to other (?:Enemies|Targets) that stay within ([\d.]+) metres? "
                           r"for ([\d.]+) seconds?$", re.I)
IGNITE_SPREAD_ENTRY = "model-mechr35-ignite-spread-mapping"


def ignite_spread_caught(radius_m: float, targets: float, pack: float, pack_radius_units: float,
                         chance: float = 1.0) -> float:
    """Pack members a use didn't reach that catch a spread Ignite (one hop): (pack - targets) x (1 - (1 - p)^(targets x
    chance)), p = (radius / pack radius)^2 (PoB units: 10 a metre), at most 1; `chance` the share of reached targets
    Ignited (0-1; MECHR42, A67-447)."""
    others = max(pack - targets, 0.0)
    sources = targets * min(max(chance, 0.0), 1.0)
    if others <= 0 or sources <= 0 or radius_m <= 0 or pack_radius_units <= 0:
        return 0.0
    p = min((radius_m * 10.0 / pack_radius_units) ** 2, 1.0)
    return others * (1.0 - (1.0 - p) ** sources)


def ignite_spread_model(build, main, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, added DPS) of the build's Ignite-spread lines on a mapping request (see above); nothing elsewhere."""
    from builder.search import objective, packs

    if main is None or not rules10.on():
        return [], [], 0.0
    try:
        lines = build.call("sourceLines")["lines"] or []
    except Exception:  # noqa: BLE001 (a stand-in build without the read: none)
        return [], [], 0.0
    from builder.search.models import IGNITE_SPREAD as PARSE17_SPREAD

    radius, seconds, left = 0.0, 0.0, 0
    for entry in lines:
        source = str(entry.get("source") or "")
        if source.startswith("gem:") and source[4:] != getattr(main, "name", None):
            continue  # (a trap gem's own line: its Ignites only, read on that main)
        if m := IGNITE_SPREAD.match(str(entry.get("text") or "").replace("[", "").replace("]", "").strip()):
            if PARSE17_SPREAD.match(str(entry.get("text") or "").strip()):
                left += 1  # (MECHR42: PARSE17's reader takes it; one reader)
                continue
            if float(m.group(1)) > radius:
                radius, seconds = float(m.group(1)), float(m.group(2))
    label = "Ignite spreads through the pack (mapping)*"
    if radius <= 0:
        if not left:
            return [], [], 0.0
        return [], [{"label": label, "value": 0, "confidence": "HIGH", "entry": IGNITE_SPREAD_ENTRY,
                     "basis": ("read by PARSE17's 'Ignites spreading to the pack (mapping)' row (models.ignite_spread_model; missing6.on_packs)"
                               ": one reader, 0 here (MECHR42)")}], 0.0
    if not packs.is_mapping_build(build):
        return [], [{"label": label, "value": 0, "confidence": "HIGH", "entry": IGNITE_SPREAD_ENTRY,
                     "basis": ("'Ignites you inflict spread to other Enemies': a boss fight has no other enemy beside "
                               "the boss (ledger no-effect-spread-to-other-enemies); it pays on a mapping request")}], 0.0
    if objective.per_second(stats, "Minion.") > objective.per_second(stats):
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": IGNITE_SPREAD_ENTRY,
                     "basis": "the main is a minion skill: its Ignites are the minions', not yours (0)"}], 0.0
    ignite = number(stats.get("TotalIgniteDPS")) or number(stats.get("IgniteDPS"))
    targets = objective.clear_estimate({**stats, **packs.own_chains(build)}, 1.0)["targets"]
    chance = (min(max(number(stats.get("IgniteChancePerHit")), 0.0), 100.0) / 100.0
              * (min(max(number(stats.get("HitChance")), 0.0), 100.0) / 100.0 if "HitChance" in stats else 1.0))
    caught = ignite_spread_caught(radius, targets, objective.PACK_SIZE, objective.PACK_RADIUS, chance)
    if ignite <= 0 or caught <= 0:
        why = ("the main skill Ignites nothing (Ignite DPS 0)" if ignite <= 0 else
               "no Ignite chance read for the main (PoB's IgniteChancePerHit 0)" if chance <= 0 else
               "one use already reaches the whole pack: no one left to spread to")
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": IGNITE_SPREAD_ENTRY,
                     "basis": why + ": 0"}], 0.0
    added = ignite * caught / targets
    sources = targets * min(chance, 1.0)
    return [], [{"label": label, "value": f"+{added:,.3g} DPS a target (clear)", "confidence": "MEDIUM-LOW",
                 "entry": IGNITE_SPREAD_ENTRY, objective.CLEAR_ADDED_NOTE: added,
                 "basis": (f"Ignites spread to other enemies within {radius:g} m for {seconds:g} s: one use reaches "
                           f"{targets:.2f} of a pack of {objective.PACK_SIZE}, {chance:.0%} of them Ignited (the main's "
                           f"Ignite chance a hit x its hit chance: {sources:.2f} Ignited); each other member stands within "
                           f"{radius:g} m of an Ignited one with chance 1 - (1 - ({radius:g} m / "
                           f"{objective.PACK_RADIUS / 10:g} m)^2)^{sources:.2f}, so {caught:.2f} more catch the main's "
                           f"Ignite ({ignite:,.3g} DPS): {ignite:,.3g} x {caught:.2f} / {targets:.2f} = {added:,.3g} DPS a "
                           "target in the clear score only (not the boss / per-monster DPS). One hop (a spread Ignite "
                           "spreading again: UNVERIFIED, the lower reading); the pack taken to stay bunched for the "
                           "seconds asked; mapping only (no boss value)"),
                 "play": "Ignite one monster in a pack and keep the pack bunched: the Ignite jumps to its neighbours"}], 0.0


# --- Rathpith Globe's 1.0 Minion outcome: "per 100 of your maximum Life" minion lines (MECHR39; ITEMS28's UNDER) -------
# The Vaal Cultivation outcome UniqueMutatedVaalMinionDamageAndCritPerLife1 (1.0 game 27491293 Mods; stats
# minion_damage_+%_per_100_max_life 7, minion_critical_strike_chance_+%_per_100_max_life 2; beside "Lose 4% of maximum Life
# per second", which PoB reads): "Minions deal 7% increased Damage per 100 of your maximum Life", "Minions have 2% increased
# Critical Hit Chance per 100 of your maximum Life". PoB 1.0 reads neither (ITEMS28's screen, real PoB POE2T33052: supported
# false, nothing moved), and PoB's "per N maximum life" tag would read the MINION's Life on a minion modifier. So each line
# becomes the plain PoB minion line at N x floor(your maximum Life / 100) (the game's "per 100" counts whole hundreds),
# your Life from PoB's stats at this resolve (a round behind for a what-if, as the other readers). The four per-100-Life
# stats of this and the Decay outcome are used by these two mods only (checked: every 1.0 table row whose stat columns
# hold stat indexes 29474-29477, game 27491293; poe2db not fetched: UNVERIFIED second source). The Decay outcome's "3%
# increased Decay inflicted per 100 maximum Life" goes to gem-10's preview.soul.decay_inflicted (the one reader of
# "increased Decay inflicted"): FOR gem-10.
PER_LIFE_MINION = re.compile(r"^Minions (?:deal|have) (\d+(?:\.\d+)?)% (increased|reduced) (Damage|Critical Hit Chance) "
                             r"per (\d+) of your maximum Life$", re.I)
PER_LIFE_PLAIN = {"damage": "Minions deal 1% increased Damage", "critical hit chance": "Minions have 1% increased Critical "
                  "Hit Chance"}


def per_life_minion_mods(texts, life: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the "Minions ... per N of your maximum Life" lines (the note above) at `life`."""
    from builder.search.models import line

    mods, parts = [], []
    life = max(number(life), 0.0)
    for text in texts or ():
        m = PER_LIFE_MINION.match(str(text).strip())
        if not m:
            continue
        each = float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
        steps = math.floor(life / max(float(m.group(4)), 1.0))
        value = each * steps
        if value:
            mods.append(line(PER_LIFE_PLAIN[m.group(3).lower()], value))
        parts.append(f"{m.group(3)} {value:+g}% ({each:+g}% x {steps} hundreds of your {life:,.0f} maximum Life)")
    if not parts:
        return [], []
    return mods, [{"label": "Minions: per 100 of your maximum Life (Rathpith Globe's 1.0 outcome)*",
                   "value": "; ".join(parts), "confidence": "HIGH",
                   "basis": ("PoB 1.0 doesn't read these lines (and its per-Life tag would read the minion's Life): each "
                             "is your Minions' plain line at the step count of YOUR maximum Life (whole hundreds). 1.0 "
                             "data 27491293 (UniqueMutatedVaalMinionDamageAndCritPerLife1)"),
                   "play": "More maximum Life raises your Minions' damage and crit chance with this outcome"}]


# --- Rathpith Globe: "Minions deal 5% of your Life as additional Cold Damage with Attacks" (MECHR41; RESEARCH128 F4b) --
# UniqueMinionAddedColdDamageMaximumLife1 (1.0 game 27491293 Mods: stat minion_attack_added_cold_damage_as_%_parent_
# maximum_life, 5 to 5, no range). PoB MIS-parses it (vendor ModCache 8662): MinionModifier Life BASE 5 with the Attack
# keyword, " your  as additional Cold Damage" left over, so the minions get no Cold Damage (an UNDERCOUNT). Read: the
# minions' Attacks gain added Cold Damage of N% of YOUR maximum Life (min = max; "parent" = the minion's owner), PoB's
# minion ColdMin / ColdMax BASE on the Attack keyword (as its "Minions deal N to M additional Attack ... Damage" lines);
# your Life from PoB's stats at this resolve (a round behind for a what-if, as per_life_minion_mods). PoB's stray +5 Life
# is taken back by the same mod with -5. Carriers of the stat: this mod only among Mods / PassiveSkills / SoulCoreStats /
# UtilityFlaskBuffs / BuffTemplates / BuffDefinitions and the stat sets (checked: scratch/mechr41/carriers.py and
# research128/statskill.py, game 27491293; poe2db not fetched: UNVERIFIED second source); the reader goes by the text, so
# any other carrier is read too.
MINION_LIFE_COLD = re.compile(r"^Minions deal (\d+(?:\.\d+)?)% of your (?:maximum )?Life as additional Cold Damage with "
                              r"Attacks$", re.I)
MINION_LIFE_COLD_ENTRY = "model-mechr41-minion-life-cold"


def minion_life_cold_mods(texts, life: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for "Minions deal N% of your Life as additional Cold Damage with Attacks" at your `life` (above)."""
    pct = sum(float(m.group(1)) for t in texts or () if (m := MINION_LIFE_COLD.match(str(t or "").strip())))
    if pct <= 0:
        return [], []
    life = max(number(life), 0.0)
    added = pct / 100 * life
    count = sum(1 for t in texts or () if MINION_LIFE_COLD.match(str(t or "").strip()))
    mods = [raw_mod("Life", "BASE", -float(m.group(1)), tag=MINION_LIFE_COLD_ENTRY, minion=True, keywords=["Attack"])
            for t in texts or () if (m := MINION_LIFE_COLD.match(str(t or "").strip()))]
    if added > 0:
        mods += [raw_mod(stat, "BASE", added, tag=MINION_LIFE_COLD_ENTRY, minion=True, keywords=["Attack"])
                 for stat in ("ColdMin", "ColdMax")]
    return mods, [{"label": f"Minions: {pct:g}% of your Life as additional Cold Damage with Attacks*",
                   "value": f"+{added:,.0f} Cold a minion Attack", "confidence": "HIGH", "entry": MINION_LIFE_COLD_ENTRY,
                   "basis": (f"{pct:g}% of your {life:,.0f} maximum Life added as Cold Damage to your Minions' Attacks "
                             f"(1.0 stat minion_attack_added_cold_damage_as_%_parent_maximum_life). PoB reads the line as "
                             f"+{pct:g} minion Life on Attacks ({count} line{'s' if count != 1 else ''}): taken back"),
                   "play": "More maximum Life adds Cold Damage to every Minion Attack with this line"}]
