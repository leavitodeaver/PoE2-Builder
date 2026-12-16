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


# Spectral Staggershot and Spectral Twinshot (1.0 supports of gemFamily SpectralVolley; the overlay game-27404403 sup_dex.lua
# SupportSpectralStaggershotPlayer / SupportSpectralTwinshotPlayer; Bow or Spear Projectile Attacks you use yourself).
# Same stats as Spectral Volley's (models.spectral_volley_model, MECHB51 / PBEXPORT7), other values:
#   Staggershot: Spectral -30%, own 0, base_duration 2000 ms, 750 ms between shots, at most 10 stored;
#   Twinshot:    Spectral -30%, own -30%, base_duration 350 ms, 100 ms between shots, at most 1 stored.
# Texts: "Supported Skills generate Spectral Projectiles, which will linger and fire a short duration after no new
# Spectral Projectiles have been created. Spectral Projectiles have a delay between each shot fired" (Staggershot);
# "deal lower damage initially, but generate a Spectral Projectile which will linger and fire a short duration after no
# new Spectral Projectiles have been created" (Twinshot). Before this the search counted only their -30% (the ledger's
# stat-matched lines: supports-translated support-spectral-volley-own-projectiles on the own projectiles, supports-parts
# support-spectral-volley-spectral-damage on the "spectral" part), never the Spectral Projectiles (spectral_volley_model
# reads Spectral Volley only): Twinshot scored a pure 30% loss, Staggershot +0 (an UNDERCOUNT).
# Model, as Spectral Volley's (one stored a use, fired in volleys every wait while attacking: RESEARCH41 R41-15 for Volley,
# taken for the family, MEDIUM-LOW), with two caps Volley never meets: Spectral Projectiles a second = min(uses a second
# (one stored a use), max / wait, 1 / delay between shots); each = one projectile of the attack (PoB's use over its
# projectile count: the lower reading) x the Spectral part's scale / the own projectiles' scale; all reaching the boss
# (aimed: MEDIUM). DPS MORE 1 + rate x that / (uses x projectiles x 1); hits a use 1 + rate / uses (HIT_CUT_PER_USE).
SPECTRAL_FAMILY = {"Spectral Staggershot": (10.0, 2.0, 0.75), "Spectral Twinshot": (1.0, 0.35, 0.10)}
SPECTRAL_FAMILY_STATS = ("support_spectral_arrows_maximum_spectral_arrows", "support_spectral_arrows_base_duration_ms",
                         "support_spectral_arrows_delay_between_projectiles_ms")
SPECTRAL_FAMILY_ENTRY = "model-gemr1-spectral-family"


def spectral_family_rate(speed: float, most: float, wait: float, delay: float) -> tuple[float, str]:
    """(Spectral Projectiles fired a second, which cap binds)."""
    caps = {"one stored a use": speed, f"{most:g} stored every {wait:g} s": most / wait if wait > 0 else speed,
            f"one every {delay:g} s when firing": 1.0 / delay if delay > 0 else speed}
    which = min(caps, key=caps.get)
    return max(0.0, caps[which]), which


def spectral_family_model(main, supports: list[str], stats: dict,
                          forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """The Spectral Projectiles of Spectral Staggershot / Twinshot on the main attack (see above). `stats` the main
    skill's PoB output (Speed, TotalDPS, ProjectileCount)."""
    from builder.search import models
    name = next((s for s in supports if s in SPECTRAL_FAMILY), None)
    if (main is None or name is None or not rules10.on() or SPECTRAL_FAMILY_ENTRY in forbidden
            or not getattr(main, "attack", False) or models.SPECTRAL_VOLLEY in supports):
        return [], []
    speed, total = number(stats.get("Speed")), number(stats.get("TotalDPS"))
    projectiles = max(number(stats.get("ProjectileCount")) or 1.0, 1.0)
    if speed <= 0 or total <= 0:
        return [], []
    gem_stats = main.support_stats or {}
    most, wait_s, delay_s = (number(gem_stats[k]) if gem_stats.get(k) is not None else None
                             for k in SPECTRAL_FAMILY_STATS)
    d_most, d_wait, d_delay = SPECTRAL_FAMILY[name]
    most = most or d_most
    wait = (wait_s / 1000) if wait_s else d_wait
    delay = (delay_s / 1000) if delay_s else d_delay
    own = number(gem_stats[models.SPECTRAL_OWN_STAT]) if gem_stats.get(models.SPECTRAL_OWN_STAT) is not None else 0.0
    more_stat = (number(gem_stats[models.SPECTRAL_MORE_STAT]) if gem_stats.get(models.SPECTRAL_MORE_STAT) is not None
                 else -30.0)
    scale, part_notes = models.support_part_scale(main, "spectral")
    more = scale.get("Damage", 1.0 + more_stat / 100.0)
    strength = more / max(1.0 + own / 100.0, 1e-6)  # (a Spectral Projectile over one of the attack's, as PoB scores it)
    rate, cap = spectral_family_rate(speed, most, wait, delay)
    head = 1.0 + rate * strength / (speed * projectiles)
    literal = most / (wait + most / speed + max(0.0, most - 1) * delay)  # (R41-15's other reading: fill, wait, fire)
    row = 1.0 + min(rate, literal) * strength / (speed * projectiles)
    return [models.with_per_use(models.raw_mod("DPS", "MORE", round(100 * (head - 1), 4), main.name,
                                               tag=SPECTRAL_FAMILY_ENTRY), 1.0 + rate / speed)], [{
        "label": f"{main.name}: {name}'s Spectral Projectiles*", "value": f"x{head:.3f}", "confidence": "MEDIUM-LOW",
        "entry": SPECTRAL_FAMILY_ENTRY,
        "basis": (f"PoB counts none of them (the attack's own projectiles at {100 + own:g}% are counted). {name} (1.0): "
                  f"one stored a use, at most {most:g}, fired {wait:g} s after the last was made, {delay:g} s apart: "
                  f"{rate:.2f} a second ({cap} binds; Spectral Volley's volley-every-wait reading, RESEARCH41 R41-15, "
                  f"taken for the family), each {strength:.2f}x one of the attack's {projectiles:g} projectiles (PoB's "
                  f"use split over them, the lower reading; all reaching the boss, MEDIUM): x{head:.3f}. Row: the store "
                  f"filling, then the wait, then the shots ({literal:.2f} a second at most): x{row:.3f}"),
        "play": f"Keep attacking with {main.name}: its Spectral Projectiles fire {wait:g} s after the last one made."
    }] + part_notes
