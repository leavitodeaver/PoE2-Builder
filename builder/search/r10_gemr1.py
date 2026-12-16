"""1.0 gem models of the GEM lane's GEMR1 (R10; PLAN_R10 rule 4: new 1.0 mechanics in a module of one's own).

Each is on only under the 1.0 rules (builder.rules10.on()).
"""
from __future__ import annotations

from builder import rules10
from builder.search.models import number

# Quench (1.0 support; the overlay game-27404403 sup_dex.lua SupportQuenchPlayer, gemFamily Quench): "Supports both
# Buried Blade and skills which Trigger it, causing the Triggering Skill to consume a Frenzy Charge if possible to Gain
# Cold damage, and causing Buried Blade to Gain Cold damage and create Chilled Ground if a Frenzy Charge was consumed by
# the Triggering skill this way. Cannot Support Skills that already consume Frenzy Charges." requireSkillTypes
# CreatesBuriedBlades / BuriedBlade; excludeSkillTypes SkillConsumesFrenzyChargesOnUse. Its stats (gem_stat_descriptions):
# - support_consume_X_frenzy_charge_to_create_chilled_ground_around_buried_blades 1: "Supported Skills Consume a Frenzy
#   Charge if able to cause Buried Blades they Trigger to create Chilled Ground";
# - support_buried_blade_%_damage_to_gain_as_cold_when_consuming_frenzy_charges_for_chilled_ground 20: "Supported Skills
#   Gain 20% of Damage as Extra Cold Damage if a Frenzy Charge was Consumed";
# - support_chilly_blades_chilled_ground_radius 14 ("Chilled Ground radius is 1.4 metres": the stat in tenths, as poe2db's
#   "1.4 m"), _duration_ms 6000, support_chilly_blade_ground_effect_radius_+%_per_second 50 up to _max 200 ("gains 50% More
#   Radius per second, up to a maximum of 200%").
# Second source: poe2db (GEMB1's catalog note, 8 Dec: "consumes a Frenzy Charge if able, then 'Gain 20% of Damage as Extra
# Cold Damage if a Frenzy Charge was Consumed'; Chilled Ground 1.4 m, +50% radius a second up to 200%"): agrees.
# PoB maps none of its six stats (checked: vendor SkillStatMap.lua and Modules grep support_chilly / quench /
# frenzy_charge_to_create_chilled: none; the overlay has no SkillStatMap) and its addSkillTypes lacks
# SkillConsumesFrenzyChargesOnUse, so before this nothing spent the Frenzy Charges (the held count read high for a build
# with it: an OVERCOUNT of its Frenzy bonuses) and nothing gained the Cold (an UNDERCOUNT).
# Model (no flat rate: the Charges come from the build's own Frenzy sources):
# - the supported triggering skills join the build's Frenzy consumers (conditions' charge flow) at their uses: the main
#   skill at PoB's Speed x its share of the fight, a side one at its group's rate; they spend one a use "if able"
#   (every use taken to try, MEDIUM: the text ties the spend to the use, not to the Blade landing);
# - the share of the main skill's uses that find a Charge (conditions.charges_reaching: its part of the flow by what it
#   asks) gains 20% of Damage as Extra Cold: DamageGainAsCold BASE 20 x that share on the main skill (its Buried Blades
#   are scored from its hit where the preview models them, so they follow);
# - Chilled Ground: one ground (6 s, 1.4 m growing 50% a second to 3x: 3.27 m on average over its life, MEDIUM-LOW) at
#   each Buried Blade a charged use Triggers, the Blade taken to land at the boss (the aimed fissure's end / the hit
#   target; LOW, as the other grounds made at the boss), the boss walking out of it by conditions.ground_stay. Blades a
#   use: 1 for a skill that creates them itself (several Blades of one use overlap: one ground, LOW), Blade Eruption's
#   5% a Hit for a skill it gives them to (its 0.15 s interval not read: LOW).
# Not counted (named): the Buried Blade skill's own Quench gain where it is scored apart from its trigger (Blade
# Eruption's Blades are not scored yet), Frenzy-consumed lines of other kinds (models.frenzy_consumed_10_mods reads the
# tree's), the ground's Chill magnitude (the default Chill, as every Chilled Ground source).
QUENCH = "Quench"
BLADE_ERUPTION = "Blade Eruption"
QUENCH_GAIN_STAT = "support_buried_blade_%_damage_to_gain_as_cold_when_consuming_frenzy_charges_for_chilled_ground"
QUENCH_GAIN_10 = 20.0
QUENCH_SECONDS = 6.0
QUENCH_RADIUS, QUENCH_GROWTH, QUENCH_GROWTH_MAX = 1.4, 0.5, 2.0  # (m; +50% a second; up to +200%)
BLADE_ERUPTION_CHANCE = 0.05  # (support_trigger_buried_blade_on_hit_% 5)
QUENCH_ENTRY = "model-gemr1-quench"


def quench_mean_radius(seconds: float = QUENCH_SECONDS) -> float:
    """The ground's radius averaged over its life: 1.4 m x (1 + 0.5 t), capped at 3x (t = 4 s), then flat."""
    if seconds <= 0:
        return QUENCH_RADIUS
    grow = min(seconds, QUENCH_GROWTH_MAX / QUENCH_GROWTH)
    area = QUENCH_RADIUS * (grow + QUENCH_GROWTH * grow * grow / 2) + QUENCH_RADIUS * (1 + QUENCH_GROWTH_MAX) * (
        seconds - grow)
    return area / seconds


def eruption_supports(types) -> bool:
    """Blade Eruption's 1.0 types: Melee AND Hit, not proxy / Triggered / Persistent / Aura / already making Blades."""
    types = set(types or ())
    return {"Melee", "Hit"} <= types and not types & {"UsedByProxy", "Triggered", "Persistent", "Aura",
                                                       "CreatesBuriedBlades"}


def quench_skills(groups: list[dict], gem_types: dict) -> dict[str, float]:
    """{triggering skill an enabled Quench supports: Buried Blades a use} over the enabled groups (`gem_types`: name ->
    its skill types). A skill making Blades itself: 1; one Blade Eruption gives them to: its 5% a Hit; a skill already
    consuming Frenzy Charges is excluded (Quench's excludeSkillTypes)."""
    found: dict[str, float] = {}
    if not rules10.on():
        return found
    for g in groups or []:
        if g.get("enabled") is False:
            continue
        names = [n["name"] for n in g.get("gems") or [] if n.get("enabled", True)]
        if QUENCH not in names:
            continue
        eruption = BLADE_ERUPTION in names
        for n in names:
            types = set(gem_types.get(n) or ())
            if "SkillConsumesFrenzyChargesOnUse" in types or n in (QUENCH, BLADE_ERUPTION):
                continue
            if "CreatesBuriedBlades" in types:
                found[n] = max(found.get(n, 0.0), 1.0)
            elif eruption and eruption_supports(types):
                found[n] = max(found.get(n, 0.0), BLADE_ERUPTION_CHANCE)
    return found


def quench_ground_rate(charged: dict[str, tuple[float, str]], blades: dict[str, float]) -> tuple[float, str]:
    """(Quench grounds made a second, how) from each supported skill's charged uses a second and its Blades a use."""
    rate, parts = 0.0, []
    for name, (uses, how) in charged.items():
        made = uses * min(1.0, blades.get(name, 0.0))
        if made > 0:
            rate += made
            parts.append(f"{name}: {uses:.2f} charged uses/s x {min(1.0, blades.get(name, 0.0)):g} Blades a use ({how})")
    return rate, "; ".join(parts)


def quench_10(main, found: float, asks: float, how: str, pct: float,
              forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the main skill's Quench Cold gain at the share of its uses that consume a Frenzy Charge."""
    from builder.search import models
    if main is None or QUENCH_ENTRY in forbidden:
        return [], []
    share = max(0.0, min(1.0, found / asks)) if asks > 0 else 0.0
    gain = round(pct * share, 4)
    mods = [models.raw_mod("DamageGainAsCold", "BASE", gain, skill=main.name, tag=QUENCH_ENTRY)] if gain > 0 else []
    return mods, [{
        "label": f"{main.name}: Quench's Cold on Frenzy-Charged uses*", "value": f"+{gain:.3g}% as Extra Cold",
        "entry": QUENCH_ENTRY, "confidence": "MEDIUM (every use taken to try to consume one)",
        "basis": (f"Quench (1.0): {main.name} consumes a Frenzy Charge if able on each use and then Gains {pct:g}% of "
                  f"Damage as Extra Cold: {share:.0%} of its uses find one ({how or 'no Frenzy Charge source'}), so "
                  f"+{gain:.3g}% on average. Its spends join the build's Frenzy consumers (fewer Frenzy Charges held)"),
        "play": (f"Quench: feed {main.name} Frenzy Charges (a Frenzy source in the build): without one +0, with one on "
                 f"every use +{pct:g}% as Cold")}]


def quench_for(assumptions, main, group: dict | None, main_types: set[str],
               forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """Assumptions' hook: Quench in the main group supporting the main skill."""
    from builder.search import conditions
    if main is None or not rules10.on() or not group:
        return [], []
    build = assumptions.build
    blades = quench_skills([group], {main.name: main_types, **{
        n["name"]: set((build.ctx.gems.get(n["name"]) or {}).get("skillTypes") or []) for n in group.get("gems") or []
        if n["name"] != main.name}})
    if main.name not in blades:
        return [], []
    asks = number(((getattr(build, "charge_wanted", None) or {}).get("Frenzy") or {}).get(main.name))
    found, how = conditions.charges_reaching(build, "Frenzy", main.name)
    pct = QUENCH_GAIN_10
    for r in build.call("activeSkills", supportStats=[QUENCH_GAIN_STAT])["skills"]:
        if r.get("name") == main.name and r.get("group") == main.group:
            pct = number((r.get("supportStats") or {}).get(QUENCH_GAIN_STAT)) or pct
    return quench_10(main, found, asks, how, pct, forbidden)
