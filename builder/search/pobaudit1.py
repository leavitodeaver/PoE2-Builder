"""POBA1's fixes to PoB readings of gem stats (the PoB audit, 9 Dec 2026; scratch/manager/pobaudit/POBA1_results.tsv).

Each function models a gem stat PoB maps but reads wrongly or never, from the build's own numbers (CLAUDE.md: no flat
rates where the build decides the rate).

Arakaali's Lust (SupportArakaalisLustPlayer, a lineage support): "Supported Skills deal 8% more Damage with Hits for each
Poison on the Enemy, up to 40%" (gem_stat_descriptions; constantStats support_debilitate_hit_damage_+%_final_per_poison_stack
8, support_debilitate_hit_damage_max_poison_stacks 40). PoB maps it (sup_dex.lua) to Damage MORE ModFlag.Hit per the
ENEMY's Multiplier:PoisonStacks, limitVar 40, limitTotal; but nothing in PoB sets the enemy's PoisonStacks except the
config box multiplierPoisonOnEnemy ("# of Poisons on enemy (if not average)", ConfigOptions 1731), which the tool never
sets, so the support adds nothing (an UNDERCOUNT up to 40% more hit damage: probe POE2T18000, Poisonburst Arrow with the
support: TotalDPS 45.907 with and without it; with the box at 3: 57.18 = +24%). Setting the box is no fix: PoB then also
takes the box as the Poison count of its own Poison DPS (CalcOffence 5256-5270: PoisonDPS 51.4 -> 87.2 at 3), so the
support's more is applied here as its own mod.

The count: the main skill's Poisons on the boss, PoB's PoisonStackPotential x PoisonStacksMax (Poisons applied and still
running, CalcOffence 5254-5277: hit chance x Poison chance x DPS multiplier x Poison duration x hit rate), at most the
build's Poison limit (PoisonStacksMax): only that many of your Poisons act at once (RESEARCH68 R68-7, models.poison_fill),
and whether the weaker ones still count as "on the Enemy" is UNVERIFIED, so the lower reading leads and the uncapped one is
a row. Other skills' Poisons on the boss are not read (an undercount where they add any).

1.0 (1.0.0 line 1753): "Fixed a bug where Arakaali's Lust's ... was capped at 40 poisons instead of 40% more damage":
under 1.0 (rules10.on()) the total is at most 40% (PoB's own limitTotal reading); under 0.5 the cap was 40 Poisons
(8% each, so up to 320%).
"""

from __future__ import annotations

from builder import rules10
from builder.search.objective import number

ARAKAALI = "Arakaali's Lust"
ARAKAALI_PER = "support_debilitate_hit_damage_+%_final_per_poison_stack"
ARAKAALI_MAX = "support_debilitate_hit_damage_max_poison_stacks"
ARAKAALI_ENTRY = "model-poba1-arakaali-lust-poison-count"


def arakaali_more(per: float, cap: float, poisons: float, ten: bool) -> float:
    """The support's more damage (%) for `poisons` Poisons on the boss: per x poisons, at most `cap` % under 1.0, at
    most `cap` Poisons under 0.5 (1.0.0 line 1753)."""
    per, cap, poisons = max(number(per), 0.0), max(number(cap), 0.0), max(number(poisons), 0.0)
    return min(per * poisons, cap) if ten else per * min(poisons, cap)


def arakaali_lust_model(main, support: dict, stats: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Arakaali's Lust on the main skill: `support` = the main skill's supportStats (the two stats above,
    present only when the support is in its group); `stats` = PoB's PoisonStackPotential and PoisonStacksMax."""
    from builder.search import models  # (late: models imports much of the search)
    per, cap = number(support.get(ARAKAALI_PER)), number(support.get(ARAKAALI_MAX))
    if main is None or per <= 0 or ARAKAALI_ENTRY in forbidden:
        return [], []
    limit = max(number(stats.get("PoisonStacksMax")), 0.0)
    applied = max(number(stats.get("PoisonStackPotential")), 0.0) * limit
    held = min(applied, limit)
    ten = rules10.on()
    more = arakaali_more(per, cap, held, ten)
    row = arakaali_more(per, cap, applied, ten)
    label = f"{ARAKAALI} on {main.name}: more Hit damage per Poison on the boss*"
    cap_how = (f"at most {cap:g}% (1.0.0 line 1753)" if ten else f"at most {cap:g} Poisons (0.5; fixed in 1.0.0 line 1753)")
    basis = (f"{per:g}% more Damage with Hits per Poison on the boss, {cap_how}; the main skill's Poisons on the boss: "
             f"{applied:.2f} applied and running (PoB's PoisonStackPotential x PoisonStacksMax), at most your Poison limit "
             f"{limit:g} = {held:.2f}: {more:.1f}% more. Row: every running Poison counted (UNVERIFIED whether Poisons past "
             f"the limit count as on the boss): {row:.1f}%. Other skills' Poisons not read. PoB gives the support nothing: "
             "it reads the boss's Poisons only from a config box (probe POE2T18000)")
    note = {"label": label, "value": f"x{1 + more / 100:.3f}", "confidence": "MEDIUM-LOW", "entry": ARAKAALI_ENTRY,
            "basis": basis,
            "play": (f"Keep Poisons on the boss for {ARAKAALI}: {more:.1f}% more hit damage at your {held:.2f} Poisons "
                     f"(without Poisons on the boss: nothing).")}
    if more <= 1e-9:
        return [], [note]
    mod = models.raw_mod("Damage", "MORE", more, main.name, mod_flags=["Hit"])
    return models.main_group_only([mod], main), [note]


# A charge skill's own "N% chance to gain an additional Charge" (chance_to_gain_1_more_charge_%: the quality of Combat
# Frenzy 0.5 a point, Power Siphon 0.5, Cull the Weak 1, Siphoning Strike 2.5, Devour; PoB act_dex.lua / act_int.lua
# qualityStats; skill_stat_descriptions 664 with gem_quality: "{0}% chance to gain an additional Charge"). PoB maps it to
# AdditionalChargeChance BASE (SkillStatMap 2961), which no PoB calculation reads (checked: grep of PoB's Modules /
# Classes: none) = a silent zero; our charge model (conditions._charges_held) counts the stat only as Charge Profusion's
# support stat (CHARGE_PROFUSION) and the gem line regex EXTRA_CHARGE, which reads "... when you gain a Charge to gain an
# additional Charge", not the quality wording. So a charge skill's own quality chance was counted 0 (an UNDERCOUNT of its
# charges). Read like Charge Profusion's: the chance of one more charge on each gain from that skill's own gem lines
# (the profusion map's first figure; at most one extra a gain), from the skill's own levelStats (the gem's level and
# quality; supports not included: bridge activeSkills levelStats is calcLib.buildSkillInstanceStats of the gem alone).
OWN_EXTRA_CHARGE_STAT = "chance_to_gain_1_more_charge_%"


def own_extra_charges(rows: list[dict], lines: list[dict], profusion: dict) -> dict:
    """`profusion` (gem description line -> (chance of one more, of a random one)) with each skill's own
    OWN_EXTRA_CHARGE_STAT chance added to its own gem lines' first figure (at most 1)."""
    out = dict(profusion or {})
    for row in rows or []:
        if row.get("disabled"):
            continue
        chance = min(1.0, max(0.0, number((row.get("levelStats") or {}).get(OWN_EXTRA_CHARGE_STAT)) / 100))
        if chance <= 0:
            continue
        for line in lines or []:
            if line.get("source") == f"gem:{row.get('name')}":
                one, rand = out.get(line["text"], (0.0, 0.0))
                out[line["text"]] = (min(1.0, one + chance), rand)
    return out


# "Modifiers to Attack speed also affect this skill's cost" (attack_speed_modifiers_apply_to_over_time_cost,
# skill_stat_descriptions 511; on the channelled attacks whose cost is per second (PoB's ManaPerMinute): Snipe, Detonating
# Arrow (act_dex.lua 1222 / 1296, 7306-7464), Fury of the Mountain and Resonating Shield (act_str.lua 6590, 15914); checked:
# grep of PoB's Data/Skills for the stat id; 4 skills, 7 stat sets). PoB maps it to the flag AttackSpeedScalesCost
# (SkillStatMap 438), which no PoB calculation reads (checked: grep of PoB's Modules / Classes for the name: only the map),
# so its ManaPerSecondCost stays the gem's per-minute cost / 60 whatever the attack speed: an UNDERCOUNT of the Mana these
# skills spend for any build with more attack speed (an OVERCOUNT for one with less), which every Mana-sustain reader of
# ManaPerSecondCost (the Mana cap, Rite of Restoration, Sigil's side spend) inherits. Modelled as a Cost MORE on the main
# skill equal to its attack-speed modifiers (INC sum and MORE product of PoB's "Speed" on its skillModList, bridge
# poba1AttackSpeedMods, our own hand mods' Speed left out: time lost walking or stunned is no attack-speed modifier); the
# gem's own attack-speed multiplier (its level data's -55% / -30%) is applied by PoB to the
# attack rate apart from those modifiers (CalcOffence 2874) and is taken as already inside the gem's listed cost
# (UNVERIFIED: no second source states which multipliers count; a labelled assumption). Read a round behind for speed
# from our own hand mods. Only the main skill is read (a side skill with the stat is not).
SPEED_COST_ENTRY = "model-poba1-attack-speed-scales-cost"


def attack_speed_cost_model(main, mods: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for a main skill whose over-time cost scales with attack speed; `mods` = bridge poba1AttackSpeedMods."""
    from builder.search import models  # (late: models imports much of the search)
    if main is None or not mods.get("found") or not mods.get("scales") or SPEED_COST_ENTRY in forbidden:
        return [], []
    factor = max(0.0, 1 + number(mods.get("inc")) / 100) * max(0.0, number(mods.get("more")) or 1.0)
    if factor <= 0 or abs(factor - 1) < 1e-6:
        return [], []
    note = {"label": f"{main.name}: attack speed scales its cost per second*", "value": f"x{factor:.3f}",
            "confidence": "MEDIUM", "entry": SPEED_COST_ENTRY,
            "basis": (f"'Modifiers to Attack speed also affect this skill's cost': your attack-speed modifiers "
                      f"{number(mods.get('inc')):+g}% increased x{number(mods.get('more')) or 1.0:.3f} more = x{factor:.3f} on "
                      "its Mana per second; the gem's own attack-speed multiplier taken as inside its listed cost "
                      "(UNVERIFIED). PoB leaves the cost unscaled (its flag AttackSpeedScalesCost is read by nothing)"),
            "play": (f"{main.name} spends x{factor:.2f} its listed Mana per second at your attack speed "
                     "(without attack-speed modifiers: the listed cost).")}
    return models.main_group_only([models.raw_mod("Cost", "MORE", (factor - 1) * 100, main.name)], main), [note]


# Rapid Casting III (POBA1; an UNDERCOUNT): the game's stat cast_speed_+%_per_num_unique_spells_cast_in_last_8_seconds,
# its text "Supported Skills have {0}% increased Cast Speed for each different Spell you've Cast in the last eight seconds"
# (PoB's gem_stat_descriptions 9306; the gem's description the same: "for each different Spell you've cast in the last
# eight seconds"; sup_int.lua SupportRapidCastingPlayerThree, 10 a level). PoB maps it to Speed INC (Cast) x
# Multiplier:NonInstantSpellCastRecently (SkillStatMap 631), the Kurgal wand suffix's count ("for each different
# Non-Instant Spell you've Cast Recently", ModParser 2011), which our layer sets over Recently, 4 s, non-instant only
# (models.different_skills_counts, MECHB6). The same stat on the passives Casting Cascade / Effervescent is counted over
# 8 s with instant Spells in (models.different_spells_cast_speed, MECHB44). So the supported skill got its % x the 4 s
# non-instant count: short by the Spells whose cooldown allows one cast per 8 s but not per 4 s, and the instant ones.
# Modelled: its % x (the 8 s count, different_spells_cast_speed's, real-fight mean included - PoB's count) as Speed INC
# (Cast) on the main skill's group. The Kurgal suffix keeps PoB's 4 s count.
RAPID_CASTING_THREE = "Rapid Casting III"
RAPID_CASTING_STAT = "cast_speed_+%_per_num_unique_spells_cast_in_last_8_seconds"
RAPID_CASTING_ENTRY = "model-poba1-rapid-casting-eight-seconds"


def rapid_casting_eight_model(pct: float, found: list, main, persistent: set, fight, forbidden=frozenset(),
                              periods: dict | None = None) -> tuple[list[dict], list[dict]]:
    """(mods, notes): `pct` Rapid Casting III's stat on the main skill (its supportStats); `found` the build's skills;
    `fight` fight_ramp.recent_fight (None: the steady counts)."""
    from builder.search import models  # (late: models imports much of the search)
    pct = number(pct)
    if pct <= 0 or main is None or not main.spell or RAPID_CASTING_ENTRY in forbidden:
        return [], []
    eight_mods, eight_notes = models.different_spells_cast_speed(
        ["1% increased Cast Speed for each different Spell you've Cast in the last eight seconds"], found, main,
        persistent, fight, periods)  # (MECHR52: models.COUNT_CYCLE's storm cycles)
    eight = number(eight_mods[0].get("scale")) if eight_mods else 0.0  # (a models.line at 1%: its scale is the count)
    pob_mods, _ = models.different_skills_counts(found, main, persistent, fight, periods)
    pob = sum(number(m.get("value")) for m in pob_mods if m.get("name") == "Multiplier:NonInstantSpellCastRecently")
    gap = eight - pob
    if abs(gap) < 1e-6:
        return [], []
    note = {"label": f"{RAPID_CASTING_THREE}: different Spells over 8 s*", "value": f"{pct * gap:+.4g}% Cast Speed",
            "confidence": "MEDIUM", "entry": RAPID_CASTING_ENTRY,
            "basis": (f"'{pct:g}% increased Cast Speed for each different Spell you've Cast in the last eight seconds' "
                      f"(the gem's own text and stat id): {eight:.2f} Spells per 8 s, instant ones included (the count "
                      f"Casting Cascade uses), where PoB counts its 'Non-Instant Spells Cast Recently' ({pob:g}, 4 s): "
                      f"{pct * gap:+.4g}% more of it"
                      + ("; In the real fight each counts from its first use (that count's own note)"
                         if any("In the real fight each counts" in str(n.get("basis")) for n in eight_notes) else "")),
            "play": (f"Cast each of your Spells at least once every 8 s: {RAPID_CASTING_THREE} gives "
                     f"+{pct * eight:.4g}% Cast Speed ({eight:.2f} Spells); with only the main skill +{pct:g}%.")}
    return models.main_group_only([models.raw_mod("Speed", "INC", pct * gap, main.name, mod_flags=["Cast"])], main), [note]



# Primal Strikes' Final Strike Exposure (POBA1 #223, an OVERCOUNT; the manager's ruling 10 Dec 02:15 on my route, a grant
# recorded in r10/shared_functions.tsv). The game: the Final Strike set (PrimalStrikesFinalPlayer; PoB act_dex.lua "Final
# Strike") carries all_exposure_on_hit_magnitude 50, "Inflict Elemental Exposure on Hit, lowering Total Elemental
# Resistances by {0}%" (stat_descriptions 4306); the skill's description: "The third attack is a large swipe that inflicts
# Elemental Exposure". So the boss is Exposed only for the Exposure's duration after a landed Final Strike. PoB maps the
# stat to Fire / Cold / LightningExposure BASE Debuffs (SkillStatMap 1765) and merges the GlobalEffect mods of the stat sets
# it does NOT score too (CalcActiveSkill mergeSkillInstanceMods 128-137), so the Exposure is on the boss all the time
# whatever set is scored (probe POE2T18020: Skill:PrimalStrikesPlayer's 50 on the enemy, Has<Element>Exposure set). My
# first route (#223 "never applied", POE2T18010) misread the boss's 45 -> 20 resistance as unchanged: WITHDRAWN.
# Modelled: the Exposure is up while a landed Final Strike falls in the last 4 s (KeywordPopups Exposure's default duration,
# conditions.EXPOSURE_DURATION; Exposure duration lines not read, the lower reading). Final Strikes come once a combo, every
# T s (the combo's step times from PoB's per-set Speed, Crescendo's repeated last step included, as GEM11's combo model),
# each landing at PoB's HitChance p; with a random phase, uptime u = 1 - (1-p)^k (1 - p r) where D/T = k + r. PoB's applied
# cut M (its <Element>Resist BASE entry from Primal Strikes, the build's Exposure effect lines already in it) becomes
# max(M u, the other Exposure sources' own cut) through a +<Element>Resist BASE on the boss (exposures don't add: the
# largest one applies, CalcPerform 3478-3505; the average of a max taken as the max of the averages, LOW). Only where Primal
# Strikes' Exposure is the one PoB applied; nothing where another source is larger. 1.0: the 50 is the skill's own figure
# (the 1.0 notes' default -30% applies only "if not otherwise specified"; no Primal Strikes line in 1.0.0.md).
PRIMAL_STRIKES = "Primal Strikes"
PRIMAL_FINAL_SET = "Final Strike"
PRIMAL_SOURCE = "Skill:PrimalStrikesPlayer"
PRIMAL_EXPOSURE_ENTRY = "model-poba1-primal-strikes-exposure"
ELEMENTS = ("Fire", "Cold", "Lightning")


def exposure_uptime(period: float, chance: float, duration: float) -> float:
    """Share of the time a debuff of `duration` s is up when a try comes every `period` s and lands at `chance`."""
    if period <= 0 or chance <= 0 or duration <= 0:
        return 0.0
    chance = min(chance, 1.0)
    ratio = duration / period
    k = int(ratio)
    r = ratio - k
    return min(1.0, 1 - (1 - chance) ** k * (1 - chance * r))


def primal_exposure_cut(read: dict, up: float) -> dict[str, tuple[float, float, float]]:
    """{element: (PoB's applied cut M, the cut kept, the correction)} from bridge poba1EnemyExposure's `read`."""
    out = {}
    for element in ELEMENTS:
        row = (read or {}).get(element) or {}
        applied = -sum(number(e.get("value")) for e in row.get("resists") or [] if e.get("source") == PRIMAL_SOURCE)
        own = max((number(e.get("value")) for e in row.get("exposure") or [] if e.get("source") == PRIMAL_SOURCE),
                  default=0.0)
        if applied <= 0 or own <= 0:
            continue
        scale = applied / own  # (the build's Exposure effect, as PoB applied it)
        other = max((number(e.get("value")) * scale for e in row.get("exposure") or []
                     if e.get("source") != PRIMAL_SOURCE and not str(e.get("source")).startswith("Assumption")),
                    default=0.0)
        kept = max(applied * up, min(other, applied))
        out[element] = (applied, kept, applied - kept)
    return out


def primal_exposure_model(main, sets: list[dict], hit_chance: float, repeat_final: bool, duration: float,
                          read: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): `sets` the main group's setRates; `hit_chance` PoB's HitChance (%); `repeat_final` Crescendo;
    `read` bridge poba1EnemyExposure."""
    from builder.search import models  # (late: models imports much of the search)
    if main is None or main.name != PRIMAL_STRIKES or PRIMAL_EXPOSURE_ENTRY in forbidden:
        return [], []
    steps = models.COMBO_SEQUENCES[PRIMAL_STRIKES]
    if repeat_final:
        steps = steps + steps[-1:]
    speed = {s.get("label"): number(s.get("Speed")) for s in sets}
    if any(speed.get(label, 0) <= 0 for label in steps):
        return [], []
    period = sum(1 / speed[label] for label in steps)
    finals = sum(1 for label in steps if label == PRIMAL_FINAL_SET)
    chance = max(0.0, min(number(hit_chance), 100.0)) / 100
    chance = 1 - (1 - chance) ** finals  # (Crescendo's two Final Strikes back to back: one try at 1 - (1-p)^2)
    up = exposure_uptime(period, chance, duration)
    cuts = primal_exposure_cut(read, up)
    if not cuts:
        return [], []
    shown = cuts.get("Lightning") or next(iter(cuts.values()))
    note = {"label": f"{PRIMAL_STRIKES}: Final Strike Exposure only after a Final Strike*",
            "value": f"-{shown[1]:.1f}% resistances (PoB: -{shown[0]:g}%)", "confidence": "MEDIUM",
            "entry": PRIMAL_EXPOSURE_ENTRY,
            "basis": (f"its Final Strike inflicts Elemental Exposure (the set's own 50%); one combo every {period:.2f} s, "
                      f"landing {chance:.0%} a combo, Exposure {duration:g} s: up {up:.0%} of the fight. PoB keeps it on "
                      f"all the time (it merges the unscored sets' debuffs): -{shown[0]:g}% taken to -{shown[1]:.1f}% "
                      "(another Exposure source: the larger of the two, LOW; Exposure duration lines not read)"),
            "play": (f"Finish the combo with the Final Strike at least every {duration:g} s: the boss's elemental "
                     f"resistances -{shown[0]:g}% {up:.0%} of the time; never finishing it: none.")}
    mods = [models.raw_mod(f"{element}Resist", "BASE", fix, enemy=True)
            for element, (_, _, fix) in cuts.items() if fix > 1e-9]
    return mods, [note]


# Burning Inscription's Ignite (POBA1 #334, an UNDERCOUNT; the manager's ruling 10 Dec 02:15, a grant recorded in
# r10/shared_functions.tsv, through MECH84's existing ground path). The game: TriggeredBurningRunesPlayer "Create Ignited
# Ground Igniting Enemies based on a percentage of your Maximum Mana" (PoB sup_int.lua 1242; the support's description:
# "Burning Inscription is a Spell which creates Ignited Ground based off of your Maximum Mana"), its stat
# support_burning_runes_base_fire_damage_equal_to_%_maximum_mana 20 (constant). PoB maps it to IgniteFireHitDamage
# OVERRIDE (PercentStat Mana), which no PoB code reads (checked: grep of PoB's src: only the two map lines, sup_int 1302 /
# 1250), so its Ignite is 0 in PoB. MECH84's conditions.ignited_ground counts its ground (the boss's Ignited state) and
# gave its piece no Fire figure ("its own Ignite is PoB's triggered skill's"), so models.ground_life_ignite_model (MECH83,
# the reader of grounds that name their Fire: Beira's Anguish, Birth of Fury) never rated it. Now its piece carries 20% of
# maximum Mana as the Fire it Ignites as though dealing, and MECH83's reader does the rest: 20% of it a second
# (models.IGNITE_BASE), through the boss's Fire resistance, at the 50% Flammability gate (no_hit_ignite), only where it
# beats the build's own Ignite. Ignite modifiers not applied (MECH83's UNVERIFIED lower reading).
BURNING_INSCRIPTION_MANA = 20.0  # % of maximum Mana (support_burning_runes_base_fire_damage_equal_to_%_maximum_mana)
BURNING_INSCRIPTION_ENTRY = "model-poba1-burning-inscription-ignite"


def burning_inscription_fire(name: str, stats: dict) -> float | None:
    """The Fire damage Burning Inscription's ground Ignites as though dealing (20% of maximum Mana); None for any other
    maker (its ground names no Fire). (conditions has no ledger-forbid hook: BURNING_INSCRIPTION_MANA 0 turns it off.)"""
    if name != "Burning Inscription" or BURNING_INSCRIPTION_MANA <= 0:
        return None
    mana = number(stats.get("Mana"))
    return BURNING_INSCRIPTION_MANA / 100 * mana if mana > 0 else None


# Inhibitor (POBA1 #485, an UNDERCOUNT). The game: SupportChargeInhibitionPlayer, "Supported Skills deal 4% more Damage per
# different type of Charge or Infusion on you" (gem_stat_descriptions; constantStats
# support_inhibitor_damage_+%_final_per_charge_type_or_infusion_type 4). PoB maps it (sup_dex.lua) to three Damage MORE
# mods gated on Multiplier:Frenzy / Power / EnduranceCharge >= 1, so the Infusion types are never counted (checked: the
# map's three mods; no other reader of the stat in PoB's src). The types of Infusion: Fire, Cold and Lightning (the
# Elemental Infusions) and Verisium (Powered by Verisium's; checked: the consumes_a_<type>_infusion stat ids in PoB's Data
# and our layer: fire / cold / lightning / verisium; whether a Verisium Infusion counts as a different type for this stat
# is UNVERIFIED, read as yes since it is its own buff). An Inhibitor-supported skill consumes none (MECHC49, R40-2), so the
# Infusions it finds are held until the build's other consumers take them or they expire. Modelled from the build's own
# supply (Assumptions' infusion_supply, as infusion_share reads it): each type is held for the share of the fight
# infusion_found gives for the other consumers' uses (the chance a use finds one, evenly spaced uses taken as random
# moments), or with no other consumer 1 - e^(-supply x duration) (a pickup within the last duration; never expiring: 1).
# Added as one Damage MORE of 4% x the expected number of types held on the main skill's group (PoB's charge mods kept as
# they are, multiplying: the game's adding taken as the same, a small OVERCOUNT where both are up, LOW). Verisium
# Infusions are counted as a type of their own; the elemental pools' Verisium share not split out (MEDIUM).
# 0.5 ONLY (AUDIT70 A67-86): 1.0.0 line 1277 reworks it into Charge Inhibitor, 'more Damage if you have a Charge',
# so under the 1.0 rules (rules10.on()) the model adds nothing and leaves a row saying so.
INHIBITOR = "Inhibitor"
INHIBITOR_STAT = "support_inhibitor_damage_+%_final_per_charge_type_or_infusion_type"
INHIBITOR_ENTRY = "model-poba1-inhibitor-infusion-types"
INFUSION_TYPES = ("Fire", "Cold", "Lightning", "Verisium")


def held_share(supply: float, uses: float, keep: float, cap: int, seconds: float, found) -> float:
    """The share of the fight at least one Infusion of a type is held: `supply` a second, `uses` a second by other
    consumers (found: assumptions.infusion_found), each lasting `seconds`."""
    import math
    if supply <= 0:
        return 0.0
    if uses > 0:
        return found(supply, uses, keep, cap, seconds)
    return 1.0 - math.exp(-supply * seconds) if math.isfinite(seconds) else 1.0


def inhibitor_infusion_model(pct: float, held: dict[str, tuple[float, str]], main, forbidden=frozenset()
                             ) -> tuple[list[dict], list[dict]]:
    """(mods, notes): `pct` Inhibitor's stat on the main skill; `held` {type: (share of the fight held, basis)}."""
    from builder.search import models  # (late: models imports much of the search)
    pct = number(pct)
    if pct <= 0 or main is None or INHIBITOR_ENTRY in forbidden:
        return [], []
    if rules10.on():  # (A67-86: 1.0's Charge Inhibitor counts no Infusions; the 0.5 reading is a row)
        return [], [{"label": f"{INHIBITOR}: Infusion types on you (0.5 only)*", "value": "+0% (1.0)",
                     "confidence": "HIGH", "entry": INHIBITOR_ENTRY,
                     "basis": ("1.0.0 line 1277: Inhibitor is reworked and renamed Charge Inhibitor, 'more Damage if "
                               "you have a Charge': no Infusion counts under the 1.0 rules (PoB's Charge mods stay). "
                               f"Under 0.5 it was {pct:g}% more per type of Charge or Infusion, the Infusion types held "
                               "from the build's own supply (this model with POE2_RULES=0.5)"), "play": ""}]
    types = sum(share for share, _ in held.values())
    note = {"label": f"{INHIBITOR}: Infusion types on you*", "value": f"{pct * types:+.3g}% more Damage",
            "confidence": "MEDIUM", "entry": INHIBITOR_ENTRY,
            "basis": (f"'{pct:g}% more Damage per different type of Charge or Infusion on you' (the gem's text): PoB "
                      f"counts the Charge types only; Infusion types held on average {types:.2f} ("
                      + "; ".join(f"{t} {s:.0%}: {how}" for t, (s, how) in held.items()) + ")"),
            "play": ("The supported skill consumes no Infusion, so the ones you collect stay on you: collect Remnants "
                     f"to keep each type up (+{pct:g}% more Damage each)" if types > 0 else
                     "The build makes no Infusions: Inhibitor's Infusion part gives nothing")}
    if types <= 0:
        return [], [note]
    return models.main_group_only([models.raw_mod("Damage", "MORE", round(pct * types, 4), main.name)], main), [note]


def inhibitor_held(a, ailments) -> dict[str, tuple[float, str]]:
    """{Infusion type: (share of the fight held, basis)} for Assumptions `a` whose main skill Inhibitor supports: the
    build's supply read as Assumptions.infusion_share reads it, the other consumers' uses (other_infusion_users)."""
    from builder.search import assumptions as A, models  # (late: assumptions imports this module)
    if rules10.on():  # (A67-86: 1.0's Charge Inhibitor counts no Infusions: nothing to read)
        return {}
    build = a.build
    raw = build.call("activeSkills", supportStats=[A.EXTRA_REMNANT_STAT], levelStats=["Snap"])["skills"]
    selfless = A.selfless_of(build)
    present = {s["name"]: s for s in raw if not s["disabled"] and s["name"] not in selfless}
    lines = [line["text"] for line in build.call("sourceLines")["lines"]]
    siphon = A.siphon_rates(build) if A.SIPHON in present else (0.0, "")
    bomb = A.living_bomb_rate(build.call("stats", fields=list(A.LIVING_BOMB_FIELDS)),
                              present[A.LIVING_BOMB].get("castTime") or 0.0) if A.LIVING_BOMB in present else (0.0, "")
    orb = A.orb_remnants(build, present[A.ORB_OF_STORMS]) if A.ORB_OF_STORMS in present else (0.0, "")
    supply, used = A.infusion_supply(present, lines, ailments, siphon, bomb, orb,
                                     far=A.still_far(build.call("getConfig")),
                                     verisium=A.verisium_infusions(build) if A.VERISIUM in present else (0.0, ""),
                                     delays=models.remnant_delays(build))
    keep = A.infusion_keep(lines, getattr(build, "archon_losses", None))[0]
    held, all_uses = {}, 0.0
    for element in ELEMENTS:
        others, how = a.other_infusion_users(element)
        all_uses += others
        have = number(supply.get(element))
        seconds = A.infusion_seconds(lines, element)
        share = held_share(have, others, keep, A.infusion_cap(lines, element), seconds, A.infusion_found)
        held[element] = (share, f"{have:.2f}/s from {', '.join(used) or 'nothing'}"
                         + (f", taken by {how} at {others:.2f}/s" if others > 0 else ", no other consumer")
                         + (f", lasting {seconds:g} s" if seconds != float('inf') else ", never expiring"))
    have = number(supply.get("Any"))
    seconds = A.infusion_pool_seconds(lines, "", supply)
    share = held_share(have, all_uses, keep, A.infusion_cap(lines, "", False), seconds, A.infusion_found)
    held["Verisium"] = (share, f"{have:.2f}/s" + (f", any consumer at {all_uses:.2f}/s" if all_uses > 0 else ""))
    return held
