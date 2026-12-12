"""POBAFIX4 (the PoB-readings audit's remaining rows, scratch/manager/pobaudit/OPEN_10DEC.tsv; 10 Dec 2026): models for
PoB readings found wrong in that audit that no other module owns.

Crit-only ailment Magnitude (POBA4 rank 647, an OVERCOUNT; the same misreading found by meaning in its two twins):
"N% increased Magnitude of Poison / Bleeding / Damaging Ailments you inflict with Critical Hits". PoB parses each to
AilmentMagnitude INC under Condition:CriticalStrike (ModCache 3958 / 2361 / 2363), and every damaging ailment's dotCfg
carries CriticalStrike = true (CalcOffence 5214), so ONE MagnitudeEffect (5352) scales the ailments of crits and
non-crits alike: the line counted on every Poison / Bleed / Ignite. The game: only the ailments a Critical Hit inflicts.
Our layer takes it back off the non-crit part: AilmentMagnitude INC -N x the share of the ailment's base damage PoB
gives the non-crits, (1 - p) / ((1 - p) + p x M), with p the chance PoB uses for a crit-made ailment (Poison, every
stack dealing damage: the crit chance c; Bleed / Ignite, the strongest only: 1 - (1 - c)^StackPotential, PoB's own
ailmentCritChance, 5351) and M PoB's CritMultiplier (a crit's ailment base over a non-crit's: MEDIUM, PoB's crit
source damage is the hit's at its crit multiplier). Taken back per ailment (KeywordFlag Poison / Bleed / Ignite), as wide
as PoB's add. The game's stats (checked: Stats ids holding critical with an ailment effect / magnitude, their Mods /
PassiveSkills users, game 26650308): critical_hit_poison_effect_+% (HandWrapsUniqueAllDamageCanPoison1),
critical_hit_bleeding_effect_+% (passives bleed2 / bleed3 / bleed7 / physical17 / physical34),
critical_hit_damaging_ailment_effect_+% (JewelCriticalAilmentEffect, its radius twin, two hand-wrap mods),
critical_hit_ignite_effect_+% (no carrier in 26650308; PoB has no ModCache line for it: read here too, it reads the
same). Not read here: the Assassin's "N% more Effect of Poison you inflict with Critical Hits"
(ascendancy_assasin_critical_hit_poison_effect_+%_final, no PoB parse) and the non-damaging ailments' crit lines
(EnemyShockMagnitude / Chill, not this misreading's path): named, open.
"""

from __future__ import annotations

import re

CRIT_MAGNITUDE = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Magnitude of (Poison|Bleeding|Ignite|Damaging Ailments) "
                            r"you inflict with Critical Hits$", re.I)
CRIT_AILMENTS = {"poison": ("Poison",), "bleeding": ("Bleed",), "ignite": ("Ignite",),
                 "damaging ailments": ("Bleed", "Poison", "Ignite")}
CRIT_FIELDS = ("CritChance", "CritMultiplier", "BleedStackPotential", "IgniteStackPotential")
CRIT_TAG = "POBAFIX4CritMagnitude"


def crit_magnitude_readers(texts: list[str]) -> bool:
    return any(CRIT_MAGNITUDE.match(t.strip()) for t in texts)


def noncrit_share(ailment: str, stats: dict) -> float:
    """The share of `ailment`'s base damage PoB gives the non-crit hits (see above)."""
    c = min(max(float(stats.get("CritChance") or 0.0), 0.0), 100.0) / 100
    mult = max(float(stats.get("CritMultiplier") or 1.0), 1.0)
    p = c if ailment == "Poison" else 1 - (1 - c) ** max(float(stats.get(f"{ailment}StackPotential") or 1.0), 1.0)
    return (1 - p) / ((1 - p) + p * mult) if p < 1 else 0.0


def crit_magnitude_lines(texts: list[str], stats: dict) -> tuple[list, list]:
    """(mods, notes): the build's crit-only ailment Magnitude lines taken back off the non-crit ailments (see above)."""
    from builder.search import models

    per: dict[str, float] = {}
    for t in texts:
        if m := CRIT_MAGNITUDE.match(t.strip()):
            value = float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
            for ailment in CRIT_AILMENTS[m.group(3).lower()]:
                per[ailment] = per.get(ailment, 0.0) + value
    mods, notes = [], []
    for ailment, value in per.items():
        share = noncrit_share(ailment, stats)
        if value == 0 or share <= 0:
            continue
        mods.append(models.raw_mod("AilmentMagnitude", "INC", -value * share, keywords=[ailment], tag=CRIT_TAG))
        notes.append({"label": f"{ailment} Magnitude \"with Critical Hits\" only on crits*",
                      "value": f"{value * (1 - share):+.1f}% on average (PoB: {value:+g}% on every {ailment})",
                      "confidence": "MEDIUM",
                      "basis": (f"PoB applies it to every {ailment} (one Magnitude for crits and non-crits, CalcOffence "
                                f"5214 / 5352); the non-crits make {share:.0%} of its base damage at "
                                f"{float(stats.get('CritChance') or 0.0):.1f}% crit chance and x{float(stats.get('CritMultiplier') or 1.0):.2f} "
                                "on a crit, so it is taken off that part (POBAFIX4, POBA4 rank 647)"),
                      "play": (f"Only {ailment}s your Critical Hits inflict get it: more crit chance gives it more "
                               f"(here {1 - share:.0%} of the {ailment} damage).")})
    return mods, notes


# Flat damage taken from Attack Hits / Projectile Attacks (POBA4 ranks 139 / 456; an UNDER- or OVERCOUNT by the boss).
# PoB adds "N Physical Damage taken from Attack Hits" (PhysicalDamageTakenFromAttacks) and "N Physical damage taken from
# Projectile Attacks" (PhysicalDamageTakenFromProjectileAttacks) to every hit at a fixed weight under its "Average"
# enemy damage type (CalcDefence 2584-2590: attacks / 2, projectile attacks / 4; enemyDamageType is never set here),
# whatever the boss's mix. The only PoB lines feeding those sums are these two templates (checked: every ModCache line
# with a DamageTakenFrom{Attacks,ProjectileAttacks,Spells,SpellProjectiles,MeleeAttacks} mod, 12 lines). Here each line
# counts at the boss's own share: attacks = its slams / slashes / melee plus its projectile attacks (RESEARCH9's
# melee_hi_pct + proj_attack_pct; the rest are spells: each row sums to 100), projectile attacks = proj_attack_pct
# (scratch/manager/research/boss-presets-0-5.md: MEDIUM as a share of skills, LOW as a share of hits: no use weights).
# The difference goes into PoB as PhysicalDamageTakenWhenHit BASE (summed into the same takenFlat, 2584, hits only).
# The worst-case pinnacle (no row of its own) takes each line at the real presets' worst: a reduction at the lowest share,
# an increase at the highest.
ATTACK_FLAT = re.compile(r"^([+-]?\d+(?:\.\d+)?) Physical Damage taken from Attack Hits$", re.I)
PROJ_ATTACK_FLAT = re.compile(r"^([+-]?\d+(?:\.\d+)?) Physical damage taken from Projectile Attacks$", re.I)
_KING = (0.43, 0.57)  # (the King's two forms by fight share, as bosses.MELEE_SHARE)
ATTACK_SHARE: dict[str, tuple[float, float]] = {  # (attacks, projectile attacks) of the boss's damaging skills
    "Arbiter of Ash": (0.53, 0.0), "Arbiter of Divinity": (0.70, 0.08), "Xesht, We That Are One": (0.33, 0.0),
    "The King in the Mists": (_KING[0] * 0.67 + _KING[1] * 0.25, 0.0), "Zarokh, the Temporal": (0.28, 0.14),
    "The Raven Trickster": (0.33, 0.0), "The Bodach": (0.59, 0.05), "Olroth, Origin of the Fall": (0.86, 0.19),
    "The Aberration": (0.56, 0.04), "Vessel of Kulemak": (0.40, 0.0), "Atziri, the Red Queen": (0.34, 0.04),
    "Atziri, the Fell Serpent": (0.56, 0.0),
}
POB_ATTACK_WEIGHT, POB_PROJ_WEIGHT = 0.5, 0.25
ATTACK_FLAT_TAG = "POBAFIX4AttackFlat"


def attack_flat_readers(texts: list[str]) -> bool:
    return any(ATTACK_FLAT.match(t.strip()) or PROJ_ATTACK_FLAT.match(t.strip()) for t in texts)


def attack_flat_lines(texts: list[str], boss: str) -> tuple[list, list]:
    """(mods, notes): the build's flat Attack / Projectile Attack damage-taken lines at the boss's own shares."""
    from builder.search import models

    delta, rows = 0.0, []
    for t in texts:
        line = t.strip()
        for pattern, col, pob in ((ATTACK_FLAT, 0, POB_ATTACK_WEIGHT), (PROJ_ATTACK_FLAT, 1, POB_PROJ_WEIGHT)):
            if m := pattern.match(line):
                value = float(m.group(1))
                if boss in ATTACK_SHARE:
                    share, where = ATTACK_SHARE[boss][col], boss
                else:
                    shares = [v[col] for v in ATTACK_SHARE.values()]
                    share = min(shares) if value < 0 else max(shares)  # (the worst case for this line)
                    where = "the worst case over the pinnacles"
                delta += value * (share - pob)
                rows.append(f"{line}: at {share:.0%} of the boss's hits ({where}; PoB: {pob:.0%})")
    if not rows:
        return [], []
    mods = [models.raw_mod("PhysicalDamageTakenWhenHit", "BASE", delta, tag=ATTACK_FLAT_TAG)] if delta else []
    notes = [{"label": "Flat damage taken from Attack / Projectile Attack hits at the boss's own mix*",
              "value": f"{delta:+.1f} Physical damage taken a hit on average beside PoB's reading",
              "confidence": "LOW (a share of the boss's skills, not weighted by use: RESEARCH9)",
              "basis": "; ".join(rows) + " (POBAFIX4, POBA4 ranks 139 / 456)", "play": ""}]
    return mods, notes


# (POBAFIX5; ENGINE2's find 21:32, an UNDERCOUNT) Cornathaum's Cultivated outcome UniqueMutatedVaalLightRadiusModifiersApply
# ToAreaOfEffect: "Increases and Reductions to Light Radius also apply to Area of Effect at (25-50)% of their value" (stat
# light_radius_additive_modifiers_apply_to_area_%_value; its carriers: that mod alone (checked: Stats ids holding
# light_radius with area / apply, their Mods / PassiveSkills / GrantedEffectStatSets users, game 26650308; second source
# PoB's ModItemExclusive 4961, the same one mod)). PoB's ModParser matches the text only "at 50% of their value"
# (3718: flag LightRadiusAppliesToAreaOfEffect, then floor(INC / 2) per Light Radius INC, CalcOffence 1084-1089): at
# 25-49% it parses nothing (ModCache 8326: the 38% line nil; ENGINE2's POE2T19551). The search adds the outcome at the
# middle roll ({range:0.5}, cultivated.edited: 38%), so the outcome counted 0. Now N% of the build's Light Radius
# increases (PoB's LightRadiusMod - 1: a MORE Light Radius modifier would ride along, none known (UNVERIFIED)) as
# increased Area of Effect, for N < 50 (at 50 PoB's own reading stands).
LIGHT_AREA = re.compile(r"^Increases and Reductions to Light Radius also apply to Area of Effect at (\d+(?:\.\d+)?)% of "
                        r"their value$", re.I)
LIGHT_AREA_ENTRY = "model-pobafix5-light-radius-area"


def light_area_lines(texts: list[str], light_mod: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for "Light Radius also apply to Area of Effect at N%" where PoB reads nothing (N != 50)."""
    from builder.search.models import number, raw_mod

    share = sum(float(m.group(1)) for t in texts if (m := LIGHT_AREA.match(t.strip())) and float(m.group(1)) != 50.0)
    inc = 100 * (number(light_mod) - 1) if number(light_mod) > 0 else 0.0
    if share <= 0 or abs(inc) < 1e-9:
        return [], []
    area = inc * share / 100
    return ([raw_mod("AreaOfEffect", "INC", area, tag=LIGHT_AREA_ENTRY)],
            [{"label": "Light Radius applies to Area of Effect (Cornathaum, Cultivated)*",
              "value": f"{area:+.3g}% Area of Effect", "confidence": "MEDIUM", "entry": LIGHT_AREA_ENTRY,
              "basis": (f"the build's Light Radius increases, {inc:+.3g}% (PoB's LightRadiusMod), at {share:g}% of their "
                        "value as increased Area of Effect; PoB reads the line only at 50% (ModParser 3718), so at "
                        f"{share:g}% it gave nothing")}])


# (POBAFIX5; POBA4 rank 543, an OVERCOUNT) "Enemies Chilled by your Hits increase damage taken by Chill Magnitude" (a
# quiver unique, PoB's Uniques/quiver.lua 16; PoB's twin wording "... have damage taken increased by Chill Effect"):
# PoB's flag ChillEffectIncDamageTaken adds DamageTaken INC = CurrentChill under the enemy's Chilled condition
# (CalcPerform 3293-3295), and our Chilled box is weighed at the share of the fight the boss is Chilled by ANY source
# (conditions.chilled_share: the main skill's hits, the other groups', your Chilled Ground, Heart of Ice, a tamed beast's
# ground, Biting Frost II's consumes). The line needs YOUR Hits' Chill: build.chill_hit_shares = (the box's share, the
# share Chilled by your hits: the main skill's and the other groups', not the minions'). Taken back: DamageTaken INC
# -CurrentChill x (1 - hits / box) under Chilled, so the weighed add is CurrentChill x the hits' share. The magnitude
# stays PoB's CurrentChill (POBA3D's chill_magnitude: the main skill's hit Chill, else the game's 30% floor: MEDIUM).
# Overlap (the boss Chilled by both a ground and a hit) is counted as hit-Chilled (the hits' share is its own).
CHILL_HIT_TAKEN = re.compile(r"^Enemies Chilled by your Hits (?:increase damage taken by Chill Magnitude|have damage taken "
                             r"increased by Chill Effect)$", re.I)
CHILL_HIT_ENTRY = "model-pobafix5-chill-hit-damage-taken"


def chill_hit_lines(texts: list[str], current_chill: float, shares: tuple | None) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the line above: `current_chill` PoB's CurrentChill, `shares` build.chill_hit_shares."""
    from builder.search.models import number, raw_mod

    if not shares or not any(CHILL_HIT_TAKEN.match(t.strip()) for t in texts):
        return [], []  # (no shares yet: the conditions round publishes them)
    box, hits = number(shares[0]), number(shares[1])
    chill = number(current_chill)
    label = "Enemies Chilled by your Hits take increased damage (only your Hits' Chills)*"
    if box <= 0 or chill <= 0 or hits >= box - 1e-9:
        return [], [{"label": label, "value": f"{chill:g}% at {hits:.0%} of the fight", "confidence": "MEDIUM",
                     "entry": CHILL_HIT_ENTRY,
                     "basis": "PoB's own add: every Chill on the boss comes from your hits (or it isn't Chilled)"}]
    cut = chill * (1 - hits / box)
    return ([raw_mod("DamageTaken", "INC", -cut, enemy=True, enemy_condition="Chilled", tag=CHILL_HIT_ENTRY)],
            [{"label": label, "value": f"{chill:g}% at {hits:.0%} of the fight (PoB: {box:.0%})", "confidence": "MEDIUM",
              "entry": CHILL_HIT_ENTRY,
              "basis": (f"PoB adds the Chill's {chill:g}% damage taken whenever the boss is Chilled ({box:.0%} of the "
                        f"fight, every source); the line needs your Hits' Chill ({hits:.0%}: the main skill's and the other "
                        f"groups'), so {cut:.3g}% is taken back while Chilled. Row: PoB's {box:.0%}")}])
