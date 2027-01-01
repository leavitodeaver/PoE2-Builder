"""1.0 gem models of the GEM lane's GEMR1 (R10; PLAN_R10 rule 4: new 1.0 mechanics in a module of one's own).

Each is on only under the 1.0 rules (builder.rules10.on()).
"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass

from builder import rules10
from builder.search import mana_curve
from builder.search import live_stats  # (REL10: numbers read from the newest export, 1.0.1)
from builder.search.models import entry_count, number
from builder.search.traced import steps as whole_steps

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
# (U608) "fired in volleys every wait while attacking" was R41-15's reading; the game's sentence holds the store back while
# uses come closer together than the wait: models.spectral_fire (Staggershot at 0.75 uses a second x1.42, not x1.70;
# Twinshot one a use up to 1 / 0.35 s = 2.9 uses a second, then one every d + 0.35 s).
SPECTRAL_FAMILY_STATS = ("support_spectral_arrows_maximum_spectral_arrows", "support_spectral_arrows_base_duration_ms",
                         "support_spectral_arrows_delay_between_projectiles_ms")  # (models' own: asked for by U609)
SPECTRAL_FAMILY_ENTRY = "model-gemr1-spectral-family"


def spectral_family_rate(speed: float, most: float, wait: float, delay: float) -> tuple[float, str]:
    """(Spectral Projectiles fired a second, which cap binds)."""
    from builder.search import models
    if models.SPECTRAL_STORE:  # (U608)
        volleys, each, how = models.spectral_fire(speed, most, wait, delay)
        return volleys * each, how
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
    if most is None and wait_s is None and delay_s is None:  # (AUDIT97 A67-334) PoB doesn't support the main with it
        return [], []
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
    said = (f"Spectral Volley's volley-every-wait reading, RESEARCH41 R41-15, taken for the family",
            f"Row: the store filling, then the wait, then the shots ({literal:.2f} a second at most): x{row:.3f}")
    if models.SPECTRAL_STORE:  # (U608)
        most_a_second = min(speed, most / wait if wait > 0 else speed, 1.0 / delay if delay > 0 else speed)
        said = ("the game: they fire once none was made for the wait; a full store makes no new one, UNVERIFIED",
                f"Rows: a volley every wait whatever you do (RESEARCH41 R41-15's reading) "
                f"x{1.0 + most_a_second * strength / (speed * projectiles):.3f}; a new one taking the oldest's place: nothing "
                f"fires while your uses come closer together than the wait, the best pattern of uses and pauses "
                f"x{models.spectral_pauses(speed, most, wait, strength, projectiles):.3f}")
    return [models.with_per_use(models.raw_mod("DPS", "MORE", round(100 * (head - 1), 4), main.name,
                                               tag=SPECTRAL_FAMILY_ENTRY), 1.0 + rate / speed)], [{
        "label": f"{main.name}: {name}'s Spectral Projectiles*", "value": f"x{head:.3f}", "confidence": "MEDIUM-LOW",
        "entry": SPECTRAL_FAMILY_ENTRY,
        "basis": (f"PoB counts none of them (the attack's own projectiles at {100 + own:g}% are counted). {name} (1.0): "
                  f"one stored a use, at most {most:g}, fired {wait:g} s after the last was made, {delay:g} s apart: "
                  f"{rate:.2f} a second ({cap}{'' if models.SPECTRAL_STORE else ' binds'}; {said[0]}), "
                  f"each {strength:.2f}x one of the attack's {projectiles:g} projectiles (PoB's "
                  f"use split over them, the lower reading; all reaching the boss, MEDIUM): x{head:.3f}. {said[1]}"),
        "play": f"Keep attacking with {main.name}: its Spectral Projectiles fire {wait:g} s after the last one made."
    }] + part_notes


# Stunforged (1.0 support; the overlay game-27404403 sup_str.lua SupportStunforgedPlayer, gemFamily Stunforged; Strikes):
# "Supports Strikes you use yourself, causing enemies Heavily Stunned by those Strikes to grant Forged in Flame when
# Struck"; support_stunforged_gain_X_forged_in_flame_on_striking_anvil_enemy 1 / _rare_ 2 / _unique_ 3, at most one gain
# each support_stunforged_forged_in_flame_base_gain_cooldown_ms 500. KeywordPopups ForgedInFlame: "Each time you use a
# Slam Skill, expend 1 Forged in Flame to Gain 25% of damage as Extra Fire Damage for that Slam. Maximum of 10 stacks."
# PoB maps none of its stats (checked: vendor SkillStatMap.lua / Modules grep stunforged / forged_in_flame: none) and
# nothing in builder/ read Forged in Flame before (checked: grep forged_in_flame / "Forged in Flame").
# No skill is both a Strike and a Slam (checked: every 1.0 overlay act_*.lua skill whose skillTypes hold Strike: none
# holds Slam), so the payoff is always another skill's: the main Slam with Stunforged on a side Strike is modelled; a
# main Strike with it pays the side Slams (not scored by this model: an UNDERCOUNT there, named in the note).
# Model (the build's own rates; no flat rate):
# - the boss's Heavy Stuns a second R (models.heavy_stun_rate, as Overpowering Fury reads it), the supported Strike
#   group's share of them by its share of the Stun fill (conditions.buildup_others' STUN_BY_GROUP against the main
#   skill's own fill, Thorns and the other groups': as frost_nexus_share, MEDIUM);
# - the "anvil" lasts while the boss is Heavily Stunned (taken: d = bosses.heavy_stun_seconds; UNVERIFIED how long it
#   lasts, MEDIUM-LOW); the supported Strike's hits in it: min(hits a second x d, d / 0.5 s) (the hit that stuns not
#   counted: the lower reading), each granting 3 on a Unique boss (the pinnacle presets are Unique);
# - (AUDIT97 A67-333, an OVERCOUNT fixed) "Maximum of 10 stacks": a stun's gains are capped at 10 + the Slam's uses in the
#   window (each spends one); the 0.5 s cooldown is the enemy's, so every Stunforged group's hits in the window share it
#   (their hits summed, then capped); only Strikes you use yourself (the support's text): a triggered or totem-used
#   Strike (activeSkills triggered / byTotem) gives none;
# - the main Slam spends one a use: the share of its uses with one = min(1, gains a second / its uses a second);
#   DamageGainAsFire BASE 25 x that share. Other Slams spending them not counted (an overcount where the build has
#   several, LOW, said). Molten Forge's Forged in Flame (the Smith of Kitava's) not read here.
STUNFORGED = "Stunforged"
FORGED_GAIN_PCT = 25.0  # (KeywordPopups ForgedInFlame)
STUNFORGED_UNIQUE, STUNFORGED_COOLDOWN = 3.0, 0.5
STUNFORGED_ENTRY = "model-gemr1-stunforged"


STUNFORGED_MAX = 10.0  # (KeywordPopups ForgedInFlame "Maximum of 10 stacks")


def forged_gains(stuns: float, share: float, hits: float, seconds: float, per: float = STUNFORGED_UNIQUE,
                 cooldown: float = STUNFORGED_COOLDOWN, spend: float = 0.0) -> float:
    """Forged in Flame gained a second: the stuns the Strikes land x their hits in each (the enemy's cooldown-capped) x
    per hit, a stun's gains capped at the 10 stacks + the Slam's uses in the window (`spend` a second)."""
    if stuns <= 0 or share <= 0 or hits <= 0 or seconds <= 0:
        return 0.0
    in_window = min(hits * seconds, seconds / cooldown if cooldown > 0 else hits * seconds)
    return stuns * min(1.0, share) * min(in_window * per, STUNFORGED_MAX + max(spend, 0.0) * seconds)


def stunforged_10(main, gains: float, uses: float, how: str, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    from builder.search import models
    if main is None or STUNFORGED_ENTRY in forbidden:
        return [], []
    share = max(0.0, min(1.0, gains / uses)) if uses > 0 else 0.0
    gain = round(FORGED_GAIN_PCT * share, 4)
    mods = [models.raw_mod("DamageGainAsFire", "BASE", gain, skill=main.name, tag=STUNFORGED_ENTRY)] if gain > 0 else []
    return mods, [{
        "label": f"{main.name}: Forged in Flame from Stunforged Strikes*", "value": f"+{gain:.3g}% as Extra Fire",
        "entry": STUNFORGED_ENTRY, "confidence": "MEDIUM-LOW (the anvil's length UNVERIFIED: the Heavy Stun's)",
        "basis": (f"Stunforged (1.0): the boss Heavily Stunned by the supported Strike grants Forged in Flame when "
                  f"Struck ({STUNFORGED_UNIQUE:g} on a Unique, once each {STUNFORGED_COOLDOWN:g} s); each {main.name} use "
                  f"expends one for {FORGED_GAIN_PCT:g}% of damage as Extra Fire (KeywordPopups ForgedInFlame): "
                  f"{how or 'no supported Strike Heavy Stuns the boss'}: {gains:.2f} gained a second over {uses:.2f} "
                  f"uses a second = {share:.0%} of uses. Other Slams spending them not counted (LOW)"),
        "play": (f"Heavy Stun the boss with the Stunforged Strike, keep Striking it while it's stunned, then Slam with "
                 f"{main.name}: without a stun +0, every use charged +{FORGED_GAIN_PCT:g}% as Fire")}]


def main_time_stats(build, raw: dict, main) -> dict:
    """(AUDIT98 A67-349) `raw` (PoB's plain stats) with "_main_share" (assumptions.main_time_share: the main's press
    scale x (1 - busy) x the cost cut), so a reader through models.at_main_share takes the main's hits only for the time
    the build spends on it, not through the time it spends on pressed side skills (whose hits side_rows counts). Without
    an objective (a stand-in build in a unit test): models.at_paid, the cost cut alone."""
    from builder.search import assumptions as _assumptions, models
    shared = _assumptions.with_main_share(build, raw, main)
    return shared if shared.get("_main_share") is not None else models.at_paid(build, raw)


# (the manager 16 Dec 07:10, from FIXUP2) the 1.0 Strike type reaches us under PoB's name MeleeSingleTarget (the 1.0
# overlay's Global.lua: Strike = 21, alias MeleeSingleTarget; FIXUP2's context.STRIKE_TYPES, fixup-2 5984a541f), so a
# test for "Strike" alone was never true; and an item- / form-granted Strike sits in ctx.any_gems, not ctx.gems.
STRIKE_TYPES = frozenset({"Strike", "MeleeSingleTarget"})


def is_strike(build, name: str) -> bool:
    """A Strike: the game's Strike type under either name (STRIKE_TYPES) or the gem tag "strike", read from ctx.gems,
    then ctx.any_gems (preview.master_at_arms reads the tag the same way; FIXUP2's context.is_strike the same rule)."""
    ctx = getattr(build, "ctx", None)
    gem = (getattr(ctx, "gems", None) or {}).get(name) or (getattr(ctx, "any_gems", None) or {}).get(name) or {}
    tags = gem.get("tags") or []
    tags = {str(t).lower() for t in (tags if isinstance(tags, (list, tuple, set)) else list(tags))}
    return bool(STRIKE_TYPES & set(gem.get("skillTypes") or [])) or "strike" in tags


def stunforged_for(assumptions, main, main_types: set[str], forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """Assumptions' hook: a main Slam, Stunforged on a side Strike group."""
    from builder.search import bosses, conditions, models
    if main is None or not rules10.on() or "Slam" not in main_types:
        return [], []
    build = assumptions.build
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False and g["index"] != main.group]
    try:  # (A67-333) Strikes you use yourself: not triggered, not by a totem
        rows = build.call("activeSkills")
        rows = rows.get("skills", rows) if isinstance(rows, dict) else rows
    except Exception:  # (a stand-in build in a unit test)
        rows = []
    not_yours = {(r.get("group"), r.get("name")) for r in rows or [] if r.get("triggered") or r.get("byTotem")}
    strikes = {}
    for g in groups:
        names = [n["name"] for n in g.get("gems") or [] if n.get("enabled", True)]
        found = [n for n in names if is_strike(build, n) and (g["index"], n) not in not_yours] if STUNFORGED in names else []
        if found:
            strikes[g["index"]] = found[0]
    if not strikes:
        return [], []
    st = {**main_time_stats(build, build.call("stats", fields=models.MODEL_FIELDS), main),  # (A67-349)
          **models.dazed_stats(build)}
    if "_buildup_others" not in st and getattr(build, "buildup_others", None):
        st["_buildup_others"] = dict(build.buildup_others)
    stuns, _ = models.heavy_stun_rate(st)
    seconds, _ = bosses.heavy_stun_seconds(st)
    main_st = models.at_main_share(st)
    own = (number(main_st.get("HeavyStunBuildupAvg")) / 100 * models.stun_uncold(main_st)
           * models.hits_per_second(main_st))
    total = own + models.thorns_fill(st, "HeavyStun") + models.others_fill(st, "HeavyStun")
    by_group = (st.get("_buildup_others") or {}).get(conditions.STUN_BY_GROUP) or {}
    share, hits, parts = 0.0, 0.0, []
    for index, name in strikes.items():
        h, fill = (number(x) for x in (by_group.get(index) or by_group.get(str(index)) or (0.0, 0.0)))
        s_ = fill / total if total > 0 else 0.0
        share, hits = share + s_, hits + h
        parts.append(f"{name} {s_:.0%} of the boss's Heavy Stun fill, {h:.2f} hits/s")
    held = st.get("_main_share")  # (its share of the player's time, the cost cap in it: as Meginord's Pride reads it)
    uses = number(st.get("Speed")) * (number(held) if held is not None else models.main_paid_cut(build))
    gains = forged_gains(stuns, share, hits, seconds, spend=uses)
    how = (f"{'; '.join(parts)}: {min(share, 1):.0%} of the boss's {stuns:.3f} Heavy Stuns/s ({seconds:.1f} s each), "
           f"their hits in each sharing the enemy's {STUNFORGED_COOLDOWN:g} s cooldown, at most "
           f"{STUNFORGED_MAX:g} + the Slam's uses in it a stun")
    return stunforged_10(main, gains, uses, how, forbidden)


# Molten Forge (GEMR17, 16 Dec 2026; the 1.0 mace gem, gemr16's Row 4 open list): the overlay game-27434897 act_str.lua
# MoltenForgeFallPlayer ("Forge Slam": cooldown 6 s, the Anvil falls 1 s later) and MoltenForgeAnvilPlayer ("Anvil":
# base_skill_effect_duration 10000, anvil_hit_limit 6 (+0.1 a quality point), base_number_of_anvils_allowed 1,
# anvil_grants_X_forged_in_flame_on_strike_hit 1; "Shockwave": 55-160% Attack damage, anvil_shockwave_cooldown_ms 300).
# Texts (molten_forge_statset_0 / _1, poe2db Molten_Forge read 16 Dec, the same lines): "Striking the Anvil creates a
# damaging shockwave, and builds up Forged in Flame on your Weapon"; "Anvil is destroyed after 6 Hits"; "Shockwave can be
# triggered once every 0.3 seconds"; "Gain 1 Forged in Flame when you Hit the Anvil with a Strike".
# Real PoB (POE2T31318): the Forge Slam is scored at its cooldown; the anvil skill is calculated on its Shockwave set but
# has no trigger rate (TotalDPS 0), so the shockwaves were never counted (an UNDERCOUNT), nor Forged in Flame. No reader
# of either before (checked 16 Dec: git grep molten forge / MoltenForge / anvil_ / Forged in Flame on gem-10, main,
# mech-r1, parse-3, items-17, roles-1, fixup-2, pbexport-8, rel-6, seedfix-1: only Stunforged's Forged in Flame above and
# preview's "not counted" line).
# Model (the build's own rates; a play strategy: the player who takes Molten Forge strikes the anvil, which falls at the
# boss):
# - anvils a second a = Molten Forge's own uses (the main skill's, else its group's rate: buried._uses);
# - an anvil lives L = min(10 s x its duration modifier, 1 / a) (Limit 1: the next one replaces it, LOW);
# - hits on the anvil a second r: the main skill's Attack uses at its share of the player's time (an Attack main other
#   than Molten Forge; one hit a use on the anvil, which lies under the boss, so an area / cleaving Hit takes both, LOW)
#   + each other group's Strike at its use rate (buried._uses); spells not counted (a Spell isn't a Strike);
#   (GEMR44: the "takes both" reading is a row now, ANVIL_IGNITED_GAIN's note below)
# - a hit makes a shockwave if 0.3 s have passed since the last: every k = ceil(0.3 r)-th hit; the anvil breaks at its
#   hit limit h, so a life makes min(h, r L) hits and ceil(that / k) shockwaves (anvil_shockwaves). (GEMR44: only a
#   Strike makes one, any Hit uses up h: the note below);
# - the shockwave's damage is its set's AverageDamage (PoB's setRates; hit chance in it), added as its own source
#   (models.added_input), only where Molten Forge's group is in Full DPS or is the main group;
# - Forged in Flame: each Strike hit on the anvil gains 1 (r's Strike part, no 0.3 s gate), at most h a life, so
#   G = a x min(h, r L) x (Strike share of r) a second; the main Slam's uses and the Forge Slam's (also a Slam) spend
#   them, so the main's charged share = min(1, G / (its uses + a)) (the Forge Slam's own +25% not counted: a small
#   UNDERCOUNT, named), less whatever Stunforged's model already claimed (they share the 10 stacks); DamageGainAsFire
#   BASE 25 x that share, as Stunforged's. The Ignited Anvil's 50% extra Fire not counted (UNDERCOUNT, named).
MOLTEN_FORGE = "Molten Forge"
MOLTEN_ANVIL_ID = "MoltenForgeAnvilPlayer"
MOLTEN_SHOCKWAVE_SET = "Shockwave"
MOLTEN_HIT_LIMIT_STAT = "anvil_hit_limit"
MOLTEN_HIT_LIMIT, MOLTEN_ANVIL_SECONDS, MOLTEN_GATE = 6.0, 10.0, 0.3
MOLTEN_SHOCKWAVE_ENTRY = "model-gemr17-molten-shockwave"
MOLTEN_FORGED_ENTRY = "model-gemr17-molten-forged"
# (GEMR31; RESEARCH125 B7(a), MEDIUM; MECHR26 row 216, the named UNDERCOUNT) The Ignited Anvil: the skill text "When
# Ignited, the shockwaves deal extra Fire Damage" (the Shockwave set: 50% of Physical gained as extra Fire while the Anvil
# is Ignited). Its ailment threshold IS in the data: MoltenForgeShockwavePlayer spawned_object_ailment_threshold
# (GrantedEffectStatSetsPerLevel of game 27464856, gem levels 1-40: ANVIL_THRESHOLD; poe2db the same stat).
# (GEMR32, AUDIT106 A67-440, two OVERCOUNTS fixed) The chance a main Hit Ignites it is PoB's own, read against the
# Anvil's threshold as Tempest Bell's builder is (MECHB67: useRates ailmentThreshold, a MORE on PoB's
# EnemyAilmentThreshold so CalcOffence's hit / threshold part moves and a flat 'chance to Ignite' line does NOT; GEMR31
# scaled the whole boss chance by boss / anvil threshold, which scaled the flat chance too). The Hit's damage is PoB's
# against the boss (the Anvil's own resistances unknown: LOW). Row: the chance against the boss (the lower side). Only
# the main's own Hits on the anvil read (side Strikes' Ignite not read: an UNDERCOUNT, named). The Anvil Ignited for
# PoB's IgniteDuration after each igniting Hit: the share of a life's shockwaves on an Ignited Anvil = 1 - exp(-c x r x
# D) (c the chance, r the main's hits a second on it, D the duration), the life's first shockwave never (the Hit that
# ignites it is the one that triggers it: the lower reading). (GEMR32) The extra a shockwave: the Shockwave set's own
# AverageDamage once more with 50% of Physical as extra Fire (setRates gainAs, PoB's SkillPhysicalDamageGainAsFire,
# MECHB67's hook) less its AverageDamage: the set's own 30% Physical-to-Fire conversion and the boss's Fire mitigation
# are PoB's (GEMR31 took the MAIN skill's Physical share: ~x1.43 high on an unconverted Strike).
ANVIL_THRESHOLD = (18, 32, 54, 82, 120, 167, 230, 312, 416, 550, 719, 933, 1204, 1543, 1970, 2508, 3181, 4016, 5059, 6357,
                   6627, 7186, 8189, 9431, 10967, 12867, 15206, 18100, 21657, 26040, 30988, 36876, 43882, 52219, 62141,
                   73948, 87998, 104717, 124613, 148290)
ANVIL_IGNITED_GAIN = 0.50
# (GEMR44; AUDIT107 A67-519, a plausible OVERCOUNT) WHICH HITS STRIKE THE ANVIL. Two readings of GEMR17's are replaced:
# (b) SETTLED by the game's text (27491293; poe2db the same words, 22 Dec): only a STRIKE makes a shockwave: ActiveSkills
#   molten_forge_fall "[Strike|Striking] the Anvil creates a damaging shockwave" with KeywordPopups Strike "[Slam] attacks
#   do not count as Strikes" (the Bell's own text differs: it "can be [Hit] by your skills, creating a damaging
#   shockwave"). Any Hit on it uses up its limit ("Anvil is destroyed after {0} Hits", against "when you Hit the Anvil
#   with a Strike" for Forged in Flame), so a Slam beside it breaks it sooner and makes none. GEMR17 gave every Attack
#   Hit a shockwave: now a row.
# (a) NOT SETTLED: does a Strike aimed at the boss also hit an anvil beside it? No text says so (KeywordPopups Strike:
#   "directly hits with weapons or body parts"; only MeleeSplash, a support's, gives "an additional Hit to other enemies
#   around"). Most Strikes have the Area type, but Tempest Flurry, Armour Breaker, Perfect Strike, Spinning Inferno and
#   the basic Strikes carry no radius (checked: their 1.0 overlay stat sets), so the data can't say whether the swing
#   reaches it. Video: none read (YouTube asked for a bot check, 22 Dec). The Bell's twin question is LOW-MEDIUM "yes for
#   an Area Strike" from two player sources (R55-2). So (the manager, 22 Dec) the LOWER reading is the headline: a Strike
#   hits what it is aimed at. The anvil can be aimed at (ToggleSpawnedObjectTargetable_DefaultOn), so this is a play,
#   not a zero: the Strikes worth aiming at it are (aimed_at_anvil), each losing its hit on the boss (`loss`) for a
#   shockwave and, before a main Slam, a Forged in Flame. Rows: an Area Strike aimed at the boss hits both (the Bell's
#   reading); every Attack Hit makes a shockwave (GEMR17's).
# (GEMR42; MECHR58's coverage row #8, an OVERCOUNT fixed) "cannot damage a Bell or an Anvil": the 1.0 overlay's flag stat
# cannot_damage_bell_or_anvil sits in the stat sets of Tempest Bell (all three sets), Molten Forge's Forge Slam / Anvil /
# Shockwave, Forge of the Molten One with its Flare and Eruption, Brinerot Arc, Tempest of the Snowy Peaks and its Ice
# Burst (checked: grep of game-27491293 Data/Skills/*.lua, 14 sites in act_int / act_str / other.lua, 21 Dec; the
# vendored 0.5 PoB has no such stat, so over 0.5 data nothing is screened). A hitter is screened by its OWN stats as
# PoB builds them (activeSkills levelStats, every stat set merged), never by a name list, so a new carrier follows.
# Second source: MECHR58's own grep of the same game build (GEM13.txt, 21 Dec ~15:30) lists the same skills. Whether a
# SUPPORT could grant the stat: no support carries it in that build (the same grep: no sup_*.lua hit).
CANNOT_HIT_BELL_OR_ANVIL = "cannot_damage_bell_or_anvil"


def cannot_hit_bell_or_anvil(build, names) -> set[str]:
    """(GEMR42) The names among `names` whose own skill stats (PoB's activeSkills levelStats) carry
    cannot_damage_bell_or_anvil: their Hits never strike a Tempest Bell or Molten Forge's anvil."""
    names = [n for n in dict.fromkeys(names) if n]
    if not names:
        return set()
    try:
        rows = build.call("activeSkills", levelStats=names)
        rows = rows.get("skills", rows) if isinstance(rows, dict) else rows
    except Exception:  # (a stand-in build in a unit test)
        return set()
    return {str(r.get("name")) for r in rows or [] if r.get("name") in names
            and number((r.get("levelStats") or {}).get(CANNOT_HIT_BELL_OR_ANVIL)) > 0}


def anvil_threshold(gem_level: int) -> float:
    """(GEMR31) The Anvil's ailment threshold at Molten Forge's gem level (1-40, clamped)."""
    return float(ANVIL_THRESHOLD[min(max(int(gem_level), 1), len(ANVIL_THRESHOLD)) - 1])


def anvil_ignited_share(chance: float, hits: float, duration: float, waves: float) -> float:
    """(GEMR31) The share of a life's `waves` shockwaves made while the Anvil is Ignited (the first never)."""
    if chance <= 0 or hits <= 0 or duration <= 0 or waves <= 1:
        return 0.0
    return (1 - math.exp(-chance * hits * duration)) * (waves - 1) / waves


def anvil_shockwaves(hit_rate: float, life: float, limit: float, gate: float = MOLTEN_GATE) -> tuple[float, float]:
    """(shockwaves, hits) one anvil takes: min(limit, hit_rate x life) hits, a shockwave on the first and then on every
    k-th hit, k = the hits in one gate (a hit inside the gate after the last shockwave makes none)."""
    if hit_rate <= 0 or life <= 0 or limit <= 0:
        return 0.0, 0.0
    hits = min(limit, hit_rate * life)
    k = max(1, math.ceil(gate * hit_rate - 1e-9))
    waves = math.ceil(hits / k - 1e-9) if hits >= 1 else hits
    return float(min(waves, hits)), hits


@dataclass(frozen=True)
class AnvilHitter:
    """(GEMR44) An Attack of the build near the anvil: its uses a second, whether it is a Strike / has the Area type, and
    what one use aimed at the anvil costs in damage on the boss."""

    name: str
    rate: float
    strike: bool
    area: bool = True
    loss: float = 0.0


def anvil_beside(hitters: list[AnvilHitter], life: float, limit: float,
                 any_hit: bool = False) -> tuple[float, float]:
    """(GEMR44) (shockwaves, Strike hits) one anvil takes where every one of `hitters`, aimed at the boss, hits it too:
    all of them use up its hit limit, the Strikes alone make shockwaves (`any_hit`: every Hit does, GEMR17's reading)."""
    rate = sum(h.rate for h in hitters)
    if rate <= 0:
        return 0.0, 0.0
    up = min(life, limit / rate)
    strike = sum(h.rate for h in hitters if h.strike)
    return anvil_shockwaves(rate if any_hit else strike, up, limit)[0], strike * up


def slams_on_anvil(hitters: list[AnvilHitter]) -> float:
    """(MECHR64, AUDIT108 A67-543, a small OVERCOUNT) the Hits a second the Area Attacks that aren't Strikes land on an anvil
    beside the boss they are aimed at: they make no shockwave and use up its hit limit. (Whether an Area STRIKE aimed at
    the boss reaches it is the open question above; a Slam's area is around where it lands.)"""
    return sum(h.rate for h in hitters if h.area and not h.strike and h.rate > 0)


def aimed_at_anvil(hitters: list[AnvilHitter], anvils: float, life: float, limit: float, wave: float,
                   flame: float, spend: float) -> tuple[AnvilHitter | None, float]:
    """(GEMR44) (the Strike worth aiming at the anvil, how many a life): the best of the build's Strikes, each giving a
    shockwave (`wave`) and, while the Slams still `spend` them, a Forged in Flame (worth `flame`), for its own hit on the
    boss (`loss`). One every MOLTEN_GATE s at most (each makes a shockwave). (None, 0) where none pays."""
    best, most, count = None, 0.0, 0.0
    slams = slams_on_anvil(hitters)
    for h in hitters:
        if not h.strike or h.rate <= 0 or life <= 0 or anvils <= 0:
            continue
        pace = min(h.rate, 1 / MOLTEN_GATE)
        top = pace * min(life, limit / (pace + slams))  # (MECHR64: broken sooner where the Slams hit it too)
        used = min(top, spend / anvils)  # (the Forged in Flame a life the Slams use up)
        for n in (top, used):
            worth = n * (wave - h.loss) + min(n, used) * flame
            if worth > most * (1 + 1e-9):
                best, most, count = h, worth, n
    return best, count


def molten_forge_model(anvils: float, life: float, limit: float, hitters: list[AnvilHitter], hit: float,
                       counted: bool, main_slam_uses: float, forge_is_main: bool, claimed: float = 0.0,
                       main_name: str = "", ignite: tuple | None = None, barred: tuple = (),
                       slam_use: float = 0.0) -> tuple[float, float, list[dict]]:
    """(shockwave DPS added net of the Strikes it takes off the boss, Forged in Flame share of the main Slam's uses,
    notes). `hitters`: the build's Attacks near the anvil; `hit`: one shockwave's AverageDamage; `counted`: Molten
    Forge's group is scored; `main_slam_uses`: the main skill's uses a second if it is a Slam (0 otherwise), `slam_use` its
    damage a use; `claimed`: the share Stunforged already took. `barred` (GEMR42): the names left out of `hitters` because
    their own stats say they can't damage a Bell or an Anvil (cannot_damage_bell_or_anvil), for the note. (GEMR44) The
    headline aims a Strike at the anvil only where that pays (aimed_at_anvil); the other readings are rows."""
    spend = main_slam_uses + (0.0 if forge_is_main else anvils)
    room = max(0.0, 1.0 - claimed) if main_slam_uses > 0 else 0.0
    wave = hit if counted else 0.0

    def charged(strike_hits: float) -> float:
        return max(0.0, min(room, anvils * strike_hits / spend)) if spend > 0 else 0.0

    flame = FORGED_GAIN_PCT / 100 * slam_use * (main_slam_uses / spend) if spend > 0 and room > 0 else 0.0
    aimed, n = aimed_at_anvil(hitters, anvils, life, limit, wave, flame, spend * room)
    added = anvils * n * (wave - aimed.loss) if aimed is not None else 0.0
    share = charged(n)
    slams = slams_on_anvil(hitters)
    near = [h for h in hitters if h.area]
    beside, beside_hits = anvil_beside(near, life, limit)
    every, every_hits = anvil_beside(hitters, life, limit, any_hit=True)
    # (GEMR31) the Ignited Anvil: ignite = (chance a main Hit ignites it, the main's hits a second on it, Ignite
    # duration, the extra damage of one shockwave on an Ignited Anvil (GEMR32: the set's own gainAs), the chance against
    # the boss, how). (GEMR44) In the headline the main's hits on it are the ones it aims there
    ig_text = "The Ignited Anvil: no Fire Hit of the main skill on it (0)"
    if ignite and counted:
        c, r_main, dur, extra, c_boss, ig_how = ignite
        extra = max(0.0, extra)
        r_aimed = n / life if aimed is not None and aimed.name == main_name and life > 0 else 0.0
        lit = anvil_ignited_share(c, r_aimed, dur, n)
        ig_added = anvils * n * extra * lit
        low = anvils * n * extra * anvil_ignited_share(c_boss, r_aimed, dur, n)
        ig_row = anvils * beside * extra * anvil_ignited_share(c, r_main, dur, beside)
        ig_text = (f"The Ignited Anvil (+{ANVIL_IGNITED_GAIN:.0%} of Physical as extra Fire): {ig_how}; {lit:.0%} of "
                   f"the shockwaves on an Ignited Anvil x +{extra:.1f} a shockwave (its own set with the gain, PoB): "
                   f"+{ig_added:.1f} DPS (row, at the chance against the boss {c_boss:.0%}: +{low:.1f}; row, the main "
                   f"skill hitting the boss and the anvil: +{ig_row:.1f})")
        added += ig_added
    who = "; ".join(f"{h.name} {h.rate:.2f}/s ({'Strike' if h.strike else 'not a Strike'}"
                    f"{'' if h.area else ', no Area'}, {h.loss:.1f} on the boss a use)" for h in hitters) or "none"
    if barred:  # (GEMR42)
        who += (f" ({', '.join(barred)} left out: {'its' if len(barred) == 1 else 'their'} own skill stats say "
                f"{'it' if len(barred) == 1 else 'they'} can't damage a Bell or an Anvil, cannot_damage_bell_or_anvil)")
    play_how = (f"{aimed.name} aimed at the anvil {n:.2f} times a life: a shockwave each ({wave:.1f}, its set's "
                f"AverageDamage) for {aimed.loss:.1f} less on the boss" if aimed is not None else
                "no Strike of the build gains by being aimed at the anvil instead of the boss: none")
    near_dps, every_dps = anvils * beside * wave, anvils * every * wave
    notes = [{
        "label": f"{MOLTEN_FORGE}: anvil shockwaves*", "value": f"{added:+.1f} DPS",
        "entry": MOLTEN_SHOCKWAVE_ENTRY, "confidence": "LOW (whether a Strike aimed at the boss reaches the anvil)",
        "basis": (f"{anvils:.3f} anvils/s, each up {life:.1f} s and broken after {limit:g} Hits; a shockwave from a "
                  f"Strike alone (the game's text; a Slam only uses up its Hits), at most every {MOLTEN_GATE:g} s. The "
                  f"build's Attacks: {who}. Headline, a Strike hits only what it is aimed at (LOW, the lower reading): "
                  f"{play_how}"
                  + (f" (your Slams at the boss use up its Hits too, {slams:.2f} a second)" if slams > 0 and aimed is not None
                     else "")
                  + ("" if counted else "; Molten Forge's group isn't in Full DPS, so its shockwaves aren't counted")
                  + f". Row, an Area Strike aimed at the boss hits the anvil beside it too (the Tempest Bell's reading, "
                    f"R55-2, LOW-MEDIUM): {beside:.2f} shockwaves a life, +{near_dps:.1f} DPS. Row, every Attack Hit "
                    f"makes one (before 22 Dec): +{every_dps:.1f} DPS. " + ig_text
                  + ". Side Strikes' Ignites on it not read (an UNDERCOUNT)"),
        "play": ((f"Drop the anvil at the boss and aim {aimed.name} at it {n:.1f} times before the next one: "
                  f"{added:+.1f} DPS" if aimed is not None else
                  "Drop the anvil at the boss and keep hitting the boss: aiming a Strike at the anvil loses more than its "
                  "shockwave gives") + f"; if your Strikes at the boss hit the anvil too: +{near_dps:.1f} DPS")}]
    gains = anvils * n
    if main_slam_uses > 0 or gains > 0:
        notes.append({
            "label": f"{main_name or 'Main Slam'}: Forged in Flame from Molten Forge's anvil*",
            "value": f"+{FORGED_GAIN_PCT * share:.3g}% as Extra Fire", "entry": MOLTEN_FORGED_ENTRY,
            "confidence": "LOW (as the shockwaves)",
            "basis": (f"each Strike Hit on the anvil gains 1 Forged in Flame (at most {limit:g} a life): {gains:.2f} "
                      f"a second; spent one a Slam use by {main_name or 'no main Slam'} ({main_slam_uses:.2f}/s)"
                      + ("" if forge_is_main else f" and the Forge Slam ({anvils:.3f}/s)")
                      + f": {share:.0%} of the main's uses charged (+{FORGED_GAIN_PCT:g}% of damage as Extra Fire)"
                      + (f", after Stunforged's {claimed:.0%}" if claimed > 0 else "")
                      + f". Row, an Area Strike at the boss hits the anvil too: {charged(beside_hits):.0%}; row, every "
                        f"Strike does: {charged(every_hits):.0%}"
                      + ". The Forge Slam's own charged uses not counted (an UNDERCOUNT)"),
            "play": "Aim a Strike at the anvil, then Slam: without a Strike +0"})
    return added, share, notes


MAIN_USE_FIELDS = ("Speed", "CombinedDPS", "ShowAverage", "TotalDPS", "AverageDamage", "TotalDotDPS", "CullMultiplier",
                   "ReservationDpsMultiplier", "LedgerNoHit", "LedgerUseShare")


def combo_strike_loss(build, groups: list[dict], name: str, main_dps: float) -> float:
    """(GEMR44) What one Strike of the Combo builder `name` costs when it builds no Combo: `main_dps` (the main skill's
    damage a second in its Combo rotation, at the full pace) x the Strike's time, 1 / PoB's speed for it."""
    index = next((g["index"] for g in groups if any(n.get("name") == name for n in g.get("gems") or [])), None)
    rows = build.call("useRates", indices=[index])["rates"] if index is not None else []
    speed = number(next((r for r in rows if r.get("name") == name), rows[0] if rows else {}).get("speed"))
    return max(0.0, main_dps) / speed if speed > 0 else 0.0


def molten_forge_for(assumptions, main, main_types: set[str], prior_mods: list[dict],
                     forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """Assumptions' hook: Molten Forge's shockwaves and Forged in Flame (molten_forge_model). `prior_mods`: the mods so
    far, for Stunforged's claimed share."""
    from builder.preview import buried
    from builder.search import models, objective
    from builder.search.assumptions import main_press_share, skill_types_of
    if main is None or not rules10.on():
        return [], []
    build = assumptions.build
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    group = next((g for g in groups if any(s.get("id") == MOLTEN_ANVIL_ID for s in g.get("skills") or [])), None)
    if group is None:
        return [], []
    forge_is_main = main.name == MOLTEN_FORGE and group["index"] == main.group
    st = {**main_time_stats(build, build.call("stats", fields=models.MODEL_FIELDS), main), **models.dazed_stats(build)}
    anvils, _, _ = buried._uses(build, main, st, MOLTEN_FORGE)
    if anvils <= 0:
        return [], []
    position = next(i for i, s in enumerate(group["skills"], start=1) if s.get("id") == MOLTEN_ANVIL_ID)
    sets = build.call("setRates", index=group["index"], active=position).get("sets") or []
    wave = next((x for x in sets if x.get("label") == MOLTEN_SHOCKWAVE_SET), {})
    row = next(iter(build.call("useRates", indices=[group["index"]], actives=[position])["rates"]), None) or {}
    raw = build.call("activeSkills", levelStats=[MOLTEN_FORGE])["skills"]
    anvil = next((s for s in raw if s.get("skillId") == MOLTEN_ANVIL_ID and not s.get("disabled")), {})
    limit = number((anvil.get("levelStats") or {}).get(MOLTEN_HIT_LIMIT_STAT)) or MOLTEN_HIT_LIMIT
    life = min(MOLTEN_ANVIL_SECONDS * (number(row.get("durationMod")) or 1.0), 1.0 / anvils)
    hitters: list[AnvilHitter] = []
    # (GEMR44) what one use aimed at the anvil costs on the boss: the main's own damage a use (PoB's, at the uses its cost
    # and Combo cuts leave); a side Strike's, where its group is in Full DPS
    read = build.call("stats", fields=list(MAIN_USE_FIELDS))
    uses_now = number(read.get("Speed")) * objective.use_share(read)
    main_use = objective.per_second(read) / uses_now if uses_now > 0 else 0.0
    scored = {gem.get("name"): g["index"] for g in reversed(groups) if g.get("fullDPS") for gem in g.get("gems") or []
              if not gem.get("support")}

    def area(name: str) -> bool:
        return "Area" in skill_types_of(build.ctx, name)

    def side_loss(name: str) -> float:
        if name not in scored:
            return 0.0
        rows = build.call("useRates", indices=[scored[name]])["rates"]
        got = next((r for r in rows if r.get("name") == name), rows[0] if rows else {})
        return number(got.get("TotalDPS")) / number(got.get("speed")) if number(got.get("speed")) > 0 else 0.0

    # (GEMR42, an OVERCOUNT fixed) a hitter whose own stats carry cannot_damage_bell_or_anvil (Tempest Bell, ...) is left
    # out: read from the skills' own stats, not a list (cannot_hit_bell_or_anvil)
    side = [gem.get("name") for g in groups if g["index"] != main.group for gem in g.get("gems") or []
            if not gem.get("support") and gem.get("enabled", True) and gem.get("name") != MOLTEN_FORGE
            and is_strike(build, gem.get("name"))]
    asked = ([main.name] if not forge_is_main and "Attack" in main_types else []) + side
    barred_set = cannot_hit_bell_or_anvil(build, asked)
    barred = tuple(n for n in dict.fromkeys(asked) if n in barred_set)
    if not forge_is_main and "Attack" in main_types and main.name not in barred_set:
        uses = number(models.at_main_share(st).get("Speed"))
        if uses > 0:
            hitters.append(AnvilHitter(main.name, uses, is_strike(build, main.name), "Area" in main_types, main_use))
    # (GEMR43, GEMR42's open UNDERCOUNT; real PoB POE2T36341: a Tempest Bell main's Tempest Flurry read 0 uses, no press
    # rate) the main skill's Combo builder strikes at build.combo_feed's rate (assumptions.COMBO_FEED's note: its Strikes
    # for the time the main's uses leave), read a round behind as the Glory readers read it (conditions.glory_rows): it
    # replaces the builder's own press reading, as there
    feed = getattr(build, "combo_feed", None)
    for name in dict.fromkeys(side):
        if name in barred_set:
            continue
        # (ROLES18, A67-566: a builder that needs Glory is read at its own presses, below; its feed holds a Sand Disk's hits)
        if (feed and feed[0] == name and number(feed[1]) > 0
                and name not in (getattr(build, "glory_pays", None) or {})):
            # (GEMR44) one of its Strikes at the anvil builds no Combo (KeywordPopups Combo: "when you Strike Enemies"):
            # the main's next use comes one Strike later, so it costs the main's damage in that time
            hitters.append(AnvilHitter(name, number(feed[1]), True, area(name), combo_strike_loss(
                build, groups, name, main_use * number(read.get("Speed"))
                * main_press_share(getattr(assumptions, "mods", None), main.name))))
            continue
        uses, _, _ = buried._uses(build, main, st, name)
        if uses > 0:
            hitters.append(AnvilHitter(name, uses, True, area(name), side_loss(name)))
    counted = bool(group.get("fullDPS")) or group["index"] == main.group
    slam_uses = number(st.get("Speed")) * (number(st.get("_main_share")) if st.get("_main_share") is not None
                                           else models.main_paid_cut(build)) if "Slam" in main_types else 0.0
    claimed = sum(number(m.get("value")) for m in prior_mods
                  if m.get("tag") == STUNFORGED_ENTRY and m.get("name") == "DamageGainAsFire") / FORGED_GAIN_PCT
    ignite = None
    main_hits = next((h.rate for h in hitters if h.name == main.name), 0.0)
    if main_hits > 0 and counted:
        from builder.search import missing6  # (U96: its alternate quality)

        gem_level = int(number(anvil.get("gemLevel")) or number(anvil.get("level")) or 20)
        anvil_t = anvil_threshold(gem_level)
        # (GEMR32, A67-440) PoB's own chance against the Anvil's threshold (MECHB67's useRates ailmentThreshold; the
        # bridge reads MainHand for an Attack) and, for the row, against the boss's
        rated = next(iter(build.call("useRates", indices=[main.group], ailmentThreshold=anvil_t)["rates"]), None) or {}
        got = rated.get("ailmentChances") or {}
        c = min(1.0, max(0.0, number(got.get("Ignite")) / 100))
        if c > 0:
            # (POE2T32081: an Attack's hit outputs are per hand in PoB, the top level holds none: MainHand.* then)
            ig = build.call("stats", fields=["IgniteChanceOnHit", "IgniteDuration", "MainHand.IgniteChanceOnHit"]) or {}
            c_boss = number(ig.get("IgniteChanceOnHit")) or number(ig.get("MainHand.IgniteChanceOnHit"))
            dur = number(got.get("IgniteDuration")) or number(ig.get("IgniteDuration")) or 4.0
            gained = build.call("setRates", index=group["index"], active=position,
                                gainAs={"label": MOLTEN_SHOCKWAVE_SET, "percent": 100 * ANVIL_IGNITED_GAIN + missing6.anvil_alternate(anvil),
                                        "types": ["Fire"]}).get("sets") or []
            wave_g = next((x for x in gained if x.get("label") == MOLTEN_SHOCKWAVE_SET), {})
            extra = number((wave_g.get("gainAs") or {}).get("Fire")) - number(wave_g.get("AverageDamage"))
            ignite = (c, main_hits, dur, extra, min(1.0, c_boss / 100),
                      f"{main.name} Ignites it at {c:.0%} a Hit (PoB, against the Anvil's {anvil_t:,.0f} threshold at "
                      f"gem level {gem_level}; {c_boss:.0f}% against the boss), {main_hits:.2f} Hits a second on it, "
                      f"Ignite {dur:.1f} s")
    added, share, notes = molten_forge_model(anvils, life, limit, hitters, number(wave.get("AverageDamage")), counted,
                                             slam_uses, forge_is_main, claimed, main.name, ignite, barred,
                                             main_use if slam_uses > 0 else 0.0)
    mods = []
    if added != 0 and MOLTEN_SHOCKWAVE_ENTRY not in forbidden:  # (GEMR44: below 0 where only Forged in Flame pays it)
        mods.append(models.added_input("MoltenForgeShockwave", added))
    gain = round(FORGED_GAIN_PCT * share, 4)
    if gain > 0 and MOLTEN_FORGED_ENTRY not in forbidden:
        mods.append(models.raw_mod("DamageGainAsFire", "BASE", gain, skill=main.name, tag=MOLTEN_FORGED_ENTRY))
    return mods, notes


# Viridi's Lead (1.0 Lineage support; the overlay game-27404403 sup_dex.lua SupportViridisLeadPlayer; Companion skills):
# "causing the Companion to gain Critical Hit Chance and Critical damage Bonus when you Critically Hit with an attack":
# minion_critical_strike_chance_+%_per_recent_attack_crit_up_to_cap 10 (cap 100) and
# minion_critical_strike_multiplier_+_per_recent_attack_crit_up_to_cap 5 (cap 50); gem_stat_descriptions: "Companions from
# Supported Skills have {0}% increased Critical Hit Chance for each time you've Critically Struck Recently with an
# Attack, up to {1}%" (and the Critical Bonus line). PoB maps none of the four (checked: vendor SkillStatMap.lua /
# Modules grep per_recent_attack_crit: none). Recently = 4 s (KeywordPopups Recently; models.RECENTLY).
# Model (the build's own crits; no flat rate): YOUR Attack crits a second (the main skill's, at its share of the fight,
# when it is your Attack; each other group's own Attack rows' crits, conditions.side_hit_rows; a minion's crits aren't
# yours, CRIT_RECENTLY's note) x 4 s = the mean count Recently n; the Companion group's minions gain CritChance INC
# min(100, 10 n) and CritMultiplier BASE min(50, 5 n) (the cap taken on the mean: a slight overcount where n is near the
# cap, LOW). On the supported group's minions alone (the bridge's group tag).
VIRIDI = "Viridi's Lead"
VIRIDI_STATS = ("minion_critical_strike_chance_+%_per_recent_attack_crit_up_to_cap",
                "minion_critical_strike_chance_+%_per_recent_attack_crit_cap",
                "minion_critical_strike_multiplier_+_per_recent_attack_crit_up_to_cap",
                "minion_critical_strike_multiplier_+_per_recent_attack_crit_cap")
VIRIDI_10 = (10.0, 100.0, 5.0, 50.0)
VIRIDI_ENTRY = "model-gemr1-viridis-lead"
MINION_TYPES = {"Minion", "CreatesMinion", "Companion"}


def attack_crits(main_attack_crits: float, side_rows, skill_types=None) -> tuple[float, str]:
    """(your Attack crits a second, how): the main's (given) + each of your side Attack rows' crits. `skill_types`:
    name -> the skill's types (a side row's own "types" are its damage types); None: the row's."""
    total, parts = max(0.0, main_attack_crits), []
    if main_attack_crits > 0:
        parts.append(f"the main skill {main_attack_crits:.2f}/s")
    for row in side_rows or ():
        types = set(skill_types(str(row.get("name") or "")) if skill_types else row.get("types") or ())
        if "Attack" not in types or types & MINION_TYPES or ":" in str(row.get("name") or ""):
            continue
        if (k := number(row.get("crits"))) > 0:
            total += k
            parts.append(f"{row.get('name')} {k:.2f}/s")
    return total, ", ".join(parts)


def viridi_10(name: str, group, crits: float, how: str, values=VIRIDI_10,
              forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    from builder.search import models
    if VIRIDI_ENTRY in forbidden:
        return [], []
    per_chance, cap_chance, per_bonus, cap_bonus = values
    n = max(0.0, crits) * models.RECENTLY
    chance, bonus = min(cap_chance, per_chance * n), min(cap_bonus, per_bonus * n)
    mods = []
    for stat, kind, value in (("CritChance", "INC", chance), ("CritMultiplier", "BASE", bonus)):
        if value > 0:
            mod = models.raw_mod(stat, kind, round(value, 4), tag=VIRIDI_ENTRY, minion=True)
            if group is not None:
                mod["group"] = group
            mods.append(mod)
    return mods, [{
        "label": f"{name}: Viridi's Lead from your Attack crits*",
        "value": f"+{chance:.3g}% increased Critical Hit Chance, +{bonus:.3g}% Critical Bonus", "entry": VIRIDI_ENTRY,
        "confidence": "MEDIUM (the cap on the mean count, LOW)",
        "basis": (f"Viridi's Lead (1.0): the Companion gains {per_chance:g}% increased Critical Hit Chance (up to "
                  f"{cap_chance:g}%) and +{per_bonus:g}% Critical Bonus (up to {cap_bonus:g}%) for each time you've "
                  f"Critically Hit with an Attack Recently (4 s): {crits:.2f} of your Attack crits a second "
                  f"({how or 'no Attack of yours crits'}) = {n:.2f} Recently on average. A minion's crits aren't yours"),
        "play": (f"Viridi's Lead: crit with your own Attacks beside {name}: without them +0; {cap_chance / per_chance:g} "
                 "crits in any 4 s fill it")}]


def viridi_for(assumptions, main, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """Assumptions' hook: every enabled group holding Viridi's Lead with a Companion skill."""
    from builder.search import models
    if not rules10.on():
        return [], []
    build = assumptions.build
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False
              and any(n["name"] == VIRIDI and n.get("enabled", True) for n in g.get("gems") or [])]
    if not groups:
        return [], []
    # (AUDIT97 A67-339 / AUDIT98 A67-349, OVERCOUNTS fixed) the main's uses at its share of the fight (main_time_stats:
    # the press scale, busy share and cost cut), and a totem's hits aren't yours (activeSkills byTotem, the groups
    # conditions' _own_side_hits leaves out)
    st = models.at_main_share(main_time_stats(build, build.call("stats", fields=models.MODEL_FIELDS), main))
    try:
        rows = build.call("activeSkills")
        rows = rows.get("skills", rows) if isinstance(rows, dict) else rows
    except Exception:  # (a stand-in build in a unit test)
        rows = []
    totems = {r.get("group") for r in rows or [] if not r.get("disabled") and r.get("byTotem")}
    main_crits = (models.crits_per_second(st) if main is not None and getattr(main, "attack", False)
                  and not getattr(main, "summon", None) and main.group not in totems else 0.0)
    from builder.search.context import skill_types_of
    side = [r for r in getattr(build, "side_rows", None) or [] if r.get("index") not in totems]
    crits, how = attack_crits(main_crits, side, lambda name: skill_types_of(build.ctx, name))
    mods, notes = [], []
    for g in groups:
        name = next((n["name"] for n in g.get("gems") or [] if n.get("enabled", True) and n["name"] != VIRIDI
                     and not (build.ctx.gems.get(n["name"]) or {}).get("support")), VIRIDI)
        m, n = viridi_10(name, g["index"], crits, how, VIRIDI_10, forbidden)
        mods, notes = mods + m, notes + n
    return mods, notes


# Ancestral Advantage (1.0 support; the overlay game-27404403 sup_str.lua SupportAncestralAdvantagePlayer; requireSkillTypes
# SkillConsumesParried): "Supports Skills which can Consume Parried, causing your next Strike or Slam after doing so to be
# Ancestrally Boosted": ancestral_advantage_ancestrally_boost_next_X_attacks_on_consuming_parried 1, _cooldown_ms 2000,
# _duration_ms 8000. PoB maps none (checked: vendor SkillStatMap.lua / Modules grep ancestral_advantage: none).
# Model (the build's own Parries; no flat rate): the supported main skill's Parried consumes a second = its hits a second
# x the share that find the boss Parried (models.parry_plan's box with consumes=True: the build's own Parry /
# Refutation; none: 0), at most one boost each 2 s; the boost waits up to 8 s for the next Strike or Slam, taken to be
# the main skill's next use when the main is a Strike or Slam (a Parry-consuming Strike: Fangs of Frost; MEDIUM: another
# Strike / Slam of the build used first would take it), so its Boosted share b = min(1, boosts / its uses). The boost
# (KeywordPopups AncestralBoost; models.ancestral_boost_model's 1.0 reading): a Strike gains two Ancestors at 50% less
# (ANCESTOR_HITS_BOSS of the two x 50% Damage MORE at b); another skill 30% more Damage and 25%
# increased Area at b. A main that is neither: 0, said. (MISSING10) The more is worked out beside the one the already
# boosted share a gives, k b / (1 + k a), so the two multiply to one boost a use, 1 + k (a + b) (a small OVERCOUNT).
# (AUDIT97 A67-340, an OVERCOUNT fixed) a use already Ancestrally Boosted by another source can't be boosted again: the
# Boosted share counts only the uses the build's other sources leave unboosted, b x (1 - a), a = the share they boost
# (advantage_already: the Kaom embodiment and PoB's own Ancestral Empowerment / Fist of War uptimes for a Slam; the
# Shapeshifted unique's every second Strike / Slam, taken as independent of the Parries: MEDIUM); (AUDIT98 A67-350) where
# models.ancestral_boost_model ran, its own boosted share instead (share_out), so the two read one value (the unique
# with Fist of War: 0.5 + 0.5 x Fist of War's share, not 0.5). And the gates
# ancestral_boost_model holds: "Triggered Skills cannot be Ancestrally Boosted" (KeywordPopups), a totem's use isn't
# yours, and a Strike with a usage condition gets no Ancestors (1.0.0 line 866): 0, said.
ADVANTAGE = "Ancestral Advantage"
ADVANTAGE_COOLDOWN = 2.0
ADVANTAGE_ENTRY = "model-gemr1-ancestral-advantage"


def advantage_already(stats: dict, texts, main_types: set[str], strike: bool, embodied: float = 0.0) -> float:
    """(A67-340) The share of the main's uses another source already Ancestrally Boosts (see above)."""
    from builder.search import models
    pob = 0.0
    if "Slam" in main_types:
        pob = max(number(stats.get(k)) for k in ("AncestralEmpowermentUptimeRatio",
                                                  "AncestralEmpowermentCombinedUptimeRatio", "FistOfWarUptimeRatio")) / 100
    every_second = "Shapeshift" in main_types and any(
        (models.SHAPESHIFT_EVERY_SECOND_STRIKE if strike else models.SHAPESHIFT_EVERY_SECOND_SLAM).search(t)
        for t in texts or ())
    other = max(min(1.0, pob), 0.5 if every_second else 0.0)
    embodied = max(0.0, min(1.0, embodied))
    return embodied + (1 - embodied) * other


def advantage_10(main, strike: bool, slam: bool, consumes: float, uses: float, how: str,
                 forbidden=frozenset(), already: float = 0.0, gate: str = "", share_out: dict | None = None
                 ) -> tuple[list[dict], list[dict]]:
    from builder.search import models
    if main is None or ADVANTAGE_ENTRY in forbidden:
        return [], []
    boosts = min(max(consumes, 0.0), 1.0 / ADVANTAGE_COOLDOWN)
    already = max(0.0, min(1.0, already))
    b = min(1.0, boosts / uses) * (1 - already) if uses > 0 and (strike or slam) and not gate else 0.0
    if share_out is not None:
        share_out["share"], share_out["new"] = already + b, b  # (MISSING10, A67-621: for Guided Hand's union)
    if strike:
        each = models.ANCESTOR_HITS_BOSS * (1 - models.ANCESTOR_LESS / 100)
        more = 100 * each * b / (1 + each * already)
        from builder.search import missing10  # (MISSING10 U152)

        mods = missing10.spirit_mods(main.name, round(more, 4), ADVANTAGE_ENTRY)
        value = f"x{1 + more / 100:.3f} (Ancestors' Echo)"
    else:
        more, area = models.ANCESTRAL_SPELL_MORE * b / (1 + models.ANCESTRAL_SPELL_MORE / 100 * already), 25.0 * b
        mods = ([models.raw_mod("Damage", "MORE", round(more, 4), skill=main.name, tag=ADVANTAGE_ENTRY),
                 models.raw_mod("AreaOfEffect", "INC", round(area, 4), skill=main.name, tag=ADVANTAGE_ENTRY)]
                if more else [])
        value = f"x{1 + more / 100:.3f} Damage"
    return mods, [{
        "label": f"{main.name}: Ancestral Advantage's Boost after consuming Parried*", "value": value,
        "entry": ADVANTAGE_ENTRY, "confidence": "MEDIUM-LOW (the boost taken by the main skill's next use)",
        "basis": (f"Ancestral Advantage (1.0): consuming Parried Ancestrally Boosts the next Strike or Slam (once each "
                  f"{ADVANTAGE_COOLDOWN:g} s, waiting up to 8 s): {consumes:.3f} Parried consumed a second ({how or 'no Parry'}) "
                  f"-> {boosts:.3f} boosts a second over {uses:.2f} uses a second"
                  + (f", less the {already:.0%} other sources already Boost" if already > 0 else "")
                  + f" = {b:.0%} Boosted"
                  + ("" if strike or slam else f"; {main.name} is neither a Strike nor a Slam: 0")
                  + (f"; {gate}: 0" if gate else "")),
        "play": ("Ancestral Advantage: Parry the boss's telegraphed hits and consume Parried with the main skill: "
                 "without a Parry +0")}]


def advantage_payoff(build, main, group: dict | None) -> float:
    """(Ancestral Advantage, for the parry plan's payoff) the Boost one Parried consume brings, as a share of one plain
    use: +50% for each Ancestor that reaches the boss for a Strike, 30% for a Slam; 0 without the support in the main group, or a
    main that is neither (the plan weighs it, so parrying is chosen only when the Boost pays for its time)."""
    from builder.search import models
    from builder.search.context import skill_types_of
    if main is None or not rules10.on() or not group or not any(
            g.get("name") == ADVANTAGE and g.get("enabled", True) for g in group.get("gems") or []):
        return 0.0
    if is_strike(build, main.name):
        return models.ANCESTOR_HITS_BOSS * (1 - models.ANCESTOR_LESS / 100)
    return models.ANCESTRAL_SPELL_MORE / 100 if "Slam" in set(skill_types_of(build.ctx, main.name)) else 0.0


# Imminent Doom (1.0 support; the overlay game-27404403 sup_int.lua SupportImpendingDoomTwoPlayer, gemFamily ImpendingDoom;
# Gems.lua: additionalGrantedEffectId1 DoomBlastPlayerTwo, so PoB holds its Doom Blast skill): "Supports Curse Skills you
# cast yourself, causing them to trigger Doom Blast shortly after their Curses are removed from targets"
# (trigger_doom_blast_when_curse_is_removed; vicious_hex_explosion_delay_ms_maximum 400) and
# support_impending_doom_curse_duration_+%_final -60. 1.0's Impending Doom triggers on cursed KILLS instead (1.0.0 line
# 1273), and models.doom_blast_model under the 1.0 rules reads every Doom Blast that way, so an Imminent Doom blast read
# 0 on a lone boss (an UNDERCOUNT). PoB maps neither stat (checked: vendor SkillStatMap.lua / Modules grep
# impending_doom_curse_duration / trigger_doom_blast_when_curse: none), so PoB's curse duration lacks the 60% less.
# Model (0.5's expiry reading, MECHB12, for these groups): a curse cast by hand expires once a duration as the next lands
# (MEDIUM: a curse replaced as it ends counted as removed): one Doom Blast each 0.4 x D. The x 0.4 is applied ONCE, in
# models.curse_uses (imminent_duration_scale; AUDIT98 A67-346, GEMR2), so curse_model charges the 2.5x as many casts
# and the lapse / Hexblast / Repulsion cycles run at the shorter duration too; this model reads CurseUse.duration as
# it comes. No cap from a cooldown: DoomBlastPlayerTwo has none (checked: the overlay's act_int.lua entry has no
# cooldown / storedUses field; DoomBlastPlayer's 0.15 s is the kill path's). A curse not cast by hand: the support
# excludes Triggered / Persistent / Aura / UsedByProxy curses (0). Not counted: Cursed Ground's overwrite path
# (doom_blast_model's zone rows: the base expiry only here, the lower reading).
IMMINENT_DOOM = "Imminent Doom"
IMMINENT_DURATION_LESS = 60.0
IMMINENT_ENTRY = "model-gemr1-imminent-doom"


def holds_imminent(group: dict) -> bool:
    return (rules10.on() and group.get("enabled") is not False
            and any(n.get("name") == IMMINENT_DOOM and n.get("enabled", True) for n in group.get("gems") or []))


def imminent_groups(groups: list[dict]) -> set:
    return {g["index"] for g in groups or [] if holds_imminent(g)}


def imminent_duration_scale(group: dict) -> float:
    """(AUDIT98 A67-346) The factor on the durations of the curses this socket group applies: 0.4 with Imminent Doom
    (support_impending_doom_curse_duration_+%_final -60, which PoB doesn't map), else 0 (no change)."""
    return 1 - IMMINENT_DURATION_LESS / 100 if holds_imminent(group) else 0.0


def imminent_doom_model(skills, curses, groups: set) -> tuple[list[dict], list[dict], set]:
    """(mods, notes, Full DPS groups) for the Doom Blasts in Imminent Doom groups (see above)."""
    from builder.search import models
    mods, notes, out = [], [], set()
    shares = {c.name: c for c in curses or []}
    for blast in [s for s in skills if s.name == models.DOOM_BLAST and s.group in groups]:
        curse = next((shares[s.name] for s in skills if s.group == blast.group and s.name in shares), None)
        if curse is None:
            rate, how = 0.0, "no curse in its group is applied (0)"
        elif not curse.by_hand:
            rate, how = 0.0, (f"{curse.name} is {curse.how.split(':')[0]}; Imminent Doom supports only curses you cast "
                              "yourself (it excludes Triggered, Persistent, Aura and UsedByProxy curses) (0)")
        else:
            duration = max(number(curse.duration), 1e-6)  # (already x 0.4: models.curse_uses, A67-346)
            rate = number(curse.share) / duration
            how = (f"{curse.name} cast by hand, its duration {duration:.3g} s (Imminent Doom's {IMMINENT_DURATION_LESS:g}% "
                   "less in it, which PoB doesn't apply), removed once a duration as the next lands (MEDIUM); the casts "
                   "it takes are charged by the curse model")
        mods += models.in_group(models.trigger_rate(models.DOOM_BLAST, rate), blast.group, {models.DOOM_BLAST})
        if rate > 0:
            out.add(blast.group)
        notes.append({"label": "Doom Blast (Imminent Doom) per second*", "value": round(rate, 3), "entry": IMMINENT_ENTRY,
                      "basis": f"one shortly after each removal of the curse from the boss: {how}",
                      "play": "Imminent Doom: let the curse run out on the boss, then recast it: each removal triggers "
                              "one Doom Blast", "confidence": "MEDIUM" if rate > 0 else "HIGH"})
    return mods, notes, out


# Blade Eruption (1.0 support; the overlay game-27404403 sup_dex.lua SupportBladeEruptionPlayer; Gems.lua
# additionalGrantedEffectId1 TriggeredBladePillarOnHitPlayer, "Buried Blade"): "Supports Melee Attacks you use yourself
# that Hit, causing them to Trigger Buried Blade on Hit": support_trigger_buried_blade_on_hit_% 5,
# _base_minimum_interval_ms 150; it excludes UsedByProxy / Triggered / Persistent / Aura / CreatesBuriedBlades skills.
# PoB maps neither stat (checked: vendor SkillStatMap.lua / Modules / engine grep support_trigger_buried_blade and
# TriggeredBladePillarOnHit: none) and scores the granted Buried Blade at a rate of its own in Full DPS (real PoB
# POE2T29465: Rolling Slam 39.53 + Buried Blade 14.04), while our weighed DPS read the main skill alone (the Blade 0).
# Model (the build's own hits; no flat rate): Buried Blades a second = the supported skill's hits a second x 5% (the
# main's at its paid share: models.at_paid_share; a side group's from its own side row), at most one per 0.15 s; that
# rate on its group's Buried Blade only (models.in_group: other skills share the name), and the group counted in Full
# DPS. A triggered or totem-used supported skill: 0 (the support's exclusions; "you use yourself").
BLADE_ERUPTION_INTERVAL = 0.15
BLADE_ERUPTION_ENTRY = "model-gemr1-blade-eruption"
BURIED_BLADE = "Buried Blade"


def blade_eruption_rate(hits: float, chance_pct: float = BLADE_ERUPTION_CHANCE * 100,
                        interval: float = BLADE_ERUPTION_INTERVAL) -> float:
    """Buried Blades triggered a second from `hits` a second (each `chance_pct`%), at most one per `interval` s."""
    rate = max(hits, 0.0) * chance_pct / 100
    return min(rate, 1 / interval) if interval > 0 else rate


def blade_eruption_for(assumptions, main, stats: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict], set]:
    """Assumptions' hook: (mods, notes, Full DPS groups) for every enabled group holding Blade Eruption."""
    from builder.search import models
    if not rules10.on() or BLADE_ERUPTION_ENTRY in forbidden:
        return [], [], set()
    build = assumptions.build
    try:
        groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False and any(
            n.get("name") == BLADE_ERUPTION and n.get("enabled", True) for n in g.get("gems") or [])]
        rows = build.call("activeSkills") if groups else []
        rows = rows.get("skills", rows) if isinstance(rows, dict) else rows
    except Exception:  # (a stand-in build in a unit test)
        return [], [], set()
    mods, notes, out = [], [], set()
    side = {r.get("index"): r for r in getattr(build, "side_rows", None) or []}
    for g in groups:
        index = g["index"]
        users = [r for r in rows or [] if r.get("group") == index and not r.get("disabled") and r.get("name") != BURIED_BLADE
                 and r.get("melee")]
        if not any(r.get("name") == BURIED_BLADE for r in rows or [] if r.get("group") == index):
            continue
        yours = [r for r in users if not r.get("triggered") and not r.get("byTotem")]
        if main is not None and index == main.group:
            st = models.at_main_share(stats if stats.get("_main_share") is not None
                                      else main_time_stats(build, stats, main))  # (A67-349)
            hits, who = (models.hits_per_second(st), main.name) if any(r.get("name") == main.name for r in yours) else (0.0, main.name)
        else:
            row = side.get(index) or {}
            hits, who = (number(row.get("hits")) if yours else 0.0), (yours[0]["name"] if yours else "its skill")
        rate = blade_eruption_rate(hits)
        not_yours = "" if yours else ": triggered, a totem's or not a melee Hit: 0"  # (AUDIT98 A67-354 NIT)
        mods += models.in_group(models.trigger_rate(BURIED_BLADE, rate), index, {BURIED_BLADE})
        if rate > 0:
            out.add(index)
        notes.append({"label": f"Buried Blade (Blade Eruption on {who}) per second*", "value": round(rate, 4),
                      "entry": BLADE_ERUPTION_ENTRY, "confidence": "MEDIUM",
                      "basis": (f"Blade Eruption (1.0): {BLADE_ERUPTION_CHANCE:.0%} a Hit of {who} you use yourself "
                                f"({hits:.2f} hits a second{not_yours}), at "
                                f"most one each {BLADE_ERUPTION_INTERVAL:g} s; PoB scores the Blade at its own rate otherwise"),
                      "play": f"Blade Eruption: hit with {who}: each hit has a {BLADE_ERUPTION_CHANCE:.0%} chance to erupt a Buried Blade"})
    return mods, notes, out


# Break Posture (1.0 support; the overlay game-27404403 sup_dex.lua SupportDazedBreakPlayer, requireSkillTypes Attack AND
# Hit): "Supports Attacks that Hit, causing them to Daze targets when they fully Break Armour"
# (support_apply_daze_on_armour_break; support_daze_break_duration_ms 8000, the KeywordPopups Daze's own 8 s). PoB maps
# neither stat (checked: vendor SkillStatMap.lua / Modules and the overlay's Data grep support_apply_daze_on_armour_break
# / support_daze_break_duration: only the gem's own entry), and conditions._dazed counted no Daze from it (its note:
# "Break Posture ... aren't sources here"; an UNDERCOUNT for a build that Fully Breaks Armour). Other Stats ids holding
# daze and break: these two only (checked: game-27404403 tables/Stats.json; second source not checked: UNVERIFIED there).
# Model (the build's own Full Breaks; no flat rate): the boss's Full Breaks a second as the conditions pass reads them
# (stats["_full_break_rate"]: the Armour Break cycle's Fully Broken share / its hold, or the Consume cycles' own rate,
# as Uruk's Smelting reads it), the share the supported skill lands taken as its share of the Armour broken a second
# (MEDIUM: the hit that completes a Break taken at random among the breaking hits; Mark for Death's lift on the main
# skill's Breaks read on the whole rate, a small OVERCOUNT of the main skill's share where a side group also Breaks),
# the main skill's own Full Break events (Devastate's Heavy Stuns) the main's whole. Each Daze lasts the Daze duration
# (conditions._dazed: 8 s x the Daze Duration lines) and joins _dazed's other sources (Broken Stance's block included);
# a supported main skill with cannot_daze applies none (as its other Daze). Not counted: a Full Break the boss is
# already Dazed for (the sources combine as _dazed's, so no double count).
POSTURE = "Break Posture"


def posture_dazes(groups: list[dict], main_index, stats: dict) -> list[tuple[str, float, str, bool]]:
    """[(who, Dazes a second, how, on the main skill)] for every enabled group holding Break Posture (see above)."""
    if not rules10.on():
        return []
    held = [g for g in groups or [] if g.get("enabled") is not False and any(
        n.get("name") == POSTURE and n.get("enabled", True) for n in g.get("gems") or [])]
    if not held:
        return []
    breaks = max(number(stats.get("_full_break_rate")), 0.0)
    total = max(number(stats.get("_break_rate_all")), 0.0)
    others = stats.get("_break_others") or []
    side_scale = number(stats.get("_break_side_scale")) or 1.0
    events = max(number((stats.get("_break_cycle") or (0.0, 0.0, 0.0))[2]), 0.0)
    side_total = sum(max(number(o[1]), 0.0) for o in others) * side_scale
    out = []
    for g in held:
        names = {n.get("name") for n in g.get("gems") or [] if n.get("enabled", True) and n.get("name") != POSTURE}
        main = main_index is not None and g.get("index") == main_index
        if main:
            share = max(0.0, total - side_total) / total if total > 0 else (1.0 if events > 0 else 0.0)
            who = "the main skill"
        else:
            mine = sum(max(number(o[1]), 0.0) for o in others if o[0] in names) * side_scale
            share = mine / total if total > 0 else 0.0
            who = next((o[0] for o in others if o[0] in names), ", ".join(sorted(n for n in names if n)) or "its skill")
        fill = max(0.0, breaks - events)  # (AUDIT98 NIT: the main's own Full Break events are no side group's fill)
        rate = fill * min(1.0, share) + (events if main else 0.0)
        how = (f"Break Posture on {who}: the boss Fully Broken {breaks:.3f} times a second, {min(1.0, share):.0%} of the "
               f"Armour broken a second {who}'s" + (f", +{events:.3f}/s Full Break events of its own" if main and events else "")
               + f": {rate:.3f} Dazes a second (MEDIUM)" if breaks > 0 else
               f"Break Posture on {who}: the boss is never Fully Broken (no Full Break: 0)")
        out.append((who, rate, how, main))
    return out


# Dark Torture (1.0 support; the overlay game-27404403 sup_dex.lua SupportDarkTorturePlayer, requireSkillTypes Melee AND
# Attack): "Supported Skills spend {30} Darkness if possible to count as Attacking from Stealth"
# (support_dark_torture_darkness_cost 30) and "Supported Skills have 30% less effect of Darkness"
# (skill_count_as_consuming_darkness_amount_+%_final -30; gem_stat_descriptions). PoB maps neither (checked: vendor
# SkillStatMap.lua / Modules grep support_dark_torture / skill_count_as_consuming_darkness: none) and builder/preview's
# Ambush model (stealth.ambush_model) reads only Ambushes from Stealth entries (Shroud, Duplicity, the Assassin's), so a
# Dark Torture use scored nothing (an UNDERCOUNT). KeywordPopups: Ambushing = an Attack used in Stealth that breaks it;
# Darkness: "Ambushing Attacks expend all of your Darkness to deal 2% more damage per Darkness expended", 30 maximum.
# Model (the build's own Darkness; no flat rate): Darkness gained a second from the build's sources the Ambush model
# reads without Stealth: Grim Bargain (3 a second while the main skill has Crit Recently, from its crits at its time
# share: stealth.grim_bargain_darkness) and Dark Fortune (3 a second: assassin.dark_fortune_regen); Engulf in
# Darkness's Remnants (they need Duplicity's baits) and other sources not counted (an UNDERCOUNT, said). Every supported
# use tries to spend, so the main skill's uses that find 30 a second = min(its uses, gain / 30), each an Ambush that
# expends the 30 (READING, MEDIUM-LOW, RE-CHECK at 1.0: the 30 spent are the Darkness the Ambush expends; row: the
# cost buys only the "Attacking from Stealth" and expends none, x1.000): 2% more a Darkness x the build's "count as
# consuming" (Grim Bargain's, the tree's) x 0.7 (Dark Torture's 30% less), and the tree's "increased Damage with
# Ambushing Skills" on those uses. A build that already Ambushes from Stealth (the Ambush model's note above 0): not
# added (the Darkness is one pool both would spend; not counted together: an UNDERCOUNT there, said).
DARK_TORTURE = "Dark Torture"
DARK_TORTURE_COST = 30.0
DARK_TORTURE_LESS = 30.0
DARK_TORTURE_ENTRY = "model-gemr2-dark-torture"


def dark_torture_10(uses: float, gain: float, consume: float, ambush_f: float = 1.0,
                    cost: float = DARK_TORTURE_COST) -> tuple[float, float]:
    """(Ambushing share of the main's uses, average DAMAGE MORE as a fraction) for Dark Torture (see above)."""
    from builder.preview.stealth import DARKNESS_MORE
    if uses <= 0 or gain <= 0 or cost <= 0:
        return 0.0, 0.0
    share = min(1.0, gain / cost / uses)
    each = (1 + DARKNESS_MORE * cost * consume * (1 - DARK_TORTURE_LESS / 100)) * ambush_f
    return share, share * (each - 1)


def dark_torture_for(build, main, stats: dict, ambush_notes: list[dict],
                     forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """Assumptions' hook (inside the preview layer's block): Dark Torture on the main skill's group."""
    from builder.search import models
    from builder.preview import stealth, assassin
    if main is None or not rules10.on() or DARK_TORTURE_ENTRY in forbidden:
        return [], []
    group = next((g for g in build.call("groups")["groups"] if g.get("index") == main.group), None)
    if not group or not any(n.get("name") == DARK_TORTURE and n.get("enabled", True) for n in group.get("gems") or []):
        return [], []
    label = f"{main.name}: Dark Torture's Ambushes from Darkness*"
    if any(n.get("label") == stealth.LABEL and models.number(n.get("value")) > 0 for n in ambush_notes or []):
        return [], [{"label": label, "value": 0, "confidence": "LOW", "entry": DARK_TORTURE_ENTRY,
                     "basis": "the build already Ambushes from Stealth (the Ambush model's row): its Darkness is one "
                              "pool both would spend, not counted together (an UNDERCOUNT here)"}]
    st = models.at_main_share(stats if stats.get("_main_share") is not None
                              else main_time_stats(build, stats, main))  # (AUDIT98 A67-365: as viridi_for)
    uses = models.number(st.get("Speed"))
    # (AUDIT98 A67-365, an OVERCOUNT) KeywordPopups (1.0): Valour "While you have Valour, you may not gain Rage or
    # Darkness"; Darkness / Rage "Gaining Rage while you have Darkness will cause you to lose Darkness if there isn't space
    # for both, and vice versa". With Valour held (valour.blocks_rage: the build holds Valour): no Darkness, 0. With Rage
    # held (conditions' Rage box, multiplierRage: the build's average Rage), the room left for Darkness is taken as the
    # share of the maximum Rage not held, 1 - R / max (LOW: the shared room isn't given; row: 0 whenever Rage is held).
    from builder.search import valour as dt_valour
    dt_texts = [x.get("text", "") for x in (build.call("sourceLines") or {}).get("lines") or []]
    if dt_valour.blocks_rage(dt_texts):
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": DARK_TORTURE_ENTRY,
                     "basis": "the build holds Valour, and while you have Valour you may not gain Darkness (KeywordPopups "
                              "Valour): no use finds 30 Darkness, 0"}]
    dt_config = build.call("getConfig") or {}
    dt_config = dt_config.get("input", dt_config) if isinstance(dt_config, dict) else {}
    rage = models.number(dt_config.get("multiplierRage"))
    rage_max = models.number(build.call("stats", fields=["MaximumRage"]).get("MaximumRage")) or 30.0
    room = max(0.0, 1.0 - rage / rage_max) if rage > 0 else 1.0
    groups = build.call("groups")["groups"]
    grim_group = stealth._stealth_group(groups, stealth.GRIM_BARGAIN)
    grim = grim_group is not None
    crits = models.crits_per_second(st) if grim else 0.0
    grim_gain = stealth.grim_bargain_darkness(crits, 1.0) if grim else 0.0
    fortune = assassin.dark_fortune_regen(build)
    gain = (grim_gain + fortune) * room  # (A67-365: Rage's share of the room)
    tree = stealth.ambush_inputs(build)
    grim_more = stealth.grim_consume_more(next((float(g.get("level") or 0) for g in (grim_group or {}).get("gems") or []
                                                if g.get("name") == stealth.GRIM_BARGAIN), None)) if grim else 0.0
    consume = 1.0 + grim_more + tree["consume"] / 100
    amb_f = stealth.ambush_damage_factor(tree["damage"], stealth.skill_damage_inc(build, stats)[0]) if tree["damage"] else 1.0
    share, more = dark_torture_10(uses, gain, consume, amb_f)
    sources = "; ".join(x for x in (f"Grim Bargain {grim_gain:.2f}/s from {crits:.2f} crits a second" if grim else "",
                                     f"Dark Fortune {fortune:g}/s" if fortune else "",
                                     f"x{room:.2f}: {rage:.1f} of {rage_max:g} Rage held, Rage and Darkness fight for "
                                     f"room (LOW; row: 0 whenever Rage is held)" if room < 1 else "") if x)
    if more <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM", "entry": DARK_TORTURE_ENTRY,
                     "basis": f"no Darkness gained ({sources or 'no Grim Bargain, no Dark Fortune'}; Engulf and other "
                              "sources not counted): no use finds 30 Darkness, 0",
                     "play": "Dark Torture needs a Darkness source (Grim Bargain with crits, Dark Fortune)"}]
    return ([models.line("1% more Damage", 100 * more, skill=main.name)],
            [{"label": label, "value": round(more, 4), "confidence": "MEDIUM-LOW", "entry": DARK_TORTURE_ENTRY,
              "basis": (f"{sources}: {gain:.2f} Darkness a second over {main.name}'s {uses:.2f} uses a second: {share:.0%} "
                        f"of its uses spend {DARK_TORTURE_COST:g} and count as Ambushing, each x"
                        f"{1 + more / share if share else 1:.3f} (2% more a Darkness x {consume:.2f} counted x 0.7, "
                        f"Dark Torture's 30% less" + (f", x{amb_f:.3f} the tree's Ambushing damage" if amb_f != 1 else "")
                        + f"): {more:+.1%} DPS. Reading: the 30 spent are the Darkness the Ambush expends (MEDIUM-LOW, "
                        "RE-CHECK at 1.0); row: the cost expends none, +0.0%. Engulf's Remnants and other Darkness "
                        "sources aren't counted (an UNDERCOUNT)"),
              "play": f"Keep Darkness coming ({sources}); each {main.name} that finds 30 Darkness Ambushes"}])


# Hyrri's Draw (1.0 support; the overlay game-27404403 sup_dex.lua SupportHyrrisDrawPlayer): +2 projectiles and 20% less
# skill speed (both mapped by PoB: number_of_additional_projectiles, the gem's own statMap), and "Supported Skills have
# 20% less Projectile speed" (support_multiple_arrows_projectile_speed_+%_final -20), which PoB maps nowhere (checked:
# the gem's statMap, vendor SkillStatMap.lua / Modules and the overlay grep support_multiple_arrows_projectile_speed: only
# the gem's constantStats), so its ProjectileSpeedMod read too fast for every reader of it (Rain of Arrows' landing
# rate, models' rain_landing; PoB's own speed-to-damage lines; MECHB61's travel readers): an OVERCOUNT where those
# apply. Model: the stat as PoB's ProjectileSpeed MORE on each supported skill, from its own supportStats (the value
# the game data gives; no rate involved).
HYRRI_STAT = "support_multiple_arrows_projectile_speed_+%_final"
HYRRI_ENTRY = "model-gemr2-hyrris-draw"


def hyrri_for(build, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """Assumptions' hook: Hyrri's Draw's 20% less Projectile speed on each skill it supports (see above)."""
    from builder.search import models
    if not rules10.on() or HYRRI_ENTRY in forbidden:
        return [], []
    try:
        rows = build.call("activeSkills", supportStats=[HYRRI_STAT])
        rows = rows.get("skills", rows) if isinstance(rows, dict) else rows
    except Exception:  # (a stand-in build in a unit test)
        return [], []
    mods, notes, seen = [], [], set()
    for r in rows or []:
        value = number((r.get("supportStats") or {}).get(HYRRI_STAT))
        if r.get("disabled") or not value or r.get("group") is None or (r["group"], r["name"]) in seen:
            continue
        seen.add((r["group"], r["name"]))  # (AUDIT98 NIT: one mod per (group, skill))
        mods += models.in_group([models.raw_mod("ProjectileSpeed", "MORE", value, r["name"], tag=HYRRI_ENTRY)],
                                r["group"], {r["name"]})
        notes.append({"label": f"{r['name']}: Hyrri's Draw's Projectile speed*", "value": f"{value:+g}% more",
                      "entry": HYRRI_ENTRY, "confidence": "HIGH",
                      "basis": f"Hyrri's Draw: \"{abs(value):g}% less Projectile speed\" (game data), which PoB doesn't map"})
    return mods, notes


# ---- R10 GEMR3 (16 Dec 2026): Enduring Legacy (an item-granted Banner meta gem; 1.0 stub, UNDER + OVER) ----
# 1.0 other.lua EnduringLegacyReservationPlayer: "Applies the Auras of socketed Banner Skills around you, affecting you and
# nearby allies constantly without placing the Banners." Its hidden SupportEnduringLegacyReservationPlayer (sup_int.lua
# 10022; requires SkillType.Banner; excludes UsedByProxy / Triggered) carries enduring_legacy_aura_effect_+%_final
# (-69 at L1 .. -50 at L20) and enduring_legacy_banner_area_of_effect_+%_final (-60 .. -41): "Socketed Banner Skills have
# N% less Aura Magnitudes / Area" (meta_gem_stat_descriptions). PoB applies the hidden support to the socketed Banner
# (real PoB POE2T29474: War Banner's supportStats read -50 / -41 at level 20) but maps neither stat (checked: vendor
# SkillStatMap.lua / Modules grep of both ids; the overlay entry has no statMap), and our banner box read the socketed
# Banner as a PLACED one at its Glory share (POE2T29474: 17% of the fight, full aura effect, the same 964.9 weighed as a
# plain War Banner). Model:
#   - conditions.Conditions.banner_placements: a Banner Enduring Legacy supports is never placed (0 placements a second:
#     no Glory spent, no on-placement lines, no Knight's Standards) and stands the whole fight ("constant"), so
#     _banner_share takes 1 for it; you stand in its area always (it is around you: the area's less moves no number of
#     yours; allies' share not modelled);
#   - enduring_legacy_for: AuraEffect MORE <the stat> on the Banner's group, the magnitudes' less.
# PoB's one bannerPlanted box puts every banner's buff on together: with a placed Banner beside an Enduring Legacy one,
# the box keeps the placed one's (lower) share (min over banners, as before): an UNDERCOUNT for the constant one, said.
# 1.0's "Placed Banners also grant ...% increased Attack Damage" stat (placed_banner_attack_damage_+%) also reads PoB's box;
# no 1.0 Mod or passive carries it (checked: game-27404403 Mods.json / PassiveSkills.json stat columns; second source
# not checked: UNVERIFIED), so nothing is counted for a never-placed Banner through it today.
ENDURING_LEGACY = "Enduring Legacy"
ENDURING_LEGACY_ENTRY = "model-gemr3-enduring-legacy"
EL_AURA_STAT = "enduring_legacy_aura_effect_+%_final"
EL_AREA_STAT = "enduring_legacy_banner_area_of_effect_+%_final"
# (AUDIT98 A67-366, an UNDERCOUNT of Spirit spent) its own reservation: other.lua 29200 EnduringLegacyReservationPlayer
# constant enduring_legacy_base_spirit_reservation_per_socketed_banner 60 (at every level; its levels carry no
# spiritReservationFlat), mapped nowhere (checked: vendor SkillStatMap / Modules, builder / engine / ledger grep). So PoB
# reserved only the socketed Banner's own 30. Now: Enduring Legacy's base flat Spirit = 60 x the Banners it holds (PoB's
# skillData spiritReservationFlat, so Reservation Efficiency still applies), IN PLACE of the socketed Banners' own 30.
# (SQUIRE2, U147, an OVERCOUNT of Spirit spent; AUDIT99 A67-381 had it on top until a character settled it.) The Knight
# THE USER found carries three Banners in Enduring Legacy; his PoB code's own total is 325 Spirit = what our engine reads
# with 60 in place of each 30 (226 - 81 + 180), 406 with both, and the character runs all of it on 322 (SQUIRE1's report:
# the code and the film). The stat's own words fit: "base spirit reservation per socketed banner".
EL_SPIRIT_EACH = 60.0


def enduring_legacy_banners(build) -> dict[str, dict]:
    """{Banner skill name: {"aura": the aura magnitudes' more (e.g. -50), "area": the area's, "group": its group}} for
    each enabled Banner skill Enduring Legacy's hidden support reaches (PoB's supportStats; the 1.0 rules only)."""
    if not rules10.on():
        return {}
    try:
        rows = build.call("activeSkills", supportStats=[EL_AURA_STAT, EL_AREA_STAT])
        rows = rows.get("skills", rows) if isinstance(rows, dict) else rows
    except Exception:  # (a stand-in build in a unit test)
        return {}
    out: dict[str, dict] = {}
    for r in rows or []:
        held = r.get("supportStats") or {}
        if r.get("disabled") or EL_AURA_STAT not in held or r.get("group") is None:
            continue
        out.setdefault(r["name"], {"aura": number(held.get(EL_AURA_STAT)), "area": number(held.get(EL_AREA_STAT)),
                                   "group": r["group"]})
    return out


def enduring_legacy_for(build, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """Assumptions' hook: each Banner in Enduring Legacy at its "less Aura Magnitudes" (see above); its uptime is the
    banner box's (conditions.banner_placements: constant)."""
    from builder.search import models
    if ENDURING_LEGACY_ENTRY in forbidden:
        return [], []
    mods, notes = [], []
    legacy = enduring_legacy_banners(build)
    by_group: dict[int, list[str]] = {}
    for name, got in legacy.items():
        by_group.setdefault(got["group"], []).append(name)
    for group, names in sorted(by_group.items()):  # (A67-366, U147: its 60 Spirit a socketed Banner, in place of theirs)
        mods.append({"kind": "SkillData", "skill": ENDURING_LEGACY, "group": group, "key": "spiritReservationFlat",
                     "value": EL_SPIRIT_EACH * len(names)})
        mods += [{"kind": "SkillData", "skill": name, "group": group, "key": "spiritReservationFlat", "value": 0}
                 for name in sorted(names)]
    for name, got in sorted(legacy.items()):
        if got["aura"]:
            mods += models.in_group([models.raw_mod("AuraEffect", "MORE", got["aura"], name,
                                                    tag=ENDURING_LEGACY_ENTRY)], got["group"], {name})
        notes.append({"label": f"{name} in Enduring Legacy: constant, at less effect*",
                      "value": f"up the whole fight, {got['aura']:+g}% more Aura Magnitudes", "entry": ENDURING_LEGACY_ENTRY,
                      "confidence": "HIGH",
                      "basis": (f"Enduring Legacy (1.0): applies {name}'s Aura around you constantly, without placing it "
                                f"(no Glory, no placements), at {abs(got['aura']):g}% less Aura Magnitudes and "
                                f"{abs(got['area']):g}% less Area (game data; PoB maps neither stat). The area is around "
                                f"you, so you never leave it; the banner box reads it as up the whole fight. Spirit: "
                                f"Enduring Legacy reserves {EL_SPIRIT_EACH:g} a socketed Banner (base, before your "
                                f"Reservation Efficiency) in place of {name}'s own (a real character's Spirit total "
                                f"fits this and not both)"),
                      "play": (f"Socket {name} in Enduring Legacy: its Aura is always on around you, weaker; no Glory "
                               f"to build, nothing to place")})
    return mods, notes


def enduring_legacy_any_scale(build, banners) -> float:
    """(AUDIT98 A67-366; SQUIRE2, U146: EACH Banner grants them, models.BANNER_RES's note) the "Banners also grant ..." lines'
    total magnitude: every Enduring Legacy Banner's scale, plus 1 when any of the build's `banners` is placed by itself
    (one at a time: the lower reading)."""
    legacy = enduring_legacy_banners(build)
    names = [b for b in banners or []]
    constant = sum(enduring_legacy_scale(build, b, legacy) for b in names if b in legacy)
    return constant + (1.0 if not names or any(b not in legacy for b in names) else 0.0)


def enduring_legacy_constant(build, name: str, legacy: dict | None = None) -> bool:
    """True when Banner `name` stands constantly through Enduring Legacy (conditions.banner_placements' reader)."""
    return name in (legacy if legacy is not None else enduring_legacy_banners(build))


def enduring_legacy_scale(build, name: str, legacy: dict | None = None) -> float:
    """The share of Banner `name`'s aura magnitudes that applies: 1 + Enduring Legacy's "less Aura Magnitudes" / 100 when
    it's socketed there (0.5 at level 20), else 1. For the hand models that add a Banner's aura lines outside PoB's aura
    scaling (assumptions' War Banner Attack Speed, MECHC50; Dread Banner's lines, MECHD15): PoB's AuraEffect MORE
    (enduring_legacy_for) reaches only the aura mods PoB itself builds."""
    got = (legacy if legacy is not None else enduring_legacy_banners(build)).get(name)
    return max(0.0, 1.0 + number(got["aura"]) / 100.0) if got else 1.0


# ---- R10 GEMR3 (16 Dec 2026): Escalating Totems (1.0 stub support; UNDER) ----
# 1.0 sup_str.lua SupportEscalatingTotemsPlayer (requires SummonsTotem): constant stats
# totem_skill_skill_speed_+%_per_second_of_totem_current_lifetime_up_to_cap 5, ..._from_totem_current_lifetime_cap 20,
# totem_duration_+% 30. gem_stat_descriptions: "Totems created by Supported Skills have 5% increased Skill Speed per second
# they've existed, up to a maximum of 20%". PoB maps the duration (TotemDuration 16.0 -> 20.8 s on Shockwave Totem, real
# PoB POE2T29477) but neither ramp stat (checked: vendor SkillStatMap.lua / Modules grep of both ids; the overlay entry has
# no statMap); no reader of ours (checked: git grep builder / engine and the open lane tips; POE2T29477's screen: Speed and
# every note unchanged). The stats sit on the SUMMONER's row; the totem's own skills (Shockwave Slam, a Spell Totem's
# spell) are the group's other rows.
# Rate from the build: a totem lives L s on average, models.totem_deaths' kept / deaths (its duration, the boss's hits
# ending it early where TOTEM_BOSS_KILLS reads them, the re-placements when the boss walks out of reach, or the search's
# chosen re-placement rate: each re-placement restarts the ramp). The ramp's time average over a life of L s:
#   L <= cap / per: per x L / 2;  else: cap - cap^2 / (2 x per x L)   (20 - 40 / L at 5 / 20).
# That is for lives all L s long (expiry, or the search's chosen periodic re-placement). Where the boss ends them early, the
# death model's ends are random (models.totem_placings: rate k, capped at the duration D), and the time average is the
# renewal one, E[integral of the ramp over a life] / E[life] = integral_0^D ramp(t) e^(-kt) dt / L, k solved from
# L = (1 - e^(-kD)) / k (escalating_mean_random). Random lives give MORE than fixed ones of the same mean (the long ones
# spend their time at the cap). PoB's Speed INC with KeywordFlag Totem (its own totem_skill_attack_speed_+% mapping's
# shape) on the group's totem skills. No lifetime read: a life of the totem's own duration (useRates totemDuration);
# no duration either: 0, said (AUDIT99 A67-372: before, the cap).
ESCALATING_ENTRY = "model-gemr3-escalating-totems"
ESCALATING_PER_STAT = "totem_skill_skill_speed_+%_per_second_of_totem_current_lifetime_up_to_cap"
ESCALATING_CAP_STAT = "totem_skill_skill_speed_+%_from_totem_current_lifetime_cap"


def escalating_mean(per: float, cap: float, life: float | None) -> float:
    """The time-averaged Skill Speed increase (%) over one totem's life of `life` s (None: lives on: the cap)."""
    if per <= 0 or cap <= 0:
        return 0.0
    if life is None:
        return cap
    if life <= 0:
        return 0.0
    if life <= cap / per:
        return per * life / 2.0
    return cap - cap * cap / (2.0 * per * life)


def escalating_mean_random(per: float, cap: float, life: float, duration: float) -> float:
    """escalating_mean for lives ending at random (rate k) or at `duration`, whichever first, with mean `life` (the
    death model's totem_placings reading); a life at the duration itself: the fixed-life mean."""
    if per <= 0 or cap <= 0 or life <= 0:
        return 0.0
    if duration <= 0 or life >= duration * (1.0 - 1e-6):
        return escalating_mean(per, cap, life)
    lo, hi = 1e-9, 1e4  # (L(k) = (1 - e^(-kD)) / k falls from D to 0 as k grows)
    for _ in range(200):
        k = (lo * hi) ** 0.5
        if (1.0 - math.exp(-k * duration)) / k > life:
            lo = k
        else:
            hi = k
    k = (lo * hi) ** 0.5
    mean = (1.0 - math.exp(-k * duration)) / k
    t1 = min(cap / per, duration)
    ramp = per * (1.0 - math.exp(-k * t1) * (1.0 + k * t1)) / (k * k)
    flat = cap * (math.exp(-k * t1) - math.exp(-k * duration)) / k if duration > t1 else 0.0
    return min(cap, (ramp + flat) / mean)


def escalating_totems_for(build, deaths_of, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """Assumptions' hook: Escalating Totems' Skill Speed ramp on each supported totem skill's totems (see above).
    `deaths_of(out)` runs assumptions.totem_deaths with that out dict (its "lives": {summoner: mean lifetime s})."""
    from builder.search import models
    if not rules10.on() or ESCALATING_ENTRY in forbidden:
        return [], []
    try:
        rows = build.call("activeSkills", supportStats=[ESCALATING_PER_STAT, ESCALATING_CAP_STAT])
        rows = rows.get("skills", rows) if isinstance(rows, dict) else rows
    except Exception:  # (a stand-in build in a unit test)
        return [], []
    held = [r for r in rows or [] if not r.get("disabled") and r.get("group") is not None
            and number((r.get("supportStats") or {}).get(ESCALATING_PER_STAT)) > 0]
    if not held:
        return [], []
    out: dict = {}
    try:
        got = deaths_of(out)
        deaths_how = str(got[1]) if isinstance(got, tuple) and len(got) > 1 else ""
    except Exception:  # (no death model reading: lives unknown, the cap below, said)
        out, deaths_how = {}, ""
    lives = out.get("lives") or {}
    mods, notes = [], []
    for r in held:
        group, summoner = r["group"], r["name"]
        stats = r.get("supportStats") or {}
        per, cap = number(stats.get(ESCALATING_PER_STAT)), number(stats.get(ESCALATING_CAP_STAT))
        life = lives.get(summoner)
        at = deaths_how.find(f"{summoner}: ")
        part = deaths_how[at + len(summoner) + 2:].split(" (RESEARCH31")[0][:400] if at >= 0 else ""
        lasts = number(((out.get("rows") or {}).get(summoner) or {}).get("totemDuration"))
        periodic = "chosen rate" in part  # (the search's periodic re-placement: fixed lives)
        if life is None:  # (AUDIT99 A67-372: no lifetime read: a life of its own duration, else 0; never the cap)
            own = next((number(x.get("totemDuration")) for x in (out.get("rows") or {}).values()
                        if x.get("name") == summoner), 0.0) or lasts
            value = escalating_mean(per, cap, own) if own > 0 else 0.0
        else:
            value = (escalating_mean(per, cap, life) if periodic
                     else escalating_mean_random(per, cap, life, lasts))
        totem_skills = sorted({x["name"] for x in rows or [] if x.get("group") == group and not x.get("disabled")
                               and x["name"] != summoner})
        if value > 0:
            for name in totem_skills:
                mods += models.in_group([models.raw_mod("Speed", "INC", value, name, tag=ESCALATING_ENTRY,
                                                        keywords=["Totem"])], group, {name})
        life_how = (f"its totems live {life:.2f} s on average (totem_deaths: kept up / re-placed a second"
                    + (f": {part}" if part else "") + ")"
                    if life is not None else
                    (f"no totem lifetime read from the death model: each taken to live its {own:.2f} s duration"
                     if own > 0 else "no totem lifetime or duration read: 0 (no source)"))
        notes.append({"label": f"{summoner}: Escalating Totems' Skill Speed over each totem's life*",
                      "value": f"+{value:.1f}% Skill Speed on average" + (f" ({', '.join(totem_skills)})" if totem_skills
                                                                         else ": no totem skill in its group"),
                      "entry": ESCALATING_ENTRY, "confidence": "MEDIUM",
                      "basis": (f"Escalating Totems (1.0): +{per:g}% Skill Speed a second a totem has existed, up to "
                                f"{cap:g}% (game data; PoB maps its Totem Duration, not this); {life_how}; the ramp "
                                f"averaged over the fight's lives ("
                                + ("each as long as that" if life is None or periodic or life >= lasts * (1 - 1e-6) else
                                   f"ending at random or at its {lasts:.2f} s duration, as the death model reads them; "
                                   f"lives all {life:.2f} s long: +{escalating_mean(per, cap, life):.1f}%")
                                + ")"),
                      "play": (f"Escalating Totems: let {summoner}'s totems stand; every re-placement restarts their "
                               f"ramp to +{cap:g}%")})
    return mods, notes


# ---- R10 GEMR3 (16 Dec 2026): Font of Anger (1.0 stub support; UNDER, minion builds) ----
# 1.0 sup_str.lua SupportFontofAngerPlayer (requires SummonsTotem; excludes Minion AND Persistent): constant stats
# allies_in_font_of_anger_radius_non_skill_base_all_damage_%_to_gain_as_fire_with_attacks 15, font_of_anger_radius 40.
# gem_stat_descriptions: "Totems created by Supported Skills create an Anger Font with a radius of {1} metres / Allies in
# Anger Fonts Gain {0}% of Damage as extra Fire Damage with Attacks" (4 m). KeywordPopups (1.0) Allies: "Your allies include
# other players, Minions, and any other entity that fights alongside you and has its own stats. You do not count as your
# own Ally." So it reaches your MINIONS only (MECHB111's reading for Font of Blood, the same family). PoB maps neither stat
# (checked: vendor SkillStatMap.lua / Modules grep; the overlay entry has no statMap); no reader of ours (checked: git grep
# builder / engine / the open lane tips: font_of_anger nowhere; the Font of Blood / Mana readers read their own stats).
# Model (MECHB111's placement, one reader): the supported totem dropped at the boss (MEDIUM-LOW, as Font of Blood: a player
# who takes it drops the totem where the minions fight), the Font up while it stands (a totem the boss destroys is re-placed
# at once in the death model: up the whole fight); a minion copy is in the Font when models.in_font says so (melee minions
# at their attack range, ranged ones apart less their pack offset; a copy without a row read: at the boss). Each such copy:
# "Minions Gain 15% of Damage as Extra Fire Damage with Attacks" on its own group (PoB's own line parse; a minion's spells
# untouched). Not counted: other players (none in the tool's fight).
FONT_OF_ANGER = "Font of Anger"
FONT_OF_ANGER_ENTRY = "model-gemr3-font-of-anger"
FONT_OF_ANGER_STAT = "allies_in_font_of_anger_radius_non_skill_base_all_damage_%_to_gain_as_fire_with_attacks"
FONT_OF_ANGER_RADIUS_STAT = "font_of_anger_radius"
FONT_OF_ANGER_LINE = "Minions Gain 1% of Damage as Extra Fire Damage with Attacks"


def font_of_anger_for(build, found, minion_rows, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """Assumptions' hook: Font of Anger's extra Fire for the minion copies standing in its Font at the boss (see above).
    `found`: the build's enabled skills (models.Skill); `minion_rows()`: Assumptions.minion_rows' table (or {})."""
    from builder.search import models
    if not rules10.on() or FONT_OF_ANGER_ENTRY in forbidden:
        return [], []
    try:
        rows = build.call("activeSkills", supportStats=[FONT_OF_ANGER_STAT, FONT_OF_ANGER_RADIUS_STAT])
        rows = rows.get("skills", rows) if isinstance(rows, dict) else rows
    except Exception:  # (a stand-in build in a unit test)
        return [], []
    fonts = [(r["name"], number((r.get("supportStats") or {}).get(FONT_OF_ANGER_STAT)),
              number((r.get("supportStats") or {}).get(FONT_OF_ANGER_RADIUS_STAT)) / 10)
             for r in rows or [] if not r.get("disabled") and number((r.get("supportStats") or {}).get(FONT_OF_ANGER_STAT)) > 0]
    if not fonts:
        return [], []
    totem, pct, radius = max(fonts, key=lambda f: (f[1], f[2]))
    radius = radius or 4.0
    copies = sorted({(s.name, s.group) for s in found or [] if getattr(s, "summon", None) and s.group is not None},
                    key=lambda c: (c[0], c[1]))
    label = f"{totem}: Font of Anger's extra Fire for your minions*"
    if not copies:
        return [], [{"label": label, "value": "0 (no minion)", "entry": FONT_OF_ANGER_ENTRY, "confidence": "HIGH",
                     "basis": ("Font of Anger (1.0) grants its Fire to Allies in its Font, and you are not your own Ally "
                               "(KeywordPopups Allies): the build has no minion, so nothing")}]
    try:
        config = build.call("getConfig") or {}
        config = config.get("input", config) if isinstance(config, dict) else {}
        player = number(config.get("enemyDistance")) / 10
    except Exception:
        player = 0.0
    apart = player if player > 0 else models.MINION_STANDOFF / 10
    try:
        table = minion_rows() or {}
    except Exception:
        table = {}
    from builder.search.assumptions import copy_row
    mods, inside, outside = [], [], []
    for name, group in copies:
        row = copy_row(table, (name, group))
        place = {"melee": row.get("minionMelee"), "range": row.get("minionRange")} if row.get("minionRange") else None
        if not models.in_font(place, name, apart, radius):
            outside.append(name)
            continue
        inside.append(name)
        mods += models.in_group([models.line(FONT_OF_ANGER_LINE, pct, skill=name, tag=FONT_OF_ANGER_ENTRY)], group, {name})
    return mods, [{"label": label,
                   "value": (f"+{pct:g}% of Damage as extra Fire with Attacks: {', '.join(sorted(set(inside)))}"
                             if inside else "0 (no minion stands in its Font)"),
                   "entry": FONT_OF_ANGER_ENTRY, "confidence": "MEDIUM-LOW",
                   "basis": (f"Font of Anger (1.0): Allies in its {radius:g} m Font gain {pct:g}% of Damage as extra Fire "
                             f"with Attacks; you are not your own Ally (KeywordPopups), so your minions only (UNVERIFIED for totems: totems are allied "
                             f"constructs, so an attack totem in the Font may gain it too, not counted). The totem "
                             f"dropped at the boss (as Font of Blood, MEDIUM-LOW), up while it stands (re-placed at once); "
                             f"in its Font: {', '.join(sorted(set(inside))) or 'none'}"
                             + (f"; outside it (ranged, apart from the boss): {', '.join(sorted(set(outside)))}"
                                if outside else "") + "; PoB maps neither stat"),
                   "play": f"Font of Anger: drop {totem} where your minions fight the boss"}]



# ---- R10 GEMR3 (16 Dec 2026): Growing Storm (1.0 stub support; UNDER or OVER by reader) ----
# 1.0 sup_int.lua SupportGrowingStormsPlayer (requires Area AND Storm): skill_area_of_effect_+%_per_second_of_storm_
# current_lifetime_up_to_cap 10, ..._from_storm_current_lifetime_cap 100: "Supported Storm Skills gain 10% increased area
# of effect per second, up to 100%" (gem_stat_descriptions). PoB maps neither stat (checked: vendor SkillStatMap.lua /
# Modules grep of both ids; the overlay entry has no statMap); no reader of ours (checked: git grep builder / engine / lane
# tips for growing / storm_current_lifetime: none). A storm's area moves numbers only where a reader ties its hits to its
# radius; those readers (by meaning: every bosses.stay_share / firestorm_landing user over a storm's radius):
#   - the placed-area rule (assumptions' PLACED_SKILLS loop: Tornado, Thunderstorm as a main): the boss STAYS in a larger
#     area longer: the life's mean area (growing_storm_scale "mean");
#   - Firestorm's main model (models.firestorm_infusion_model, GEM50): its bolts land evenly over its disc, so the same
#     bolts over a larger disc hit the boss less, while each bolt's own impact area grows too (both radii scaled: "increased
#     area" reaches every area of the skill): the life's harmonic mean area ("harmonic", the lower reading for that reader,
#     which also reads the stay from the same radius);
#   - NOT read (a GAP, said): conditions.lingering_hits (a SIDE storm's hits on the boss's ailment bars), storm_stay
#     (Tempest Caller's Elemental Storm: not a Storm-type skill, so not supported).
# "Increased" adds to the skill's other increases: the area factor at t s is (M + a(t) / 100) / M, M PoB's AreaOfEffectMod
# for the main skill (its increases and mores together: taking it all as increases is the lower reading), 1 for a side
# group. a(t) = min(per x t, cap) over the storm's life (its Duration, or the time between your uses if shorter); the radius
# x sqrt(the factor).
GROWING_STORM_ENTRY = "model-gemr3-growing-storm"
GROWING_PER_STAT = "skill_area_of_effect_+%_per_second_of_storm_current_lifetime_up_to_cap"
GROWING_CAP_STAT = "skill_area_of_effect_+%_from_storm_current_lifetime_cap"


def growing_storm_stats(build, group: int | None) -> tuple[float, float] | None:
    """(per second %, cap %) of the Growing Storm supporting socket group `group`, None without one (1.0 rules only)."""
    if group is None or not rules10.on():
        return None
    try:
        rows = build.call("activeSkills", supportStats=[GROWING_PER_STAT, GROWING_CAP_STAT])
        rows = rows.get("skills", rows) if isinstance(rows, dict) else rows
    except Exception:  # (a stand-in build in a unit test)
        return None
    for r in rows or []:
        held = r.get("supportStats") or {}
        if r.get("group") == group and not r.get("disabled") and number(held.get(GROWING_PER_STAT)) > 0:
            return number(held.get(GROWING_PER_STAT)), number(held.get(GROWING_CAP_STAT))
    return None


def growing_storm_scale(per: float, cap: float, life: float, kind: str = "mean", area_mod: float = 1.0) -> float:
    """The RADIUS multiplier for a storm living `life` s under Growing Storm (see above): sqrt of the life's mean area
    factor ("mean": a stay reader) or its harmonic mean ("harmonic": an even-landing reader); `area_mod` PoB's
    AreaOfEffectMod (the base the increases add to)."""
    if per <= 0 or cap <= 0 or life <= 0:
        return 1.0
    m = max(number(area_mod), 1.0) * 100.0  # (the other increases, in %, plus 100)
    t1 = cap / per
    if kind == "mean":
        return math.sqrt(1.0 + escalating_mean(per, cap, life) / m)
    ramp = min(life, t1)
    inverse = (m / per) * math.log(1.0 + per * ramp / m) + max(life - t1, 0.0) / (1.0 + cap / m)
    return math.sqrt(life / inverse) if inverse > 0 else 1.0


def growing_storm_note(name: str, per: float, cap: float, life: float, scale: float, kind: str) -> dict:
    """The play note for a Growing Storm reader (one per reader that applied it)."""
    return {"label": f"{name}: Growing Storm's area over each storm's life*",
            "value": f"radius x{scale:.3f} ({'its mean' if kind == 'mean' else 'its harmonic mean'} area)",
            "entry": GROWING_STORM_ENTRY, "confidence": "MEDIUM-LOW",
            "basis": (f"Growing Storm (1.0): +{per:g}% increased area a second, up to {cap:g}% (game data; PoB maps "
                      f"neither stat); each storm lives {life:.2f} s: "
                      + ("the boss stays in the larger area longer (the life's mean area)" if kind == "mean" else
                         "its bolts land evenly over a larger disc, so fewer on the boss (the life's harmonic mean area, "
                         "the lower reading here)")
                      + "; the other increases from PoB's AreaOfEffectMod (the main) or none (a side group)"),
            "play": f"Growing Storm: let each {name} grow; recasting early resets its area"}


# (R10 GEMR4, 16 Dec; PARSE6's FOR GEM: an UNDERCOUNT) Fangs of Agnar (1.0, granted by the unique Agnar: Gems.lua
# SkillGemFangsOfAgnar, act_str.lua FangsOfAgnarDividePlayer): "Swing your Sword once to each side, creating two walls of
# fang-like Ice Crystals before you. Then coat your blade in ice before Slamming it down, dealing damage and destroying
# Crystals in the area." Three damaging sets (game data, checked against poe2db /us/Fangs_of_Agnar 16 Dec): Slam 612% at
# 20 ("Impact radius is 5 metres", "Hits destroy Ice Crystals", 70% Physical to Cold), Crystal 102% ("Explosion radius
# is 5 metres", "Wall is 8 metres long", 5 s, secondary radius 2 m undescribed, 100% to Cold), Swing 234% ("Radius is
# 2.5 metres", 50% to Cold). PoB scores one set a use (POE2T29498: Slam 202.9 / Crystal 34.8 / Swing 100.2 DPS); none of
# our multi-set or Ice Crystal readers names it (checked: git grep Agnar / FangsOfAgnar over builder, engine, ledger and
# every lane branch: parse-3's parse5_lines reads Agnar's weapon lines only; MULTI_SET_SKILLS, CRYSTAL_WALLS and
# ICE_CRYSTAL_SETS don't list it, so nothing else counts its crystals).
# One use = the Slam + both Swings + one Crystal explosion per crystal the Slam destroys within reach of the boss.
# - Both Swings on the boss (MEDIUM-LOW: a sweep to each side of a target in front; row: one swing).
# - The crystals: 2 walls of wall length (8 m x (1 + wall_maximum_length_+%)) / models.CRYSTAL_SPACING (0.8 m, GEM75's)
#   crystals. Where the walls stand is not in the data (LOW, RE-CHECK at 1.0, r10/recheck/GEMR4.md): taken as each wall
#   running out from the player at 45 degrees off the facing ("to each side", "before you"), the Slam landing on the boss
#   FANGS_STANDOFF m + the boss's hit radius ahead. A crystal counts when it is inside the Slam's radius (destroyed) and
#   its explosion (the Crystal set's radius, PoB's, + the boss's hit radius) reaches the boss. At base: 8 of 10 a wall.
#   Rows: the 2 m secondary radius as the explosion (the lower), every crystal (the walls through the Slam: the upper).
FANGS_OF_AGNAR = "Fangs of Agnar"
FANGS_ENTRY = "model-gemr4-fangs-of-agnar"
FANGS_SETS = ("Slam", "Crystal", "Swing")
FANGS_WALL_M = 8.0  # (wall_maximum_length 80, a constant stat on all three sets: game data, poe2db "Wall is 8 metres long")
FANGS_WALLS = 2
FANGS_SWINGS = 2
FANGS_WALL_ANGLE = 45.0  # (degrees off the facing: LOW, see above)
FANGS_STANDOFF = 1.6  # (m: the player's distance to the boss's edge, a Two Hand Sword's base Range 16 read as 1.6 m: LOW)
FANGS_SECONDARY_M = 2.0  # (active_skill_base_secondary_area_of_effect_radius 20 on the Crystal set; undescribed)
# (FIX3, U417; AUD1, 31 Dec: LIKELY an OVERCOUNT of x1.3 to x1.4) The explosion's size: the Crystal set (GrantedEffectStatSets
# FangsOfAgnarCrystalPlayer, 27643583) has ONE radius of its own, the secondary 20 = 2 m; the 5 m Path of Building and the tooltip give it is
# the Slam's active_skill_base_area_of_effect_radius 50, handed down because the set doesn't drop it. The other skill whose second set is an
# Ice Crystal's explosion, the infused Frost Wall (FrostWallInfusedPlayer: secondary 28, the first radius handed down), says "Explosion radius"
# of its SECONDARY radius (frost_wall_new/statset_1.csd), and a plain Frost Wall's crystals explode at 2 m too. For 5 m speaks the
# tooltip: fangs_of_agnar/statset_1.csd prints "Explosion radius" of the first radius (poe2db the same). UNVERIFIED either way without a
# look in game, and the search runs after the higher one: the 2 m is the headline, the 5 m a row. POE2_FANGS_CRYSTAL=0: 5 m, as before.
FANGS_OWN_RADIUS = os.environ.get("POE2_FANGS_CRYSTAL", "1") != "0"


def fangs_crystals(per_wall: float, slam_r: float, reach: float, centre: float, angle: float = FANGS_WALL_ANGLE,
                   spacing: float | None = None) -> int:
    """Crystals of ONE wall of `per_wall` crystals (from the player, at `angle` degrees off the facing, one each
    `spacing` m) inside the Slam's radius `slam_r` around the boss `centre` m ahead and within `reach` m of him."""
    from builder.search import models
    spacing = spacing or models.CRYSTAL_SPACING
    a = math.radians(angle)
    got = 0
    for k in range(int(max(number(per_wall), 0.0) + 1e-9)):
        s = (k + 0.5) * spacing
        dist = math.hypot(s * math.cos(a) - centre, s * math.sin(a))
        if dist <= slam_r and dist <= reach:
            got += 1
    return got


# (FIX5, U446; LOOP1's find of 31 Dec 2026, an UNDERCOUNT, large) The crystals its own Slam destroys feed Verglas, which read those of
# every other maker only. Game 27643583, FangsOfAgnarDividePlayer: "Hits destroy Ice Crystals" and frost_wall_maximum_life on the Slam's
# own set (12,714 at gem level 20; poe2db Fangs_of_Agnar the same), SupportVerglasPlayer 1 % for each 2,000 Life, 6 s, on "Skills you use
# yourself which can Hit". Destroyed: every crystal inside the Slam (fangs_crystals), whether its explosion reaches the boss or not. The
# uses come one after the other, so at a use the earlier ones of the past 6 s count, not the one under way: 6 s x uses a second less half a
# use. POE2_FANGS_VERGLAS=0: as before.
FANGS_VERGLAS = os.environ.get("POE2_FANGS_VERGLAS", "1") != "0"


def fangs_shatter(uses: float, sets: list[dict], wall_pct: float, boss_r: float, life: float, how: str, own: bool = True) -> tuple | None:
    """(name, uses a second whose crystals count, a crystal's Life, how, False, crystals a use) for models.verglas_model's `others`; None
    without a use or a Life. `own`: Fangs of Agnar is the supported skill itself (else a side skill, its uses random against the main's)."""
    from builder.search import models
    if not FANGS_VERGLAS or uses <= 0 or life <= 0:
        return None
    slam = next((s for s in sets or [] if s.get("label") == "Slam"), {})
    slam_r = number(slam.get("AreaOfEffectRadius")) / 10 or 5.0
    per = FANGS_WALL_M * max(0.0, 1.0 + number(wall_pct) / 100.0) / models.CRYSTAL_SPACING
    broken = FANGS_WALLS * fangs_crystals(per, slam_r, math.inf, FANGS_STANDOFF + max(number(boss_r), 0.0))
    if broken <= 0:
        return None
    window = models.VERGLAS_SECONDS
    counted = max(uses * window - 0.5, 0.0) / window if own else uses
    half = models.verglas_expected([(counted, life * broken / 2)])
    return (FANGS_OF_AGNAR, counted, life, f"{how}: {uses:.2f} uses a second" + (
        f", less half a use in each {window:g} s (the use under way breaks its crystals too late for itself)" if own else "")
        + f"; the Slam destroys {broken} of its {FANGS_WALLS} walls' ~{per:.1f} crystals each (one each {models.CRYSTAL_SPACING:g} m, the walls' "
        f"place LOW); row: half as many crystals a wall +{half:.1f}%", False, float(broken))


def fangs_of_agnar_model(main: str | None, scored: str | None, sets: list[dict], wall_pct: float = 0.0,
                         boss_r: float = 0.0, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(see above) One Fangs of Agnar use's sets on the boss: a DPS MORE of (Slam + 2 Swings + N Crystals) over the
    scored set's DPS (`sets`: the bridge's setRates for its group), N + 3 hits a use for the hit readers."""
    from builder.search import models
    if main != FANGS_OF_AGNAR or not rules10.on() or FANGS_ENTRY in forbidden:
        return [], []
    by = {s.get("label"): s for s in sets or []}
    dps = {k: number((by.get(k) or {}).get("TotalDPS")) for k in FANGS_SETS}
    if scored not in FANGS_SETS or dps.get(scored, 0) <= 0 or any(v <= 0 for v in dps.values()):
        return [], []
    slam_r = number(by["Slam"].get("AreaOfEffectRadius")) / 10 or 5.0
    blast_r = number(by["Crystal"].get("AreaOfEffectRadius")) / 10 or 5.0
    boss_r = max(number(boss_r), 0.0)
    per = FANGS_WALL_M * max(0.0, 1.0 + number(wall_pct) / 100.0) / models.CRYSTAL_SPACING
    centre = FANGS_STANDOFF + boss_r
    small_r = FANGS_SECONDARY_M * blast_r / 5.0  # (your area modifiers in, as they are in PoB's 5 m)
    whole = FANGS_WALLS * fangs_crystals(per, slam_r, blast_r + boss_r, centre)
    low = FANGS_WALLS * fangs_crystals(per, slam_r, small_r + boss_r, centre)
    n = low if FANGS_OWN_RADIUS else whole
    high = FANGS_WALLS * int(per + 1e-9)
    total = lambda swings, crystals: dps["Slam"] + swings * dps["Swing"] + crystals * dps["Crystal"]
    more = total(FANGS_SWINGS, n) / dps[scored]
    row = lambda swings, crystals: f"x{total(swings, crystals) / dps[scored]:.3f}"
    mod = models.with_per_use(models.raw_mod("DPS", "MORE", 100 * (more - 1), main, tag=FANGS_ENTRY),
                              1 + FANGS_SWINGS + n)
    return [mod], [{
        "label": f"{main}: one use performs its Slam, both Swings and the Ice Crystals' explosions*",
        "value": f"x{more:.3f} ({n} crystal explosions on the boss a use)", "entry": FANGS_ENTRY,
        "confidence": "LOW (the walls' placement; the sets' damage is PoB's own, per set)",
        "basis": (f"PoB scores the {scored} alone ({dps[scored]:,.0f} DPS); a use does the Slam ({dps['Slam']:,.0f}), "
                  f"{FANGS_SWINGS} Swings ({dps['Swing']:,.0f} each) and destroys the crystals of its {FANGS_WALLS} "
                  f"walls of ~{per:.1f} (8 m x wall length {number(wall_pct):+g}%, one each "
                  f"{models.CRYSTAL_SPACING:g} m) inside its {slam_r:.1f} m Slam, each exploding "
                  f"({dps['Crystal']:,.0f} each, {small_r if FANGS_OWN_RADIUS else blast_r:.1f} m + the boss's {boss_r:g} m): "
                  f"{n} on the boss, the walls "
                  f"taken at {FANGS_WALL_ANGLE:g} degrees off your facing with the boss {centre:.1f} m ahead (LOW: the "
                  f"game data doesn't place them; RE-CHECK at 1.0). Rows: the explosion {small_r:.1f} m, the crystals' own radius in the "
                  f"game's data ({low} crystals) {row(FANGS_SWINGS, low)}, or {blast_r:.1f} m, the tooltip's, which is the Slam's handed down "
                  f"({whole}) {row(FANGS_SWINGS, whole)} (UNVERIFIED which); every crystal ({high}) {row(FANGS_SWINGS, high)}; one "
                  f"Swing on the boss {row(1, n)}"),
        "play": f"Fight {main} at melee range: both Swings, then the Slam on the boss to shatter the walls beside him"}]


# (R10 GEMR4, 16 Dec; stub_damage_unread_10.tsv's next row: an UNDERCOUNT) Lundara's Gale (1.0 sup_int.lua
# SupportLundarasGalePlayer, requires Storm): "Supports Storm Skills, causing them to Trigger Gale repeatedly for their
# duration, firing twisters that deal spell damage and gain extra damage from Elemental Ground Surfaces";
# support_lundaras_gale_base_repeat_interval_ms 2500 and ..._cooldown_recovery_modifiers_also_apply_to_repeat_interval.
# Gale (act_int.lua TriggeredLundarasGalePlayer): 5 twisters (base_number_of_projectiles) novaed from the storm over
# 2.2 s, each 2 s (base_skill_effect_duration), 0.5 m, hitting a target once each 0.66 s (twister_hit_interval_ms 660).
# PoB gives Gale no trigger rate (POE2T31001: Firestorm + the support, Gale's useRates speed 0, TotalDPS 0), so the
# support only cost Firestorm (27.35 -> 19.59 DPS) and was never worth it. Readers searched first: none (git grep
# lundara / Gale / repeat_interval over builder, engine, ledger and the lane tips: recovery.twister_hits is Twister's own,
# models.repeat_interval_model Tempest Bell's).
# Model, per storm group the score counts (the main; a Full DPS group while the score reads it):
# - each storm lives T = min(its Duration (PoB's), LIMIT / its uses a second) (a recast past its Limit replaces it;
#   LG_LIMIT 1 is every storm's base limit (firestorm_max_number_of_storms 1, number_of_tornados_allowed 1, Thunderstorm's
#   Limit 1); a limit-raising modifier isn't read: an UNDERCOUNT, said);
# - it triggers a Gale each I = 2.5 s / Cooldown Recovery (the main's PoB value; a side group's not read: 1, the lower),
#   the first ONE INTERVAL after it appears (MEDIUM-LOW, the usual "every N seconds" timing; RE-CHECK at 1.0; row: the
#   first at once, one more a storm): floor(T / I) a storm, Gales a second = uses x floor(T / I). A storm recast faster
#   than I triggers none: the play row says how often to recast instead;
# - hits on the boss a Gale: recovery.twister_hits' reading at Gale's own numbers (one hit, plus the roaming twisters'
#   passes through the boss over their life at the 0.66 s interval, x the boss's stay in their roam space; LOW, rows:
#   every twister's launch on the boss, x5, capped at the Gale's 0.66 s lock: 4 in 2 s, GEMR5 C14);
# - each hit Gale's PoB average hit x its hit chance. Not counted: its 50% extra damage of a matching Elemental Ground
#   ("twister_gain_%_elemental_damage_of_corresponding_type", Condition TwisterFire / Cold / Lightning, no box of ours
#   sets it: an UNDERCOUNT for a build that makes Ground, said in the note).
LUNDARAS_GALE = "Lundara's Gale"
GALE_SKILL = "Gale"
LG_ENTRY = "model-gemr4-lundaras-gale"
LG_INTERVAL = 2.5  # (support_lundaras_gale_base_repeat_interval_ms 2500)
LG_HIT_INTERVAL = 0.66  # (twister_hit_interval_ms 660)
LG_LIMIT = 1.0
LG_TWISTERS, LG_DURATION, LG_RADIUS = 5.0, 2.0, 0.5  # (game data: the base values when PoB gives none)


def gale_hits(count: float, duration: float, radius: float, boss_r: float, stay: float = 1.0) -> tuple[float, float]:
    """(hits on the boss a Gale: the headline, the every-launch row) for `count` twisters of `duration` s and `radius` m
    (recovery.twister_hits' reading at Gale's 0.66 s interval, `stay` the boss's share in their roam space)."""
    from builder.search import recovery
    count, duration = max(number(count), 1.0), max(number(duration), 0.0)
    k = math.floor(duration / LG_HIT_INTERVAL + 1e-9) + 1
    rho = max(number(radius), 0.0) + max(number(boss_r), 0.0)
    area = math.pi * recovery.TWISTER_ROAM ** 2
    still = 1 + (k - 1) * (1 - math.exp(-count * 2 * rho * recovery.TWISTER_SPEED * LG_HIT_INTERVAL / area))
    # (GEMR5, RESEARCH116 C14: "Twisters fired from the same Trigger can Hit the same target no more than once every
    # 0.66 seconds": the lock is the Gale's, so its twisters together hit the boss at most k times; the every-launch
    # row was `count`, 5, above that)
    return 1 + (still - 1) * min(max(number(stay), 0.0), 1.0), min(count, float(k))


def lundaras_gale_model(storm: str, uses: float, duration: float, recovery: float, hit: float, hits: float,
                        every_launch: float, limit: float = LG_LIMIT, pob: float = 0.0) -> tuple[float, dict | None]:
    """(added DPS, note) for one storm group's Gales (see above)."""
    uses, duration, hit = max(number(uses), 0.0), max(number(duration), 0.0), max(number(hit), 0.0)
    if uses <= 0 or duration <= 0:
        return 0.0, None
    life = min(duration, max(number(limit), 1.0) / uses)
    interval = LG_INTERVAL / max(number(recovery), 0.1)
    per = math.floor(life / interval + 1e-9)
    dps = uses * per * hits * hit
    row = lambda p, h: uses * p * h * hit
    let_live = math.floor(duration / interval + 1e-9) / duration * hits * hit  # (recast each Duration: its Gales only)
    took = f"PoB rates Gale at {pob:,.1f} DPS, taken out. " if pob > 0 else ""
    return dps, {
        "label": f"{LUNDARAS_GALE}: Gales from your {storm}*", "value": f"{dps:,.1f} DPS",
        "entry": LG_ENTRY, "confidence": "LOW (the first Gale's timing; the twisters' hits on the boss)",
        "entry_cut": {GALE_SKILL: pob} if pob > 0 else {},
        "basis": (took + f"Each {storm} lives {life:.2f} s (its {duration:.2f} s Duration, or replaced at its Limit "
                  f"{max(number(limit), 1.0):g} by your {uses:.3f} casts a second) and triggers a Gale each {interval:.2f} s "
                  f"(2.5 s / Cooldown Recovery x{max(number(recovery), 0.1):.2f}), the first one interval in: {per} a "
                  f"storm; {hits:.2f} twister hits on the boss a Gale (5 twisters at a 0.66 s hit interval, "
                  f"recovery.twister_hits' reading) at {hit:,.1f} each (PoB's). Rows: the first Gale at once "
                  f"{row(per + 1, hits):,.1f} DPS; every twister's launch on the boss ({every_launch:g} a Gale) "
                  f"{row(per, every_launch):,.1f} DPS. Not counted: its 50% extra damage of a matching Elemental "
                  f"Ground (no box of ours sets it: an UNDERCOUNT for a build making Ground); a Limit-raising "
                  f"modifier (not read)"),
        "play": (f"Let each {storm} live: a Gale comes every {interval:.2f} s while it lasts ({per} a storm at your "
                 f"recast rate; recasting only as it ends: {let_live:,.1f} DPS of Gales)")}


def lundaras_gale(build, main, stats, cut=None) -> tuple[float, list[dict]]:
    """(added DPS, notes) for Lundara's Gale in each enabled group the score counts (the main; a Full DPS group while
    the score reads it): lundaras_gale_model at the storm's own uses, Duration and PoB's Gale hit."""
    from builder.search import assumptions as asm, bosses, conditions as conditions_mod, models, recovery
    if not rules10.on():
        return 0.0, []
    full = bool(getattr(build.objective, "full", False))
    main_group = build.main_group()
    main_index = main_group["index"] if main_group else None
    boss_name = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
    boss_r = bosses.hit_radius({"_boss": boss_name})[0]
    total, notes = 0.0, []
    for group in build.groups():
        if not group.get("enabled"):
            continue
        gems = {x.get("name") for x in group.get("gems") or [] if x.get("enabled", True)}
        skills = group.get("skills") or []
        n = next((i for i, x in enumerate(skills, 1) if x.get("name") == GALE_SKILL), 0)
        src = next((i for i, x in enumerate(skills, 1) if x.get("name") != GALE_SKILL and not x.get("disabled")), 0)
        if LUNDARAS_GALE not in gems or not n or not src:
            continue
        in_full = bool(group.get("fullDPS"))
        grow = next(iter(build.call("useRates", indices=[group["index"]], actives=[n])["rates"]), None) or {}
        pob = number(grow.get("TotalDPS")) if in_full else 0.0
        if pob > 0 and cut is not None:
            cut({GALE_SKILL: pob})
        own_main = group["index"] == main_index
        if not own_main and not (in_full and full):
            continue
        storm = skills[src - 1]["name"]
        srow = next(iter(build.call("useRates", indices=[group["index"]], actives=[src])["rates"]), None) or {}
        if own_main:
            uses = number(stats.get("Speed")) * asm.main_use_cut(build)
            rec = (number(getattr(main, "cooldown_recovery", 1.0)) or 1.0) if main is not None else 1.0
        else:
            uses, _, _ = conditions_mod.skill_use_rate({**srow, "repeats": 1}, models.press_choices(build))
            rec = 1.0
        gsets = build.call("setRates", index=group["index"], active=n).get("sets") or [{}]
        gs = gsets[0] if gsets else {}
        count = number(gs.get("ProjectileCount")) or LG_TWISTERS
        life = number(gs.get("Duration")) or number(grow.get("duration")) or LG_DURATION
        radius = number(gs.get("AreaOfEffectRadius")) / 10 or LG_RADIUS
        stay, _, _ = recovery.twister_stay({"_boss": boss_name}, life)
        hits, launch = gale_hits(count, life, radius, boss_r, stay)
        hit = number(grow.get("AverageHit")) * (number(grow.get("HitChance")) or 100.0) / 100.0
        dps, note = lundaras_gale_model(storm, uses, number(srow.get("duration")), rec, hit, hits, launch, pob=pob)
        if note is not None:
            note.pop("entry_cut", None)  # (cut above)
            total, notes = total + dps, notes + [note]
    return total, notes


# (R10 GEMR4, 16 Dec; stub_damage_unread_10.tsv's next row) Resilient Shades I / II (1.0 sup_int.lua
# SupportResilientShadesPlayer / ...Two, requires CreatesShades): support_shade_maximum_life_+%_final 50 (both), II also
# support_shade_all_elemental_resistance_% 30. PoB maps neither (no SkillStatMap entry: checked, the overlay's sup_int.lua
# rows carry no statMap); no reader of ours (checked: git grep shade_maximum_life / Resilient Shades over builder,
# engine and the 40 newest branches). Where a Shade's Life moves the score: Perfect Crime's soak (preview.infiltrator
# .perfect_crime_soak: Shades die after ceil(Life / 20% of a landing Hit) Hits, so fewer Shades at an Ambush). There the
# Life takes x(1 + 0.5 x the share of the build's Shade-making groups that carry the support) (each group's Shades alike:
# the share by groups, not by Shades made, LOW). Not counted (said): II's +30% Elemental Resistances (the soak is the Hit
# "after your mitigation" taken from the Shade's Life, so the Shade's own resistances are not read: UNVERIFIED); Void
# Illusion's Shades, read as destroyed by any boss use (models.copies_destroyed), where Life isn't read.
RESILIENT_SHADES = {"Resilient Shades I": 50.0, "Resilient Shades II": 50.0}  # (support_shade_maximum_life_+%_final)
SHADE_MAKER_TYPE = "CreatesShades"


def resilient_shades_life(build) -> tuple[float, str]:
    """(the Shades' Life multiplier, how): 1 + more x the share of enabled Shade-making groups (a skill of type
    CreatesShades, ctx.gems / any_gems) whose gems hold Resilient Shades I / II (see above)."""
    if not rules10.on():
        return 1.0, ""
    ctx = getattr(build, "ctx", None)
    gems_of = lambda n: (getattr(ctx, "gems", None) or {}).get(n) or (getattr(ctx, "any_gems", None) or {}).get(n) or {}
    try:
        groups = [g for g in build.groups() if g.get("enabled")]
    except Exception:  # (a stand-in build in a unit test)
        return 1.0, ""
    makers, held = 0, []
    for g in groups:
        names = {x.get("name") for x in g.get("skills") or [] if not x.get("disabled")}
        if not any(SHADE_MAKER_TYPE in (gems_of(n).get("skillTypes") or []) for n in names):
            continue
        makers += 1
        got = [RESILIENT_SHADES[x["name"]] for x in g.get("gems") or []
               if x.get("name") in RESILIENT_SHADES and x.get("enabled", True)]
        if got:
            held.append(max(got))
    if not makers or not held:
        return 1.0, ""
    factor = 1.0 + sum(held) / 100.0 / makers
    return factor, (f"x{factor:.2f} from Resilient Shades ({len(held)} of {makers} Shade-making group(s); 50% more "
                    f"Life on their Shades, the share by groups: LOW)")


# (R10 GEMR5, 16 Dec; stub_damage_unread_10.tsv row 34) See Red (1.0 sup_str.lua SupportSeeRedPlayer, Attack + Hit):
# "Bleeding inflicted with Supported Skills lasts significantly longer, but targets you inflict Bleeding onto with
# Supported Skills will move and Attack faster": base_bleed_duration_+% 50 (PoB maps it), bleeding_monsters_attack_speed_+%
# 15 and bleeding_monsters_movement_velocity_+% 15 (PoB maps neither: the overlay's row carries no statMap, and no
# SkillStatMap entry holds bleeding_monsters; no reader of ours: checked git grep bleeding_monsters / SeeRed / See Red
# over builder, engine, ledger and the lane tips mech-r1 gem-10 items-17 pbexport-8 roles-1 parse-3 fixup-2 main). So
# the support's +50% Bleed duration was counted and its drawback was not (an OVERCOUNT of the support).
# Model: the boss attacks 15% faster while it Bleeds from a supported skill. PoB times the boss's hits by enemySkillTime =
# 0.7 s / (1 + the enemy's Speed INC) (CalcDefence 3427-3429), which every "boss hit" model reads; a 15% faster attack
# rate on the boss's attacks only, for the share of the fight it Bleeds from a supported skill, raises its hit rate by
# 15% x its attack share x that Bleeding share (rate-weighted; exact as a mean rate): one enemy Speed INC of that size.
# - Attack share: pobafix4.ATTACK_SHARE's first column (RESEARCH9's skill mix, LOW as a share of hits); a boss with no
#   row (the worst-case pinnacle) the highest share of the table (a drawback at its worst, pobafix4's rule).
# - Bleeding share: the main skill's own Bleeds where its group holds See Red (conditions.ailment_uptime on
#   assumptions.snap_stats: its hits at its share of the fight); a side group holding it: its uses a second x HitChance,
#   each taken to Bleed where PoB gives the group Bleed DPS (its chance per hit isn't published by the bridge: the upper
#   reading, LOW), at 5 s x 1.5 (See Red's own +50%; the group's other duration lines not read). Sources independent.
# Not counted (said): the boss moving 15% faster (no reader of the boss's movement speed: checked git grep boss movement
# / EnemyMovement over builder / engine; the boss's walks are read as relocations, models.boss_moves, not speed).
SEE_RED = "See Red"
SEE_RED_ATTACK_SPEED = 15.0  # (bleeding_monsters_attack_speed_+%, the 1.0 overlay game-27404403)
SEE_RED_MOVE_SPEED = 15.0  # (bleeding_monsters_movement_velocity_+%: not read, see above)
SEE_RED_DURATION = 50.0  # (base_bleed_duration_+%: PoB's own)
SEE_RED_TAG = "GEMR5SeeRed"
SEE_RED_ENTRY = "model-gemr5-see-red"


def see_red_attack_share(boss: str) -> tuple[float, str]:
    """(the boss's attacks as a share of its hits, how): pobafix4.ATTACK_SHARE's, else the table's highest."""
    from builder.search import pobafix4
    if boss in pobafix4.ATTACK_SHARE:
        return pobafix4.ATTACK_SHARE[boss][0], f"{boss}'s attacks {pobafix4.ATTACK_SHARE[boss][0]:.0%} of its hits"
    top = max(v[0] for v in pobafix4.ATTACK_SHARE.values())
    return top, f"no skill mix for {boss}: the presets' highest attack share {top:.0%} (a drawback at its worst)"


def see_red_model(bleeding: float, attack_share: float, how: str, share_how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the enemy Speed INC of See Red's drawback (see above) at `bleeding` (0-1) and `attack_share`."""
    from builder.search.models import raw_mod
    bleeding, attack_share = max(0.0, min(1.0, bleeding)), max(0.0, min(1.0, attack_share))
    inc = SEE_RED_ATTACK_SPEED * attack_share * bleeding
    label = "See Red: the Bleeding boss attacks faster*"
    basis = (f"See Red's drawback: targets Bleeding from supported skills Attack {SEE_RED_ATTACK_SPEED:g}% faster (the 1.0 "
             f"gem; PoB counts its longer Bleeds, not this). The boss Bleeds from them {bleeding:.0%} of the fight ({how}); {share_how};"
             f" so its hits come {inc:.1f}% faster (PoB's enemySkillTime: every boss-hit model reads it). Not counted: "
             f"it also moves {SEE_RED_MOVE_SPEED:g}% faster (no model reads the boss's movement speed)")
    if inc <= 0:
        return [], [{"label": label, "value": "+0%", "confidence": "LOW", "entry": SEE_RED_ENTRY,
                     "basis": basis + ": no Bleed from a supported skill, no drawback", "play": ""}]
    return [raw_mod("Speed", "INC", inc, tag=SEE_RED_TAG, enemy=True)], [{
        "label": label, "value": f"+{inc:.1f}% boss hit rate", "confidence": "LOW (the boss's attack share)",
        "entry": SEE_RED_ENTRY, "basis": basis,
        "play": (f"See Red trades {SEE_RED_DURATION:g}% longer Bleeds for a faster boss: without it the boss's hits come "
                 f"{inc:.1f}% slower")}]


def see_red(build, main: str | None) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for See Red in the build's enabled groups (see above); nothing without it or under 0.5."""
    from builder.search import assumptions as asm, bosses, conditions as conditions_mod, models
    if not rules10.on():
        return [], []
    try:
        groups = [g for g in build.groups() if g.get("enabled")]
    except Exception:  # (a stand-in build in a unit test)
        return [], []
    main_group = build.main_group()
    main_index = main_group["index"] if main_group else None
    held = [g for g in groups if any(x.get("name") == SEE_RED and x.get("enabled", True) for x in g.get("gems") or [])]
    if not held:
        return [], []
    absent, parts = 1.0, []
    for g in held:
        if g["index"] == main_index:
            stats = {k: v for k, v in asm.snap_stats(build).items() if k not in ("_ailment_others", "_ailment_ground")}
            up = conditions_mod.ailment_uptime(stats, "Bleed")
            parts.append(f"{main or 'the main skill'}'s own Bleeds {up:.0%}")
        else:
            row = next(iter(build.call("useRates", indices=[g["index"]])["rates"]), None) or {}
            if models.number(row.get("BleedDPS")) <= 0:
                continue
            uses = (models.number(row.get("speed")) if row.get("triggered")
                    else conditions_mod.skill_use_rate(row, models.press_choices(build))[0])
            hits = uses * (models.number(row.get("HitChance")) or 100.0) / 100.0
            seconds = conditions_mod.AILMENT_DURATION["Bleed"] * (1 + SEE_RED_DURATION / 100)
            up = 1.0 - math.exp(-hits * seconds)
            parts.append(f"{row.get('name') or 'a side group'} {up:.0%} ({hits:.2f} hits/s, each taken to Bleed: the "
                         f"upper reading, LOW)")
        absent *= 1.0 - max(0.0, min(1.0, up))
    boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
    share, share_how = see_red_attack_share(boss)
    return see_red_model(1.0 - absent, share, "; ".join(parts) or "no supported skill Bleeds", share_how)


# (R10 GEMR5, 16 Dec; stub_damage_unread_10.tsv row 35) Sevira's Malice (1.0 sup_int.lua SupportSevirasMalicePlayer,
# requires Hit; gemFamily BitingFrost; adds SkillConsumesFreeze, so the consumer readers already cut the boss's Freeze):
# "Supports any Skill that Hits, causing it to Consume Freeze on the target to inflict Corrupted Blood. Cannot Support
# Skills that already Consume Freeze." Stats: consume_freeze_on_hit_to_inflict_corrupted_blood_%_damage_dealt 60,
# never_freeze (PoB: CannotFreeze), hits_cannot_consume_corrupted_blood. PoB maps the first and the last to nothing (no
# SkillStatMap entry; no reader of ours: checked readers.sh consume_freeze_on_hit / Sevira / SupportSevirasMalice over
# builder, engine, ledger and the lane tips: only supports_gem2.json's catalog note). An UNDERCOUNT before.
# Model (the rate is the build's own: no Freeze source, nothing):
# - Freezes consumed a second = the build's Freezes a second (build.freeze_rate: every group's buildup; the supported
#   skill itself never Freezes) x the chance a supported hit lands within the Freeze, 1 - e^(-hits x its duration)
#   (hits random in time; models.immobilise_duration at the main's Freeze duration lines, LOW for another group's).
# - Each consuming Hit inflicts 60% of its damage as Corrupted Blood: PoB's AverageHit (after the boss's mitigation).
# - The boss's ONE pool (models.corrupted_blood_extra, with the build's other sources beside it, as bloodbarrier_10),
#   drained only by damage the supported skill's Hits don't deal (hits_cannot_consume_corrupted_blood): FullDPS less the
#   main's hit DPS (PoB's TotalDPS). The drain removes its share of the boss (drain / FullDPS of its Life and Energy
#   Shield) in the same fight time, so the pool runs over that share (LOW: the pool's half-Life cap read on the share).
#   With no other damage the pool never drains: 0, said.
# Main skill only (a side group's consumes not read: said). Not corrected (said): the build's other Corrupted Blood
# sources read the main's hits as draining the pool too (their own models); the 1.0 stat is "of damage dealt" (MEDIUM).
SEVIRAS_MALICE = "Sevira's Malice"
SEVIRAS_MALICE_PCT = 60.0  # (consume_freeze_on_hit_to_inflict_corrupted_blood_%_damage_dealt, the 1.0 overlay)
SEVIRAS_MALICE_ENTRY = "model-gemr5-seviras-malice"


def seviras_malice_model(freezes: float, hits: float, freeze_seconds: float, hit: float, full: float, own: float,
                         life: float, shield: float, other_inflict: float = 0.0, boost: float = 1.0,
                         pct: float = SEVIRAS_MALICE_PCT) -> tuple[float, dict]:
    """(added DPS, note) for Sevira's Malice on the main skill (see above): `freezes` the boss's Freezes a second, `hits`
    the main's landing hits a second, `hit` one hit's damage, `full` FullDPS, `own` the main's hit DPS (no drain),
    `life` / `shield` the boss's pool, `other_inflict` the build's other Corrupted Blood a second."""
    from builder.search import models
    freezes, hits, hit = max(number(freezes), 0.0), max(number(hits), 0.0), max(number(hit), 0.0)
    catch = 1.0 - math.exp(-hits * max(number(freeze_seconds), 0.0))
    consumed = freezes * catch
    inflict = consumed * pct / 100.0 * hit
    drain = max(number(full) - number(own), 0.0)
    label = f"{SEVIRAS_MALICE}: Corrupted Blood from consumed Freezes*"
    basis = (f"Supported hits Consume the boss's Freeze to inflict Corrupted Blood of {pct:g}% of their damage; they never "
             f"Freeze themselves. The build Freezes the boss {freezes:.3f} times a second; a supported hit ({hits:.2f} a "
             f"second) lands within a {number(freeze_seconds):.2f} s Freeze {catch:.0%} of the time: {consumed:.3f} "
             f"consumes a second x {pct:g}% x {hit:,.0f} = {inflict:,.3g} Corrupted Blood a second")
    if inflict <= 0:
        return 0.0, {"label": label, "value": "0", "confidence": "MEDIUM", "entry": SEVIRAS_MALICE_ENTRY,
                     "basis": basis + (": no Freeze from another source, nothing consumed" if freezes <= 0 else
                                       ": the supported skill doesn't hit in the fight, nothing consumed"), "play": (
                         "Pair it with a skill that Freezes the boss: the supported skill can't Freeze")}
    if drain <= 0 or number(full) <= 0 or life <= 0:
        return 0.0, {"label": label, "value": "0", "confidence": "MEDIUM", "entry": SEVIRAS_MALICE_ENTRY,
                     "basis": basis + ("; the supported skill's hits can't remove Corrupted Blood and the build deals "
                                       "no other damage, so the pool never turns into Life lost: 0"),
                     "play": "Other damage (another skill, ailments) is what turns the Corrupted Blood into Life lost"}
    f = min(drain / number(full), 1.0)
    both, how = models.corrupted_blood_extra(other_inflict + inflict, drain, life * f, shield * f, boost)
    alone = (models.corrupted_blood_extra(other_inflict, drain, life * f, shield * f, boost)[0]
             if other_inflict > 0 else 0.0)
    added = max(both - alone, 0.0)
    return added, {
        "label": label, "value": f"+{added:,.1f} DPS", "confidence": "MEDIUM-LOW (the drain's share; the Freeze timing)",
        "entry": SEVIRAS_MALICE_ENTRY, "cb_inflict": inflict,
        "basis": (basis + f"; only the damage its hits don't deal removes it ({drain:,.0f} of {number(full):,.0f} DPS, "
                  f"over that {f:.0%} share of the boss)" + (f", beside the build's other {other_inflict:,.0f} a second"
                                                             if other_inflict > 0 else "") + f": {how}"),
        "play": (f"Freeze the boss with another skill and keep hitting with the supported one; damage from other skills "
                 f"turns the Corrupted Blood into Life lost (without Sevira's Malice: {added:,.1f} DPS less)")}


def seviras_malice(build, main, stats: dict, texts: list[str], other_inflict: float = 0.0) -> tuple[float, list[dict]]:
    """(added DPS, notes) for Sevira's Malice on the main skill's group (see above); 0 elsewhere or under 0.5."""
    from builder.search import assumptions as asm, bosses, conditions as conditions_mod, models
    if not rules10.on() or main is None:
        return 0.0, []
    group = build.main_group() if callable(getattr(build, "main_group", None)) else None
    if not group or not any(x.get("name") == SEVIRAS_MALICE and x.get("enabled", True) for x in group.get("gems") or []):
        return 0.0, []
    own = asm.with_main_share(build, build.call("stats", fields=[
        "AverageHit", "TotalDPS", "FullDPS", "Speed", "HitChance", *models.IMMOBILISE_FIELDS]), main)
    hits = models.hits_per_second(models.at_main_share(own))
    freezes = models.number((getattr(build, "freeze_rate", None) or (0.0,))[0])
    boss = bosses.of(stats)
    pool = conditions_mod.boss_pool(boss.name)
    part = bosses.life_share_of_pool(boss.name)
    k = 1 + models.anaemia_10(texts, stats)[0] / 100
    own_dps = number(own.get("TotalDPS"))  # (as FullDPS holds it: PoB's own, not at the main's share)
    full = number(stats.get("FullDPS")) or number(own.get("FullDPS"))
    if stats.get(models.BLOOD_LOSS):  # (FIX3, U505: both as the score counts them)
        left = models.blood_scale(stats, None, main=True)
        full, own_dps = models.blood_damage(stats), own_dps * (1.0 if left is None else left)
    hit = number(own.get("AverageHit"))
    if hit <= 0 and number(own.get("Speed")) > 0:  # (an attack's top-level AverageHit can be absent, its hands hold it:
        # a use's damage that lands, PoB's TotalDPS / Speed / HitChance; a use of several hits counts as one: LOW)
        hit = number(own.get("TotalDPS")) / number(own.get("Speed")) / ((number(own.get("HitChance")) or 100.0) / 100)
    added, note = seviras_malice_model(freezes, hits, models.immobilise_duration(own, "Freeze"),
                                       hit, full, own_dps, pool * part, pool * (1 - part),
                                       other_inflict, k)
    return added, [note]


# (R10 GEMR5, 16 Dec; stub_damage_unread_10.tsv row 36) Silas' Hunger (1.0 sup_dex.lua SupportSevirasHungerPlayer,
# requires Strike; not Triggered / Persistent / used by proxy; gemFamily BoostedStrike): "Supports Strikes you use
# yourself, providing them a powerful Vampiric Boost at the cost of inflicting Corrupted Blood on you." Stats:
# your_strikes_are_vampirically_boosted, gain_corrupted_blood_%_maximum_life_on_hit 10. PoB maps neither (no SkillStatMap
# entry; no reader of ours: checked readers.sh vampiric / gain_corrupted_blood / SevirasHunger / Silas over builder,
# engine, ledger and the lane tips: the Vampiric readers are r10_models10's timer lines and Feasting Blade, not this gem).
# KeywordPopups VampiricBoost (1.0, research108 new_keywords_1_0.txt): "Vampirically Boosted Skills deal 30% more Physical
# damage and Leech 30% of Physical damage as Life" (r10_models10.VAMPIRIC_*; poe2db's earlier 1.0.0 page read 50% Leech,
# RESEARCH104 R104-4: the game file's 30% taken). KeywordPopups Boosted: "Boosted skills are considered Empowered".
# Model:
# - every use of the supported Strike main is Vampirically Boosted: 30% more Physical and 30% Physical Leech as Life on
#   it, at 1 - Feasting Blade's Blood Harvest share (that model already boosts the Harvest's share: one boost, not two);
#   it joins r10_models10.main_boosted_share's supports (share 1) for the Boosted / Empowered readers;
# - each of its hits gives you Corrupted Blood of 10% of your maximum Life: the hits a second (the main at its share of the
#   fight) x 10% x Life, a second, into boss_hits.corrupted_blood_loss_10's ONE pool (beside the boss's own), which
#   doubles your Life lost to damage up to what is inflicted (1.0.0 line 544; the half-Life cap per pool).
# Not counted (said): Excess Life Recovery clearing it at full Life (as the boss's Corrupted Blood model: an overcount of
# the cost); a side Strike group holding it (main only).
SILAS_HUNGER = "Silas' Hunger"
SILAS_BLOOD_PCT = 10.0  # (gain_corrupted_blood_%_maximum_life_on_hit)
SILAS_TAG = "GEMR5SilasHunger"
SILAS_ENTRY = "model-gemr5-silas-hunger"


def silas_hunger_main(build) -> str | None:
    """The main skill's name when its group holds Silas' Hunger and it is a Strike (under 1.0), else None."""
    if not rules10.on():
        return None
    group = build.main_group() if callable(getattr(build, "main_group", None)) else None
    if not group or not any(x.get("name") == SILAS_HUNGER and x.get("enabled", True) for x in group.get("gems") or []):
        return None
    skills = group.get("skills") or []
    if not skills:
        return None
    name = skills[min(group.get("mainActiveSkill") or 1, len(skills)) - 1].get("name")
    return name if name and is_strike(build, name) else None


def silas_hunger_share(build, main_name: str | None) -> list[tuple[float, str]]:
    """[(1.0, how)] for r10_models10.main_boosted_share's supports when the main is a Silas' Hunger Strike, else []."""
    name = silas_hunger_main(build)
    return [(1.0, f"Silas' Hunger: every {name} use Vampirically Boosted")] if name and name == main_name else []


def silas_hunger_mods(build) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the Vampiric Boost on a Silas' Hunger Strike main (see above)."""
    from builder.search import r10_models10
    from builder.search.models import raw_mod
    name = silas_hunger_main(build)
    if not name:
        return [], []
    harvest = min(max(number(getattr(build, "blood_harvest", 0.0)), 0.0), 1.0)
    s = 1.0 - harvest
    mods = [raw_mod("PhysicalDamage", "MORE", r10_models10.VAMPIRIC_MORE_PHYS * s, skill=name, tag=SILAS_TAG),
            raw_mod("PhysicalDamageLifeLeech", "BASE", r10_models10.VAMPIRIC_LEECH_PHYS * s, skill=name, tag=SILAS_TAG)]
    return mods, [{
        "label": f"{SILAS_HUNGER}: every {name} use Vampirically Boosted*",
        "value": f"x{1 + r10_models10.VAMPIRIC_MORE_PHYS / 100 * s:.2f} Physical", "confidence": "MEDIUM-HIGH",
        "entry": SILAS_ENTRY,
        "basis": (f"KeywordPopups VampiricBoost (1.0): {r10_models10.VAMPIRIC_MORE_PHYS:g}% more Physical damage and Leech "
                  f"{r10_models10.VAMPIRIC_LEECH_PHYS:g}% of Physical damage as Life (poe2db's earlier page: 50% Leech)"
                  + (f"; at {s:.0%}: Feasting Blade's Blood Harvest already boosts {harvest:.0%} of uses" if harvest > 0
                     else "") + ". Its cost, Corrupted Blood of 10% of your maximum Life on each hit, is in the Recovery "
                  "row's Corrupted Blood Life loss"),
        "play": (f"Every {name} use is boosted; each hit also puts Corrupted Blood on you, doubling the Life you lose "
                 "to damage: without the support, no boost and no Corrupted Blood")}]


def silas_hunger_blood(build) -> float:
    """Corrupted Blood a second a Silas' Hunger Strike main inflicts on you: its landing hits a second (at its share of
    the fight) x 10% of your maximum Life; 0 without it."""
    from builder.search import assumptions as asm, models
    if not silas_hunger_main(build):
        return 0.0
    stats = asm.snap_stats(build)
    hits = models.hits_per_second(models.at_main_share(stats))
    life = number(build.call("stats", fields=["Life"]).get("Life"))
    return max(hits, 0.0) * SILAS_BLOOD_PCT / 100.0 * max(life, 0.0)


# (R10 GEMR5, 16 Dec; stub_damage_unread_10.tsv row 38) Bloodthirst (1.0 sup_str.lua SupportBloodRagePlayer, Melee + Hit):
# "Supports Melee Attacks that Hit, causing them to generate Rage on Hitting a Bleeding target":
# gain_x_rage_on_hit_bleeding_enemy 6. PoB maps it to nothing (no SkillStatMap entry), so PoB never sets CanGainRage for
# it; no reader of ours (checked: readers.sh gain_x_rage_on_hit / rage_on_hit_bleeding / Bloodthirst / SupportBloodRage over
# builder, engine, ledger and the lane tips; a real-PoB screen, POE2T31018, Boneshatter with 100% Bleed chance, moved no
# Rage note and no number). Model, in the Rage model's own sources (conditions._rage_held, as Raging Cry / Ferocious
# Roar): the main skill's landing hits a second (at its share of the fight) x the share of the fight the boss Bleeds
# (conditions.ailment_uptime: the main's own Bleeds and the others it reads), 6 Rage a gain, at most one Rage-gaining Hit
# every 0.5 s (KeywordPopups Rage) and one gain a hit with the build's other own-hit Rage lines (the union rule). PoB's
# Condition:CanGainRage set so its Rage (Multiplier:RageStack, the resolver's Rage held) reaches the damage. Main skill only
# (a side Melee group holding it: not read, said).
BLOODTHIRST = "Bloodthirst"
BLOODTHIRST_RAGE = 6.0  # (gain_x_rage_on_hit_bleeding_enemy)
BLOODTHIRST_TAG = "GEMR5Bloodthirst"
RAGE_HIT_EVERY = 0.5  # (KeywordPopups Rage: one Rage-gaining Hit every 0.5 s; conditions.RAGE_HIT_EVERY)


def bloodthirst_held(build) -> bool:
    """Whether the main skill's group holds an enabled Bloodthirst (under 1.0)."""
    if not rules10.on():
        return False
    group = build.main_group() if callable(getattr(build, "main_group", None)) else None
    return bool(group) and any(x.get("name") == BLOODTHIRST and x.get("enabled", True) for x in group.get("gems") or [])


def bloodthirst_rage(build, main_name: str | None, stats: dict) -> list[tuple[str, float, float, str]]:
    """[(name, Rage-gaining hits a second, Rage a gain, how)] for conditions._rage_held (see above); [] without it."""
    from builder.search import conditions, models
    if not main_name or not bloodthirst_held(build):
        return []
    hits = models.hits_per_second(models.at_main_share(stats))
    bleeding = conditions.ailment_uptime(stats, "Bleed")
    gains = min(max(hits, 0.0) * bleeding, 1 / RAGE_HIT_EVERY)
    return [(f"{main_name} with {BLOODTHIRST}", gains, BLOODTHIRST_RAGE,
             f"{BLOODTHIRST_RAGE:g} Rage a hit on the Bleeding boss: {hits:.2f} hits/s x Bleeding {bleeding:.0%}"
             + (", at most one Rage-gaining Hit every 0.5 s" if gains >= 1 / RAGE_HIT_EVERY else ""))]


def bloodthirst_mods(build) -> list[dict]:
    """[PoB's Condition:CanGainRage] for a Bloodthirst main (its Rage reaches PoB's damage), else []."""
    from builder.search.models import raw_mod
    return [raw_mod("Condition:CanGainRage", "FLAG", 1, tag=BLOODTHIRST_TAG)] if bloodthirst_held(build) else []


# Breaking Pin (R10 GEMR5; stub_damage_unread_10 row; an UNDERCOUNT before: no reader, PoB maps the stat to nothing:
# checked git grep of builder/, engine/, tools/ and the lane tips for the stat id and the name, 16 Dec 2026). 1.0
# sup_str.lua SupportBreakingPinPlayer (requires Hit; pinned_enemies_take_X_armour_break_when_hit, 1639 at level 20,
# 1748 at 21), gem_stat_descriptions 771: "Pinned inflicted by Supported Skills also causes Hits against enemies to Break
# {0} Armour". While the boss is Pinned, each of your hits on it Breaks that flat Armour: the main skill's landing hits
# (at its share of the fight, raise_hits, as _armour_break_source) and the other hitting groups' (stats["_side_hits"]),
# x the share of the fight the boss is Pinned (models.immobilised_share "Pin": the main skill's Pin with the other
# groups' buildup on the one bar, taken as the supported skill's, MEDIUM, as Brittle Armour). On a side group only: 0,
# labelled (its own Pin share isn't modelled apart from the bar). Minions' and totems' hits aren't counted (LOW).
PIN_BREAK_STAT = "pinned_enemies_take_X_armour_break_when_hit"
# Its amount by level (the overlay's sup_str.lua, levels 1-40). Gems.lua gives the gem naturalMaxLevel 1, so PoB reads
# level 1: 1 Armour (real PoB POE2T31022: supportStats 1). Read here at the level of the skill it supports (the group's
# first enabled active gem, clamped 1-40), the rule support-granted skills follow (bridge installGrantedLevel, MECHB16;
# checked for this support's own stat: poe2db Breaking_Pin (AUDIT99 405x, 16 Dec): "Break (1-1639) Armour", "Level: (1-20)",
# "This Skill will copy the Level of the Gem it is Socketed in"; HIGH). The larger of that and PoB's own value. FIXUP4 fixes
# PoB's level-1 read for every such support in the bridge; when it merges, PoB's own value carries the level.
BREAKING_PIN_10 = (1, 2, 4, 8, 13, 20, 29, 41, 61, 89, 127, 178, 264, 385, 557, 754, 906, 1085, 1373, 1639, 1748, 1864,
                   1987, 2117, 2256, 2403, 2559, 2726, 2903, 3090, 3288, 3499, 3723, 3960, 4212, 4480, 4763, 5064, 5368,
                   5685)


def supported_level(group: dict | None) -> int:
    """The level of the group's first enabled active gem, clamped 1-40 (installGrantedLevel's rule); 1 with none."""
    for gem in (group or {}).get("gems") or []:
        if gem.get("enabled", True) and not gem.get("support"):  # (the group's gem rows say which are supports)
            return max(1, min(40, int(number(gem.get("level")) or 1)))
    return 1


def breaking_pin_amount(group: dict | None, pob_amount: float) -> tuple[float, str]:
    """(Armour a hit, how): Breaking Pin's amount at the supported skill's level (the note above)."""
    level = supported_level(group)
    table = float(BREAKING_PIN_10[level - 1])
    if table >= pob_amount:
        return table, f"{table:,.0f} at the supported skill's level {level} (PoB reads {pob_amount:g}: the gem's level 1; poe2db: it copies the socketed gem's level)"
    return pob_amount, f"{pob_amount:,.0f} (PoB's)"


def breaking_pin_model(amount: float, main_hits: float, side_hits: float, pinned: float,
                       pinned_how: str) -> tuple[float, str]:
    """(Armour broken a second, how): `amount` a hit x (main + side hits a second) x the Pinned share."""
    if amount <= 0 or pinned <= 0:
        return 0.0, ""
    rate = amount * (main_hits + side_hits) * pinned
    return rate, (f"Breaking Pin: {amount:,.0f} Armour per hit on the Pinned boss x ({main_hits:.2f} main"
                  + (f" + {side_hits:.2f} other groups'" if side_hits > 0 else "")
                  + f" hits/s) x {pinned:.0%} Pinned ({pinned_how})")


def breaking_pin(stats: dict, amount: float, group: dict | None = None) -> tuple[float, str]:
    """Breaking Pin on the main skill (see the note above), for conditions._armour_broken; `amount` PoB's value, `group`
    the main group (its level: breaking_pin_amount)."""
    if not rules10.on() or amount <= 0:
        return 0.0, ""
    from builder.search import models

    amount, level_how = breaking_pin_amount(group, amount)
    pinned, how = models.immobilised_share(stats, "Pin")
    main_hits = models.hits_per_second(models.at_main_share(stats, raise_hits=True))
    side = stats.get("_side_hits") or (0.0, 0.0, "")
    rate, said = breaking_pin_model(amount, main_hits, number(side[0]), pinned,
                                    how or "the main skill doesn't Pin the boss")
    return rate, (f"{said}; the amount {level_how}" if said else "")


# Cloud Of Vipers (R10 GEMR5; stub_damage_unread_10 row 41). 1.0 sup_dex.lua SupportCloudOfVipersPlayer (requires
# CreatesGasCloud: Gas Arrow, Poison Trap, Pestilent Volley, Decompose, Gas Grenade): "Supported Skill Triggers Cloud of
# Vipers on creating a gas cloud" (gem_stat_descriptions). It grants two triggered skills, CloudOfVipersAttackPlayer
# (<<support_context_attack>>, a weapon hit x baseMultiplier, 0.61 at 20) and CloudOfVipersSpellPlayer (spell Physical 51-77
# at 20); the game's context template picks the one matching the supported skill (an Attack: the attack one; else the
# spell one: MEDIUM, the template's reading). Both: cloud_of_vipers_apply_vipers_every_X_ms 330, _maximum_number_of_vipers
# _allowed 2, _vine_duration_ms 1000 (cloud_of_vipers.csd: "Vipers attach every 0.33 seconds", "Can attach up to 2 Vipers
# to each enemy", "Vipers remain attached for up to 1 second"; each attached Viper Slows by 15%, not read).
# PoB (real PoB POE2T31024, Gas Arrow L20): adds BOTH skills to the group at their own cast / attack rate (0.864 + 0.72
# uses/s, 17.7 + 11.5 DPS in Full DPS), not the attach rate, while our main-skill score counted neither.
# Model: one bite a Viper attach (MEDIUM-LOW: the text says "bite enemies" periodically; taken as one hit each attach),
# at min(1 / 0.33 s, 2 Vipers / 1 s) = 2 a second while the boss stands in a cloud; each bite the context skill's PoB hit
# (its useRates TotalDPS / speed: the average hit x hit chance); the boss in a cloud min(1, the supported skill's uses
# a second at its share x its cloud's seconds), the cloud taken to land on the boss (as the Gas Arrow model). The supported
# skill must be the main skill (a side group's clouds: 0, labelled: its use rate isn't read here). PoB's own two entries
# come out of Full DPS (assumptions.owned_entry_cuts), so the vipers count once.
CLOUD_OF_VIPERS = "Cloud Of Vipers"
CLOUD_OF_VIPERS_SKILL = "Cloud of Vipers"
VIPER_IDS = {"attack": "CloudOfVipersAttackPlayer", "spell": "CloudOfVipersSpellPlayer"}
VIPER_ATTACH_EVERY = 0.33
VIPER_MAX = 2
VIPER_SECONDS = 1.0


def viper_bites() -> float:
    """Viper attaches a second on one target: min(1 / interval, the cap / each one's seconds)."""
    return min(1.0 / VIPER_ATTACH_EVERY, VIPER_MAX / VIPER_SECONDS)


def cloud_of_vipers_model(hit: float, uses: float, cloud_seconds: float) -> tuple[float, float]:
    """(DPS, the boss's share in a cloud) for a viper `hit`, the supported skill's `uses` a second and its cloud's life."""
    inside = min(1.0, max(0.0, uses * cloud_seconds))
    return hit * viper_bites() * inside, inside


def cloud_seconds(skill: str, row: dict) -> tuple[float, str]:
    """(Seconds one cloud lasts, how): Gas Arrow's / Gas Grenade's from the models' tables, else PoB's Duration of the
    main skill (`row`: its stats; MEDIUM: the skill's first duration taken as its cloud's)."""
    from builder.search import models

    if skill == models.GAS_ARROW:
        return models.GAS_CLOUD_SECONDS, "Gas Arrow's cloud, 4 s (models.GAS_CLOUD_SECONDS)"
    if skill in models.GAS_GRENADE_CLOUD:
        return float(models.GAS_GRENADE_CLOUD[skill][1]), f"{skill}'s cloud (models.GAS_GRENADE_CLOUD)"
    seconds = number(row.get("Duration"))
    return seconds, (f"PoB's duration {seconds:.2f} s" if seconds > 0 else "no cloud duration from PoB (0)")


def cloud_of_vipers(build, stats: dict, main=None) -> tuple[float, list[dict]]:
    """(added DPS, notes) for Cloud Of Vipers on the main skill (see the note above); `main` the main models.Skill (its
    attack flag picks the context)."""
    if not rules10.on():
        return 0.0, []
    from builder.search import models

    group = build.main_group() or {}
    if not group.get("enabled", True) or not any(
            g.get("name") == CLOUD_OF_VIPERS and g.get("enabled", True) for g in group.get("gems") or []):
        return 0.0, []
    skills = group.get("skills") or []
    first = skills[0] if skills else {}
    kind = "attack" if getattr(main, "attack", False) else "spell"
    spot = next((i for i, s in enumerate(skills, start=1)
                 if (s.get("id") or s.get("skillId")) == VIPER_IDS[kind]), None)  # (bridge describeGroup: "id")
    label = f"{CLOUD_OF_VIPERS}: Vipers bite the boss in the clouds*"
    if spot is None:
        return 0.0, [{"label": label, "value": "0", "confidence": "LOW",
                      "basis": f"PoB lists no {VIPER_IDS[kind]} in the group (0)"}]
    viper = next(iter(build.call("useRates", indices=[group["index"]], actives=[spot])["rates"] or []), None) or {}
    speed = number(viper.get("speed"))
    hit = number(viper.get("TotalDPS")) / speed if speed > 0 else 0.0
    uses = number(models.at_main_share(stats, per_use=False).get("Speed"))
    seconds, how_s = cloud_seconds(first.get("name") or "", stats)
    dps, inside = cloud_of_vipers_model(hit, uses, seconds)
    return dps, [{"label": label, "value": f"+{dps:,.1f} DPS", "confidence": "MEDIUM-LOW",
                  "basis": (f"{viper_bites():g} bites/s (a Viper every {VIPER_ATTACH_EVERY:g} s, {VIPER_MAX} at once, "
                            f"{VIPER_SECONDS:g} s each; one hit a bite, MEDIUM-LOW) x {hit:,.1f} a bite (PoB's {kind} "
                            f"Cloud of Vipers: TotalDPS / speed) x the boss in a cloud {inside:.0%} ({uses:.2f} uses/s x "
                            f"{how_s}); PoB's own two entries (both contexts, at their cast rate) taken out of Full DPS")}]


# Darktongue's Reproach (R10 GEMR5; stub_damage_unread_10 row 42; an UNDERCOUNT: PoB rates its Bone Spire 0 a second,
# castTime 0 / NoAttackOrCastTime: real PoB POE2T31027 useRates speed 0, TotalDPS 0; no reader in our tool: checked
# readers.sh "Darktongue|bone_spire|Bone Spire" over gem-10 and the lane tips, 16 Dec). 1.0 sup_int.lua
# SupportBoneSpirePlayer (a Lineage support, requires Hit): support_bone_spire_trigger_on_hit, cannot_pin; "Supported
# Skills cannot cause Pin buildup, but trigger Bone Spire when hitting Pinned enemies, Consuming their Pin and dealing
# heavy Physical Spell Damage". PoB honours cannot_pin (POE2T31027: the main's PinBuildupAvg 288.6 -> 0), so the boss's
# Pins come from the build's other sources (the other groups' buildup on the one bar, Thorns: models.buildup_rate).
# The main skill Consumes the Pin (Conditions' evidence adds "Pin" to stats["_consumes"], so the Pinned share and the
# refill read it as the other consumers'), and a unique boss's Pin takes models.consumes_to_remove consuming hits (1.0:
# 3), each a Bone Spire. Bone Spires a second = Pins a second x min(consumes to remove, the main's landing hits during
# one Pin); each PoB's Bone Spire AverageHit (288 at the probe's level: spell Physical, its own 15% crit). The main's
# hits during a Pin: its hits a second at its share x the Pin's duration (models.immobilise_duration).
DARKTONGUE = "Darktongue's Reproach"
BONE_SPIRE = "Bone Spire"
BONE_SPIRE_ID = "TriggeredBoneSpirePlayer"


def bone_spire_rate(pins: float, hits: float, pin_seconds: float, consumes: float) -> float:
    """Bone Spires a second: `pins` a second x min(`consumes` a Pin, `hits` a second x `pin_seconds`)."""
    if pins <= 0 or hits <= 0 or pin_seconds <= 0:
        return 0.0
    return pins * min(max(consumes, 1.0), hits * pin_seconds)


def bone_spires(stats: dict) -> tuple[float, str]:
    """(Bone Spires a second, how) for Darktongue's Reproach on the main skill, from the evidence's stats."""
    from builder.search import models

    pins = models.buildup_rate(stats, "Pin")
    hits = models.hits_per_second(models.at_main_share(stats, raise_hits=True))
    seconds = models.immobilise_duration(stats, "Pin")
    many = models.consumes_to_remove("Pin", stats)
    rate = bone_spire_rate(pins, hits, seconds, many)
    if pins <= 0:
        return 0.0, ("nothing else Pins the boss (the supported skill cannot Pin; no other group's or Thorns' Pin "
                     "buildup): 0 Bone Spires")
    return rate, (f"{pins:.3f} Pins of the boss a second (the other sources' buildup) x min({many:g} consumes a Pin, "
                  f"{hits:.2f} hits/s x {seconds:.1f} s Pinned) = {rate:.3f} Bone Spires/s")


def darktongue(build, stats: dict) -> tuple[float, list[dict]]:
    """(added DPS, notes) for Darktongue's Reproach: Conditions' build.bone_spires x PoB's Bone Spire AverageHit."""
    if not rules10.on():
        return 0.0, []
    group = build.main_group() or {}
    if not any(g.get("name") == DARKTONGUE and g.get("enabled", True) for g in group.get("gems") or []):
        return 0.0, []
    spot = next((i for i, s in enumerate(group.get("skills") or [], start=1)
                 if (s.get("id") or s.get("skillId")) == BONE_SPIRE_ID), None)
    label = f"{DARKTONGUE}: Bone Spire on hitting the Pinned boss*"
    if spot is None:
        return 0.0, [{"label": label, "value": "0", "confidence": "LOW",
                      "basis": f"PoB lists no {BONE_SPIRE} in the main group (0)"}]
    row = next(iter(build.call("useRates", indices=[group["index"]], actives=[spot])["rates"] or []), None) or {}
    speed = number(row.get("speed"))
    hit = number(row.get("TotalDPS")) / speed if speed > 0 else number(row.get("AverageHit"))
    rate, how = getattr(build, "bone_spires", None) or (0.0, "the Pin evidence hasn't run (0)")
    dps = hit * rate
    return dps, [{"label": label, "value": f"+{dps:,.1f} DPS", "confidence": "MEDIUM",
                  "basis": f"{how} x {hit:,.1f} a Bone Spire (PoB's AverageHit; PoB itself rates it 0 a second)"}]


# Dazing Cry (R10 GEMR5; stub_damage_unread_10 row 43; an UNDERCOUNT: no reader, PoB maps neither stat: checked
# readers.sh "Dazing Cry|dazing_cry|dazed_cry|apply_daze_on_warcry" over gem-10 and the lane tips, 16 Dec). 1.0 sup_str.lua
# SupportDazingCryPlayer (requires Warcry): support_apply_daze_on_warcry, support_dazed_cry_duration_ms 4000, "causing them
# to Daze targets on use". Each use of a supported Warcry Dazes the boss for 4 s (x the build's Daze duration lines), the
# boss taken to stand in the Warcry's area (as Battershout's, MEDIUM). Its uses a second are Battershout's reading
# (Conditions.battershout_uses: the main skill's Speed if it is the Warcry, else the group's rate or the search's press
# choice, else 0); conditions._dazed adds them as a Daze source beside the other skills' (Dazes of 4 s against the
# model's 8 s base: the events scaled by 4 / 8, so a source's uptime n x d holds).
DAZING_CRY = "Dazing Cry"
DAZING_CRY_SECONDS = 4.0


# Vampiric Boost's own effect from its timer / flask / support sources (R10 GEMR6, 16 Dec; GEMR5's FOR-the-MODEL note: an
# UNDERCOUNT). KeywordPopups VampiricBoost (1.0): "Vampirically Boosted Skills deal 30% more Physical damage and Leech 30%
# of Physical damage as Life" (r10_models10.VAMPIRIC_*). The sources (checked: every stat id and stat text holding
# "vampiric" in the 1.0 overlay's StatDescriptions, 16 Dec: the sword implicit local_weapon_implicit_strikes_are_
# vampirically_boosted_once_every_x_ms, ascendancy_master_at_arms_..._once_every_x_ms, assassin_coin_mod_..._every_6_sec,
# next_strike_is_vampirically_boosted_after_using_life_flask (Vial of Tainted Blood), support_vampiric_strikes_empower_
# after_x_ms (the Vampirism support: "Supported Skills are Vampirically Boosted once every 6 seconds"),
# your_strikes_are_vampirically_boosted (Silas' Hunger) and Blood Harvest (Feasting Blade); sand_disks_are_vampiric is a
# separate Vampiric Sand Disk with no Sand Disk model: not read, an UNDERCOUNT said; Vampiric Link / Shrine Buffs are other
# mechanics). PoB maps none of them (checked: no "vampiric" in the vendored PoB's Modules or ModCache; no SkillStatMap
# entry for the two support stats). Before this, the timer / flask lines counted only toward the Boosted share
# (r10_models10.boosted_share) and the Vampirism support toward nothing (supports_gem2.json "LABELLED 0").
# Model, a Strike main at u uses a second (PoB Speed):
#   each "Your Strikes are Vampirically Boosted once every T seconds" line and the Vampirism support in the main group:
#   min(1, 1 / (T u)) (boosted_share's reading; separate timers taken as independent, UNVERIFIED: one shared timer is
#   the row in the note); Vial of Tainted Blood: min(1, Life Flask uses / u) (passive_models.flask_uses);
#   O = 1 - prod(1 - s_i) (a use boosted twice counts once);
#   already applied elsewhere: Feasting Blade's Harvest share h (its MORE and its Leech window), Silas' Hunger (1 - h:
#   everything, so nothing is added here), and Master at Arms' Determination d = min(1, 1 / (6 u)) (maa_model: its MORE
#   only, no Leech; its own line, if PoB lists it, is not counted again here);
#   the total V = 1 - (1 - h)(1 - d)(1 - O); one MORE so (1 + .3h)(1 + .3d)(1 + x) = 1 + .3V (exact for the average) and
#   Leech 30 (V - h) % of Physical as Life (PhysicalDamageLifeLeech BASE, vampiric_boost_mods' mod).
VAMPIRISM = "Vampirism"
VAMPIRISM_EVERY = 6.0  # (support_vampiric_strikes_empower_after_x_ms 6000)
VAMPIRIC_TAG = "GEMR6VampiricBoost"
VAMPIRIC_ENTRY = "model-gemr6-vampiric-boost"


def vampirism_share(build, main_name: str | None, uses: float) -> list[tuple[float, str]]:
    """[(share, how)] for the Vampirism support in the main group on a Strike main (r10_models10.main_boosted_share's
    supports and vampiric_extra_mods), else []."""
    if not rules10.on() or not main_name:
        return []
    group = build.main_group() if callable(getattr(build, "main_group", None)) else None
    if not group or not any(g.get("name") == VAMPIRISM and g.get("enabled", True) for g in group.get("gems") or []):
        return []
    if not is_strike(build, main_name):
        return []
    u = max(number(uses), 0.0)
    s = min(1.0, 1 / (VAMPIRISM_EVERY * u)) if u > 0 else 0.0
    return [(s, f"Vampirism: once every {VAMPIRISM_EVERY:g} s at {u:.2f} Strikes/s: {s:.0%}")]


def vampiric_extra(others: list[tuple[float, str]], harvest: float, silas: bool,
                   determination: float) -> tuple[float, float, float, str]:
    """(MORE %, Leech %, total share V, how) to add for the other Vampiric sources (see above)."""
    from builder.search import r10_models10

    shares = [min(max(number(s), 0.0), 1.0) for s, _ in others]
    o = 1.0 - math.prod(1.0 - s for s in shares) if shares else 0.0
    h = min(max(number(harvest), 0.0), 1.0)
    d = min(max(number(determination), 0.0), 1.0)
    how = "; ".join(t for _, t in others)
    if silas or o <= 0:
        return 0.0, 0.0, (1.0 if silas else 1 - (1 - h) * (1 - d)), how
    v = 1.0 - (1 - h) * (1 - d) * (1 - o)
    k = r10_models10.VAMPIRIC_MORE_PHYS / 100
    more = ((1 + k * v) / ((1 + k * h) * (1 + k * d)) - 1) * 100
    leech = r10_models10.VAMPIRIC_LEECH_PHYS * max(v - h, 0.0)
    return more, leech, v, how


def _maa_determination(build, uses: float) -> float:
    """Master at Arms' Determination share as maa_model applies it (0 when it doesn't)."""
    try:
        from builder.preview import master_at_arms as maa

        if not maa.is_master(build):
            return 0.0
        alloc = maa.allocation(build)
        if not (alloc.get("manifold") and alloc.get("mastery") == "Determination"
                and maa.mastery_applies("Determination", maa.held_weapons(build))):
            return 0.0
        u = max(number(uses), 0.0)
        return min(1.0, 1 / (maa.VAMPIRIC_EVERY * u)) if u > 0 else 0.0
    except Exception:  # (a stand-in build in a unit test)
        return 0.0


def vampiric_extra_mods(build, main, stats: dict, lines: list[str],
                        forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Vampiric Boost's 30% more Physical / 30% Physical Leech from the timer, flask and Vampirism
    sources on a Strike main (see above); after Feasting Blade's and Silas' Hunger's own."""
    from builder.search import r10_models10
    from builder.search.models import raw_mod

    if not rules10.on() or main is None or VAMPIRIC_ENTRY in set(forbidden or ()):
        return [], []
    name = main.name
    if not is_strike(build, name):
        return [], []
    u = max(number(stats.get("Speed")), 0.0)
    d = _maa_determination(build, u)
    others, maa_line_left = [], d > 0
    for t in (x.strip() for x in lines if x):
        m = r10_models10.BOOST_EVERY.match(t)
        if m and m.group(1).lower().startswith("vampiric"):
            every = float(m.group(2))
            if maa_line_left and every == 6.0:  # (Determination's own line: maa_model already counts it)
                maa_line_left = False
                continue
            s = min(1.0, 1 / (every * u)) if every > 0 and u > 0 else 0.0
            others.append((s, f"'{t}' at {u:.2f} Strikes/s: {s:.0%}"))
        elif r10_models10.BOOST_FLASK.match(t):
            try:
                from builder.search import passive_models

                f, f_how = passive_models.flask_uses(build).get("Life", (0.0, "no Life Flask equipped"))
            except Exception as error:  # (a stand-in build without flasks)
                f, f_how = 0.0, f"the Life Flask's uses not read ({type(error).__name__})"
            s = min(1.0, max(number(f), 0.0) / u) if u > 0 else 0.0
            others.append((s, f"Vial of Tainted Blood: {number(f):.3f} Life Flask uses/s ({f_how}): {s:.0%}"))
    others += vampirism_share(build, name, u)
    if not others:
        return [], []
    harvest = min(max(number(getattr(build, "blood_harvest", 0.0)), 0.0), 1.0)
    silas = silas_hunger_main(build) == name
    more, leech, v, how = vampiric_extra(others, harvest, silas, d)
    label = f"{name}: Vampiric Boost from its timer / flask / support sources*"
    if more == 0 and leech == 0:
        return [], [{"label": label, "value": "x1.000", "confidence": "MEDIUM", "entry": VAMPIRIC_ENTRY,
                     "basis": (f"{how}: " + ("Silas' Hunger already boosts every use" if silas
                                             else "no use Boosted (no source rate: 0)"))}]
    mods = [raw_mod("PhysicalDamage", "MORE", more, skill=name, tag=VAMPIRIC_TAG),
            raw_mod("PhysicalDamageLifeLeech", "BASE", leech, skill=name, tag=VAMPIRIC_TAG)]
    k = r10_models10.VAMPIRIC_MORE_PHYS / 100
    return mods, [{
        "label": label, "value": f"x{1 + more / 100:.3f} Physical", "confidence": "MEDIUM", "entry": VAMPIRIC_ENTRY,
        "basis": (f"{how} -> {v:.0%} of {name}'s uses Vampirically Boosted in all"
                  + (f" (with Feasting Blade's Blood Harvest {harvest:.0%})" if harvest > 0 else "")
                  + (f" (with Master at Arms' Determination {d:.0%}, its 30% already counted there)" if d > 0 else "")
                  + f": x{1 + k * v:.3f} Physical overall, Leech {leech:.1f}% of Physical as Life added "
                  "(KeywordPopups VampiricBoost, 1.0: 30% more Physical, Leech 30% of Physical as Life; PoB maps no "
                  "source). Separate timers taken as independent (UNVERIFIED; one shared timer is the lower row)"),
        "play": (f"Each source boosts a {name} use on its own timer: without them x1.000; with them "
                 f"x{1 + k * v:.3f} Physical damage and the Leech")}]


# Gouge (R10 GEMR6; stub_damage_unread_10 row 46; an UNDERCOUNT in the main score, PoB's own entry at a wrong rate). 1.0
# sup_str.lua SupportGougePlayer (Attacks you use yourself that Hit; not Triggered / Persistent / by proxy):
# support_%_chance_trigger_flesh_chunks_on_applying_bleed 100, "causing them to carve Flesh Chunks from targets when
# inflicting Bleeding". The granted act_str.lua TriggeredSupportGougePlayer (Flesh Chunks: a Fragment Attack,
# baseMultiplier 0.62 at 20, cooldown 0.2 s, 5 stored uses, a 1.5 m area detonating after 1.5 s, landing 0.1-2.5 m from
# the target: skill_fragment_min / max_firing_distance 1 / 25). No reader of ours (checked: readers.sh "Gouge",
# "flesh_chunk", "Flesh Chunk" over gem-10 and the lane tips, 16 Dec: only Cross Slash's "gouges" and the Fragment
# lines' name list). Real PoB POE2T31033 (Boneshatter, 100% Bleed): PoB adds Flesh Chunks to the group at its CAST rate
# (0.96/s, 11.0 DPS) into Full DPS only, while the trigger is one chunk per Bleed inflicted (~0.41/s there); the main score
# counted none. Model: chunks a second = min(1 / cooldown, the main's landing hits at its share x its Bleed chance); each
# PoB's chunk (TotalDPS / speed: its hit chance in) x the share of landings whose 1.5 m blast reaches the boss: landing
# spread evenly over the 0.1-2.5 m disc around it, reached when within (boss hit radius + blast radius) (LOW: the landing
# spread isn't published). Main group only; the chunk's own Bleed is not added (the main's Bleed already runs on the
# boss: only the strongest Bleed deals damage, so it adds little, said). PoB's own entry comes out of Full DPS.
GOUGE = "Gouge"
FLESH_CHUNKS = "Flesh Chunks"
GOUGE_ID = "TriggeredSupportGougePlayer"
CHUNK_LAND_MIN, CHUNK_LAND_MAX = 0.1, 2.5  # (skill_fragment_min / max_firing_distance 1 / 25, in metres)


def chunk_reach(boss_radius: float, blast_radius: float) -> float:
    """The share of chunk landings whose blast reaches the boss (landing evenly over the 0.1-2.5 m disc)."""
    r = max(number(boss_radius), 0.0) + max(number(blast_radius), 0.0)
    if r >= CHUNK_LAND_MAX:
        return 1.0
    if r <= CHUNK_LAND_MIN:
        return 0.0
    return (r * r - CHUNK_LAND_MIN ** 2) / (CHUNK_LAND_MAX ** 2 - CHUNK_LAND_MIN ** 2)


def gouge_model(hits: float, bleed_chance: float, cooldown: float, hit: float, reach: float) -> tuple[float, float]:
    """(DPS, chunks a second): one chunk per Bleed inflicted, at most one each `cooldown` (the sustained rate)."""
    chunks = max(number(hits), 0.0) * min(max(number(bleed_chance), 0.0), 1.0)
    if cooldown > 0:
        chunks = min(chunks, 1 / cooldown)
    return chunks * max(number(hit), 0.0) * min(max(number(reach), 0.0), 1.0), chunks


def gouge(build, stats: dict) -> tuple[float, list[dict]]:
    """(added DPS, notes) for Gouge on the main skill (see the note above)."""
    if not rules10.on():
        return 0.0, []
    from builder.search import bosses, models

    group = build.main_group() or {}
    if not group.get("enabled", True) or not any(
            g.get("name") == GOUGE and g.get("enabled", True) for g in group.get("gems") or []):
        return 0.0, []
    spot = next((i for i, s in enumerate(group.get("skills") or [], start=1)
                 if (s.get("id") or s.get("skillId")) == GOUGE_ID), None)
    label = f"{GOUGE}: Flesh Chunks carved on each Bleed*"
    if spot is None:
        return 0.0, [{"label": label, "value": "0", "confidence": "LOW",
                      "basis": f"PoB lists no {GOUGE_ID} in the main group (0)"}]
    row = next(iter(build.call("useRates", indices=[group["index"]], actives=[spot])["rates"] or []), None) or {}
    speed = number(row.get("speed"))
    hit = number(row.get("TotalDPS")) / speed if speed > 0 else 0.0
    cooldown = number(row.get("cooldown")) or 0.2
    hits = models.hits_per_second(models.at_main_share(stats, raise_hits=True))
    bleed = number(stats.get("BleedChancePerHit")) / 100
    boss_r, boss_how = bosses.hit_radius(stats)
    blast = number(row.get("areaRadius") or row.get("AreaOfEffectRadius")) / 10 or 1.5
    reach = chunk_reach(boss_r, blast)
    from builder.search import r10_patch101  # (MECHR67: 1.0.1's Scattered Fragments, thrown out to 9 m)

    wide = r10_patch101.scattered_scale(group, 1.0, boss_r + blast, (CHUNK_LAND_MIN, CHUNK_LAND_MAX), True)
    reach *= wide
    dps, chunks = gouge_model(hits, bleed, cooldown, hit, reach)
    return dps, [{"label": label, "value": f"+{dps:,.1f} DPS", "confidence": "LOW",
                  "basis": (f"{chunks:.2f} chunks/s ({hits:.2f} main hits/s x {bleed:.0%} Bleed chance, at most one each "
                            f"{cooldown:g} s) x {hit:,.1f} a chunk (PoB's Flesh Chunks: TotalDPS / speed) x {reach:.0%} "
                            f"landing within reach ({boss_how}; a {blast:g} m blast, landings spread over 0.1-2.5 m, LOW"
                            f"{r10_patch101.scattered_note(group, wide)}); "
                            "PoB's own entry (at its cast rate) taken out of Full DPS"),
                  "play": "Inflict Bleeding with the supported attack: each Bleed carves a chunk (without Bleed: 0)"}]


# Dismember I / II (GEMR29; MECHR26 row 86; an OVERCOUNT in Full DPS, an UNDERCOUNT for II's Wind Blades). 1.0
# sup_dex.lua SupportDismemberPlayer / Two (Attacks you use yourself that Hit): "Supported Skills Trigger Flesh Chunks
# when they Dismember a target" (support_%_chance_trigger_flesh_chunks_on_slice 100); II also "10% chance to Trigger
# Flesh Chunks when a Wind Blade it creates is activated" (support_%_chance_trigger_flesh_chunks_on_windblade_stack_hit
# 10; gem_stat_descriptions). Dismember happens on a KILL (KeywordPopups Dismember: "Some Hits will Dismember Monsters
# they kill"). The granted act_dex.lua TriggeredSupportDismemberPlayer (Flesh Chunks: baseMultiplier 1.68 at 20, NO
# cooldown, a 1.5 m blast after 1.5 s, landing 0.1-3.5 m from the target: skill_fragment_min / max_firing_distance 1 / 35)
# makes unique_monster_additional_flesh_chunk_projectiles 3 more against a Unique (rare 2, magic 1).
# Real PoB POE2T32067 (Boneshatter + Dismember I or II, 1.0 overlay): PoB adds Flesh Chunks to the group at its cast rate
# (0.962/s, 29.8 DPS) into Full DPS (54.7, the main's own 24.9), with no kill and no Wind Blade: an OVERCOUNT x2.2 of Full
# DPS on a lone boss. No reader of ours (checked: git grep "Dismember|TriggeredSupportDismember|flesh_chunks_on_slice|
# windblade_stack_hit" over gem-10 / mech-r1 / main builder + engine, 17 Dec: only Sharpened Blades' Dismember-on-kill
# note and mech-r1's build.wind_blades_activated, published "for GEMR3's Dismember II" and read by nothing).
# Model, main group only (as Gouge): PoB's own entry comes out of Full DPS; added: II's chunks from the build's own Wind
# Blade activations on the boss (build.wind_blades_activated, mech-r1's; absent: 0, no flat rate) x 10% x (1 + 3) chunks
# (the boss a Unique) x each PoB's chunk (TotalDPS / speed) x the share landing within reach (chunk_reach over 0.1-3.5 m,
# LOW: the landing spread isn't published).
# Kill chunks (GEMR30, AUDIT105 A67-436: not 0 on an unverified 'they land at the dead add'): the preset's add kills
# (build.kills[0]) x one chunk each (the adds are Normal: no extra chunks) x the share whose chunk lands within the boss's
# hit radius + the blast, from where the adds die (bosses.adds_near, MECH-D's per-preset placements; a preset with no
# placement data counts 0, said) and the landing disc 0.1-3.5 m around the dead add (dismember_kill_share). (GEMR31)
# Only when the main skill Dismembers (DISMEMBER_SLICERS; RESEARCH125 B6(d)): any other main's kills are 0, with the old
# every-kill reading as a row (it was an OVERCOUNT). Row: every kill's chunk dropped at the boss (x dismember_reach).
DISMEMBERS = ("Dismember I", "Dismember II")
DISMEMBER_ID = "TriggeredSupportDismemberPlayer"
DISMEMBER_WIND_STAT = "support_%_chance_trigger_flesh_chunks_on_windblade_stack_hit"
DISMEMBER_WIND_10 = {"Dismember I": 0.0, "Dismember II": 10.0}
DISMEMBER_UNIQUE_EXTRA = 3  # (unique_monster_additional_flesh_chunk_projectiles)
DISMEMBER_LAND_MAX = 3.5  # m (skill_fragment_max_firing_distance 35 on 1.0.0; dismember_land_max reads the export's)
# (GEMR31, RESEARCH125 B6(d); an OVERCOUNT before: every kill was taken as Dismembered) Only killing blows of skills
# carrying killing_blows_will_slice_enemies ("Killing Blows Dismember targets") Dismember; Wind Blade kills always do
# (KeywordPopups 1071). The player skills carrying it (checked: the stat over every GrantedEffectStatSets row, Mods and
# PassiveSkills of game 27464856: only skill stat sets; the two RogueExile sets are monsters'; the 1.0 overlay's
# Skills/*.lua agree; RESEARCH125 B6(d) the same list): Wind Blade's attack, Rending Dash (+ the unique one),
# Eviscerate, Siege of Sands / Time + their Sand Dash, Tear Through Reality.
DISMEMBER_SLICERS = frozenset({
    "WindBladeAttackPlayer", "RendingDashPlayer", "UniqueRendingDashPlayer", "EvisceratePlayer", "SiegeOfSandsPlayer",
    "CloneSiegeOfSandsDashPlayer", "SiegeOfTimePlayer", "CloneSiegeOfTimeDashPlayer", "TearThroughRealityPlayer",
    "TearThroughRealityFakeIgnitePlayer"})


def dismember_land_max() -> float:
    """(MISSING3, AUDIT112's A67-594) How far a Dismember chunk is thrown, in metres, from the newest export: 3.5 on 1.0.0, 2.5
    from 1.0.1 on (an OVERCOUNT of a killed add's chunks and an UNDERCOUNT of the Wind Blades', typed 3.5 before)."""
    from builder.search import live_stats

    return live_stats.value(DISMEMBER_ID, "skill_fragment_max_firing_distance", DISMEMBER_LAND_MAX * 10) / 10


def dismember_reach(boss_radius: float, blast_radius: float) -> float:
    """The share of Dismember's chunk landings (evenly over the disc from 0.1 m to dismember_land_max) whose blast reaches
    the boss."""
    far = dismember_land_max()
    r = max(number(boss_radius), 0.0) + max(number(blast_radius), 0.0)
    if r >= far:
        return 1.0
    if r <= CHUNK_LAND_MIN:
        return 0.0
    return (r * r - CHUNK_LAND_MIN ** 2) / (far ** 2 - CHUNK_LAND_MIN ** 2)


def _disc_overlap(r1: float, r2: float, d: float) -> float:
    """The area shared by discs of radii r1, r2 whose centres are d apart."""
    if r1 <= 0 or r2 <= 0 or d >= r1 + r2:
        return 0.0
    if d <= abs(r1 - r2):
        return math.pi * min(r1, r2) ** 2
    a1 = r1 * r1 * math.acos(max(-1.0, min(1.0, (d * d + r1 * r1 - r2 * r2) / (2 * d * r1))))
    a2 = r2 * r2 * math.acos(max(-1.0, min(1.0, (d * d + r2 * r2 - r1 * r1) / (2 * d * r2))))
    return a1 + a2 - 0.5 * math.sqrt(max(0.0, (-d + r1 + r2) * (d + r1 - r2) * (d - r1 + r2) * (d + r1 + r2)))


def dismember_land_hits(dist: float, reach: float) -> float:
    """The chance a chunk landing evenly over the disc (0.1 m to dismember_land_max) around a dead add `dist` m from the boss's
    centre lands within `reach` (the boss's hit radius + the blast) of it."""
    far = dismember_land_max()
    ring = math.pi * (far ** 2 - CHUNK_LAND_MIN ** 2)
    inside = _disc_overlap(far, reach, max(dist, 0.0)) - _disc_overlap(CHUNK_LAND_MIN, reach, max(dist, 0.0))
    return min(max(inside / ring, 0.0), 1.0)


DISMEMBER_NEAR_STEP = 0.25  # m: the grid adds_near is read on (each step's adds taken at its far edge: the lower reading)


def dismember_kill_share(boss_name: str, reach: float, near=None) -> tuple[float, str]:
    """(the share of all the preset's add kills whose Dismember chunk lands within `reach` of the boss, how), from
    bosses.adds_near read on a DISMEMBER_NEAR_STEP grid out to reach + dismember_land_max; `near` stands in for adds_near in tests."""
    if near is None:
        from builder.search import bosses
        near = bosses.adds_near
    reach = max(number(reach), 0.0)
    top = reach + dismember_land_max()
    share, before, how, m = 0.0, 0.0, "", 0.0
    while m < top - 1e-9:
        m = min(m + DISMEMBER_NEAR_STEP, top)
        _, cum, how_ = near(boss_name, m)
        how = how or how_
        if cum > before:
            share += (cum - before) * dismember_land_hits(m, reach)
            before = cum
    return share, (f"{before:.0%} of the add kills die within {top:g} m of the boss ({how or 'no placement data: 0'})")


# (FIX5, U607; AUD2's find of 31 Dec 2026, an OVERCOUNT up to x2.6 of II's chunks) One throw's 4 chunks fly together, and "If
# multiple Fragments are fired at the same time, only one of them can damage a single enemy" (game 27643583, KeywordPopups
# Fragment; TriggeredSupportDismemberPlayer has the type Fragment). So a throw Hits the boss once, where at least one of its
# chunks lands within reach: 1 - (1 - reach)^4, not 4 x reach. POE2_DISMEMBER_ONE_HIT=0: each chunk by itself, as before.
DISMEMBER_ONE_HIT = os.environ.get("POE2_DISMEMBER_ONE_HIT", "1") != "0"


def dismember_throw(reach: float) -> float:
    """The Hits one Wind Blade throw (1 + DISMEMBER_UNIQUE_EXTRA chunks) deals the boss, each landing within reach at `reach`."""
    reach, chunks = min(max(number(reach), 0.0), 1.0), 1 + DISMEMBER_UNIQUE_EXTRA
    return 1 - (1 - reach) ** chunks if DISMEMBER_ONE_HIT else chunks * reach


def dismember_model(activations: float, chance_pct: float, hit: float, reach: float) -> tuple[float, float]:
    """(DPS, chunks a second thrown at the boss) from `activations` Wind Blade activations a second at `chance_pct`."""
    throws = max(number(activations), 0.0) * max(number(chance_pct), 0.0) / 100
    return throws * max(number(hit), 0.0) * dismember_throw(reach), throws * (1 + DISMEMBER_UNIQUE_EXTRA)


def dismember(build, stats: dict) -> tuple[float, list[dict], list[str]]:
    """(added DPS, notes, the held Dismember gems' names) for Dismember I / II on the main skill (see above)."""
    if not rules10.on():
        return 0.0, [], []
    from builder.search import bosses

    group = build.main_group() or {}
    held = [g.get("name") for g in group.get("gems") or [] if g.get("enabled", True) and g.get("name") in DISMEMBERS]
    if not group.get("enabled", True) or not held:
        return 0.0, [], []
    name = "Dismember II" if "Dismember II" in held else held[0]
    label = f"{name}: Flesh Chunks*"
    spot = next((i for i, s in enumerate(group.get("skills") or [], start=1)
                 if (s.get("id") or s.get("skillId")) == DISMEMBER_ID), None)
    if spot is None:
        return 0.0, [{"label": label, "value": "0", "confidence": "LOW",
                      "basis": f"PoB lists no {DISMEMBER_ID} in the main group (0)"}], held
    row = next(iter(build.call("useRates", indices=[group["index"]], actives=[spot])["rates"] or []), None) or {}
    speed = number(row.get("speed"))
    hit = number(row.get("TotalDPS")) / speed if speed > 0 else 0.0
    boss_r, boss_how = bosses.hit_radius(stats)
    blast = number(row.get("areaRadius") or row.get("AreaOfEffectRadius")) / 10 or 1.5
    reach = dismember_reach(boss_r, blast)
    from builder.search import r10_patch101  # (MECHR67: 1.0.1's Scattered Fragments, thrown out to 9 m)

    wide = r10_patch101.scattered_scale(group, 1.0, boss_r + blast, (CHUNK_LAND_MIN, dismember_land_max()), True)
    reach *= wide
    acts = number(getattr(build, "wind_blades_activated", 0.0))
    dps, chunks = dismember_model(acts, DISMEMBER_WIND_10.get(name, 0.0), hit, reach)
    kills = getattr(build, "kills", None) or (0.0, 0.0, "")
    kill_rate = number(kills[0])
    kill_share, kill_how = dismember_kill_share(bosses.of(stats).name, boss_r + blast) if kill_rate > 0 else (0.0, "")
    kill_share *= wide  # (the same share of the throw: the lower reading for an add killed far off)
    skills = group.get("skills") or []
    main_id = (skills[min(group.get("mainActiveSkill") or 1, len(skills)) - 1].get("id") or "") if skills else ""
    slices = main_id in DISMEMBER_SLICERS
    winds = (not slices) and any((s.get("id") or s.get("skillId")) == "WindBladeAttackPlayer" for s in skills)
    kill_if = kill_rate * kill_share * hit
    kill_dps = kill_if if slices else 0.0
    row_dps = dps + kill_rate * hit * reach * (1.0 if slices else 0.0)
    dps += kill_dps
    wind = (f"{acts:.3f} Wind Blade activations/s on the boss (build.wind_blades_activated"
            + ("" if acts > 0 else ": none in this build, 0") + f") x {DISMEMBER_WIND_10.get(name, 0.0):g}% x "
            f"{1 + DISMEMBER_UNIQUE_EXTRA} chunks (a Unique) = {chunks:.3f} chunks/s"
            + (f", of each {1 + DISMEMBER_UNIQUE_EXTRA} thrown together one can hit the boss ({dismember_throw(reach):.0%} of the "
               "throws; 'only one of them can damage a single enemy')" if DISMEMBER_ONE_HIT else "") if name == "Dismember II"
            else "Dismember I makes chunks only on a Dismember, which needs a kill")
    killed = ("Kills: none against this preset (0)" if kill_rate <= 0 else
              f"Kills: {kill_rate:.3f} add kills/s ({kills[2] or 'no kills'}) x {kill_share:.1%} whose chunk lands "
              f"within {boss_r + blast:g} m of the boss ({kill_how}) x {hit:,.1f} = +{kill_dps:,.1f} DPS: "
              + ("the main skill's killing blows Dismember ('Killing Blows Dismember targets', MEDIUM-HIGH)" if slices
                 else f"0, the main skill ({main_id or 'none'}) doesn't Dismember: only killing blows of skills with "
                 "'Killing Blows Dismember targets' (Wind Blade's attack, Rending Dash, Eviscerate, Siege of Sands / "
                 "Time, Tear Through Reality) and Wind Blade kills do (RESEARCH125 B6(d), MEDIUM-HIGH); row, if every "
                 f"kill Dismembered (the old reading, an OVERCOUNT): +{kill_if:,.1f} DPS"
                 + ("; the group's Wind Blade kills do Dismember, their share of the kills isn't modelled: not "
                    "counted (an UNDERCOUNT)" if winds else "")))
    return dps, [{
        "label": label, "value": f"+{dps:,.1f} DPS", "confidence": "LOW",
        "basis": (f"{wind}; each {hit:,.1f} (PoB's Flesh Chunks: TotalDPS / speed) x {reach:.0%} landing within reach "
                  f"({boss_how}; a {blast:g} m blast, landings over 0.1-{dismember_land_max():g} m, LOW"
                  f"{r10_patch101.scattered_note(group, wide)}). {killed}. "
                  f"PoB's own entry ({number(row.get('TotalDPS')):,.1f} DPS at its cast rate, no kill needed) taken out "
                  f"of Full DPS. Row: every kill's chunk dropped at the boss instead: +{row_dps:,.1f} DPS"),
        "play": ("Dismember needs kills (Dismember II also Wind Blades): against a lone boss without Wind Blades it adds "
                 f"nothing; with them +{dps:,.1f} DPS")}], held


# Impaling Blade I / II / III (R10 GEMR6; stub_damage_unread_10 row 49; UNDER for I, stale numbers for III). 1.0
# sup_dex.lua SupportImpalingBladePlayer / Two / Three (Strikes you use yourself; support_%_chance_to_trigger_forward_
# sword_on_attack_hit 100) grant act_dex.lua TriggeredImpalingBladePlayer / Two / Three: all three baseMultiplier 3.43 at
# level 20, cooldown 5 s, one stored use; II inflict_impale_X_times_on_hit 1, III 3 (radius 4.5 m). builder/preview/
# supports.py modelled the preview: "Rending Blade" 143% (the preview name of I, so I read 0 under 1.0) and III at
# poe2db's provisional 256% / 10 s / 5 Impales. Real PoB POE2T31035 (Armour Breaker): PoB rates the sword at its cooldown
# (0.199/s, 13.1 DPS, 66 a hit) into Full DPS only; the main score had I at 0 and III at the preview's 15 DPS.
# Model (1.0; the preview's block is skipped under rules10): swords a second = 1 / (cooldown + half the gap between the
# main's landing hits) (the next hit after the cooldown, hits evenly spaced; 0 with no hits), from PoB's own row (its
# cooldown with the build's Cooldown Recovery: 1 / speed); each PoB's sword hit (TotalDPS / speed); for II / III, the
# preview's Impale reading: its Impales (1 / 3) Extracted by the main's next hits when the main doesn't Impale itself,
# each 30% of the sword's landed hit (PoB's TotalDPS / speed: after the boss's mitigation and hit chance; its whole hit
# taken as Physical, the upper reading for a mixed hit, LOW; PoB's pre-mitigation PhysicalStoredCombinedAvg read 5x the
# landed hit on POE2T31036, an OVERCOUNT, so not used; the main Extracting one a hit not modelled). The blade is taken to reach the boss in front of you (LOW). PoB's own entry comes out of Full DPS.
IMPALING_BLADES_10 = {"Impaling Blade I": ("TriggeredImpalingBladePlayer", 0),
                      "Impaling Blade II": ("TriggeredImpalingBladePlayerTwo", 1),
                      "Impaling Blade III": ("TriggeredImpalingBladePlayerThree", 3)}
IMPALING_BLADE_SKILL = "Impaling Blade"


def impaling_blade_rate(cooldown_rate: float, hits: float) -> float:
    """Swords a second: one each cooldown, then the next landing hit (hits evenly spaced: half a gap on average), never
    more than the events themselves (AUDIT101 A67-399, an OVERCOUNT before: events further apart than two cooldowns,
    e.g. 0.02 Heavy Stuns/s against a 5 s cooldown, read 0.033 triggers/s, x1.67; each event fires at most one)."""
    if cooldown_rate <= 0 or hits <= 0:
        return 0.0
    return min(hits, 1 / (1 / cooldown_rate + 0.5 / hits))


def impaling_blade(build, stats: dict) -> tuple[float, list[dict], list[str]]:
    """(added DPS, notes, the held gems' names) for Impaling Blade I / II / III on the main Strike (see above)."""
    if not rules10.on():
        return 0.0, [], []
    from builder.search import models

    group = build.main_group() or {}
    held = [g.get("name") for g in group.get("gems") or []
            if g.get("enabled", True) and g.get("name") in IMPALING_BLADES_10]
    if not group.get("enabled", True) or not held:
        return 0.0, [], []
    hits = models.hits_per_second(models.at_main_share(stats, raise_hits=True))
    own_impale = number(stats.get("LedgerImpaleChance")) > 0
    total, notes = 0.0, []
    for name in held:
        skill_id, impales = IMPALING_BLADES_10[name]
        label = f"{name}'s giant sword*"
        spot = next((i for i, s in enumerate(group.get("skills") or [], start=1)
                     if (s.get("id") or s.get("skillId")) == skill_id), None)
        if spot is None:
            notes.append({"label": label, "value": "0", "confidence": "LOW",
                          "basis": f"PoB lists no {skill_id} in the main group (0)"})
            continue
        row = next(iter(build.call("useRates", indices=[group["index"]], actives=[spot])["rates"] or []), None) or {}
        speed = number(row.get("speed"))
        hit = number(row.get("TotalDPS")) / speed if speed > 0 else 0.0
        rate = impaling_blade_rate(speed, hits)
        impale = 0.0
        if impales and not own_impale:  # (30% of the sword's landed hit an Impale: see the note above)
            impale = rate * models.IMPALE_STORED * hit * impales
        total += rate * hit + impale
        notes.append({"label": label, "value": f"+{rate * hit + impale:,.1f} DPS", "confidence": "LOW",
                      "basis": (f"{rate:.3f} swords/s (PoB's cooldown rate {speed:.3f}/s, then the next of {hits:.2f} main "
                                f"hits/s) x {hit:,.1f} a sword (PoB's {IMPALING_BLADE_SKILL}: TotalDPS / speed; 1.0 data: "
                                "343% at level 20, 5 s)"
                                + (f"; its {impales} Impale{'s' if impales > 1 else ''} Extracted by the main's later hits, "
                                   f"+{impale:,.1f} DPS (30% of its landed hit each, LOW)" if impale else
                                   ("; its Impales not counted beside the main's own" if impales else ""))
                                + "; the blade taken to reach the boss (LOW); PoB's own entry taken out of Full DPS"),
                      "play": "Keep hitting the boss: the sword comes on the first hit after each 5 s cooldown"})
    return total, notes, held


# Sevira's Devotion (R10 GEMR6; stub_damage_unread_10 row 52; an UNDERCOUNT of damage and of a cost). 1.0 sup_str.lua
# SupportBloodNovaPlayer (Attacks that Hit; not support-granted skills): support_trigger_blood_nova_on_attack_hit,
# "Supported Skills Trigger Blood Nova on Attack Hit" (gem_stat_descriptions), "triggering Blood Nova from the struck
# enemy". act_str.lua TriggeredBloodNovaPlayer: "Consumes Life to deal Physical Attack damage that is not based on your
# Weapon and leave a pool of Blood Ground"; baseMultiplier 2.64 at 20, cooldown 4 s, one stored use,
# support_blood_nova_%_of_current_life_consumed 25, a 2 m area. No reader of ours (checked: "Blood Nova", blood_nova,
# "Sevira's Devotion" over gem-10 and the lane tips, 16 Dec: only mech-r1's note on Perforate's own Blood Stance nova).
# Real PoB POE2T31037 (Boneshatter): PoB lists Blood Nova (70.2 a hit, cooldown 4.03 s) but rates it 0 a second (Full DPS
# unchanged) and reads no Life cost. Model: novas a second = one each cooldown, then the next landing hit
# (impaling_blade_rate's reading) x PoB's AverageHit (centred on the struck boss: always reaching); its cost 25% of
# current Life a nova, taken at full Life (the upper reading of the cost, as GEM30's Sacrifice: Life falls between
# novas), added to build.sacrifice_life (the Ward / income floors read it). Blood Ground's effect: not read (said).
SEVIRAS_DEVOTION = "Sevira's Devotion"
BLOOD_NOVA_ID = "TriggeredBloodNovaPlayer"
BLOOD_NOVA_LIFE_PCT = 25.0  # (support_blood_nova_%_of_current_life_consumed)


def seviras_devotion(build, stats: dict) -> tuple[float, list[dict]]:
    """(added DPS, notes) for Sevira's Devotion on the main skill (see above); adds the novas' Life to
    build.sacrifice_life."""
    if not rules10.on():
        return 0.0, []
    from builder.search import models

    group = build.main_group() or {}
    if not group.get("enabled", True) or not any(
            g.get("name") == SEVIRAS_DEVOTION and g.get("enabled", True) for g in group.get("gems") or []):
        return 0.0, []
    spot = next((i for i, s in enumerate(group.get("skills") or [], start=1)
                 if (s.get("id") or s.get("skillId")) == BLOOD_NOVA_ID), None)
    label = f"{SEVIRAS_DEVOTION}: Blood Nova on Attack Hit*"
    if spot is None:
        return 0.0, [{"label": label, "value": "0", "confidence": "LOW",
                      "basis": f"PoB lists no {BLOOD_NOVA_ID} in the main group (0)"}]
    row = next(iter(build.call("useRates", indices=[group["index"]], actives=[spot])["rates"] or []), None) or {}
    hit = number(row.get("AverageHit") or row.get("MainHand.AverageHit") or row.get("combinedDPS"))
    hit *= min(number(row.get("hitChanceUse") or row.get("HitChance") or 100.0), 100.0) / 100
    cooldown = number(row.get("cooldown")) or 4.0
    hits = models.hits_per_second(models.at_main_share(stats, raise_hits=True))
    rate = impaling_blade_rate(1 / cooldown, hits)
    dps = rate * hit
    life = number(build.call("stats", fields=["Life"]).get("Life"))
    lost, life = mana_curve.share_taken(build, rate * BLOOD_NOVA_LIFE_PCT / 100, life)
    if lost > 0:
        old, old_how = tuple(getattr(build, "sacrifice_life", None) or (0.0, ""))[:2]
        part = (f"{SEVIRAS_DEVOTION}'s Blood Nova {BLOOD_NOVA_LIFE_PCT:g}% of current Life x {rate:.3f}/s, at {life:,.0f} Life = "
                f"{lost:,.1f}/s")
        build.sacrifice_life = (number(old) + lost, f"{old_how}; {part}" if old_how else part)
    return dps, [{"label": label, "value": f"+{dps:,.1f} DPS", "confidence": "MEDIUM-LOW",
                  "basis": (f"{rate:.3f} novas/s (one each {cooldown:g} s cooldown, then the next of {hits:.2f} main "
                            f"hits/s) x {hit:,.1f} a nova (PoB's Blood Nova; PoB itself rates it 0 a second); it "
                            f"consumes {BLOOD_NOVA_LIFE_PCT:g}% of current Life each: {lost:,.1f} Life a second at full "
                            "Life, in the Life-sacrifice cost; its Blood Ground not read"),
                  "play": ("Each hit after the 4 s cooldown sets off a Blood Nova on the boss, paid with a quarter of "
                           "your current Life: without the support, no nova and no Life cost")}]


# Grounding Rod (R10 GEMR7; an UNDERCOUNT: real PoB POE2T31040 (Lightning Arrow + Electrocute, +/- Grounding Rod, +/-
# an Arc group) lists TriggeredLightningBurstPlayer in the main group at 0 a second: no score, condition or note moved).
# 1.0 sup_int.lua SupportGroundingRodPlayer (Attacks which Hit): grounding_rod_create_rod_on_electrocuting_enemy;
# "applying the Grounding Rod Debuff to enemies you Electrocute with Supported Skills. Hitting an enemy afflicted by
# Grounding Rod with a Chaining Lightning beam Triggers Lightning Burst. Grounding Rod is removed when the enemy is no
# longer Electrocuted." act_int.lua TriggeredLightningBurstPlayer: an Attack, 2 m area, baseMultiplier 0.94 at 20,
# cooldown 0.3 s, 10 stored uses, castTime 0. Readers before: none (checked 16 Dec: grounding / Lightning Burst /
# TriggeredLightningBurst over gem-10, mech-r1, items-17, roles-1, parse-3, fixup-2, pbexport-8, origin/main: only the
# preview's supports_gem2.json name row).
# Which beams reach the boss: the game marks a chaining Lightning source with is_source_of_chaining_lightning_damage
# (checked: every 1.0 overlay Skills/*.lua: Lightning Arrow, Buried Blade (three), Blades of the Blackguard, Arc, Ball
# Lightning, Ember Fusillade, Orb of Storms, the Living Bolts (four + Brinerot's), Galvanic Rounds, Valako's Charge,
# Charged Slash, Charged Bolts, the Arc Skeleton Mage, Voltaic Beam, Conduit, Brinerot's Arcing Lightning). A beam fired
# FROM a struck target goes to other targets, none back to it (R44-11 Lightning Arrow, R36-14 Voltaic Barrier; GEM32's
# lone_boss_set_model, RAMP14's rods): Lightning Arrow's, Galvanic Rounds' and Voltaic Beam's beams leave the boss they
# hit and reach it only off adds (0 here, as those models). A spell aimed at the boss lands its first beam on it:
# COUNTED, one beam hit a use (the lower reading, as stormblast_1_0's arcing set: an Orb's / Ball's repeated bolts not
# counted), from the build's other groups (Assumptions.detonator_rate with these exact names: the press model's uses):
# Arc, Ball Lightning, Orb of Storms. NOT COUNTED (rates not read here: an UNDERCOUNT, labelled): Buried Blade /
# Blades of the Blackguard charged by beams, Conduit, Living Bolts, Ember Fusillade (only on a consumed Infusion),
# Charged Slash, Valako's Charge, Charged Bolts, the Arc Skeleton Mage (a minion's: whether its beam counts as yours,
# UNVERIFIED), Brinerot's skills.
# Model (headline, MEDIUM-LOW): Lightning Bursts a second = min(1 / cooldown, beam hits a second x the share of the fight
# the boss carries Grounding Rod), that share = models.immobilised_share's Electrocuted share x the supported (main)
# skill's part of the bar's fill (the hit that fills the bar is drawn in proportion to fill: RESEARCH116 B5's rule, as
# GEM13's prolonged_for). Each burst is PoB's own Lightning Burst hit x its hit chance (2 m area around the struck boss:
# always reaching it). Only Grounding Rod in the main group is read (a side attack's: not read, said).
GROUNDING_ROD = "Grounding Rod"
LIGHTNING_BURST_ID = "TriggeredLightningBurstPlayer"
GROUNDING_BEAMS_DIRECT = frozenset({"Arc", "Ball Lightning", "Orb of Storms"})
GROUNDING_BEAMS_NOT_COUNTED = (
    "Lightning Arrow / Galvanic Rounds / Voltaic Beam (their beams leave the struck boss, R44-11 / R36-14: only off "
    "adds), Buried Blade / Blades of the Blackguard charged by beams, Conduit, Living Bolts, Ember Fusillade, Charged "
    "Slash, Valako's Charge, Charged Bolts, the Arc Skeleton Mage, Brinerot's skills (rates not read: an UNDERCOUNT); "
    "an Orb's / Ball's repeated bolts (one beam a use)")


def grounding_rod_rate(cooldown: float, beams: float, share: float) -> float:
    """Lightning Bursts a second: the beams landing while the boss carries Grounding Rod, at most one a cooldown."""
    if cooldown <= 0 or beams <= 0 or share <= 0:
        return 0.0
    return min(1 / cooldown, beams * min(share, 1.0))


def grounding_rod(assumptions, main, stats: dict) -> tuple[float, list[dict]]:
    """(added DPS, notes) for Grounding Rod in the main group (see above); `stats` the models() stats (dazed_stats
    merged: the other groups' buildup)."""
    if not rules10.on() or main is None:
        return 0.0, []
    from builder.search import models
    from builder.search.assumptions import with_main_share

    build = assumptions.build
    group = build.main_group() or {}
    if not group.get("enabled", True) or not any(
            g.get("name") == GROUNDING_ROD and g.get("enabled", True) for g in group.get("gems") or []):
        return 0.0, []
    label = f"{GROUNDING_ROD}: Lightning Burst when a Chaining Lightning beam hits the Electrocuted boss*"
    spot = next((i for i, s in enumerate(group.get("skills") or [], start=1)
                 if (s.get("id") or s.get("skillId")) == LIGHTNING_BURST_ID), None)
    if spot is None:
        return 0.0, [{"label": label, "value": "0", "confidence": "LOW",
                      "basis": f"PoB lists no {LIGHTNING_BURST_ID} in the main group (0)"}]
    if "ElectrocuteDurationMod" not in stats:  # (the Electrocute length field, as prolonged_for reads it)
        stats = {**stats, **build.call("stats", fields=["ElectrocuteDurationMod"])}
    shared = with_main_share(build, stats, main)
    electro, electro_how = models.immobilised_share(shared, "Electrocute")
    mine = models.hits_per_second(models.at_main_share(shared)) * number(stats.get("ElectrocuteBuildupAvg")) / 100
    every = mine + models.thorns_fill(stats, "Electrocute") + models.others_fill(stats, "Electrocute")
    own = mine / every if every > 0 else 0.0
    beams, beams_how = assumptions.detonator_rate(group.get("index"), GROUNDING_BEAMS_DIRECT,
                                                  exact=GROUNDING_BEAMS_DIRECT)
    row = next(iter(build.call("useRates", indices=[group["index"]], actives=[spot])["rates"] or []), None) or {}
    hit = number(row.get("AverageHit") or row.get("MainHand.AverageHit") or row.get("combinedDPS"))
    hit *= min(number(row.get("hitChanceUse") or row.get("HitChance") or 100.0), 100.0) / 100
    cooldown = number(row.get("cooldown")) or 0.3
    share = electro * own
    rate = grounding_rod_rate(cooldown, beams, share)
    dps = rate * hit
    why = (f"the boss Electrocuted {electro:.0%} of the fight ({electro_how or 'no Electrocute buildup'}), "
           f"{own:.0%} of the bar from {main.name}" if electro > 0 else
           f"the boss never Electrocuted ({electro_how or 'no Electrocute buildup on the main skill'})")
    return dps, [{"label": label, "value": f"+{dps:,.1f} DPS", "confidence": "MEDIUM-LOW",
                  "basis": (f"PoB rates Lightning Burst 0 a second. Grounding Rod while {why}: {share:.1%} of beams "
                            f"land on it; beams hitting the boss directly {beams:.2f}/s ({beams_how}; one a use); "
                            f"{rate:.3f} bursts/s (at most one a {cooldown:g} s cooldown) x {hit:,.1f} a burst. Not "
                            f"counted: {GROUNDING_BEAMS_NOT_COUNTED}"),
                  "play": (f"Electrocute the boss with {main.name}, then hit it with Arc / Ball Lightning / Orb of "
                           "Storms beams while it stays Electrocuted: each beam sets off a Lightning Burst (one a "
                           f"{cooldown:g} s). Without a beam spell beside it: +0; with it: +{dps:,.1f} DPS")}]


# Eviscerate (R10 GEMR7; stub_damage_unread_10 row 62). 1.0 act_str.lua EvisceratePlayer (a Strike; ConsumesCharges,
# SkillConsumesFrenzyChargesOnUse, HasUsageCondition): "Consumes your Frenzy Charges to teleport to enemies around you
# and Strike them"; eviscerate statset texts (and poe2db Eviscerate, 16 Dec, the same lines): "Requires 1 Frenzy Charge
# to use this Skill", "Strikes 3 times per Frenzy Charge Consumed, with 480% more Attack Speed"
# (eviscerate_number_of_flickers_per_frenzy_charges_consumed 3, +0.05 a quality: 4 at 20%;
# eviscerate_attack_speed_+%_final_while_flickering 480), "Deals 5% more damage per previous Strike during Skill use"
# (skill_kill_zone_damage_+%_final_per_flicker 5); kills add Strikes (Rare / Unique 3) and widen the zone: none on a
# lone boss (not counted). poe2db also: "You cannot gain Frenzy Charges while using this Skill": (GEMR38, MECHR21's note:
# was "an OVERCOUNT, labelled, not cut") applied since mech-r1 b08a0e513 (conditions.NO_FRENZY_DURING_STAT ->
# _main_no_frenzy: its own Strikes feed no Frenzy line; the other pressed skills' hits still do, conditions._side_hit_gains)
# and GEMR32 677460bdd (the gains during its use time cut by its busy share, conditions.FRENZY_BUSY). Readers before: none
# (checked: Eviscerate and the three stat ids over gem-10 and the lane tips); the charge model already lists it as a
# Frenzy consumer by its type (one charge a use). Real PoB POE2T31049 (the skeleton, no Frenzy source): PoB scores it as
# one hit a use at 1.34 uses/s, 15.7 DPS, and our score kept that.
# Model (MEDIUM-LOW): the player lets Frenzy Charges reach their maximum M before a use (the ramp rewards it): each use
# Strikes S = n M times, each at PoB's hit, the k-th x (1 + 5% k): average x (1 + 0.05 (S - 1) / 2). Strikes a second =
# min(n x the Frenzy Charges a second reaching it (conditions.charges_reaching: capped at its own asks, the lower
# reading), the flicker pace (1 + 480%) x PoB's use rate). DPS MORE = Strikes a second x that average / PoB's use rate.
# No Frenzy Charge reaching it: 0 (it can't be used; no flat rate).
EVISCERATE = "Eviscerate"
EVISCERATE_STATS = ("eviscerate_number_of_flickers_per_frenzy_charges_consumed",
                    "eviscerate_attack_speed_+%_final_while_flickering", "skill_kill_zone_damage_+%_final_per_flicker")
EVISCERATE_DEFAULTS = (3.0, 480.0, 5.0)
EVISCERATE_ENTRY = "model-gemr7-eviscerate-strikes"


def eviscerate_factor(speed: float, frenzy: float, most: float, per_charge: float, flicker_more: float,
                      ramp: float) -> tuple[float, float, float]:
    """(DPS factor on PoB's one-hit-a-use, Strikes a second, Strikes a use) (see above)."""
    if speed <= 0 or frenzy <= 0 or per_charge <= 0:
        return 0.0, 0.0, 0.0
    strikes = per_charge * max(most, 1.0)
    average = 1 + ramp / 100 * (strikes - 1) / 2
    rate = min(per_charge * frenzy, (1 + flicker_more / 100) * speed)
    return rate * average / speed, rate, strikes


def eviscerate_for(assumptions, main, stats: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Eviscerate as the main skill (see above); `stats` the models() stats (Speed, FrenzyChargesMax)."""
    from builder.search import conditions, models
    if main is not None:
        assumptions.build.frenzy_busy_k = 0.0  # (GEMR32: conditions.FRENZY_BUSY, set below for Eviscerate only)
        assumptions.build.spend_all_uses = {}  # (TRAIN193A: missing7.spend_all's note, set below for Eviscerate only)
    if main is None or main.name != EVISCERATE or not rules10.on() or EVISCERATE_ENTRY in forbidden:
        return [], []
    build = assumptions.build
    speed = number(stats.get("Speed"))
    if speed <= 0:
        return [], []
    raw = build.call("activeSkills", levelStats=[main.name])["skills"]
    own = next((s.get("levelStats") or {} for s in raw if s.get("name") == main.name
                and s.get("group") == main.group and not s.get("disabled")), {})
    per_charge, flicker, ramp = (number(own.get(k)) or d for k, d in zip(EVISCERATE_STATS, EVISCERATE_DEFAULTS))
    most = number(stats.get("FrenzyChargesMax")) or number(build.call("stats", fields=["FrenzyChargesMax"]).get(
        "FrenzyChargesMax"))
    frenzy, how = conditions.charges_reaching(build, "Frenzy", main.name)
    from builder.search import missing6
    longer, on_kills = missing6.eviscerate_on_packs(build, main, per_charge * max(most, 1.0), ramp, EVISCERATE_ENTRY)
    per_charge *= longer  # (MISSING6, U90: "Killing Blows grant Additional Strikes", on a map's packs)
    factor, rate, strikes = eviscerate_factor(speed, frenzy, most, per_charge, flicker, ramp)
    pace = (1 + flicker / 100) * speed
    build.frenzy_busy_k = per_charge / pace if pace > 0 else 0.0  # (GEMR32: its use time a Frenzy Charge, FRENZY_BUSY)
    build.spend_all_uses = {EVISCERATE: rate / strikes} if strikes > 0 else {}  # (TRAIN193A: one use a full set of charges)
    label = f"{main.name}: Strikes per Frenzy Charge consumed*"
    mods = [models.raw_mod("Damage", "MORE", (factor - 1) * 100, skill=main.name, tag=EVISCERATE_ENTRY)]
    if factor <= 0:
        return mods, [{"label": label, "value": "x0", "confidence": "MEDIUM", "entry": EVISCERATE_ENTRY,
                       "basis": (f"It requires a Frenzy Charge a use and none reaches it ({how}): it can't be used "
                                 f"(PoB scores {speed:.2f} uses/s regardless)"),
                       "play": f"{main.name} needs a Frenzy Charge source: without one it can't be used"}]
    average = 1 + ramp / 100 * (strikes - 1) / 2
    return mods, [{"label": label, "value": f"x{factor:.3f}", "confidence": "MEDIUM-LOW", "entry": EVISCERATE_ENTRY,
                   "basis": (f"PoB scores one hit a use at {speed:.2f}/s. Each use spends all {max(most, 1.0):g} "
                             f"Frenzy Charges (waiting for the maximum): {strikes:g} Strikes ({per_charge:g} a charge), "
                             f"{ramp:g}% more per previous Strike, x{average:.3f} on average; {rate:.2f} Strikes/s "
                             f"(the charges reaching it, {how}, or the flicker pace {1 + flicker / 100:g} x "
                             f"{speed:.2f}, the lower): x{factor:.3f}. "
                             + (on_kills or "An add's death gives back the Strike it took: 0 beside a boss") + "; the Mana cost still read at PoB's use pace (fewer real uses: a cost OVERCOUNT, labelled)"),
                   "play": (f"Build Frenzy Charges to the maximum, then {main.name}: each spends them all for "
                            f"{strikes:g} ramping Strikes")}]


# Kinetic Overload (R10 GEMR7; stub_damage_unread_10 row 77). 1.0 act_dex / crossbow KineticOverloadPlayer: "Raise your
# Crossbow to Block all incoming Blockable hits. Releasing creates a kinetic blast ... Deals more damage based on your
# Heavy Stun Buildup. While your Crossbow is raised Blocking too much damage may Heavy Stun you";
# damage_+%_final_per_5%_heavy_stun_threshold_buildup 10 ("Deals 10% more Damage per 5% Heavy Stun buildup on you",
# kinetic_overload.csd); active_skill_heavy_stun_decay_after_action_delay_ms 2000. No reader before (checked: Kinetic
# Overload and the stat over gem-10 and the lane tips). Model (MEDIUM-LOW), the Resonating Shield reading
# (recovery.channel_heavy_stun: held raised, the bar never decays between back-to-back uses, each blocked boss hit adds
# its buildup, a full bar Heavy Stuns you 3 s): the bar climbs one blocked hit at a time, B_j = j x the mean buildup a
# hit, j = 0 .. n - 1 (n the hits to fill it), each step lasting one blocked-hit gap, releases spread evenly over the
# climb: MORE = mean_j (1 + 10% x floor(B_j / 5%)), x (1 - the share of the fight Heavily Stunned). The raised
# crossbow's Block of every Blockable hit and its lost Evasion are NOT applied to the defences (recovery's raised-shield
# set holds shields; whether "while your Shield is raised" lines reach a crossbow is UNVERIFIED): a labelled gap.
KINETIC_OVERLOAD = "Kinetic Overload"
KINETIC_STAT = "damage_+%_final_per_5%_heavy_stun_threshold_buildup"
KINETIC_ENTRY = "model-gemr7-kinetic-overload-buildup"


def main_copy(rows: list[dict], main) -> dict:
    """(GEMR37, MECHR46) mech-r1's models.main_copy(rows, main.name, main.group) where the branch has it: the enabled row
    named as the main in the main's own group first, else the first enabled one by name ({} without). The same rule
    inline until the train merges mech-r1 d83f5d291 (one reader, not a second rule)."""
    from builder.search import models
    group = getattr(main, "group", None)
    if hasattr(models, "main_copy"):
        return models.main_copy(rows, main.name, group)
    named = [r for r in rows if r.get("name") == main.name and not r.get("disabled")]
    return next((r for r in named if group is not None and r.get("group") == group), named[0] if named else {})


# (GEMR35; the manager 19 Dec 07:43 FOR GEM from PARSE21, parse-3 18126cfc6 / 451dec25d) ONE hit-mix reader of the bar:
# before, the gem lane's Heavy Stun readers (Kinetic Overload here, Retaliate's parry in support10, the Retaliate Raise
# Shield taps in models) took ONE average blocked hit (sum(w x b) over recovery.heavy_buildups' per-type averages), so a
# mix of small and large hits read as its mean (a big hit that fills the bar alone, or small ones that never do, lost).
# hit_mix: parse-3's recovery.hit_mix (the preset's own skill hits, each one hit, else the per-type averages) where the
# branch has it, else heavy_buildups (gem-10 before the train merges parse-3: the per-type list, still read per hit);
# one reader, not a second model of the bar.
def hit_mix(stats: dict, scale: float = 1.0) -> tuple[list[tuple[float, float]], str]:
    """([(share of the boss's hits, bars one blocked / parried hit gives)], how): parse-3's reader where present."""
    from builder.search import recovery
    read = getattr(recovery, "hit_mix", None) or recovery.heavy_buildups
    return read(stats, scale)


# (GEMR37; PARSE21's on_worst_preset, THE USER's MECHD4 / AUDIT29 A29-1 rule boss_hits.gain_floor applies) the gem
# lane's hit-mix readers are GAINS for the player (Kinetic Overload's damage, Retaliate's buildup share): on the
# worst-case pinnacle (a composite with no skill list: hit_mix fell back to its pooled per-type averages, the biggest
# hit of each type, a mix no real boss has) each is read on every real preset's own hits and pace
# (boss_hits.real_readings) and the LOWEST is taken, the preset named; a named boss reads its own, as before.
def floor_on_worst(stats: dict, read, key=lambda r: r[0]) -> tuple[object, str]:
    """(reading, where): read(stats) on a named boss (where ""); on the worst-case pinnacle the reading with the lowest
    key over the real presets (each read marked _real_read, so a nested reader doesn't recurse), where naming it and the
    highest."""
    from builder.search import boss_hits

    worst = boss_hits._worst()
    if worst is None or boss_hits.boss_name(stats) != worst or stats.get("_real_read"):
        return read(stats), ""
    rows = [(name, read({**r, "_real_read": True})) for name, r in boss_hits.real_readings(stats)]
    if not rows:
        return read(stats), ""
    low = min(rows, key=lambda r: key(r[1]))
    high = max(rows, key=lambda r: key(r[1]))
    return low[1], (f"worst case: a gain reads the lowest real boss (AUDIT29 A29-1), {low[0]}'s"
                    + (f"; the highest, {high[0]}'s, not counted" if high[0] != low[0] else ""))


def kinetic_mix(buildups: list[tuple[float, float]], per5: float, grid: int = 2000) -> tuple[float, float]:
    """(the average MORE over the bar's climbs, expected blocked hits to fill it) when each blocked hit is drawn from
    `buildups` [(chance, bars)] (the rest build nothing but still pass a gap): the renewal over the bar in 1/grid steps,
    MORE at each hit's release taken at the bar before that hit (as kinetic_factor's B_j), averaged over the hits of a
    climb (a release each blocked-hit gap, as before). (1.0, 0) when no hit builds any."""
    probs: dict[int, float] = {}
    for w, b in buildups:
        if w > 0 and b > 0:
            k = max(1, math.ceil(b * grid - 1e-9))
            probs[k] = probs.get(k, 0.0) + w
    hit = min(sum(probs.values()), 1.0)
    if hit <= 0:
        return 1.0, 0.0
    small = sorted((k, p) for k, p in probs.items() if k < grid)
    more_sum, hits = [0.0] * (grid + 1), [0.0] * (grid + 1)
    for x in range(grid - 1, -1, -1):
        m = 1 + per5 / 100 * math.floor(x * 100 / grid / 5 + 1e-9)
        tm, th = m, 1.0
        for k, p in small:
            if x + k >= grid:
                break
            tm += p * more_sum[x + k]
            th += p * hits[x + k]
        more_sum[x], hits[x] = tm / hit, th / hit
    return more_sum[0] / hits[0], hits[0]


def kinetic_factor(mean: float, per5: float) -> tuple[float, int]:
    """(the average MORE over the bar's climb, blocked hits to fill it) for a mean buildup a hit (bars)."""
    if mean <= 0:
        return 1.0, 0
    hits = max(1, math.ceil(1 / mean - 1e-9))
    steps = [min(j * mean, 0.9999) for j in range(hits)]
    return sum(1 + per5 / 100 * math.floor(b * 100 / 5 + 1e-9) for b in steps) / hits, hits


def kinetic_overload_for(assumptions, main, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Kinetic Overload as the main skill (see above)."""
    from builder.search import models, recovery
    if main is None or main.name != KINETIC_OVERLOAD or not rules10.on() or KINETIC_ENTRY in forbidden:
        return [], []
    build = assumptions.build
    raw = build.call("activeSkills", levelStats=[main.name])["skills"]
    own = main_copy(raw, main).get("levelStats") or {}  # (MECHR46: the main group's copy, not the first by name)
    per5 = number(own.get(KINETIC_STAT)) or 10.0
    stats, support, texts = recovery._heavy_stun_reads(build, main.name)
    scale, what = recovery.heavy_stun_scale(texts, support, channel=True)
    def one(st: dict) -> tuple[float, float, float, str, float, str]:
        buildups, how = hit_mix(st, scale)  # (GEMR35: each blocked hit from the mix, not one average)
        more, fill = kinetic_mix(buildups, per5)
        share, _rate, stun_how = recovery.channel_heavy_stun(st, scale)
        return more * (1 - share), more, fill, how, share, stun_how

    (factor, more, fill, how, share, stun_how), where = floor_on_worst(stats, one)  # (GEMR37: a gain, the lowest)
    if where:
        how = f"{where}: {how}"
    hits = round(fill, 1)
    label = f"{main.name}: more damage per 5% Heavy Stun buildup on you*"
    note = {"label": label, "value": f"x{factor:.3f}", "confidence": "MEDIUM-LOW", "entry": KINETIC_ENTRY,
            "basis": (f"{per5:g}% more per 5% of your Heavy Stun bar at release; the bar climbs by each blocked boss "
                      f"hit's buildup ({how}), a Heavy Stun every {hits:g} blocked hits on average: x{more:.3f} "
                      f"averaged over the climb; "
                      f"{stun_how}: x{1 - share:.3f} for the time stunned. Not applied: the raised crossbow's Block of "
                      "every Blockable hit and no Evasion (a defence gap, labelled)"
                      + (f" (threshold: {', '.join(what)})" if what else "")),
            "play": (f"Hold {main.name} raised through the boss's hits and release often: the fuller your Heavy Stun "
                     f"bar the harder it hits (x{more:.2f} on average), but a full bar stuns you")}
    if abs(factor - 1) < 1e-9:
        return [], [note]
    return [models.raw_mod("Damage", "MORE", (factor - 1) * 100, skill=main.name, tag=KINETIC_ENTRY)], [note]


# Maligaro's Extraction (R10 GEMR8; stub row 60; the item Maligaro's Perfection, The Grand Heist, Infiltrator). 1.0
# overlay other.lua MaligarosPerfectionPlayer: "Channel Maligaro's Power, extend your arm and rip the Impales from targets
# in front of you, pulling the shards into your grasp. Releasing the Skill fires the shards." Two sets:
# - "Extraction" (Attack Area, 6 m): blade_vortex_number_of_extractions_per_use_time 4 (skill_stat_descriptions: at 1
#   "Hits one Impaled target per Attack time to create a blade / Removes an Impale from a Corpse instead if no target was
#   Hit"; at 2+ "Hits up to {0} targets per Attack time / Removes Impales from Corpses instead if no target was Hit"),
#   number_of_allowed_maligaros_perfection_stacks 50 ("Can Extract up to 50 Impales per use"), cannot_impale;
# - "Blades" (the projectiles fired on release): cannot_impale + cannot_extract_impale,
#   blade_vortex_damage_+%_final_per_additional_impale_extracted 100 ("Blades deal 100% more damage for each additional
#   Impale Extracted to create them"), Poisoned / Spectral / Electrified variants.
# Second source: poe2db Maligaros_Extraction (16 Dec): the same lines ("Hits up to 4 targets per Attack time", "Removes
# Impales from Corpses instead if no target was Hit", "Cannot Impale", "Can Extract up to 50 Impales per use", "Cannot
# inflict or Extract Impale", "Blades deal 100% more damage for each additional Impale Extracted ..."); Maligaro's
# Perfection: "Extract up to 1 additional Impales on Hit".
# Reading (MEDIUM): a blade is made by an Extracting hit on an Impaled target; with no Impale on the lone boss there is no
# such hit and no blade. (Its fallback, "Removes Impales from Corpses instead if no target was Hit", needs Impaled add
# corpses: not read, an UNDERCOUNT on a fight with adds; the lone-boss convention.) PoB scores the Blades set at every
# Attack time regardless
# (21.3 DPS on the skeleton with no Impale source, POE2T31048): an OVERCOUNT. Real PoB with this model: no source
# 21.3 -> 0 (POE2T31053 / 31055); a side Bonestorm pressed 0.5/s x0.991, 2/s x1.0 (POE2T31057). On a lone boss one hit an Attack time ("up
# to 4 targets": one target). The skill can't Impale, so the Impales come from the build's other sources (the same
# sources as assumptions.impale: other groups' Impaling hits, minions' innate Impales, Crystalline Shards' explosions),
# shared among every Extracting Attack of the build in proportion to its Extractions (r10_models10.impale_flow; MEDIUM).
# Impales taken a Maligaro hit k = E x min(1, inflow / capacity) (E = Impales an Extracting hit takes,
# LedgerImpaleExtractEach). Below 1, k of the hits make a one-Impale blade; from 1 to E, every hit makes a blade of k
# Impales at 1 + 100% x (k - 1): the DPS factor on PoB's one-blade-a-hit is k either way. The Extracted Impales' own stored
# damage is counted already by assumptions.impale (the main row's LedgerImpaleExtract): not added here. Not counted
# (UNDERCOUNT, labelled): the Extraction set's own hit (on an Impaled boss) and the variants' Chaos / Lightning.
# (GEMR26: was an UNDERCOUNT) the Poisoned variant: its Blades set carries blade_vortex_poisoned_blades_have_poison_effect_
# +%_final 500 (other.lua 40651; maligaros_perfection_statset_1.lua: "Blades Extracted from Poisoned targets Poison on Hit,
# with 500% more Magnitude"), read as Blade Vortex's (preview.vortex.poisoned_blade_mods: 100% Poison chance and 500% more
# Poison Magnitude while the boss is Poisoned, only with another Poison chance on the skill, the seed gate), where blades
# are made (factor > 0). poe2db's Maligaro's Perfection page (the notable) shows no Poison line; its granted skill's page
# wasn't read (the game files kept).
MALIGARO = "Maligaro's Extraction"
MALIGARO_ENTRY = "model-gemr8-maligaro-blades"


def maligaro_factor(extract_each: float, inflow: float, capacity: float) -> float:
    """Impales a Maligaro hit takes (= the DPS factor on PoB's one blade a hit) (see above)."""
    if inflow <= 0 or capacity <= 0:
        return 0.0
    return max(extract_each, 1.0) * min(1.0, inflow / capacity)


# (GEMR29 row 2; MECHR26 row 30, an OVERCOUNT) A held Extraction channel's wind-up at each restart. The 1.0 overlay
# (game 27464856) gives BladeVortexPlayer channel_start_duration_as_%_of_use_time 155 and MaligarosPerfectionPlayer 50,
# both with channel_start_ignores_dual_wielding_attack_speed_modifiers and channel_end_ignores_dual_wielding_attack_speed_
# modifiers; Blade Vortex also has active_skill_attack_speed_+%_final_while_dual_wielding 30 (PoB maps it to Speed MORE
# under DualWielding, SkillStatMap). PoB reads none of the channel start / end stats (checked: grep of vendor PoB src
# Modules and the 1.0 overlay's SkillStatMap: only the old channel_end_duration_as_%_of_attack_time is mapped, to
# channelPercentOfAttackTime, which no Module reads), and models.CHANNEL_WINDUP (MECHB50) holds the 0.5 list without
# these two (checked: git grep channel_start / CHANNEL_WINDUP over gem-10, mech-r1, parse-3, items-17, roles-1, fixup-2,
# pbexport-8, main). So PoB's Extractions run nonstop. MECHB50's reading: the player holds the channel and restarts it
# after each dodge roll (assumptions.roll_rate, the build's own rolls), each restart a wind-up of 155% (50%) of the use
# time, at the speed WITHOUT the dual-wield lines (the "ignores" flag): Blade Vortex's 30% more taken back out when the
# skill is used dual wielding (useRates' weapons "both" / "alternate"); the tree's "increased Attack Speed while Dual
# Wielding" lines are NOT taken out (they sit inside PoB's increased total: the wind-up a little short, the OVERCOUNT
# side, named). The end is cut off by the dodge (MECHB50's headline; UNVERIFIED). Extractions kept = 1 - rolls x
# wind-up. It costs blades only where the Extractions, not the Impales, are the limit: an Impale left on the boss waits
# for the next Extraction (the Impale's own duration and stack cap not read, LOW). Rows: the dual-wield lines speeding
# the wind-up too (the old reading). Maligaro's Extraction is channel-and-release (its blades fire on release): the
# releases' own wind-ups and ends depend on how long it's held (up to 50 Impales a use) and are NOT counted here
# (UNVERIFIED, an OVERCOUNT left, named). Cyclone (channel_end 180%, no start stat) is left to MECHB50's convention: the
# end cut by the dodge, nothing in the headline.
EXTRACT_WINDUP = {"Blade Vortex": 155.0, MALIGARO: 50.0}  # channel_start_duration_as_%_of_use_time (game 27464856)
EXTRACT_DUAL_MORE = {"Blade Vortex": 30.0}  # active_skill_attack_speed_+%_final_while_dual_wielding (Maligaro's: none)


def extraction_kept(name: str, speed: float, rolls: float, dual: bool, ignore_dual: bool = True) -> float:
    """The share of a held Extraction channel's time spent Extracting: 1 - rolls x the wind-up, the wind-up
    EXTRACT_WINDUP[name]% of the use time (1 / `speed`), with the dual-wield MORE taken back out when `dual` and
    `ignore_dual` (see above). 1 for another skill or no rate."""
    pct = EXTRACT_WINDUP.get(name)
    if not pct or speed <= 0 or rolls <= 0:
        return 1.0
    use = 1.0 / speed
    if dual and ignore_dual:
        use *= 1 + EXTRACT_DUAL_MORE.get(name, 0.0) / 100
    return max(0.0, 1.0 - rolls * pct / 100 * use)


def extraction_restarts(build, main_name: str, speed: float) -> tuple[float, str]:
    """(kept, how) for the main skill `main_name` at PoB's `speed` uses a second, from the build's own dodge rolls (see
    above); (1, "") when not one of these skills or nothing gives a rate."""
    if main_name not in EXTRACT_WINDUP or speed <= 0:
        return 1.0, ""
    try:
        from builder.search import assumptions as assumptions_mod
        roll = assumptions_mod.roll_rate(build, [])
        rolls, roll_how = number(roll.get("rolls")), str(roll.get("how") or "")
    except Exception:  # (a stand-in build in a unit test)
        return 1.0, ""
    if rolls <= 0:
        return 1.0, ""
    dual = False
    try:
        group = build.main_group() or {}
        rates = build.call("useRates", indices=[group["index"]])["rates"]
        dual = any(r.get("weapons") in ("both", "alternate") for r in rates)
    except Exception:
        pass
    kept = extraction_kept(main_name, speed, rolls, dual)
    row = extraction_kept(main_name, speed, rolls, dual, ignore_dual=False)
    more = EXTRACT_DUAL_MORE.get(main_name, 0.0)
    how = (f"a {EXTRACT_WINDUP[main_name]:g}% wind-up of its use time at each restart, {rolls:.3f} restarts a second "
           f"({roll_how}): Extracting x{kept:.3f} of the time"
           + (f" (dual wielding: the wind-up ignores its {more:g}% more Attack Speed; with it: x{row:.3f}, a row)"
              if dual and more else "")
           + "; the tree's dual-wield Attack Speed lines left in the wind-up (a little high); the end cut by the dodge "
             "(GEMR29, LOW)")
    return kept, how


# (GEMR29 round 2, the manager 12:26: "Arctic Cyclone / Blade Plunge / Worldcutter end animations as rows") The 1.0
# overlay's channel_end_duration_as_%_of_use_time (game 27464856), which PoB reads nowhere (checked, a8dc129e1's note):
# - Cyclone 180 (with channel_end_ignores_dual_wielding_attack_speed_modifiers; its own active_skill_attack_speed_+%_
#   final_while_dual_wielding -35, so the end ignores that 35% LESS: shorter than PoB's dual-wield use time) and Arctic
#   Cyclone 180 (RequiresBothHands: no dual wielding): held channels; MECHB50's convention cuts the end with the dodge
#   (the headline x1), the row pays it at each dodge restart (assumptions.roll_rate, the build's own rolls).
# - Blade Plunge 80: a channel-and-release; each release (a channel of preview.plunge.best_channel's n plunges, one an
#   attack time) is followed by the end. Of player skills it alone carries channelled_skill_is_treated_as_a_non_
#   channelled_for_cancelling_timing (checked: every 1.0 overlay Data/Skills file; and the game's own tables, game
#   27464856: Stats row 25147 is used by GrantedEffectStatSets BladePlungePlayer and two monster sets, BladePlungeRogueExile
#   and PlungingBladeRogueExileDuelist1, and by no Mods row; poe2db not checked, AUDIT105 409c NIT), read as the end being cancellable like an attack's into the next
#   use (UNVERIFIED): the headline x1; the row pays 0.8 attack times a release, x n / (n + 0.8) on its plunges and
#   explosions. (models.CHANNEL_RELEASE, MECHB52, pays the end for Perfect Strike / Gathering Storm / Snipe / Plasma
#   Blast, which don't carry that flag.)
# - Worldcutter 37: already read by its own model (WORLDCUTTER_END_STAT below), not here.
# Not here either, already read: Flame Breath's 400% wind-up (models.flame_breath_model, MECHB51, a Talisman skill: no
# dual wielding) and Crushing Earth's 125% (crushing_hold, a Spell: no Attack Speed).
CHANNEL_END_ROWS = {"Cyclone": 180.0, "Arctic Cyclone": 180.0, "Blade Plunge": 80.0}
# (REL10, patch 1.0.1: "Significantly shortened the minimum Channel time and the time after the Skill ends ... for Cyclone")
# (MECHR67, read from the 1.0.1 export, game 27643583) 1.0.1 takes channel_end_duration_as_%_of_use_time OFF CyclonePlayer
# and ArcticCyclonePlayer: no end animation left to pay, so their row goes (live_stats' `gone`; the typed 180 before, an
# OVERCOUNT of the row's cost). Blade Plunge keeps its 80. The START, channel_start_lock_cancelling_of_attack_time_%, goes
# from 230 to 135 on both: how long a channel must be held before another action may cut it. No model of ours charges it
# (checked: builder/search and builder/preview for the stat's name, 24 Dec) and it stays a note: a channel held on the boss
# hits through it, and a shorter one frees the player sooner to dodge, which no DPS row reads.
CHANNEL_END_SETS = {"Cyclone": "CyclonePlayer", "Arctic Cyclone": "ArcticCyclonePlayer", "Blade Plunge": "BladePlungePlayer"}
CHANNEL_END_DUAL = {"Cyclone": -35.0}  # (its dual-wield speed line, which the end ignores)
CHANNEL_END_RELEASE = {"Blade Plunge"}


def channel_end_row_pct(name: str) -> float:
    """(REL10) `name`'s end animation in % of its use time: the newest export's, CHANNEL_END_ROWS (1.0.0's) without it."""
    from builder.search import live_stats

    typed = CHANNEL_END_ROWS.get(name)
    if typed is None:
        return 0.0
    return live_stats.value(CHANNEL_END_SETS[name], "channel_end_duration_as_%_of_use_time", typed, gone=0.0)


def channel_end_row_factor(name: str, speed: float, rolls: float, dual: bool, plunges: int = 0) -> float:
    """The row's factor for paying `name`'s end animation (see above): a held channel x(1 - rolls x the end), the end
    at the speed without its dual-wield line when `dual`; a release x n / (n + end) for `plunges` n a channel."""
    pct = channel_end_row_pct(name)
    if not pct or speed <= 0:
        return 1.0
    end = pct / 100
    if name in CHANNEL_END_RELEASE:
        return plunges / (plunges + end) if plunges > 0 else 1.0
    use = 1.0 / speed
    if dual:
        use *= 1 + CHANNEL_END_DUAL.get(name, 0.0) / 100
    return max(0.0, 1.0 - max(rolls, 0.0) * end * use)


def channel_end_note(build, main_name: str, speed: float) -> list[dict]:
    """The end-animation row's note for the main skill (see above); [] for another skill or no rate."""
    if not rules10.on() or main_name not in CHANNEL_END_ROWS or speed <= 0:
        return []
    pct = channel_end_row_pct(main_name)
    if pct <= 0:  # (MECHR67: 1.0.1's Cyclones have no end animation)
        return []
    if main_name in CHANNEL_END_RELEASE:
        from builder.preview import buried as _buried, plunge
        from builder.search import r10_models10 as _m10
        # (GEMR38, MECHR40 (2)) the channel plunge_model picks: the build's Blade Limit and Blades a plunge (was 10 / 3)
        try:
            _bonus = _m10.blade_limit_bonus(_m10.build_lines(build))
        except Exception:  # (a stand-in build in a unit test)
            _bonus = 0
        n = plunge.best_channel(speed, plunge.blade_limit() + _bonus, _buried.plunge_fissures(build))[0]
        row = channel_end_row_factor(main_name, speed, 0.0, False, n)
        how = (f"each release (a channel of {n} plunge(s), one an attack time) is followed by its {pct:g}% end "
               f"animation: paid, x{row:.3f} on the plunges and their Blades' explosions. The headline x1: it alone "
               "carries 'treated as a non-channelled skill for cancelling timing', read as the end cancelled into "
               "the next use (UNVERIFIED)")
    else:
        try:
            from builder.search import assumptions as assumptions_mod
            roll = assumptions_mod.roll_rate(build, [])
            rolls, roll_how = number(roll.get("rolls")), str(roll.get("how") or "")
        except Exception:  # (a stand-in build in a unit test)
            return []
        if rolls <= 0:
            return []
        dual = False
        try:
            group = build.main_group() or {}
            rates = build.call("useRates", indices=[group["index"]])["rates"]
            dual = any(r.get("weapons") in ("both", "alternate") for r in rates)
        except Exception:
            pass
        row = channel_end_row_factor(main_name, speed, rolls, dual)
        how = (f"paid at each restart after a dodge roll, {rolls:.3f} a second ({roll_how}): x{row:.3f}"
               + (" (dual wielding: the end ignores its 35% less Attack Speed)" if dual and main_name in CHANNEL_END_DUAL
                  else "")
               + ". The headline x1: the dodge cuts the end (MECHB50's convention, UNVERIFIED)")
    return [{"label": f"{main_name}: its {pct:g}% channel end animation (a row; not in the headline)*",
             "value": "x1", "confidence": "LOW",
             "basis": (f"the 1.0 data's channel_end_duration_as_%_of_use_time {pct:g}, which PoB doesn't read: "
                       f"{how} (GEMR29)"),
             "rows": [f"the end paid: x{row:.3f}"]}]


def maligaro_sources(build, breakers_of=None) -> list:
    """impale_others rows for the build's other groups, as assumptions.impale builds them (minions' innate Impales, each
    enabled non-main group with an Impale chance or an Extraction at its use rate, Crystalline Shards' explosions)."""
    from builder.search import assumptions as assumptions_mod, conditions as conditions_mod, models

    choices = models.press_choices(build)
    others = assumptions_mod.minion_impale_sources(build)
    main_index = (build.main_group() or {}).get("index")
    groups = [g for g in build.groups() if g["enabled"] and g["index"] != main_index]
    indices = [g["index"] for g in groups]
    rates = build.call("useRates", indices=indices)["rates"] if indices else []
    unpaid = unpaid_press_copies(rates, choices, groups)  # (GEMR25: its note)
    for rate in rates:
        if rate.get("index") in unpaid:
            continue
        if (number(rate.get("LedgerImpaleChance")) <= 0 and number(rate.get("LedgerImpaleChanceCrit")) <= 0
                and number(rate.get("LedgerImpaleExtract")) <= 0):
            continue
        uses = number(rate.get("speed")) if rate.get("triggered") else conditions_mod.skill_use_rate(rate, choices)[0]
        from builder.preview import knives  # (GEMR25: a side knife skill's knives a throw, as assumptions.impale)
        uses *= knives.side_knives(build, rate)[0]
        uses = models.queens_procession_uses(build, rate.get("name"), uses)  # (MECHR67: only while you sprint)
        others.append((str(rate.get("name") or "another skill"), uses, rate))
    return others + assumptions_mod.crystal_impale_sources(build, choices, breakers_of)


def maligaro_for(assumptions, main, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Maligaro's Extraction as the main skill, its blades held to the Impales reaching the boss."""
    from builder.search import models, r10_models10
    if main is None or main.name != MALIGARO or not rules10.on() or MALIGARO_ENTRY in forbidden:
        return [], []
    build = assumptions.build
    # (its own Extractions from Speed x hit chance, not PoB's TotalDPS / AverageHit: the MORE below zeroes those, and a
    # read of them would undo it the next settle round)
    # (at the main's share of the fight: its press scale, busy share and cost cut, assumptions.with_main_share)
    from builder.search import assumptions as assumptions_mod
    row = build.call("stats", fields=["Speed", "HitChance", "LedgerImpaleExtract", "LedgerImpaleExtractEach"])
    paced = models.at_main_share(assumptions_mod.with_main_share(build, row, main), per_use=False)
    hits = number(paced.get("Speed")) * min(number(row.get("HitChance") or 100.0), 100.0) / 100
    if hits <= 0:
        return [], []
    kept, kept_how = extraction_restarts(build, main.name, number(row.get("Speed")))  # (GEMR29: wind-ups)
    hits *= kept
    others = maligaro_sources(build, getattr(assumptions, "crystal_breakers", None))
    inflow, capacity = r10_models10.impale_flow(None, others)
    each = number(row.get("LedgerImpaleExtractEach")) or 1.0
    mine = hits * (number(row.get("LedgerImpaleExtract")) or 1.0) * each
    capacity += mine
    factor = maligaro_factor(each, inflow, capacity) * kept  # (GEMR29: Impales a PoB hit, PoB's hits x kept real)
    label = f"{main.name}: blades from the Impales reaching the boss*"
    sources = [f"{name} {uses:.2f}/s" for name, uses, r in others
               if models.impale_parts(r)["inflict"] > 0] or ["none"]
    mod = models.raw_mod("Damage", "MORE", (factor - 1) * 100, skill=main.name, tag=MALIGARO_ENTRY)
    if factor <= 0:
        return [mod], [{"label": label, "value": "x0", "confidence": "MEDIUM", "entry": MALIGARO_ENTRY,
                        "basis": ("It can't Impale (cannot_impale) and its Extraction hits only Impaled targets "
                                  "(\"Hits one Impaled target per Attack time to create a blade\"); nothing else in the "
                                  "build Impales the boss: no blade (PoB scores one a hit regardless)"),
                        "play": (f"{main.name} needs another skill (or the Impale support on one) that Impales the "
                                 "boss: without one it makes no blades")}]
    from builder.preview import vortex  # (GEMR26: the Poisoned blades, Blade Vortex's reading and seed gate)
    poison_mods, poison_how = vortex.poisoned_blade_mods(build, main)
    note = {"label": label, "value": f"x{factor:.3f}", "confidence": "MEDIUM", "entry": MALIGARO_ENTRY,
            "basis": (f"Impales on the boss {inflow:.2f}/s (sources: {', '.join(sources)}) against every Attack's "
                      f"Extractions {capacity:.2f}/s ({main.name}'s {mine:.2f}/s), shared by "
                      f"Extractions; it takes up to {max(each, 1.0):g} an Extracting hit: {factor:.3f} Impales a hit, "
                      "one blade a hit with 100% more damage for each Impale past the first (PoB scores one "
                      "one-Impale blade a hit). The Extraction hit's own damage and the Spectral / "
                      "Electrified blade variants not counted (UNDERCOUNT). "
                      + (f"Restarts: {kept_how}. " if kept_how else "") + poison_how),
            "play": (f"Impale the boss with another skill, then channel {main.name}: one blade an Impale Extracted")}
    if abs(factor - 1) < 1e-9:
        return poison_mods, [note]
    return [mod, *poison_mods], [note]


# Cluster Trap's bombs (R10 GEMR8; stub row 72). 1.0 overlay act_dex.lua: ClusterTrapThrowPlayer (cooldown 8 s) throws a
# Trap; its triggered ClusterTrapPlayer has two sets. ActiveSkills cluster_trap_throw: "Throw a Trap that fires a mass of
# small bomb Projectiles when Triggered. The bombs explode after a delay, or when Detonated. Both the Trap and the bombs
# Impale enemies with shrapnel when they explode." The Trap set: a 2.4 m explosion, inflict_impale_X_times_on_hit 3. The
# Projectiles set: base_number_of_projectiles 15 with number_of_projectiles_cannot_be_modified, projectiles_nova,
# ballistic_projectiles_always_bounce, projectile_ballistic_angle_override 70, active_skill_projectile_speed_+%_variation_
# final 90, a 1.2 m explosion each, base_skill_detonation_time 3000 with cluster_trap_bomblet_minimum_detonation_time_ms
# 1500, area_of_effect_radius_modifiers_apply_to_projectile_speed, inflict_impale_X_times_on_hit 1. Second source: poe2db
# Cluster_Trap (16 Dec): "Fires 15 Projectiles", "Number of Projectiles cannot be modified", "Fires Projectiles in a
# circle", "Explosion radius is 1.2 metres", "Detonation Time is 3 seconds", the Trap "Impales 3 times on Hit" and "2.4
# metres". Real PoB (POE2T31058, the level-20 skeleton): it scores the Trap set alone (2.55 DPS at one use / 8 s); one
# bomb is 0.87 DPS in the Projectiles set, and the other bombs count nothing: an UNDERCOUNT.
# Model (LOW): bombs on the boss = 15 x the share landing within 1.2 m x sqrt(A) + the boss's hit radius, over Cluster
# Grenade's mini-grenade landing band (models.CLUSTER_NEAR..CLUSTER_FAR x sqrt(A), a filled disc, RESEARCH45 R45-1;
# BORROWED: the same family of bouncing ballistic bomblets in a ring whose speed takes Area modifiers, no clip of Cluster
# Trap's own spread; RE-CHECK), the Trap triggered models.CLUSTER_OFFSET 1 m from the boss's centre (LOW; rows at 0 and
# 2.5 m), each bomb x the chance the boss is still there (bosses.still_there) when it goes off (cluster_trap_delay). Added as its own damage source (models.added_input, scaled by the scored set's
# TotalDPS in a what-if), not as a MORE on the skill, so the Trap's Impale reading isn't inflated. Not counted: the
# bombs' own Impales (1 each: an UNDERCOUNT of the Impales the build's Extracting attacks can take), the fuse cut
# by flight (no bomb speed in the data).
CLUSTER_TRAP = "Cluster Trap"
CLUSTER_TRAP_SETS = ("Trap", "Projectiles")
CLUSTER_TRAP_BOMBS = 15  # base_number_of_projectiles, number_of_projectiles_cannot_be_modified
CLUSTER_TRAP_BLAST = 1.2  # metres: the Projectiles set's active_skill_base_area_of_effect_radius 12
# (MECHR67; a small OVERCOUNT before) When a bomb goes off. The model took a mean fuse of (1.5 + 3) / 2 s, reading the
# 1500 ms as the shortest of a spread of fuses. Patch 1.0.1 says what it was: "Cluster Trap's bomb projectiles can now be
# detonated immediately, rather than waiting until a short time before it can be detonated", and the 1.0.1 export (game
# 27643583) drops cluster_trap_bomblet_minimum_detonation_time_ms from ClusterTrapBombletPlayer and keeps
# base_skill_detonation_time 3000. So: every bomb lies its full 3 s x the build's Detonation Time multiplier, unless a
# Detonator sets it off first, which it can after the wait (1.5 s before 1.0.1, none from it). How often comes from the
# build's own Detonator skills at their rates (infiltrator._detonators); no Detonator: the full fuse. D uses a second,
# taken evenly spread (Poisson): the mean delay is wait + (1 - e^(-D (fuse - wait))) / D. Each bomb still goes off once: a
# Detonator makes them land sooner, before the boss walks off, not more often. LOW: that a Detonator used on the boss
# reaches every bomb round it.
CLUSTER_TRAP_FUSE = 3.0  # s: ClusterTrapBombletPlayer's base_skill_detonation_time 3000
CLUSTER_TRAP_WAIT = 1500.0  # ms before a Detonator can set a bomb off (1.0.0; gone from 1.0.1's export: 0)
CLUSTER_TRAP_WAIT_STAT = "cluster_trap_bomblet_minimum_detonation_time_ms"
CLUSTER_TRAP_ENTRY = "model-gemr8-cluster-trap-bombs"


def cluster_trap_delay(mult: float, uses: float) -> tuple[float, str]:
    """(the mean seconds from a bomb's landing to its blast, how): its fuse x the Detonation Time multiplier `mult`, cut
    short by `uses` Detonator uses a second (see above)."""
    from builder.search import live_stats

    fuse = CLUSTER_TRAP_FUSE * max(number(mult), 0.0)
    wait = min(live_stats.value("ClusterTrapBombletPlayer", CLUSTER_TRAP_WAIT_STAT, CLUSTER_TRAP_WAIT, gone=0.0) / 1000, fuse)
    if uses <= 0 or fuse <= wait:
        return fuse, f"their {fuse:.2f} s fuse (no Detonator skill in the build sets them off sooner)"
    delay = wait + (1 - math.exp(-uses * (fuse - wait))) / uses
    return delay, (f"{delay:.2f} s on average: their fuse is {fuse:.2f} s, and the build's Detonators ({uses:.2f} uses a "
                   f"second) set them off sooner" + (f", from {wait:.2f} s on" if wait > 0 else "")
                   + " (LOW: a Detonator on the boss taken to reach every bomb)")


def cluster_trap_bombs(radius: float, area_mod: float, offset: float) -> float:
    """Bombs of one Cluster Trap that land within reach of a boss of hit radius `radius` m, the Trap `offset` m from it."""
    from builder.search import models
    scale = math.sqrt(max(number(area_mod) or 1.0, 0.0))
    near, far = models.CLUSTER_NEAR * scale, models.CLUSTER_FAR * scale
    reach = CLUSTER_TRAP_BLAST * scale + max(number(radius), 0.0)
    if far <= near:
        return 0.0
    steps, share = 400, 0.0
    for i in range(steps):
        r = near + (far - near) * (i + 0.5) / steps
        share += (1.0 if offset <= 0 and r <= reach else models.ring_share(r, reach, offset)) / steps
    return CLUSTER_TRAP_BOMBS * share


def cluster_trap_for(assumptions, main, group, stats: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Cluster Trap as the main skill, its bombs on the boss (see above)."""
    from builder.search import bosses, models
    if (main is None or main.name != CLUSTER_TRAP or not rules10.on() or CLUSTER_TRAP_ENTRY in forbidden
            or not group):
        return [], []
    build = assumptions.build
    sets = build.call("setRates", index=group["index"], active=group.get("mainActiveSkill") or 1)["sets"]
    dps = {x.get("label"): number(x.get("TotalDPS")) for x in sets}
    trap, bomb = dps.get(CLUSTER_TRAP_SETS[0], 0.0), dps.get(CLUSTER_TRAP_SETS[1], 0.0)
    scored = main.stat_set if main.stat_set in CLUSTER_TRAP_SETS else CLUSTER_TRAP_SETS[0]
    if bomb <= 0 or dps.get(scored, 0.0) <= 0:
        return [], []
    radius, radius_how = bosses.hit_radius(stats)
    area = number(stats.get("AreaOfEffectMod")) or 1.0
    rate = (build.call("useRates", indices=[group["index"]])["rates"] or [{}])[0]
    mult = number(rate.get("detonationTimeMod")) or 1.0
    blast = CLUSTER_TRAP_BLAST * math.sqrt(area)
    from builder.preview import infiltrator

    uses, _, set_off_by = infiltrator._detonators(build, main)
    delay, delay_how = cluster_trap_delay(mult, uses)
    there, there_how = bosses.still_there(stats, blast, delay)
    head = cluster_trap_bombs(radius, area, models.CLUSTER_OFFSET)
    # (the scored set counts as one: the Trap set scored -> every bomb added; the Projectiles set scored -> the Trap
    # and the other bombs added)
    added = head * bomb * there if scored == CLUSTER_TRAP_SETS[0] else trap + max(head * there - 1.0, -1.0) * bomb
    if added <= 0:
        return [], []
    factor = added / dps[scored]
    rows = []
    for label, offset in (("triggered on the boss's centre", 0.0), ("2.5 m off", 2.5)):
        n = cluster_trap_bombs(radius, area, offset)
        rows.append(f"{label}: {n:.1f} bombs, +{n * bomb * there:,.1f} DPS")
    note = {"label": f"{CLUSTER_TRAP}: its bombs on the boss*", "value": f"+{added:,.1f} DPS", "confidence": "LOW",
            "entry": CLUSTER_TRAP_ENTRY,
            "basis": (f"PoB scores the {scored} set alone (Trap {trap:,.2f}, one bomb {bomb:,.2f} DPS). Each Trap fires "
                      f"{CLUSTER_TRAP_BOMBS} bombs in a circle, each a {blast:.2f} m blast; landing "
                      f"{models.CLUSTER_NEAR * math.sqrt(area):.2f}-{models.CLUSTER_FAR * math.sqrt(area):.2f} m out "
                      f"(Cluster Grenade's minis' band, BORROWED, LOW); {radius_how}; the Trap {models.CLUSTER_OFFSET:g} m "
                      f"from the boss (LOW): {head:.1f} bombs reach it; {there:.0%} of them still find it after "
                      f"{delay_how} ({there_how}). Rows: " + "; ".join(rows)
                      + (f". Detonators: {'; '.join(p for p in set_off_by if '(a Detonator)' in p)}" if uses > 0 else "")
                      + ". Not counted: the bombs' own Impales (UNDERCOUNT)"),
            "play": f"Throw {CLUSTER_TRAP} under the boss: its bombs land around the Trap, and the closer the more hit"}
    return [models.added_input("ClusterTrapBombs", added, field="TotalDPS", factor=factor)], [note]


# Freezing Trap's Ice Fragments (R10 GEMR8; stub row 76). ActiveSkills freezing_trap_throw (1.0): "Throw a Trap that
# emits an icy burst followed by a series of smaller explosions when Triggered, with very high potential to Freeze
# targets. Extracting Impale from a target Triggers Ice Fragments." The gem (Gems.lua) grants FreezingTrapThrowPlayer,
# FreezingTrapPlayer (Primary Explosion 2.0 m with extract_up_to_X_additional_impale_stacks_on_hit 1; Small Explosions
# 1.0 m, freezing_trap_number_of_secondary_explosions 8 at level 20, 150 ms apart) and IceFragmentsFreezingTrapPlayer
# (one fragment, 1.8 m, 2.5 s fuse, fired 0.1-3 m in a 100 degree cone). KeywordPopups Fragment: "If multiple Fragments
# are fired at the same time, only one of them can damage a single enemy." Real PoB (POE2T31060, the skeleton, no Impale
# anywhere): TotalDPS 7.48 (the Primary Explosion), Full DPS 13.26 with Ice Fragments' own entry 5.78 at the Trap's rate:
# fragments with no Impale to Extract, an OVERCOUNT wherever Full DPS is read; the main-skill score counts none of them,
# an UNDERCOUNT once the build Impales. Model (MEDIUM-LOW): PoB's Ice Fragments entry for this group is cut
# (entry_cut) and the fragments added back as their own source at p x PoB's fragment DPS, p = the share of the Primary
# Explosion's boss hits that Extract an Impale, min(1, E x min(1, inflow / capacity)) over the build's Impale flow
# (maligaro_sources + r10_models10.impale_flow, the Trap's own Extractions added; E = 2, the Primary set's one additional
# Impale), one fragment hit a trigger (the Ice-Tipped Arrows convention: one of a burst damages the boss). Not counted
# (UNDERCOUNT): the Small Explosions' own Extractions and their hits (where they land isn't in the data: RESEARCH).
FREEZING_TRAP = "Freezing Trap"
ICE_FRAGMENTS = "Ice Fragments"
FREEZING_TRAP_EXTRACT = 2.0  # (the Primary Explosion: 1 + extract_up_to_X_additional_impale_stacks_on_hit 1)
FREEZING_TRAP_ENTRY = "model-gemr8-freezing-trap-fragments"


def freezing_trap_share(extract_each: float, inflow: float, capacity: float) -> float:
    """The share of the Trap's Extracting hits on the boss that find an Impale (each Triggers Ice Fragments)."""
    if inflow <= 0 or capacity <= 0:
        return 0.0
    return min(1.0, max(extract_each, 1.0) * min(1.0, inflow / capacity))


def freezing_trap_for(assumptions, main, group, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Freezing Trap as the main skill, its Ice Fragments held to the Impales it Extracts (see above)."""
    from builder.search import models, r10_models10
    if main is None or main.name != FREEZING_TRAP or not rules10.on() or FREEZING_TRAP_ENTRY in forbidden or not group:
        return [], []
    build = assumptions.build
    active = next((i for i, x in enumerate(group.get("skills") or [], start=1) if x.get("name") == ICE_FRAGMENTS), 0)
    rows = build.call("useRates", indices=[group["index"]], actives=[active])["rates"] if active else []
    fragment = number(rows[0].get("TotalDPS")) if rows else 0.0
    if fragment <= 0:
        return [], []
    row = build.call("stats", fields=["Speed", "HitChance"])
    hits = number(row.get("Speed")) * min(number(row.get("HitChance") or 100.0), 100.0) / 100
    others = maligaro_sources(build, getattr(assumptions, "crystal_breakers", None))
    inflow, capacity = r10_models10.impale_flow(None, others)
    capacity += hits * FREEZING_TRAP_EXTRACT
    p = freezing_trap_share(FREEZING_TRAP_EXTRACT, inflow, capacity)
    from builder.search import r10_patch101  # (MECHR67: 1.0.1's Scattered Fragments, its one thrown out to 9 m)
    wide, wide_how = r10_patch101.made_at_the_boss(build, group, rows[0], 1.0, (0.1, 3.0), 1.8)
    added = p * fragment * wide
    cut = {ICE_FRAGMENTS: fragment} if group.get("fullDPS") else {}
    note = {"label": f"{FREEZING_TRAP}: Ice Fragments from Extracted Impales*", "value": f"+{added:,.1f} DPS",
            "confidence": "MEDIUM-LOW", "entry": FREEZING_TRAP_ENTRY,
            "basis": (f"\"Extracting Impale from a target Triggers Ice Fragments\"; the Trap can't Impale itself. Impales "
                      f"on the boss {inflow:.2f}/s against every Attack's Extractions {capacity:.2f}/s (the Trap's "
                      f"Primary Explosion {hits:.2f} hits/s taking up to {FREEZING_TRAP_EXTRACT:g}): {p:.0%} of its "
                      f"blasts Extract one, each one fragment hit ({fragment:,.2f} DPS at the Trap's rate, PoB's): "
                      f"+{added:,.2f} DPS{wide_how}"
                      + (f"; PoB's flat Ice Fragments entry ({fragment:,.2f}) cut from Full DPS" if cut else "")
                      + ". Not counted: the Small Explosions' Extractions and hits (UNDERCOUNT; their placement: RESEARCH)"),
            "play": (f"Impale the boss with another skill before {FREEZING_TRAP} triggers: each Impale it Extracts fires "
                     "Ice Fragments (none without one)")}
    if cut:
        note["entry_cut"] = cut
    return ([models.added_input("FreezingTrapFragments", added)] if added > 0 else []), [note]


# Chain Reaction's Stealth sequence (R10 GEMR20; MECHR17's stub_damage_unread_10 row). 1.0 overlay game-27434897
# sup_dex.lua SupportChainReactionPlayer: "Supports Trap Skills, causing them to deal more damage for each Trap
# Triggered in sequence when you Ambush" (requires ThrowsTrap or TriggeredByTrap); constantStats
# support_chain_reaction_damage_+%_final -25 and support_chain_reaction_damage_+%_final_per_trap_in_stealth_trigger_
# sequence 10 (gem_stat_descriptions 935 / 936: "... 10% more Damage for each previous Trap Triggered when leaving
# Stealth"). KeywordPopups Trap (1.0): "Traps will not Trigger while you are in Stealth, but throwing a Trap does not
# break Stealth. Entering Stealth causes Traps to regain a cooldown use. If multiple Traps would Trigger at the same time
# (such as when you break Stealth), they Trigger in the order in which they were placed"; Stealth: "Skill Cooldowns do
# not recover while in Stealth".
# Readers: the 25% less is gem-10's ledger entry support-gem12-chain-reaction-less-damage (ledger/entries/gems-r10-
# gem12.yaml; real PoB POE2T31334: Fire Trap 16.40 -> 12.31 TotalDPS with the support, x0.750, and PoB alone moves
# nothing: its own number stays 16.40; POE2T31338, a Stealth entry every 18 s forced in the probe only: 13.56, x1.10 =
# three Traps a sequence from Fire Trap's 3 stored uses at 0.167 throws/s). The per-Trap stat had no reader (checked: git grep -i "stealth_trigger_sequence|
# chain.reaction" over gem-10 builder / engine / ledger and the tips mech-r1 items-17 pbexport-8 roles-1 parse-3 fixup-2
# rel-6 seedfix-1 main, 17 Dec; vendor PoB src, every .lua: no match): an UNDERCOUNT, modelled here, the 25% less left
# to the ledger (not counted twice).
# Model (no flat rate: the build's own Stealth entries and trap throws), on the main skill when the support is in its
# group: the play the support asks for is to throw the trap's stored uses while in Stealth, then break it, so they go
# off in one sequence. Stealth entries a second E = the build's granters (stealth_entry_rate: Shroud, Duplicity,
# Bloodstalker, Shadowstep, Curtain Call, Into the Shadows, at their own rates; none -> no sequence: x1, a note). Traps
# in a sequence N = min(the Trap Limit (PoB's ActiveTrapLimit, else 5), the main's stored uses (cooldowns don't recover
# in Stealth), its throws per Stealth cycle U / E, at least 1); the share of throws in a sequence S = min(1, N E / U);
# trap k (0-based) of a sequence deals 10% x k more: x(1 + S x 0.10 x (N - 1) / 2) on average, read as a second final
# multiplier beside the ledger's x0.75 (the cautious reading; summed with the 25% into one final stat it is
# (0.75 + bonus) / 0.75, a row; UNVERIFIED which). Not counted (labelled): the use regained on entering Stealth and the
# cooldown paused while in it (they pull opposite ways on the throw rate); other supported Trap skills in the same
# sequence (only the main's traps count: an UNDERCOUNT).
CHAIN_REACTION = "Chain Reaction"
CHAIN_REACTION_LESS = -25.0  # support_chain_reaction_damage_+%_final (applied by the ledger entry, not here)
CHAIN_REACTION_PER_TRAP = 10.0  # support_chain_reaction_damage_+%_final_per_trap_in_stealth_trigger_sequence
CHAIN_REACTION_ENTRY = "model-gemr20-chain-reaction"
TRAP_LIMIT = 5.0  # (1.0.0's KeywordPopups Trap: "Your Trap Limit is 5"; PoB characterConstants base_number_of_traps_allowed;
# REL10: the models ask live_stats.trap_limit(), the newest export's text: 7 from patch 1.0.1)
TRAP_TYPES = frozenset({"ThrowsTrap", "TriggeredByTrap", "Trapped"})  # (Trapped: the type name PoB gives 1.0 Fire Trap, POE2T31335)


def chain_reaction_factor(uses: float, entries: float, limit: float, stored: float,
                          per: float = CHAIN_REACTION_PER_TRAP, less: float = CHAIN_REACTION_LESS,
                          summed: bool = False) -> tuple[float, float, float]:
    """(factor on the main's damage beside the ledger's 25% less, traps a sequence N, share of throws in a sequence S):
    see the block above. `summed`: the row where both stats add into one final multiplier."""
    if uses <= 0 or entries <= 0:
        return 1.0, 0.0, 0.0
    n = max(1.0, min(max(limit, 1.0), max(stored, 1.0), uses / entries))
    share = min(1.0, n * entries / uses)
    bonus = share * per / 100 * (n - 1) / 2
    if summed:
        base = 1 + less / 100
        return (base + bonus) / base, n, share
    return 1 + bonus, n, share


# (GEMR21, MECHR18's unread support_planned_trap_cannot_be_triggered_by_enemies; an OVERCOUNT) Calculated Traps
# (SupportCalculatedTrapsPlayer, the 1.0 overlay sup_int.lua): "Supports Trap Skills, preventing them from being
# Triggered when enemies approach them, but instead allow them to be Detonated by Detonators, dealing more Damage";
# support_trap_damage_+%_final 15 (PoB maps it), support_planned_trap_cannot_be_triggered_by_enemies and
# hazard_can_be_detonated_by_detonator_skills (PoB maps neither; nothing read them: checked, every lane tip's builder /
# engine / ledger for calculated traps / planned_trap / hazard_can_be_detonated). PoB sets the trap off at its throw rate
# u. In the game it lies until a Detonator goes off (KeywordPopups Detonator; Trap: "Your Trap Limit is 5", no duration:
# a trap waits). So traps set off a second = min(u, d x L): d the build's Detonator uses a second (PoB's Detonator type
# on every other enabled gem, at its own rate: infiltrator._detonators), L the Trap Limit (PoB's ActiveTrapLimit). DPS
# x min(1, d L / u). No Detonator: 0 (no flat rate; the play line names one). Taken (MEDIUM): each detonation reaches the
# lying traps (thrown at the boss, the Detonator used on him); its later timing doesn't change the steady rate. Not read:
# Leave No Trace's extra Detonators (its own model, infiltrator.py).
CALCULATED_TRAPS = "Calculated Traps"
CALCULATED_TRAPS_ENTRY = "model-gemr21-calculated-traps"


def calculated_traps_factor(uses: float, detonations: float, limit: float) -> float:
    """The share of the main's traps that go off: min(1, detonations x limit / uses) (see above)."""
    if uses <= 0:
        return 1.0
    return min(1.0, max(detonations, 0.0) * max(limit, 1.0) / uses)


def no_use_left_for(assumptions, main) -> list[dict]:
    """(REL11, patch 1.0.1: Multitrap's "-1 to cooldown count, which can cause supported skills to be unusable if they have no
    cooldowns available") The note for a main skill the engine reads at 0 because no Cooldown use is left
    (engine/bridge.lua's REL11 block: its own uses + the build's come to less than one)."""
    if main is None or not rules10.on():
        return []
    try:
        lost = number(assumptions.build.call("stats", fields=["LedgerNoUsesLeft"]).get("LedgerNoUsesLeft"))
    except Exception:  # (a stand-in build without the read)
        return []
    if lost <= 0:
        return []
    return [{"label": f"{main.name}: no Cooldown use left, it can't be used*", "value": "x0", "confidence": "MEDIUM",
             "basis": (f"the build takes {lost:g} Cooldown use{'s' if lost != 1 else ''} off {main.name} (Multitrap, from patch "
                       "1.0.1: \"-1 to cooldown count, which can cause supported skills to be unusable if they have no "
                       "cooldowns available\") and that leaves none: 0 damage"),
             "play": (f"Take that support off {main.name}, or add a Cooldown use (a Trap base with \"+1 Cooldown Use\", the "
                      "passive \"Skills which Throw Traps have +1 Cooldown Use\").")}]


def calculated_traps_for(assumptions, main, group, stats: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Calculated Traps on a Trap main skill: its traps go off only when a Detonator goes off (above)."""
    from builder.preview import infiltrator
    from builder.search import models
    from builder.search.context import skill_types_of
    if main is None or not rules10.on() or CALCULATED_TRAPS_ENTRY in forbidden or not group:
        return [], []
    if not any(g.get("name") == CALCULATED_TRAPS and g.get("enabled", True) for g in group.get("gems") or []):
        return [], []
    build = assumptions.build
    types = set(skill_types_of(build.ctx, main.name))
    if types and not TRAP_TYPES & types and "Trap" not in main.name:
        return [], []
    uses = number(models.at_main_share(stats).get("Speed"))
    if uses <= 0:
        return [], []
    detonations, _, parts = infiltrator._detonators(build, main)
    try:
        limit = number(build.call("stats", fields=["ActiveTrapLimit"]).get("ActiveTrapLimit")) or live_stats.trap_limit()
    except Exception:  # (a stand-in build without the read)
        limit = live_stats.trap_limit()
    factor = calculated_traps_factor(uses, detonations, limit)
    mods = [models.with_hit_cut(models.raw_mod("DPS", "MORE", 100 * (factor - 1), main.name), factor)] if factor < 1 else []
    detonators = [x for x in parts if x.endswith("(a Detonator)")]
    return mods, [{
        "label": f"{CALCULATED_TRAPS}: {main.name}'s traps go off only when a Detonator goes off*",
        "value": f"x{factor:.3f}", "confidence": "MEDIUM", "entry": CALCULATED_TRAPS_ENTRY,
        "basis": (f"{main.name} {uses:.3f} throws/s; the build's Detonators {detonations:.3f} uses/s "
                  f"({'; '.join(detonators) or 'none'}), each setting off up to the Trap Limit {limit:g} lying traps: "
                  f"min(1, {detonations:.3f} x {limit:g} / {uses:.3f}) = x{factor:.3f}. Enemies approaching never set "
                  "them off (support_planned_trap_cannot_be_triggered_by_enemies; PoB sets them off at the throw rate)"),
        "play": (f"Calculated Traps' traps wait for a Detonator: use one (Detonate, Fire Trap, Explosive Grenade ...) "
                 f"on the boss after throwing. Without a Detonator x0; with one every {limit:g} throws or faster x1"
                 + ("" if factor >= 1 else f"; now x{factor:.3f}") + ".")}]


# (GEMR21, MECHR18's unread support_swift_affliction_damaging_ailment_effect_+%_final; an UNDERCOUNT) Swift Affliction I
# and II (the 1.0 overlay sup_dex.lua): "30% more Magnitude of Damaging Ailments inflicted with Supported Skills"
# (gem_stat_descriptions; 1.0.0 notes line 1359: "Now grant 30% more Damaging Ailment magnitude in addition to their
# other effects"). PoB maps it nowhere (checked: vendor and overlay SkillStatMap.lua and the gem's statMap; every lane
# tip's builder / engine / ledger). It is PoB's AilmentMagnitude (CalcOffence 5353: an ailment = the hit's damage x
# its percent base x calcLib.mod(skillModList, dotCfg, "AilmentMagnitude")), given here as a MORE on the main skill.
# Not double: the gem's other stat, "30% more non-Ailment Damage over Time" (support_rapid_decay_damage_over_time_+%_final,
# PoB's Damage MORE on ModFlag.Dot), never enters an ailment in PoB (the ailment reads AilmentMagnitude, not Damage):
# real PoB POE2T31346, Fire Trap + Swift Affliction I: IgniteDPS x0.80 (its 20% less duration alone, no x1.30).
SWIFT_MAGNITUDE_STAT = "support_swift_affliction_damaging_ailment_effect_+%_final"
SWIFT_MAGNITUDE_ENTRY = "model-gemr21-swift-affliction-magnitude"


def swift_affliction_magnitude_for(assumptions, main, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Swift Affliction I / II's more ailment Magnitude on the main skill (see above)."""
    from builder.search import conditions, models
    if main is None or not rules10.on() or SWIFT_MAGNITUDE_ENTRY in forbidden:
        return [], []
    raw = assumptions.build.call("activeSkills", levelStats=[main.name], supportStats=[SWIFT_MAGNITUDE_STAT])
    row = conditions.main_entry(assumptions.build, main.name, raw["skills"])
    value = number((row.get("supportStats") or {}).get(SWIFT_MAGNITUDE_STAT))
    if not value:
        return [], []
    return [models.raw_mod("AilmentMagnitude", "MORE", value, main.name, tag=SWIFT_MAGNITUDE_ENTRY)], [{
        "label": f"Swift Affliction: {value:g}% more Magnitude of Damaging Ailments on {main.name} (1.0)*",
        "value": f"x{1 + value / 100:.2f} on its Ignite / Bleed / Poison", "confidence": "MEDIUM",
        "entry": SWIFT_MAGNITUDE_ENTRY,
        "basis": (f"{SWIFT_MAGNITUDE_STAT} {value:g} (1.0.0 notes line 1359), which PoB maps nowhere; counted as PoB's "
                  "AilmentMagnitude MORE. Its 'more non-Ailment Damage over Time' stays PoB's and never reaches an "
                  "ailment (POE2T31346)"),
        "play": None}]


# (FIX5, U501) The note beside bridge.acuteAfflictionRow: what Acute Affliction would be worth to a main skill that states no duration.
ACUTE_NO_DURATION = os.environ.get("POE2_ACUTE_NO_DURATION", "1") != "0"
ACUTE_STAT = "support_swift_affliction_non_ailment_damage_over_time_+%_final_if_duration_below_1_second"
ACUTE_ENTRY = "model-fix5-acute-affliction-no-duration"


def acute_affliction_for(assumptions, main, stats: dict) -> list[dict]:
    """(U501) [the note] where the main skill has Acute Affliction and damage over time of its own, but no Duration."""
    from builder.search import conditions
    if main is None or not ACUTE_NO_DURATION or not rules10.on() or number(stats.get("TotalDot")) <= 0 or number(stats.get("Duration")) > 0:
        return []
    raw = assumptions.build.call("activeSkills", levelStats=[main.name], supportStats=[ACUTE_STAT])
    row = conditions.main_entry(assumptions.build, main.name, raw["skills"])
    more = number((row.get("supportStats") or {}).get(ACUTE_STAT))
    if not more:
        return []
    return [{"label": f"Acute Affliction: {main.name} has no duration of one second or less*", "value": "x1 (not counted)",
             "confidence": "LOW", "entry": ACUTE_ENTRY,
             "basis": (f'"Causing effects with a duration of one second or less to deal more non-Ailment damage over time": {main.name} states '
                       f"no duration, and Path of Building took that as 0 seconds. If the game does too (UNVERIFIED): x{1 + more / 100:.2f}, "
                       f"{number(stats.get('TotalDot')) * (1 + more / 100):,.0f} instead of {number(stats.get('TotalDot')):,.0f} a second"),
             "play": None}]


# (GEMR25, MECHR18's unread support_deceleration_projectile_damage_+%_final; an UNDERCOUNT) Heavy Projectiles I / II
# (the 1.0 overlay sup_dex.lua 4374 / 4410: 10 / 15, beside their -25 / -30% less Projectile Speed): "Projectiles from
# Supported Skills deal {0}% more Damage" (gem_stat_descriptions 1005; 1.0.0 notes lines 1317-1318: Projectile
# Deceleration renamed, "now additionally grants ..."). PoB maps only the speed stat (checked: vendor and the newest
# overlay SkillStatMap.lua and the gems' statMap; every lane tip's builder / engine / ledger: only renames_1_0.yaml).
# Counted as PoB's own reading of the same wording elsewhere (active_skill_projectile_damage_+%_final: Damage MORE on
# ModFlag.Projectile), so only the supported skill's projectile hits (and the ailments PoB builds from them) take it.
# (GEMR26: was the main skill only, an UNDERCOUNT) a supported SIDE group takes it too, on that group's own copy
# (the mod's group tag: bridge installGroupAssumptions), so its hits in Full DPS and its readers see it.
HEAVY_PROJECTILES_STAT = "support_deceleration_projectile_damage_+%_final"
HEAVY_PROJECTILES_ENTRY = "model-gemr25-heavy-projectiles-damage"


def heavy_projectiles_for(assumptions, main, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Heavy Projectiles I / II's more Projectile Damage on the main skill and (GEMR26) on each supported
    side group's own copy (see above)."""
    from builder.search import conditions, models
    if main is None or not rules10.on() or HEAVY_PROJECTILES_ENTRY in forbidden:
        return [], []
    raw = assumptions.build.call("activeSkills", levelStats=[main.name], supportStats=[HEAVY_PROJECTILES_STAT])
    rows = raw.get("skills") or []
    row = conditions.main_entry(assumptions.build, main.name, rows)
    value = number((row.get("supportStats") or {}).get(HEAVY_PROJECTILES_STAT))
    mods, notes = [], []
    if value:
        mods.append(models.raw_mod("Damage", "MORE", value, main.name, tag=HEAVY_PROJECTILES_ENTRY,
                                   mod_flags=["Projectile"]))
        notes.append({
            "label": f"Heavy Projectiles: {value:g}% more Projectile Damage on {main.name} (1.0)*",
            "value": f"x{1 + value / 100:.2f} on its Projectile hits", "confidence": "MEDIUM",
            "entry": HEAVY_PROJECTILES_ENTRY,
            "basis": (f"{HEAVY_PROJECTILES_STAT} {value:g} (1.0.0 notes lines 1317-1318), which PoB maps nowhere; counted "
                      "as PoB's Damage MORE on Projectiles (its active_skill_projectile_damage_+%_final reading). Its less "
                      "Projectile Speed stays PoB's"),
            "play": None})
    sides = []
    for other in rows:
        if other is row or other.get("disabled"):
            continue
        more = number((other.get("supportStats") or {}).get(HEAVY_PROJECTILES_STAT))
        group = other.get("group")
        if not more or (group is None and other.get("name") == main.name):  # (untagged, it would raise the main too)
            continue
        mod = models.raw_mod("Damage", "MORE", more, str(other.get("name") or ""), tag=HEAVY_PROJECTILES_ENTRY,
                             mod_flags=["Projectile"])
        if group is not None:
            mod["group"] = group
        mods.append(mod)
        sides.append(f"{other.get('name')} {more:g}%")
    if sides:
        notes.append({
            "label": f"Heavy Projectiles on side skills: more Projectile Damage ({', '.join(sides)}) (1.0)*",
            "value": "on their own Projectile hits", "confidence": "MEDIUM", "entry": HEAVY_PROJECTILES_ENTRY,
            "basis": (f"{HEAVY_PROJECTILES_STAT} on each supported side group's own copy (1.0.0 notes lines 1317-1318; "
                      "PoB maps it nowhere), as PoB's Damage MORE on Projectiles: their Full DPS part and the readers of "
                      "their hits (Impales, ailments) see it"),
            "play": None})
    return mods, notes


# (GEMR26, MECHR18's flicker_strike_repeat_attack_speed_+%_final, screened: an OVERCOUNT up to x3.85) Flicker Strike
# (FlickerStrikePlayer, the 1.0 overlay act_int.lua 8641): "Teleports and Strikes {0} additional times per Power Charge,
# with {1}% more Attack Speed" (skill_stat_descriptions 238: flicker_strike_additional_flickers_from_power_charges 2,
# flicker_strike_repeat_attack_speed_+%_final 185); attack speed 50% of base. The 1.0.0 notes (line 1725): "Fixed a bug
# where Flicker Strike described its additional strikes as having 285% more attack speed, when they actually had 185%
# more attack speed" (poe2db Flicker_Strike 17 Dec: the same line, and "185% more Attack Speed" on the card). PoB's export
# spec hand-codes Speed MORE 285 on EVERY strike (Export/Skills/act_int.txt 656, the 0.5 description's number; it maps
# neither stat), and scores one strike a use: its extra strikes are only AverageBurstHits, out of its DPS (POE2T31399:
# TotalDPS the same at 0 / 1 / 3 Power Charges, burst hits 1 / 3 / 7). So PoB rates x3.85 the first strike's speed and
# never the repeats. Here a use is the first strike at the skill's own speed (S0 = PoB's Speed / 3.85) and 2c repeats at
# 2.85 x S0, c the Power Charges a use finds: real uses a second = S0 / (1 + 2c / 2.85) (a Speed MORE on the skill) and
# 1 + 2c strikes a use (a DPS MORE with its hits a use). c = the share of its uses the charge model's Power Charges reach
# (conditions.charges_reaching over what Flicker asks; one a use there, so c <= 1: if a use consumes ALL held charges,
# as PoB's RemovablePowerCharge multiplier reads it, c is higher: UNVERIFIED, the game text says only "Consumes Power
# Charges"; the low side kept where the charge model has no consume-all entry; GEMR28: with mech-r1's
# CONSUMES_ALL entry, c = the charges a use from build.consume_all, RESEARCH125 A1 MEDIUM-HIGH). No Power Charge source: c = 0, Speed x0.26, one strike a use. Not read: Heightened
# Charges' doubled effect on the extra flickers (an UNDERCOUNT where a build has it); the repeats' 35% reduced target
# distance (1.0.0 line 1019) moves no single-boss strike. A side Flicker group: not corrected (PoB's x3.85, named).
FLICKER = "Flicker Strike"
FLICKER_POB_MORE = 285.0  # (PoB's hand-coded Speed MORE, every strike)
FLICKER_REPEAT_MORE = 185.0  # (flicker_strike_repeat_attack_speed_+%_final, 1.0)
FLICKER_PER_CHARGE = 2.0  # (flicker_strike_additional_flickers_from_power_charges)
FLICKER_ENTRY = "model-gemr26-flicker-repeats"


def flicker_factors(c: float) -> tuple[float, float]:
    """(GEMR26) (the use-rate factor on PoB's Speed, strikes a use) at `c` Power Charges a use."""
    c = max(0.0, c)
    rate = 1.0 / ((1 + FLICKER_POB_MORE / 100) * (1 + FLICKER_PER_CHARGE * c / (1 + FLICKER_REPEAT_MORE / 100)))
    return rate, 1 + FLICKER_PER_CHARGE * c


def flicker_for(assumptions, main, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Flicker Strike's real use rate and strikes a use (see above)."""
    from builder.search import conditions, models
    if main is None or main.name != FLICKER or not rules10.on() or FLICKER_ENTRY in forbidden:
        return [], []
    build = assumptions.build
    # (GEMR28 row 2; RESEARCH125 A1, MEDIUM-HIGH: a use consumes ALL Power Charges held; mech-r1 b44522457 lists Flicker
    # in conditions.CONSUMES_ALL["Power"], so build.consume_all["Power"][FLICKER] = (charges spent a second, uses a
    # second, how) after the merge): c = the charges a use = spent / uses (at most the held maximum, consume_all_split's
    # cap). Without that entry (before the merge, or a build whose charge model lists none): one a use, as before.
    all_in = ((getattr(build, "consume_all", None) or {}).get("Power") or {}).get(FLICKER)
    if all_in and number(all_in[1]) > 0:
        c, reach_how = max(number(all_in[0]), 0.0) / number(all_in[1]), str(all_in[2])
    else:
        asks = number(((getattr(build, "charge_wanted", None) or {}).get("Power") or {}).get(FLICKER))
        reach, reach_how = conditions.charges_reaching(build, "Power", FLICKER)
        c = min(1.0, reach / asks) if asks > 0 else 0.0
    rate, strikes = flicker_factors(c)
    mods = [models.raw_mod("Speed", "MORE", 100 * (rate - 1), FLICKER, tag=FLICKER_ENTRY, mod_flags=["Attack"]),
            models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (strikes - 1), FLICKER, tag=FLICKER_ENTRY),
                                     strikes)]
    return mods, [{
        "label": f"Flicker Strike: its repeats at 185% more Attack Speed, not every strike at 285% (1.0)*",
        "value": f"x{rate:.2f} uses, {strikes:.2f} strikes a use", "confidence": "MEDIUM", "entry": FLICKER_ENTRY,
        "basis": (f"PoB gives every strike 285% more Attack Speed and scores one strike a use; 1.0 (notes line 1725): only "
                  f"the {FLICKER_PER_CHARGE:g} strikes per Power Charge consumed have 185% more. {c:.2f} Power Charges a "
                  f"use ({reach_how}): a use is the first strike at its own speed + {FLICKER_PER_CHARGE * c:.2f} repeats, "
                  f"x{rate:.3f} PoB's use rate, {strikes:.2f} strikes a use. "
                  + ("A use consumes every held charge (RESEARCH125 A1, MEDIUM-HIGH: the charge model's consume-all "
                     "split)" if all_in else "Read at one charge a use (no consume-all entry for it in the charge "
                     "model; RESEARCH125 A1 leans all held: an UNDERCOUNT here)")),
        "play": ("Feed Flicker Strike Power Charges: each one it consumes adds two fast strikes. Without them it is one "
                 "slow strike a use")}]


# (GEMR27; GEMR26's gap, an UNDERCOUNT of the mirages and an OVERCOUNT of PoB's own "Sand Dash" entry) Siege of Sands
# (SiegeOfSandsPlayer: Elysium's granted skill) and Siege of Time (SiegeOfTimePlayer), new in 1.0 (the overlay's
# other.lua; game 27464856): "Channel to gather ancient sand within your Sword before dashing through an enemy ... After
# arriving, for each stage reached, a Sand Mirage appears and uses the Sand Dash skill to slash through your target".
# sandstorm_waltz_max_stages 5-9 by level (9 at gem level 20, +0.1 a quality point); "Gains a Stage every 1 second",
# "Gain Stages 100% faster per Stage / Modifiers to Attack Speed also apply to Stage gain frequency"
# (sandstorm_waltz_stage_gain_delay_ms 1000, sandstorm_waltz_attack_speed_+%_final_per_stage 100); cooldown 5 s (Sands) /
# 10 s (Time), 1 stored use; channel_start / end_duration_as_%_of_use_time 81 / 161 (Sands), 85 / 170 (Time). The Sand
# Dash (CloneSiegeOfSandsDashPlayer / CloneSiegeOfTimeDashPlayer, "used by the Sand Mirages, you cannot use it yourself",
# skill_disabled_unless_cloned) is its own Attack: 390% of base at gem level 20 against the dash's 714%. Second source:
# poe2db Siege_of_Sands / Siege_of_Time (17 Dec): the same lines, "Maximum (5-9) Stages", Sand Dash "Attack Damage:
# (125-390)% of base"; no text says the mirages deal less (or more) than your own Sand Dash would.
# Real PoB (POE2T32055, Elysium's Siege of Sands, no model): one dash each 5.02 s (its cooldown caps PoB's Speed, 0.199)
# and NO mirage; but PoB builds the Sand Dash as a second skill of the group (Data.lua additionalGrantedEffectId1) and,
# the group being in Full DPS, counts it as if YOU used it at your attack speed (Full DPS 88.7 against the dash's 29.9).
# No earlier reader (checked: git grep -i "siege of (sands|time)|sand mirage|sand dash|sandstorm_waltz|time.infused|
# SiegeOf" over builder / engine of gem-10, mech-r1, items-17, fixup-2, parse-3, roles-1, pbexport-8, seedfix-1, main,
# 17 Dec: only Elysium's text and mech-r1's Wind Blade consumers (mechr1.WIND_BLADE_CONSUMERS: the 250% Wind Blade pop,
# not the mirages); vendor PoB's src has no sandstorm / skill_disabled_unless_cloned reader).
# Model (the main skill only):
# - Each use: the dash + one Sand Dash a Stage reached, each the PoB Sand Dash's own hit (its useRates TotalDPS / Speed,
#   the group's supports and the build's lines as PoB applies them to it) over the dash's (PoB's AverageDamage): r.
#   A DPS MORE of n r. MEDIUM: the mirage is read as using your Sand Dash as PoB builds it (your weapon, its local
#   lines included) for its damage. (GEMR32, the manager's A67-430 decision, 17 Dec 15:11) Whether a Sand Mirage's
#   hit counts as YOURS for on-hit effects leans yes on RESEARCH125 A4 (MEDIUM-LOW: Sand Dash is a player effect with
#   no Minion / Totem type, skill_disabled_unless_cloned like Mirage Archer; KW Echo's 'dealt by you' is not restated
#   for clone-performed skills; a video check queued), so the HEADLINE is the LOW side: the mirages' hits trigger no
#   on-hit effect and feed no hit reader (the DPS MORE carries hit_cut 1: the dash's hits a second as PoB has them,
#   one a use). The row (SIEGE_MIRAGE_ON_HIT): 1 + n hits a use go to the hit readers (HIT_CUT_PER_USE), e.g.
#   POE2T32059, Elysium's 'Breaks (100-150) Armour on Hit' then keeps the boss's Armour Broken, the dash's hit
#   150 -> 502 (x3.3).
# - The time a use: the channel to n Stages takes sum_{k=1..n} 1 / k s (Stage k comes k times as fast; the build's
#   Attack Speed also speeds it: NOT read, the cautious side) plus the start / end parts of an attack time (the Sand
#   Dash's own PoB rate, the same weapon and lines, is the attack time). READING (MEDIUM-LOW; GEMR28 swapped it per
#   RESEARCH125 A5): 1.0.0 line 858 "Most skills with cooldowns are now put on cooldown when their effect begins, rather
#   than immediately when you begin to use the skill", and Siege's effect (the dash) begins at the release, so a use
#   comes every cooldown + its time (the headline); the row, the cooldown from the use's start, every max(cooldown, its
#   time) (the higher side). n: the count dealing the most a second.
# - PoB's own Sand Dash entry in Full DPS: taken out (you can't use it; its hits are the mirages' above).
# - Siege of Time: "Deals 100% more Damage if Time-Infused Sand was Consumed" on the dash and the mirages
#   (damage_+%_final_if_this_skill_consumed_time_infused_sand 100 on both sets), consuming 30 Sand. The ONLY Sand source
#   (checked: every stat id holding time_infused / time_sand in the 1.0 Stats table and every Mods / GrantedEffectStatSets
#   / PassiveSkills row using them, game 27464856, scratch/gemr27/stats_q.py; poe2db Time-Infused_Sand lists no source)
#   is the unique mod UniqueGainXTimeSandPerActivatedWindBlade1, "Gain 1 Time-Infused Sand per Wind Blade you cause to
#   activate, up to a maximum of 30" (which unique carries it: UNVERIFIED, no builder item has it yet). So the x2 needs
#   that line in the build AND the build's own Wind Blade activations (mech-r1's build.wind_blades_activated, the main's
#   blades; absent: 0): the share of uses that find 30 Sand = min(1, activations a cycle x gain / 30). No source: x1.
#   Not counted: Halt the Flow's 4 s time freeze (no damage), Wind Blades the mirages inflict.
# The search never offers Siege of Time as a gem (context.gone_gems: the overlay's stub, "dead in files"): the model is
# ready for it if its source turns up.
SIEGES = frozenset({"Siege of Sands", "Siege of Time"})
SIEGE_DASH = "Sand Dash"
SIEGE_ENTRY = "model-gemr27-siege-mirages"
SIEGE_STAGES_STAT = "sandstorm_waltz_max_stages"
SIEGE_START_STAT, SIEGE_END_STAT = "channel_start_duration_as_%_of_use_time", "channel_end_duration_as_%_of_use_time"
SIEGE_DEFAULTS = {"Siege of Sands": (9.0, 81.0, 161.0, 5.0), "Siege of Time": (9.0, 85.0, 170.0, 10.0)}  # (level 20)
SIEGE_SETS = {"Siege of Sands": "SiegeOfSandsPlayer", "Siege of Time": "SiegeOfTimePlayer"}  # (stat sets)
SIEGE_TIME_MORE = 100.0  # (damage_+%_final_if_this_skill_consumed_time_infused_sand)
SIEGE_SAND_COST = 30.0  # (consume_x_time_infused_sand_to_trigger_sand_siege_time_freeze_on_use)
SIEGE_COOLDOWN_FROM_START = False  # (the headline READING above, GEMR28 / RESEARCH125 A5; True: from the use's start)
SIEGE_MIRAGE_ON_HIT = False  # (GEMR32, A67-430: the headline, mirage hits trigger no on-hit effect; True: the row)
SIEGE_SAND_LINE = re.compile(r"^Gain (\d+) Time-Infused Sand per Wind Blade you cause to activate", re.I)


def siege_use_time(stages: int, attack_time: float, start: float, end: float) -> float:
    """Seconds one Siege use takes: the channel to `stages` (Stage k after 1 / k s more) and the start / end parts."""
    return sum(1.0 / k for k in range(1, max(0, stages) + 1)) + (start + end) * max(attack_time, 0.0)


def siege_top(name: str, top: int, attack_time: float, start: float) -> tuple[int, float]:
    """(MISSING3, an OVERCOUNT of at most a Stage on slow swords) (the most Stages a channel reaches, its limit in seconds, 0:
    none): 1.0.1 ends the channel after base_maximum_channel_time_ms 3500 (no such stat on 1.0.0: no limit). READING (LOW,
    the lower one): the channel's start part counts in it."""
    from builder.search import live_stats

    limit = live_stats.value(SIEGE_SETS[name], "base_maximum_channel_time_ms", 0.0) / 1000 if name in SIEGE_SETS else 0.0
    if limit <= 0:
        return top, 0.0
    return max((n for n in range(max(0, top) + 1) if siege_use_time(n, attack_time, start, 0.0) <= limit + 1e-9),
               default=0), limit


def siege_plan(top: int, ratio: float, cooldown: float, attack_time: float, start: float, end: float,
               from_start: bool = True, held: int | None = None) -> tuple[int, float, float]:
    """(Stages, hits' worth a use in dash hits (1 + n r), seconds a cycle) at `held` Stages, else the best count."""
    def cycle(n: int) -> float:
        use = siege_use_time(n, attack_time, start, end)
        return max(cooldown, use) if from_start else cooldown + use

    def value(n: int) -> float:
        return (1 + n * ratio) / cycle(n)
    n = held if held is not None else max(range(0, max(0, top) + 1), key=lambda s: (value(s), s))
    return n, 1 + n * ratio, cycle(n)


def siege_sand_share(gain: float, activations: float, cycle: float) -> float:
    """The share of Siege of Time's uses that find 30 Time-Infused Sand (see above)."""
    if gain <= 0 or activations <= 0 or cycle <= 0:
        return 0.0
    return min(1.0, gain * activations * cycle / SIEGE_SAND_COST)


def siege_for(assumptions, main, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Siege of Sands / Time's Sand Mirages, its use time and Siege of Time's Sand (see above). A note
    carries "entry_cut" ({"Sand Dash": PoB's own entry}) for the caller to take out of Full DPS."""
    from builder.search import models
    if (main is None or main.name not in SIEGES or not rules10.on() or SIEGE_ENTRY in forbidden
            or getattr(main, "triggered", False) or main.group is None):
        return [], []
    build = assumptions.build
    rows = build.call("activeSkills", levelStats=[main.name])["skills"]
    own = next((r for r in rows if r.get("name") == main.name and r.get("group") == main.group), None)
    group = next((g for g in build.groups() if g.get("index") == main.group), None) or {}
    dash_at = next((i for i, r in enumerate(group.get("skills") or []) if str(r.get("id") or "").startswith("CloneSiege")
                    or r.get("name") == SIEGE_DASH), None)
    if own is None or dash_at is None:
        return [], []
    level = own.get("levelStats") or {}
    d_top, d_start, d_end, d_cd = SIEGE_DEFAULTS[main.name]
    top = int(number(level.get(SIEGE_STAGES_STAT)) or d_top)
    start = (number(level.get(SIEGE_START_STAT)) or d_start) / 100
    end = (number(level.get(SIEGE_END_STAT)) or d_end) / 100
    stats = build.call("stats", fields=["AverageDamage", "Speed", "SkillDPS"])
    pob_rate, per_use = number(stats.get("Speed")), number(stats.get("AverageDamage"))
    if pob_rate <= 0 or per_use <= 0:
        return [], []
    dash = (build.call("useRates", indices=[main.group], actives=[dash_at + 1])["rates"] or [{}])[0]
    dash_speed, dash_dps = number(dash.get("speed")), number(dash.get("totalDPS"))
    ratio = dash_dps / dash_speed / per_use if dash_speed > 0 else 0.0
    cooldown = number(own.get("computedCooldown")) or 1 / pob_rate
    attack_time = 1 / dash_speed if dash_speed > 0 else 0.0
    head = SIEGE_COOLDOWN_FROM_START
    top, limit = siege_top(main.name, top, attack_time, start)
    stages, hits, cycle = siege_plan(top, ratio, cooldown, attack_time, start, end, head)
    time_part = 1 / (cycle * pob_rate)
    sand, sand_how = 0.0, ""
    if main.name == "Siege of Time":
        lines = [x.get("text", "") for x in (build.call("sourceLines") or {}).get("lines") or []]
        gain = sum(float(m.group(1)) for m in (SIEGE_SAND_LINE.match((t or "").strip()) for t in lines) if m)
        acts = number(getattr(build, "wind_blades_activated", 0.0))
        sand = siege_sand_share(gain, acts, cycle)
        sand_how = (f"; Siege of Time's 100% more on {sand:.0%} of its uses: " + (
            "no 'Gain N Time-Infused Sand per Wind Blade you cause to activate' line in the build (the only Sand "
            "source): x1" if gain <= 0 else
            f"{gain:g} Sand per Wind Blade activated, {acts:.2f} activated a second (the main's blades), "
            f"{gain * acts * cycle:.1f} a {cycle:.1f} s cycle against 30"))
    gain_total = hits * (1 + sand * SIEGE_TIME_MORE / 100) * time_part
    mods = []
    if abs(hits * (1 + sand * SIEGE_TIME_MORE / 100) - 1) > 1e-9:
        more = models.raw_mod("DPS", "MORE", 100 * (hits * (1 + sand * SIEGE_TIME_MORE / 100) - 1), main.name,
                              tag=SIEGE_ENTRY)
        if SIEGE_MIRAGE_ON_HIT:  # (the row: the mirages' hits go to the hit readers as yours)
            mods.append(models.with_hits_per_use(more, 1 + stages))
        else:  # (GEMR32, A67-430, the headline: damage a hit only; hits a second and a use as PoB has them)
            more["hit_cut"] = 1.0
            mods.append(more)
    if abs(time_part - 1) > 1e-9:
        mods.append(models.with_hit_cut(models.raw_mod("DPS", "MORE", 100 * (time_part - 1), main.name,
                                                       tag=SIEGE_ENTRY), time_part))
    entries = [e for e in stats.get("SkillDPS") or [] if e.get("name") == SIEGE_DASH]
    cut = sum(number(e.get("dps")) * entry_count(e.get("count")) for e in entries)  # (TRAIN186: FIXUP7, a 0 count adds 0)
    o_n, o_hits, o_cycle = siege_plan(top, ratio, cooldown, attack_time, start, end, not head)
    reading = "from the use's start" if head else "after the release"
    other = "after the release" if head else "from the use's start"
    note = {
        "label": f"{main.name}: {stages} Sand Mirage{'s' if stages != 1 else ''} a use (1.0)*",
        "value": f"x{gain_total:.2f}", "confidence": "MEDIUM-LOW", "entry": SIEGE_ENTRY,
        "basis": (f"PoB scores one dash each {1 / pob_rate:.2f} s and no Sand Mirage. The game: a Sand Mirage a Stage "
                  f"reached (up to {top}"
                  + (f", all a {limit:g} s channel has time for" if limit else "") + f") slashes with Sand Dash, PoB's own Sand Dash hit {ratio:.3f} of the dash's; "
                  f"{stages} Stage{'s' if stages != 1 else ''}: {hits:.2f} dash hits' damage a use (the mirages read as "
                  f"using your weapon for damage; "
                  + ("their hits counted as yours for on-hit effects: 1 + n hits a use to the hit readers, the high "
                     "side, MEDIUM-LOW" if SIEGE_MIRAGE_ON_HIT else
                     "headline: their hits trigger NO on-hit effect, one hit a use to the hit readers (the low side, "
                     f"A67-430). Row, their hits as yours for on-hit effects (MEDIUM-LOW, RESEARCH125 A4): {1 + stages} "
                     "hits a use to the hit readers, e.g. Elysium's Armour Break on Hit kept the boss Broken on "
                     "POE2T32059, the dash's hit x3.3")
                  + f"); the channel "
                  f"{siege_use_time(stages, 0, 0, 0):.2f} s (Attack Speed not read: cautious) + {start + end:.2f} attack "
                  f"times of {attack_time:.2f} s, the {cooldown:.2f} s cooldown read {reading} (READING, MEDIUM-LOW): a "
                  f"use each {cycle:.2f} s, x{time_part:.3f} PoB's rate (row: the cooldown read {other}, {o_n} Stages, "
                  f"x{o_hits / (o_cycle * pob_rate):.2f})" + sand_how
                  + (f". PoB's own Sand Dash entry ({cut:,.1f} DPS, as if you used it) taken out of Full DPS: you "
                     "can't use it" if cut > 0 else "")),
        "play": (f"Channel {main.name} to {stages} Stage{'s' if stages != 1 else ''} before dashing: each Stage sends "
                 f"a Sand Mirage (without them: x{time_part:.2f}; with them: x{gain_total:.2f})")}
    if cut > 0:
        note["entry_cut"] = {SIEGE_DASH: cut}
    return mods, [note]


# (GEMR22, MECHR18's rank 197 skeletal_chains_no_minions_targets_self, flagged OVER?; an UNDERCOUNT in fact) Dark Pact
# (DarkPactPlayer, the 1.0 overlay act_int.lua): "Sacrifice the life of a Minion to deal Chaos damage in an area around
# it. If you have no Minions, your own life is sacrificed instead"; skeletal_chains_aoe_%_health_dealt_as_chaos_damage 13
# (+0.125 a quality point): "Sacrifices {0}% of Minion's life to deal that much Chaos damage";
# skeletal_chains_no_minions_targets_self: "Uses your life if no Minion in range"; skeletal_chains_no_minions_damage_+%_final
# 100: "{0}% more damage with Hits if using your life" (skill_stat_descriptions). Abyssal Pact (AbyssalPactPlayer):
# "Sacrifice some of a damageable Minion's life to deal Physical damage", its per-level
# skeletal_chains_aoe_%_health_dealt_as_physical_damage, no self branch. PoB maps none of these (checked: the vendor and
# 1.0 overlay SkillStatMap.lua and Modules hold no skeletal_chains id; every lane tip's builder / engine reads none:
# models.py's MECHB note calls them "not counted"), so PoB scores the spell's base damage alone. Read here: the sacrificed
# Life is ADDED base damage of the skill's type (PoB's ChaosMin / ChaosMax BASE on the skill: CalcOffence 4132-4135
# adds BASE added damage into the hit's base, so the build's increases and mores scale it as the spell's own base;
# probe POE2T31350: Dark Pact's ChaosMinBase 52 -> 248.35 with +196.35); the no-minion 100% more as PoB's Damage MORE
# on Hits. Whose Life: the
# build's minion with the most Life (PoB's useRates minionLife; the player aims the sacrifice: MEDIUM, the mean is the
# lower row); none: Dark Pact uses YOUR maximum Life (PoB's Life) and 100% more Hit damage; Abyssal Pact adds nothing
# (UNVERIFIED whether it can be cast without a minion). "Life" read as maximum Life (MEDIUM; RESEARCH26 R26-77's
# reading of Abyssal Pact's text). Not read here: the Life it costs (a minion dies after ~8 uses at 13%, your own Life
# 13% a cast: the minion-death and recovery models' part).
PACTS = {"Dark Pact": ("Chaos", "skeletal_chains_aoe_%_health_dealt_as_chaos_damage", 13.0, 0.125, 100.0),
         "Abyssal Pact": ("Physical", "skeletal_chains_aoe_%_health_dealt_as_physical_damage", 0.0, 0.0, 0.0)}
PACT_ENTRY = "model-gemr22-pact-life"


def pact_added(minion_lives: list[float], own_life: float, pct: float, self_more: float) -> tuple[float, float, str]:
    """(added base damage a hit, the hit MORE %, whose Life) for a Pact skill (see above): the minion with the most Life;
    none: your Life with `self_more`, or nothing when the skill has no self branch (self_more 0)."""
    lives = [x for x in minion_lives if x > 0]
    if lives:
        return max(lives) * pct / 100, 0.0, "minion"
    if self_more > 0 and own_life > 0:
        return own_life * pct / 100, self_more, "self"
    return 0.0, 0.0, "none"


# (GEMR24; AUDIT104 A67-416, an OVERCOUNT on GEMR22's pact_for) The minion branch is bounded by the minions' supply, as
# models.pact_press_model / pact_casts_per_kill bound a granted Pact's presses (MECHB70 / MECHB82): a sacrificed minion
# dies every k = pact_casts_per_kill(share, its Life, its regeneration, the cast rate) casts and is gone for its revive
# (models.revive_seconds; MECHR60: one timer for all the dead, and none takes a cast while dead: models.pact_wave), so the
# build's Reviving minions give only a share of the casts. The
# main's casts (PoB's Speed at the main's share) take a minion while the supply lasts (the player aims at the minion
# giving the biggest mean hit; CLAUDE.md, a source picked on purpose); the rest use
# your own Life at Dark Pact's 100% more (skeletal_chains_no_minions_targets_self: "Uses your life if no Minion in range")
# or, for Abyssal Pact (no self branch), the base damage alone. The minions' own damage lost while dead (their share of
# PoB's Full DPS entry x their dead time) comes off as a negative added source. Only Reviving minions are counted as the
# supply: a Temporary minion's summons as a supply aren't read (an UNDERCOUNT, labelled; no source = 0). The mix of the
# two branches is put on the skill as one added base and one Hit MORE whose product is the expected hit: with B the
# level's mean base (models.PACT_DAMAGE), f the minion share, Am / As the minion / own Life parts and m the self more:
# E = f (B + Am) + (1 - f) (1 + m) (B + As); added A = f Am + (1 - f) As; MORE = E / (B + A) - 1. The build's flat added
# damage to spells shifts B (not read: the mix's MORE is a little off, labelled).
PACT_SUPPLY_ENTRY = "model-gemr24-pact-supply"


# (GEMR25 row 5; the manager 17 Dec 09:10) Dark Pact's own-Life branch reads your MAXIMUM Life, but its 1.0 texts
# ("Sacrifices {0}% of Minion's life", "Uses your life if no Minion in range", skill_stat_descriptions.lua, game 27434897)
# take the share of the life you HAVE: casting on yourself drains it. The row: each cast takes p of your current Life and
# your Life recovery R a second refills it between casts, so the Life you cast at settles where the two meet,
# min(maximum, R / (casts a second x p)) (no recovery read: it falls toward 0). A row, not the headline: the build's
# leech / flask recovery while it casts aren't all in R (stats' LifeRegenRecovery or LifeRegen), MEDIUM-LOW.
def pact_current_life(maximum: float, share: float, rate: float, recovery: float) -> float:
    """(GEMR25) The current Life a self-cast Pact settles at: min(maximum, recovery / (rate x share))."""
    if maximum <= 0 or share <= 0 or rate <= 0:
        return max(maximum, 0.0)
    return min(maximum, max(recovery, 0.0) / (rate * share))


def pact_current_row(stats: dict, own: float, share: float, rate: float) -> str:
    """(GEMR25) The current-Life row's words for the own-Life branch (pact_current_life)."""
    recovery = number(stats.get("LifeRegenRecovery")) or number(stats.get("LifeRegen"))
    current = pact_current_life(own, share, rate, recovery)
    return (f" Row (current Life, GEMR25: the texts take the share of the Life you have, so self-casts drain it): "
            f"{recovery:,.1f} Life a second recovered against {rate:.2f} casts x {share:.0%} settles at "
            f"{current:,.0f} of your {own:,.0f} Life, {share * current:,.0f} added a self-cast instead of "
            f"{share * own:,.0f} (MEDIUM-LOW: leech and flasks not all read).")


# (U413; AUD1's real-search build 0019: 66,340 DPS where about 18,000 fit; an OVERCOUNT of about x3) The row is the headline now: a build
# that casts Dark Pact on itself holds only the Life its recovery brings back between the casts. In: everything the sustain floor counts
# for Life (objective.SUSTAIN_POOLS and hit_recovery_rates: regeneration, leech, on hit, flasks, recoup, recovery.py's events), less Life
# costs and other Life Sacrificed. Out: what the boss's hits take from Life, and the Life that Extraction and its like Sacrifice on the
# same casts (sacrifice_%_life_on_skill_use, read as a share of the same current Life: UNVERIFIED, as models.sacrifice_life_model says).
# The Life it costs goes into build.sacrifice_life (assumptions.sacrifice_life, a pass behind), so the recovery left for the boss's hits
# is told right too, and the Life you don't have comes off the biggest hit you survive (models.with_darkness, as Cat O' Nine Tails').
# Not counted: the full pool you start the fight with (gone in a few casts). POE2_PACT_LIFE=0: your maximum Life at every cast, its cost
# nowhere, as before.
PACT_LIFE = os.environ.get("POE2_PACT_LIFE", "1") != "0"


def pact_life_flow(build, stats: dict) -> tuple[float, float, str]:
    """(U413) (Life a second the build gets back, less its costs; Life a second the boss's hits take; how), before what the main skill
    Sacrifices itself."""
    from builder.search import assumptions, models, objective

    seen = {**stats, **(assumptions.Assumptions.cap_stats(build) or {})}
    got = {f: number(seen.get(f)) for f in objective.SUSTAIN_POOLS["Life"][1] if number(seen.get(f))}
    if "LifeRegenRecovery" not in seen and number(seen.get("LifeRegen")):
        got["LifeRegen"] = number(seen.get("LifeRegen"))
    if own := number(seen.get(models.MAIN_SACRIFICED)):  # (its own cost of the pass before is no cost of someone else)
        got["LifeSacrificed"] = got.get("LifeSacrificed", 0.0) + own
    lost = 0.0
    if number(seen.get("enemySkillTime")) > 0:
        got["recoup and Block"] = objective.hit_recovery_rates(seen, defence=True)["Life"]  # (the hits that take it, below)
        lost = objective.life_hit_loss(seen, objective.boss_taken(seen)[0])
    got["Life costs"] = -objective.cost_paid(seen, "Life")
    return sum(got.values()), max(lost, 0.0), ", ".join(f"{k} {v:,.1f}" for k, v in got.items() if abs(v) >= 0.05) or "no Life recovery"


def pact_supply(rate: float, share: float, life: float, regen: float, count: float, revive: float
                ) -> tuple[float, float, float]:
    """(the share of `rate` casts a second that can sacrifice this minion, casts a Kill, supply casts a second)."""
    from builder.search import models
    if rate <= 0 or life <= 0 or count <= 0 or share <= 0:
        return 0.0, 0.0, 0.0
    k = models.pact_casts_per_kill(share, life, regen, rate)
    if k == math.inf or revive <= 0:
        return 1.0, k, math.inf
    f = models.pact_wave(count, k, 1 / rate, revive)[0]  # (MECHR60)
    return f, k, f * rate if f < 1 else max(rate, count * k / revive)


def pact_mix(base: float, minion_part: float, own_part: float, self_more: float, f: float, idle: bool = False
             ) -> tuple[float, float, float]:
    """(added base a hit, Hit MORE %, expected hit) for f of the casts on a minion and the rest on your own Life (see above;
    self_more 0: the rest add nothing). (U420) `idle`: the rest deal no damage at all (Abyssal Pact: pact_idle)."""
    own = own_part if self_more > 0 else 0.0
    more = self_more if self_more > 0 else 0.0
    expected = f * (base + minion_part) + (0.0 if idle else (1 - f) * (1 + more / 100) * (base + own))
    added = f * minion_part + (1 - f) * own
    denom = base + added
    return added, (100 * (expected / denom - 1) if denom > 0 else 0.0), expected


def pact_idle(self_more: float) -> bool:
    """(U420, an OVERCOUNT) Whether a pact's cast without a minion deals nothing: Abyssal Pact, whose card reads "Sacrifice some of a
    damageable Minion's life to deal Physical damage in an area around IT" (AbyssalPactPlayer, 27643583) and which, unlike Dark Pact ("If you
    have no Minions, your own life is sacrificed instead"), has no branch on your own Life (`self_more` 0). Its base damage counted."""
    from builder.search import models

    return models.UNDAMAGEABLE_LEFT and self_more <= 0


def pact_minions(assumptions, found, rows, name: str = "") -> list[tuple]:
    """The build's Reviving minions as models.pact_press_model takes them: (skill, maximum Life, count, revive s, that
    copy's Full DPS, Life regenerated a second), the same reading as the granted Pact's block (Assumptions.unbuilt_grants)."""
    from builder.search import models
    from builder.search.assumptions import copy_full_dps
    build = assumptions.build
    reviving = [r for r in found or [] if (r.summon or {}).get("persistent") and not number((r.summon or {}).get("duration"))
                and not getattr(r, "disabled", False)]
    reviving = models.pact_takes(name, reviving)  # (U420)
    if not reviving:
        return []
    lives = getattr(build, "minion_lives", None) or {}
    regens = getattr(build, "minion_regens", None) or {}
    try:
        entries = build.call("stats", fields=["SkillDPS"]).get("SkillDPS") or []
        full = {g["index"] for g in build.groups() if g.get("enabled") and g.get("fullDPS")}
    except Exception:  # (a stand-in build without the read)
        entries, full = [], None
    copy_dps = copy_full_dps(entries, reviving, rows if rows is not None else
                             (getattr(assumptions, "minion_cache", None) or (None, {}))[1], full)
    return [(r.name, number(models.copy_get(lives, r.name, r.group)), number(r.summon.get("limit")),
             models.revive_seconds([r])[0], copy_dps.get((r.name, r.group), 0.0),
             number(models.copy_get(regens, r.name, r.group)))
            for r in reviving if number(models.copy_get(lives, r.name, r.group)) > 0]


def pact_for(assumptions, main, group, stats: dict, forbidden=frozenset(), found=None, rows=None,
             minions: list[tuple] | None = None) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Dark Pact / Abyssal Pact as the main skill: the sacrificed Life as added base damage (above), the
    minion casts bounded by the Reviving minions' supply (GEMR24, A67-416). `minions` (pact_press_model's tuples) or
    `found` (the build's Skills) + `rows` (the minion rows) give the supply."""
    from builder.search import models
    if main is None or not rules10.on() or main.name not in PACTS or PACT_ENTRY in forbidden or not group:
        return [], []
    build = assumptions.build
    build.pact_life = None  # (U413: assumptions.sacrifice_life reads it, a pass behind)
    kind, stat, base_pct, per_quality, self_more = PACTS[main.name]
    try:
        level = main_copy([r for r in build.call("activeSkills", levelStats=[main.name])["skills"] if r.get("levelStats")],
                          main).get("levelStats") or {}  # (MECHR46: the main group's copy first)
    except Exception:  # (a stand-in build without the read)
        level = {}
    gem = next((g for g in group.get("gems") or [] if g.get("name") == main.name), {})
    pct = number(level.get(stat))
    if pct <= 0:
        pct = base_pct + per_quality * number(gem.get("quality"))
    if pct <= 0:
        return [], []
    share = pct / 100
    if minions is None:
        minions = pact_minions(assumptions, found, rows, main.name) if found is not None else []
    own = number(stats.get("Life")) or number(build.call("stats", fields=["Life"]).get("Life"))
    gem_level = max(1, min(20, int(number(gem.get("level")) or 20)))
    lo, hi = models.PACT_DAMAGE[main.name][gem_level]
    base = (lo + hi) / 2
    speed = number(models.at_main_share(stats).get("Speed"))
    rate = speed if speed > 0 else 1 / models.PACT_CAST
    paying, beside, gained, lost_life, flow_how = PACT_LIFE and self_more > 0 and own > 0, 0.0, 0.0, 0.0, ""
    if paying:  # (U413)
        beside = number((getattr(main, "support_stats", None) or {}).get(models.SACRIFICE_STAT)) / 100
        gained, lost_life, flow_how = pact_life_flow(build, stats)

    # (U820) other skills that Sacrifice a share of the Life you have take from the same Life (a pass behind)
    aside = max(number(getattr(build, "sacrifice_pull", 0.0)) - number(getattr(build, "sacrifice_pull_main", 0.0)), 0.0) if paying else 0.0

    def held(minion_share: float) -> float:  # (the Life you stand at with this share of the casts on a minion)
        return pact_current_life(own, (1 - minion_share) * share + beside + aside / rate, rate, gained - lost_life) if paying else own

    def drained(minion_share: float) -> str:  # (U413: the Life the self-casts leave, in words)
        at = held(minion_share)
        if not paying:
            return pact_current_row(stats, own, share, rate) if own > 0 and self_more > 0 and minion_share < 1 else ""
        if minion_share >= 1:
            return ""
        free = pact_current_life(own, (1 - minion_share) * share + beside, rate, gained)
        return (f" The Life you cast at: {gained:,.1f} Life a second comes back ({flow_how}), the boss's hits take {lost_life:,.1f}, and "
                f"{rate:.2f} casts a second Sacrifice {(1 - minion_share) * share:.1%} of it each"
                + (f", their supports another {beside:.0%}" if beside > 0 else "")
                + f": you stand at {at:,.0f} of your {own:,.0f} Life, {share * at:,.0f} added a self-cast (rows: no hit taken, {free:,.0f} "
                f"Life, {share * free:,.0f} added; full Life at every cast, the old reading, {share * own:,.0f})."
                + (" The biggest hit you survive is read at that Life." if at < own else ""))

    own_part = held(0.0) * share if self_more > 0 and own > 0 else 0.0
    label = f"{main.name}: the sacrificed Life as {kind} damage*"
    # the pick: the game takes a minion in range while one is up ("Uses your life if no Minion in range"), so with Reviving
    # minions the minion branch runs while the supply lasts; the player aims at the minion giving the biggest mean hit.
    # Standing away from your minions to use your own Life instead is a row, not the headline: its Life cost a cast (13%
    # of your Life) isn't modelled, so choosing it on the hit alone would lean on an unread cost (an OVERCOUNT risk).
    # The minions' lost damage is in DPS, the hit in base units (the build's scale a base point isn't read here), so it
    # comes off afterwards, unweighed in the pick (the note gives the no-sacrifice row)
    plain_added, plain_more, plain_expected = pact_mix(base, 0.0, own_part, self_more, 0.0)
    best = None
    for skill, life, count, revive, dps, *more in minions:
        regen = number(more[0]) if more else 0.0
        f, k, supply = pact_supply(rate, share, life, regen, count, revive)
        if f <= 0:
            continue
        added, more_pct, expected = pact_mix(base, share * life, held(f) * share if own_part > 0 or paying else 0.0, self_more, f,
                                             pact_idle(self_more))
        lost = ((dps / count) * models.pact_wave(count, k, 1 / rate, revive)[1] * (f * rate) / k  # (MECHR60: the mean wait)
                if k not in (0.0, math.inf) and count > 0 and rate > 0 else 0.0)
        net = expected - plain_expected
        if best is None or expected > best[12]:
            best = (net, skill, life, count, revive, regen, f, k, supply, added, more_pct, lost, expected)
    # Temporary minions (1.0's Raise Zombie: a 20 s duration): the game sacrifices one in range before your own Life, but
    # their summons a second (from corpses ...) aren't read as a supply here. So with no Reviving supply, the headline is
    # the LOWER mean hit of "every cast on a Temporary minion" and "every cast on your own Life" (the cautious reading,
    # both rows in the note): an UNDERCOUNT or the truth, never the higher unread branch
    temporary = sorted({x.name for x in found or [] if (x.summon or {}) and not (
        (x.summon or {}).get("persistent") and not number((x.summon or {}).get("duration")))})
    temp_life = 0.0
    if temporary and best is None:
        try:
            temp_rows = build.call("useRates", indices=sorted({x.group for x in found if x.name in temporary
                                                               and x.group is not None}))["rates"]
        except Exception:  # (a stand-in build without the read)
            temp_rows = []
        temp_life = max([number(r.get("minionLife")) for r in temp_rows if r.get("name") in temporary] or [0.0])
    temp_text = (f" Temporary minions ({', '.join(temporary)}) aren't read as a supply (their summons a second: an "
                 "UNDERCOUNT where they feed it)." if temporary else "")
    if best is None:
        added, more_pct, expected = plain_added, plain_more, plain_expected
        temp_expected = base + share * temp_life
        on_temp = temp_life > 0 and temp_expected < expected
        if on_temp:
            added, more_pct, expected = share * temp_life, 0.0, temp_expected
        if (pact_idle(self_more) and found is not None and not any(
                x.summon and not models.undamageable(x) and not getattr(x, "disabled", False) for x in found)):
            from builder.search import follow_ups

            spared = sorted({x.name for x in found if x.summon and models.undamageable(x)})
            return follow_ups.at_rate(main.name, 0.0, main.group), [{
                "label": label, "value": "0 DPS", "confidence": "MEDIUM", "entry": PACT_ENTRY,
                "basis": (f"{main.name} deals its damage \"in an area around\" the damageable Minion whose Life it takes, and the build has none"
                          + (f" ({', '.join(spared)} can't be damaged)" if spared else "") + ": 0"),
                "play": f"{main.name} needs a minion that can be damaged, one with much Life."}]
        if added <= 0 and more_pct <= 0:
            return [], [{"label": label, "value": 0, "confidence": "LOW", "entry": PACT_ENTRY,
                         "basis": (f"no Reviving minion to sacrifice and {main.name} has no own-Life branch: no Life "
                                   "sacrificed (0)." + temp_text),
                         "play": f"{main.name} needs a minion near you to sacrifice."}]
        mods = [models.raw_mod(f"{kind}Min", "BASE", added, main.name),
                models.raw_mod(f"{kind}Max", "BASE", added, main.name)]
        if more_pct > 0:
            mods.append(models.raw_mod("Damage", "MORE", more_pct, main.name, mod_flags=["Hit"]))
        if on_temp:
            basis = (f"no Reviving minion; your Temporary minions ({', '.join(temporary)}, {temp_life:,.0f} Life) stand "
                     f"in range, and the game takes one before your Life: {pct:g}% of it = {added:,.0f} added {kind} a "
                     f"hit, the lower of that ({temp_expected:,.0f} a hit in base units) and your own Life's "
                     f"{plain_expected:,.0f} (the cautious headline; which the game picks depends on their supply). ")
            play = (f"{main.name} sacrifices your {', '.join(temporary)} while one is in range; stand away from them to "
                    "use your own Life" + (f" at {self_more:g}% more Hit damage" if self_more else "") + ".")
        else:
            at = held(0.0)
            basis = (f"no Reviving minion to sacrifice: {pct:g}% of your {at:,.0f} {'maximum' if at >= own else 'remaining'} Life = "
                     f"{added:,.0f} added {kind} a hit, and {more_pct:g}% more Hit damage (skeletal_chains_no_minions_damage_+%_final). ")
            play = (f"{main.name} sacrifices {pct:g}% of your own Life each cast with no minion near: "
                    + (f"your Life recovery decides how hard it hits. Here you stand at {at:,.0f} of {own:,.0f} Life; a Reviving minion "
                       "beside you would pay instead." if paying else "keep Life recovery up (not counted here)."))
        if paying:
            build.pact_life = (own if on_temp else held(0.0), 0.0 if on_temp else share, rate, own)
        return mods, [{"label": label, "value": f"+{added:,.0f}" + (f", x{1 + more_pct / 100:g} Hits" if more_pct else ""),
                       "confidence": "MEDIUM" if not temporary else "MEDIUM-LOW", "entry": PACT_ENTRY,
                       "basis": basis + "PoB maps none of the Pact stats"
                       + ("." if paying else "; maximum Life taken (MEDIUM).") + temp_text + drained(0.0),
                       "play": play}]
    net, skill, life, count, revive, regen, f, k, supply, added, more_pct, lost, expected = best
    mods = [models.raw_mod(f"{kind}Min", "BASE", added, main.name), models.raw_mod(f"{kind}Max", "BASE", added, main.name)]
    if abs(more_pct) > 1e-9:
        mods.append(models.raw_mod("Damage", "MORE", more_pct, main.name, mod_flags=["Hit"]))
    if lost > 0:
        mods.append(models.added_input("PactLostMinions", -lost))
    unbounded = base + share * life
    rest = ("your own Life at " + f"{self_more:g}% more" if self_more > 0 else
            "nothing: the damage comes around the minion" if pact_idle(self_more) else "the base damage alone (no self branch)")
    supply_text = "no limit" if supply == math.inf else f"{supply:.2f}"
    kills = f"dies every {k:g} casts" if k != math.inf else "is never killed (its regeneration pays each cast back)"
    basis = (f"{pct:g}% of your {skill}'s {life:,.0f} Life = {share * life:,.0f} added {kind} on a minion cast. Supply "
             f"(A67-416): {count:g} {skill}, each {kills}" + (f" ({regen:,.1f} Life/s regenerated)" if regen > 0 else "")
             + f", revive together, one {revive:.3g} s timer (revive_seconds): at most {supply_text} minion casts a second against "
             f"{main.name}'s {rate:.2f} casts a second, so {f:.0%} of casts sacrifice a minion and the rest use {rest}. "
             f"Mean hit in base units: {expected:,.0f} (level {gem_level} base {base:g}; every cast on a minion would give "
             f"{unbounded:,.0f}: the unbounded row; standing away to use only your own Life: {plain_expected:,.0f}, its "
             "Life cost unmodelled). "
             + (f"The {skill}s' own damage lost while dead: -{lost:,.1f} DPS (their Full DPS share x dead time; not "
                f"weighed in the pick: without sacrificing, +{lost:,.1f} DPS of minions and {plain_expected:,.0f} a hit "
                "instead: an UNDERCOUNT where that pays more). " if lost > 0 else "")
             + "PoB maps none of the Pact stats; maximum Life taken (MEDIUM); Temporary minions as a supply not read "
               "(an UNDERCOUNT); flat added damage shifts the base the mix's MORE assumes (MEDIUM-LOW)."
             + drained(f))
    if paying:
        build.pact_life = (held(f), (1 - f) * share, rate, own)
    play = (f"Aim {main.name} at your {skill} while one is up ({f:.0%} of casts here); "
            + (f"between, it uses your own Life at {self_more:g}% more Hit damage" if self_more > 0
               else "between, it deals nothing" if pact_idle(self_more) else "between, it deals its base damage only") + ".")
    return mods, [{"label": label, "value": f"+{added:,.0f}" + (f", x{1 + more_pct / 100:.3f} Hits" if abs(more_pct) > 1e-9
                                                                 else ""),
                   "confidence": "MEDIUM-LOW", "entry": PACT_ENTRY, "supply_entry": PACT_SUPPLY_ENTRY,
                   "basis": basis, "play": play}]


def stealth_entries_all(build, stats: dict) -> tuple[float, list[str]]:
    """(Stealth entries a second from every granter in the build's enabled groups, how)."""
    total, how, seen = 0.0, [], set()
    for group in build.groups():
        if group.get("enabled") is False:
            continue
        for s in group.get("skills") or []:
            name = str(s.get("name") or "")
            if name not in STEALTH_GRANTERS or name.lower() in seen:
                continue
            seen.add(name.lower())
            rate, why = stealth_entry_rate(build, group, name, stats)
            if rate > 0:
                total += rate
                how.append(why)
    return total, how


def chain_reaction_for(assumptions, main, group, stats: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Chain Reaction's Stealth sequence on a Trap main skill (see above)."""
    from builder.search import models
    from builder.search.context import skill_types_of
    if main is None or not rules10.on() or CHAIN_REACTION_ENTRY in forbidden or not group:
        return [], []
    if not any(g.get("name") == CHAIN_REACTION and g.get("enabled", True) for g in group.get("gems") or []):
        return [], []
    build = assumptions.build
    types = set(skill_types_of(build.ctx, main.name))
    if types and not TRAP_TYPES & types and "Trap" not in main.name:
        return [], []
    uses = number(models.at_main_share(stats).get("Speed"))
    entries, how = stealth_entries_all(build, stats)
    try:
        limit = number(build.call("stats", fields=["ActiveTrapLimit"]).get("ActiveTrapLimit")) or live_stats.trap_limit()
    except Exception:  # (a stand-in build without the read)
        limit = live_stats.trap_limit()
    rates = build.call("useRates", indices=[group["index"]])["rates"] or []
    rate = next((r for r in rates if r.get("name") == main.name), None) or (rates[0] if rates else {})
    stored = number(rate.get("storedUses")) or 1.0
    factor, n, share = chain_reaction_factor(uses, entries, limit, stored)
    summed, _, _ = chain_reaction_factor(uses, entries, limit, stored, summed=True)
    label = f"{CHAIN_REACTION}: 10% more a previous Trap set off on leaving Stealth*"
    if entries <= 0:
        return [], [{"label": label, "value": "x1.000", "confidence": "MEDIUM", "entry": CHAIN_REACTION_ENTRY,
                     "basis": (f"the build enters no Stealth ({', '.join(STEALTH_GRANTERS[:6])} at their own rates: none "
                               f"used), so no {main.name} goes off in a Stealth sequence: only the support's 25% less "
                               "(its ledger entry) counts"),
                     "play": (f"{CHAIN_REACTION} pays only when you throw {main.name} in Stealth and then break it: add "
                              "a Stealth skill (Shroud, Duplicity ...) or drop the support (x0.75 without a sequence)")}]
    note = {"label": label, "value": f"x{factor:.3f}", "confidence": "MEDIUM-LOW", "entry": CHAIN_REACTION_ENTRY,
            "basis": (f"Stealth entries {entries:.3f}/s ({'; '.join(how)}); {main.name} {uses:.3f} throws/s, {stored:g} "
                      f"stored uses (cooldowns don't recover in Stealth), Trap Limit {limit:g}: {n:.2f} Traps a "
                      f"sequence, {share:.0%} of throws in one; trap k of a sequence +10% x k: x{factor:.3f} beside the "
                      f"25% less (its ledger entry; two final multipliers, the cautious reading; one summed final: "
                      f"x{summed:.3f}, UNVERIFIED which). Not counted: the use regained on entering Stealth, the cooldown "
                      "paused in it, other supported Traps in the same sequence (an UNDERCOUNT)"),
            "play": (f"Throw {main.name}'s stored uses while in Stealth, then break it: they go off in order, each 10% "
                     f"more than the one before. Without the sequence x0.750, with it x{0.75 * factor:.3f}")}
    if abs(factor - 1) < 1e-9:
        return [], [note]
    return [models.raw_mod("Damage", "MORE", (factor - 1) * 100, skill=main.name, tag=CHAIN_REACTION_ENTRY)], [note]


# Frostflame (Blueflame Bracers) and Chargedflame: a hit every 0.5 s on the Ignited boss, and the Ignite lock (GEMR9) ---
# Game files (1.0 overlay game-27404403, other.lua; GrantedEffects via Gems.lua):
# - FrostflameReservationPlayer "Frostflame" (Blueflame Bracers: Mods UniqueGrantsFrostflame1 -> ModGrantedSkills ->
#   SkillGemBlueflameBracersFrostflame; poe2db Blueflame_Bracers 16 Dec: "Grants Skill: Level 9 Frostflame"): "While
#   active, ice latches onto enemies you Ignite, rapidly Freezing them but preventing them from being Ignited further
#   until the Ignite expires." Its TriggeredFrostflamePlayer "Volatile Ice" (Spell, Hit, Cold, hidden, InbuiltTrigger,
#   trigger_frostfire_% 100; frostflame_nova.csd "Hits enemies every 0.5 seconds until affected Ignite expires").
# - ChargedflameReservationPlayer "Chargedflame" (Mods HandWrapsUniqueGrantsChargedflame1 -> ModGrantedSkills ->
#   SkillGemBlueflameBracersChargedflame; WHICH unique carries the mod isn't in our tables and poe2db's Unique_item list
#   names none: RESEARCH): "While active, Lightning courses through enemies you Ignite, rapidly Electrocuting them but
#   preventing them from being Ignited further until the Ignite expires." Its TriggeredChargedflamePlayer "Volatile
#   Sparks" (Attack, Hit, Lightning, hidden, InbuiltTrigger, global_always_hit, active_skill_damage_tick_interval_ms 500;
#   chargedflame.csd and poe2db Chargedflame 16 Dec: "Hits enemies every 0.5 seconds until affected Ignite expires").
# Real PoB (POE2T31063, Fireball + either skill in a Full DPS group): the group lists only the reservation skill at 0/s
# and the hidden skill not at all; Full DPS unchanged (36.77 both ways). So PoB scores the hits 0 (an UNDERCOUNT) and
# ignores the lock (an OVERCOUNT of the build's Ignites).
# Model (MEDIUM-LOW; no flat rate: the rates are the build's own Ignite applications):
# - the lock: one of your Ignites burns on an enemy at a time (RESEARCH94 R94-1) and, while either skill is active, a new
#   one can't land until it expires. So the boss's Ignite is a renewal: it burns D, then waits for the next Igniting hit.
#   With P = the Ignite applications a duration over every Full DPS group (PoB's IgniteStackPotential, its linear
#   rate x duration, x the press scale; the main skill's x the tool's own stacked-Flammability scale), the boss is
#   Ignited P / (1 + P) of the fight, and a group's own Ignites burn p / (1 + P) of it (each Ignite that lands is that
#   group's at its share of the applications). PoB counts min(1, p): a group's Ignite is x (p / (1 + P)) / min(1, p),
#   as less Ignite Magnitude on its skill. Its Ignite's magnitude is then its LANDING hit's (PoB's average roll above 1
#   application shifts towards the top: an OVERCOUNT left, labelled).
# - the hits: 2 a second x P / (1 + P) x PoB's own average hit of the hidden skill (useRates of its active), added as
#   their own source (models.added_input). One ice / spark at a time (as Frostflame Nova's, R102-7).
# The hits' Freeze / Electrocute buildup ("5% more ... for each 1% of enemy's Ailment Threshold dealt by the affected Ignite per
# second"): since MISSING10 U59, missing10.latch_fill -> build.ignite_latch_fill -> conditions' _buildup_others;
# Frostflame Nova's own lock: now below (R10 GEMR10, nova_lock_uptime).
#
# Frostflame Nova's lock (R10 GEMR10; GEMR9's FOR, the manager's row 2; AUDIT100 406d NIT): ActiveSkills frostflame_nova
# "the ice latches onto Ignited enemies, refreshing the duration of their active Ignite and rapidly Freezing them but
# preventing them from being Ignited further until the Ignite expires"; one ice per enemy, a recast refreshes the Ignite
# and the ice lives on with it (RESEARCH102 R102-7, MEDIUM). No earlier reader of the lock (checked: git grep "ignited
# further|ignite.?lock|latch" over gem-10 and the tips mech-r1 items-17 pbexport-8 roles-1 parse-3 fixup-2 origin/main,
# 16 Dec: only GEM69's Freeze buildup (models.frostflame_freeze_more) and frostflame_plan's notes, which say "the Ignites
# it blocks aren't counted"). Unlike the bracers' Frostflame the Nova's lock only starts at a CAST on a burning boss and
# each cast refreshes it, so it can lengthen the Ignite (an UNDERCOUNT in PoB) as well as block new ones (an OVERCOUNT):
# which way depends on the build's Nova casts against its Ignite applications. A renewal model (MEDIUM-LOW; the rates are
# the build's own): Ignites land at P / D a second (P = Ignite applications a duration as above, D = the longest PoB
# IgniteDuration), Nova casts at c a second (its groups' PoB rate x press scale). Unlocked, each Ignite or cast restarts
# the Ignite's D; a cast locks it; locked, only casts restart it. Uptime = Ignited time / (Ignited + free) a cycle. Its
# effect is taken RELATIVE to the same process without the lock (1 - e^-P), applied to PoB's count and held at one full
# Ignite (PoB's linear count is kept as the base, so a rarely cast Nova doesn't cut Ignites by the random-overlap
# shape alone). With the bracers' Frostflame or Chargedflame also held the lock runs from every landing and the Nova's
# casts refresh it: the absolute renewal uptime, as GEMR9's (it reduces to P / (1 + P) with no cast). One Volatile Ice
# at a time across the Nova and the bracers (R102-7; Debuffs of one type don't stack): with a Nova in the scored groups
# the bracers' ice hits are left to the Nova's own model (frostflame_plan), not added again. The Nova's ice-hit share
# reads the same lock (nova_ice_share, in Assumptions.frostflame; the manager's OK 16 Dec 14:17): the lock lives here.
IGNITE_LATCH = {"Frostflame": "Volatile Ice", "Chargedflame": "Volatile Sparks"}
IGNITE_LATCH_HITS = 2.0  # "every 0.5 seconds"
IGNITE_LATCH_ENTRY = "model-gemr9-ignite-latch"


def ignite_lock_factor(p: float, total: float) -> float:
    """A group's Ignite under the lock over PoB's: (p / (1 + total)) / min(1, p); 1 with no application."""
    if p <= 0:
        return 1.0
    return (p / (1.0 + max(total, p))) / min(1.0, p)


NOVA_LOCK_ENTRY = "model-gemr10-frostflame-nova-lock"


def nova_lock_uptime(potential: float, casts: float, duration: float, from_landing: bool = False) -> tuple[float, float]:
    """(locked uptime, the same process's uptime with no lock) of the boss's one Ignite (see above): `potential` Ignite
    applications a duration, `casts` Frostflame Nova casts a second, `duration` the Ignite's (s); `from_landing`: the
    bracers' Frostflame / Chargedflame lock every Ignite as it lands (no unlocked phase)."""
    up, free, _ = nova_lock_parts(potential, casts, duration, from_landing)
    return up, free


def nova_lock_parts(potential: float, casts: float, duration: float,
                    from_landing: bool = False) -> tuple[float, float, float]:
    """(locked uptime, unlocked uptime, the share of the fight the ice is latched) for nova_lock_uptime: the ice
    rides only the LOCKED part (a cast on a burning boss, or every landing with the bracers' lock)."""
    if potential <= 0 or duration <= 0:
        return 0.0, 0.0, 0.0
    lam = potential / duration
    free = 1.0 - math.exp(-potential)
    held = casts * duration
    locked = (math.expm1(min(held, 50.0)) / casts) if casts > 0 else duration  # (each cast within D restarts it)
    if from_landing:
        ignited = iced = locked
    else:
        mu = lam + casts
        a = -math.expm1(-mu * duration)
        rest = 1.0 - a * lam / mu
        unlocked = (a / mu) / rest
        reach = (a * casts / mu) / rest
        ignited = unlocked + reach * locked
        iced = reach * locked
    cycle = ignited + 1.0 / lam
    return ignited / cycle, free, iced / cycle


def nova_ice_share(build, rates: list[dict], scales: dict, main_index, casts: float,
                   duration: float) -> tuple[float, str]:
    """(the share of the fight Frostflame Nova's ice is latched, how) for models.frostflame_plan (MECH-B's ice hits,
    the manager's OK 16 Dec 14:17: the lock lives in one place): the locked part of nova_lock_parts at the build's own
    Ignite applications (as ignite_latch_for counts them) and its Nova casts a second."""
    flam = getattr(build, "flammability_scale", None) or (1.0, "")
    ignites = []
    for r in rates:
        own = r.get("index") == main_index
        p = number((r.get("stackPotential") or {}).get("Ignite")) * (1.0 if own else scales.get(r.get("name"), 1.0))
        if own:
            p *= number(flam[0]) or 1.0
        if p > 0:
            ignites.append((str(r.get("name")), p))
    total = sum(p for _, p in ignites)
    if total <= 0:
        return 0.0, "no skill of the build Ignites the boss"
    held = bool(callable(getattr(build, "groups", None)) and ignite_latch_groups(build.groups()))
    iced = nova_lock_parts(total, casts, duration, from_landing=held)[2]
    how = (f"Ignites {', '.join(f'{n} {p:.2f}' for n, p in ignites)} a {duration:.1f} s duration, Nova casts "
           f"{casts:.2f}/s{' and the bracers lock every landing' if held else ''}: the ice latched {iced:.0%} of the "
           "fight (its lock and refresh, R102-7: r10_gemr1.nova_lock_parts)")
    return iced, how


def nova_lock_factor(uptime: float, free: float, pob_total: float) -> float:
    """The Ignite factor on every igniting skill for a Nova-only lock: uptime / free on PoB's count; a gain held so PoB's
    total (`pob_total` = sum of min(1, p)) reaches one full Ignite at most; 1 with no Ignite."""
    if free <= 0 or pob_total <= 0:
        return 1.0
    ratio = uptime / free
    if ratio <= 1.0:
        return ratio
    return max(1.0, min(ratio, 1.0 / pob_total))


def ignite_latch_groups(groups: list[dict]) -> list[tuple[dict, str, int]]:
    """(group, reservation skill name, the hidden hit's active position) for each enabled group holding Frostflame
    (the bracers' skill, not Frostflame Nova) or Chargedflame."""
    out = []
    for g in groups:
        if not g.get("enabled", True):
            continue
        skills = g.get("skills") or []
        names = [s.get("name") for s in skills]
        for res, hit in IGNITE_LATCH.items():
            if res in names and not skills[names.index(res)].get("disabled"):
                pos = names.index(hit) + 1 if hit in names else 0
                out.append((g, res, pos))
    return out


def ignite_latch_for(assumptions, main, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Frostflame / Chargedflame's hits on the Ignited boss and their Ignite lock (see above)."""
    from builder.search import models
    if not rules10.on() or IGNITE_LATCH_ENTRY in forbidden:
        return [], []
    build = assumptions.build
    if not callable(getattr(build, "groups", None)):
        return [], []
    build.ignite_latch_fill = None  # (MISSING10 U59: set below while the hidden hits land)
    groups = build.groups()
    latched = ignite_latch_groups(groups)
    main_group = build.main_group()
    main_index = main_group["index"] if main_group is not None else None
    scored = [g for g in groups if g.get("enabled", True) and (g.get("fullDPS") or g["index"] == main_index)]
    novas = [g["index"] for g in scored if any(s.get("name") == NOVA and not s.get("disabled")
                                               for s in g.get("skills") or [])]  # (R10 GEMR10: Frostflame Nova's lock)
    if not latched and not novas:
        return [], []
    rates = build.call("useRates", indices=sorted({g["index"] for g in scored}))["rates"] if scored else []
    scales = getattr(build.objective, "press_scales", None) or {}
    flam = getattr(build, "flammability_scale", None) or (1.0, "")
    ignites = []  # (skill name, p: Ignite applications a duration)
    burns = []  # (MISSING10 U59: (p, PoB's Ignite DPS) of each)
    for r in rates:
        own = r.get("index") == main_index
        p = number((r.get("stackPotential") or {}).get("Ignite")) * (1.0 if own else scales.get(r.get("name"), 1.0))
        if own and main is not None and r.get("name") == main.name:
            p *= number(flam[0]) or 1.0
        if p > 0:
            ignites.append((str(r.get("name")), p))
            burns.append((p, number(r.get("IgniteDPS"))))
    total = sum(p for _, p in ignites)
    share = total / (1.0 + total)
    if novas:
        return nova_lock_for(build, rates, scales, main_index, novas, ignites, latched)
    mods: list[dict] = []
    notes: list[dict] = []
    group, res, pos = latched[0]
    hit_name = IGNITE_LATCH[res]
    row = (build.call("useRates", indices=[group["index"]], actives=[pos])["rates"] or [{}])[0] if pos else {}
    hit = number(row.get("AverageHit") or row.get("MainHand.AverageHit") or row.get("combinedDPS"))  # (attacks: MainHand)
    hit *= min(number(row.get("hitChanceUse") or row.get("HitChance") or 100.0), 100.0) / 100.0
    added = round(IGNITE_LATCH_HITS * share * hit, 2)  # (rounded: a near-zero Ignite chance flipped the settle)
    if added > 0:
        mods.append(models.added_input("IgniteLatch" + res, added))
    from builder.search import missing10  # (U59: the hidden hits fill the boss's Freeze / Electrocute bar too)

    reach = min(number(row.get("hitChanceUse") or row.get("HitChance") or 100.0), 100.0) / 100.0
    threshold = number((build.call("stats", fields=["EnemyAilmentThreshold"]) or {}).get("EnemyAilmentThreshold"))
    build.ignite_latch_fill = missing10.latch_fill(res, row, IGNITE_LATCH_HITS * share * reach, burns, threshold) or None
    parts = []
    for name, p in ignites:
        f = round(ignite_lock_factor(p, total), 3)  # (rounded as the hits above)
        if abs(f - 1.0) >= 1e-3:
            mods.append(models.raw_mod("AilmentMagnitude", "MORE", 100.0 * (f - 1.0), skill=name, keywords=["Ignite"]))
            parts.append(f"{name} {p:.2f} a duration: x{f:.3f}")
    how = "; ".join(f"{n} {p:.2f}" for n, p in ignites) or "no skill of the build Ignites the boss"
    notes.append({
        "label": f"{res}: {hit_name} on the Ignited boss, and its Ignite lock*",
        "value": f"+{added:,.1f} DPS" + (f"; Ignites {', '.join(parts)}" if parts else ""),
        "confidence": "MEDIUM-LOW", "entry": IGNITE_LATCH_ENTRY,
        "basis": (f"\"preventing them from being Ignited further until the Ignite expires\": the boss's one Ignite burns, "
                  f"then waits for the next Igniting hit, so it is Ignited P / (1 + P) = {share:.0%} of the fight (P = "
                  f"Ignite applications a duration over the Full DPS groups: {how}; PoB counts min(1, p) for each); "
                  f"{hit_name} \"Hits enemies every 0.5 seconds until affected Ignite expires\": 2/s x {share:.0%} x PoB's "
                  f"hit {hit:,.1f} = +{added:,.2f} DPS (PoB scores it 0, POE2T31063). Its buildup on the boss's bar: "
                  f"{(build.ignite_latch_fill or {}).get('how') or 'none read'}. Not counted: the "
                  "landing hit's roll in place of PoB's top-shifted average above one application (OVERCOUNT)"),
        "play": (f"With {res} on, an Ignite can't be replaced or refreshed until it ends: Ignite with your strongest hits, "
                 f"and {hit_name} hits the boss twice a second while it burns (without an Ignite source it deals "
                 "nothing)")})
    return mods, notes


NOVA = "Frostflame Nova"


def nova_lock_for(build, rates, scales, main_index, novas, ignites, latched) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Frostflame Nova's Ignite lock (R10 GEMR10, see nova_lock_uptime's note), with the bracers'
    Frostflame / Chargedflame (`latched`) when held too: their lock from every landing, the Nova's casts refreshing it."""
    from builder.search import models
    casts = sum(number(r.get("speed")) * (1.0 if r.get("index") == main_index else scales.get(r.get("name"), 1.0))
                for r in rates if r.get("index") in novas and str(r.get("name", "")).startswith(NOVA))
    duration = max([number(r.get("IgniteDuration")) for r in rates
                    if number((r.get("stackPotential") or {}).get("Ignite")) > 0] or [0.0])
    total = sum(p for _, p in ignites)
    up, free = nova_lock_uptime(total, casts, duration, from_landing=bool(latched))
    how = "; ".join(f"{n} {p:.2f}" for n, p in ignites) or "no skill of the build Ignites the boss"
    mods: list[dict] = []
    parts = []
    pob_total = sum(min(1.0, p) for _, p in ignites)
    for name, p in ignites:
        if latched:  # (the absolute renewal uptime, GEMR9's convention)
            f = up * (p / total) / min(1.0, p) if total > 0 else 1.0
        else:
            f = nova_lock_factor(up, free, pob_total)
        f = round(f, 3)
        if abs(f - 1.0) >= 1e-3:
            mods.append(models.raw_mod("AilmentMagnitude", "MORE", 100.0 * (f - 1.0), skill=name, keywords=["Ignite"]))
            parts.append(f"{name} {p:.2f} a duration: x{f:.3f}")
    added, extra = 0.0, ""
    if latched:
        group, res, pos = latched[0]
        hit_name = IGNITE_LATCH[res]
        if hit_name == "Volatile Ice":  # (one ice at a time: the Nova's own model counts its hits)
            extra = (f"; {res}'s {hit_name} not added: one ice per enemy (R102-7), the Nova's own model counts its hits "
                     "(an UNDERCOUNT where the Nova is cast rarely)")
        else:
            row = (build.call("useRates", indices=[group["index"]], actives=[pos])["rates"] or [{}])[0] if pos else {}
            hit = number(row.get("AverageHit") or row.get("MainHand.AverageHit") or row.get("combinedDPS"))
            hit *= min(number(row.get("hitChanceUse") or row.get("HitChance") or 100.0), 100.0) / 100.0
            added = round(IGNITE_LATCH_HITS * up * hit, 2)
            if added > 0:
                mods.append(models.added_input("IgniteLatch" + res, added))
            extra = f"; {hit_name} 2/s x {up:.0%} x PoB's hit {hit:,.1f} = +{added:,.2f} DPS"
    held = f" and {latched[0][1]}'s lock from every landing" if latched else ""
    base = ("the absolute uptime against PoB's min(1, p) for each skill (GEMR9's convention)" if latched else
            f"x{up / free if free else 1:.3f} of the same process unlocked ({free:.0%}, 1 - e^-P), on PoB's count, a gain "
            "held at one full Ignite")
    return mods, [{
        "label": "Frostflame Nova: its Ignite lock and refresh*",
        "value": (f"boss Ignited {up:.0%}" + (f"; Ignites {', '.join(parts)}" if parts else "; Ignites unchanged")
                  + (f"; +{added:,.1f} DPS" if added else "")),
        "confidence": "MEDIUM-LOW", "entry": NOVA_LOCK_ENTRY,
        "basis": (f"\"the ice latches onto Ignited enemies, refreshing the duration of their active Ignite ... but "
                  f"preventing them from being Ignited further until the Ignite expires\"; one ice, each recast "
                  f"refreshes it (R102-7, MEDIUM). Renewal: Ignites land {total:.2f} a {duration:.1f} s duration ({how}), "
                  f"Nova casts {casts:.2f}/s{held}; a cast on a burning boss locks its Ignite and each cast within the "
                  f"duration restarts it: Ignited {up:.0%} of the fight, {base}{extra}. PoB counts neither the lock nor "
                  "the refresh. Not counted: the locked Ignite's magnitude is its landing hit's, not PoB's shifted "
                  "average (an OVERCOUNT above 1 application). The ice's hits ride only the locked part (nova_ice_share)"),
        "play": ("Cast Frostflame Nova right after your strongest Ignite lands and keep recasting it within the Ignite's "
                 "duration: each cast refreshes the locked Ignite (cast it rarely and the lock only blocks new Ignites)")}]


# Blood Nova on using a Life Flask (R10 GEMR9; stub_damage_unread_10 row 88; an UNDERCOUNT of damage and of a cost). 1.0
# other.lua TriggeredBloodNovaFromLifeFlaskPlayer "Blood Nova" (Gems.lua SkillGemTriggeredBloodNovaFromLifeFlask; granted by
# Mods ConquerorsBeltGrantsTriggerBloodNovaOnUsingLifeFlask1: the belt's name isn't in our tables: RESEARCH): "Send a nova
# of Blood in all directions, dealing Physical Attack damage that is not based on your Weapon and leaves a pool of Blood
# Ground"; triggered_on_using_life_flask, cooldown 4 s, one stored use, support_blood_nova_%_of_current_life_consumed 25,
# inflict_%_of_damage_as_corrupted_blood_on_hit 100, a 2.5 m area centred on you. No reader of ours (checked: readers.sh
# "BloodNovaFromLifeFlask|blood_nova_from|Blood Nova" over gem-10 and the lane tips, 16 Dec: only Sevira's Devotion's nova
# above and mech-r1's Perforate note). Model (no flat rate: the build's own Life Flask uses, passive_models.flask_uses):
# novas a second = min(Life Flask uses a second, 1 / cooldown) x PoB's hit (MainHand.AverageHit for this attack), the boss
# taken within its 2.5 m (melee range, LOW for a ranged build); its cost, 25% of current Life a nova taken at full Life (the
# upper reading, as Sevira's), into build.sacrifice_life. Not counted (labelled): its Corrupted Blood (100% of the hit's
# damage; no Corrupted Blood DPS reader for a player hit: UNVERIFIED), its Blood Ground.
BLOOD_NOVA_FLASK_ID = "TriggeredBloodNovaFromLifeFlaskPlayer"


def blood_nova_flask(build, uses_of=None) -> tuple[float, list[dict]]:
    """(added DPS, notes) for a held Blood Nova on Life Flask use (see above); adds its Life to build.sacrifice_life.
    `uses_of`: passive_models.flask_uses (a stand-in in tests)."""
    if not rules10.on() or not callable(getattr(build, "groups", None)):
        return 0.0, []
    spot = None
    for g in build.groups():
        if not g.get("enabled", True):
            continue
        for i, s in enumerate(g.get("skills") or [], start=1):
            if (s.get("id") or s.get("skillId")) == BLOOD_NOVA_FLASK_ID and not s.get("disabled"):
                spot = (g, i)
    if spot is None:
        return 0.0, []
    label = "Blood Nova on using a Life Flask*"
    if uses_of is None:
        from builder.search.passive_models import flask_uses as uses_of
    life_uses, how = (uses_of(build) or {}).get("Life", (0.0, "no Life Flask read"))
    row = next(iter(build.call("useRates", indices=[spot[0]["index"]], actives=[spot[1]])["rates"] or []), None) or {}
    hit = number(row.get("AverageHit") or row.get("MainHand.AverageHit") or row.get("combinedDPS"))
    hit *= min(number(row.get("hitChanceUse") or row.get("HitChance") or 100.0), 100.0) / 100
    cooldown = number(row.get("cooldown")) or 4.0
    rate = min(number(life_uses), 1.0 / cooldown)
    if rate <= 0 or hit <= 0:
        return 0.0, [{"label": label, "value": "0", "confidence": "MEDIUM",
                      "basis": f"it fires on using a Life Flask: {how} ({life_uses:.3f} uses/s), PoB's nova hit "
                               f"{hit:,.1f}: 0",
                      "play": "Use your Life Flask on the boss to set off Blood Nova: without flask uses, no nova"}]
    dps = round(rate * hit, 2)
    life = number(build.call("stats", fields=["Life"]).get("Life"))
    lost, life = mana_curve.share_taken(build, rate * BLOOD_NOVA_LIFE_PCT / 100, life)
    if lost > 0:
        old, old_how = tuple(getattr(build, "sacrifice_life", None) or (0.0, ""))[:2]
        part = (f"Blood Nova on Life Flask use {BLOOD_NOVA_LIFE_PCT:g}% of current Life x {rate:.3f}/s, at {life:,.0f} Life = "
                f"{lost:,.1f}/s")
        build.sacrifice_life = (number(old) + lost, f"{old_how}; {part}" if old_how else part)
    own = (build.main_group() if callable(getattr(build, "main_group", None)) else None) or {}
    if own.get("index") == spot[0]["index"] and (own.get("mainActiveSkill") or 1) == spot[1]:  # (FIX2, U357: PoB's own entry has it)
        return 0.0, [{"label": label, "value": f"{rate:.3f} novas/s", "confidence": "MEDIUM-LOW",
                      "basis": f"the main skill itself, set off by your Life Flask ({life_uses:.3f} uses/s: {how}); its damage is the "
                               "main skill's"}]
    return dps, [{"label": label, "value": f"+{dps:,.1f} DPS", "confidence": "MEDIUM-LOW",
                  "basis": (f"{rate:.3f} novas/s = min(Life Flask uses {life_uses:.3f}/s ({how}), one each {cooldown:g} s "
                            f"cooldown) x {hit:,.1f} a nova (PoB's; PoB itself doesn't count it); the boss taken within its "
                            f"2.5 m (LOW for a ranged build). It consumes {BLOOD_NOVA_LIFE_PCT:g}% of current Life each: "
                            f"{lost:,.1f} Life a second at full Life, in the Life-sacrifice cost. Not counted: its "
                            "Corrupted Blood (100% of the hit) and Blood Ground (UNDERCOUNT)"),
                  "play": (f"Use your Life Flask next to the boss at least every {cooldown:g} s: each use sets off a "
                           "Blood Nova, paid with a quarter of your current Life")}]


# Crushing Earth's Stages (R10 GEMR10; GEMR8's design, row 82; RESEARCH117 A1; an UNDERCOUNT: PoB scores 0 Stages). 1.0
# act_int.lua CrushingEarthPlayer (also Druidic Staff's implicit): Channel, GainsStages, castTime 1 s;
# crushing_earth_damage_+%_final_per_stage 80 ("Deals 80% more Damage per Stage"), crushing_earth_max_stages 4 (quality
# +0.1 a %; +1 per additional Projectile: "Modifiers to number of Projectiles instead apply to maximum Stages"),
# crushing_earth_area_of_effect_+%_final_per_stage 15, crushing_earth_stun_buildup_+%_final_per_stage 20,
# base_minimum_channel_time_ms 1500, crushing_earth_automatically_end_channelling_at_max_stats_after_x_ms 337,
# channel_start_duration_as_%_of_use_time 125. The skill has no statMap and PoB's SkillStatMap no crushing_earth entry
# (checked, GEMR8: grep crushing_earth over vendor PoB src and the overlay), so PoB scores one 0-Stage hit a use time
# (POE2T31062: 137.5 DPS at 0.646/s, time 1.548 s). No earlier reader of the Stages (checked: git grep -i "crushing.earth|
# crushing_earth" over gem-10 and the tips mech-r1 items-17 pbexport-8 roles-1 parse-3 fixup-2, 16 Dec: only Druidic
# Staff's implicit text, the uniques preview and models.energy_seconds' docstring).
# RESEARCH117 A1 (MEDIUM): one Stage per USE TIME T (the cast time over cast speed: PoB's own per-use time), the first
# at 1.25 T, release no earlier than 1.5 s, auto-release 0.337 s after the maximum: hold(s) = max((s + 0.25) T, 1.5 s)
# (+ 0.337 s at the maximum, A1's reading). Held to the count dealing the most a second, (1 + 0.8 s) / hold(s)
# over 0..max (the manager's ruling 16 Dec 14:17, memory channel-hold-per-skill: held "up to where more channelling stops
# paying", DPS first); rows either side: the maximum Stages and 1 Stage. As mods: the Stages' damage a hit as a Damage MORE (it reaches the hit's ailments and meets the boss's
# Armour as a bigger hit), the hold as a DPS MORE T / hold(s) (its hit_cut). LOW part, a row: whether the 1.25 T is to
# Stage 1 or a wind-up before it ((s + 1.25) T). Not counted (labelled): the 15% more Area a Stage (a larger impact on
# a boss already inside), the 20% more Stun buildup a Stage (UNDERCOUNT for Stun readers), additional Projectiles' extra
# maximum Stages (PoB overrides the count to 1: not read, an UNDERCOUNT where a build has them).
CRUSHING_EARTH = "Crushing Earth"
CRUSHING_ENTRY = "model-gemr10-crushing-earth-stages"
CRUSHING_MORE_STAT, CRUSHING_MAX_STAT = "crushing_earth_damage_+%_final_per_stage", "crushing_earth_max_stages"
CRUSHING_MIN_STAT = "base_minimum_channel_time_ms"
CRUSHING_AUTO_STAT = "crushing_earth_automatically_end_channelling_at_max_stats_after_x_ms"
CRUSHING_START_STAT = "channel_start_duration_as_%_of_use_time"
CRUSHING_DEFAULTS = {CRUSHING_MORE_STAT: 80.0, CRUSHING_MAX_STAT: 4.0, CRUSHING_MIN_STAT: 1500.0, CRUSHING_AUTO_STAT: 337.0,
                     CRUSHING_START_STAT: 125.0}  # (the 1.0 data's values, as fallbacks)


def crushing_hold(stages: int, per: float, top: int, minimum: float, auto: float, start: float,
                  windup: bool = False) -> float:
    """Seconds one Crushing Earth channel takes to `stages` (see above); `windup`: the 1.25 T read as before Stage 1."""
    reach = (stages + start + (1.0 if windup else 0.0) - 1.0) * per if stages > 0 else 0.0
    return max(reach, minimum) + (auto if stages >= top else 0.0)


def crushing_earth_plan(per: float, more: float, top: int, minimum: float, auto: float, start: float,
                        windup: bool = False, held: int | None = None) -> tuple[int, float]:
    """(Stages, damage a second over PoB's one 0-Stage hit each `per` s) at `held` Stages, else at the best count."""
    def value(s: int) -> float:
        return (1 + more * s) / crushing_hold(s, per, top, minimum, auto, start, windup)
    stages = held if held is not None else max(range(0, top + 1), key=lambda s: (value(s), s))
    return stages, value(stages) * per


def crushing_earth_for(assumptions, main, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Crushing Earth channelled to its best Stage count (see above), as the main skill."""
    from builder.search import models
    if (not rules10.on() or main is None or main.name != CRUSHING_EARTH or CRUSHING_ENTRY in forbidden
            or getattr(main, "triggered", False)):
        return [], []
    build = assumptions.build
    rows = (build.call("activeSkills", levelStats=[CRUSHING_EARTH]) or {}).get("skills") or []
    row = next((r for r in rows if r.get("name") == CRUSHING_EARTH and r.get("group") == getattr(main, "group", None)),
               next((r for r in rows if r.get("name") == CRUSHING_EARTH), {}))
    level = row.get("levelStats") or {}
    got = {k: number(level.get(k)) or d for k, d in CRUSHING_DEFAULTS.items()}
    more, top = got[CRUSHING_MORE_STAT] / 100, max(1, int(got[CRUSHING_MAX_STAT]))
    from builder.search import missing10  # (U75: a Stage for each extra Projectile; the Stages' area and Stun Buildup)

    own, top = top, missing10.crushing_top(top, number(row.get("projectilesAdded")))
    minimum, auto, start = got[CRUSHING_MIN_STAT] / 1000, got[CRUSHING_AUTO_STAT] / 1000, got[CRUSHING_START_STAT] / 100
    stats = build.call("stats", fields=["Time", "Speed"])
    per = number(stats.get("Time")) or (1 / number(stats.get("Speed")) if number(stats.get("Speed")) > 0 else 0.0)
    if per <= 0:
        return [], []
    stages, gain = crushing_earth_plan(per, more, top, minimum, auto, start)
    hold = crushing_hold(stages, per, top, minimum, auto, start)
    hit = 1 + more * stages
    time_part = per / hold
    mods = []
    if stages > 0:
        mods.append(models.raw_mod("Damage", "MORE", 100 * more * stages, CRUSHING_EARTH))
    if abs(time_part - 1) > 1e-9:
        mods.append(models.with_hit_cut(models.raw_mod("DPS", "MORE", 100 * (time_part - 1), CRUSHING_EARTH), time_part))
    bigger, bigger_how = missing10.crushing_stage_mods(CRUSHING_EARTH, stages)
    mods += bigger
    w_gain = crushing_earth_plan(per, more, top, minimum, auto, start, windup=True, held=stages)[1]
    top_gain = crushing_earth_plan(per, more, top, minimum, auto, start, held=top)[1]
    one_gain = crushing_earth_plan(per, more, top, minimum, auto, start, held=1)[1]
    return mods, [{
        "label": f"{CRUSHING_EARTH}: {stages} Stage{'s' if stages != 1 else ''} a channel*",
        "value": f"x{gain:.3f}", "confidence": "MEDIUM", "entry": CRUSHING_ENTRY,
        "basis": (f"PoB scores one 0-Stage hit each {per:.2f} s use time (no Stage stat mapped). The game: {more * 100:g}% "
                  f"more Damage a Stage, up to {top}; RESEARCH117 A1 (MEDIUM): one Stage a use time, the first at "
                  f"{start:g}x, release no earlier than {minimum:g} s, auto-release {auto:g} s after the maximum. Held "
                  f"to {stages} of {top} Stages, the most damage a second: x{hit:.2f} a hit over a {hold:.2f} s channel "
                  f"= x{gain:.3f} (rows: held to the maximum {top}, x{top_gain:.3f}; released at 1 Stage, "
                  f"x{one_gain:.3f}; the {start:g}x read as a wind-up before Stage 1, x{w_gain:.3f}, LOW). "
                  f"{bigger_how}. Maximum Stages: {own}"
                  + (f" + {top - own} for the build's extra Projectiles" if top > own else "")),
        "play": crushing_play(stages, top, per, gain, top_gain, one_gain)}]


def crushing_play(stages: int, top: int, per: float, gain: float, top_gain: float, one_gain: float) -> str:
    """Crushing Earth's play line: the hold, and the max-Stages / 1-Stage rows against it."""
    line = f"Channel {CRUSHING_EARTH} to {stages} Stage{'s' if stages != 1 else ''} and release"
    if stages == top:
        line += " (its maximum)"
    else:
        line += (f" (short of its maximum {top}: past {stages} the longer channel stops paying at a {per:.2f} s use time; "
                 f"held to {top}: x{top_gain / gain:.2f} as much a second, a bigger hit with more Stun)")
    if stages != 1:
        line += f". Released at 1 Stage: x{one_gain / gain:.2f} as much a second"
    return line + "."


# Explosive Retreat (R10 GEMR10; stub_damage_unread_10 row 90; an OVERCOUNT in PoB's Full DPS). 1.0 sup_dex.lua
# SupportExplosiveRetreatPlayer (requires GrantsStealth): "Supports Skills which can put you into Stealth, causing them to
# drop a Detonating bomb Projectile at your feet when they do" (support_trigger_destructive_escape_on_entering_stealth).
# act_dex.lua TriggeredExplosiveRetreatPlayer "Escape Bomb" (hidden Attack, Area, Projectile, Detonator, DetonatesAfterTime,
# DoesNotBreakStealth): baseMultiplier 1.81 at level 20, base_skill_detonation_time 2000, area radius 1.5 m (secondary
# 3 m), 50% of Physical converted to Fire, projectile speed -50% (dropped, not thrown at the target). The skills that
# GrantsStealth in the 1.0 data: Shroud, Duplicity (gems) and Bloodstalker, Shadowstep, Curtain Call, Into the Shadows
# (other.lua, ascendancy-granted) (checked: grep "GrantsStealth] = true" over the overlay's Skills). No earlier reader of
# the support or its bomb (checked: git grep -i "explosive.retreat|destructive_escape|escape.bomb|ExplosiveRetreat" over
# gem-10 and the tips mech-r1 items-17 pbexport-8 roles-1 parse-3 fixup-2, 16 Dec: only preview/supports_gem2.json's
# "WAITS-1.0-DATA" name row).
# Model (no flat rate: the build's own Stealth entries): bombs a second = the supported skill's Stealth entries (Shroud at
# its use rate, conditions.skill_use_rate; Duplicity at its triggers, preview/duplicity.duplicity_rate: pressed AND the
# boss's next landing Hit); each bomb lands at your feet and detonates 2 s later: it hits the boss when the boss is
# within its radius of you (PoB's enemyDistance against the bomb's radius + the boss's hit radius; LOW: you may have moved
# off as you retreat, and the boss may close in) and is still there after the fuse (bosses.still_there). Its hit: PoB's
# own row of Escape Bomb (AverageHit, else MainHand.AverageHit, x hit chance). Not read (labelled): the 3 m secondary
# radius (taken: the 1.5 m one, the cautious reading; the 3 m one is a row).
# (R10 GEMR11, an UNDERCOUNT before) the granted Stealth skills carrying the support are read too, each at its own Stealth
# entries: Bloodstalker ("entering Stealth"; Assassin's First Blood) and Shadowstep (Nightwalker's granted dodge-roll Spell;
# its text names no Stealth, its types GrantsStealth + TicksCooldownInStealth) at their PoB use rates (pressed, their own
# cooldowns: conditions.skill_use_rate, as Shroud); Into the Shadows ("Triggered when you are Hit, causing you to enter
# Stealth") at the boss's landing Hits capped by its cooldown (assassin.into_shadows_rate); Curtain Call (Fidelio:
# "Triggers when your Marks activate to ... grant you Stealth", cooldown 0.5 s) at the build's Mark Activations
# (models.glory_mark_rate: the first Mark, models.mark_activations) capped by its cooldown over the build's Cooldown
# Recovery (infiltrator.recovery_ratio). The six granters (checked: grep "GrantsStealth] = true" over the 27404403
# overlay's Skills: Shroud, Duplicity in act_dex; Bloodstalker, Shadowstep, Curtain Call, Into the Shadows in other.lua;
# poe2db /us/Explosive_Retreat "Supported Gem /6" lists the same six, 16 Dec).
# Real PoB (POE2T31085, Viper Strike + Shroud): PoB adds Escape Bomb to Full DPS at +35.2 (its own rate, not Shroud's
# 0.099 entries a second): an OVERCOUNT, cut here (owned_entry_cuts; POE2T31086); at the 2 m melee distance the boss
# (0.3 m hit radius) is outside the 1.5 m bomb: 0 (the 3 m row reaches it).
EXPLOSIVE_RETREAT = "Explosive Retreat"
ESCAPE_BOMB = "Escape Bomb"
ESCAPE_BOMB_FUSE = 2.0  # (base_skill_detonation_time 2000)
STEALTH_GRANTERS = ("Shroud", "Duplicity", "Bloodstalker", "Shadowstep", "Curtain Call", "Into the Shadows",
                    "Into The Shadows")
CURTAIN_CALL_COOLDOWN = 0.5  # (CurtainCallPlayer: cooldown 0.5 at every level; poe2db "Cooldown Time: 0.50 s")


def stealth_entry_rate(build, group: dict, granter: str, stats: dict) -> tuple[float, str]:
    """(Stealth entries a second from `granter` in `group`, how): see the Explosive Retreat block above."""
    from builder.search import conditions, models
    if granter == "Duplicity":
        from builder.preview import duplicity as dup
        read = {**build.call("stats", fields=list(dict.fromkeys([*models.MODEL_FIELDS, *dup.FIELDS]))), **stats,
                "_boss": getattr(getattr(build.ctx, "request", None), "boss", None)}
        entries, detail = dup.duplicity_rate(build, read)
        return entries, (f"Duplicity {entries:.3f}/s (pressed {detail.get('pressed', 0.0):.3f}/s, then the boss's next "
                         "landing Hit)")
    if granter.lower() == "into the shadows":
        from builder.preview import assassin
        entries, hit_how, recovery = assassin.into_shadows_rate(build, stats)
        return entries, (f"Into the Shadows {entries:.3f}/s (the boss's landing Hits: {hit_how or 'not allocated'}; at "
                         f"most one a {assassin.INTO_THE_SHADOWS_COOLDOWN / recovery:.2f} s cooldown)")
    if granter == "Curtain Call":
        from builder.preview.infiltrator import recovery_ratio
        raw = build.call("activeSkills")["skills"]
        skills = [models.Skill.of(s) for s in raw if not s.get("disabled")]
        marks, mark = models.glory_mark_rate(skills, models.at_paid_share(build, stats))
        recovery = recovery_ratio(build, [g for g in build.groups() if g.get("enabled") is not False])[0]
        cap = recovery / CURTAIN_CALL_COOLDOWN
        entries = min(marks, cap)
        return entries, (f"Curtain Call {entries:.3f}/s (on each Mark Activation: {mark or 'no Mark'} {marks:.3f}/s; at "
                         f"most {cap:.2f}/s, its {CURTAIN_CALL_COOLDOWN:g} s cooldown)")
    rows = build.call("useRates", indices=[group["index"]])["rates"]
    row = next((r for r in rows if r.get("name") == granter), None)
    entries, why, _ = conditions.skill_use_rate(row, models.press_choices(build)) if row else (0.0, "no rate", True)
    return entries, f"{granter} {entries:.3f}/s ({why})"


def escape_bomb_reach(distance: float, radius: float, boss_radius: float) -> float:
    """1 when the boss (its centre `distance` m away, `boss_radius` m wide) overlaps the bomb's `radius` m at your feet."""
    return 1.0 if distance - boss_radius <= radius + 1e-9 else 0.0


def explosive_retreat(build, stats: dict) -> tuple[float, list[dict], bool]:
    """(added DPS, notes, held) for Explosive Retreat on the build's Stealth skills (see above)."""
    if not rules10.on() or not callable(getattr(build, "groups", None)):
        return 0.0, [], False
    from builder.search import bosses, conditions, models
    total, notes, held = 0.0, [], False
    for group in build.groups():
        if not group.get("enabled", True) or not any(
                g.get("name") == EXPLOSIVE_RETREAT and g.get("enabled", True) for g in group.get("gems") or []):
            continue
        held = True
        names = [s.get("name") for s in group.get("skills") or []]
        label = f"{EXPLOSIVE_RETREAT}: Escape Bombs on entering Stealth*"
        granter = next((n for n in names if n in STEALTH_GRANTERS), None)
        spot = names.index(ESCAPE_BOMB) + 1 if ESCAPE_BOMB in names else None
        if granter is None or spot is None:
            notes.append({"label": label, "value": "0", "confidence": "LOW",
                          "basis": (f"the group holds no Stealth skill ({', '.join(STEALTH_GRANTERS[:6])}; its names: "
                                    f"{', '.join(str(n) for n in names)}) or PoB lists no Escape Bomb: no Stealth entry "
                                    "read (the support fires only from the skill it is socketed in: RESEARCH120 B15)")})
            continue
        entries, how = stealth_entry_rate(build, group, granter, stats)
        bomb = next(iter(build.call("useRates", indices=[group["index"]], actives=[spot])["rates"] or []), None) or {}
        hit = number(bomb.get("AverageHit") or bomb.get("MainHand.AverageHit") or bomb.get("combinedDPS"))
        hit *= min(number(bomb.get("hitChanceUse") or bomb.get("HitChance") or 100.0), 100.0) / 100
        radius = number(bomb.get("areaRadius") or bomb.get("AreaOfEffectRadius")) / 10 or 1.5
        boss_r, boss_how = bosses.hit_radius(stats)
        given = number(build.call("getConfig")["input"].get("enemyDistance")) / 10
        distance = given or conditions.RANGED_DISTANCE
        reach = escape_bomb_reach(distance, radius, boss_r)
        still, still_how = bosses.still_there(stats, radius, ESCAPE_BOMB_FUSE) if reach > 0 else (0.0, "")
        dps = round(entries * hit * reach * still, 2)
        wide = 2 * radius  # (active_skill_base_secondary_area_of_effect_radius 30: twice the 15)
        wide_dps = (entries * hit * bosses.still_there(stats, wide, ESCAPE_BOMB_FUSE)[0]
                    if escape_bomb_reach(distance, wide, boss_r) > 0 else 0.0)
        total += dps
        notes.append({
            "label": label, "value": f"+{dps:,.1f} DPS", "confidence": "LOW",
            "basis": (f"one bomb a Stealth entry: {how} x {hit:,.1f} a bomb (PoB's {ESCAPE_BOMB}) x "
                      + (f"the boss within its {radius:.1f} m at your feet (you {distance:g} m from it, its hit radius "
                         f"{boss_r:g} m: {boss_how}) x still there after the {ESCAPE_BOMB_FUSE:g} s fuse {still:.0%} "
                         f"({still_how})" if reach > 0 else
                         f"0: the boss {distance:g} m away is outside its {radius:.1f} m at your feet (hit radius "
                         f"{boss_r:g} m)")
                      + f"; LOW: you may move off as you retreat. Row: its {wide:.1f} m secondary radius as the blast, "
                      f"+{wide_dps:,.1f} DPS. PoB's own entry (at its own rate) taken out of Full DPS"),
            "play": (f"Enter Stealth with {granter} next to the boss: each entry drops an Escape Bomb that explodes 2 s "
                     "later (without Stealth entries, or from range, no bomb lands)")})
    return total, notes, held


# Greatwolf's Bane (R10 GEMR11; stub_damage_unread_10 row 91; an OVERCOUNT in PoB's Full DPS). 1.0 sup_str.lua
# SupportSevirasWrathPlayer (requires GeneratesCharges): "Generating an Endurance Charge with Supported Skills provides a
# Buff that causes your next Attacks to Trigger Bloodmoon Beams" (support_on_endurance_charge_gain_next_X_attacks_trigger_
# seviras_wrath_beam_on_use 1: the next 1 Attack). act_str.lua TriggeredSevirasWrathBeamPlayer "Bloodmoon Beam" (Attack,
# Area, cooldown 2 s, baseMultiplier 2.17 at 20, 0.95 s delay, 1.6 m impact, inflict_%_of_damage_as_corrupted_blood_on_hit
# 100); poe2db Bloodmoon_Beam / Greatwolfs_Bane (16 Dec): "Calls down a Bloodmoon Beam on a target and up to (4-5) other
# targets, all within 6 metres of you": on a lone boss ONE beam a trigger (the others need adds).
# Real PoB (POE2T31089, Boneshatter): PoB adds Bloodmoon Beam to Full DPS at its own rate, 24.93 -> 45.08: cut here
# (owned_entry_cuts) while the support is held; this model scores it instead.
# The supported skill's Endurance gains (no flat rate; the build's own events): an EVENT is one gain, whatever the
# number of charges (a Unique's 3 from Boneshatter are one gain). Among the GeneratesCharges skills only Boneshatter
# (Heavy Stun) and Magma Barrier (a Block) gain Endurance by their own text; the supports that add GeneratesCharges and
# give Endurance: Enduring Impact I / II (Heavy Stun), Armour Break I-III / Break Endurance (Full Break), Perfected
# Endurance (a Perfectly Timed hit) (checked: every GeneratesCharges skill's stats and description in the 27404403
# overlay; every support whose addSkillTypes holds GeneratesCharges; poe2db's "Supported Gem /20" list, 16 Dec).
# Read on the MAIN skill's group: Heavy Stuns when the skill is Boneshatter or the group holds Enduring Impact (a
# STUN_SETS main, Boneshatter: its own hits build no stun, so the boss is Primed by the build's other skills,
# Assumptions.stun_primers, read as models.stun_set_model reads it: stun_set_heavy_rate; else models.heavy_stun_rate on
# the build's published stun inputs); Full Breaks (stats["_full_break_rate"]) with a Break support; Perfected Endurance's uses. Summed
# (an upper bound where two land on one hit). Triggers = min(events, 1 / the beam's cooldown, the main's attacks a second)
# (LOW: whether a buff gained during the cooldown waits for it is unwritten: the cap reading). Not read (labelled,
# UNDERCOUNT where used): a side group's gains (Magma Barrier's Blocks; a side skill's Stuns share the boss's one bar),
# another attack skill using the buff, an Endurance gain from passives / items while using the skill (RESEARCH open:
# whether those count as "with Supported Skills").
# Damage: PoB's Bloodmoon Beam row (AverageHit x hit chance) a trigger; its Corrupted Blood (100% of the damage dealt)
# into the boss's ONE pool beside the build's other sources (models.corrupted_blood_extra, as bloodbarrier_10).
GREATWOLFS_BANE = "Greatwolf's Bane"
BLOODMOON_BEAM = "Bloodmoon Beam"
BLOODMOON_COOLDOWN = 2.0  # (TriggeredSevirasWrathBeamPlayer: cooldown 2 at every level)
BLOODMOON_CB_PCT = 100.0  # (inflict_%_of_damage_as_corrupted_blood_on_hit 100)
GB_STUN_SUPPORTS = ("Enduring Impact I", "Enduring Impact II")
GB_BREAK_SUPPORTS = ("Armour Break", "Armour Break I", "Armour Break II", "Armour Break III", "Break Endurance")


def bloodmoon_triggers(events: float, cooldown: float, attacks: float) -> float:
    """Bloodmoon Beam triggers a second: each Endurance gain arms the next Attack, at most one a cooldown."""
    if events <= 0 or attacks <= 0 or cooldown <= 0:
        return 0.0
    return min(events, 1.0 / cooldown, attacks)


def stun_set_heavy_rate(stats: dict, primed: float) -> tuple[float, str]:
    """(Heavy Stuns a second, how) of a STUN_SETS main skill (Boneshatter, Wing Blast: its own hits build no stun; the
    boss is Primed by the build's other skills, `primed` = Assumptions.stun_primers' buildup a second): the same call
    as models.stun_set_model's, so the beams and the Shockwave read one stun rate."""
    from builder.search import models
    if primed <= 0:
        return 0.0, "no other skill Primes the boss for Stun (its own hits build none)"
    flat = {f"{t}{k}Average": 0.0 for t in models.DAMAGE_TYPES for k in ("Hit", "Crit")}
    return models.heavy_stun_rate({**stats, **flat, "_main_share": None, "_buildup_others": {}, models.OWN_STUN_ZERO: False,
                                   "PhysicalHitAverage": 1.0, "Speed": 1.0, "HitChance": 100, "CritChance": 0,
                                   "HeavyStunBuildupAvg": primed / models.PRIMED_STUN_UNIQUE})


def greatwolfs_bane(build, main, stats: dict, texts: list[str] | None = None,
                    other_inflict: float = 0.0, primers=None) -> tuple[float, list[dict], bool]:
    """(added DPS, notes, held) for Greatwolf's Bane (see above). `primers`: Assumptions.stun_primers (a STUN_SETS
    main's Heavy Stuns come from the other skills' buildup)."""
    if not rules10.on() or not callable(getattr(build, "groups", None)):
        return 0.0, [], False
    from builder.search import bosses, conditions as conditions_mod, models
    held, total, notes = False, 0.0, []
    mg = build.main_group() if callable(getattr(build, "main_group", None)) else None
    main_index = (mg or {}).get("index")
    for group in build.groups():
        gems = [g.get("name") for g in group.get("gems") or [] if g.get("enabled", True)]
        if not group.get("enabled", True) or GREATWOLFS_BANE not in gems:
            continue
        held = True
        label = f"{GREATWOLFS_BANE}: Bloodmoon Beams on Endurance gains*"
        names = [s.get("name") for s in group.get("skills") or []]
        if group.get("index") != main_index or main is None:
            notes.append({"label": label, "value": "0", "confidence": "LOW", "basis": (
                f"on a side group ({', '.join(str(n) for n in names)}): its Endurance gains aren't read here (Magma "
                "Barrier's Blocks; a side skill's Stuns share the boss's one bar): 0, an UNDERCOUNT where it gains")})
            continue
        events, parts = 0.0, []
        if main.name == "Boneshatter" or any(n in gems for n in GB_STUN_SUPPORTS):
            if main.name in models.STUN_SETS and primers is not None:  # (POE2T31092 / 31093: its own hits build none)
                primed, primed_how = primers(main_index)
                stuns, how = stun_set_heavy_rate(stats, primed)
                how = f"{primed_how}; {how}"
            else:
                try:  # (the build's published stun inputs: Primed for Stun, Daze; models.dazed_stats)
                    stuns, how = models.heavy_stun_rate({**stats, **models.dazed_stats(build)})
                except Exception:  # (a bare test build without getConfig)
                    stuns, how = models.heavy_stun_rate(stats)
            events += stuns
            parts.append(f"Heavy Stuns {stuns:.3f}/s ({how})")
        if any(n in gems for n in GB_BREAK_SUPPORTS):
            breaks = number(stats.get("_full_break_rate"))
            events += breaks
            parts.append(f"Full Breaks {breaks:.3f}/s")
        if "Perfected Endurance" in gems:
            uses = number((stats.get("_perfected_endurance") or (0.0,))[0])
            events += uses
            parts.append(f"Perfectly Timed hits {uses:.3f}/s (every use Perfectly Timed: an upper bound)")
        spot = names.index(BLOODMOON_BEAM) + 1 if BLOODMOON_BEAM in names else None
        beam = (next(iter(build.call("useRates", indices=[group["index"]], actives=[spot])["rates"] or []), None) or {}
                if spot else {})
        cooldown = number(beam.get("cooldown")) or BLOODMOON_COOLDOWN
        hit = number(beam.get("AverageHit") or beam.get("MainHand.AverageHit"))
        hit *= min(number(beam.get("hitChanceUse") or beam.get("HitChance") or 100.0), 100.0) / 100
        if hit <= 0:  # (POE2T31091: PoB's row gives no AverageHit, only TotalDPS at one beam a cooldown)
            hit = number(beam.get("TotalDPS")) * cooldown
        attacks = number(stats.get("Speed")) if main.attack else 0.0
        rate = bloodmoon_triggers(events, cooldown, attacks)
        if rate <= 0 or hit <= 0:
            why = ("no Endurance Charge gained with the supported skill" if events <= 0 else
                   f"{main.name} isn't an Attack (another attack's use of the buff isn't read)" if attacks <= 0 else
                   "PoB lists no Bloodmoon Beam hit")
            notes.append({"label": label, "value": "0", "confidence": "MEDIUM", "basis": (
                f"{why} ({'; '.join(parts) or 'no gain source on the skill or its supports'}): 0"), "play": (
                f"{GREATWOLFS_BANE} needs Endurance Charges gained by the skill it supports (Boneshatter's Heavy Stuns, "
                "Enduring Impact, Break Endurance, Perfected Endurance)")})
            continue
        dps = rate * hit
        inflict = rate * hit * BLOODMOON_CB_PCT / 100
        cb, cb_how = 0.0, "no Corrupted Blood pool read"
        try:
            boss = bosses.of(stats)
            pool, part = conditions_mod.boss_pool(boss.name), bosses.life_share_of_pool(boss.name)
            full = models.blood_damage(stats)  # (FIX3, U505)
            k = 1 + models.anaemia_10(texts or [], stats)[0] / 100
            both, cb_how = models.corrupted_blood_extra(other_inflict + inflict, full, pool * part, pool * (1 - part), k)
            alone = (models.corrupted_blood_extra(other_inflict, full, pool * part, pool * (1 - part), k)[0]
                     if other_inflict > 0 else 0.0)
            cb = max(both - alone, 0.0)
        except Exception as exc:  # (no boss preset in a bare test build)
            cb_how = f"no boss pool ({type(exc).__name__})"
        total += dps + cb
        notes.append({
            "label": label, "value": f"+{dps + cb:,.1f} DPS", "confidence": "MEDIUM-LOW", "cb_inflict": inflict,
            "basis": (f"each Endurance gain of {main.name} arms its next Attack: {'; '.join(parts)} = {events:.3f}/s, "
                      f"at most one a {cooldown:g} s cooldown and one an Attack ({attacks:.2f}/s): {rate:.3f} triggers/s "
                      f"x one beam on a lone boss (the other 4-5 need adds) x {hit:,.1f} (PoB's {BLOODMOON_BEAM}) = "
                      f"+{dps:,.1f}; its Corrupted Blood (100% of the damage) into the boss's one pool: +{cb:,.1f} "
                      f"({cb_how}). PoB's own {BLOODMOON_BEAM} entry (at its own rate) taken out of Full DPS. Not read: "
                      "gains from passives / items while using the skill (UNVERIFIED whether they count)"),
            "play": (f"Gain Endurance Charges with {main.name} (without {GREATWOLFS_BANE}: {dps + cb:,.1f} DPS less); "
                     f"a beam falls on the boss after ~1 s")})
    return total, notes, held


# Slicing Winds (R10 GEMR11; stub_damage_unread_10 row 98; an UNDERCOUNT: PoB adds nothing to the Sword Attacks). 1.0
# act_str.lua SlicingWindsPlayer: "Consume all Frenzy Charges to envelop your Sword with wind, adding Physical damage,
# causing your Sword Attacks to apply Wind Blades, and adding a Physical wind wave to your Sword Attacks. Reusing this
# Skill while the Buff is active adds to the Buff's duration and damage." (requires 1 Frenzy Charge; One / Two Hand
# Swords); poe2db Slicing_Winds (16 Dec): "Buff duration is 6 seconds per Frenzy Charge consumed", "Buff grants (1-2) to
# (1-4) Added Sword Attack Physical damage per Frenzy Charge Consumed, up to your maximum Frenzy Charges"
# (skill_charged_sword_buff_minimum / maximum_physical_damage; charged_sword_buff_duration_per_stack_ms 6000); its wind
# wave SlicingWindsShockwavePlayer "Wind Wave" (Attack, 66% at 20, 4 m wave). Readers searched first (git grep slicing /
# charged_sword over gem-10 and 6 tips): mech-r1's mechr1.py reads its Wind Blade stat and names "its buff uptime is not
# read here: an UNDERCOUNT"; nothing reads the buff. Real PoB (POE2T31095, Sword Slash + a Slicing Winds group): PoB
# scores Wind Wave as a stand-alone skill (+16.5 Full DPS at its own rate), which the score already leaves out (scored
# 232.27 in both arms); the added damage and the waves on Sword Attacks: nothing.
# Model (the build's own rates; none: 0): c = Frenzy Charges it consumes a second (the charge model's consume-all split,
# conditions.CONSUMES_ALL["Frenzy"], published as build.consume_all; the other consumers first), p its uses a second,
# k = c / p charges a use; each charge buys D = 6 s x its duration modifier: uptime = min(1, c x D).
# (GEMR19, RESEARCH120 B2, MEDIUM-HIGH; an UNDERCOUNT fixed) ONE buff: BuffDefinitions 'charged_sword' is one counted buff
# (ShowCount, MergeMode 13); the skill text "Reusing this Skill while the Buff is active adds to the Buff's duration and
# damage"; the stat "per Frenzy Charge Consumed, up to your maximum Frenzy Charges". So the damage of every charge
# consumed stays until the WHOLE buff ends, capped at the maximum: when c x D >= 1 each use's k x D outlasts the gap to
# the next use, the buff never ends and holds the maximum (its first uses' ramp not read); else each use starts a fresh
# buff of min(k, max) stacks lasting k x D: stacks on average = uptime x min(k, max). Row: a72ab0c10's old reading, each
# charge's damage for its own 6 s, min(max, c x D). Added: the main skill's Physical by (min, max) x stacks when it is a
# Sword Attack. Waves: one a main-skill use while the buff is up, PoB's Wind Wave hit (AverageHit, else TotalDPS / its
# Speed) x hit chance; LOW: the wave taken to reach the boss (a 4 m wave from a melee swing). Not read: its Wind Blades
# (mech-r1's), the added damage on other Sword Attack groups.
SLICING_WINDS = "Slicing Winds"
WIND_WAVE = "Wind Wave"
SW_SECONDS = 6.0  # (charged_sword_buff_duration_per_stack_ms 6000)
SW_ADDED_20 = (2.0, 4.0)  # (level 20: skill_charged_sword_buff_minimum / maximum_physical_damage; poe2db "(1-2) to (1-4)")
SW_MIN_STAT, SW_MAX_STAT = "skill_charged_sword_buff_minimum_physical_damage", "skill_charged_sword_buff_maximum_physical_damage"


def slicing_winds_shape(charges: float, seconds: float, most: float, presses: float = 0.0
                        ) -> tuple[float, float, float]:
    """(uptime, stacks on average (GEMR19: ONE buff, RESEARCH120 B2), stacks on average under the old own-6-s reading
    (the row)) from `charges` consumed a second over `presses` uses a second, `seconds` a charge buys and the `most`
    Frenzy Charges counted. No presses known: one charge a use."""
    charges, seconds, most = max(number(charges), 0.0), max(number(seconds), 0.0), max(number(most), 1.0)
    presses = max(number(presses), 0.0)
    up = min(1.0, charges * seconds)
    if up <= 0:
        return 0.0, 0.0, 0.0
    per = charges / presses if presses > 0 else 1.0
    stacks = most if charges * seconds >= 1.0 else up * min(most, max(per, 1.0))
    return up, stacks, min(most, charges * seconds)


def sword_attack(build, main) -> bool:
    """(GEMR12, MECHR8's NIT in GEM13.txt) Whether the main skill is an Attack and the main hand (Weapon 1) holds a Sword
    (its item type); False when unknown. The same rule as mech-r1's mechr1.is_sword_attack (import that one once mech-r1
    is merged: one gate)."""
    if main is None or not getattr(main, "attack", False):
        return False
    equipped = getattr(build, "equipped", None) or {}
    item = equipped.get("Weapon 1") if isinstance(equipped, dict) else None
    return "sword" in str(getattr(item, "type", "") or "").lower()


def wind_wave_hit(row: dict | None) -> float:
    """(GEMR33; ROLES7 / MECHR41's report, an UNDERCOUNT) A Wind Wave's damage a wave from its group's useRates row, after
    hit chance. The bridge's row for this granted skill (POE2T33136) carries MainHand.AverageHit, a lowercase `speed` and
    TotalDPS, but no AverageHit or `Speed`, so the old read (AverageHit, else TotalDPS / Speed) gave 0 while PoB listed
    Wind Wave at 16.5 DPS. Read: AverageHit, else MainHand.AverageHit, x hit chance; else TotalDPS / speed (already after
    hit chance: not cut again, as the old fallback did)."""
    row = row or {}
    hit = number(row.get("AverageHit")) or number(row.get("MainHand.AverageHit"))
    if hit > 0:
        return hit * min(number(row.get("hitChanceUse") or row.get("HitChance") or 100.0), 100.0) / 100
    speed = number(row.get("Speed")) or number(row.get("speed"))
    return number(row.get("TotalDPS") or row.get("totalDPS")) / speed if speed > 0 else 0.0


def slicing_winds(build, main, stats: dict) -> tuple[list[dict], float, list[dict]]:
    """(mods, wave DPS, notes) for Slicing Winds (see above). (GEMR12, MECHR8's ask) Publishes its uptime as
    build.slicing_winds_up (0..1; 0 on every early return) for mech-r1's Wind Blade reader; the buff reaches "your Sword
    Attacks" only (sword_attack)."""
    if build is not None:
        try:
            build.slicing_winds_up = 0.0
        except Exception:  # (a frozen test double)
            pass
    if not rules10.on() or main is None or not callable(getattr(build, "groups", None)):
        return [], 0.0, []
    from builder.search import models
    group = next((g for g in build.groups() if g.get("enabled", True)
                  and any(x.get("name") == SLICING_WINDS and x.get("enabled", True) for x in g.get("gems") or [])), None)
    if group is None:
        return [], 0.0, []
    label = f"{SLICING_WINDS}: its Sword buff and wind waves*"
    spent = ((getattr(build, "consume_all", None) or {}).get("Frenzy") or {}).get(SLICING_WINDS)
    charges = number(spent[0]) if spent else 0.0
    sword = sword_attack(build, main)
    if charges <= 0 or not sword:
        return [], 0.0, [{"label": label, "value": "0", "confidence": "MEDIUM", "basis": (
            f"{main.name} isn't a Sword Attack (an Attack with a Sword in the main hand; the buff is \"your Sword "
            f"Attacks\")" if not sword else
            "no Frenzy Charge reaches it (it needs at least one to use; the build's Frenzy sources: none, or spent "
            "elsewhere first)") + ": 0", "play": (f"Feed {SLICING_WINDS} Frenzy Charges: each buys 6 s of added Sword "
                                                  "damage and wind waves")}]
    rows = build.call("useRates", indices=[group["index"]])["rates"] or []
    row = next((r for r in rows if r.get("name") == SLICING_WINDS), {}) or {}
    seconds = SW_SECONDS * (number(row.get("durationMod")) or 1.0)
    most = number(stats.get("FrenzyChargesMax")) or number(
        build.call("stats", fields=["FrenzyChargesMax"]).get("FrenzyChargesMax")) or 1.0
    presses = number(spent[1]) if len(spent) > 1 else 0.0
    up, stacks, kept = slicing_winds_shape(charges, seconds, most, presses)
    build.slicing_winds_up = up  # (MECHR8: mech-r1's Wind Blades read the one uptime)
    lo, hi = SW_ADDED_20
    try:
        info = next((s for s in build.call("activeSkills", levelStats=[SLICING_WINDS])["skills"]
                     if s.get("name") == SLICING_WINDS and not s.get("disabled")), {}) or {}
        lvl = info.get("levelStats") or {}
        lo, hi = number(lvl.get(SW_MIN_STAT)) or lo, number(lvl.get(SW_MAX_STAT)) or hi
    except Exception:
        pass
    mods = [models.raw_mod("PhysicalMin", "BASE", round(lo * stacks, 2), main.name, tag="GEMR11SlicingWinds",
                           keywords=["Attack"]),
            models.raw_mod("PhysicalMax", "BASE", round(hi * stacks, 2), main.name, tag="GEMR11SlicingWinds",
                           keywords=["Attack"])]
    names = [s.get("name") for s in group.get("skills") or []]
    wave_hit = 0.0
    if WIND_WAVE in names:
        wave = next(iter(build.call("useRates", indices=[group["index"]], actives=[names.index(WIND_WAVE) + 1])["rates"]
                         or []), None) or {}
        wave_hit = wind_wave_hit(wave)
    uses = number(stats.get("Speed")) * models.number(stats.get("_main_share") or 1.0)
    wave_dps = round(uses * up * wave_hit, 2)
    return mods, wave_dps, [{
        "label": label, "value": f"+{lo * stacks:.1f}-{hi * stacks:.1f} added, +{wave_dps:,.1f} DPS of waves",
        "confidence": "MEDIUM-LOW",
        "basis": (f"{charges:.3f} Frenzy Charges consumed a second ({spent[2] if len(spent) > 2 else 'consume-all'}) x "
                  f"{seconds:.1f} s each over {presses:.3f} uses/s: up {up:.0%}; ONE buff (RESEARCH120 B2, MEDIUM-HIGH: "
                  f"a reuse adds to its duration and damage, every charge's damage kept until it ends, at most {most:g}): "
                  f"{stacks:.2f} stacks on average x {lo:g}-{hi:g} added Physical on {main.name}"
                  f"{' (never ends: held at the maximum; its first uses ramp, not read)' if charges * seconds >= 1 else ''}"
                  f"; a wind wave each use while up ({uses:.2f}/s x {up:.0%} x "
                  f"{wave_hit:,.1f} a wave, PoB's {WIND_WAVE}; LOW: the wave reaches the boss). Row: the old reading, "
                  f"each charge's damage for its own {seconds:.1f} s: {kept:.2f} stacks: +{lo * kept:.1f}-{hi * kept:.1f}. "
                  "Not read: its Wind Blades (mech-r1's)"),
        "play": (f"Cast {SLICING_WINDS} with your Frenzy Charges and keep it up (without it: no added damage, no waves)")}]


# --- Sand Stance's Heavy Stun route (GEMR12, 16 Dec; row "Sword Slash 99/100": how a build enters Sand Stance) ------------
# Sword Slash fires its "sand disk from Sand Stance" (overlay other.lua Melee1HSwordPlayer & co.; mech-r1's
# mechr1.STANCE_VARIANTS scores it from r10_models10.stance_entries' Sand entries). The 1.0 ways in (checked: KeywordPopups
# ReadyStance / SandIngrained; every 27404403 stat id holding sand_stance / coated_in_sand / sand_ingrained / readied, their
# stat-set, Mods, PassiveSkills and BuffDefinitions rows; the overlay's skill descriptions naming Sand Stance):
# - Sand Scour ("Sand Stance instead if an enemy was Heavy Stunned or a Frenzy Charge was Consumed") and Gladiator's Prowess
#   ("Sand Stance if you Heavy Stunned an enemy with this Skill"; Blood AND Sand on a Frenzy Charge): the Frenzy route was
#   read (MODEL14); the Heavy Stun route was not (an UNDERCOUNT): here;
# - Sand-Ingrained (a use outside Sand Stance consumes it to behave as in it): the uniques "You are Sand-Ingrained", "Gain
#   Sand-Ingrained after using a Skill from Ready Stance", "... after inflicting a total of 50 Wind Blades" and Sand
#   Coating's "on killing a Blinded enemy": mech-r1's coat_chances (MECHR2 / MECHR4), not here;
# - gain_coated_in_sand_on_heavy_stun sits only in the IgnoredStats of the Sand Scour / Sand Blade disk sets: no player stat
#   set, Mod, passive or buff grants it, and the overlay has no text for it (checked: the same scan; 16 Dec): not a route.
# Rate (no flat rate): the boss's Heavy Stuns a second from the build's own buildup (models.heavy_stun_rate, the main's
# stats with the published Daze / others / side Crushing Blow fields): with the entering skill as the main, all of them
# (its hits are Crushing Blows: each Heavy Stun lands on its hit at 70%); beside a main whose own hits are Crushing Blows,
# none (the main lands each first, MEDIUM-LOW); else the share of the side Crushing Blow uses that are its own
# (conditions._primed_stun: the first such use after the bar reaches 70% lands it, uses spread evenly), capped at its uses.
STANCE_STUNNERS = ("Sand Scour", "Gladiator's Prowess")


def stance_heavy_stuns(build, main, stats: dict, name: str, uses: float) -> tuple[float, str]:
    """(Heavy Stuns a second the entering skill `name` lands, how) for r10_models10.stance_entries' fourth value (the note
    above); `uses` its uses a second; 0 outside the 1.0 rules or for a skill with no Heavy Stun route."""
    from builder.search import models
    uses = number(uses)
    if not rules10.on() or name not in STANCE_STUNNERS or uses <= 0:
        return 0.0, ""
    st = dict(stats or {})
    if build is not None:
        try:
            st.update(models.dazed_stats(build))
        except Exception:  # (a test double without the bridge calls: the stats as given)
            pass
    if main is not None and main.name == name:
        rate, how = models.heavy_stun_rate(st)
        return min(rate, uses), f"its own Crushing Blows: {rate:.3f} Heavy Stuns/s ({how})"
    crushing, crush_how = models.crushing_blows(st)
    if crushing:
        return 0.0, f"the main skill's own Crushing Blows land the boss's Heavy Stuns first ({crush_how}): 0"
    primed = st.get("_primed_stun") or None
    total = number(primed[0]) if primed else 0.0
    if total <= 0:
        return 0.0, f"{name}'s uses not yet among the side Crushing Blows (a round behind): 0"
    rate, how = models.heavy_stun_rate(st)
    share = min(1.0, uses / total)
    got = min(rate * share, uses)
    return got, (f"the boss's {rate:.3f} Heavy Stuns/s x its {share:.0%} of the side Crushing Blow uses ({primed[1]}): "
                 f"{got:.3f}/s ({how})")


# --- Viper's Bite (GEMR12, 16 Dec; stub row 103; an UNDERCOUNT: PoB maps none of its stats) ----------------------------
# 1.0 (overlay act_dex.lua VipersBitePlayer): "If the target is Poisoned, all regular Poison on the target is transformed
# into Necrotic Poison and its duration is refreshed. Targets that are heavily Poisoned are highlighted, and stabbing one
# ... will lure a massive serpent ..., inflicting even more Necrotic Poison. The serpent deals damage when it emerges and
# again when its jaws slam shut." Sets: Strike (viper_bite_expected_ailment_threshold_%_poison_damage_to_create_serpent
# 10) and Serpent (global_poison_on_hit, active_skill_poison_effect_+%_final 50, poisons_you_inflict_can_stack_infintely).
# KeywordPopups Necrotic Poison: "does not count towards the maximum number of Poisons ... any number of Necrotic Poisons
# can affect a target at the same time". PoB maps none of them (checked: overlay SkillStatMap.lua, vendor Modules: no
# viper_bite / stack_infintely / necrotic) and caps the Poisons at the limit (CalcOffence 5064-5067: min(stacks, limit)).
# (a) Strike (MEDIUM): each hit turns the regular Poisons on the boss Necrotic and refreshes them, so a Poison lives until
#     the next hit (1 / h) and then its full duration D, outside the limit: stacks = PoB's uncapped stacks (potential x
#     limit) x (D + 1 / h) / D, each at PoB's per-Poison DPS; on PoB's capped count: AilmentMagnitude MORE on Poison of
#     the main skill (h = the Strike set's uses x hit chance x the main's share of the fight, GEMR13; a Poison waits at
#     most its duration for the next stab).
# (b) Serpent: on a stab at a "heavily Poisoned" target. RESEARCH open (OPEN_QUESTIONS, 16 Dec): the 10% is of the
#     target's Ailment Threshold (PoB's EnemyAilmentThreshold), against the Poison on it. HEADLINE (the cautious reading):
#     the build's steady Poison DPS from (a) >= 10% of the threshold -> every use lures one, else none; ROW: the Poison's
#     remaining damage (DPS x the average remaining life (D + 1 / h) / 2) against it. A serpent: two hits (emerge + jaws,
#     the text; PoB's Serpent set AverageDamage x hit chance each) and two Necrotic Poisons at PoB's Serpent per-Poison
#     DPS for its PoisonDuration (outside the limit), added DPS. Its own Poisons not counted toward the threshold (lower).
# Scored on the Serpent set (every use a serpent, an OVERCOUNT where it isn't lured): the set's Damage mixed to
# Strike + share x the serpent part, as stun_set_model does.
VIPERS_BITE = "Viper's Bite"
VB_HEAVY_PCT = 10.0  # (viper_bite_expected_ailment_threshold_%_poison_damage_to_create_serpent)
VB_SERPENT_HITS = 2.0  # ("deals damage when it emerges and again when its jaws slam shut")
VB_ENTRY = "model-gemr12-vipers-bite"


def vb_necrotic_stacks(potential: float, limit: float, duration: float, hits: float,
                       share: float = 1.0) -> tuple[float, float]:
    """(Poisons on the boss with Viper's Bite, PoB's capped count) from PoB's set row (see (a)). `hits` is PoB's
    full-pace hits a second; `share` the main's share of the fight (GEMR13: the stabs land at hits x share, so the
    uncapped stacks are PoB's x share and each Poison waits 1 / (hits x share) for the next stab, at most its duration:
    a Poison that ran out before the next stab isn't refreshed)."""
    limit = max(number(limit), 1.0)
    stacks = max(number(potential), 0.0) * limit
    capped = min(stacks, limit)
    d, rate = number(duration), number(hits) * max(0.0, min(1.0, number(share)))
    if stacks <= 0 or d <= 0 or rate <= 0:
        return capped, capped
    return stacks * number(share) * (d + min(1.0 / rate, d)) / d, capped


def vb_serpent_share(poison_dps: float, life: float, threshold: float, reading: str = "dps") -> float:
    """1 when the boss counts as heavily Poisoned (see (b)): `reading` "dps" (headline) or "remaining" (the row)."""
    if threshold <= 0 or poison_dps <= 0:
        return 0.0
    amount = poison_dps if reading == "dps" else poison_dps * max(life, 0.0) / 2
    return 1.0 if amount >= VB_HEAVY_PCT / 100 * threshold else 0.0


# (GEMR13) Other skills' Poisons: the stab turns ALL regular Poison on the target Necrotic (the skill text), whoever
# inflicted it, so a stab landing within a Poison's duration takes it out of the limit: build.vb_necrotic_lift (True
# when the stabs come at least once a Strike Poison duration) lets Assumptions' Poison-limit block (MECH115 / MECH147's
# shared pool) read the limit as lifted: the other Full DPS groups' Poisons beside PoB's "Best Poison DPS" group are no
# longer cut to the slots left (an UNDERCOUNT before; at limit 1 they weren't added at all). `others` (their Poison DPS
# on the boss, poison_other_groups' pools at their press scales) counts toward "heavily Poisoned". Not counted (the
# lower side, labelled): the other sources' Poisons living on past a refresh, and stacking past their own limits once
# Necrotic; a stronger other group that PoB keeps as its best Poison while dropping Viper's Bite's own.
# The serpent's own Poisons toward the threshold (GEMR12's open part) move no headline: a serpent needs the boss heavily
# Poisoned first, so without it the stabs (+ the others) alone decide; once they reach it the share is 1 already.
VB_LIFT = "vb_necrotic_lift"


def vipers_bite(build, main, stats: dict, scored: str | None, sets: list[dict],
                others: float = 0.0) -> tuple[list[dict], float, list[dict]]:
    """(mods, added DPS, notes) for a Viper's Bite main (see above). `others`: the other groups' Poison DPS on the boss
    (GEMR13). Sets build.vb_necrotic_lift (VB_LIFT)."""
    from builder.search import models
    if build is not None:
        setattr(build, VB_LIFT, False)
    if not rules10.on() or main is None or main.name != VIPERS_BITE:
        return [], 0.0, []
    rows = {s.get("label"): s for s in sets or []}
    strike, serpent = rows.get("Strike") or {}, rows.get("Serpent") or {}
    hit_chance = min(number(stats.get("HitChance")) or 100.0, 100.0) / 100
    h = number(strike.get("Speed")) * hit_chance
    d = number(strike.get("PoisonDuration"))
    # (GEMR13: the main's share of the fight, as objective.dps scales its Full DPS: the hook's `stats` carry none, so
    # the serpents read PoB's full pace before: an OVERCOUNT wherever pressed side skills / busy time / the cost cap
    # take time from it)
    st = stats if stats.get("_main_share") is not None else main_time_stats(build, stats, main)
    pace = number(models.at_main_share(st).get("Speed"))
    s = max(0.0, min(1.0, pace / number(stats.get("Speed")))) if number(stats.get("Speed")) > 0 else 1.0
    nec, capped = vb_necrotic_stacks(strike.get("PoisonStackPotential"), strike.get("PoisonStacksMax"), d, h, s)
    # (PoB's capped Poison DPS is scaled by s downstream, so the MORE is the true count over s x PoB's)
    factor = nec / (s * capped) if capped > 0 and s > 0 else 1.0
    poison = number(strike.get("PoisonDPS")) * factor  # (pre-share, as PoB's row)
    on_boss = poison * s + max(number(others), 0.0)  # (the Poison DPS on the boss over the fight: the threshold's side)
    lift = h * s > 0 and d > 0 and 1.0 / (h * s) <= d
    if build is not None:
        setattr(build, VB_LIFT, lift)
    life = d + (min(1.0 / (h * s), d) if h * s > 0 else 0.0)
    threshold = number(stats.get("EnemyAilmentThreshold"))
    share = vb_serpent_share(on_boss, life, threshold, "dps")
    share_row = vb_serpent_share(on_boss, life, threshold, "remaining")
    uses = pace
    s_lim = max(number(serpent.get("PoisonStacksMax")), 1.0)
    s_cap = min(max(number(serpent.get("PoisonStackPotential")), 0.0) * s_lim, s_lim)
    one = number(serpent.get("PoisonDPS")) / s_cap if s_cap > 0 else 0.0
    each = VB_SERPENT_HITS * (number(serpent.get("AverageDamage")) * hit_chance
                              + one * number(serpent.get("PoisonDuration")))  # (a serpent's damage, hits + Poisons)
    added = uses * share * each
    mods: list[dict] = []
    how = (f"Strike: {h:.2f} hits/s at PoB's pace x {s:.2f} the main's share of the fight, Poison {d:.1f} s: {nec:.2f} "
           f"Poisons on the boss (each lives the {life - d:.2f} s to the next hit, then refreshed: Necrotic, outside the "
           f"limit) for PoB's {capped:.2f} x {s:.2f}: x{factor:.2f} Poison; other groups' Poisons {number(others):,.1f} DPS "
           f"({'turned Necrotic too: your Poison limit lifted for them' if lift else 'not reached: a stab comes less than once a Poison duration'}"
           f"); {on_boss:,.1f} Poison DPS on the boss; heavily Poisoned at {VB_HEAVY_PCT:g}% of the boss's Ailment Threshold "
           f"{threshold:,.0f} = {VB_HEAVY_PCT / 100 * threshold:,.0f}: headline (Poison DPS) {'yes' if share else 'no'}, "
           f"row (remaining Poison damage) {'yes' if share_row else 'no'}; a serpent = 2 hits + 2 Necrotic Poisons "
           f"{each:,.1f} damage, {uses:.2f} uses/s")
    if scored == "Serpent":
        s_dps = number(serpent.get("TotalDPS")) + number(serpent.get("PoisonDPS"))
        base = number(strike.get("TotalDPS")) + poison + (added / s if s > 0 else 0.0)  # (the set is scaled by s after)
        mix = base / s_dps if s_dps > 0 else 1.0
        if share <= 0:
            mix *= models.FIRESTORM_BOLTS_MARGIN  # (steer the search to the Strike set)
        mods = models.set_mix_mods("Damage", mix, main.name, VB_ENTRY)
        added = 0.0
        value = f"Serpent set x{mix:.3f}"
    else:
        if factor > 1 + 1e-9:
            mods = [models.raw_mod("AilmentMagnitude", "MORE", 100 * (factor - 1), main.name, tag="GEMR12VipersBite",
                                   keywords=["Poison"])]
        value = f"Poison x{factor:.2f}, serpents +{added:,.1f} DPS (row: +{uses * share_row * each:,.1f})"
    from builder.search import missing6, objective, packs  # (U96: its alternate quality, a second serpent on another target)

    second = missing6.own_stat(build, VIPERS_BITE, missing6.VIPER_ALT) / 100 if build is not None and packs.is_mapping_build(
        build) else 0.0
    whole = objective.main_dps(stats) + uses * share * each
    more = {missing6.PACK_TARGETS: second * uses * share * each / whole} if second > 0 and whole > 0 else {}
    if more:
        how += f"; {second:.0%} chance of a second serpent on another monster 2 m or more away (its alternate quality, map packs)"
    return mods, added, [{
        **more, "label": f"{VIPERS_BITE}: Necrotic Poison and the serpent*", "value": value, "confidence": "MEDIUM-LOW",
        "entry": VB_ENTRY, "basis": how + (f"; PoB scored the {scored} set" if scored else "")
        + ". 'Heavily Poisoned' is open (RESEARCH, 16 Dec): the cautious reading is the headline",
        "play": ("Stab the boss repeatedly: each stab keeps your Poisons as Necrotic (no limit); once the Poison on it is "
                 "heavy, each stab lures the serpent. Without Poison: no Necrotic stacks, no serpent.")}]


# Cobra Lash (R10 GEMR13; stub row 111, gemmap1_classes.tsv). 1.0 data: the 1.0 overlay act_dex.lua CobraLashPlayer
# ("Throw a serpentine Projectile ... If the Projectile Hits a Poisoned target, it replaces their regular Poison with
# Necrotic Poison based off Cobra Lash's damage"); its set carries poisons_you_inflict_can_stack_infintely with
# skill_specific_stat_description_mode 1, whose text (cobra_lash.lua stat descriptions) is "Each Projectile's first Hit
# against a target affected by non-Necrotic Poison removes that Poison to inflict that many Necrotic Poisons on that
# target and subsequent targets" and "Cannot otherwise inflict Poison". PoB maps neither (checked: overlay SkillStatMap
# and vendor Modules: no poisons_you_inflict_can_stack_infintely / cobra_lash; no lane tip reads it: git grep of gem-10,
# mech-r1, parse-3, fixup-2, items-17, roles-1, pbexport-8, rel-6, seedfix-1, 16 Dec), so:
# (a) OVERCOUNT: with a chance to Poison PoB scores Cobra Lash's own Poisons: CannotPoison (CalcOffence canDoAilment's
#     flag) on the skill takes them out;
# (b) its hits turn the OTHER groups' regular Poisons into as many Necrotic Poisons from its own damage: the others'
#     Poisons on the boss R (each Full DPS group's held count at its press scale, from useRates, as MECH115's
#     poison_other_groups reads them, PoB's best group included), applied at R / D a second (D: their duration, taken
#     as Cobra Lash's own Poison duration, the build's same modifiers: MEDIUM-LOW); a hit every 1 / r s (r = Cobra
#     Lash's hits a second x the main's share) finds n = min(R x min(1, 1 / (r D)), limit) regular Poisons and makes n
#     Necrotic Poisons lasting Cobra Lash's Poison duration, outside the limit: r x n x D_cl Necrotic Poisons, each at
#     Cobra Lash's one-Poison DPS (PoB's, read without the flag; with no Poison chance PoB has none: the base magnitude,
#     20% of the hit's Physical + Chaos a second, MECH147's necrotic_poison_dps, the lower reading). The removed regular
#     Poisons lose the rest of their life: they live about 1 / (2 r) s instead of D (an applied Poison waits half a gap
#     on average), so the others' Poison DPS x (1 - min(1, 1 / (2 r D))) comes off. Net added DPS, never below 0 (a
#     build loses Poison DPS only by using Cobra Lash, which the search can drop). Not counted: Cobra Lash as a side
#     skill beside a Poison main (the main's PoisonDPS would then be the one turned: a row for the next worker).
COBRA_LASH = "Cobra Lash"
CL_ENTRY = "model-gemr13-cobra-lash"
CL_TAG = "GEMR13CobraLash"
CL_STAT = "poisons_you_inflict_can_stack_infintely"  # (GGG's spelling)
# (R10 GEMR20, MECHR17's stub row) number_of_additional_chains_when_ambushing (4 at every level, the 1.0 overlay
# game-27434897 CobraLashPlayer; "Chains when used from Stealth") has no reader in PoB (checked: vendor src every .lua and
# gem-10 / lane tips builder + engine + ledger, 17 Dec: no match), so PoB scores no chain. On the lone boss the tool
# scores, a chain adds no hit: KeywordPopups Chain (game 27434897): "Enemies cannot be targeted more than once in the same
# Chain" (the same reading as models' Crescendo arrow; second source not read: UNVERIFIED beyond the game's text). So
# nothing is added (said in the note); its hits on adds and the Necrotic Poison it carries to "subsequent targets" are not
# scored (no add model).
CL_AMBUSH_CHAINS = ("Its 4 more chains when Ambushing add no boss hit: an enemy can't be targeted twice in one Chain "
                    "(KeywordPopups Chain), so 0 on a lone boss; hits on adds aren't scored")


def cl_necrotic(others: float, rate: float, duration: float, own_duration: float, limit: float) -> tuple[float, float]:
    """(Necrotic Poisons on the boss, share of the others' regular Poison DPS kept) for Cobra Lash (see (b))."""
    others, rate, d = max(number(others), 0.0), max(number(rate), 0.0), max(number(duration), 0.0)
    if others <= 0 or rate <= 0 or d <= 0:
        return 0.0, 1.0
    found = min(others * min(1.0, 1.0 / (rate * d)), max(number(limit), 1.0))
    return rate * found * max(number(own_duration), 0.0), min(1.0, 1.0 / (2 * rate * d))


def other_poison_rows(build, main) -> list[tuple[str, float, float]]:
    """[(name, one Poison's DPS, Poisons held on the boss)] of every Full DPS group but the main's (useRates; press
    scales as poison_other_groups reads them)."""
    from builder.search import models
    objective = getattr(build, "objective", None)
    press = getattr(objective, "press_scales", None) or {}
    out = []
    for g in build.groups():
        if g.get("enabled") is False or not g.get("fullDPS") or (main is not None and g.get("index") == main.group):
            continue
        n = len(g.get("skills") or [])
        if not n:
            continue
        for row in build.call("useRates", indices=[g["index"]] * n, actives=list(range(1, n + 1)))["rates"]:
            dps, name = number(row.get("PoisonDPS")), str(row.get("name") or "")
            if dps <= 0:
                continue
            cap = number(row.get("PoisonStacksMax")) or 1.0
            potential = number(row.get("PoisonStackPotential"))
            held = min(potential * cap, cap) if potential > 0 else 1.0
            scale = number(next((v for k, v in press.items() if models.named(str(k), {name})), 1.0))
            out.append((name, dps / held, held * max(scale, 0.0)))
    return out


def cobra_lash_necrotic() -> bool:
    """(REL10, REL11 / AUDIT111 A67-578; patch 1.0.1) Whether Cobra Lash still turns Poisons into Necrotic ones. 1.0.1: "Cobra Lash
    no longer removes regular poison on hit, or inflicts necrotic poison. Instead, it spreads regular poison from the first
    poisoned target hit to subsequent targets hit". Gone when the stat is gone from the export, and on any build after
    1.0.0c even if GGG left the stat behind, unless the skill's own description there still speaks of Necrotic Poison (the
    game's word against the notes': the stat is a bare flag, so its text is what tells whether the game uses it)."""
    from builder.search import live_stats
    if not live_stats.flag("CobraLashPlayer", CL_STAT, True):
        return False
    return not live_stats.since_1_0_1() or "Necrotic" in live_stats.skill_text("cobra_lash")


def cobra_lash_own_poison() -> bool:
    """(REL11, AUDIT111) Whether Cobra Lash without the Necrotic Poison inflicts Poison of its own: yes, unless its text still
    says "Cannot otherwise inflict Poison" (skill_specific_stat_description_mode's line in its own text file)."""
    from builder.search import live_stats
    line = live_stats.skill_line("cobra_lash", "CobraLashPlayer", "skill_specific_stat_description_mode")
    return not re.search(r"(?i)cannot\b.*\binflict\b.*poison", line)


def cobra_lash(build, main, stats: dict, row: dict, others: list[tuple[str, float, float]],
               chaos_resist: float = 0.0) -> tuple[list[dict], float, list[dict]]:
    """(mods, added DPS, notes) for a Cobra Lash main (see above). `row`: PoB's Cobra Lash set row without this model's
    flag (PoisonDPS, PoisonStackPotential, PoisonStacksMax, PoisonDuration, Speed, PhysicalHitAverage, ChaosHitAverage)."""
    from builder.search import models
    if not rules10.on() or main is None or main.name != COBRA_LASH:
        return [], 0.0, []
    # (REL10, patch 1.0.1, an OVERCOUNT from that patch on: cobra_lash_necrotic) No Necrotic Poison: neither (a) nor (b), and its
    # own Poisons are PoB's again unless its text still forbids them. A lone boss has no next target to spread to: 0.
    if not cobra_lash_necrotic():
        own = cobra_lash_own_poison()
        no_poison = [] if own or number(row.get("PoisonDPS")) <= 0 else [
            models.raw_mod("CannotPoison", "FLAG", 1, main.name, tag=CL_TAG)]
        return no_poison, 0.0, [{
            "label": f"{COBRA_LASH}: spreads Poison to other enemies only*", "value": 0, "confidence": "MEDIUM",
            "entry": CL_ENTRY,
            "basis": ("Patch 1.0.1: it no longer turns the target's Poisons into Necrotic ones; it spreads the first "
                      "Poisoned target's regular Poison to the next targets it hits, and a lone boss has none: 0. "
                      + ("Its own chance to Poison counts as any Attack's. " if own else
                         "Its text still says it can't otherwise inflict Poison, so its own Poisons are taken out. ")
                      + "Its extra chains after hitting a Poisoned target add no "
                      "boss hit (an enemy can't be targeted twice in one Chain, KeywordPopups Chain)"),
            "play": "Against a pack, Poison one enemy first, then Lash through it to spread that Poison."}]
    hit_chance = min(number(stats.get("HitChance")) or 100.0, 100.0) / 100
    st = stats if stats.get("_main_share") is not None else main_time_stats(build, stats, main)
    pace = number(models.at_main_share(st).get("Speed"))
    s = max(0.0, min(1.0, pace / number(stats.get("Speed")))) if number(stats.get("Speed")) > 0 else 1.0
    rate = number(row.get("Speed") or stats.get("Speed")) * s * hit_chance
    own_pdps = number(row.get("PoisonDPS"))
    limit = max(number(row.get("PoisonStacksMax")) or number(stats.get("PoisonStacksMax")), 1.0)
    capped = min(max(number(row.get("PoisonStackPotential")), 0.0) * limit, limit)
    d_cl = number(row.get("PoisonDuration"))
    held = sum(h for _, _, h in others)
    other_dps = sum(o * h for _, o, h in others)
    d = d_cl
    if d <= 0:
        from builder.search import conditions as conditions_mod
        d = conditions_mod.AILMENT_DURATION["Poison"]
    nec, kept = cl_necrotic(held, rate, d, d, limit)
    if own_pdps > 0 and capped > 0:
        one, one_how = own_pdps / capped, f"PoB's one Poison of Cobra Lash {own_pdps / capped:,.1f} DPS"
        necrotic = nec * one
    else:
        hit = number(row.get("PhysicalHitAverage")) + number(row.get("ChaosHitAverage"))
        necrotic, one_how = models.necrotic_poison_dps(nec / d, hit, chaos_resist)  # (nec / d inflicted a second)
        one = 0.0
    loss = other_dps * (1 - kept)
    added = max(necrotic - loss, 0.0)
    mods = [models.raw_mod("CannotPoison", "FLAG", 1, main.name, tag=CL_TAG)] if own_pdps > 0 else []
    names = ", ".join(n for n, _, _ in others) or "none"
    how = (f"1.0: Cobra Lash 'Cannot otherwise inflict Poison' (PoB's {own_pdps:,.1f} Poison DPS of its own taken out); "
           f"its hits ({rate:.2f} a second at the main's {s:.0%} share) turn the regular Poisons on the boss into as many "
           f"Necrotic Poisons from its own damage: the other groups' Poisons ({names}) {held:.2f} held, {other_dps:,.1f} "
           f"DPS -> {nec:.2f} Necrotic Poisons ({one_how}) = {necrotic:,.1f} DPS, less the regular Poisons' lost life "
           f"{loss:,.1f} (they live ~{min(1 / (2 * rate), d) if rate > 0 else d:.2f} s of {d:.1f}): +{added:,.1f} DPS")
    return mods, added, [{
        "label": f"{COBRA_LASH}: Necrotic Poison from other skills' Poisons only*", "value": f"+{added:,.1f} DPS"
        + (f", its own Poison -{own_pdps:,.1f}" if own_pdps > 0 else ""), "confidence": "MEDIUM-LOW", "entry": CL_ENTRY,
        "basis": how + ". The others' Poison duration read as Cobra Lash's own (MEDIUM-LOW); Cobra Lash beside a "
        "Poison main not counted. " + CL_AMBUSH_CHAINS,
        "play": ("Poison the boss with another skill, then Lash it: each Lash turns those Poisons into Necrotic ones from "
                 "Cobra Lash's damage. Without another Poison source Cobra Lash inflicts no Poison.")}]


# Lunar Bombardment (R10 GEMR13; stub row 123, gemmap1_classes.tsv). 1.0 sup_int.lua SupportLunarBombardmentPlayer
# (requires GeneratesCharges): support_on_frenzy_charge_gain_next_X_attacks_trigger_empowered_moonbeam_on_use 1
# ("Generating a Frenzy Charge with Supported Skills provides a Buff that causes your next Attacks to Trigger
# Moonbeams"); its Moonbeam (act_int.lua TriggeredLunarBombardmentPlayer, named "Moonbeam"): cooldown 2 s, 1 stored use,
# Physical -> Cold, a beam on the target and up to N on OTHER targets (none on a lone boss), landing 0.95 s after.
# PoB maps the support stat to nothing (checked: overlay SkillStatMap; no reader on any lane tip: git grep of gem-10,
# mech-r1, parse-3, fixup-2 (only FIXUP6's id split of Lunar Blessing's Moonbeam), items-17, roles-1, rel-6, pbexport-8,
# seedfix-1, finalize-1..3, 16 Dec), and lists the Moonbeam at its own cooldown rate when the group is in Full DPS.
# Model (from the build's own rates): beams a second = min(the Frenzy Charges the SUPPORTED skills gain a second, the
# Moonbeam's 2 s cooldown (PoB's useRates speed where lower; Cooldown Recovery not read: the lower side)), each beam the
# Moonbeam's average hit x its hit chance; it needs an Attack to fire it ("your next Attacks"): the main skill, when it is
# an Attack (another Attack the build presses isn't read: 0 without an Attack main, said). PoB's own Moonbeam entry comes
# out of Full DPS (assumptions.owned_entry_cuts), so it counts once. The gains per skill (skill_frenzy_gains): the
# charge model's own per-line reader (conditions._charge_rate) over that skill's description only (the bridge's
# sourceLines source "gem:<name>"), with the build's consume gains; a line whose event this lighter stats dict can't rate
# reads 0 (the lower side, said). An on-hit line reads the MAIN skill's hits (the charge model's rule): an upper side
# when the supported skill is a slower side skill (MEDIUM-LOW). Not counted: the beam's 0.95 s delay against a moving boss.
LUNAR_BOMBARDMENT = "Lunar Bombardment"
LB_MOONBEAM_ID = "TriggeredLunarBombardmentPlayer"
LB_COOLDOWN = 2.0
LB_ENTRY = "model-gemr13-lunar-bombardment"


def skill_frenzy_gains(lines: list[dict], skill: str, stats: dict, kind: str = "Frenzy") -> tuple[float, list[str]]:
    """(charges of `kind` a second, how) that `skill`'s own description lines make (see above)."""
    from builder.search import conditions as conditions_mod
    total, how = 0.0, []
    for line in lines or []:
        if line.get("source") != f"gem:{skill}":
            continue
        try:
            got = conditions_mod._charge_rate(str(line.get("text") or ""), kind, stats)
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            got = None
        if got is not None:
            total += max(number(got[0]), 0.0)
            how.append(f"{skill}: {got[1]}")
    return total, how


def lunar_bombardment_model(gains: float, cap: float, beam: float) -> float:
    """Moonbeam DPS: min(gains, cap) beams a second x `beam` damage each."""
    return min(max(number(gains), 0.0), max(number(cap), 0.0)) * max(number(beam), 0.0)


def lunar_bombardment(build, main, stats: dict, lines: list[dict]) -> tuple[float, list[dict], bool]:
    """(added DPS, notes, held) for Lunar Bombardment (see above); held: a group carries the support (PoB's entry cut)."""
    if not rules10.on() or main is None:
        return 0.0, [], False
    groups = [g for g in build.groups() if g.get("enabled", True)
              and any(x.get("name") == LUNAR_BOMBARDMENT and x.get("enabled", True) for x in g.get("gems") or [])]
    if not groups:
        return 0.0, [], False
    # (GEMR38, MECHR10's L270 offer, an UNDERCOUNT: a gain line needing the kills, Mark uses or buildups read 0 on these
    # lighter stats) the charge model's full inputs first (conditions.charge_stats, mech-r1 1193ea9f0; a round behind),
    # this reader's own on top, as the charge model reads each line
    from builder.search import conditions as lb_conditions

    st = {**lb_conditions.charge_stats(build),
          **(stats if stats.get("_main_share") is not None else main_time_stats(build, stats, main)),
          "_consume_gains": dict(getattr(build, "consume_gains", None) or {}),
          "_texts": [str(x.get("text") or "") for x in lines or []]}
    if any(x.get("name") == "Combat Frenzy" for g in groups for x in g.get("gems") or []):
        # (the charge model's cap for it, read as Conditions.evidence does: COMBAT_FRENZY_LINE's note; without it the
        # line would read uncapped, an OVERCOUNT)
        from builder.search import conditions as conditions_mod
        frenzy = next((r.get("levelStats") or {} for r in build.call("activeSkills", levelStats=["Combat Frenzy"])["skills"]
                       if r.get("name") == "Combat Frenzy"), {})
        st["_combat_frenzy_every"] = number(frenzy.get(conditions_mod.COMBAT_FRENZY_STAT)) / 1000
    total, how, beam, cap = 0.0, [], 0.0, 0.0
    for g in groups:
        skills = g.get("skills") or []
        spot = next((i for i, s in enumerate(skills, 1) if (s.get("id") or s.get("skillId")) == LB_MOONBEAM_ID), None)
        for s in skills:
            if (s.get("id") or s.get("skillId")) != LB_MOONBEAM_ID and s.get("name"):
                got, got_how = skill_frenzy_gains(lines, s["name"], st)
                total += got
                how += got_how
        if spot is not None and beam <= 0:
            row = next(iter(build.call("useRates", indices=[g["index"]], actives=[spot])["rates"] or []), None) or {}
            beam = number(row.get("AverageHit") or row.get("MainHand.AverageHit"))
            beam *= min(number(row.get("hitChanceUse") or row.get("HitChance") or 100.0), 100.0) / 100
            cap = number(row.get("speed") or row.get("Speed"))
    # (PoB's row may give the triggered beam its cast rate, not its cooldown: the lower of the two; the build's
    # Cooldown Recovery isn't read here, the lower side)
    cap = min(cap, 1.0 / LB_COOLDOWN) if cap > 0 else 1.0 / LB_COOLDOWN
    attack = bool(getattr(main, "attack", None))
    dps = lunar_bombardment_model(total, cap, beam) if attack else 0.0
    from builder.search import decay_hits  # (MECHR63: its beams a second, for the readers of the build's Attack hits)

    decay_hits.publish(build, "Moonbeam", min(total, cap) if attack else 0.0)
    label = f"{LUNAR_BOMBARDMENT}: Moonbeams on Frenzy Charge gain*"
    basis = (f"each Frenzy Charge the supported skill gains makes your next Attack call a Moonbeam: {total:.3f} gains a "
             f"second ({'; '.join(how) or 'no Frenzy Charge line of the supported skill rated'}), at most its cooldown "
             f"rate {cap:.3f}/s, each beam {beam:,.1f} (its average hit x hit chance)"
             + ("" if attack else f"; {main.name} isn't an Attack, so nothing fires the beams (other Attacks not read): 0")
             + ". PoB's own Moonbeam entry taken out; one beam on a lone boss (the others go to other targets)")
    return dps, [{"label": label, "value": f"+{dps:,.1f} DPS", "confidence": "MEDIUM-LOW", "entry": LB_ENTRY,
                  "basis": basis,
                  "play": ("Use the supported skill to gain Frenzy Charges and Attack right after: each gain calls one "
                           "Moonbeam (at most one every 2 s). Without Frenzy Charge gains: no Moonbeams.")}], True


# Shock and Awe (R10 GEMR14; stub row 135, gemmap1_classes.tsv). 1.0 act_str.lua ShockAndAwePlayer (Spell, Buff, One / Two
# Hand Swords): "Build Glory by applying Shock. When at maximum Glory, Buff your weapons with Lightning for a duration,
# Triggering Charged Bolts on Melee Hit and gaining added Lightning damage with Attacks." Its stats (game 27404403
# GrantedEffectStatSets ShockAndAwePlayer): active_skill_requires_X_glory 50, active_skill_hundred_times_generates_glory_per_
# shock 500 (5 Glory a Shock, flat: a hundred_times stat as Spear of Solaris' per-Shock one, not Power-based), base_skill_
# effect_duration 10000 (quality +150 ms a point), base_deal_no_damage; at level 20 the buff grants 2 to 47 added Attack
# Lightning damage (skill_buff_minimum / maximum_added_attack_lightning_damage_to_grant, resolved values; shock_and_awe.csd
# "Buff grants {0} to {1} added Attack Lightning damage"). Its second effect, Charged Bolts (ChargedArcBoltsPlayer: Attack,
# Projectile, Triggerable, cooldown 0.1 s, 3 stored uses, 94% at level 20, Physical -> Lightning, never_shock, chains 3:
# none on a lone boss), is "Triggered ... on Melee Hit" while the buff lasts (charged_bolts_projectile_triggered_by_
# empowered_skill_on_hit).
# PoB maps none of it (checked: overlay and vendor SkillStatMap / Modules for the stat ids; gemmap1_classes.tsv rows 256 /
# 301 'none'; no reader on any lane tip: git grep of 'Shock and Awe' / ShockAndAwe / glory_per_shock / ChargedArcBolts /
# added_attack_lightning_damage_to_grant over builder + engine of gem-10, mech-r1, parse-3, fixup-2, items-17, roles-1,
# rel-6, pbexport-8, seedfix-1, main, 16 Dec; poe2db not fetched: UNVERIFIED second source). Real PoB (POE2T31263, Sword
# Slash + a Shock and Awe group in Full DPS): PoB counts Charged Bolts at its own cooldown rate whatever the buff (Full DPS
# 417.8 -> 500.9, an OVERCOUNT), and the press model charged the bolts as a skill the player presses (1.03 s of the main's
# time a bolt: the main fell to 0% of its own press share; our score 499.7 -> 417.7, an UNDERCOUNT). PoB flags the bolts
# untriggered (no Triggered type), so assumptions.rate_presses marks them by name (CHARGED_BOLTS; the one skill of that
# name, checked: overlay Data/Skills 'name = "Charged Bolts"': act_str 30048 only, none in vendor).
# Model (the build's own rates; none: 0): its uses a second come from the generic Glory plan (models.GLORY_SKILLS "Shock and
# Awe": 50 a use, 5 a Shock, at most one gain per 0.5 s on the boss; the main's and the other skills' Shocks;
# Assumptions.glory_caps), and a use waits out the buff before Glory builds again (models.GLORY_INSTANCE: the buff read as
# the skill's instance, MEDIUM, as Walking Calamity's). Uptime = min(1, uses x the buff's seconds). Added: (min, max) x
# uptime to every Attack (PoB's LightningMin / LightningMax, Attack keyword). Bolts: while up, one a Melee Hit of the main
# skill (its hits at the main's share of the fight), at most one per 0.1 s (Cooldown Recovery not read: the lower side),
# each PoB's Charged Bolts average hit x hit chance (that row reads the added damage at the uptime average, not whole as
# while the bolts fly: the lower side). PoB's own Charged Bolts entry comes out of Full DPS (owned_entry_cuts). Not read
# (labelled): the added Lightning's own Shocks raising the Glory rate are read at the average though no Glory is gained
# while the buff is up (a small upper side); melee hits of side skills; the bolts' chains on other targets.
SHOCK_AND_AWE = "Shock and Awe"
CHARGED_BOLTS = "Charged Bolts"
# The buff's added Attack Lightning by gem level (game 27404403 GrantedEffectStatSetsPerLevel StatSet 1055,
# BaseResolvedValues). Read from this table, not PoB's levelStats: the overlay's export lists this set's level values
# against the wrong stat names (levels 1-3 carry attack_minimum / maximum_added_lightning_damage, 4+ the skill_buff_ pair,
# and PoB's row {0, 2, 47} at 20 reads one stat off: POE2T31266 read 47 as the minimum). The gem's own level (its
# group's gem level); "+N to the level of" lines not read: the lower side.
SA_ADDED = {1: (1, 7), 2: (1, 8), 3: (1, 10), 4: (1, 11), 5: (1, 13), 6: (1, 14), 7: (1, 16), 8: (1, 18), 9: (1, 20),
            10: (1, 22), 11: (1, 24), 12: (1, 26), 13: (1, 28), 14: (2, 31), 15: (2, 33), 16: (2, 36), 17: (2, 38),
            18: (2, 41), 19: (2, 44), 20: (2, 47), 21: (3, 50), 22: (3, 53), 23: (3, 56), 24: (3, 59), 25: (3, 63),
            26: (3, 66), 27: (4, 70), 28: (4, 73), 29: (4, 77), 30: (4, 81), 31: (4, 85), 32: (5, 89), 33: (5, 93),
            34: (5, 97), 35: (5, 101), 36: (6, 106), 37: (6, 110), 38: (6, 115), 39: (6, 119), 40: (7, 124)}
SA_BOLT_COOLDOWN = 0.1
SA_TAG = "GEMR14ShockAndAwe"
SA_ENTRY = "model-gemr14-shock-and-awe"


def shock_and_awe_shape(uses: float, seconds: float, hits: float, cap: float) -> tuple[float, float]:
    """(uptime, bolts a second) from `uses` a second, the buff's `seconds`, the main's melee `hits` a second and the
    bolts' cooldown `cap` a second."""
    up = min(1.0, max(number(uses), 0.0) * max(number(seconds), 0.0))
    return up, up * min(max(number(hits), 0.0), max(number(cap), 0.0))


def glory_made(assume) -> dict:
    """(MECHR59, A67-517) The Glory skills' uses a second the build really presses (Assumptions.glory_made); a stand-in with
    none: glory_caps, the most their Glory pays for."""
    return getattr(assume, "glory_made", None)() if callable(getattr(assume, "glory_made", None)) else assume.glory_caps()


def shock_and_awe(build, main, stats: dict, assume) -> tuple[list[dict], float, list[dict], bool]:
    """(mods, bolts DPS, notes, held) for Shock and Awe (see above); held: an enabled group holds it (PoB's Charged Bolts
    entry is cut). `assume`: the Assumptions (glory_caps, glory_instances), read only when held."""
    if not rules10.on() or main is None or not callable(getattr(build, "groups", None)):
        return [], 0.0, [], False
    group = next((g for g in build.groups() if g.get("enabled", True)
                  and any(x.get("name") == SHOCK_AND_AWE and x.get("enabled", True) for x in g.get("gems") or [])), None)
    if group is None:
        return [], 0.0, [], False
    from builder.search import models
    uses, uses_how = (glory_made(assume) or {}).get(SHOCK_AND_AWE, (0.0, "its Glory wasn't read"))
    try:
        instances = assume.glory_instances()
    except Exception:  # (a stand-in in a unit test)
        instances = {}
    seconds = models.glory_instance(SHOCK_AND_AWE, {"_glory_instances": instances})
    level = int(number(next((x.get("level") for x in group.get("gems") or [] if x.get("name") == SHOCK_AND_AWE), 20)) or 20)
    lo, hi = SA_ADDED[max(1, min(level, max(SA_ADDED)))]
    st = stats if stats.get("_main_share") is not None else main_time_stats(build, stats, main)
    share = number(st.get("_main_share")) if st.get("_main_share") is not None else 1.0
    melee = bool(getattr(main, "melee", False))
    hits = models.hits_per_second(stats) * share if melee else 0.0
    up, bolts = shock_and_awe_shape(number(uses), seconds, hits, 1.0 / SA_BOLT_COOLDOWN)
    names = [s.get("name") for s in group.get("skills") or []]
    bolt = 0.0
    if CHARGED_BOLTS in names and bolts > 0:
        row = next(iter(build.call("useRates", indices=[group["index"]], actives=[names.index(CHARGED_BOLTS) + 1])["rates"]
                        or []), None) or {}
        bolt = number(row.get("AverageHit") or row.get("MainHand.AverageHit"))
        bolt *= min(number(row.get("hitChanceUse") or row.get("HitChance") or 100.0), 100.0) / 100
    dps = round(bolts * bolt, 2)
    mods = ([models.raw_mod("LightningMin", "BASE", round(lo * up, 2), None, tag=SA_TAG, keywords=["Attack"]),
             models.raw_mod("LightningMax", "BASE", round(hi * up, 2), None, tag=SA_TAG, keywords=["Attack"])]
            if up > 0 else [])
    basis = (f"{number(uses):.3f} uses a second from its Glory (50 a use, 5 a Shock on the boss: {uses_how}) x "
             f"{seconds:.1f} s buff: up {up:.0%}; +{lo:g}-{hi:g} added Attack Lightning x {up:.0%} to every Attack; "
             + (f"Charged Bolts while up: {main.name}'s {hits:.2f} Melee Hits a second (at the main's {share:.0%} share), "
                f"at most one per {SA_BOLT_COOLDOWN:g} s, x {up:.0%} = {bolts:.2f} bolts a second x {bolt:,.1f} a bolt "
                f"(PoB's Charged Bolts average hit x hit chance)" if melee else
                f"{main.name} isn't a Melee skill: no Charged Bolts (side skills' melee hits not read)")
             + ". PoB's own Charged Bolts entry (its cooldown rate whatever the buff) taken out; the bolts aren't "
             "pressed (they're triggered). No Glory while the buff is up (read as its instance, MEDIUM); the added "
             "Lightning's own Shocks read at the average (a small upper side); the bolts read the added damage at the "
             "average, not whole while they fly (the lower side)")
    return mods, dps, [{
        "label": f"{SHOCK_AND_AWE}: Glory from Shocks, a Lightning weapon buff and Charged Bolts*",
        "value": f"up {up:.0%}, +{lo * up:.1f}-{hi * up:.1f} added, +{dps:,.1f} DPS of bolts", "confidence": "MEDIUM-LOW",
        "entry": SA_ENTRY, "basis": basis,
        "play": ("Shock the boss to fill Shock and Awe's Glory (5 a Shock, 50 a use), cast it at 50, then hit in melee "
                 "while the buff lasts: added Lightning on every Attack and a Charged Bolt each Melee Hit. Without "
                 "Shocks: no Glory, no buff.")}], True


# Nightmare (R10 GEMR14; stub row 127). 1.0 act_dex.lua NightmarePlayer (Attack, Glory, Daggers): "Build Glory by creating
# Shades. When you have maximum Glory, invoke unspeakable powers to create a new Shade, then transform all of your Shades
# into invulnerable creatures of nightmare. These demonic shades act on their own and no longer copy your Skills or deal
# your damage, but can move and Attack freely until the energy animating them expires." Its set (game 27404403):
# gain_X_glory_when_a_shade_is_created 10, active_skill_requires_X_glory 100, base_skill_effect_duration 15000,
# demon_shade_buff_damage_+%_per_darkness_consumed 3, demon_shade_infusion_duration_ms 5000, base_deal_no_damage,
# summons_demon_shade. The demons' attack is Shade Whip (NightmareStrikePlayer: Melee Strike, UsedByDemonShade,
# skill_disabled_unless_cloned, 156% at 20, attack speed -70%).
# No reader (checked: git grep of Nightmare / NightmarePlayer / glory_when_a_shade / demon_shade / 'Shade Whip' over
# builder + engine of gem-10, mech-r1, parse-3, fixup-2, items-17, roles-1, rel-6, pbexport-8, seedfix-1, main: only
# fixup-2's context.py comment naming Shade Whip as Nightmare's granted Strike; poe2db not fetched: UNVERIFIED second
# source). Real PoB (POE2T31269, Viper's Bite + Shroud with Mana lines): PoB scores Shade Whip at its own rate, +5.18 Full
# DPS, whatever the Glory (OVER as PoB's number); our score read the group by Shade Whip (GEM46's fallback: Nightmare's
# set deals no damage) as a press with no rate: 0, and nothing for the demons (22.593 both arms: an UNDERCOUNT).
# Model (the build's own rates; none: 0):
# - Shades made a second (shades_made): the Shade makers the Ambush model counts (preview.stealth.ambush_model's
#   `makers`): Shroud at its use rate, the Assassin's Stealth entries (Bloodstalker, Into The Shadows), Perfect Crime's
#   Scapegoat; plus Duplicity's triggers (each leaves a Shade); (MISSING6, U155) Void / Shadow Illusion's from the build's
#   dodge rolls, and Prospero's Due's additional ones. Not read (UNDERCOUNT, labelled): Shadow Assault, Shadow
#   Extraction, Curtain Call, Shadowstep and the Infiltrator's other Shade lines.
# - Uses a second: the generic Glory plan (models.GLORY_FROM_SHADES: 10 a Shade, 100 a use; the 15 s demons read as its
#   instance, MEDIUM).
# - Demons at a use: the Shades alive (made a second x their seconds, at most the limit; preview.stealth's limit and
#   duration lines) + its own new one, at most the limit. Each attacks with Shade Whip at PoB's rate (its useRates row
#   TotalDPS: PoB scores it with the player's weapon and stats; the text says the demons "no longer ... deal your
#   damage": how they are scaled is UNVERIFIED, MEDIUM-LOW, RESEARCH) for the instance: DPS = min(1, uses x seconds) x
#   demons x Shade Whip's DPS. Not read (labelled, the lower side): the +3% damage per Darkness consumed (5 s infusion);
#   the Ambush repeats the transformed Shades no longer give (the upper side, small).
NIGHTMARE = "Nightmare"
SHADE_WHIP = "Shade Whip"
NM_ENTRY = "model-gemr14-nightmare"


def shades_made(build, main, stats: dict) -> tuple[float, str]:
    """(Shades the build makes a second, how) from its Shade makers (see above); 0 with none."""
    from builder.preview import assassin as asn, duplicity as dup, stealth
    from builder.preview.infiltrator import scapegoat_shades
    from builder.search import conditions, models
    try:
        groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    except Exception:  # (a stand-in build)
        return 0.0, "the build's groups not read"
    request = getattr(getattr(build, "ctx", None), "request", None)
    read = {**build.call("stats", fields=list(dict.fromkeys([*models.MODEL_FIELDS, *dup.FIELDS]))), **stats,
            "_boss": getattr(request, "boss", None)}
    parts = []
    group = stealth._stealth_group(groups, stealth.STEALTH_SKILL)
    if group is not None:
        rows = build.call("useRates", indices=[group["index"]])["rates"]
        row = next((r for r in rows if r.get("name") == stealth.STEALTH_SKILL), None)
        used, why, _ = conditions.skill_use_rate(row, models.press_choices(build)) if row else (0.0, "", True)
        parts.append((used, f"Shroud {used:.3f}/s ({why})"))
    if asn.allocated(build) & {asn.FIRST_BLOOD, asn.VEIL_OF_NIGHT, asn.ELUSIVE_SHADE}:
        entered, entered_how, _ = asn.stealth_entries(build, read)
        parts.append((entered, "; ".join(entered_how) or "the Assassin's Stealth entries"))
    goat, goat_how = scapegoat_shades(build, read)
    parts.append((goat, goat_how or "Scapegoat"))
    if stealth._stealth_group(groups, dup.DUPLICITY) is not None:
        baited, _ = dup.duplicity_rate(build, read)
        parts.append((baited, f"Duplicity {baited:.3f}/s"))
    from builder.search import missing6  # (MISSING6, U155: the Shades of its dodge rolls, and Prospero's Due's additional ones)

    if rolled := getattr(build, "roll_shades", None):
        parts.append((rolled[0], rolled[2]))
    total = sum(max(number(r), 0.0) for r, _ in parts)
    extra, extra_how = missing6.additional_shades(build) if total > 0 else (0.0, "")
    said = [h for r, h in parts if r > 0] + ([extra_how] if extra > 0 else [])
    return total * (1 + extra), "; ".join(said) or "no Shade maker used"


def nightmare_shape(uses: float, seconds: float, made: float, shade_seconds: float, limit: int) -> tuple[float, float]:
    """(uptime, demons a use) from `uses` a second, the demons' `seconds`, Shades `made` a second, a Shade's
    `shade_seconds` and the Shade `limit`."""
    up = min(1.0, max(number(uses), 0.0) * max(number(seconds), 0.0))
    alive = min(float(limit), max(number(made), 0.0) * max(number(shade_seconds), 0.0))
    return up, min(float(limit), alive + 1.0) if up > 0 else 0.0


def nightmare(build, main, stats: dict, assume) -> tuple[float, list[dict], bool]:
    """(demons' DPS, notes, held) for Nightmare (see above). Publishes build.shades_made = (Shades a second, how) for
    models.GLORY_FROM_SHADES (glory_stats, a round behind); held: an enabled group holds it (PoB's Shade Whip entry cut)."""
    if not rules10.on() or main is None or not callable(getattr(build, "groups", None)):
        return 0.0, [], False
    group = next((g for g in build.groups() if g.get("enabled", True)
                  and any(x.get("name") == NIGHTMARE and x.get("enabled", True) for x in g.get("gems") or [])), None)
    if group is None:
        build.shades_made = None
        return 0.0, [], False
    from builder.preview import stealth
    from builder.search import models
    made, made_how = shades_made(build, main, stats)
    build.shades_made = (made, made_how)
    uses, uses_how = (glory_made(assume) or {}).get(NIGHTMARE, (0.0, "its Glory wasn't read"))
    try:
        instances = assume.glory_instances()
    except Exception:  # (a stand-in in a unit test)
        instances = {}
    seconds = models.glory_instance(NIGHTMARE, {"_glory_instances": instances})
    limit, limit_how = stealth.shade_limit(build)
    shade_seconds, _, _ = stealth.shade_inputs(build)
    up, demons = nightmare_shape(number(uses), seconds, made, shade_seconds, limit)
    names = [s.get("name") for s in group.get("skills") or []]
    whip = 0.0
    if SHADE_WHIP in names and up > 0:
        row = next(iter(build.call("useRates", indices=[group["index"]], actives=[names.index(SHADE_WHIP) + 1])["rates"]
                        or []), None) or {}
        whip = number(row.get("TotalDPS"))
    dps = round(up * demons * whip, 2)
    basis = (f"{made:.3f} Shades made a second ({made_how}) x 10 Glory: {number(uses):.4f} uses a second ({uses_how}); "
             f"each use turns the Shades alive ({min(limit, made * shade_seconds):.2f}, {limit_how}, {shade_seconds:g} s "
             f"each) and its own new one into {demons:.2f} demons for {seconds:.1f} s: up {up:.0%} x {demons:.2f} x Shade "
             f"Whip {whip:,.1f} DPS (PoB's row, with the player's weapon and stats: how the demons are scaled is "
             "UNVERIFIED, MEDIUM-LOW). PoB's own Shade Whip entry (its own rate whatever the Glory) taken out; Shade Whip "
             "isn't the player's press. Not read: +3% damage per Darkness consumed (lower side); the Ambush repeats the "
             "transformed Shades no longer give; Shades from Shadow Assault, Shadow Extraction, Curtain Call, Shadowstep "
             "and the illusions (UNDERCOUNT)")
    return dps, [{"label": f"{NIGHTMARE}: demon Shades from Shade-built Glory*", "value": f"+{dps:,.1f} DPS",
                  "confidence": "MEDIUM-LOW", "entry": NM_ENTRY, "basis": basis,
                  "play": ("Make Shades (Shroud, Duplicity, the Assassin's Stealth) to fill Nightmare's Glory (10 a "
                           "Shade, 100 a use), then cast it with Shades out: each becomes a demon attacking for 15 s. "
                           "Without Shade makers: no Glory, no demons.")}], True


# Jagged Edge (R10 GEMR14; stub row 167, gemmap1_classes.tsv: all 4 stats unmapped). 1.0 JaggedEdgePlayer (Persistent
# Buff with Reservation; melee weapons): "While active, extracting Impales coats your Melee Weapons in shards. Each shard
# grants base Physical damage to your Melee Hits." jagged_edge.csd: "Grants {0} to {1} added Physical Damage with Melee
# Attacks per Shard", "Shard duration is {0} seconds", "Maximum {0} shards". Its set (game 27404403 StatSet 1007):
# skill_buff_grants_jagged_edge_base_buff_duration_ms 8000, per level skill_buff_grants_maximum_jagged_edges_+ and the
# min / max added Physical (JE_LEVELS; 21 shards of 3-4 at 20; quality +0.1 shard a point). PoB maps none (checked:
# overlay / vendor SkillStatMap; no reader on any lane tip: git grep of 'Jagged Edge' / jagged_edge over builder + engine
# of gem-10, mech-r1, parse-3, fixup-2, items-17, roles-1, rel-6, pbexport-8, seedfix-1: only a base-implicit text;
# poe2db not fetched: UNVERIFIED second source).
# Model (the build's own Impale flow; none: 0): one shard per Impale Extracted (MEDIUM: "extracting Impales coats ... in
# shards"; the count a shard per Extraction is the reading, UNVERIFIED), each lasting 8 s x the skill's duration modifier;
# shards held = min(maximum, Extractions a second x seconds). Extractions a second: assumptions.impale's own flow
# (r10_models10.impale_flow over the main skill and the other Impale sources: min(inflicted, extract capacity)). Added:
# (min, max) x shards to Melee Attacks (PoB's PhysicalMin / Max with the Melee mod flag). Not read: the "+" maximum taken
# as the whole maximum (the text "Maximum {0} shards"); "+N to level" lines.
JAGGED_EDGE = "Jagged Edge"
JE_SECONDS = 8.0
JE_TAG = "GEMR14JaggedEdge"
JE_LEVELS = {1: (2, 1, 2), 2: (3, 1, 2), 3: (4, 1, 2), 4: (5, 1, 2), 5: (6, 1, 2), 6: (7, 1, 2), 7: (8, 1, 2), 8: (9, 1, 3),
             9: (10, 1, 3), 10: (11, 1, 3), 11: (12, 1, 3), 12: (13, 2, 3), 13: (14, 2, 3), 14: (15, 2, 3), 15: (16, 2, 3),
             16: (17, 2, 4), 17: (18, 2, 4), 18: (19, 2, 4), 19: (20, 2, 4), 20: (21, 3, 4), 21: (22, 3, 4), 22: (23, 3, 4),
             23: (24, 3, 4), 24: (25, 3, 4), 25: (26, 3, 4), 26: (27, 3, 4), 27: (28, 3, 4), 28: (29, 3, 5), 29: (30, 3, 5),
             30: (31, 3, 5), 31: (32, 3, 5), 32: (33, 3, 5), 33: (34, 3, 5), 34: (35, 3, 5), 35: (36, 3, 5), 36: (37, 4, 5),
             37: (38, 4, 5), 38: (39, 4, 5), 39: (40, 4, 5), 40: (41, 4, 5)}  # (level: (max shards, min, max added))


def jagged_edge_shards(extractions: float, seconds: float, most: float) -> float:
    """Shards held on average: min(`most`, `extractions` a second x `seconds`)."""
    return min(max(number(most), 0.0), max(number(extractions), 0.0) * max(number(seconds), 0.0))


def jagged_edge(build, extractions: float) -> tuple[list[dict], str]:
    """(mods, how) for Jagged Edge (see above) at `extractions` Impales Extracted a second; nothing without the gem."""
    if not rules10.on() or not callable(getattr(build, "groups", None)):
        return [], ""
    group = next((g for g in build.groups() if g.get("enabled", True)
                  and any(x.get("name") == JAGGED_EDGE and x.get("enabled", True) for x in g.get("gems") or [])), None)
    if group is None:
        return [], ""
    from builder.search import models
    gem = next((x for x in group.get("gems") or [] if x.get("name") == JAGGED_EDGE), {})
    level = int(number(gem.get("level")) or 20)
    most, lo, hi = JE_LEVELS[max(1, min(level, max(JE_LEVELS)))]
    most += int(number(gem.get("quality")) * 0.1)
    try:
        row = next(iter(build.call("useRates", indices=[group["index"]])["rates"] or []), None) or {}
    except Exception:
        row = {}
    from builder.search import missing6  # (U96: 4 s more on its alternate quality)

    seconds = max(missing6.own_stat(build, JAGGED_EDGE, missing6.SHARD_MS) / 1000, JE_SECONDS) * (number(row.get("durationMod")) or 1.0)
    shards = jagged_edge_shards(extractions, seconds, most)
    if shards <= 0:
        return [], (f"{JAGGED_EDGE}: no Impale Extracted (the build's Impale flow), no shard: 0")
    mods = [models.raw_mod("PhysicalMin", "BASE", round(lo * shards, 2), tag=JE_TAG, mod_flags=["Melee"]),
            models.raw_mod("PhysicalMax", "BASE", round(hi * shards, 2), tag=JE_TAG, mod_flags=["Melee"])]
    return mods, (f"{JAGGED_EDGE}: {extractions:.2f} Impales Extracted a second x {seconds:.1f} s a shard = {shards:.2f} "
                  f"shards (at most {most}), +{lo * shards:.1f}-{hi * shards:.1f} added Physical to Melee Attacks (one "
                  "shard an Extraction: MEDIUM)")


# Blood Rage (R10 GEMR15; GEMR14's screen row 193). 1.0 BloodRagePlayer (Buff, Cooldown, GeneratesCharges; 8 s cooldown
# at 20, one stored use; game 27434897 GrantedEffectStatSets BloodRagePlayer): constant
# blood_rage_surpassing_chance_%_to_gain_frenzy_charge_per_rage_consumed 5, base_deal_no_damage; bloodrage_onuse.csd:
# "Consumes all [Rage] on use / {0}% [Surpassing Chance] to gain a [Frenzy Charge] per [Rage] Consumed"; its description
# "Overcome the fury of battle to consume all your current Rage to gain Frenzy Charges." Surpassing (KeywordPopups
# SurpassChance): one charge per whole 100%, the rest a chance, so E[charges a use] = 5% x the Rage consumed.
# PoB maps neither stat (checked: overlay 27434897 / vendor SkillStatMap and Modules: no blood_rage_surpassing / no
# "per Rage Consumed"; real PoB POE2T31276: Full DPS 232.27 with and without a Blood Rage group). Our score before
# (POE2T31276): its press cost 8.4% of the main's time (312.73 -> 300.27) and nothing read its effect: Rage held stayed
# at the maximum (an OVERCOUNT of Rage's bonus) and no Frenzy Charge came of it (an UNDERCOUNT). (checked: git grep of
# 'blood rage' / blood_rage / rage_consumed / 'consumed.*frenzy' / surpassing over builder + engine of gem-10, mech-r1,
# parse-3, fixup-2, items-17, roles-1, rel-6, pbexport-8, seedfix-1, main: only conditions' Rage-cooldown comment and
# Surpassing readers of other lines; poe2db not fetched: UNVERIFIED second source.)
# Model (the build's own rates; no use: 0): its uses a second are its group's press rate (Conditions._group_uses:
# the search's chosen rate, cooldown-capped; a triggered copy isn't a use), read in Conditions.evidence as
# stats["_blood_rage_uses"]. Each use consumes all Rage (conditions._rage_held_once, as Dreadroar's "Lose all Rage":
# rage_on_shift, it builds from 0 again at the net gain; MEDIUM), so the Rage held falls, and the Rage consumed a use is
# published (build.blood_rage, a round behind). Its Frenzy Charges a second, 5% x Rage consumed a use x uses, reach the
# charge model through Build.consume_gains keyed by its description (conditions._charge_rate's consume reader), where
# the maximum, duration and consumers apply. Not read (labelled): its quality's "increased damage if you've consumed a
# Frenzy Charge Recently" (damage_+%_if_consumed_frenzy_charge_recently: no reader of that condition on any tip, PoB
# none either) and the alternate quality's extra-charge chance; a Rage-consumed reader other than the shift's
# (_charge_flow["Rage"]) isn't fed. The Frenzy "use" box needed conditions._consumer's consume clause to stop at "gain"
# (it read the description as spending Frenzy Charges, so the box was dropped with 2.2 held: that note).
# Proofs (real PoB, Sword Slash + "Gain 5 Rage on Melee Hit"): POE2T31277 Rage held 29.99 -> 14.62 (29.2 consumed a use
# at 0.114 uses/s), 312.73 -> 259.44 with nothing using Frenzy Charges (PoE2 charges have no inherent bonus: there it
# only costs Rage, so the search leaves it out); POE2T31284 with "20% increased Attack Damage per Frenzy Charge": 0.167
# Frenzy/s, 2.2 held, 312.73 -> 386.94.
BLOOD_RAGE = "Blood Rage"
BLOOD_RAGE_PER_RAGE = 0.05  # (blood_rage_surpassing_chance_%_to_gain_frenzy_charge_per_rage_consumed 5, every level)


def blood_rage_frenzy(rage_each: float, uses: float, per: float = BLOOD_RAGE_PER_RAGE) -> float:
    """Frenzy Charges a second: `per` (Surpassing chance a Rage, as a fraction) x Rage consumed a use x uses a second."""
    return max(number(rage_each), 0.0) * max(number(per), 0.0) * max(number(uses), 0.0)


def blood_rage_gains(build) -> dict[str, tuple[float, str]]:
    """{Blood Rage's description: (Frenzy Charges a second, how)} for Build.consume_gains from build.blood_rage
    ((Rage consumed a use, uses a second, how), published by conditions._rage_held_once); {} without it."""
    got = getattr(build, "blood_rage", None)
    if not rules10.on() or not got:
        return {}
    each, uses, how = got
    ctx = getattr(build, "ctx", None)
    text = ((getattr(ctx, "all_gems", None) or {}).get(BLOOD_RAGE) or {}).get("description") or ""
    if not text:
        return {}
    rate = blood_rage_frenzy(each, uses)
    return {text: (rate, (f"{BLOOD_RAGE}: {number(uses):.3f} uses/s ({how}) x {number(each):.1f} Rage consumed a use x "
                          f"{BLOOD_RAGE_PER_RAGE:.0%} Surpassing a Rage = {rate:.3f} Frenzy Charges/s (one per 100%, "
                          "the rest a chance; its Rage builds from 0 after each use, MEDIUM)"))}


# Dagger Stab's Ambush (R10 GEMR15; GEMR14's screen row 209). 1.0 MeleeDaggerDaggerPlayer ("Strike quickly with your
# Daggers, alternating between them. When Ambushing, dash to your target to Strike."; DualWieldOnly): constant
# active_skill_damage_+%_final_while_dual_wielding_when_ambushing -30; skill_stat_descriptions.csd: "When [Ambushing],
# both weapons [Hit] separately with {0}% less damage" (game 27434897). So an Ambushing use hits with BOTH daggers at
# 70% each, where a plain use hits with one (PoB's dual-wield average of the two): x2 x 0.7 = x1.4 a use. PoB maps no
# *_when_ambushing stat (checked: overlay 27434897 / vendor SkillStatMap and CalcOffence: no 'ambush'), and
# preview/stealth.ambush_model's per-use multiplier read none (checked: git grep of 'dual_wielding_when_ambushing' /
# 'both weapons hit separately' / 'Dagger Stab' over builder + engine of the nine lane tips + main: only
# master_at_arms' thrown-skill note, another skill; the stat's carriers in the game tables: the sets of
# MeleeDaggerDaggerPlayer and its Rogue Exile copy, no Mod or passive (q_stat.py); poe2db not fetched: UNVERIFIED
# second source). Read from the skill's levelStats first (a per-level carrier), else DUAL_AMBUSH_CONSTANT: PoB's
# calcLib.buildSkillInstanceStats (the bridge's levelStats) leaves constantStats out, so a constant reads only there
# (POE2T31286: Dagger Stab's levelStats held no ambush stat).
# Model: ambush_model's Ambush multiplier x (2 x (1 + v / 100)) when the build dual wields (PoB's OffHand.AverageHit
# above 0); the Shades' repeats of an Ambush take it too (their repeat of the use, LOW: as the knives' ratio). Not read:
# the dash (no time cost counted, LOW). Proof (real PoB, Dagger Stab with a Shroud group, a copy of its dagger in
# Weapon 2): POE2T31286 (the factor unread) Ambush +2.4%, 31.76; POE2T31287 x1.40 a use, Ambush +5.3%, 32.57.
DUAL_AMBUSH_STAT = "active_skill_damage_+%_final_while_dual_wielding_when_ambushing"
DUAL_AMBUSH_CONSTANT = {"Dagger Stab": -30.0}  # (MeleeDaggerDaggerPlayer constantStats, game 27434897; every level)


def ambush_dual_factor(pct: float, dual: bool) -> float:
    """An Ambushing use's damage over a plain one's: both weapons hit at (1 + `pct` / 100) each when dual wielding."""
    if not dual or not pct:
        return 1.0
    return 2.0 * max(1.0 + number(pct) / 100.0, 0.0)


def ambush_dual(build, name: str, stats: dict) -> tuple[float, str]:
    """(ambush_dual_factor for the main skill `name`, how); (1.0, "") when it carries no DUAL_AMBUSH_STAT."""
    if not rules10.on():
        return 1.0, ""
    try:
        row = next((s.get("levelStats") or {} for s in build.call("activeSkills", levelStats=[name])["skills"]
                    if s.get("name") == name), {})
    except Exception:  # noqa: BLE001
        return 1.0, ""
    pct = number(row.get(DUAL_AMBUSH_STAT)) or number(DUAL_AMBUSH_CONSTANT.get(name))
    if not pct:
        return 1.0, ""
    if "OffHand.AverageHit" not in stats:
        stats = {**stats, **build.call("stats", fields=["OffHand.AverageHit"])}
    dual = number(stats.get("OffHand.AverageHit")) > 0
    factor = ambush_dual_factor(pct, dual)
    if not dual:
        return 1.0, f"{name}: both weapons hit separately when Ambushing, but the build doesn't dual wield: x1"
    return factor, (f"{name} Ambushing: both weapons hit separately with {-pct:g}% less damage (x2 x "
                    f"{1 + pct / 100:.2f} = x{factor:.2f} a use over the plain use's one hit; the Shades' repeats too, LOW)")


# Frozen Vortex (R10 GEMR15; GEMR14's screen row 258). 1.0 SupportFrozenVortexPlayer ("Supports any Skill that Hits,
# causing it to create an icy vortex on Shattering a target"; trigger_frozen_vortex_on_shattering_enemy) and its
# TriggeredFrozenVortexPlayer (overlay 27434897 act_int.lua 26074; constantStats base_skill_effect_duration 3000,
# active_skill_base_area_of_effect_radius 16, frozen_overkill_damage_%_dealt_per_second_as_icy_vortex 30;
# triggered_frozen_vortex.csd "Vortex deals {0}% of Overkill Damage from the Hit which Triggered it as Cold Damage over
# time"). PoB maps none (checked: overlay / vendor SkillStatMap: no icy_vortex / frozen_overkill; no reader on any lane
# tip: git grep of 'frozen vortex' / icy_vortex / frozen_overkill over builder + engine of gem-10, mech-r1, fixup-2,
# parse-3, main; poe2db not fetched: UNVERIFIED second source).
# Model (the build's own kills; no adds: 0): a Shatter is a kill of a Frozen enemy (KeywordPopups Shatter), and the
# boss's own death ends the fight, so only the preset's killable adds give vortices (bosses.kill_stats:
# AddKillsPerSecond, AddLife; a lone boss: 0, said). Kills by the main skill when the support is in its group (another
# group's kills not read: lower). Share Frozen at death: the boss's Frozen share (models.ailment_up_of) as the add's
# stand-in (LOW: an add's lower threshold freezes more easily, the lower reading). Overkill: herald-of-ash's hoa_overkill
# with no threshold (one hit H >= the add's Life L: H - L; else uniform on (0, H): H / 2), the main hit on the boss
# standing in for its hit on an add (LOW). Each vortex: 30% of the Overkill a second as Cold for 3 s, through the boss's
# Cold resistance, no damage-over-time modifiers applied (the lower reading); it hits the boss when the add dies within
# its 1.6 m (taken as yes, LOW, as Herald of Ash's). Vortices of one skill taken not to stack (only one deals damage:
# PoE's rule for a skill's own damage over time, MEDIUM): one vortex's DPS x the share of the fight one is up,
# 1 - exp(-vortices a second x 3 s). Row: stacking, vortices a second x the vortex's whole damage.
# Proof (real PoB, Ice Nova + Frozen Vortex against The King in the Mists, 5000% increased Freeze Buildup):
# POE2T31289 0.034 add kills a second x 3% Frozen, +0.1 DPS (199.76 -> 199.86); POE2T31288 (200%): the boss never
# Frozen, +0. PoB itself scored Ice Nova's hit 183.12 -> 219.52 with the support (an OVERCOUNT): the granted vortex
# is typed ChillingArea and CalcPerform's chill loop marks the enemy Chilled for any such active skill, so Ice Nova's
# quality "more vs Chilled" fired. engine/bridge.lua's initEnv hook now drops TriggeredFrozenVortexPlayer from the
# active-skill list (it never runs as a skill; this model scores it): POE2T31291 183.12 / 161.15 with and without.
FROZEN_VORTEX = "Frozen Vortex"
FV_PCT, FV_SECONDS, FV_ENTRY = 30.0, 3.0, "model-gemr15-frozen-vortex"


def frozen_vortex_model(kills: float, frozen: float, hit: float, life: float, cold_resist: float,
                        pct: float = FV_PCT, seconds: float = FV_SECONDS) -> tuple[float, float, str]:
    """(DPS on the boss, the stacking row's DPS, how) for Frozen Vortex (the note above)."""
    from builder.search import models
    if kills <= 0 or frozen <= 0 or hit <= 0 or life <= 0:
        return 0.0, 0.0, ""
    _, over, how = models.hoa_overkill(hit, life, 0.0)
    rate = kills * min(max(frozen, 0.0), 1.0)
    each = over * pct / 100 * (1 - cold_resist / 100)
    up = 1 - math.exp(-rate * seconds)
    return each * up, rate * each * seconds, (f"{rate:.3f} Shatters a second ({kills:.3f} add kills x {frozen:.0%} "
                                              f"Frozen); {how}; a vortex {each:,.0f} Cold DPS for {seconds:g} s, up "
                                              f"{up:.0%} of the fight")


def frozen_vortex(build, main, stats: dict, forbidden=frozenset()) -> tuple[float, list[dict]]:
    """(added DPS, notes) for a main group holding Frozen Vortex; (0.0, []) without it or before 1.0."""
    if not rules10.on() or main is None or FV_ENTRY in forbidden:
        return 0.0, []
    group = (build.main_group() or {}) if callable(getattr(build, "main_group", None)) else {}
    if not any(g.get("name") == FROZEN_VORTEX and g.get("enabled", True) for g in group.get("gems") or []):
        return 0.0, []
    from builder.search import bosses, models
    label = f"{FROZEN_VORTEX}: icy vortices from Shattered adds*"
    kills = number(stats.get(bosses.KILLS_STAT))
    if kills <= 0:
        return 0.0, [{"label": label, "value": "+0", "confidence": "MEDIUM", "entry": FV_ENTRY,
                      "basis": "a Shatter needs a kill: this boss has no killable adds (AddKillsPerSecond 0), and its own "
                               "death ends the fight"}]
    up, _ = models.ailment_up_of(build)
    frozen = number(up.get("Freeze"))
    got = build.call("stats", fields=["AverageHit", "MainHand.AverageHit"])
    hit = number(got.get("AverageHit")) or number(got.get("MainHand.AverageHit"))
    resist = number(build.call("getConfig")["input"].get("enemyColdResist"))
    dps, stacked, how = frozen_vortex_model(kills, frozen, hit, number(stats.get(bosses.ADD_LIFE_STAT)), resist)
    basis = (f"{how or 'no Frozen kill (the boss Frozen 0% of the fight, the adds read alike)'}; through the boss's "
             f"{resist:g}% Cold resistance, no damage-over-time modifiers (the lower reading). LOW: the add's Frozen "
             "share read as the boss's, the main hit on the boss as its hit on an add, the add dying within the "
             f"vortex's 1.6 m. Rows: vortices stacking +{stacked:,.1f} DPS; adds dying away from the boss +0")
    return dps, [{"label": label, "value": f"+{dps:,.1f} DPS", "confidence": "LOW", "entry": FV_ENTRY, "basis": basis,
                  "play": (f"Freeze and kill the boss's adds beside it with {main.name}: each Shatter leaves a vortex on "
                           f"the boss. Without adds +0; with this fight's adds +{dps:,.1f} DPS.")}]


# (GEMR15, GEMR14 row 165; an OVERCOUNT) Infernal Empowerment (SupportInfernalEmpowermentPlayer, 1.0): "Supports Skills
# that can Empower Skills other than themselves. Melee Attacks Empowered by Supported Skills will cause targets to Combust
# when Killed" (requireSkillTypes EmpowersOtherSkill; stat support_trigger_empowered_fire_explosion_on_kill). It grants
# TriggeredInfernalEmpowermentExplosionPlayer, named "Combust" (act_str; 1.6 m radius, 200 ms delay, 10% more Fire per
# Power of the corpse). PoB scores that child at its castTime 1, one a second, in Full DPS whatever kills anything: real
# PoB POE2T31293 (Sword Slash + Seismic Cry, a lone boss): Full DPS 229.71 -> 286.87 with the support (+57.2, +25%).
# Models.side_trigger_keep cut it only in an Infernal Cry group (POE2T31292: 239.17 either way, at the cry's own debuff
# share). Now the child (by its id, in any group) counts once per add killed within Combust's reach of the boss
# (bosses.adds_near, as Infernal Cry's) x the share of the main skill's uses that are Empowered by the supported skill
# (Assumptions.empowered_uses: the Warcry's own count, a Melee Attack main only): the add's killing blow read as one of
# the main skill's (LOW). A lone boss: 0 (its death ends the fight).
IE_COMBUST_ID = "TriggeredInfernalEmpowermentExplosionPlayer"
INFERNAL_EMPOWERMENT = "Infernal Empowerment"


def infernal_empowerment_keep(close: float, adds: float, share: float, melee: bool, near_how: str = "",
                              share_how: str = "") -> tuple[float, str]:
    """(the share of PoB's one-a-second Combust kept, why). `close` adds killed a second within Combust's reach of the
    boss, `adds` all adds killed a second, `share` the main skill's uses that are Empowered by the supported skill."""
    if not melee:
        return 0.0, "only Melee Attacks Empowered by the supported skill make it, and the main skill isn't one: 0"
    if adds <= 0:
        return 0.0, "no enemy but the boss dies (a lone boss; its death ends the fight): 0"
    share = min(1.0, max(share, 0.0))
    rate = max(close, 0.0) * share
    return min(1.0, rate), (f"one a kill by an Empowered Melee Attack, hitting the boss only when the add dies within "
                            f"Combust's reach of it: {max(close, 0.0):.3f} of the {adds:.3f} adds killed/s"
                            f"{f' ({near_how})' if near_how else ''} x {share:.0%} of the main skill's uses Empowered"
                            f"{f' ({share_how})' if share_how else ''} = {rate:.3f}/s (LOW: the add's killing blow read "
                            "as the main skill's)")


# (GEMR16, GEMR15's row 5 / the manager's row 191; an OVERCOUNT found, the UNDERCOUNTs named) Arcane Parry
# (ArcaneParryPlayer, 1.0, act_str; game 27434897): a Persistent Buff (30 Spirit): "While active, imbues your Parry with
# Arcane Force over time. When fully imbued, your next successful Parry will Trigger Arcane Wave, applying the Parried
# Debuff to all enemies Hit and enhancing your weapons with Mana Leech for a short duration"
# (base_cooldown_modifiable_repeat_interval_ms 4000 with cooldown_recovery_modifiers_also_apply_to_repeat_interval; poe2db
# Arcane_Parry: "Fully imbues your Parry in 4 seconds", "Modifiers to Cooldown Recovery Rate also apply to Imbuement
# rate"). Arcane Wave (ArcaneParryExplosionPlayer, an InbuiltTrigger Attack, castTime 1) grants Arcane Enhancement for
# base_skill_effect_duration 4000: "Leech {0}% of Physical Attack damage as Mana"
# (skill_grants_mana_leech_from_physical_main_hand_attack_damage_permyriad 900 at level 20, +10 a quality point).
# Before: PoB scores Arcane Wave at its castTime, one a second, in Full DPS whether anything parries (real PoB POE2T31299,
# Sword Slash + Arcane Parry 20/20: Full DPS 232.27 -> 571.54, our score the same, +339.3 DPS, x2.46; with Parry beside it
# the same). (GEMR15's POE2T31296 read 232.27 for our score: its harness kept build.stats from before the side group was
# added (0 settle rounds), so no rule zeroed it; checked: POE2T31297 / 31298 printed no entry or press scale on it.)
# Now (the cautious reading of "successful Parry": the Parry skill's parries only, RESEARCH below): its Full DPS entry is
# cut to the waves the build's parries make. Parries a second are models.parry_plan's (Parry chosen as play when it pays;
# a parry each telegraphed boss hit, one every PARRY_EVERY s, MEDIUM; Refutation isn't a Parry, R30-8). Parries come
# evenly spaced, so a wave fires at the first parry after each full imbue: every ceil(imbue / gap) x gap s (exact for
# even spacing). The imbue is 4 s / Arcane Parry's Cooldown Recovery (bridge activeSkills cooldownRecovery). No Parry
# skill, or a plan that doesn't parry: 0, said. Arcane Enhancement: its Mana Leech at the share of the fight it is up,
# min(1, waves x its duration), as a line PoB reads ("Leech N% of Physical Attack Damage as Mana", ModCache
# PhysicalDamageManaLeech: all Physical Attack damage, where the game's stat names the main hand: an overcount with an
# off-hand weapon, LOW; a Shield user's off hand deals none).
# Not counted (named): the waves' value in whether parrying pays (parry_plan doesn't weigh them: an UNDERCOUNT where
# they'd tip it); the other reading of "successful Parry" (any active block, e.g. Raise Shield; the skill adds
# skill_grants_maximum_active_block_distance_+ 40), given as a row; the Parried the wave applies (the parry that
# triggers it already applies it).
ARCANE_WAVE_ID = "ArcaneParryExplosionPlayer"
ARCANE_PARRY = "Arcane Parry"
ARCANE_WAVE = "Arcane Wave"
ARCANE_IMBUE = 4.0  # base_cooldown_modifiable_repeat_interval_ms 4000
ARCANE_ENHANCEMENT = 4.0  # Arcane Wave's base_skill_effect_duration 4000
ARCANE_LEECH_STAT = "skill_grants_mana_leech_from_physical_main_hand_attack_damage_permyriad"


# (R10 GEMR18, AUDIT100 A67-391) "your Parry" is the Parry skill (a buckler's) OR 1.0's dual-sword Parry: mech-r1 models
# the latter with no skill named Parry (mechr1.SWORD_PARRY_KEY in the build's parried_seconds, ParrySwordPlayer), and
# its parry_plan reads it as the buckler Parry (sword_src). Reading only a skill named "Parry" gave a dual-sword
# Arcane Parry build 0 waves after the merge (an UNDERCOUNT). Refutation stays out (not a Parry, R30-8; GEMR16's note).
SWORD_PARRY_KEY = "Parry (dual Swords)"  # (mech-r1's mechr1.SWORD_PARRY_KEY; imported from there when present)


def arcane_parry_source(skills, stats: dict | None = None) -> bool:
    """(GEMR18) whether the build makes the Parries Arcane Parry imbues: the Parry skill, or the dual-sword Parry in
    stats["_parried_seconds"] (mech-r1's key)."""
    try:
        from builder.search.mechr1 import SWORD_PARRY_KEY as key
    except ImportError:  # (gem-10 before the merge with mech-r1)
        key = SWORD_PARRY_KEY
    if any(getattr(s, "name", None) == "Parry" for s in skills or []):
        return True
    return key in ((stats or {}).get("_parried_seconds") or {})


def arcane_wave_rate(parries: float, recovery: float = 1.0) -> tuple[float, float]:
    """(Arcane Waves a second, the imbue seconds) from `parries` successful Parries a second (evenly spaced) and Arcane
    Parry's Cooldown Recovery multiplier."""
    imbue = ARCANE_IMBUE / max(number(recovery) or 1.0, 0.1)
    if number(parries) <= 0:
        return 0.0, imbue
    gap = 1.0 / number(parries)
    return 1.0 / (whole_steps(imbue / gap) * gap), imbue


def arcane_wave_model(parries: float, recovery: float, pob_rate: float, entry: float, leech_pct: float,
                      duration: float, plan_how: str) -> tuple[dict, list[dict], list[dict]]:
    """({"Arcane Wave": DPS to cut}, mods, notes). `pob_rate`: PoB's waves a second (its useRates speed), `entry`: its
    Full DPS entry, `leech_pct`: Arcane Enhancement's Mana Leech %, `duration`: its seconds."""
    waves, imbue = arcane_wave_rate(parries, recovery)
    keep = min(1.0, waves / pob_rate) if pob_rate > 0 else 0.0
    cuts = {ARCANE_WAVE: entry * (1 - keep)} if entry > 0 and keep < 1 else {}
    duration = number(duration) or ARCANE_ENHANCEMENT
    up = min(1.0, waves * duration)
    mods = [models_line("Leech 1% of Physical Attack Damage as Mana", leech_pct * up)] if up > 0 and leech_pct > 0 else []
    every = (f"{waves:.3f}/s (a parry every {1 / number(parries):.2f} s, the imbue {imbue:.2f} s: the first parry after "
             f"each full imbue)") if waves > 0 else "0"
    alt = entry / pob_rate / imbue if pob_rate > 0 else 0.0
    note = {
        "label": "Arcane Parry's Arcane Wave at the build's parries*", "entry": "model-gemr16-arcane-wave",
        "value": f"{entry * keep:,.1f} DPS (PoB's {entry:,.1f} at {pob_rate:g}/s x {keep:.0%})",
        "confidence": "MEDIUM (the parry plan's cadence)",
        "basis": (f"a wave at the next successful Parry after each full imbue ({ARCANE_IMBUE:g} s / its Cooldown Recovery "
                  f"x{number(recovery) or 1.0:.2f} = {imbue:.2f} s): {every}. Parries: "
                  + (plan_how or "no Parry skill in the build (Arcane Parry imbues your Parry; it parries nothing itself)")
                  + ". Read as the Parry skill's parries only (the cautious reading: whether any active block, e.g. Raise "
                  f"Shield, counts as a 'successful Parry' is UNVERIFIED; at one wave each imbue it would be {alt:,.1f} "
                  "DPS: not counted). The waves aren't weighed in whether to parry (an UNDERCOUNT where they'd tip it). "
                  f"Arcane Enhancement: Leech {leech_pct:g}% of Physical Attack damage as Mana for {duration:g} s a wave, "
                  f"up {up:.0%} of the fight (given as {leech_pct * up:.2f}% all fight; the game's line names the main "
                  "hand, PoB's all Physical Attack damage: LOW)"),
        "play": ("Parry the boss's telegraphed hits with Arcane Parry up: each parry after a full imbue sends an Arcane "
                 f"Wave. Without parrying: 0; as built: {entry * keep:,.1f} DPS" if waves > 0 else
                 "Arcane Wave needs a successful Parry: with no Parry in use it never fires (0 DPS, no Mana Leech)")}
    return cuts, mods, [note]


def models_line(text: str, scale: float) -> dict:
    from builder.search import models

    return models.line(text, scale)


# (GEMR16, GEMR15's open UNDERCOUNT on row 193) Blood Rage's quality: damage_+%_if_consumed_frenzy_charge_recently, 1 a
# quality point (act_str BloodRagePlayer qualityStats; stat_descriptions: "{0}% increased Damage if you've consumed a
# Frenzy Charge Recently"; poe2db Blood_Rage: "(0-20)% increased Damage if you've consumed a Frenzy Charge Recently").
# PoB gives it no mapping (checked: the stat id over the 27434897 overlay's Data and vendor PoB's SkillStatMap: only the
# skill, its description and ModScalability), and no reader on any lane tip (checked: git grep of the id and its text over
# builder / engine of gem-10, main, mech-r1, parse-3, items-17, roles-1, fixup-2, pbexport-8, rel-6, seedfix-1, 16 Dec).
# No 1.0 Mod carries the stat (checked: builder/data and the overlay's Data; vendor 0.5 PoB's ModCache 3677 parses the
# item text as Multiplier:RemovableFrenzyCharge, i.e. while holding one). Read as the player's damage (its words say
# "you", and Blood Rage deals no damage itself; whether a non-damaging skill's quality reaches your other skills is
# UNVERIFIED: RESEARCH; the skill-only reading is 0, a row). "Recently" is the past 4 s; the share of the fight a Frenzy
# Charge was consumed in it is min(1, 4 x the charge model's Frenzy consumed a second) (build.charge_flow["Frenzy"],
# evenly spaced uses, as models.frenzy_poison_duration_mods: MEDIUM). No consumer: 0, said. Blood Rage itself consumes
# Rage, not Frenzy Charges.
BLOOD_RAGE_QUALITY_STAT = "damage_+%_if_consumed_frenzy_charge_recently"


def blood_rage_quality_mods(value: float, flow: tuple | None) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Blood Rage's quality line; `value` its % (the gem's level stat), `flow` (Frenzy Charges
    consumed a second, how) or None."""
    if number(value) == 0:
        return [], []
    rate = max(number(flow[0]), 0.0) if flow else 0.0
    share = min(1.0, 4.0 * rate)
    label = f"Blood Rage's quality: {value:g}% increased Damage if you've consumed a Frenzy Charge Recently*"
    if share <= 0:
        return [], [{"label": label, "value": "+0", "confidence": "MEDIUM", "entry": "model-gemr16-blood-rage-quality",
                     "basis": "nothing in the build consumes Frenzy Charges (or none are made): +0. PoB reads none of it",
                     "play": "Consume a Frenzy Charge at least every 4 s to turn it on"}]
    return [models_line("1% increased Damage", value * share)], [{
        "label": label, "value": f"+{value * share:.1f}% Damage on average", "confidence": "MEDIUM-LOW",
        "entry": "model-gemr16-blood-rage-quality",
        "basis": (f"{rate:.2f} Frenzy Charges consumed a second ({flow[1]}): one in the past 4 s {share:.0%} of the fight "
                  f"(evenly spaced uses), so +{value:g}% x {share:.0%} on all your damage. PoB reads none of it. Read as "
                  "your damage (its words say 'you'; Blood Rage deals none itself): UNVERIFIED; if it applied only to "
                  "Blood Rage it would be +0"),
        "play": f"Consume a Frenzy Charge at least every 4 s: without it +0, with it +{value:g}% Damage"}]


# (GEMR16, found on the Blood Rage quality proof POE2T31303: Sword Slash + Ferocity held 2.3 Frenzy Charges with
# build.charge_flow empty, an UNDERCOUNT of Frenzy spent (an OVERCOUNT of Frenzy held) and every "consumed a Frenzy Charge"
# reader at 0) Supports that make the skills they support spend a charge a use. PoB adds the flag at run time
# (addSkillTypes SkillConsumes<Kind>ChargesOnUse); Conditions' consumer scan reads the gem data's static types, so it saw
# none of them (Creeping Chill and Potential have their own by-name readers there; Quench this module's quench_skills).
# Every skill in the 27434897 overlay whose addSkillTypes holds SkillConsumes<Kind>ChargesOnUse (checked:
# scratch/gemr16/q_addcons.py over Data/Skills): Ferocity, Tumult (Frenzy), Abiding Hex, Creeping Chill, Potential (Power),
# Jagged Ground, Rally (Endurance). Read here, one charge a use (each description: "consume a Frenzy / Power Charge on
# use"), on the skills sharing an enabled group with the support that it can support (its requireSkillTypes; its
# excludeSkillTypes' Triggered / Persistent / UsedByProxy / already consuming that charge): Ferocity, Tumult, Abiding Hex.
# Not here (named): Rally ("Consume all Endurance Charges on use") and Jagged Ground ("consume Endurance Charges"), whose
# count a use isn't one: FOR the charge model's lane.
SUPPORT_CONSUMES = {"Ferocity": ("Frenzy", frozenset({"Hit"}), frozenset()),
                    "Tumult": ("Frenzy", frozenset({"Hit"}), frozenset()),
                    "Abiding Hex": ("Power", frozenset({"AppliesCurse"}), frozenset({"Aura"}))}
SUPPORT_CONSUMES_EXCLUDED = frozenset({"Triggered", "Persistent", "UsedByProxy"})
# The tool's gem types carry no "Hit" for most hitting skills (Sword Slash: Attack, Damage, Melee; POE2T31305), so a
# "Hit" requirement reads Hit, Attack or Damage (as r10_models10's boost_support_skill: a Damage skill read as hitting)
HIT_LIKE = frozenset({"Hit", "Attack", "Damage"})


def support_consumers(groups: list[dict], gem_types: dict) -> dict[str, list[str]]:
    """{charge kind: the skills an enabled SUPPORT_CONSUMES support makes spend one a use} over the enabled groups."""
    found: dict[str, list[str]] = {}
    for g in groups or []:
        if g.get("enabled") is False:
            continue
        names = [n["name"] for n in g.get("gems") or [] if n.get("enabled", True)]
        for support in names:
            if support not in SUPPORT_CONSUMES:
                continue
            kind, need, out = SUPPORT_CONSUMES[support]
            for n in names:
                types = set(gem_types.get(n) or ())
                fits = types & (HIT_LIKE if "Hit" in need else need)  # (HIT_LIKE holds PoB's "Damage", the 1.0 Hit)
                if (n in SUPPORT_CONSUMES or not fits or types & (SUPPORT_CONSUMES_EXCLUDED | out)
                        or f"SkillConsumes{kind}ChargesOnUse" in types):
                    continue
                if n not in found.setdefault(kind, []):
                    found[kind].append(n)
    return found


# (GEMR16) Ferocity's Skill Speed at the share of the main skill's uses that consume a Frenzy Charge. Its 1.0 data
# (sup_dex SupportFerocityPlayer): skill_consume_frenzy_charge_to_gain_skill_speed_+%_final 40, "Supported Skills will
# consume a Frenzy Charge on use if possible, and will gain significant Skill Speed if they do". PoB maps it as Speed MORE
# under MultiplierThreshold RemovableFrenzyCharge >= 1: all of it while the build holds a charge, none otherwise. With
# Ferocity now a consumer (SUPPORT_CONSUMES), a build whose sources can't keep up holds none (POE2T31306: 0.17 Frenzy/s
# made, 0.88/s asked, held 2.3 -> 0), so PoB gave none of it; before, it gave all of it on every use (an OVERCOUNT where
# the charges ran short). Now: 40% x the share of its uses that find a charge (the charge model's flow,
# conditions.charges_reaching / its asks, a round behind), as r10_models10.potential_mods, and PoB's own part divided out
# (a MORE: (1 + 0.4 x share) / (1.4 if PoB holds one, else 1)). Not read (named): ConsumedFrenzyChargeEffect (PoB's
# scalar on it: increased effect of consumed Frenzy Charges); Ferocity on a skill other than the main skill.
FEROCITY = "Ferocity"
FEROCITY_STAT = "skill_consume_frenzy_charge_to_gain_skill_speed_+%_final"
FEROCITY_MORE = 40.0


def ferocity_mods(main_name: str | None, reached: float, asks: float, more: float, pob_held: float,
                  how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Speed MORE on the main skill so its Ferocity speed is `more` x the share of its uses that find a
    Frenzy Charge (`reached` / `asks` a second), PoB's own (all of it at `pob_held` >= 1) divided out."""
    from builder.search.models import raw_mod

    if not main_name or more <= 0:
        return [], []
    share = min(max(reached / asks, 0.0), 1.0) if asks > 0 else 0.0
    pob_on = number(pob_held) >= 1 - 1e-6
    factor = (1 + more / 100 * share) / ((1 + more / 100) if pob_on else 1.0)
    value = (factor - 1) * 100
    mods = [raw_mod("Speed", "MORE", value, skill=main_name)] if abs(value) > 1e-6 else []
    return mods, [{"label": "Ferocity: Skill Speed on uses that consume a Frenzy Charge*", "entry": "model-gemr16-ferocity",
                   "value": f"x{1 + more / 100 * share:.3f} Skill Speed ({more:g}% x {share:.0%} of uses; PoB: "
                            f"x{1 + more / 100 if pob_on else 1:.2f}, {number(pob_held):.1f} held)",
                   "confidence": "MEDIUM" if share > 0 else "LOW",
                   "basis": (how + "; PoB gives the speed to every use while a charge is held, none otherwise: corrected "
                             "to the uses that find one. Not read: increased effect of consumed Frenzy Charges"),
                   "play": ("Ferocity spends a Frenzy Charge each use: feed it a Frenzy source. Without charges: "
                            f"x1.000; as built: x{1 + more / 100 * share:.3f}")}]


# (GEMR16, row 3) Wasting Hex (SupportWastingHexPlayer, 1.0): "Supported Skills Trigger Wasting Torment on each target
# they curse to inflict a damaging Debuff"; Wasting Torment (TriggeredWastingHexPlayer, act_int; poe2db Wasting_Hex):
# "Inflicts Accursed Wasting on the target, dealing Chaos Damage over time", base_chaos_damage_to_deal_per_minute,
# base_skill_effect_duration 8000 ("Debuff duration is 8 seconds"). PoB counts its DoT always up in the curse group's
# Full DPS (POE2T31308, Sword Slash + Despair / Wasting Hex in Full DPS: PoB 232.27 -> 602.55, our score 587.95, "Full DoT
# DPS" 366.6), whatever the curse's landings. No reader of ours (checked: "Wasting" over gem-10's builder / engine). As
# Decaying Hex's 0.5 Profane Decay (models.profane_decay_model, the same shape): each landing of the supported curse
# (models.curse_landings: recast by hand once a duration, let run out, Hexblast, triggered) triggers it, so it is up
# min(1, landings x its duration); one debuff on the boss (the strongest counted when several curses carry the support:
# re-applying the same debuff refreshes it, MEDIUM, as R35-19's Decay); the score's added source is that less PoB's own
# always-up count where the group is scored. Re-cursing an already-cursed boss read as a new landing (R35-18's
# reading, MEDIUM-LOW), as Decay's.
WASTING_TORMENT = "Wasting Torment"
WASTING_SECONDS = 8.0
WASTING_ENTRY = "model-gemr16-wasting-torment"


def wasting_torment_model(parts: list[dict]) -> tuple[float, list[dict]]:
    """(added DPS, notes) for Wasting Torment; `parts` as profane_decay_model's: {"curse", "dot", "seconds",
    "landings", "how", "in_full"}."""
    if not parts:
        return 0.0, []
    counted = sum(max(number(p.get("dot")), 0.0) for p in parts if p.get("in_full"))
    rows, values = [], []
    for p in parts:
        dot = max(number(p.get("dot")), 0.0)
        seconds = max(number(p.get("seconds")), 0.0) or WASTING_SECONDS
        landings = max(number(p.get("landings")), 0.0)
        up = min(1.0, landings * seconds)
        values.append(dot * up)
        rows.append(f"{p.get('curse')}: {p.get('how')}: {landings:.3f} landings a second x {seconds:.3g} s = up {up:.0%}, "
                    f"at {dot:,.1f} a second = {dot * up:,.1f}")
    best = max(values)
    return best - counted, [{
        "label": "Wasting Hex: Wasting Torment on the cursed boss*", "value": f"{best:,.1f} DPS",
        "confidence": "MEDIUM" if best > 0 else "LOW", "entry": WASTING_ENTRY,
        "basis": ((f"PoB counts {counted:,.1f} (always up in each curse group in Full DPS), so {best - counted:+,.1f} is "
                   "added. " if counted > 0 else "PoB's isn't scored here. ")
                  + "Each time the supported curse Curses the boss it triggers Wasting Torment, Chaos damage over time "
                  f"for {WASTING_SECONDS:g} s: " + "; ".join(rows)
                  + ("; one debuff counted (the strongest; MEDIUM)" if len(parts) > 1 else "")
                  + ". A recast on a cursed boss read as a new landing (MEDIUM-LOW)"),
        "play": (f"Recast the Wasting Hex curse before Wasting Torment's {WASTING_SECONDS:g} s run out. With it: "
                 f"{best:,.1f} DPS; without a curse landing: 0")}]


# (GEMR16, row 3; an OVERCOUNT where no Fire Spell is used, an UNDERCOUNT with several Spirits up) Spirits of Solerai
# (SpiritsOfSoleraiPlayer, 1.0 act_int; poe2db Spirits_of_Solerai): a Persistent Buff (30 Spirit): "While active, Fire
# Spells you or your Meta Minions use will also manifest a Spirit of Solerai for a short time. These invulnerable Spirits
# seek out enemies and cast your Spiritfire Spell"; base_skill_effect_duration 12000 ("Spirit duration is 12 seconds"),
# base_number_of_spirits_of_solerai_allowed (Limit 9 at level 20), skill_raging_spirits_max_per_action 1 ("Maximum 1
# Spirit summoned per Spell cast"; poe2db: "Fire Area Spells summon a Spirit on use", "Fire Projectile Spells summon a
# Spirit on first target Hit"). Spiritfire (SpiritsOfSoleraiSpell, castTime 1, UsedByProxy). PoB maps neither the limit nor
# the duration (checked: vendor SkillStatMap and the overlay's skill: no statMap) and scores Spiritfire as one caster at
# its castTime in Full DPS whatever casts Fire Spells: POE2T31308, Sword Slash + Spirits of Solerai + a Fireball pressed 0
# times: Spiritfire 21.3 DPS kept (232.27 -> 253.49). Now: Spirits up = min(limit, the build's Fire Spell uses a second x
# the Spirit duration) (each use one Spirit, MEDIUM: a Projectile Spell's on its first Hit, its uses read as hits on the
# boss; triggered spells aren't "used", the game's Trigger definition), each casting Spiritfire at PoB's one-caster rate
# (a Spirit's cast rate isn't published). The headline is the cautious reading, at most PoB's one caster (Spirits up
# below 1: PoB's entry cut; above 1: PoB's kept): whether each Spirit casts Spiritfire throughout its 12 s is
# UNVERIFIED (RESEARCH), and that reading (all Spirits up casting; POE2T31311, Fireball main: 6.46 Spirits, +132.6 DPS
# over PoB's 20.5) is a not-counted row.
# Uses: preview.buried._uses (the main skill's own share, else its group's chosen rate). No Fire Spell used: 0, said.
# Meta Minions' Fire Spells aren't read (an UNDERCOUNT for a Demon Magus build, named).
SPIRITFIRE_ID = "SpiritsOfSoleraiSpell"
SPIRITFIRE = "Spiritfire"
SPIRITS_OF_SOLERAI = "Spirits of Solerai"
SOLERAI_LIMIT_STAT = "base_number_of_spirits_of_solerai_allowed"
SOLERAI_SECONDS = 12.0


def solerai_spirits(uses: dict[str, tuple[float, str]], limit: float, seconds: float) -> tuple[float, str]:
    """(Spirits of Solerai up on average, how) from {Fire Spell: (uses a second, how)}, the limit and their seconds."""
    total = sum(max(number(u), 0.0) for u, _ in uses.values())
    seconds = number(seconds) or SOLERAI_SECONDS
    up = min(max(number(limit), 1.0), total * seconds)
    parts = ", ".join(f"{n} {number(u):.2f}/s ({h})" for n, (u, h) in uses.items()) or "no Fire Spell used"
    return up, (f"{total:.2f} Fire Spell uses a second ({parts}) x {seconds:g} s, at most {number(limit):g}: "
                f"{up:.2f} Spirits up")


def spirits_of_solerai_model(entry: float, spirits: float, how: str) -> tuple[dict, float, list[dict]]:
    """({"Spiritfire": DPS to cut}, added DPS, notes): PoB's one-caster `entry` x `spirits` up."""
    kept = min(spirits, 1.0)
    cut = {SPIRITFIRE: entry * (1 - kept)} if kept < 1 and entry > 0 else {}
    added = 0.0  # (the cautious headline: at most PoB's one caster; the many-Spirits reading a row below)
    notes = [{
        "label": "Spirits of Solerai: Spiritfire at the Spirits your Fire Spells make*",
        "value": f"{entry * kept:,.1f} DPS (PoB's {entry:,.1f} for one Spirit x {kept:.2f})",
        "confidence": "MEDIUM-LOW", "entry": "model-gemr16-spirits-of-solerai",
        "basis": (how + ". Counted at most PoB's one Spirit casting (the cautious reading: how often a Spirit casts "
                  "Spiritfire isn't published, UNVERIFIED). PoB scores one Spirit whatever casts Fire Spells. Meta "
                  "Minions' Fire Spells not read"),
        "play": ("Cast Fire Spells: each makes a Spirit of Solerai for 12 s. Without Fire Spells: 0; as built: "
                 f"{entry * kept:,.1f} DPS")}]
    if spirits > 1:
        notes.append({"label": "Spirits of Solerai if every Spirit up casts throughout (not counted)",
                      "value": f"{entry * spirits:,.1f} DPS", "confidence": "LOW", "entry": "model-gemr16-spirits-of-solerai",
                      "basis": (f"{spirits:.2f} Spirits up each casting Spiritfire at PoB's one-caster rate: "
                                f"{entry * spirits - entry:+,.1f} DPS over the headline (RESEARCH: a Spirit's casts)")})
    return cut, added, notes


# (GEMR16, row 3; an OVERCOUNT: PoB's always-up DoT, 537 DPS at level 20) Blood Pool (TriggeredSandDiskBloodGroundPlayer,
# 1.0 other.lua; poe2db Blood_Pool): "Creates an area of Blood Ground when your Sand Disks expire, matching the size of
# the Sand Disk"; base_physical_damage_to_deal_per_minute, base_skill_effect_duration 4000. What grants THIS skill in
# the 1.0 files: the sword suffix ConquerorsSwordVampiricSandDisks1 ("Trigger Blood Pool when your Sand Disks expire",
# sand_disk_trigger_blood_ground_on_end; checked: every Mods row's Stat1-4 against that Stats row, game 27434897,
# scratch/gemr16/q_bp2.py; poe2db's page names no source; RESEARCH120 B10 item 1). (GEMR19, RESEARCH120 B10) Blood GROUND
# has other makers, each its own skill with its own DoT, not this skill's trigger: Blade Plunge used from Blood Stance
# (BladePlungePlayer's "Blood Ground" set, "creates Blood Pools ... around the Buried Blades": PoB calculates it as a
# Blade Plunge set; mech-r1's stance-variant work, mechr1.py "Not read: Blade Plunge's Blood Ground"), Vaal Standard's
# Blood Fields (CulturalBannerVaalBloodPoolPlayer: preview/knight.py's model), Blood Nova's Blood Ground (Sevira's
# Devotion: not read) and monster-made ground (B10 items 2-5). So this skill's rate stays the Sand Disk expiries; where
# a build holds two makers, whether their grounds' DoTs stack on the boss is UNVERIFIED (each is counted by its own
# model: an upper side, said in the note). PoB counts its DoT always up in Full DPS ("Full DoT DPS"):
# POE2T31308, Sword Slash + Blood Pool in Full DPS 232.27 -> 769.17 in our score too (x3.3), with no Sand Disk made.
# Now: Blood Ground up min(1, expiry events a second x its duration) (grounds overlap, not stack: one DoT, MEDIUM),
# the boss taken inside it (LOW: where a disk ends isn't modelled); expiries are the build's Sand Disks
# (preview.buried.disk_supply: each disk expires once; Sand Scour's 3 a use one event), so no Sand Disk: 0, said. The
# score's added source is that less PoB's always-up count where scored. Sand Disk makers disk_supply doesn't read yet
# (mech-r1's MECHR4 rewrite: Sword Slash / Perforate from Sand Stance, Gladiator's Prowess, the Glory disk) are an
# UNDERCOUNT here until it merges.
BLOOD_POOL = "Blood Pool"
BLOOD_POOL_ID = "TriggeredSandDiskBloodGroundPlayer"
BLOOD_POOL_SECONDS = 4.0


# (GEMR19, RESEARCH120 B33, MEDIUM) Blood Ground from several makers does NOT stack on the boss: one 'Blood' ground type
# with one debuff (architect_ground_blood, MergeMode 3; KW 174: debuffs of the same type don't stack), so only the
# strongest DoT applies. blood_ground_dps: the makers' (DoT, uptime) taken independent in time, each counted only while
# no stronger one is up (at full uptimes: the max, never the sum). Blood Pool adds what it brings beyond the build's other
# counted makers (Knight's Vaal Standard Blood Fields: build.vaal_blood_ground, a round behind).
def blood_ground_dps(makers) -> float:
    """The boss's Blood Ground DPS from [(DoT a second, uptime 0..1), ...]: the strongest up at each moment (B33)."""
    total, none_stronger = 0.0, 1.0
    for dot, up in sorted(((max(number(d), 0.0), min(max(number(u), 0.0), 1.0)) for d, u in makers), reverse=True):
        total += dot * up * none_stronger
        none_stronger *= 1 - up
    return total


def coagulation_for(build, texts) -> tuple[float, str]:
    """(GEMR38, the manager 17 Dec 07:18 from MECHR21, an UNDERCOUNT) Coagulation's factor on the build's Blood Ground
    DoT (mech-r1's mechr1.coagulation_scale: 'Increases and reductions to Magnitude of Bleeding also apply to Blood
    Ground damage over time', PoB leaves it out) over the build's increased Bleeding Magnitude; (1.0, "") without the
    line or the reader."""
    from builder.search import mechr1

    scale, line = getattr(mechr1, "coagulation_scale", None), getattr(mechr1, "COAGULATION_LINE", None)
    if scale is None or line is None or not any(line.match(str(t).strip()) for t in texts or ()):
        return 1.0, ""
    field = mechr1.BLEED_MAGNITUDE_INC_FIELD
    try:
        inc = number(build.call("stats", fields=[field]).get(field))
    except Exception:  # (a stand-in build)
        inc = 0.0
    return scale(texts, inc)


def blood_pool_model(dot: float, seconds: float, events: float, events_how: str, counted: float,
                     others: list[tuple[float, float, str]] | None = None,
                     scale: tuple[float, str] = (1.0, "")) -> tuple[float, list[dict]]:
    """(added DPS, notes): Blood Pool's DoT `dot` x its Blood Ground's uptime from `events` disk expiries a second,
    less PoB's `counted` always-up figure; with `others` [(DoT, uptime, name)] (the build's other counted Blood Ground
    makers), only what it adds beyond them (blood_ground_dps: the strongest applies, B33). (GEMR38) `scale` (factor,
    how): Coagulation's on the DoT (coagulation_for; PoB's counted figure stays raw). The note's "ground" holds
    (DoT, uptime) for the build field (build.blood_pool_ground)."""
    seconds = number(seconds) or BLOOD_POOL_SECONDS
    dot = max(number(dot), 0.0) * max(number(scale[0]), 0.0)
    up = min(1.0, max(number(events), 0.0) * seconds)
    alone = max(number(dot), 0.0) * up
    others = [o for o in (others or []) if number(o[0]) > 0 and number(o[1]) > 0]
    pairs = [(o[0], o[1]) for o in others]
    have = blood_ground_dps([(dot, up)] + pairs) - blood_ground_dps(pairs) if others else alone
    beside = (f" With {', '.join(f'{o[2]} ({number(o[0]):,.1f} a second, up {number(o[1]):.0%})' for o in others)} also "
              f"under the boss, only the strongest Blood Ground applies (RESEARCH120 B33, MEDIUM: one ground debuff): "
              f"{have:,.1f} beyond them (alone {alone:,.1f}).") if others else ""
    return have - counted, [{
        "label": "Blood Pool: Blood Ground where Sand Disks expire*", "value": f"{have:,.1f} DPS",
        "confidence": "MEDIUM-LOW" if up > 0 else "MEDIUM", "entry": "model-gemr16-blood-pool",
        "ground": (dot, up),
        "basis": (f"{events:.3f} Sand Disk expiries a second ({events_how}) x {seconds:g} s = Blood Ground up {up:.0%} "
                  f"(overlapping grounds one DoT), at {dot:,.1f} a second"
                  + (f" ({scale[1]})" if scale[1] else "") + f"; the boss taken inside it (LOW).{beside} "
                  + (f"PoB counts {counted:,.1f} always up, so {have - counted:+,.1f} is added. " if counted > 0 else "")
                  + "Sand Disk makers not read yet (Sword Slash / Perforate from Sand Stance, Gladiator's Prowess, "
                  "the Glory disk) would add to it (an UNDERCOUNT where the build has them). Other Blood Ground "
                  "(Blade Plunge from Blood Stance, Vaal Standard's Blood Fields, Blood Nova) is its own skill's; "
                  "they don't stack (B33): Vaal Standard's is read here; Blade Plunge's Blood Ground set (PoB's own "
                  "Blade Plunge entry) isn't combined with it yet (an OVERCOUNT where both are under the boss)"),
        "play": ("Make Sand Disks near the boss: each one that expires leaves Blood Ground for 4 s. Without Sand Disks: "
                 f"0; as built: {have:,.1f} DPS")}]


# Electrocution Trap's "secondary explosions" (GEMR16; the manager 16 Dec 21:19, row 3's trap item). ElectrocutionTrapPlayer
# (1.0 overlay act_dex.lua; the game's GrantedEffectStatSetsPerLevel for its one stat set, game 27434897) carries
# freezing_trap_number_of_secondary_explosions (4 at level 1, 5 from 9, 6 from 17): Freezing Trap's stat, and only
# Freezing Trap's stat description scope (freezing_trap.lua "Creates {0} small explosions") gives it text; the
# electrocution_trap scope has none, so the card shows no line for it (poe2db Electrocution_Trap, read 16 Dec, lists only
# the raw key "freezing trap number of secondary explosions [5,6]"; its description names no explosions). Freezing Trap
# deals its small explosions through its own "Small Explosions" stat set; Electrocution Trap has no such set, so the
# explosions would have no damage of their own. Headline: PoB's one blast a Trigger, as it is (UNVERIFIED that the
# explosions happen; RESEARCH). Row, not counted: each explosion a full blast on the boss (an upper bound).
# Not read here: "Any Impale on targets Hit is Electrified" (no stat in the files; MECHR1's Electrified Impale model on
# mech-r1 names it as an UNDERCOUNT; to read after TRAIN185 brings that bridge field in).
ELECTROCUTION_TRAP = "Electrocution Trap"
ELECTROCUTION_TRAP_EXPLOSIONS_STAT = "freezing_trap_number_of_secondary_explosions"


def electrocution_trap_rows(blast_dps: float, explosions: float) -> list[dict]:
    """Notes (no mod): Electrocution Trap's unexplained secondary explosions as a not-counted row (see above)."""
    n = max(number(explosions), 0.0)
    if blast_dps <= 0 or n <= 0:
        return []
    return [{"label": f"{ELECTROCUTION_TRAP}: {n:g} secondary explosions (not counted)*", "value": f"{blast_dps:,.1f} DPS",
             "confidence": "LOW", "entry": "model-gemr16-electrocution-trap-explosions",
             "basis": (f"Its blast carries Freezing Trap's stat for {n:g} small explosions, but no text and no damage set "
                       f"for them (the card shows none): counted as PoB's one blast, {blast_dps:,.1f} DPS (UNVERIFIED that "
                       f"they happen). If each were a full blast on the boss: up to {blast_dps * (1 + n):,.1f} DPS (not "
                       f"counted). Its Electrified Impales aren't read yet (an UNDERCOUNT where the build Impales).")}]


# Blade of Night's Ambushing set (GEMR17, row 4; an OVERCOUNT x1.4 on a build with no Stealth): the 1.0 overlay act_dex
# BladeOfNightPlayer: "Cleave with your dagger ... When Ambushing, dash to your target and Hit all enemies within a wide
# swathe"; its sets "Normal Strikes", "Ambushing" (40% more Attack Speed) and "Hidden" (poe2db Blade_of_Night, read 16 Dec:
# the same lines). Real PoB (POE2T31323, its dagger skeleton, no Stealth source) calculated the Ambushing set (33.5 DPS)
# over Normal Strikes (24.0): every use as an Ambush. An Ambush is an Attack used from Stealth (preview.stealth, poe2db
# Ambushing), so a share a of the uses Ambush: preview.stealth's own rate (ambush_model's AMBUSH_SHARE on its note; no
# Stealth source: 0). Each kind of use scored from its set (setRates: damage a use = TotalDPS / Speed, time a use =
# 1 / Speed): DPS = ((1 - a) D_n + a D_a) / ((1 - a) / S_n + a / S_a), against the scored set's, as DPS MORE (the
# stance-variant way). With a = 0 and the Ambushing set scored, held 10% under Normal Strikes so the search keeps it
# (FIRESTORM_BOLTS_MARGIN). Its other readers: preview.stealth's Darkness / Shade more on the Ambushing uses (applies on
# top, a separate effect, no double count: it reads no set). Shadow Assault's Ambush (skips to the Final Strike, "Hidden"
# set) scored the same as its Strikes on POE2T31323 (15.0 / 15.0): nothing to cut, not modelled (its Shade from the
# Final Strike is preview.skills' row).
AMBUSH_SETS = {"Blade of Night": ("Normal Strikes", "Ambushing")}
AMBUSH_SET_ENTRY = "model-gemr17-ambush-sets"


def ambush_set_model(name: str, scored: str | None, sets: list[dict], share: float) -> tuple[float, dict, str]:
    """(DPS factor on the scored set, set shares, how) for AMBUSH_SETS' skill: a share of its uses Ambushing."""
    from builder.search import models
    plain_label, amb_label = AMBUSH_SETS[name]
    by = {x.get("label"): x for x in sets}
    plain, amb, now = by.get(plain_label) or {}, by.get(amb_label) or {}, by.get(scored) or {}
    sn, sa = number(plain.get("Speed")), number(amb.get("Speed"))
    dn = number(plain.get("TotalDPS")) / sn if sn > 0 else 0.0
    da = number(amb.get("TotalDPS")) / sa if sa > 0 else 0.0
    dps_now = number(now.get("TotalDPS"))
    a = max(0.0, min(1.0, number(share)))
    if dps_now <= 0 or sn <= 0 or (a > 0 and sa <= 0):
        return 1.0, {}, ""
    time = (1 - a) / sn + (a / sa if a > 0 else 0.0)
    mix = ((1 - a) * dn + a * da) / time
    factor = mix / dps_now
    if scored == amb_label and a <= 0:
        factor *= models.FIRESTORM_BOLTS_MARGIN
    how = (f"{a:.0%} of uses Ambush ({amb_label}: {da:,.1f} a use at {sa:.2f}/s), the rest {plain_label} ({dn:,.1f} a "
           f"use at {sn:.2f}/s): {mix:,.1f} DPS against the {scored} set's {dps_now:,.1f}")
    return factor, {plain_label: 1 - a, amb_label: a}, how


def ambush_set_for(build, main, ambush_notes: list[dict], forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """Assumptions' hook (after preview.stealth.ambush_model): AMBUSH_SETS' main at the build's Ambush share."""
    from builder.preview import stealth
    from builder.search import models
    if main is None or main.name not in AMBUSH_SETS or AMBUSH_SET_ENTRY in forbidden or main.group is None:
        return [], []
    if main.stat_set not in AMBUSH_SETS[main.name]:
        return [], []
    share = max((number(n.get(stealth.AMBUSH_SHARE)) for n in ambush_notes or [] if n.get("label") == stealth.LABEL),
                default=0.0)
    group = next((g for g in build.groups() if g["index"] == main.group), None)
    if group is None:
        return [], []
    sets = build.call("setRates", index=main.group, active=group.get("mainActiveSkill") or 1,
                      without=models.clean_rows(AMBUSH_SET_ENTRY))["sets"] or []
    factor, mix, how = ambush_set_model(main.name, main.stat_set, sets, share)
    if not how:
        return [], []
    mods = ([models.raw_mod("DPS", "MORE", 100 * (factor - 1), main.name, tag=AMBUSH_SET_ENTRY)]
            if abs(factor - 1) > 1e-9 else [])
    return mods, [{
        "label": f"{main.name}: its Ambushing set only on uses from Stealth*", "value": f"x{factor:.3f}",
        "confidence": "MEDIUM", "entry": AMBUSH_SET_ENTRY, "set_shares": mix,
        "basis": (f"PoB scores one set on every use. The game: an Ambush is an Attack used from Stealth; {how}"
                  + ("; with no Stealth source the Ambushing set is held 10% under so the search keeps Normal Strikes"
                     if main.stat_set == AMBUSH_SETS[main.name][1] and share <= 0 else "")),
        "play": (f"Enter Stealth (Shroud, Duplicity) and open with {main.name} to Ambush: the dash and wide swathe; "
                 f"without Stealth every use is a Normal Strike")}]


# --- The Bloodforged suffixes' granted triggered skills (GEMR19, 17 Dec; the manager's row 3; an UNDERCOUNT: 0 before) --
# items-17 (ITEMS22 422ad6f17 / d4de41d1e, bloodforged.UNSCORED) offers the Conquerors league's Bloodforged suffixes with
# a "Grants Skill: Level 20 <gem>" stand-in so PoB builds the skill; six of them are triggered skills no model read. The
# 1.0 data (overlay game-27434897 other.lua; Mods Domain 30 rows, bloodforged_10.json):
# - Toxic Pustules (TriggeredToxicPustuleOnPoisonPlayer, set "Poison Pustule"; "Trigger Toxic Pustule when you Poison an
#   enemy"): cooldown 1 s, base_skill_detonation_time 15 s, one Pustule per enemy (RESEARCH117 A28, HIGH), its burst
#   stores the Poison the boss takes (toxic_pustule_max_burst_damage_+%_final_from_stored_poison 300: models.
#   pustule_stored, the reading Poison Spores' Pustule takes, MEDIUM under 1.0);
# - Moonbeams (TriggeredMoonbeamFromPowerChargePlayer, named "Moonbeam"; "Spend a Power Charge if able when you Hit an
#   enemy to Trigger Moonbeams"): cooldown 2 s, 1 use, 950 ms delay, +8 beams on other targets (0 on a lone boss);
# - Flesh Chunks (TriggeredFleshChunksOnKillPlayer; "Trigger Flesh Chunks on kill"): cooldown 0.1 s x 5 uses, one chunk a
#   trigger (base_number_of_projectiles 1), landing 0.1-2.5 m off (Gouge's chunk_reach), 1.5 m blast;
# - Impaling Blade (TriggeredImpalingBladeOnStunPlayer; "Trigger Impaling Blade when you Heavy Stun an enemy"): cooldown
#   5 s, 343% at 20, inflict_impale_X_times_on_hit 1;
# - Skittering Stone (TriggeredSkitteringStoneOnSlamPlayer; "Trigger Skittering Stone on Slam"): minions, 20 s, limit 12,
#   cooldown 0.4 s x 3 uses;
# - Buried Blade (TriggeredBuriedBladeFromFrenzyChargePlayer; "Spend a Frenzy Charge if able when Hitting"): no spawn tag
#   in the data, so items-17 doesn't offer it (UNVERIFIED how it reaches an item): a note only.
# Readers searched first (git grep of the six names and ids over gem-10, mech-r1, items-17, fixup-2, parse-3, roles-1,
# 17 Dec): gem-10's Impaling Blade I-III / Gouge / Lunar Bombardment / Skittering Stone I-II models read the SUPPORT-
# granted twins only; Lunar Blessing's moonbeam() takes the first group holding a skill named "Moonbeam" (fixup-2
# 877475088 splits it by id); pustule_cap reads the set "Poison Pustule" by name; impale() reads every side group's
# Impales at PoB's use rate. Real PoB (POE2T31330, Viper Strike + a ring holding each suffix and its stand-in): PoB adds
# none of the six to Full DPS (65.75 in every arm); our score moved only where the generic readers caught a copy by name
# (Impaling Blade's Impales at PoB's cooldown rate with no Heavy Stun: +2.8 weighed, an OVERCOUNT; the Pustule cap's
# x0.068 on an entry PoB doesn't count).
# Model (the trigger's own rate from the build; no source: 0, said), keyed on the skill ids (never the names):
# - Pustules: bursts = 1 / (fuse + half the gap between the build's Poisons) (one on the boss at a time; the next Poison
#   after a burst attaches the next: impaling_blade_rate's reading), the main's hits x its Poison chance; x the stored-
#   Poison "more" from PoB's PoisonDPS (models.pustule_stored; the sooner burst not sized, as Poison Spores');
# - Moonbeams: the Power Charges that reach it (conditions.charges_reaching: it joins the charge model's Power consumers
#   at min(the main's hits, one a 2 s cooldown) a second, bf_moonbeam_asks); one beam on a lone boss;
# - Flesh Chunks: the preset's add kills a second (bosses.kills_per_second), at most 5 a 0.1 s; a chunk lands 0.1-2.5 m
#   from the add: the add taken to die beside the boss (LOW), chunk_reach of them reach it; row: adds die away, 0;
# - Impaling Blade: 1 / (its cooldown + half the gap between the boss's Heavy Stuns) (models.heavy_stun_rate on the
#   build's own buildup; a STUN_SETS main through the build's Primes, as Greatwolf's Bane); its Impale goes through
#   impale() at THIS rate (build.bf_rates, a round behind), not PoB's;
# - Skittering Stone: the stones alive from the build's Slam uses (the main's uses when it is a Slam: min(12, uses x 20 s)),
#   each at the stone's own damage since MISSING2 U13 (missing2.one_stone: the bridge's monster; 0 before, an UNDERCOUNT).
# Each hit: PoB's own row of the granted skill (AverageHit, else TotalDPS / speed, x hit chance). PoB's own Full DPS entry
# for these groups is cut where the group is in Full DPS (bf_entry_cuts in assumptions).
BF_PUSTULE_ID = "TriggeredToxicPustuleOnPoisonPlayer"
BF_MOONBEAM_ID = "TriggeredMoonbeamFromPowerChargePlayer"
BF_CHUNKS_ID = "TriggeredFleshChunksOnKillPlayer"
BF_IMPALING_ID = "TriggeredImpalingBladeOnStunPlayer"
BF_SKITTER_ID = "TriggeredSkitteringStoneOnSlamPlayer"
BF_BURIED_ID = "TriggeredBuriedBladeFromFrenzyChargePlayer"
# (ROLES13) the three live Bloodforged prefixes PoB built nothing for (ROLES12's sweep): engine/data10_patch.lua
# BLOODFORGED_10 adds each under the game's own id (a copy of PoB's support-granted twin: the same damage), and the
# bridge grants it to an item carrying the line (bridge.bloodforgedGrants), triggered, at level 20 (a labelled stand-in:
# ModGrantedSkills gives no level). Readers searched first (git grep of the names, ids and lines over roles-1 and the open
# lane tips gem-10 / items-17 / mech-r1 / parse-3 / fixup-2 / pbexport-8, 19 Dec): only the support twins' models
# (assumptions.elemental_discharge, accelerated_growth, crater_fissures), which read a group holding the supported skill
# beside the triggered one; elemental_discharge now skips this id. Each rated from the build's own events (no source: 0):
# - Elemental Discharge ("Trigger Elemental Discharge when you Consume Ignite"): the build's Ignite consumes a second
#   (bf_ignite_consumes: the main's own consuming hits and the side consumers' uses, conditions.side_consumes, the first of
#   them ending the Ignite, then the 1 s Consume immunity, then the wait to Ignite again), at most one a 1 s Cooldown
#   (1 stored use, game GrantedEffectsPerLevel); Fire only (its description "to deal Fire Damage": the copy deals no
#   Cold / Lightning). The game's description says "when supported skill Consumes Ignite" (the support's boilerplate);
#   the mod's own line says "when you": any of your consumes is read (UNVERIFIED in game; MEDIUM-LOW).
# - Accelerated Growth ("Trigger Accelerated Growth when you Drench an enemy"): one flower a Drench the build makes on
#   the boss (bf_drenches): each Thunderstorm use (its storm on the boss Drenches it), each Tasalio's Charge use that
#   finds the boss Frozen (its explosion Drenches, and only goes off on consuming a Freeze). Drench sources searched by
#   meaning (KeywordPopups Drenched; every stat id holding drench / wet over GrantedEffectStatSets, ...PerLevel, Mods,
#   PassiveSkills, ActiveSkills descriptions, SoulCores; scratch/roles13/drench.py): Thunderstorm (base_inflicts_drenched),
#   Tasalio's Charge's explosion (skill_base_drench_on_hit_duration_ms), Hydrosphere (water_sphere, "continually applies
#   a drenched debuff": not in PoB's 1.0 data, so no build here holds it); no item / passive / soul core mod Drenches
#   (poe2db not checked). Whether a re-Drench of a Drenched boss triggers it again is UNVERIFIED (no Cooldown in the
#   data): one a use is the headline (LOW); a storm's every refresh would be far more. Each flower explodes 3 s later
#   in 2.5 m, from patch 1.0.1 1.2 s later in 1.8 m (bf_growth_plant: the game's own numbers for it on the live build):
#   the boss still there (bosses.still_there, as Malignant Growth's).
# - Crater ("Spend an Endurance Charge if able when you Slam to Trigger Crater"): the main's Slams a second (its uses
#   at its share of the fight when it is a Slam; side Slams not read, an UNDERCOUNT), each spending an Endurance Charge
#   if one is held: the Endurance Charges that reach it (conditions.charges_reaching; it joins the charge model's
#   Endurance consumers at the Slams a second, bf_crater_asks), a Crater each; 3 Fissures a Crater, each starting under
#   the boss the Slam lands on (MECHB49 / RESEARCH39 R39-4's reading, MEDIUM-LOW; row: 2); PoB's row is one Fissure.
BF_DISCHARGE_ID = "TriggeredElementalDischargeOnConsumeIgnitePlayer"
BF_GROWTH_ID = "TriggeredAcceleratedGrowthOnDrenchPlayer"
BF_CRATER_ID = "TriggeredCraterFromEnduranceChargePlayer"
BF_IDS = (BF_PUSTULE_ID, BF_MOONBEAM_ID, BF_CHUNKS_ID, BF_IMPALING_ID, BF_SKITTER_ID, BF_BURIED_ID, BF_DISCHARGE_ID,
          BF_GROWTH_ID, BF_CRATER_ID)
BF_DISCHARGE_COOLDOWN = 1.0  # (GrantedEffectsPerLevel: Cooldown 1000, StoredUses 1 at every level)
BF_CRATER_CONSUMER = "Crater (Bloodforged)"
BF_CRATER_LINE = re.compile(r"^Spend an Endurance Charge if able when you Slam to Trigger Crater$", re.I)
BF_CRATER_FISSURES, BF_CRATER_FISSURES_ROW = 3.0, 2.0  # (support_fissure_on_landing_create_X_fissures_on_impact 3)
BF_GROWTH_RADIUS, BF_GROWTH_DELAY = 2.5, 3.0  # (1.0.0's; bf_growth_plant reads the live build's)
BF_DRENCH_SKILLS = ("Thunderstorm", "Tasalio's Charge")


def bf_growth_plant() -> tuple[float, float]:
    """(ROLES18, PATCH101's find; an OVERCOUNT from patch 1.0.1's data on) (metres, seconds) of the item-granted Accelerated
    Growth's explosion, from its own stat set in the live build's files: 2.5 m and 3 s on 1.0.0's (Malignant Growth's, the
    bug), 1.8 m and 1.2 s from 1.0.1 (the notes: "Fixed a bug where the Accelerated Growth skill granted by modifiers was
    using the stats granted by the Malignant Growth skill instead"). Its damage: engine/data10_patch.lua, by the same build."""
    from builder.search import live_stats

    return (live_stats.value(BF_GROWTH_ID, "active_skill_base_area_of_effect_radius", BF_GROWTH_RADIUS * 10) / 10,
            live_stats.value(BF_GROWTH_ID, "support_explosive_growth_explosion_delay_X_ms", BF_GROWTH_DELAY * 1000) / 1000)


def bf_slams(name: str | None, types, stats: dict) -> tuple[float, str]:
    """(the main's Slams a second, how): its uses at its share of the fight when it is a Slam (`types`, its skill
    types), else 0."""
    if not name or "Slam" not in set(types or ()):
        return 0.0, "the main skill isn't a Slam (side Slams not read)"
    slams = number(stats.get("Speed")) * number(stats.get("_main_share") or 1.0)
    return slams, f"{name}'s {slams:.2f} Slams/s"


def bf_main_types(build, main) -> set:
    """The main skill's types from the gem data (the context's gems), empty when not read."""
    from builder.search.context import skill_types_of

    return set(skill_types_of(getattr(build, "ctx", None), main.name)) if main is not None else set()


def bf_crater_asks(texts, name: str | None, types, stats: dict) -> float:
    """Endurance Charges a second the Bloodforged Crater line asks: one a Slam of the main (0 without the line)."""
    if not rules10.on() or not any(BF_CRATER_LINE.match(str(t).strip()) for t in texts or ()):
        return 0.0
    return bf_slams(name, types, stats)[0]


def bf_ignite_consumes(main_hits: float, chance: float, duration: float, own: bool, side: float = 0.0,
                       ignited: bool = True, others: float = 0.0) -> float:
    """Ignite consumes a second, never more than the Ignites applied (ROLES17, AUDIT106 A67-476, an OVERCOUNT: the main's
    own cycle and the `side` consumers' upper bound were summed, bounded by nothing). Every consumer takes from the one
    Ignite on the boss, so they share one cycle: the wait for whichever consumer comes first (the main's hits where it
    Consumes (`own`) and the Ignite lasts to its next hit; `side` consuming uses a second), the 1 s Consume immunity, then
    the wait for the next Ignite: 1 / (the main's hits x chance + `others`, the other groups' Ignites a second, MECH75's
    ailment_others). No Ignite at a rate the build reads: 0 (no source, no flat rate). LOW-MEDIUM: mean waits, and a side
    use is taken to come before the Ignite burns out."""
    from builder.search import models
    ignites = max(main_hits, 0.0) * max(chance, 0.0) + max(others, 0.0)
    if not ignited or ignites <= 0:
        return 0.0
    takes = max(side, 0.0)
    if own and main_hits > 0 and (duration <= 0 or duration >= 1.0 / main_hits):
        takes += main_hits
    return 1.0 / (1.0 / takes + models.CONSUME_IMMUNE + 1.0 / ignites) if takes > 0 else 0.0


BF_MOONBEAM_CONSUMER = "Moonbeams (Bloodforged)"
BF_MOONBEAM_COOLDOWN = 2.0  # (TriggeredMoonbeamFromPowerChargePlayer: cooldown 2 at every level)
BF_MOONBEAM_LINE = re.compile(r"^Spend a Power Charge if able when you Hit an? (?:Enemy|Target) to Trigger Moonbeams?$", re.I)
BF_PUSTULE_FUSE = 15.0  # (base_skill_detonation_time 15000)
BF_CHUNKS_COOLDOWN, BF_CHUNKS_USES = 0.1, 5.0
BF_SKITTER_SECONDS, BF_SKITTER_LIMIT = 20.0, 12.0  # (base_skill_effect_duration 20000; maximum_hatching_elementals_allowed)




# (GEMR19, AUDIT101 A67-398 / RESEARCH120 B32, UNSETTLED, leans LOW-MEDIUM to every Hit) Does "Spend a Power Charge if
# able when you Hit" spend one on EVERY Hit, even while Moonbeams is on its cooldown? The data splits it into a
# spend-on-hit stat and a separate "triggered from power charge spent" stat on the 2 s-cooldown Moonbeam. Headline (the
# cautious side for the build's other Power Charge users): every landing Hit asks one, so the suffix takes what the hits
# can spend and the others get what's left; a beam on the first spend after each cooldown. Row (BF_MOONBEAM_EVERY_HIT
# False): it spends only when Moonbeams fires (min(hits, one a cooldown)). FOR VIDEO after the game.
BF_MOONBEAM_EVERY_HIT = True


def bf_moonbeam_asks(texts, stats: dict, every_hit: bool | None = None) -> float:
    """Power Charges a second the Bloodforged Moonbeam line asks: the main's landing hits (the headline, B32's cautious
    reading), or min(hits, one a 2 s cooldown) (the row); 0 without the line or under 0.5; for conditions' Power
    consumers."""
    from builder.search import models
    if not rules10.on() or not any(BF_MOONBEAM_LINE.match(str(t).strip()) for t in texts or ()):
        return 0.0
    hits = models.hits_per_second(models.at_main_share(stats, raise_hits=True))
    every = BF_MOONBEAM_EVERY_HIT if every_hit is None else every_hit
    return hits if every else min(hits, 1 / BF_MOONBEAM_COOLDOWN)


def bf_moonbeams(spent: float, hits: float, every_hit: bool | None = None) -> float:
    """Moonbeams a second from `spent` Power Charges a second reaching the suffix: every Hit spending one (the headline),
    a beam on the first spend after each 2 s cooldown; the row: each spend a beam, at most one a cooldown."""
    spent, hits = max(number(spent), 0.0), max(number(hits), 0.0)
    if spent <= 0 or hits <= 0:
        return 0.0
    every = BF_MOONBEAM_EVERY_HIT if every_hit is None else every_hit
    if every:
        return impaling_blade_rate(1 / BF_MOONBEAM_COOLDOWN, spent)
    return min(spent, 1 / BF_MOONBEAM_COOLDOWN, hits)


def bf_spots(build) -> list[tuple[dict, int, str]]:
    """[(group, active position, skill id)] for each enabled group holding one of the BF_IDS skills."""
    out = []
    if not callable(getattr(build, "groups", None)):
        return out
    for group in build.groups():
        if group.get("enabled") is False:
            continue
        for i, s in enumerate(group.get("skills") or [], start=1):
            sid = s.get("id") or s.get("skillId")
            if sid in BF_IDS:
                out.append((group, i, sid))
    return out


def bf_groups(build, skill_id: str) -> set[int]:
    """The indices of the groups holding the Bloodforged skill `skill_id` (pustule_cap leaves them to this model)."""
    return {g["index"] for g, _, sid in bf_spots(build) if sid == skill_id}


def bf_trigger_rate(skill_id: str, cooldown_rate: float, events: float, fuse: float = 0.0) -> float:
    """Triggers a second of a skill fired on `events` a second, at most one a cooldown (PoB's `cooldown_rate`), the next
    event after it (half the gap between events, impaling_blade_rate); a Pustule waits out its `fuse` first."""
    if events <= 0:
        return 0.0
    if fuse > 0:
        return impaling_blade_rate(1 / fuse, events)
    return impaling_blade_rate(cooldown_rate, events) if cooldown_rate > 0 else events


def bf_discharge_events(build, main, stats: dict) -> tuple[float, str]:
    """(ROLES13) (the build's Ignite consumes a second, how) for the Bloodforged Elemental Discharge: the main's own
    consumes (conditions.main_consumes over its group's gems) and the side consumers' (conditions.side_consumes), only
    while something Ignites the boss (the main's Ignite chance, or a Best Ignite DPS entry)."""
    from builder.search import conditions, models
    if main is None:
        return 0.0, "no main skill: 0"
    try:
        got = build.call("stats", fields=["Speed", "HitChance", "IgniteChancePerHit", "IgniteDuration", "SkillDPS"])
        # the main's OWN row, by its group (conditions.main_consumes takes the first skill of the name: a same-named
        # copy in another group without the consuming support read none, POE2T34263)
        ids = list(conditions.CONSUME_STATS.get("Ignite") or ())
        raw = build.call("activeSkills", levelStats=[main.name], supportStats=ids)
        mine = next((s for s in raw.get("skills") or () if s.get("name") == main.name and not s.get("disabled")
                     and (main.group is None or s.get("group") == main.group)), {})
        own = ("Ignite" in conditions._type_consumes(mine, minion=False)
               or any(number((mine.get("levelStats") or {}).get(i)) or number((mine.get("supportStats") or {}).get(i))
                      for i in ids))
        side = conditions.side_consumes(build, main.name).get("Ignite")
    except Exception as error:  # noqa: BLE001 (a bare test double)
        return 0.0, f"consumes not read ({type(error).__name__}): 0"
    hits = models.hits_per_second(models.at_main_share({**stats, **got}, raise_hits=True))
    chance = min(max(number(got.get("IgniteChancePerHit")) / 100, 0.0), 1.0)
    rows = ((getattr(build, "ailment_others", None) or {}).get("Ignite") or ())  # (MECH75: name, hits/s, chance, s)
    others = sum(number(r[1]) * number(r[2]) for r in rows if len(r) > 2)
    # (POE2T34265) an Ignite only PoB's nonstop Full DPS row of an unpressed group carries (no use rate read by MECH75's
    # ignite_others) is no source: 0 (no flat rate), never "reapplied at once"
    ignited = chance > 0 or others > 0
    rate = bf_ignite_consumes(hits, chance, number(got.get("IgniteDuration")), own, number(side[0]) if side else 0.0,
                              ignited, others)
    parts = []
    if own:
        parts.append(f"{main.name} consumes it on hit ({hits:.2f} hits/s; then immune 1 s; "
                     + (f"Ignited again by its own {chance:.0%} chance a hit" if chance > 0 else "Ignited again")
                     + (f" and the other groups' {others:.3f} Ignites/s)" if others > 0 else ")"))
    if side:
        parts.append(f"{side[1]} (they share the boss's Ignites with it: {hits * chance + others:.3f} applied a second; "
                     f"row, each of those uses finding one of its own: {number(side[0]):.3f}/s, an upper bound)")
    if not ignited:
        return 0.0, ("nothing Ignites the boss at a rate the build reads (the main's Ignite chance, or another group's "
                     "Ignites at its use rate, MECH75's ignite_others): 0")
    return rate, "; ".join(parts) or "nothing in the build Consumes Ignite: 0"


def bf_drenches(build, main, stats: dict) -> tuple[float, str, float]:
    """(ROLES13) (fresh Drenches a second on the boss, how, every use's Drench a second: the row) from the BF_DRENCH_SKILLS
    skills: the main at its Speed and share, another group at conditions.skill_use_rate. Thunderstorm keeps the boss
    Drenched while a storm covers it, so a recast into a standing storm is no fresh Drench: at most one a storm's
    Duration (the headline, LOW: whether a re-Drench triggers is UNVERIFIED; the row counts every cast). Tasalio's
    Charge's explosion Drenches on consuming a Freeze: its uses x the boss's Frozen share, each one a Drench."""
    from builder.search import conditions, models
    total, every, parts = 0.0, 0.0, []
    try:
        groups = build.groups()
        choices = models.press_choices(build)
        up, _ = models.ailment_up_of(build)
    except Exception as error:  # noqa: BLE001
        return 0.0, f"Drench skills not read ({type(error).__name__}): 0", 0.0
    for group in groups:
        if group.get("enabled") is False:
            continue
        for i, skill in enumerate(group.get("skills") or (), start=1):
            if skill.get("name") not in BF_DRENCH_SKILLS:
                continue
            row = next(iter(build.call("useRates", indices=[group["index"]], actives=[i])["rates"] or []), None) or {}
            if main is not None and main.name == skill["name"] and main.group == group.get("index"):
                uses = number(stats.get("Speed")) * number(stats.get("_main_share") or 1.0)
                how = "the main skill"
            else:
                uses, how, _ = conditions.skill_use_rate(row, choices)
            fresh = uses
            if skill["name"] == "Tasalio's Charge":
                frozen = number(up.get("Freeze"))
                uses, fresh = uses * frozen, uses * frozen
                how += f", x {frozen:.0%} of its hits finding the boss Frozen"
            elif (duration := number(row.get("duration"))) > 0:
                fresh = min(uses, 1.0 / duration)
                how += f"; a fresh Drench at most once a {duration:.2f} s storm"
            if uses > 0:
                total, every = total + fresh, every + uses
                parts.append(f"{skill['name']} {fresh:.3f}/s ({uses:.3f} uses/s, {how})")
    return total, "; ".join(parts) or "no Drench skill in the build (Thunderstorm, Tasalio's Charge): 0", every


def bf_heavy_stuns(build, main, stats: dict, primers=None) -> tuple[float, str]:
    """(the boss's Heavy Stuns a second, how): Greatwolf's Bane's reading (a STUN_SETS main through `primers`)."""
    from builder.search import models
    if main is not None and main.name in models.STUN_SETS and primers is not None and build is not None:
        index = (build.main_group() or {}).get("index")
        primed, primed_how = primers(index)
        stuns, how = stun_set_heavy_rate(stats, primed)
        return stuns, f"{primed_how}; {how}"
    try:
        return models.heavy_stun_rate({**stats, **models.dazed_stats(build)})
    except Exception:  # (a bare test build without getConfig)
        return models.heavy_stun_rate(stats)


def bloodforged_triggers(build, main, stats: dict, primers=None) -> tuple[float, list[dict], list[tuple[int, int]]]:
    """(added DPS, notes, [(group index, active position)] whose PoB entry this model owns) for the Bloodforged
    suffixes' granted triggered skills (see above)."""
    if build is not None:
        try:  # (impale() reads the Impaling Blade's rate from here, a round behind; reset first: idempotent)
            build.bf_rates = {}
        except Exception:  # (a frozen test double)
            pass
    if not rules10.on() or build is None:
        return 0.0, [], []
    from builder.search import bosses, conditions, models
    spots = bf_spots(build)
    if not spots:
        return 0.0, [], []
    total, notes, owned = 0.0, [], []
    hits = models.hits_per_second(models.at_main_share(stats, raise_hits=True))
    for group, spot, sid in spots:
        # (FIX2, U357) as the main skill, PoB's own entry counts at the rate Assumptions.set_off_main gives it: not a second time here
        if (sid == getattr(main, "skill_id", None) and main.group == group["index"] and sid in models.SET_OFF_BY
                and sid != BF_SKITTER_ID):
            continue
        owned.append((group["index"], spot))
        name = next((s.get("name") for s in (group.get("skills") or [])[spot - 1:spot]), sid)
        if sid in (BF_SKITTER_ID, BF_BURIED_ID):
            if sid == BF_BURIED_ID:
                notes.append({"label": f"{name} (Bloodforged suffix): not scored*", "value": "0", "confidence": "LOW",
                              "basis": ("its suffix (Spend a Frenzy Charge when Hitting) has no spawn tag in the 1.0 "
                                        "data, so the search doesn't offer it (UNVERIFIED how it reaches an item); no "
                                        "model of this copy: 0, an UNDERCOUNT where a build holds it")})
                continue
            slam = main is not None and "Slam" in bf_main_types(build, main)
            slams = number(stats.get("Speed")) * number(stats.get("_main_share") or 1.0) if slam else 0.0
            alive = min(BF_SKITTER_LIMIT, slams * BF_SKITTER_SECONDS)
            from builder.search import missing2  # (MISSING2 U13: one stone's own damage, the bridge's monster)
            one = missing2.one_stone(build, group["index"], spot)
            total += alive * one
            notes.append({"label": f"{name} (Bloodforged suffix): {alive:.1f} stones fighting*",
                          "value": f"+{alive * one:,.1f} DPS",
                          "confidence": "LOW",
                          "basis": (f"one stone a Slam ({slams:.2f} Slams/s from the main skill"
                                    + ("" if slams else ": not a Slam, or its types not read") + f"), "
                                    f"{BF_SKITTER_SECONDS:g} s each, at most {BF_SKITTER_LIMIT:g}: {alive:.1f} alive x "
                                    f"{one:,.1f} DPS each (the game's own monster row, which PoB lacks)"),
                          "play": f"Slam to make Skittering Stones: with them +{alive * one:,.0f} DPS, without 0"})
            continue
        row = next(iter(build.call("useRates", indices=[group["index"]], actives=[spot])["rates"] or []), None) or {}
        # (POE2T31332: a granted group outside Full DPS has no speed / TotalDPS; its row carries the cooldown and
        # MainHand.AverageHit, combinedDPS = that x the hit chance)
        cooldown = number(row.get("cooldown"))
        speed = number(row.get("speed")) or (1 / cooldown if cooldown > 0 else 0.0)
        hit = number(row.get("AverageHit")) or number(row.get("MainHand.AverageHit"))
        if hit > 0:
            hit *= min(number(row.get("hitChanceUse") or row.get("HitChance") or 100.0), 100.0) / 100
        else:
            hit = number(row.get("combinedDPS")) or (number(row.get("TotalDPS")) / speed if speed > 0 else 0.0)
        label = f"{name} (Bloodforged suffix)*"
        if sid == BF_PUSTULE_ID:
            poisons = hits * min(max(number(stats.get("PoisonChancePerHit")) / 100, 0.0), 1.0)
            fuse = number(row.get("detonationTime")) or BF_PUSTULE_FUSE
            rate = bf_trigger_rate(sid, speed, poisons, fuse)
            poison_dps = number(stats.get("PoisonDPS"))
            more, more_how = models.pustule_stored([row], poison_dps, fuse)
            dps = rate * hit * (1 + more / 100)
            basis = (f"one Pustule on the boss at a time: {rate:.3f} bursts/s (its {fuse:g} s fuse, then the next of "
                     f"{poisons:.2f} Poisons/s: {hits:.2f} hits/s x {number(stats.get('PoisonChancePerHit')):.0f}% Poison "
                     f"chance) x {hit:,.1f} a burst (PoB's)"
                     + (f" x{1 + more / 100:.2f} stored Poison ({more_how}; MEDIUM, as Poison Spores')" if more else "")
                     + "; the sooner burst from stored Poison not sized")
            play = "Poison the boss: each Poison attaches a Pustule when none is on it (without Poison: no Pustule)"
        elif sid == BF_MOONBEAM_ID:
            spent, beam_how = conditions.charges_reaching(build, "Power", BF_MOONBEAM_CONSUMER)
            beams = bf_moonbeams(spent, hits)
            dps = beams * hit
            other_way = "only when Moonbeams fires" if BF_MOONBEAM_EVERY_HIT else "on every Hit, even on cooldown"
            head_asks, row_asks = ((hits, min(hits, 1 / BF_MOONBEAM_COOLDOWN)) if BF_MOONBEAM_EVERY_HIT
                                   else (min(hits, 1 / BF_MOONBEAM_COOLDOWN), hits))
            basis = (f"{beams:.3f} beams/s: "
                     + ("each Hit spends a Power Charge if one is held, even while Moonbeams is on cooldown (RESEARCH120 "
                        "B32, UNSETTLED, the cautious reading for the build's other Power Charge users)"
                        if BF_MOONBEAM_EVERY_HIT else "a Power Charge spent only when Moonbeams fires")
                     + f" ({spent:.3f} spent/s: {beam_how}); a beam on the first spend after each {BF_MOONBEAM_COOLDOWN:g} "
                     f"s cooldown, at most one a Hit ({hits:.2f}/s) x {hit:,.1f} a beam (PoB's); one beam on a lone "
                     "boss (the other 8 go to other targets); Cooldown Recovery not read (the lower side). Row (not "
                     f"counted): the charge spent {other_way}: it asks {row_asks:.3f}/s instead of {head_asks:.3f}/s, "
                     "leaving the build's other Power Charge users "
                     + ("more" if BF_MOONBEAM_EVERY_HIT else "less"))
            play = "Gain Power Charges: each Hit spends one for a Moonbeam (at most one every 2 s; without Power Charges: none)"
        elif sid == BF_CHUNKS_ID:
            boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
            kills, kill_how = bosses.kills_per_second(boss)
            rate = min(kills, BF_CHUNKS_USES / max(BF_CHUNKS_COOLDOWN, 1e-9))
            boss_r, _ = bosses.hit_radius(stats)
            blast = number(row.get("areaRadius") or row.get("AreaOfEffectRadius")) / 10 or 1.5
            reach = chunk_reach(boss_r, blast)
            dps = rate * hit * reach
            basis = (f"one chunk a kill: {rate:.3f} kills/s ({kill_how}) x {reach:.0%} landing within reach of the boss "
                     f"(0.1-2.5 m from the add, a {blast:g} m blast; the add taken to die beside the boss, LOW) x "
                     f"{hit:,.1f} a chunk (PoB's). Row: adds dying away from the boss, 0")
            play = "Kill the boss's adds next to it: each kill throws a Flesh Chunk (no adds: none)"
        elif sid == BF_DISCHARGE_ID:  # (ROLES13)
            consumes, consume_how = bf_discharge_events(build, main, stats)
            rate = bf_trigger_rate(sid, speed if speed > 0 else 1 / BF_DISCHARGE_COOLDOWN, consumes)
            dps = rate * hit
            basis = (f"{rate:.3f} discharges/s (one an Ignite you Consume: {consumes:.3f}/s, {consume_how}; at most one "
                     f"a {BF_DISCHARGE_COOLDOWN:g} s Cooldown) x {hit:,.1f} a discharge (PoB's, Fire only: the game's "
                     "text); 'when you Consume' read as any of your consumes (UNVERIFIED, MEDIUM-LOW)")
            play = ("Consume the boss's Ignite (a skill or support that Consumes Ignite): each Consume triggers an "
                    "Elemental Discharge, at most one a second (without a Consume: none)")
        elif sid == BF_GROWTH_ID:  # (ROLES13)
            drenches, drench_how, every_use = bf_drenches(build, main, stats)
            boss = {"_boss": getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None)
                    or bosses.DEFAULT, bosses.HELD_INPUT: getattr(build, "boss_held", None)}
            radius, delay = bf_growth_plant()
            there, there_how = bosses.still_there(boss, radius, delay) if drenches > 0 else (0.0, "")
            rate = drenches * there
            dps = rate * hit
            basis = (f"one flower a Drench: {drenches:.3f}/s ({drench_how}) x {there:.0%} with the boss still inside "
                     f"its {radius:g} m when it explodes {delay:g} s later ({there_how or 'none'}) x "
                     f"{hit:,.1f} an explosion (PoB's). Whether re-Drenching a Drenched boss triggers it again is "
                     f"UNVERIFIED (LOW): row, every use's Drench: +{every_use * there * hit:,.1f} DPS")
            play = ("Drench the boss (Thunderstorm on it, or Tasalio's Charge into a Frozen boss): each Drench grows a "
                    f"flower that explodes {delay:g} s later (without a Drench: none)")
        elif sid == BF_CRATER_ID:  # (ROLES13)
            slams, slam_how = bf_slams(main.name if main is not None else None, bf_main_types(build, main), stats)
            spent, crater_how = conditions.charges_reaching(build, "Endurance", BF_CRATER_CONSUMER)
            craters = min(slams, spent)
            dps = craters * BF_CRATER_FISSURES * hit
            basis = (f"{craters:.3f} Craters/s (a Slam that spends an Endurance Charge: {slam_how}; {crater_how}) x "
                     f"{BF_CRATER_FISSURES:g} Fissures each, starting under the boss the Slam lands on (MECHB49 / R39-4, "
                     f"MEDIUM-LOW) x {hit:,.1f} a Fissure (PoB's). Row: {BF_CRATER_FISSURES_ROW:g} a Crater, "
                     f"+{craters * BF_CRATER_FISSURES_ROW * hit:,.1f} DPS")
            play = ("Slam with Endurance Charges: each Slam spends one for a Crater's 3 Fissures (without Endurance "
                    "Charges: none)")
        else:  # BF_IMPALING_ID
            stuns, stun_how = bf_heavy_stuns(build, main, stats, primers)
            rate = bf_trigger_rate(sid, speed, stuns)
            dps = rate * hit
            rates = getattr(build, "bf_rates", None)
            if isinstance(rates, dict):
                rates[sid] = rates.get(sid, 0.0) + rate
            basis = (f"{rate:.3f} blades/s (one a Heavy Stun: {stuns:.3f}/s, {stun_how}; at most one a 5 s cooldown, "
                     f"PoB's {speed:.3f}/s) x {hit:,.1f} a blade (PoB's); its Impale counted by the Impale model at this "
                     "rate; the blade taken to reach the boss (LOW)")
            play = "Heavy Stun the boss: each Heavy Stun sends an Impaling Blade (at most one every 5 s; without: none)"
        total += dps
        notes.append({"label": label, "value": f"+{dps:,.1f} DPS", "confidence": "LOW" if dps else "MEDIUM",
                      "basis": basis + ". PoB's own entry for it taken out of Full DPS", "play": play})
    return total, notes, owned


# Worldcutter's Stages (GEMR23; MECHR18's row, GEMR22's probe POE2T31354: an UNDERCOUNT or an OVERCOUNT by the reading).
# The 1.0 data (overlay act_str.lua WorldcutterPlayer, game 27464856 ActiveSkills worldcutter): "Channel to encase your
# sword with power and release to cleave the world in twain ... Each Stage increases the area and damage of Strike. This
# Skill has its own Attack time"; attackTime 2666 at every level; sword_slam_maximum_number_of_stages 3 ("Maximum {0}
# Stages / Channelling ends 1 second after reaching maximum Stages"); world_cutter_damage_+%_final_per_additional_stage
# 150 ("{0}% more Damage per additional Stage"; poe2db lists it on the Blood- and Sand-Enhanced variants too);
# channel_end_duration_as_%_of_use_time 37; base_minimum_channel_time_ms 100. PoB maps neither Stage stat and times the
# skill by the WEAPON's rate (main hand; level.attackTime is read only off-hand): POE2T31354, one 1-Stage Strike each
# 1.37 s. No earlier reader (checked: git grep "sword_slam|world_cutter|Worldcutter" over gem-10's builder / engine and
# the open lane tips, GEMR22; builder/preview's held_stages model is the 0.5 preview path only).
# WHEN A STAGE COMES (UNSETTLED; RE-CHECK at 1.0, r10/recheck/GEMR23.md): no stat gives a time per Stage (checked: the
# 1.0 game files' worldcutter stat descriptions; poe2db's Worldcutter page, 17 Dec: no per-Stage time). Best judgment
# (MEDIUM): the 2.67 s Attack time is the WHOLE channel to the maximum, a Stage each T / 3, as a channel-and-release
# Strike's charge (Perfect Strike's convention); a Stage of 2.67 s (8 s to the maximum) is out of line with the timed
# Stage skills in the data (Volcano a Stage a cast time; Incinerate 0.25 s; Crushing Earth a use time of ~1.5 s). The
# row: a Stage each T. T = 2.666 s / PoB's attack speed multiplier (its description says nothing of "cannot be
# modified", unlike Supercharged Slam's: MEDIUM). The release adds its end, 37% of T. Held to the count dealing the most
# a second, (1 + 1.5 (s - 1)) / release(s). As mods: the Stages' damage as a Damage MORE (it reaches the Blood Ground and
# the Sandstorm, which carry the same line), the time as a DPS MORE P / release(s) on the hits (P PoB's own time a use).
# Not counted (labelled): +1.7 m Strike range a Stage (the boss is inside already).
# (GEMR25, the manager's 09:58 Blood Stance check; RESEARCH124: Worldcutter's Blood Ground (1 m, 8 s) comes only from
# Blood Stance) The search can score the "Blood-Enhanced" set on every use: real PoB POE2T31394 (skeleton, no Blood
# Stance source) TotalDot 505 always up on that set, 0 on "Strike", so gem-10 ALONE overcounts the ground (x4 with these
# Stages). The gate is mech-r1's, not a second one here: mechr1.stance_variant_model (STANCE_VARIANTS "Worldcutter")
# averages the sets by the build's Blood / Sand Stance shares, a Dot-only Damage MORE (checked on POE2T31394's own sets
# with mech-r1's mechr1.py, scratch/gemr25b/wc_check.py: no stance source -100% Dot, the hit kept; half Blood -50%). The
# Stage MORE above multiplies after it (the Blood Ground set carries the Stage line). The train must carry mech-r1's
# stance model with this commit (e90eb9eb2).
WORLDCUTTER = "Worldcutter"
WORLDCUTTER_ENTRY = "model-gemr23-worldcutter-stages"
WORLDCUTTER_MORE_STAT = "world_cutter_damage_+%_final_per_additional_stage"
WORLDCUTTER_MAX_STAT = "sword_slam_maximum_number_of_stages"
WORLDCUTTER_END_STAT, WORLDCUTTER_MIN_STAT = "channel_end_duration_as_%_of_use_time", "base_minimum_channel_time_ms"
WORLDCUTTER_DEFAULTS = {WORLDCUTTER_MORE_STAT: 150.0, WORLDCUTTER_MAX_STAT: 3.0, WORLDCUTTER_END_STAT: 37.0,
                        WORLDCUTTER_MIN_STAT: 100.0}  # (the 1.0 data's values, as fallbacks)
WORLDCUTTER_TIME = 2.666  # s (attackTime 2666 at every level: the fallback where the bridge gives none)
WORLDCUTTER_STAGE_PER_CHANNEL = True  # (the headline reading above: T is the whole channel; False: T a Stage)


def worldcutter_release(stages: int, use: float, top: int, end: float, minimum: float, per_channel: bool) -> float:
    """Seconds one Worldcutter channel to `stages` takes, with its release (see above)."""
    per = use / top if per_channel else use
    return max(stages * per, minimum) + end * use


def worldcutter_plan(use: float, more: float, top: int, end: float, minimum: float, per_channel: bool,
                     held: int | None = None) -> tuple[int, float]:
    """(Stages, damage a second in units of a 1-Stage hit) at `held` Stages, else at the best count."""
    def value(s: int) -> float:
        return (1 + more * (s - 1)) / worldcutter_release(s, use, top, end, minimum, per_channel)
    stages = held if held is not None else max(range(1, top + 1), key=lambda s: (value(s), s))
    return stages, value(stages)


def worldcutter_for(assumptions, main, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Worldcutter channelled to its best Stage count (see above), as the main skill."""
    from builder.search import models
    if (not rules10.on() or main is None or main.name != WORLDCUTTER or WORLDCUTTER_ENTRY in forbidden
            or getattr(main, "triggered", False)):
        return [], []
    level = main.level_stats or {}
    got = {k: number(level.get(k)) or d for k, d in WORLDCUTTER_DEFAULTS.items()}
    more, top = got[WORLDCUTTER_MORE_STAT] / 100, max(1, int(got[WORLDCUTTER_MAX_STAT]))
    end, minimum = got[WORLDCUTTER_END_STAT] / 100, got[WORLDCUTTER_MIN_STAT] / 1000
    stats = assumptions.build.call("stats", fields=["Time", "Speed"])
    pob = number(stats.get("Time")) or (1 / number(stats.get("Speed")) if number(stats.get("Speed")) > 0 else 0.0)
    if pob <= 0:
        return [], []
    speed = number(getattr(main, "speed_mult", 0.0)) or 1.0
    use = (number(getattr(main, "base_attack_time", None)) / 1000 or WORLDCUTTER_TIME) / speed
    head = WORLDCUTTER_STAGE_PER_CHANNEL
    stages, value = worldcutter_plan(use, more, top, end, minimum, head)
    release = worldcutter_release(stages, use, top, end, minimum, head)
    gain = value * pob
    time_part = pob / release
    mods = []
    if stages > 1:
        mods.append(models.raw_mod("Damage", "MORE", 100 * more * (stages - 1), WORLDCUTTER))
    if abs(time_part - 1) > 1e-9:
        mods.append(models.with_hit_cut(models.raw_mod("DPS", "MORE", 100 * (time_part - 1), WORLDCUTTER), time_part))
    other_s, other_v = worldcutter_plan(use, more, top, end, minimum, not head)
    one = worldcutter_plan(use, more, top, end, minimum, head, held=1)[1] * pob
    reading = "the whole channel to the maximum" if head else "each Stage"
    other = "each Stage" if head else "the whole channel to the maximum"
    return mods, [{
        "label": f"{WORLDCUTTER}: {stages} Stage{'s' if stages != 1 else ''} a channel*",
        "value": f"x{gain:.3f}", "confidence": "MEDIUM", "entry": WORLDCUTTER_ENTRY,
        "basis": (f"PoB scores one 1-Stage Strike each {pob:.2f} s (its own Attack time, U365; no Stage stat mapped). The game: "
                  f"{more * 100:g}% more Damage per additional Stage, up to {top}; its own Attack time {use:.2f} s after "
                  f"Attack Speed (MEDIUM), read as {reading} (UNSETTLED: no stat gives a time per Stage; RE-CHECK at "
                  f"1.0), the release's end {end:.0%} of it. Held to {stages} of {top}: x{1 + more * (stages - 1):.2f} "
                  f"a hit over {release:.2f} s = x{gain:.3f} (rows: the Attack time read as {other}, {other_s} "
                  f"Stage{'s' if other_s != 1 else ''}, x{other_v * pob:.3f}; released at 1 Stage, x{one:.3f}). The "
                  f"Blood Ground and the Sandstorm carry the same Stage line (their stat sets; poe2db): x{1 + more * (stages - 1):.2f} "
                  "on them, their own durations unchanged. Not counted: +1.7 m Strike range a Stage"),
        "play": (f"Channel {WORLDCUTTER} to {stages} Stage{'s' if stages != 1 else ''} and release"
                 + (" (its maximum)" if stages == top else "")
                 + (f". Released at 1 Stage: x{one / gain:.2f} as much a second." if stages != 1 else "."))}]


# Blessing of Lunaris (GEMR23; MECHR18's rank 571, GEMR22: an UNDERCOUNT, PoB counts neither part). The 1.0 data
# (overlay act_str.lua BlessingOfLunarisPlayer / BlessingOfLunarisBeamSpellPlayer; game 27464856): "Offer your Energy
# Shield to Lunaris to receive a blessing, gaining bonus Cold damage for yourself. While the Buff is active, your Cold
# Spells call down Moonbeams on Hit". The Buff: base_skill_effect_duration 10000, cooldown 20 s (1 use), cost in Energy
# Shield, blessing_of_lunaris_spell_damage_%_to_gain_as_cold_damage (53 at level 20, +0.5 a quality point: "{0}% of
# Spell Damage Gained as extra Cold Damage"). Its Moonbeam: a Cold Area Spell, cooldown 2.5 s (1 use), 313-470 Cold at
# level 20, 0.95 s after the Hit, "up to {0} other targets" (the extra beams go to OTHER targets: none on a lone boss, as
# Lunar Blessing's beam, the same wolf_lunar_blessing_beam_attack text). PoB maps neither stat and has no trigger for the
# beam (checked: vendor PoB src SkillStatMap / Modules and the 1.0 overlay's Data: no blessing_of_lunaris reader). No
# earlier reader (checked, 17 Dec: git grep -i "blessing.of.lunaris|BlessingOfLunaris|blessing_of_lunaris" over gem-10,
# mech-r1, items-17, pbexport-8, roles-1, parse-3, fixup-2, rel-6, seedfix-1: fixup-2's assumptions.moonbeam names it
# only to leave it OUT of Lunar Blessing's beams). Sources: the gem (Tier 0 in the 1.0 data: whether it drops is
# UNVERIFIED) and The Everlasting Gaze ("Grants Skill: Level (1-20) Blessing of Lunaris", 1.0.0 lines 243-246).
# Model (no flat rate: the gem's own duration and cooldown, the main's own hits): the Buff used off cooldown, up
# duration / max(cooldown, duration) of the fight (its base duration; increased Skill Effect Duration not read: an
# UNDERCOUNT where a build has it; Buffs-expire-slower read as Lunar Blessing's, _buff_expiry). (1) The gain as a
# DamageGainAsCold BASE on Spells (PoB's ModFlag.Spell), x the uptime: every Spell of yours, the main and the rest.
# (2) Beams a second = min(the beam's cooldown rate (PoB's Speed for it), the main Cold Spell's Hits a second x its
# share of the fight) x the uptime, each PoB's Moonbeam use, x the share of beams that find the boss still in their spot
# 0.95 s later (bosses.still_there, as Lunar Blessing's). "Cold Spells": the main skill's types hold Spell and Cold
# (the Buff's gained Cold doesn't make a Spell a Cold Spell: MEDIUM); a beam's own hit calling another beam is not
# counted (UNVERIFIED; the cooldown caps it anyway). The ES cost (263 at level 20 each use) is not counted. MEDIUM.
LUNARIS = "Blessing of Lunaris"
LUNARIS_ENTRY = "model-gemr23-blessing-of-lunaris"
LUNARIS_BEAM_ID = "BlessingOfLunarisBeamSpellPlayer"
LUNARIS_GAIN_STAT = "blessing_of_lunaris_spell_damage_%_to_gain_as_cold_damage"
LUNARIS_DURATION, LUNARIS_COOLDOWN = 10.0, 20.0  # s (the 1.0 data's, as fallbacks)
LUNARIS_DELAY, LUNARIS_RADIUS = 0.95, 2.4  # s (wolf_lunar_blessing_beam_attack_delay_ms 950); m (radius 24)
LUNARIS_COLD_SPELL = frozenset({"Spell", "Cold"})
LUNARIS_BEAM_COOLDOWN = 2.5  # s (BlessingOfLunarisBeamSpellPlayer's cooldown, the fallback where the bridge gives none)


def lunaris_uptime(duration: float, cooldown: float) -> float:
    """The Buff's share of the fight, used off cooldown (its cooldown runs while it lasts)."""
    return min(1.0, duration / max(cooldown, duration)) if duration > 0 else 0.0


def lunaris_beams(cap: float, hits: float, uptime: float, share: float = 1.0) -> float:
    """Moonbeams a second on the boss (see above)."""
    return min(max(cap, 0.0), max(hits, 0.0)) * min(max(uptime, 0.0), 1.0) * min(max(share, 0.0), 1.0)


def lunaris_duration(build, group: dict, base: float) -> tuple[float, str]:
    """(GEMR24 row 4; GEMR23's open UNDERCOUNT: lunaris_for read the base 10 s, not the build's Skill Effect Duration)
    (the Buff's duration in seconds, how): PoB's own Duration for the Blessing of Lunaris skill of its group (useRates:
    output.Duration, the base with the build's duration modifiers), else the base x its DurationMod, else the base."""
    n = next((i for i, x in enumerate(group.get("skills") or [], 1) if x.get("name") == LUNARIS), 0)
    try:
        rows = build.call("useRates", indices=[group["index"]], actives=[n])["rates"] if n else []
    except Exception:  # (a stand-in build without the read)
        rows = []
    row = next((r for r in rows if r.get("name") == LUNARIS), rows[0] if rows else {})
    if row.get("name") not in (None, LUNARIS):
        row = {}
    if number(row.get("duration")) > 0:
        return number(row["duration"]), f"PoB's duration with the build's Skill Effect Duration, base {base:g} s"
    mod = number(row.get("durationMod"))
    if mod > 0 and abs(mod - 1) > 1e-9:
        return base * mod, f"base {base:g} s x{mod:.3f} Skill Effect Duration"
    return base, f"base {base:g} s, no duration modifier read"


def lunaris_for(assumptions, main, stats: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Blessing of Lunaris' gained Cold on Spells and its Moonbeams (see above). The beams come as an
    added_input mod; a note's entry_cut takes PoB's own entry for the beam out."""
    from builder.search import bosses, models
    from builder.search.assumptions import _child_left, main_time_share, skill_types_of
    if not rules10.on() or LUNARIS_ENTRY in forbidden:
        return [], []
    build = assumptions.build
    group = next((g for g in build.groups() if g.get("enabled", True)
                  and any(x.get("name") == LUNARIS and x.get("enabled", True) for x in g.get("gems") or [])), None)
    if group is None:
        return [], []
    info = next((s for s in (build.call("activeSkills", levelStats=[LUNARIS]) or {}).get("skills") or []
                 if s.get("name") == LUNARIS and not s.get("disabled")), None)
    if info is None:
        return [], []
    skill = models.Skill.of(info)
    gain = number((skill.level_stats or {}).get(LUNARIS_GAIN_STAT))
    base_duration = number((skill.level_stats or {}).get("base_skill_effect_duration")) / 1000 or LUNARIS_DURATION
    duration, dur_how = lunaris_duration(build, group, base_duration)
    expiry, expiry_how = (stats or {}).get("_buff_expiry") or (1.0, "")
    duration *= expiry
    cooldown = (skill.cooldown or LUNARIS_COOLDOWN) / (skill.cooldown_recovery or 1.0)
    up = lunaris_uptime(duration, cooldown)
    up_how = (f"lasts {duration:.1f} s ({dur_how})" + (f" (x{expiry:.3f}: {expiry_how})" if expiry != 1.0 else "")
              + f", its cooldown {cooldown:.1f} s, used off cooldown: up {up:.0%} of the fight")
    mods, notes = [], []
    if gain > 0 and up > 0:
        mods.append(models.raw_mod("DamageGainAsCold", "BASE", gain * up, tag="BlessingOfLunaris", mod_flags=["Spell"]))
        notes.append({
            "label": f"{LUNARIS}: {gain:g}% of Spell Damage gained as extra Cold while the Buff lasts*",
            "value": f"+{gain * up:.1f}% as Cold on Spells", "confidence": "MEDIUM", "entry": LUNARIS_ENTRY,
            "basis": (f"PoB maps no reader for it. {gain:g}% x the Buff's uptime ({up_how}). Its Energy Shield cost "
                      "not counted"),
            "play": (f"Use {LUNARIS} whenever it is off cooldown: up {up:.0%} of the fight; your Spells gain {gain:g}% of "
                     "their damage as Cold while it lasts. Without it: none.")})
    n = next((i for i, s in enumerate(group.get("skills") or [], 1) if s.get("id") == LUNARIS_BEAM_ID), 0)
    if not n or main is None:
        return mods, notes
    types = set(skill_types_of(build.ctx, main.name))
    sets = build.call("setRates", index=group["index"], active=n)["sets"] or [{}]
    row = max(sets, key=lambda x: number(x.get("TotalDPS")))
    # (POE2T31357: PoB gives the triggered beam no rate, Speed 0: its hit from the set, its rate from its own cooldown)
    own = next((r for r in (build.call("activeSkills") or {}).get("skills") or [] if r.get("skillId") == LUNARIS_BEAM_ID),
               {})
    cooldown_beam = (number(own.get("cooldown")) or LUNARIS_BEAM_COOLDOWN) / (number(own.get("cooldownRecovery")) or 1.0)
    cap = number(row.get("Speed")) or 1 / cooldown_beam
    beam = (number(row.get("TotalDPS")) / number(row.get("Speed")) if number(row.get("Speed")) > 0
            else number(row.get("AverageHit")) or number(row.get("AverageDamage")))
    pob = 0.0
    if group.get("fullDPS"):
        full = next(iter(build.call("useRates", indices=[group["index"]], actives=[n])["rates"]), None) or {}
        pob = number(full.get("TotalDPS")) * _child_left(build, group)
    cut = {"Moonbeam": pob} if pob > 0 else {}
    if not LUNARIS_COLD_SPELL <= types:
        notes.append({"label": f"{LUNARIS}: Moonbeams*", "value": "0 DPS", "confidence": "MEDIUM",
                      "entry": LUNARIS_ENTRY, "entry_cut": cut,
                      "basis": f"{main.name} isn't a Cold Spell, so it calls down no Moonbeams"
                               + (f"; PoB's own {pob:,.1f} DPS entry for the beam taken out" if pob > 0 else "")})
        return mods, notes
    got = {**stats, **build.call("stats", fields=["Speed", "HitChance"])}
    hits = number(got.get("Speed")) * models.spread_hits(got) * models.hit_fraction(got) * main_time_share(build, main)
    boss = {"_boss": getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT,
            bosses.HELD_INPUT: getattr(build, "boss_held", None)}
    radius = number(row.get("AreaOfEffectRadius")) / 10 or LUNARIS_RADIUS
    there, there_how = bosses.still_there(boss, radius, LUNARIS_DELAY)
    there_fixed, _ = bosses.still_there(boss, radius, LUNARIS_DELAY, moves="fixed")
    rate = lunaris_beams(cap, hits, up, there)
    dps = rate * beam
    if dps > 0:
        mods.append(models.added_input("BlessingOfLunaris", dps))
    standing = lunaris_beams(cap, hits, up) * beam
    notes.append({
        "label": f"{LUNARIS}: a Moonbeam on your Cold Spell Hits while the Buff lasts*", "value": f"{dps:,.1f} DPS",
        "confidence": "MEDIUM", "entry": LUNARIS_ENTRY, "entry_cut": cut,
        "basis": (f"one beam on the boss per Hit ({hits:.2f} Hits a second from {main.name}), at most {cap:.2f} a second "
                  f"(the beam's cooldown), while the Buff is up ({up_how}): {rate:.3f} beams a second at {beam:,.1f} "
                  f"each (PoB's Moonbeam). Its extra beams go to other targets: none on a lone boss. The beam strikes "
                  f"0.95 s after the Hit: {there_how}, x{there:.2f} (rows: the boss standing still {standing:,.1f} DPS; "
                  f"every move its mean length {lunaris_beams(cap, hits, up, there_fixed) * beam:,.1f})"
                  + (f"; PoB's own {pob:,.1f} DPS entry (the cooldown rate all fight) taken out" if pob > 0 else "")),
        "play": (f"Keep {LUNARIS} up and keep hitting with {main.name}: a Moonbeam follows a Hit, one each "
                 f"{1 / cap if cap > 0 else 0:.1f} s at most: {dps:,.1f} DPS here; without the Buff: 0.")})
    return mods, notes


# (GEMR24 row 3; GEMR23's row 5 screen of MECHR18 rank 82: an UNDERCOUNT, nothing read it) Rending Dash's Blood Loss
# consumption. 1.0 act_str.lua RendingDashPlayer (game 27434897): "enemies suffering from Blood Loss lose extra life";
# its constant stats sword_dash_consume_%_of_blood_loss 100, sword_dash_blood_loss_percent_of_max_life_consumed_to_apply_
# 1_sec_life_loss 10, and level stat sword_dash_%_consumed_blood_loss_to_deal_as_life_loss (35 at level 1, 50 at 20;
# GEMR33 / TRAIN186A: was misread as 300 / 375, which are the level rows' FIRST column,
# active_skill_consume_wind_blade_with_magnitude_+%_final_on_hit: checked, 1.0 game-27491293 act_str.lua RendingDashPlayer
# stats order and its rows {300, 35} / {375, 50}; an OVERCOUNT x7.5 wherever the level stats weren't read);
# the game's text (skill_stat_descriptions.csd, the three stats together): "Consumes {0}% of Blood Loss on the target to
# cause it to Lose Life equal to {1}% of consumed Blood Loss at a rate of {2}% of maximum Life per second". KeywordPopups
# BloodLoss: "All Physical damage over time taken by a target (including Bleeding) is accumulated as Blood Loss. A target
# can never have more Blood Loss than the amount of Life it's missing." Life Loss isn't mitigated (blood_hunt_model's
# note). Nothing read it (checked: git grep -i "sword_dash|blood.loss|BloodLoss" over builder: Blood Hunt's explosions,
# the Bleed state, Conviction / Atziri's Acuity lines only).
# The model: each dash consumes ALL the Blood Loss since the last one, so over the fight the life lost is the % of all the
# Blood Loss the boss accumulates (the rate a dash comes at decides only how it's spread), whenever the build dashes at
# all: its uses from the build (the main's own Speed, else its group's rate: conditions.skill_use_rate, its cooldown or
# the search's chosen press rate; no use: 0, said). The Blood Loss: the Bleed PoB counts (Best Bleed DPS among the Full
# DPS skills, else the main's BleedDPS: Rending Dash "cannot cause bleeding" itself) + the build's "causes Blood Loss"
# lines on the main's Physical hits (models.HIT_BLOOD_LOSS, as Blood Hunt reads them). Not read: other Physical damage
# over time (an UNDERCOUNT, labelled); the 10% of maximum Life a second delivery (a boss's Life over 10 s: far above any
# Bleed's rate, not binding); Blood Hunt reading the same Blood Loss as the main (whether its explosions consume it is
# UNVERIFIED: a possible OVERCOUNT for that pair, labelled).
RENDING_DASH = "Rending Dash"
RENDING_ENTRY = "model-gemr24-rending-dash-blood-loss"
RENDING_PCT_STAT = "sword_dash_%_consumed_blood_loss_to_deal_as_life_loss"
RENDING_CONSUME_STAT = "sword_dash_consume_%_of_blood_loss"
RENDING_PCT = 50.0  # (level 20, when the level stats aren't read; was 375, the Wind Blade stat's number)
# (GEMR33, TRAIN186A's DOUBLE MODEL note, 18 Dec) mech-r1 MECHR8's mechr1.dash_blood_loss reads the same Blood Loss as Life
# Loss and is the one kept on main (TRAIN186 t186 1031f6c97): gem-10 no longer calls rending_dash_for (assumptions.py);
# the function stays for its tests and as a second reading, unused.
RENDING_CONSUME = 100.0


# (GEMR34; AUDIT106 A67-458, an UNDERCOUNT: TRAIN186 kept mech-r1's reader, which reads SIDE dashes only, so a MAIN
# Rending Dash lost its Blood Loss reading when gem-10's call was dropped) main_rending_dash gives the main as one more
# dash to mechr1.dash_blood_loss (one reader, its numbers and notes): (name, uses a second, levelStats), uses = the main's
# own Speed at what its pools pay and its time share (models.at_main_share over at_paid_share: PoB's Speed already waits
# out its cooldown). The Blood Loss is then mech-r1's: Best Bleed DPS among the Full DPS skills (Rending Dash itself
# "cannot cause bleeding") + the 'causes Blood Loss' lines on the main's Physical hits; under mech-r1's reading (Blood Loss
# stays until Consumed) the dash's own hits' Blood Loss is Consumed by the next dash, so it counts (gem-10's old reading
# left it out: cautious, not data).
def main_rending_dash(build, main) -> list[tuple[str, float, dict]]:
    """[(Rending Dash, its uses a second, levelStats)] when the main skill is Rending Dash, else []."""
    from builder.search import models

    if main is None or main.name != RENDING_DASH:
        return []
    stats = build.call("stats", fields=["Speed", "HitChance"])
    uses = models.number(models.at_main_share(models.at_paid_share(build, stats)).get("Speed"))
    raw = build.call("activeSkills", levelStats=[RENDING_DASH])
    level = next((s.get("levelStats") or {} for s in raw.get("skills") or [] if s.get("name") == RENDING_DASH
                  and not s.get("disabled") and s.get("levelStats")), {})
    return [(RENDING_DASH, uses, level)]


def rending_dash_loss(pct: float, consume: float, blood_loss: float, uses: float) -> float:
    """Life Loss a second: pct% of the consumed share of all the Blood Loss the boss accumulates, when the build dashes."""
    if uses <= 0 or blood_loss <= 0:
        return 0.0
    return max(pct, 0.0) / 100 * min(max(consume, 0.0), 100.0) / 100 * blood_loss


def rending_dash_for(build, main, texts: list[str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Rending Dash's Blood Loss consumption (the note above); nothing without a Rending Dash."""
    from builder.search import conditions, models

    groups = build.call("groups")["groups"]
    group = next((g for g in groups if g.get("enabled") is not False and any(
        x.get("name") == RENDING_DASH and x.get("enabled", True) and not x.get("support") for x in g.get("gems") or [])),
        None)
    is_main = main is not None and main.name == RENDING_DASH
    if group is None and not is_main:
        return [], []
    label = "Rending Dash: Blood Loss consumed as Life Loss*"
    stats = build.call("stats", fields=["Speed", "HitChance", "PhysicalHitAverage", "MainHand.PhysicalHitAverage",
                                        "BleedDPS"])
    if is_main:
        uses, how = models.number(models.at_main_share(stats).get("Speed")), "the main skill's own uses"
    else:
        rates = build.call("useRates", indices=[group["index"]])["rates"]
        # (POE2T31368: where PoB doesn't resolve the skill its group's row is another skill's, Punch: never read that)
        rate = next((r for r in rates if r.get("name") == RENDING_DASH), None)
        if rate is None:
            uses, how = 0.0, ("PoB gives Rending Dash no use row in this build (its weapon / its requirements: "
                              f"{', '.join(str(r.get('name')) for r in rates) or 'none'} instead), so no dash: 0")
        else:
            uses, how, _low = conditions.skill_use_rate(rate, models.press_choices(build))
    raw = build.call("activeSkills", levelStats=[RENDING_DASH])
    level = next((s.get("levelStats") or {} for s in raw.get("skills") or [] if s.get("name") == RENDING_DASH
                  and RENDING_PCT_STAT in (s.get("levelStats") or {})), {})
    pct = number(level.get(RENDING_PCT_STAT)) or RENDING_PCT
    consume = number(level.get(RENDING_CONSUME_STAT)) if RENDING_CONSUME_STAT in level else RENDING_CONSUME
    best = max((number(e.get("dps")) for e in (build.stats or {}).get("SkillDPS") or []
                if e.get("name") == "Best Bleed DPS"), default=0.0)
    bleed = best or (0.0 if is_main else number(stats.get("BleedDPS")))
    share = sum(float(m.group(1)) / 100 for t in texts if (m := models.HIT_BLOOD_LOSS.match(t.strip())))
    hits = 0.0 if is_main else number(stats.get("Speed")) * models.spread_hits(stats) * models.hit_fraction(stats)
    physical = number(stats.get("PhysicalHitAverage")) or number(stats.get("MainHand.PhysicalHitAverage"))
    blood_loss = bleed + share * physical * hits
    dps = rending_dash_loss(pct, consume, blood_loss, uses)
    overlap = (" With Blood Hunt as the main, both read this Blood Loss (whether its explosions consume it is "
               "UNVERIFIED: a possible OVERCOUNT for that pair)." if main is not None and main.name == models.BLOOD_HUNT
               else "")
    note = {"label": label, "value": f"{dps:,.0f} DPS", "confidence": "MEDIUM", "entry": RENDING_ENTRY,
            "basis": (f"{uses:.3f} dashes a second ({how}); each consumes {consume:g}% of the boss's Blood Loss (all "
                      f"Physical damage over time it takes: Bleeding {bleed:,.0f}/s"
                      + (f", + {share:.0%} of {physical * hits:,.0f} Physical hit DPS (the 'causes Blood Loss' lines)"
                         if share and hits else "")
                      + f") as Life Loss at {pct:g}% of it (the 1.0 game files: RendingDashPlayer), delivered at 10% of "
                      f"the boss's maximum Life a second (not binding), unmitigated: {dps:,.0f} DPS. "
                      + ("No dash: 0. " if uses <= 0 else "") + ("No Bleed or Blood Loss line: 0. " if blood_loss <= 0
                                                                   else "")
                      + "Not read: other Physical damage over time (an UNDERCOUNT)." + overlap),
            "play": (f"Bleed the boss, then dash through it with {RENDING_DASH} as its cooldown allows: it takes "
                     f"{pct:g}% of the Blood Loss gathered since the last dash as Life Loss ({dps:,.0f} DPS here; "
                     f"without dashing: 0).")}
    mods = [models.added_input("RendingDashBloodLoss", dps)] if dps > 0 else []
    return mods, [note]


# (GEMR25 row 1; GEMR24's POE2T31387 finding, checked on real PoB POE2T31388, an OVERCOUNT x2) With two daggers, PoB adds
# its own "Default Attack" group (CalcSetup's characterMeleeSkills[main hand][off hand]: Dagger Stab for Dagger +
# Dagger; none for Dagger + Shield), a skill of the SAME NAME as the search's Dagger Stab group. The press choice is keyed
# by name (models.press_choice), so the Impale readers (vortex.impale_inflow, assumptions.impale, maligaro_sources) rated
# BOTH groups at the one press rate: Blade Vortex read 0.61 Impales/s from a 0.5/s Dagger Stab press (0.30 each). It was
# not "one row per hand", as first thought: useRates gives one row a group, and the second row was that other group.
# press_model charges press time only for pressed groups in Full DPS (assumptions.pressed_group), and the default copy is
# out of Full DPS, so its uses were never paid for. Now: a Default Attack group out of Full DPS whose row would take a
# press rate that another (the search's own) group of the same name also takes counts 0 (the player presses ONE Dagger
# Stab, the search's). A Default Attack group alone with its name keeps the press (it is the only button of that name);
# one in Full DPS is charged by press_model, so it keeps its rate too. Cooldown and triggered rows keep their own rate.
DEFAULT_ATTACK_SOURCE = "Default Attack"


def _press_key(rate: dict, choices: dict | None) -> str | None:
    """The choices key models.press_choice matches for a useRates row (the first in order), or None."""
    name = str(rate.get("name") or "")
    for skill in choices or {}:
        if name == skill or name.startswith(f"{skill} ") or name.startswith(f"{skill}:"):
            return skill
    return None


def unpaid_press_copies(rates: list[dict], choices: dict | None, groups: list[dict]) -> dict[int, str]:
    """{group index: why} for the rows that count 0 Impales / uses (see above): a Default Attack group out of Full DPS
    whose press-rated row shares its press key with a row of a group that isn't a Default Attack copy."""
    from builder.search import conditions as conditions_mod

    by_index = {g.get("index"): g for g in groups or []}

    def pressed(rate: dict) -> str | None:
        if rate.get("triggered") or conditions_mod.cooldown_cycle_10(rate) > 0:
            return None
        key = _press_key(rate, choices)
        return key if key is not None and number((choices or {}).get(key)) > 0 else None

    keyed: dict[str, list[dict]] = {}
    for rate in rates:
        if (key := pressed(rate)) is not None:
            keyed.setdefault(key, []).append(rate)
    out: dict[int, str] = {}
    for key, rows in keyed.items():
        default = [r for r in rows if (by_index.get(r.get("index")) or {}).get("source") == DEFAULT_ATTACK_SOURCE]
        own = [r for r in rows if r not in default]
        if not own:
            continue
        for r in default:
            if (by_index.get(r.get("index")) or {}).get("fullDPS"):
                continue
            out[r["index"]] = (f"PoB's {DEFAULT_ATTACK_SOURCE} copy of {key} (out of Full DPS, its uses unpaid): the "
                               f"{number(choices[key]):.3g}/s press is the search's own {key} group's, counted once")
    return out


# (GEMR28 row 1; RESEARCH123 T9 HIGH: an UNDERCOUNT; no reader (checked 17 Dec: git grep -i "foul.?eye|lightless|phantasmal_eye"
# over builder / engine on gem-10, items-17, mech-r1, roles-1, parse-3: only item data and the ledger)) Foul Eye, The Watcher in the Dark's Lightless
# Stalker. The game (27464856): ActiveSkills lightless_stalker: "Summons an immortal Lightless Stalker Minion which puts
# enemies it Hits under the Watcher's Gaze. Killing those enemies, or Hitting them if Rare or Unique, Triggers Foul Eye to
# summon a temporary Minion"; lightless_stalker.csd: "Lightless Stalker's Hits put targets under the Watcher's Gaze for 6
# seconds" and phantasmal_eye_spawn_chance_on_hit_%_against_rare_unique 20: "20% chance to Trigger Foul Eye when you or
# your Minions Hit a Rare or Unique enemy under the Watcher's Gaze"; lightless_stalker_eye_summon (Foul Eye): "Summons a
# temporary Foul Eye Minion. The minion casts a spell that deals Physical damage", Limit 12, duration 10 s (stat set
# LightlessStalkerPhantasmalEyeSummonPlayer), no cooldown (GrantedEffectsPerLevel 47266-47285 carry none).
# The Foul Eye monster (MonsterVarieties 2634 Soulwrest/PhantasmalEye): DamageMultiplier 70; its one skill
# GSPhantasmalEyeBeamPlayerMinion (GrantedEffects 4733): an area Physical spell, 0.8-1.2 x the effectiveness
# (BaseEffectiveness 1.05, Incremental 0.25, DamageIncremental 0.0345: level 1 gives 3-5, the table's BaseResolvedValues),
# 11% spell crit; its time is the animation's (action_attack_or_cast_time_uses_animation_length): SpellAreaOfEffect =
# "attack_01, attack_02" in phantasmaleye.act, rig AbyssScourgeEyes 1000 / 1500 ms (mean 1.25 s, equal odds as
# tools/build_anim_lengths.py reads a list), emerge_01 1500 ms at summon (snapshot-27464856). The Stalker
# (LightlessStalker.act, rig AbyssFloatingSentinel): Haunting Bolt 0.666 s, Eye Blast 1.5 s, both apply the Gaze on hit:
# it hits far more often than once per 6 s, so the boss stays under the Gaze (MEDIUM).
# PoB 1.0 lists Lightless Stalker and Foul Eye (items-17's POE2T31668) but has no minion for either (checked: the 1.0
# overlay's Minions.lua / Spectres.lua hold no Soulwrest / PhantasmalEye / Lightless Stalker row; GEMR24's search), so it
# scores them 0.
# MODEL (no flat rate; CAUTIOUS, the manager's 11:56 ruling on GEMR28): eyes are born at 0.2 x the Hits on the boss a
# second from you (the main's hits at its share) and the Stalker (1 / 1.5 s, its slower attack: the lower reading).
# (GEMR28's HEADLINE, now a ROW since GEMR31 below) the eyes' own beams summon NO eyes: about 2 eyes
# a hit a second. ROW: they do (the text's "you or your Minions"; a 10 s eye beams (10 - 1.5) / 1.25 = 6.8 times, so it
# calls 1.36 new eyes and the chain fills the Limit 12). At the Limit a new eye replaces the oldest (the usual
# minion-limit rule; shorter lives, more of each spent emerging: the lower reading); row: it fails (each lives 10 s).
# THE RAMP (an OVERCOUNT otherwise on short fights): no eye is up at the fight's start; the eyes are followed from 0
# over the preset's real fight (fight_ramp.real_fight: its pool over the build's DPS; none read: the steady state),
# each born eye beaming from 1.5 s (emerge) to its death, in 0.25 s steps (foul_eye_fight); the mean over the fight is
# the headline. The level: PoB's minion level for the gem level (data.minionLevelTable, as Bone Offering's spike);
# your minion modifiers through the bridge's minionHitMore (the skill's MinionModifier lines on a Physical area spell
# hit; the Watcher's "Minions deal (80-120)% increased Damage" among them). Through the boss's Armour and Physical
# reduction. NOT in the headline (each an UNDERCOUNT, rows with their DPS since GEMR29): the beam's 11% crit; the
# Lightless Stalker's own spells' damage (PoB has no minion for it either; STALKER_BOLT / STALKER_BLAST); the Watcher's
# "Minions explode on death" on the eyes' deaths (WATCHER_EXPLODE). Named only: minion Cast Speed.
FOUL_EYE = "Foul Eye"
FOUL_EYE_STALKER = "Lightless Stalker"
FOUL_EYE_ENTRY = "model-gemr28-foul-eye-beam"
FOUL_EYE_INPUT = "FoulEyeBeam"
# (GEMR34; the manager 19 Dec 06:01, THE USER's named-main rule, memory named-main-involvement: "it's fine if the main
# skill actually triggers other skills to go off") Who triggers the eyes, for the named main's involvement check
# (involvement.owned_weight through Objective.added_owners): an eye comes at 20% a Hit under the Gaze from YOUR Hits (the
# main's), the Lightless Stalker's and the eyes' own beams (foul_eye_fight's three sources). Headline (GEMR35, the
# MANAGER DECISION 19 Dec, OPEN_QUESTIONS.md, THE USER may overrule): by LINEAGE, "what it triggers" read transitively:
# an eye an eye's beam triggered counts for whoever STARTED the chain, its first ancestor's source, so the main's part
# is own / (own + Stalker) (each seed eye carries the same expected self-fed descendants at the steady state, whatever
# its source, so the self-fed eyes split as their seeds). Row: the DIRECT reading (GEMR34's old headline), each eye for
# the Hit that triggered it, own / (own + Stalker + beams), the lower reading for the main.
# Published as build.foul_eye_owners ({skill: DPS}); assumptions puts it under the added source's name.
FOUL_EYE_OWNERS = "foul_eye_owners"
FOUL_EYE_SOURCE = "Foul Eye Beam"  # (involvement.added_named's name for the FoulEyeBeam input)
FOUL_EYE_EFFECTIVENESS = (1.0499999523162842, 0.25, 0.03449999913573265)  # (base, incremental, damage incremental)
FOUL_EYE_ROLL = (0.8, 1.2)
FOUL_EYE_DAMAGE_MULT = 0.70  # (MonsterVarieties PhantasmalEye DamageMultiplier 70)
FOUL_EYE_CHANCE = 0.20  # (phantasmal_eye_spawn_chance_on_hit_%_against_rare_unique 20)
FOUL_EYE_LIMIT = 12.0
FOUL_EYE_DURATION = 10.0
FOUL_EYE_BEAM_TIME = 1.25  # s (mean of attack_01 1000 / attack_02 1500 ms)
FOUL_EYE_EMERGE = 1.5  # s (emerge_01)
FOUL_EYE_CRIT = 0.11  # (SpellCritChance 1100: a row, not the headline)
FOUL_EYE_STALKER_HITS = 1 / 1.5  # the Stalker's hits a second (its slower attack, Eye Blast 1.5 s)
FOUL_EYE_GAZE = 6.0  # s
# (GEMR31, RESEARCH125 B1 / B3(b); the manager 14:05) The HEADLINE now has the eyes' own beams summoning eyes
# (MEDIUM-HIGH: "when you or your Minions Hit ... under the Watcher's Gaze", and an eye is one of your Minions), but only
# while the boss is under the Gaze, which only the Stalker's own Hits apply (apply_lightless_stalker_gaze_on_hit on its
# Gaze cone, Haunting Bolt and Eye Blast, not on the eye's beam), 6 s a hit: the Gaze share = min(1, 6 s x the Stalker's
# Hits a second) (foul_eye_gaze_share), multiplying every eye birth, the eyes' own included. At the Limit the OLDEST eye
# disappears (KeywordPopups 416 Limit: "the oldest effect will disappear", HIGH): replace=True, the 'fails at the
# Limit' row dropped. The Stalker's hit rate: the rig's slower attack, Eye Blast 1.5 s (the lower reading of the rig);
# poe2db's cast times (Haunting Bolt 2.0 s, Eye Blast 1.0 s) as a row (the Gaze still whole at 2.0 s: 6 x 0.5 >= 1).
# Its minion Speed: PoB has no Stalker minion (not read, named). Row: the old cautious reading, no self-feed.
FOUL_EYE_STALKER_SLOW_POE2DB = 2.0  # s (poe2db Haunting Bolt cast time: a row)


def foul_eye_gaze_share(stalker_hits: float) -> float:
    """(GEMR31) The share of the fight the boss is under the Watcher's Gaze from the Stalker's own Hits a second."""
    return min(1.0, max(number(stalker_hits), 0.0) * FOUL_EYE_GAZE)
# (GEMR29 row 3: rows only, the headline unchanged) The Stalker's own spells (game 27464856, GrantedEffectStatSets 9333 /
# 9334: spell_minimum / maximum_base_physical_damage, 0.8-1.2 x the effectiveness, 11% crit; MonsterVarieties 2635
# LightlessStalker DamageMultiplier 100): Haunting Bolt (LightlessStalkerArc: BaseEffectiveness 3.25, incremental 0.25,
# damage incremental 0.0345; 0.666 s) and Eye Blast (LightlessStalkerEyeBlast: 5, 0.25, 0.038; 1.5 s). Which it casts
# when is its AI's (not in the data): two rows, Eye Blast alone each 1.5 s (the hit rate the headline already uses)
# and Haunting Bolt alone each 0.666 s (close to each other at minion level 32).
STALKER_BOLT = ((3.25, 0.25, 0.03449999913573265), 0.666)
STALKER_BLAST = ((5.0, 0.25, 0.03799999877810478), 1.5)
STALKER_DAMAGE_MULT = 1.0  # (MonsterVarieties LightlessStalker DamageMultiplier 100)
# The Watcher in the Dark: "Minions explode on death, dealing (8-12)% of their maximum life as Physical Damage to enemies
# within 2 metres" (UniqueMinionsExplodeAsPercentPhysicalOnDeath1; builder/preview/uniques.json). An eye's Life: PoB's
# monsterAllyLifeTable at its minion level x the Foul Eye's LifeMultiplier 70 (MonsterVarieties 2634), your minion Life
# modifiers not read (the lower reading). Whether an eye that EXPIRES (10 s) or is replaced at the Limit "dies" for it is
# UNVERIFIED, as is the eye being within 2 m of the boss: a row, one blast an eye born.
FOUL_EYE_LIFE_MULT = 0.70
WATCHER_EXPLODE = 0.10  # (8-12)%: the mean


def foul_eye_hit(level: float, effectiveness: tuple = FOUL_EYE_EFFECTIVENESS) -> float:
    """One Foul Eye beam's (or, with the Stalker's `effectiveness`, its spell's) mean base Physical hit at minion
    `level`, before the monster's damage multiplier."""
    from builder.search.models import SKILL_BASE_EFFECTIVENESS
    lv = max(int(number(level) or 1), 1)
    base, inc, dmg = effectiveness
    eff = SKILL_BASE_EFFECTIVENESS * base * (1 + inc * (lv - 1)) * (1 + dmg) ** (lv - 1)
    low, high = (round(eff * r) for r in FOUL_EYE_ROLL)
    return (low + high) / 2


def foul_eye_beams(hits: float, gaze: float = 1.0, replace: bool = True, self_feed: bool = True
                   ) -> tuple[float, float, float]:
    """(beams a second on the boss, eyes up, an eye's life in s) in the steady state. `hits`: the other Hits on the boss
    a second (you and the Stalker); `gaze`: the share of the fight the boss is under the Gaze; `replace`: a new eye at
    the Limit replaces the oldest (else it fails); `self_feed`: the eyes' own beams trigger eyes."""
    hits, gaze = max(number(hits), 0.0), min(max(number(gaze), 0.0), 1.0)
    if hits <= 0 or gaze <= 0:
        return 0.0, 0.0, 0.0
    per_active = 1 / FOUL_EYE_BEAM_TIME
    births = FOUL_EYE_CHANCE * gaze * hits
    eyes = life = beams = 0.0
    for _ in range(500):
        eyes = min(FOUL_EYE_LIMIT, births * FOUL_EYE_DURATION)
        life = min(FOUL_EYE_DURATION, FOUL_EYE_LIMIT / births) if replace and births > 0 else FOUL_EYE_DURATION
        each = per_active * max(life - FOUL_EYE_EMERGE, 0.0) / life if life > 0 else 0.0
        beams = eyes * each
        new = FOUL_EYE_CHANCE * gaze * (hits + (beams if self_feed else 0.0))
        if abs(new - births) < 1e-9:
            break
        births = 0.5 * births + 0.5 * new
    return beams, eyes, life


FOUL_EYE_STEP = 0.25  # s (the fight simulation's step: the emerge 6 steps, a life 40)


def foul_eye_fight(hits: float, seconds: float, gaze: float = 1.0, replace: bool = True, self_feed: bool = False
                   ) -> tuple[float, float]:
    """(mean beams a second over a fight of `seconds`, eyes up at its end), the eyes followed from none at the start
    (see above); `seconds` <= 0: the steady state (foul_eye_beams)."""
    hits, gaze = max(number(hits), 0.0), min(max(number(gaze), 0.0), 1.0)
    if hits <= 0 or gaze <= 0:
        return 0.0, 0.0
    if not number(seconds) > 0:
        beams, eyes, _ = foul_eye_beams(hits, gaze, replace, self_feed)
        return beams, eyes
    dt, per_active = FOUL_EYE_STEP, 1 / FOUL_EYE_BEAM_TIME
    steps = max(1, int(round(min(number(seconds), 1800.0) / dt)))
    life_steps, emerge_steps = int(round(FOUL_EYE_DURATION / dt)), int(round(FOUL_EYE_EMERGE / dt))
    cohorts: list[list[float]] = []  # [age in steps, eyes], oldest first
    total = 0.0
    for _ in range(steps):
        active = sum(c[1] for c in cohorts if c[0] >= emerge_steps)
        beams = active * per_active
        total += beams * dt
        born = FOUL_EYE_CHANCE * gaze * (hits + (beams if self_feed else 0.0)) * dt
        up = sum(c[1] for c in cohorts)
        if not replace:
            born = min(born, max(FOUL_EYE_LIMIT - up, 0.0))
        cohorts.append([0, born])
        for c in cohorts:
            c[0] += 1
        cohorts = [c for c in cohorts if c[0] < life_steps]
        over = sum(c[1] for c in cohorts) - FOUL_EYE_LIMIT
        while over > 1e-12 and cohorts:  # (replace: the oldest go first)
            take = min(cohorts[0][1], over)
            cohorts[0][1] -= take
            over -= take
            if cohorts[0][1] <= 1e-12:
                cohorts.pop(0)
    return total / (steps * dt), sum(c[1] for c in cohorts)


def foul_eye_for(assumptions, main, stats: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Foul Eye's beams on the boss (see above), as an added_input mod."""
    from builder.search import bosses, models
    if not rules10.on() or FOUL_EYE_ENTRY in forbidden:
        return [], []
    build = assumptions.build
    try:
        setattr(build, FOUL_EYE_OWNERS, {})  # (GEMR34: none until this resolve's eyes are read)
    except Exception:
        pass
    rows = (build.call("activeSkills", levelStats=[FOUL_EYE_STALKER, FOUL_EYE]) or {}).get("skills") or []
    stalker = next((r for r in rows if r.get("name") == FOUL_EYE_STALKER and not r.get("disabled")), None)
    if stalker is None:
        return [], []
    eye = next((r for r in rows if r.get("name") == FOUL_EYE), None) or {}
    gem_level = int(number(eye.get("gemLevel")) or number(stalker.get("gemLevel")) or 1)
    level = models.pob_minion_level(gem_level) or float(2 * gem_level)
    more_raw = eye.get("minionHitMore") if eye.get("minionHitMore") is not None else stalker.get("minionHitMore")
    more = number(more_raw) if more_raw is not None and number(more_raw) > 0 else 1.0
    base = foul_eye_hit(level) * FOUL_EYE_DAMAGE_MULT
    hit = base * more
    armour = number(bosses.defence_vars(bosses.of(stats).name)["enemyArmour"])
    phys = min(max(number(((build.call("getConfig") or {}).get("input") or {}).get("enemyPhysicalReduction")), 0.0),
               100.0)
    def through(h: float) -> float:
        return h * (1 - (armour / (armour + 10 * h) if armour > 0 and h > 0 else 0.0)) * (1 - phys / 100)
    taken = through(hit)
    own = models.hits_per_second(models.at_main_share(stats)) if main is not None and stats else 0.0
    from builder.search import missing6, packs
    gaze = foul_eye_gaze_share(FOUL_EYE_STALKER_HITS)
    on_map = packs.is_mapping_build(build)  # (MISSING6, U90: its kills' eyes; on a map the 20% a Hit is for Rares alone)
    slain, rares, slain_how = missing6.eyes_on_kills(build, stats or {})
    others = (own + FOUL_EYE_STALKER_HITS) * rares + slain / (FOUL_EYE_CHANCE * gaze)
    if on_map:
        seen = {**(stats or {}), **(getattr(build, "boss_stats", None) or {})}
        from builder.search import recovery
        armour = number(packs.map_enemy_config(number(seen.get(recovery.MAPPING_KEY)), seen.get(packs.JUICE_KEY)
                                               ).get("enemyArmour"))
    from builder.search import fight_ramp
    seconds, fight_how = fight_ramp.real_fight(build) if fight_ramp.ON else (0.0, "the fight's ramp is off")
    if on_map:
        seconds, fight_how = 0.0, "pack after pack: eyes last 10 s, longer than the walk"
    beams, eyes = foul_eye_fight(others, seconds, gaze, self_feed=not on_map)
    dps = beams * taken
    if dps <= 0:
        return [], []
    steady, steady_eyes = foul_eye_fight(others, 0.0, gaze, self_feed=not on_map)
    fed = own + FOUL_EYE_STALKER_HITS + steady  # (the direct impetus at the steady state: the row)
    seeds = own + FOUL_EYE_STALKER_HITS  # (GEMR35: the lineage headline, FOUL_EYE_OWNERS' note)
    owners = {k: dps * v / seeds for k, v in ((main.name if main is not None else "", own),
                                              (FOUL_EYE_STALKER, FOUL_EYE_STALKER_HITS))
              if k and v > 0} if seeds > 0 else {}
    try:
        setattr(build, FOUL_EYE_OWNERS, owners)
    except Exception:  # (a frozen test double)
        pass
    lineage = own / (own + FOUL_EYE_STALKER_HITS) if own + FOUL_EYE_STALKER_HITS > 0 else 0.0
    # (GEMR29 row 3) the rows for the parts left out of the headline
    s_more_raw = stalker.get("minionHitMore")
    s_more = number(s_more_raw) if s_more_raw is not None and number(s_more_raw) > 0 else more
    stalker_dps = [through(foul_eye_hit(level, eff) * STALKER_DAMAGE_MULT * s_more) / every
                   for eff, every in (STALKER_BLAST, STALKER_BOLT)]
    eye_life = models.table_at("monsterAllyLifeTable", int(level)) * FOUL_EYE_LIFE_MULT
    births = FOUL_EYE_CHANCE * gaze * others
    blast_dps = births * through(WATCHER_EXPLODE * eye_life) if eye_life > 0 else 0.0
    lone, lone_eyes = foul_eye_fight(others, seconds, gaze, self_feed=False)
    slow_hits = 1 / FOUL_EYE_STALKER_SLOW_POE2DB
    slow, _ = foul_eye_fight(own + slow_hits, seconds, foul_eye_gaze_share(slow_hits), self_feed=True)
    ramp = (f"over the fight ({fight_how}), the eyes followed from none at the start: {beams:.2f} beams a second on "
            f"average, {steady:.2f} once settled ({steady_eyes:.1f} eyes)" if seconds > 0
            else f"the steady state ({fight_how}): {beams:.2f} beams a second")
    note = {
        "label": "Foul Eye (The Watcher in the Dark's Lightless Stalker): its beams on the boss (added to the boss DPS)*",
        "value": f"+{dps:,.1f} DPS", "confidence": "MEDIUM-LOW", "entry": FOUL_EYE_ENTRY,
        "basis": (f"PoB has no Foul Eye minion (0 before). Eyes come at 20% a Hit on the boss under the Watcher's Gaze "
                  f"(the Stalker's Hits keep it up: {gaze:.0%}) from your {own:.2f} Hits a second and the Stalker's "
                  f"{FOUL_EYE_STALKER_HITS:.2f} (the Gaze, 6 s a Stalker Hit, only from its Hits), and from the "
                  "eyes' own beams under the Gaze (they are your Minions: MEDIUM-HIGH). From kills under it: "
                  f"{slain:.2f} a second ({slain_how}). Limit 12, the oldest eye going "
                  f"at the Limit (HIGH), 10 s each ({FOUL_EYE_EMERGE:g} s emerging), a beam each {FOUL_EYE_BEAM_TIME:g} s "
                  f"(the animation's mean): {ramp}. A beam: {base:,.0f} Physical at minion level {level:g} (gem level "
                  f"{gem_level}; x{FOUL_EYE_DAMAGE_MULT:.2f} the Foul Eye's damage multiplier) x{more:.2f} your minion "
                  "modifiers" + ("" if more_raw is not None else " (none read)")
                  + f" = {hit:,.0f}, {taken:,.0f} after the boss's Armour {armour:,.0f}"
                  + (f" and {phys:g}% Physical reduction" if phys else "")),
        "rows": [f"the eyes' own beams summoning none (the old cautious reading; {lone_eyes:.1f} eyes at the fight's "
                 f"end): +{lone * taken:,.1f} DPS",
                 f"the Stalker at poe2db's slowest cast (Haunting Bolt {FOUL_EYE_STALKER_SLOW_POE2DB:g} s, Gaze "
                 f"{foul_eye_gaze_share(slow_hits):.0%}): +{slow * taken:,.1f} DPS",
                 f"no ramp (the steady state): +{steady * taken:,.1f} DPS",
                 f"with the beam's {FOUL_EYE_CRIT:.0%} crit (+100% crit damage, UNVERIFIED for a monster): "
                 f"+{dps * (1 + FOUL_EYE_CRIT):,.1f} DPS",
                 f"with the Lightless Stalker's own spells (PoB has no Stalker minion either; which it casts is its AI's): "
                 f"Eye Blast alone each {STALKER_BLAST[1]:g} s +{stalker_dps[0]:,.1f} DPS more, Haunting Bolt alone each "
                 f"{STALKER_BOLT[1]:g} s +{stalker_dps[1]:,.1f} DPS more (x{s_more:.2f} minion modifiers, through "
                 "the Armour; its 11% crit not read)",
                 f"with the Watcher's minion explosions, one an eye born ({births:.2f}/s; UNVERIFIED whether an eye "
                 f"expiring or replaced at the Limit 'dies', and whether it's within 2 m of the boss): "
                 f"{WATCHER_EXPLODE:.0%} of an eye's {eye_life:,.0f} Life (PoB's ally Life at level {level:g} x"
                 f"{FOUL_EYE_LIFE_MULT:.2f}; your minion Life modifiers not read) +{blast_dps:,.1f} DPS more",
                 "not counted (an UNDERCOUNT): minion Cast Speed on the beam",
                 f"who triggers the eyes, for the named main's share (FOUL_EYE_OWNERS): headline by lineage (an eye "
                 f"another eye's beam summoned counts for whoever started the chain; the manager's decision 19 Dec, "
                 f"THE USER may overrule): {main.name if main is not None else 'the main'} {lineage:.0%}, the Stalker "
                 f"{1 - lineage if seeds > 0 else 0:.0%}; row by the Hit that directly triggered each eye: the main "
                 f"{own / fed if fed > 0 else 0:.0%}, the Stalker {FOUL_EYE_STALKER_HITS / fed if fed > 0 else 0:.0%}, "
                 f"the eyes' own beams {steady / fed if fed > 0 else 0:.0%}"],
        "play": ("Keep Lightless Stalker summoned and keep hitting the boss: each Hit you or the Stalker land has a 20% "
                 f"chance to summon a Foul Eye: about {eyes:.1f} eyes up, +{dps:,.1f} DPS. Without the Stalker: none.")}
    return [models.added_input(FOUL_EYE_INPUT, dps)], [note]


# (GEMR28 row 4; MECHR26 unread_now.tsv row 58, base_secondary_cooldown_modifiable_repeat_interval_ms, 0 readers: an
# UNDERCOUNT) Beetle Swarm, Beetlebite's granted skill (1.0.0 lines 208-214: "It also now grants the Beetle Swarm Skill,
# which passively spawns beetles around you and even more from nearby corpses. The beetles run towards your enemies
# exploding and breaking significant amounts of Armour"). Game 27464856: ActiveSkills beetle_swarm "Harness Kelari's
# power to passively summon Beetle Minions to your aid and Consume Corpses in your Presence to cause even more to burst
# forth. The Beetles rush towards enemies and explode, Breaking their Armour"; beetle_swarm.csd: "2 second duration
# between summoning Beetles" (base_secondary_cooldown_modifiable_repeat_interval_ms 2000), "Modifiers to Cooldown
# Recovery Rate also apply to Beetle summoning and Corpse Consumption frequency", Maximum 6-15 Beetles, 2 Beetles per
# Corpse (1.2 s between Corpse consumptions). The explosion BeetleSwarmExplode (stat set 8732, "Sandblast"): an area
# Physical spell, 1.5 m, 15% crit, active_skill_damage_+%_final_vs_unique_enemies 50, and apply_X_armour_break_on_hit by
# level (BEETLE_LEVELS: the table's BaseResolvedValues and AdditionalStatsValues, gem levels 1-40).
# PoB 1.0's BeetleSwarmPlayer has no minionList and no explosion skill (checked: the overlay's other.lua BeetleSwarmPlayer
# and Minions.lua; its stat set carries base_deal_no_damage), so it scores 0. No earlier reader (checked: git grep -i
# "beetle.swarm|BeetleSwarm|repeat_interval" over builder / engine of gem-10, mech-r1, parse-3: only Beetlebite's item
# text and the ledger; Kelari's Malediction's model, models.kelari_beetles_share, is a different skill with a PoB minion).
# MODEL (no flat rate): passive beetles, one each 2 s / the skill's Cooldown Recovery (PoB's cooldownRecovery on its
# row); each rushes the boss and explodes once (its 1.5 m blast on the boss: MEDIUM; the run's few tenths of a second
# not taken off). A blast: the table's mean hit at the gem level x1.5 vs the Unique boss x your minion modifiers (the
# bridge's minionHitMore; the beetle's own damage multiplier read as 1, as PoB's BeetleMinion: UNVERIFIED), through the
# boss's Armour and Physical reduction. Its Armour Break: the table's amount a blast x blasts a second, handed to the
# Armour Break box as a source beside the main skill (build.beetle_breaks, read by conditions with the other groups'
# breaks). Rows / not counted: the corpse-born beetles (a lone boss leaves none; the build's own corpse sources not
# read here: an UNDERCOUNT where it has them); the 15% crit.
BEETLE_SWARM = "Beetle Swarm"
BEETLE_ENTRY = "model-gemr28-beetle-swarm"
BEETLE_INPUT = "BeetleSwarmBlast"
BEETLE_EVERY = 2.0  # s (base_secondary_cooldown_modifiable_repeat_interval_ms 2000)
BEETLE_VS_UNIQUE = 50.0  # (active_skill_damage_+%_final_vs_unique_enemies)
BEETLE_CRIT = 0.15  # (SpellCritChance 1500: a row)
# (low, high, Armour broken) at gem levels 1-40 (GrantedEffectStatSetsPerLevel, stat set 8732)
BEETLE_LEVELS = (
    (6, 12, 2), (9, 18, 3), (13, 26, 5), (17, 34, 12), (22, 44, 20), (27, 55, 30), (34, 67, 44), (41, 82, 61),
    (49, 98, 91), (58, 116, 133), (68, 137, 190), (80, 160, 267), (93, 187, 395), (108, 217, 578), (125, 250, 836),
    (144, 288, 1131), (165, 330, 1358), (189, 377, 1627), (215, 430, 2060), (245, 489, 2459), (278, 556, 2622),
    (315, 630, 2795), (356, 712, 2980), (402, 804, 3175), (453, 906, 3384), (510, 1020, 3605), (573, 1147, 3839),
    (644, 1287, 4088), (722, 1444, 4354), (809, 1617, 4634), (905, 1810, 4932), (1012, 2024, 5249), (1130, 2261, 5584),
    (1262, 2523, 5940), (1407, 2814, 6318), (1568, 3136, 6720), (1746, 3493, 7145), (1944, 3887, 7596),
    (2162, 4323, 8051), (2403, 4805, 8527))


def beetle_blast(gem_level: int) -> tuple[float, float]:
    """(a blast's mean Physical hit before modifiers, Armour it Breaks) at `gem_level` (1-40, clamped)."""
    low, high, brk = BEETLE_LEVELS[min(max(int(gem_level), 1), len(BEETLE_LEVELS)) - 1]
    return (low + high) / 2, float(brk)


def beetle_row(build) -> dict | None:
    """The build's enabled Beetle Swarm row as it is NOW (activeSkills), or None."""
    rows = (build.call("activeSkills", levelStats=[BEETLE_SWARM]) or {}).get("skills") or []
    return next((r for r in rows if r.get("name") == BEETLE_SWARM and not r.get("disabled")), None)


def beetle_breaks_of(row: dict | None) -> list[tuple[str, float, str]]:
    """[(Beetle Swarm, Armour Broken a second, how)] for a Beetle Swarm `row` (beetle_row), [] for None."""
    if row is None:
        return []
    gem_level = int(number(row.get("gemLevel")) or 1)
    recovery = number(row.get("cooldownRecovery")) or 1.0
    rate = recovery / BEETLE_EVERY
    breaks = rate * beetle_blast(gem_level)[1]
    how = (f"{BEETLE_SWARM}: {rate:.2f} beetles a second (one each {BEETLE_EVERY:g} s / x{recovery:.2f} Cooldown "
           f"Recovery), each Breaking {beetle_blast(gem_level)[1]:,.0f} Armour (gem level {gem_level})")
    return [(BEETLE_SWARM, breaks, how)] if breaks > 0 else []


def beetle_breaks_live(build) -> list[tuple[str, float, str]]:
    """(AUDIT105 A67-435) The Armour Break box's Beetle Swarm source, read from the build as it is NOW: conditions runs
    (resolve) BEFORE Assumptions.models (apply) in a settle step, so build.beetle_breaks, written there, was the LAST
    build's for one step (Beetlebite taken off: the boss stayed Broken, an OVERCOUNT; put on: no Break, an UNDERCOUNT).
    The ban (BEETLE_ENTRY forbidden) is the request's, carried on build.beetle_forbidden."""
    if not rules10.on() or getattr(build, "beetle_forbidden", False):
        return []
    try:
        return beetle_breaks_of(beetle_row(build))
    except Exception:  # (a stand-in build in a unit test)
        return []


BEETLE_ROW_LEVELS = (1, 5, 10, 15, 20)  # (GEMR31: the item's Level (1-20) roll, THE USER's 8 Dec rule)


def beetle_break_seconds(gem_level: int, rate: float, armour: float) -> float | None:
    """(GEMR31) Seconds the beetles' Breaks alone take to Break `armour` at `gem_level` and `rate` beetles a second
    (None: no Break)."""
    per_s = rate * beetle_blast(gem_level)[1]
    return armour / per_s if per_s > 0 else None


def beetle_level_row(gem_level: int, rate: float, armour: float) -> str:
    """(GEMR31; the manager 14:11 from THE USER: Beetlebite's Beetle Swarm level is a ROLL on the item, 'Level (1-20)',
    poe2db's 5 one roll of it; PoB runs the roll the attributes allow, the row's gemLevel) The note's row: the beetles'
    Armour Break a second and the time their Breaks alone take to Break the boss's whole Armour, at the level PoB runs
    and at the other rolls. The headline feeds the Break box the rate at the level run (beetle_breaks_of); whether the
    boss gets Fully Broken there is the box's sum with the build's other Breaks, never assumed."""
    if armour <= 0 or rate <= 0:
        return f"{BEETLE_SWARM}: the boss has no Armour to Break" if armour <= 0 else f"{BEETLE_SWARM}: no beetles"

    def one(lvl: int) -> str:
        sec = beetle_break_seconds(lvl, rate, armour)
        return (f"level {lvl}: {rate * beetle_blast(lvl)[1]:,.0f}/s, "
                + (f"{sec:,.0f} s" if sec is not None and sec < 600 else f"{(sec or 0) / 60:,.1f} min"))
    others = ", ".join(one(lvl) for lvl in BEETLE_ROW_LEVELS if lvl != gem_level)
    return (f"the beetles' Breaks alone against the boss's {armour:,.0f} Armour at the level run, {one(gem_level)} to "
            f"Break it; at the item's other rolls ({others}); the Break box adds the build's other Armour Break")


def beetle_swarm_for(assumptions, main, stats: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Beetle Swarm's beetle blasts on the boss (an added_input mod); sets build.beetle_breaks (this
    step's, for the record) and build.beetle_forbidden (read by beetle_breaks_live, the Armour Break box's source)."""
    from builder.search import bosses, models
    build = assumptions.build
    build.beetle_forbidden = BEETLE_ENTRY in forbidden
    if not rules10.on() or BEETLE_ENTRY in forbidden:
        build.beetle_breaks = []
        return [], []
    row = beetle_row(build)
    if row is None:
        build.beetle_breaks = []
        return [], []
    gem_level = int(number(row.get("gemLevel")) or 1)
    recovery = number(row.get("cooldownRecovery")) or 1.0
    rate = recovery / BEETLE_EVERY
    base, armour_each = beetle_blast(gem_level)
    more_raw = row.get("minionHitMore")
    more = number(more_raw) if more_raw is not None and number(more_raw) > 0 else 1.0
    hit = base * (1 + BEETLE_VS_UNIQUE / 100) * more
    armour = number(bosses.defence_vars(bosses.of(stats).name)["enemyArmour"])
    phys = min(max(number(((build.call("getConfig") or {}).get("input") or {}).get("enemyPhysicalReduction")), 0.0),
               100.0)
    taken = hit * (1 - (armour / (armour + 10 * hit) if armour > 0 and hit > 0 else 0.0)) * (1 - phys / 100)
    dps = rate * taken
    build.beetle_breaks = beetle_breaks_of(row)
    breaks = rate * armour_each
    how = build.beetle_breaks[0][2] if build.beetle_breaks else f"{BEETLE_SWARM}: {rate:.2f} beetles a second"
    if dps <= 0:
        return [], []
    note = {
        "label": f"{BEETLE_SWARM} (Beetlebite): its beetles exploding on the boss (added to the boss DPS)*",
        "value": f"+{dps:,.1f} DPS", "confidence": "MEDIUM-LOW", "entry": BEETLE_ENTRY,
        "basis": (f"PoB has no beetle for it (0 before). {how}. A blast: {base:,.0f} Physical (the game's table at gem "
                  f"level {gem_level}) x{1 + BEETLE_VS_UNIQUE / 100:g} against the Unique boss x{more:.2f} your minion "
                  "modifiers" + ("" if more_raw is not None else " (none read)")
                  + f" = {hit:,.0f}, {taken:,.0f} after the boss's Armour {armour:,.0f}"
                  + (f" and {phys:g}% Physical reduction" if phys else "")
                  + f". Its Armour Break ({breaks:,.0f} a second) goes to the Armour Break box beside the main skill"),
        "rows": [f"with the blast's {BEETLE_CRIT:.0%} crit (+100% crit damage, UNVERIFIED for a minion's): "
                 f"+{dps * (1 + BEETLE_CRIT):,.1f} DPS",
                 "not counted (an UNDERCOUNT where the build has corpses): 2 beetles per Corpse consumed, one each "
                 "1.2 s / Cooldown Recovery; a lone boss leaves none",
                 "the beetle's own damage multiplier read as 1 (PoB's BeetleMinion; UNVERIFIED for the swarm's)",
                 beetle_level_row(gem_level, rate, armour)],
        "play": (f"Wear Beetlebite: a beetle comes every {BEETLE_EVERY / recovery:.1f} s and bursts on the boss, Breaking "
                 f"its Armour. Without it: none.")}
    return [models.added_input(BEETLE_INPUT, dps)], [note]


# (GEMR31; RESEARCH125 B6(a), HIGH; MECHR26 row 176) Soulrend "Repeats 2 times" (SoulrendPlayer / SoulrendDotPlayer
# active_skill_base_number_of_rapid_fire_repeats 2, every level; stat_descriptions "Repeats {0} times"). KeywordPopups 581
# Repeat: "perform the part of the skill where it fires off projectiles ... multiple times in quick succession from a
# single use"; "Triggered skills, Instant skills, and Channelling skills cannot Repeat"; "Skills take 5% longer to
# perform for each time they Repeat" (models.REPEAT_TIME, the rule Barrage / the Seals / Lioneye already apply). PoB maps
# the stat nowhere (checked: the 1.0 overlay's SkillStatMap: RepeatCount comes only from the Spell Echo cascades,
# base_melee_attack_repeat_count and skill_repeat_count; PoB's CalcOffence adds no time for a Repeat and counts a
# Repeat's hits only for traps / mines), so it scores one projectile a 0.8 s use: its use rate x1.10 too high (an
# OVERCOUNT of uses) and its hits a use x3 too low (an UNDERCOUNT). No other reader (checked: git grep -i soulrend over
# builder / engine of gem-10: only the Effigy ChaosDebuff list, complements and Soul Extraction's Decay text). Model, as
# lioneye_model: a used (not Triggered) Soulrend fires 1 + 2 projectiles a use, each taken to hit the boss (the
# projectile seeks: MEDIUM), in 1.10x the use time: hits x3 (a DPS MORE tagged with its 3 hits a use) and Speed x1/1.10.
# The debuff (its DoT) is re-applied, not stacked: the DPS MORE moves PoB's hit DPS only. Other 1.0 Repeat sources and
# their readers (checked: every player GrantedEffectStatSets row of game 27464856 holding a stat id with 'repeat'):
# Barrage (barrage_model), Freezing Salvo / Unleash / Zarokh's Revolt Seals (the Seal model), Lioneye / 'chance to
# Repeat' lines (lioneye_model), all with the 5%; the tamed beast's ArchnemesisAddBuffEchoistPlayer skill_repeat_count:
# no reader (FOR the beast lane, named in the report). Spell Echo / Zarokh's Refrain are Echo cascades, not Repeats.
# (GEMR32, GEMR31's named small OVERCOUNT) A 'Repeatable Spells have N% chance to Repeat (an additional time)' line
# (Now and Again; models.REPEAT_LINE, lines summed, at most 100%) is read by the ledger (now-and-again-repeat /
# tree10a-repeat-additional-spells: x(1 + 0.95 r) more Spell Damage under RepeatableSpell, which Soulrend, Spell +
# Multicastable, meets when not Triggered). Times Soulrend's x3 that MULTIPLIED: 3 (1 + 0.95 r). The game: one more
# Repeat at chance r on top of its 2 ('an additional time'), so 3 + r projectiles a use in 1 + 0.05 (2 + r) the time.
# Soulrend's own MORE is now (3 + r) / (1 + 0.95 r) on its hits (cancelling the ledger's on the hit, its 3 + r hits a
# use to the hit readers) and its Speed 1 / (1 + 0.05 (2 + r)). The ledger's more Spell Damage still reaches its
# debuff's damage over time (re-applied, not stacked: the ledger's own reading for every Repeatable spell, not changed
# here). With both ledger entries forbidden: r 0 (the ledger adds nothing either).
SOULREND_REPEAT_ENTRIES = {"now-and-again-repeat": False, "tree10a-repeat-additional-spells": True}  # (id: 1.0 wording)
SOULREND = "Soulrend"
SOULREND_REPEATS = 2  # (active_skill_base_number_of_rapid_fire_repeats)
SOULREND_ENTRY = "model-gemr31-soulrend-repeats"


def soulrend_chance(texts, forbidden=frozenset()) -> float:
    """(GEMR32) The summed 'Repeatable Spells have N% chance to Repeat' chance (0..1) the ledger reads (see above)."""
    from builder.search import models
    total = 0.0
    for t in texts or ():
        m = models.REPEAT_LINE.search((t or "").strip())
        if not m:
            continue
        extra = "additional time" in m.group(0).lower()
        entry = next(k for k, v in SOULREND_REPEAT_ENTRIES.items() if v == extra)
        if entry not in forbidden:
            total += float(m.group(1))
    return min(1.0, total / 100)


def soulrend_repeats(main, forbidden=frozenset(), texts=()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Soulrend's 2 Repeats a use (3 projectiles) at 5% longer use time each (see above); with a spell
    'chance to Repeat' line (`texts`), one more Repeat at that chance, added, not multiplied (GEMR32)."""
    from builder.search import models
    if not rules10.on() or main is None or getattr(main, "name", None) != SOULREND or SOULREND_ENTRY in forbidden:
        return [], []
    label = f"{SOULREND}: Repeats {SOULREND_REPEATS} times*"
    if getattr(main, "triggered", False):
        return [], [{"label": label, "value": "x1", "confidence": "HIGH", "entry": SOULREND_ENTRY,
                     "basis": "a Triggered Soulrend doesn't Repeat (KeywordPopups Repeat)"}]
    r = soulrend_chance(texts, forbidden)
    hits = 1 + SOULREND_REPEATS + r
    longer = 1 + models.REPEAT_TIME * (SOULREND_REPEATS + r)
    ledger = 1 + 0.95 * r  # (the ledger's more Spell Damage for the line, on the hit too: divided back out)
    mods = [models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (hits / ledger - 1), main.name), hits),
            models.raw_mod("Speed", "MORE", 100 * (1 / longer - 1), main.name)]
    chance_how = (f"; with the build's {r:.0%} chance to Repeat an additional time: {hits:g} projectiles on average, "
                  f"one Repeat more at that chance, ADDED (not x3 times the ledger's x{ledger:.3f}: that would be "
                  f"x{3 * ledger / (1 + models.REPEAT_TIME * SOULREND_REPEATS):.3f}, here x{hits / longer:.3f})"
                  if r > 0 else "")
    return mods, [{
        "label": label, "value": f"x{hits / longer:.3f} hit DPS", "confidence": "MEDIUM", "entry": SOULREND_ENTRY,
        "basis": (f"Soulrend Repeats {SOULREND_REPEATS} times (1.0 stat; PoB reads none): {1 + SOULREND_REPEATS} "
                  f"projectiles a use, each taken to hit the boss (it seeks: MEDIUM), in x"
                  f"{1 + models.REPEAT_TIME * SOULREND_REPEATS:.2f} the use time (KeywordPopups Repeat: 5% longer "
                  f"each): uses x{1 / longer:.3f} (PoB's rate was too high), hits x{hits / longer:.3f}; its debuff "
                  "re-applied, not stacked" + chance_how),
        "play": f"Soulrend: each cast fires {hits} projectiles in {longer:.2f}x the cast time"}]


# (GEMR31; RESEARCH125 B6(b) / B7(b), HIGH; MECHR26 row 209, an UNDERCOUNT: 0 before) Sulphite Grenade's
# "sulphite_grenade_spire_mined_buff_*" stats ARE the Sulphite Intoxication buff (BuffDefinitions sulphite_spire_mined_buff,
# Name 'Sulphite Intoxication'; nothing is mined: a leftover id). The 1.0 skill text: "You and Allies in the blast area
# are granted the Sulphite Intoxication Buff"; on the grenade 10% movement speed, 30% of Damage gained as extra Lightning
# (non_skill_base_all_damage_%_to_gain_as_lightning: every skill), +15% all Elemental Resistances (KeywordPopups 1134
# says +20%: the grenade's own 15 is used, the keyword's a row); "By default it lasts for 6 seconds" (KeywordPopups
# 1134; the set's base_secondary_skill_effect_duration is 0, so no duration modifier read). No reader (checked: git grep
# -i sulphite over builder / engine of gem-10, mech-r1, parse-3, items-17, roles-1: none; PoB maps none of the three
# stats: the 1.0 overlay SkillStatMap). MODEL (the build's own rate, no flat number): uptime = min(1, the grenade's uses a
# second x 6 s) while YOU stand in the blast. The grenade bounces to the boss: you are in its blast when the boss
# distance (the config's enemyDistance) is within its radius (PoB's areaRadius, ~2-2.4 m), else, for a side Sulphite
# group, the play is to fire it at your own feet (its blast then misses the boss: a side group's hits aren't in the
# main score); a MAIN Sulphite Grenade beyond its radius gets none (its blasts must hit the boss), the at-your-feet use a
# row. Allies in the blast (minions) not counted (an UNDERCOUNT for minion builds, named).
SULPHITE = "Sulphite Grenade"
SULPHITE_ENTRY = "model-gemr31-sulphite-intoxication"
SULPHITE_SECONDS = 6.0  # (KeywordPopups 1134 "By default it lasts for 6 seconds")
SULPHITE_BUFF = (10.0, 30.0, 15.0)  # (movement speed %, gain as Lightning %, all elemental resistances %)
SULPHITE_KW_RES = 20.0  # (KeywordPopups 1134's +20%: a row)


def sulphite_uptime(uses: float, seconds: float = SULPHITE_SECONDS) -> float:
    """(GEMR31) Sulphite Intoxication's uptime from `uses` grenades a second whose blast you stand in."""
    return min(1.0, max(number(uses), 0.0) * seconds)


def sulphite_for(assumptions, main, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Sulphite Intoxication on you from your own Sulphite Grenades (see above)."""
    from builder.search import conditions as conditions_mod, models
    if not rules10.on() or SULPHITE_ENTRY in forbidden:
        return [], []
    build = assumptions.build
    group = next((g for g in build.groups() or [] if g.get("enabled", True)
                  and any(x.get("name") == SULPHITE and x.get("enabled", True) for x in g.get("gems") or [])), None)
    if group is None:
        return [], []
    row = next((r for r in build.call("useRates", indices=[group["index"]])["rates"] or []
                if r.get("name") == SULPHITE), None) or {}
    is_main = main is not None and main.name == SULPHITE and getattr(main, "group", None) == group["index"]
    if is_main:
        uses, use_how = number(row.get("speed")), "the main skill's own uses (PoB's Speed, its cooldown in it)"
    else:
        uses, use_how, _ = conditions_mod.skill_use_rate(row, models.press_choices(build))
    radius = number(row.get("areaRadius") or row.get("AreaOfEffectRadius")) / 10 or 2.0
    metres = number(((build.call("getConfig") or {}).get("input") or {}).get("enemyDistance")) / 10
    in_blast = metres <= radius
    up = sulphite_uptime(uses)
    counted = up if (in_blast or not is_main) else 0.0
    # (GEMR37, AUDIT106 409v NIT, an OVERCOUNT in Full DPS) a side group fired at your feet misses the boss, yet PoB's
    # Full DPS scores every one of its blasts on the boss: both ways. The play: only 1 / 6 s of a grenade a second at your
    # feet keeps the buff up as long as all of them would (the uptime is unchanged), the rest at the boss; so its Full DPS
    # entry counts only the uses left for the boss (1 - feet / uses), said.
    feet = min(uses, 1.0 / SULPHITE_SECONDS) if (not is_main and not in_blast and uses > 0) else 0.0
    full_cut = ({SULPHITE: 1.0 - feet / uses} if feet > 0 and group.get("fullDPS") else {})
    ms, gain, res = SULPHITE_BUFF
    label = "Sulphite Intoxication (your Sulphite Grenades' blast)*"
    where = (f"you stand within its {radius:g} m blast at the boss ({metres:g} m away)" if in_blast else
             (f"fire it at your own feet ({metres:g} m from the boss, beyond its {radius:g} m blast; its blasts then miss "
              "the boss)" if not is_main else
              f"you stand {metres:g} m from the boss, beyond the {radius:g} m blast of your main grenades: 0 (firing some "
              f"at your feet instead would give {up:.0%} uptime and lose those blasts' damage)"))
    mods = ([models.raw_mod("DamageGainAsLightning", "BASE", round(gain * counted, 4), tag=SULPHITE_ENTRY),
             models.raw_mod("ElementalResist", "BASE", round(res * counted, 4), tag=SULPHITE_ENTRY),
             models.raw_mod("MovementSpeed", "INC", round(ms * counted, 4), tag=SULPHITE_ENTRY)] if counted > 0 else [])
    return mods, [{
        "label": label, "value": f"{counted:.0%} uptime: +{gain * counted:.3g}% of Damage as Lightning",
        "confidence": "MEDIUM", "entry": SULPHITE_ENTRY,
        "basis": (f"{uses:.3g} grenades a second ({use_how}) x {SULPHITE_SECONDS:g} s = {up:.0%} uptime; {where}. "
                  f"The buff: {gain:g}% of Damage gained as Lightning, +{res:g}% all Elemental Resistances, {ms:g}% "
                  "movement speed (the grenade's stats; PoB reads none: 0 before)"),
        "rows": [f"with the keyword's +{SULPHITE_KW_RES:g}% resistances instead of the grenade's {res:g}%",
                 "not counted (an UNDERCOUNT for minion builds): Allies (your minions) in the blast get it too"]
        + ([f"{feet:.3g} of its {uses:.3g} grenades a second fired at your feet for the buff (enough for {up:.0%} "
            f"uptime), so its Full DPS counts the other {1 - feet / uses:.0%} (A67 409v NIT: not both ways)"]
           if full_cut else []),
        **({"full_dps": full_cut} if full_cut else {}),
        "play": (f"Stand in your Sulphite Grenade's blast ({where}): with it {counted:.0%} uptime of +{gain:g}% "
                 "Damage as Lightning; without it none")}]


# --- Batwing Brume's storm (GEMR33, MECHPLAN1 row 2 "from_stealth_batswarm_duration_+%_final"; an UNDERCOUNT) ---------
# The game (1.0 game 27491293 BatwingBrumePlayer, other.lua; ActiveSkills: "Dissolve into a swarm of bats, reappearing at
# target location and setting loose a Storm of bats. The Storm rapidly deals Attack damage to Enemies in it"): one stat
# set, batwing_brume_batstorm_hit_interval_ms 330, base_skill_effect_duration 12000, batstorm_maximum_number_of_storms_
# allowed 2, radius 22, a 4 s cooldown (GrantedEffectsPerLevel, every level), and from_stealth_batswarm_duration_+%_final 50
# ("50% more Duration if used from Stealth", batwing_brume.csd). PoB maps none of them (checked: vendor SkillStatMap /
# Modules for batstorm / batwing / from_stealth, engine/bridge.lua; no lane tip reads Batwing Brume: git grep over gem-10,
# mech-r1, parse-3, items-17, roles-1, fixup-2, pbexport-8, mech-plan-1, 18 Dec): it scores ONE hit a use at its cooldown
# pace (POE2T33122: 0.173 uses/s, AverageDamage 35.9, TotalDPS 6.2). So, as the main skill:
# - storms up = min(the limit 2, uses a second x a storm's life); a storm's life = PoB's Duration (the build's modifiers),
#   x1.5 for the share of uses made from Stealth (each of the build's Stealth entries a second lets one use start from
#   Stealth: stealth_entries_all; no Stealth source: x1, said);
# - each storm hits the boss every 0.33 s (taken as fixed: no speed stat names it, MEDIUM-LOW) while the boss stays in it
#   (models.storm_stay, the request's boss, PoB's radius; the MECHB116 rule for left-behind damage);
# - each storm hit = PoB's AverageDamage (its hit x hit chance; the storm is the skill's only damage set, MEDIUM).
# A DPS MORE on PoB's number: storms x stay / 0.33 s / PoB's uses a second (a rate, so the hit readers see the storm hits).
# Not read: Batwing Brume beside another main (PoB's one hit a use stays there, an UNDERCOUNT, named); the storm's
# Evasion for allies (defence).
BATWING = "Batwing Brume"
BATWING_ENTRY = "model-gemr33-batwing-storm"
BATWING_INTERVAL_S = 0.33  # batwing_brume_batstorm_hit_interval_ms 330
BATWING_LIMIT = 2.0  # batstorm_maximum_number_of_storms_allowed 2
BATWING_DURATION_S = 12.0  # base_skill_effect_duration 12000 (PoB's Duration read first)
BATWING_STEALTH_MORE = 1.5  # from_stealth_batswarm_duration_+%_final 50
# (AUDIT106 A67-452, a PLAUSIBLE OVERCOUNT up to x2) whether two storms overlapping one enemy both hit it is UNVERIFIED (the
# 1.0 skill and KeywordPopups Storm say nothing either way), so the headline takes the lower reading: one storm hitting
# the boss at a time (as MECHB116's one rule for a placed area: the newest one is placed on the boss); the storms up
# still set how long one is there. Row: both storms up hit it (the limit, 2): RESEARCH128 (18 Dec) leans this way,
# MEDIUM-LOW (each storm has its own timer, no per-target lock stat as Gale's 0.66 s one, the Limit is 2); the headline
# stays one storm until a clip confirms.
BATWING_ON_BOSS = 1.0


def batwing_factor(uses: float, life: float, stay: float, stealth_share: float = 0.0,
                   limit: float = BATWING_LIMIT, interval: float = BATWING_INTERVAL_S,
                   on_boss: float = BATWING_ON_BOSS) -> tuple[float, float, float]:
    """(the DPS MORE factor on PoB's one hit a use, storms up, a storm's life s) for `uses` a second, each storm living
    `life` s (x1.5 for the `stealth_share` of uses from Stealth), the boss in it `stay` of the time, at most `on_boss`
    storms hitting it at once (A67-452: 1, the lower reading; BATWING_LIMIT the row)."""
    if uses <= 0 or life <= 0 or interval <= 0:
        return 1.0, 0.0, 0.0
    life *= 1 + (BATWING_STEALTH_MORE - 1) * min(1.0, max(0.0, stealth_share))
    storms = min(limit, uses * life)
    return min(storms, max(0.0, on_boss)) * max(0.0, stay) / interval / uses, storms, life


def batwing_for(assumptions, main, stats: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): Batwing Brume's storm as the main skill (see above)."""
    from builder.search import bosses, models
    if (main is None or main.name != BATWING or not rules10.on() or BATWING_ENTRY in forbidden
            or getattr(main, "triggered", False)):
        return [], []
    build = assumptions.build
    build.batwing_main = None  # (U509: its storms, for batwing_side's further copies)
    read = build.call("stats", fields=["Speed", "AverageDamage", "Duration", "AreaOfEffectRadius"])
    uses = number(read.get("Speed"))
    if uses <= 0 or number(read.get("AverageDamage")) <= 0:
        return [], []
    life = number(read.get("Duration")) or BATWING_DURATION_S
    radius = number(read.get("AreaOfEffectRadius")) / 10.0
    boss = {"_boss": getattr(getattr(build.ctx, "request", None), "boss", None) or bosses.DEFAULT,
            bosses.HELD_INPUT: getattr(build, "boss_held", None)}
    try:
        entries, entries_how = stealth_entries_all(build, stats)
    except Exception:  # (a stand-in build without groups)
        entries, entries_how = 0.0, []
    share = min(1.0, entries / uses) if entries > 0 else 0.0
    plain_life = life
    _, _, longest = batwing_factor(uses, life, 1.0, share)
    stay, _fixed, stay_how = models.storm_stay(boss, radius, longest)
    factor, storms, life = batwing_factor(uses, plain_life, stay, share)
    plain, plain_storms, _ = batwing_factor(uses, plain_life, stay, 0.0)
    both = batwing_factor(uses, plain_life, stay, share, on_boss=BATWING_LIMIT)[0]  # (A67-452's row)
    build.batwing_main = (factor, storms)
    mods = [models.raw_mod("DPS", "MORE", 100.0 * (factor - 1), main.name)] if abs(factor - 1) > 1e-9 else []
    stealth_how = (f"{share:.0%} of its uses from Stealth ({'; '.join(entries_how)}): storms last x1.5 then"
                   if share > 0 else "no Stealth entry in the build: its 50% more Duration from Stealth never applies (x1)")
    return mods, [{"label": f"{BATWING}'s storm of bats*", "value": f"x{factor:.2f}", "confidence": "MEDIUM-LOW",
                   "entry": BATWING_ENTRY,
                   "basis": (f"PoB scores one hit a use ({uses:.3f} uses/s); the storm hits every {BATWING_INTERVAL_S:g} s "
                             f"for its life ({life:.1f} s; PoB's {plain_life:.1f} s, {stealth_how}), at most "
                             f"{BATWING_LIMIT:g} storms: {storms:.2f} up, one of them hitting the boss at a time (whether two overlapping "
                             f"storms both hit it is UNVERIFIED: the lower reading, AUDIT106 A67-452), the boss in it "
                             f"{stay:.0%} of the time ({stay_how}): {min(storms, BATWING_ON_BOSS) * stay / BATWING_INTERVAL_S:.2f} "
                             f"storm hits a second, each PoB's AverageDamage. Row: every storm up hits it, x{both:.2f} (RESEARCH128 leans "
                             f"this way, MEDIUM-LOW: each storm has its own timer and no per-target lock stat). "
                             f"Without Stealth: x{plain:.2f} ({plain_storms:.2f} storms). 1.0 game files "
                             f"(BatwingBrumePlayer); the 0.33 s taken as fixed (MEDIUM-LOW)"),
                   "play": (f"Keep {BATWING_LIMIT:g} storms on the boss: recast {BATWING} as its cooldown allows"
                            + (", from Stealth when you can (50% longer storms)" if share > 0 else ""))}]


# (GEMR33 row 1b, the manager 18 Dec 09:22; an UNDERCOUNT) Earthrend's extra Fissures. 1.0 makes Earthrend a Fissure skill
# (EarthrendPlayer: SkillType.CreatesFissure; its alternate quality skill_additional_fissure_chance_%), so the Fissure
# supports (base_number_of_additional_fissures: Upheaval 1, Seismic Upheaval 2, Kaom's Madness 3) and every "chance to
# create an additional Fissure" line reach it, but models.FISSURE_SETS (MECHB48's count model) predates 1.0 and leaves it
# out, so the build scored ONE Fissure a use (PoB's one hit, preview.skills' x2 with the eruption) whatever its count.
# Sources of the chance (checked: Stats ids holding "fissure" on Mods, PassiveSkills, GrantedEffectStatSets,
# GrantedEffectQualityStats, every other table with a stat column, game 27491293): the plain skill_additional_fissure_
# chance_% (Mods AdditionalFissure1 40-60, the Amanamu mace suffixes 15-25 / 25-31, CorruptionUpgradeAdditionalFissure
# Chance 20-40, TwistedEmpyreanVerisiumImplicitAdditionalFissures1 50, gem quality) and the 1.0 tree's / jewels'
# surpassing_chance_%_to_create_an_additional_fissure (fissure11 / 14 / 15, area_attacks37-39 10 each, Clawed Hammer 15,
# Splitting Ground 20, Devastation 30; JewelSurpassingFissure 6-10, JewelRadiusSurpassingFissure 3-4); the totem
# variant totem_surpassing_chance_% has no carrier. Read by models.fissure_extra_chance (TREAD4 / RECHECK2: the plain
# chance capped at 100%, the Surpassing one uncapped: each 100% one more Fissure). The count a use: 1 (its text: "a
# damaging fissure") + the supports' + that chance. Each Fissure hits (the "Fissures" set); in melee the extras pass
# through the boss like every line Fissure skill's (MECHB48's fan reading, R37-16, MEDIUM-LOW); each ends in a Buried
# Blade, the aimed one's eruption at the boss (preview.skills), the extras' beyond it (LOW, as Earthshatter's end
# spikes: not counted; a row counts them). Not read here: the extra Blades for the Blade readers (buried.py, FOR mech-r1).
# (AUDIT106 A67-453) EarthrendPlayer also carries branched_blade_pillar_fissures_do_not_create_blades: it has no text in any
# 1.0 .csd (checked: scratch/gemr33/statdesc.py over game-27491293's statdescriptions), and its id names BRANCHED
# Fissures, a separate mechanic and stat ("Supported Skills' Fissures branch {0} times", number_of_branching_fissures;
# the branch-chance lines) from these extras ("Supported Skills create {0} additional fissures",
# base_number_of_additional_fissures). So the extras are read as making Blades (MEDIUM: by the ids and texts); the
# headline counts none of their Blades anyway (the row only), and a branch (not read here) makes none.
EARTHREND = "Earthrend"
EARTHREND_ENTRY = "model-gemr33-earthrend-fissures"


def earthrend_fissures(level_stats: dict, support_stats: dict, texts: list[str]) -> tuple[float, str]:
    """(Fissures a use, how) for Earthrend: 1 + its supports' base_number_of_additional_fissures + the chance lines."""
    from builder.search import models

    extra = max(0.0, number(support_stats.get(models.FISSURE_EXTRA_STAT)))
    own = number(level_stats.get(models.FISSURE_CHANCE_STAT))
    chance = models.fissure_extra_chance(texts, own)
    how = ", ".join(x for x in (f"+{extra:g} from its supports" if extra else "",
                                f"+{chance:.2f} from the build's additional-Fissure chance" if chance else "") if x)
    return 1.0 + extra + chance, how or "no extra-Fissure source"


def earthrend_factor(fissures: float, eruption: float = 1.0, all_eruptions: bool = False) -> float:
    """A use's damage with `fissures` Fissures over preview.skills' one Fissure + one eruption (`eruption`: an eruption's
    hit over a Fissure's)."""
    erupts = fissures if all_eruptions else 1.0
    return (fissures + eruption * erupts) / (1.0 + eruption)


def earthrend_for(main, level_stats: dict, support_stats: dict, texts: list[str],
                  forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Earthrend as the main skill: its Fissures a use over the one already scored."""
    from builder.preview import skills as preview_skills
    from builder.search import models

    if main is None or main.name != EARTHREND or EARTHREND_ENTRY in forbidden:
        return [], []
    n, how = earthrend_fissures(level_stats, support_stats, texts)
    if n <= 1.0 + 1e-9:
        return [], []
    ratio = preview_skills.ERUPTION_PCT / preview_skills.EARTHREND_PCT
    factor = earthrend_factor(n, ratio)
    row = earthrend_factor(n, ratio, all_eruptions=True)
    mod = models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (factor - 1), main.name), factor)
    return [mod], [{
        "label": "Earthrend's extra Fissures*", "value": f"x{factor:.3f}", "confidence": "LOW",
        "basis": (f"{n:.2f} Fissures a use ({how}; 1.0: Earthrend creates Fissures, so the Fissure supports and the "
                  f"'additional Fissure' lines reach it), each a hit at PoB's Fissure damage; in melee the extras pass "
                  f"through the boss (MECHB48's fan reading, MEDIUM-LOW), their Buried Blades erupting beyond it (not "
                  f"counted, LOW). Row: every eruption at the boss too, x{row:.3f}. Row: the extras miss, x1. Their "
                  f"extra Blades aren't counted for the Blade skills (an UNDERCOUNT)"),
        "play": "Stand at the boss so Earthrend's extra Fissures run through it"}]


# (GEMR33, the manager 18 Dec 09:22 item 2; an UNDERCOUNT) Batwing Brume as a SIDE skill: batwing_for reads it only as the
# main skill, so beside another main its Full DPS entry stayed PoB's one hit a use. A side group (not the main group)
# that the score counts (in Full DPS while the score reads it, placed_skills' rule, MECHB116) gets the same storm
# factor on its entry (Objective.entry_scales): its uses conditions.skill_use_rate (its cooldown, else the press the
# search chose, else 0: never a flat rate), its storm life and radius from useRates / setRates, the Stealth share from the
# build's own entries, the boss's stay models.storm_stay. Batwing Brume gives the main skill's DAMAGE nothing: its one
# grant is "more Evasion to Allies" in the storm (evasion_+%_final_granted_while_within_batwing_brume_bat_swarm, a
# defence; checked: BatwingBrumePlayer's one stat set, 1.0 overlay other.lua, game 27491293), so its own damage is what
# it adds to the score (the no-pure-utility rule: outside Full DPS a side Batwing Brume adds no damage here).
# (U509, AUD1 31 Dec; an OVERCOUNT of x16 on a recorded build that holds the skill twice) The entry's scale goes by the skill's NAME, as
# does batwing_for's DPS MORE, so with Batwing Brume as the main skill AND in another group both entries got both (x10.97 and x21.07).
# Two side copies multiplied their factors together the same way. Now the copies share what the game gives the skill once: the limit of
# 2 storms (KeywordPopups Limit: "When multiple Skills share the same type of Limit, the value of the Skill you're using applies") and,
# under the lower reading above, the one storm that hits the boss at a time. The main's storms come first, each further copy adds what
# they leave open (0 where they always cover him), and the name's scale is the copies' own, each weighed by its DPS at its real uses.
# POE2_BATWING_COPIES=0: before.
BATWING_COPIES = os.environ.get("POE2_BATWING_COPIES", "1") != "0"


def batwing_added(ahead: float, own: float, on_boss: float = BATWING_ON_BOSS, limit: float = BATWING_LIMIT) -> float:
    """(U509) The storms that `own` more of a copy put on the boss beside the `ahead` of the copies before it."""
    return max(min(ahead + own, limit, on_boss) - min(ahead, limit, on_boss), 0.0)


def batwing_scale(copies: list[tuple[float, float]]) -> float:
    """(U509) The one scale of entries that share the name: `copies` = [(a copy's DPS as Path of Building and the press scale count it,
    its own factor on that)]; weighed alike where no DPS is read."""
    whole = sum(w for w, _ in copies)
    return sum(w * x for w, x in copies) / whole if whole > 0 else sum(x for _, x in copies) / len(copies)


def batwing_side(build, main, stats: dict, forbidden=frozenset()) -> list[dict]:
    """Notes for Batwing Brume side groups; scales their Full DPS entries in place (see above)."""
    from builder.search import bosses, models
    from builder.search import conditions as conditions_mod
    if not rules10.on() or BATWING_ENTRY in forbidden or not bool(getattr(build.objective, "full", False)):
        return []
    main_group = build.main_group()
    main_index = main_group["index"] if main_group else None
    boss = {"_boss": getattr(getattr(build.ctx, "request", None), "boss", None) or bosses.DEFAULT,
            bosses.HELD_INPUT: getattr(build, "boss_held", None)}
    choices = models.press_choices(build)
    notes: list[dict] = []
    held = getattr(build, "batwing_main", None) if BATWING_COPIES and main is not None and main.name == BATWING else None
    first, ahead = held or (1.0, 0.0)  # (the DPS MORE that the main's model puts on the name, its storms up)
    copies = [(number(build.call("stats", fields=["TotalDPS"]).get("TotalDPS"))
               * number((getattr(build.objective, "press_scales", None) or {}).get("_main_share", 1.0)), 1.0)] if held else []
    for group in build.groups():
        if not group.get("enabled") or not group.get("fullDPS") or group["index"] == main_index:
            continue
        n = next((i for i, s in enumerate(group.get("skills") or [], 1)
                  if s.get("name") == BATWING and not s.get("disabled")), 0)
        if not n:
            continue
        row = next(iter(build.call("useRates", indices=[group["index"]], actives=[n])["rates"]), None) or {}
        uses, how, _ = conditions_mod.skill_use_rate({**row, "repeats": 1}, choices)
        if uses <= 0:
            continue
        sets = build.call("setRates", index=group["index"], active=n).get("sets") or []
        radius = max((number(x.get("AreaOfEffectRadius")) for x in sets), default=0.0) / 10.0
        life = number(row.get("duration")) or BATWING_DURATION_S
        try:
            entries, _ = stealth_entries_all(build, stats)
        except Exception:
            entries = 0.0
        share = min(1.0, entries / uses) if entries > 0 else 0.0
        _, _, longest = batwing_factor(uses, life, 1.0, share)
        stay, _fixed, stay_how = models.storm_stay(boss, radius, longest)
        factor, storms, _ = batwing_factor(uses, life, stay, share)
        both = batwing_factor(uses, life, stay, share, on_boss=BATWING_LIMIT)[0]  # (A67-452's row)
        beside = ""
        if BATWING_COPIES:
            took = [batwing_added(ahead, storms, most) * stay / BATWING_INTERVAL_S / uses for most in (BATWING_ON_BOSS, BATWING_LIMIT)]
            if ahead > 0:
                beside = (f" {ahead:.2f} storms of your other {BATWING} stand already and share the limit: it adds what they leave open. "
                          f"Counted alone: x{factor:.2f}.")
            factor, both, ahead = took[0], took[1], min(ahead + storms, BATWING_LIMIT)
            speed = number(row.get("speed"))
            copies.append((number(row.get("TotalDPS")) * (min(uses / speed, 1.0) if speed > 0 else 1.0), factor / first))
        elif abs(factor - 1.0) <= 1e-9:
            continue
        else:
            scales = build.objective.entry_scales
            scales[BATWING] = scales.get(BATWING, 1.0) * factor
        notes.append({"label": f"{BATWING}'s storm of bats (beside the main skill)*", "value": f"x{factor:.2f} on its entry",
                      "confidence": "MEDIUM-LOW", "entry": BATWING_ENTRY,
                      "basis": (f"its Full DPS entry is PoB's one hit a use; at {uses:.3f} uses/s ({how}) its storms "
                                f"({life:.1f} s, at most {BATWING_LIMIT:g}, " + (f"{share:.0%} of uses from Stealth: x1.5 life on those"
                                if share > 0 else "no Stealth entry in the build: x1 life") + ") "
                                f"keep {storms:.2f} up, one hitting the boss at a time (two overlapping both hitting it is UNVERIFIED: the "
                                f"lower reading, AUDIT106 A67-452; row: every storm up, x{both:.2f}, RESEARCH128's lean, MEDIUM-LOW), every "
                                f"{BATWING_INTERVAL_S:g} s with the boss in it {stay:.0%} of the time ({stay_how}).{beside} "
                                f"Its own damage only (its grant is more Evasion, a defence)"),
                      "play": f"Recast {BATWING} as its cooldown allows to keep its storms on the boss"})
    if BATWING_COPIES and notes:
        scales = build.objective.entry_scales
        scales[BATWING] = scales.get(BATWING, 1.0) * batwing_scale(copies)
    return notes


# (GEMR36; the manager's row, 19 Dec: "Concussive Runes' shockwave is TRIGGERED by the supported Attack's Heavy Stun, so
# under THE USER's rule ('what it triggers') it counts for the main: check + fix (and the class: other on-Heavy-Stun /
# on-hit triggered damage)"; memory named-main-involvement) involvement.classify credits a triggered skill IN the main's
# group (Concussive Runes' shockwave, Impaling Blade's blade: supports, so the shockwave only fires on the supported
# Attack's own Heavy Stuns) and a meta gem's by its Energy kind, but a skill an ITEM or another gem triggers from YOUR
# events read 0 ("deals its damage on its own") though the main's events set it off. Two kinds are fixed here:
# - an item trigger models.item_trigger_model rates from the MAIN skill's events only (Choir of the Storm's Lightning Bolt
#   from its crits, Brutus' Molten Shower from its hits: "side skills' events not counted"): all of that damage is the
#   main's (1), whenever the model gave it a rate. A same-named skill that isn't the granted copy (the gem Lightning Bolt)
#   leaves the name unchanged (the lower reading: weights are kept by name);
# - a skill triggered when YOU Heavy Stun (HEAVY_STUN_TRIGGERED: Tidebreaker's Anchor Drop, Sand of the Dunes' Sand Disk;
#   GEMR39: the "of Blood" suffix's Impaling Blade, Facebreaker's Smash to Smithereens),
#   outside the main's group: the main skill's share of the boss's Heavy Stuns (1 - models.stun_landed_by_others: the
#   same split MECHC74's Glory reads; MEDIUM-LOW), 0 when the main can't stun.
# Which skills trigger on your Heavy Stun (GEMR39, corrected by RESEARCH130 Q6; checked there: Stats ids holding
# heavy_stun + trigger / on_ / when_, their holders in stat sets, per-level sets, Mods, PassiveSkills and buffs; poe2db 5
# pages; the patch archive): AnchorDropPlayer (Tidebreaker, UniqueGrantsTriggerAnchorDrop1), SandDiskPlayer (Sand of the
# Dunes), TriggeredImpalingBladeOnStunPlayer (the Conquerors "of Blood" sword / dagger suffix,
# ConquerorsGrantsTriggerImpalingBladeOnHeavyStun1: the Bloodforged model's), SmashToSmithereensPlayer (Facebreaker under
# Way of the Stonefist: COV70's models.smash_smithereens_model rates it from the boss's Heavy Stuns), and the support
# Concussive Runes (in the supported group: already the main's when it supports the main); Impact Shockwave's aftershock is the supported hit's own, Cast on Melee Stun's is Energy (a meta gem). NOT
# on Heavy Stun: the Impaling Blade I-III SUPPORTS (support_%_chance_to_trigger_forward_sword_on_attack_hit, Strikes you
# use yourself: impaling_blade above rates them from the main's landing hits, never Heavy Stuns; in the main's group, so
# classify credits them to it). Not done here (named, UNVERIFIED as to their owners): Double Vision's Gemini Surge (the
# main's reloads), PARSE7's Eternal Screams on Pin, Keelhaul's Geyser on Flask use (not the main's event), and items
# whose trigger has no model (PoB's own rate).
# (GEMR40, A67-475; the manager 21 Dec ~01:25, THE USER's 9 Dec rule: "cast on dodge" isn't involvement) Which
# models.ITEM_TRIGGERS events are the internal main's OWN: item_trigger_model rates "crit" from the main's crits
# (crits_per_second of the main's stats) and "weapon_hit" from the main Attack's hits (hits_per_second), so all of that
# rate is the main's. Every other event is NOT credited: "kill" (Earthbound's Spark, 'Trigger Spark Skill on killing a
# Shocked Enemy', roles-1 d68b0251d) is rated from the build's kills of Shocked enemies (conditions.kill_events, any
# skill's), not the main's hits; blocks, taking damage, charm use and any event added later stay out until someone
# reads whose they are (the lower reading: classify's 0 stands, as before GEMR36). A side skill's events don't reach
# these weights here: the model rates "crit" / "weapon_hit" from the main's stats only (checked: models.item_trigger_model
# on 4a31d3a18, its crits_per_second / hits_per_second calls take the caller's main-skill stats, and its notes say "side
# skills' events not counted"; a code fact, no game claim), and credit_triggers raises the dict of the skill named as
# the owner (the internal main), never the first required skill's by default.
ITEM_TRIGGER_MAIN_EVENTS = {"crit": "crits", "weapon_hit": "hits"}
HEAVY_STUN_TRIGGERED = {"AnchorDropPlayer": "Anchor Drop", "SandDiskPlayer": "Sand of the Dunes",
                        BF_IMPALING_ID: "Impaling Blade", "SmashToSmithereensPlayer": "Smash to Smithereens"}


def trigger_owners(found: list, main, stats: dict, item_notes: list[dict]) -> dict[str, tuple[float, str]]:
    """{skill name: (the named main's weight, why)} for the triggered skills above (GEMR36); {} with no main."""
    from builder.search import models

    if main is None:
        return {}
    out: dict[str, tuple[float, str]] = {}
    rated = {str(n.get("label", "")).split(" triggered by your item")[0] for n in item_notes or []
             if " triggered by your item" in str(n.get("label", "")) and number(n.get("value")) > 0}
    flagged = getattr(models, "ITEM_TRIGGER_FLAGGED", frozenset())
    for _, name, event, _, _ in models.ITEM_TRIGGERS:
        sid = models.ITEM_TRIGGER_IDS.get(name)
        what = ITEM_TRIGGER_MAIN_EVENTS.get(event)
        if what is None or name not in rated:
            continue  # (GEMR40, A67-475: its impetus isn't the main's own hits / crits: not the main's)
        if any(s.name == name and (not models.granted_copy(s, name, sid)
                                   or (name in flagged and not getattr(s, "item_triggered", False))) for s in found):
            continue  # (a same-named gem beside it, e.g. a Spark gem shares SparkPlayer: the name's weight left alone)
        out[name] = (1.0, f"triggered by your item from the main skill's {what} (its model counts only the main's)")
    stun_skills = [s for s in found if getattr(s, "skill_id", None) in HEAVY_STUN_TRIGGERED
                   and s.group is not None and s.group != main.group]
    if stun_skills:
        try:
            own = models.at_main_share(stats)
            share = 0.0 if own.get("Flag:CannotStun") else 1.0 - models.stun_landed_by_others(stats)
        except Exception:  # noqa: BLE001 (a stand-in's stats without the stun inputs: left as classify read it)
            return out
        share = min(max(share, 0.0), 1.0)
        for s in stun_skills:
            if any(o.name == s.name and getattr(o, "skill_id", None) not in HEAVY_STUN_TRIGGERED for o in found):
                continue  # (a same-named skill set off by something else: the name's weight left as it is)
            out[s.name] = (share, f"triggered when you Heavy Stun: the main skill's share of the boss's Heavy Stuns "
                                  f"({share:.0%}; MEDIUM-LOW)")
    return out


def credit_triggers(involvement: dict | None, owners: dict[str, tuple[float, str]], owner: str | None = None) -> None:
    """(GEMR36) Raise the owning skill's weights to these triggered skills' (never lower). (GEMR39, MAINRULE2's answer
    19 Dec ~21:00: THE USER retired the main-skill category; ONE required-skills list) mainrule-1 keeps one weights dict
    per REQUIRED skill, involvement["per"][<required skill>]["weights"] ({entry: (weight, why)}; involvement["weights"]
    is the first one's). trigger_owners reads the internal main's events (its hits / crits, its share of the Heavy
    Stuns), so `owner` = the internal main's name: its own dict is raised when it is a required skill, nothing when it
    isn't (that damage then counts as the search's own skill). With no "per" (gem-10 before mainrule-1's rebase): the
    single involvement["weights"], as before."""
    if not involvement or not owners:
        return
    per = involvement.get("per")
    if isinstance(per, dict) and per:
        from builder.search import involvement as inv_mod
        key = next((k for k in per if owner is not None and (k == owner or inv_mod.is_main(k, owner))), None)
        if key is None or not isinstance(per[key], dict):
            return  # (the event's skill isn't required: no required skill's share is raised)
        weights = per[key].setdefault("weights", {})
    else:
        weights = involvement.setdefault("weights", {})
    for name, (w, why) in owners.items():
        if name not in weights or w > weights[name][0]:
            weights[name] = (w, why)
