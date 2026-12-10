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
