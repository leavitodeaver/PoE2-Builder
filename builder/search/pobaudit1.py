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


# Plague Bearer's ALTERNATE quality (Gemling Legionnaire's Advanced Thaumaturgy only; act_dex.lua PlagueBearerPlayer
# altQualityStats 2.5 a point): "{0}% increased Magnitude of Poison on targets that are not Poisoned"
# (poison_effect_+%_vs_non_poisoned_enemies). PoB's skill statMap: AilmentMagnitude INC KeywordFlag.Poison under the Plague
# Bearer buff and MultiplierThreshold enemy PoisonStacks <= 1 (upper; ModStore 602: off only when mult > threshold). The
# enemy's PoisonStacks is set only by the config box multiplierPoisonOnEnemy, which the tool never sets (see Arakaali's
# Lust above), so PoB applies the bonus to EVERY Poison: an OVERCOUNT (50% increased at 20 quality) for any build that keeps
# Poisons on the boss. Modelled: the bonus holds for the Poisons inflicted while the boss has none, the chance of which,
# with the main skill's running Poisons N (PoisonStackPotential x PoisonStacksMax, as Arakaali's) taken as random
# arrivals, is e^-N; an INC is linear in the average, so the bonus is cut by X (1 - e^-N) as one AilmentMagnitude INC
# (Poison). Other skills' Poisons are not read (an overcount left where they add any).
PLAGUE_BEARER = "Plague Bearer"
PLAGUE_FRESH_STAT = "poison_effect_+%_vs_non_poisoned_enemies"
PLAGUE_FRESH_ENTRY = "model-poba1-plague-bearer-unpoisoned"


def plague_bearer_fresh_model(level: dict, stats: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): `level` = Plague Bearer's levelStats (its alternate quality included only under Gemling);
    `stats` = PoB's PoisonStackPotential and PoisonStacksMax for the main skill."""
    import math
    from builder.search import models  # (late: models imports much of the search)
    bonus = number((level or {}).get(PLAGUE_FRESH_STAT))
    if bonus <= 0 or PLAGUE_FRESH_ENTRY in forbidden:
        return [], []
    running = max(number(stats.get("PoisonStackPotential")), 0.0) * max(number(stats.get("PoisonStacksMax")), 0.0)
    fresh = math.exp(-running)
    cut = bonus * (1 - fresh)
    note = {"label": f"{PLAGUE_BEARER}: Poison magnitude on an unpoisoned boss*", "value": f"+{bonus * fresh:.1f}%",
            "confidence": "MEDIUM-LOW", "entry": PLAGUE_FRESH_ENTRY,
            "basis": (f"{bonus:g}% increased Magnitude of Poison on targets that are not Poisoned (alternate quality): "
                      f"your main skill keeps {running:.2f} Poisons on the boss, so e^-{running:.2f} = {fresh:.1%} of "
                      f"its Poisons land on an unpoisoned boss: +{bonus * fresh:.1f}% on average (PoB gives all "
                      f"{bonus:g}%: it reads the boss's Poisons only from a config box). Other skills' Poisons not read"),
            "play": (f"{PLAGUE_BEARER}'s quality bonus only helps the first Poison on the boss: worth "
                     f"+{bonus * fresh:.1f}% Poison magnitude at your Poison count (without Poisons kept up: all {bonus:g}%).")}
    if cut <= 1e-9:
        return [], [note]
    return [models.raw_mod("AilmentMagnitude", "INC", -cut, keywords=["Poison"])], [note]
