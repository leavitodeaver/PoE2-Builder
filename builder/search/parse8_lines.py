"""PARSE8: 1.0 item lines with a model of their own (the manager 16 Dec 11:31, from ITEMS21's offered list)."""
from __future__ import annotations

import re

from builder.search.objective import number

# --- Oro's Sacrifice (1.0 unique two-hand sword): Sacrificial Flame --------------------------------------------------
# KeywordPopups SacrificialFlame (1.0, research108 new_keywords_1_0.txt): "Maximum 3 Sacrificial Flame. Sacrificial Flame
# expires if you do not gain any for 12 seconds." (game 27404403 BuffDefinitions sacrificial_flame: BuffLimit 3, no
# duration stat). Gains: Infernal Step's gain_1_sacrificial_flame_on_skill_use (the skill the sword grants; 1.0 PoB
# overlay Skills/other.lua InfernalStepPlayer), one a use (checked: Stats ids holding sacrificial_flame and their users in
# Mods / skills: that stat is the only gain; the two Oro's lines below and Infernal Step's own per-stack stats read it).
# PoB 1.0 reads none of it (no ModParser / ModCache rule names a Sacrificial Flame; PREVIEW3's flames.py counted 0).
# The build's own Flames: Infernal Step's uses a second u (the main skill: its Speed at its share of the fight; beside
# it: its group's rate, conditions.skill_use_rate, the search's chosen press rate where nothing sets it; none: 0, no flat
# rate). Uses g = 1 / u apart: g < 12 s holds them, 1, 2, then 3 Flames from the third use on; g >= 12 s, each Flame
# lives 12 s of each gap: 12 / g on average, never 3. Over the build's fight of T s (its pool / DPS; the Flames start at 0:
# 12 s outlasts no arrival gap, bosses.ARRIVAL), average 3 - 3g / T and at the maximum 1 - 2g / T of it. MEDIUM (uses
# taken as evenly spaced).
# Readers: "Gain 12% of Damage as Extra Fire Damage per Sacrificial Flame" (non_skill_base_all_damage_%_to_gain_as_fire_
# per_sacrificial_flame): DamageGainAsFire BASE 12 x the average (linear in the Flames, so the average is exact), every
# skill; "Gain 1 Frenzy Charge every 1 second while at maximum Sacrificial Flame": the charge model's rate x the share at
# the maximum (an OVERCOUNT before: the charge model's timed-line rule read 1 a second whatever the Flames).
SAC_FLAME_MAX, SAC_FLAME_EXPIRE = 3, 12.0
FLAME_SOURCE = "Infernal Step"
FLAME_KEY = "_sacrificial_flame"
FLAME_FIRE = re.compile(r"^Gain (\d+(?:\.\d+)?)% of Damage as Extra Fire Damage per Sacrificial Flame$", re.I)
FLAME_FRENZY = re.compile(r"^Gain (\d+) Frenzy Charges? every (\d+(?:\.\d+)?) seconds? while at maximum Sacrificial Flame$",
                          re.I)
FLAME_TAG = "SacrificialFlame10"


def has_flame_lines(lines) -> bool:
    return any(p.match((t or "").strip()) for t in lines for p in (FLAME_FIRE, FLAME_FRENZY))


def flames_held(uses: float, fight: float = 0.0) -> tuple[float, float, str]:
    """(average Sacrificial Flames, share of the fight at the maximum, how) from Infernal Step's uses a second and the
    fight's seconds (0: not read, the ramp not taken off) (the note above)."""
    if uses <= 0:
        return 0.0, 0.0, f"{FLAME_SOURCE} isn't used (no cooldown or press rate sets it): 0 Flames"
    gap = 1.0 / uses
    if gap >= SAC_FLAME_EXPIRE:
        avg = SAC_FLAME_EXPIRE / gap
        return avg, 0.0, (f"{FLAME_SOURCE} every {gap:.1f} s, no sooner than its Flame's {SAC_FLAME_EXPIRE:g} s expiry: "
                          f"one Flame {avg:.0%} of the time, never the maximum {SAC_FLAME_MAX}")
    if fight <= 0:
        return float(SAC_FLAME_MAX), 1.0, (f"{FLAME_SOURCE} every {gap:.2f} s, inside the {SAC_FLAME_EXPIRE:g} s expiry: "
                                           f"{SAC_FLAME_MAX} Flames (the fight's length not read: the first uses' ramp not "
                                           "taken off)")
    ramp = (SAC_FLAME_MAX - 1) * gap
    if fight <= ramp:
        avg = (fight / gap + 1) / 2 if fight > 0 else 1.0
        return min(avg, float(SAC_FLAME_MAX)), 0.0, f"a {fight:.1f} s fight ends before the third Flame: {avg:.2f}"
    avg = SAC_FLAME_MAX - SAC_FLAME_MAX * gap / fight
    at_max = 1.0 - ramp / fight
    return avg, at_max, (f"{FLAME_SOURCE} every {gap:.2f} s, inside the {SAC_FLAME_EXPIRE:g} s expiry: 1, 2, then "
                         f"{SAC_FLAME_MAX} Flames over a {fight:.0f} s fight: {avg:.2f} on average, at the maximum "
                         f"{at_max:.0%} of it")


def flame_state(raw) -> tuple[float, float, str]:
    """(average, share at the maximum, how) published on stats[FLAME_KEY] / build.sacrificial_flame; zeros without it."""
    if not isinstance(raw, (tuple, list)) or len(raw) < 3:
        return 0.0, 0.0, ""
    return max(0.0, number(raw[0])), min(1.0, max(0.0, number(raw[1]))), str(raw[2])


def flame_frenzy_rate(text: str, stats: dict) -> tuple[float, str] | None:
    """(Frenzy Charges a second, how) for Oro's "every N seconds while at maximum Sacrificial Flame", or None for
    another line."""
    m = FLAME_FRENZY.match((text or "").strip())
    if not m:
        return None
    _avg, at_max, how = flame_state(stats.get(FLAME_KEY))
    each = float(m.group(1)) / float(m.group(2))
    rate = each * at_max
    return rate, (f"one every {float(m.group(2)):g} s while at the maximum {SAC_FLAME_MAX} Sacrificial Flames, "
                  f"{at_max:.0%} of the fight ({how or 'no Infernal Step use read: 0'}): {rate:.2f} a second")


def flame_mods(lines, raw) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for "Gain N% of Damage as Extra Fire Damage per Sacrificial Flame" at the build's Flames."""
    from builder.search import models

    pct = sum(float(m.group(1)) for t in lines if (m := FLAME_FIRE.match((t or "").strip())))
    if pct <= 0:
        return [], []
    avg, at_max, how = flame_state(raw)
    value = pct * avg
    note = {"label": "Oro's Sacrifice: Sacrificial Flames*", "value": f"{avg:.2f} Flames, +{value:.1f}% Damage as Fire",
            "basis": (f"{pct:g}% of Damage as Extra Fire per Flame x {avg:.2f} ({how or 'not read yet: 0'}; KeywordPopups: "
                      f"at most {SAC_FLAME_MAX}, expiring {SAC_FLAME_EXPIRE:g} s after the last gain; PoB reads none of it)"),
            "confidence": "MEDIUM",
            "play": (f"Use {FLAME_SOURCE} at least every {SAC_FLAME_EXPIRE:g} s to hold {SAC_FLAME_MAX} Flames: without "
                     f"it +0%; with it +{pct * SAC_FLAME_MAX:g}% Damage as Fire (each use costs 400 Fire Damage per Flame)")}
    if value <= 0:
        return [], [note]
    return [models.raw_mod("DamageGainAsFire", "BASE", value, tag=FLAME_TAG)], [note]


# --- Grasp of Undeath (1.0 unique wand) ---------------------------------------------------------------------------------
# "Spells you cast remove 100% of your maximum Life from a nearby Minion to deal (40-60)% more Damage" and "Trigger Raise
# Husk if a Minion is killed this way" (PoB 1.0 reads neither: no ModCache / ModParser rule holds "from a nearby
# Minion"; checked: vendor PathOfBuilding-PoE2 ModCache.lua and ModParser.lua). Raise Husk (RaiseHuskPlayer, 1.0 overlay
# act_int.lua): no corpse named, limit 10, 20 s, skill_has_trigger_from_unique_item. So the supply feeds itself: a cast
# drains a minion; one it kills raises a Husk beside you for the next cast; one it doesn't kill is still there. A build
# with ANY minion skill (models.Skill.summon) starts the chain, and every cast then finds a minion (MEDIUM: the Husk
# taken as raised in time for the next cast; whether the bonus needs the minion to survive the removal, as Minion Pact's
# "enough life to drain the full amount" does, is UNVERIFIED: the line names no such rule, read as every drain). No
# minion skill: 0, said (no flat supply). Only Spells the player casts: a Spell main skill that isn't triggered.
GRASP = re.compile(r"^Spells you cast remove (\d+(?:\.\d+)?)% of your maximum Life from a nearby Minion to deal "
                   r"(\d+(?:\.\d+)?)% more Damage$", re.I)
GRASP_HUSK = "Raise Husk"  # (the wand's own grant: Triggered by a kill this way, so it can't start the chain)


def grasp_mods(lines, skills, main, main_types) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Grasp of Undeath's drain line (the note above)."""
    from builder.search import models

    found = [m for t in lines if (m := GRASP.match((t or "").strip()))]
    if not found or main is None:
        return [], []
    more = sum(float(m.group(2)) for m in found)
    label = "Grasp of Undeath: a minion drained for more Spell Damage*"
    types = set(main_types or ())
    if "Spell" not in types or "Triggered" in types:
        return [], [{"label": label, "value": 0, "confidence": "HIGH",
                     "basis": f"{main.name} isn't a Spell you cast: the {more:g}% more doesn't apply"}]
    minions = [s.name for s in skills if getattr(s, "summon", None) and s.name != GRASP_HUSK]  # (the Husk needs a kill)
    if not minions:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": ("no minion skill in the build: no minion to drain, and Raise Husk only comes from a kill "
                               "this way: 0"),
                     "play": f"Summon any minion to start the chain: without one +0; with one {more:g}% more Damage"}]
    mod = models.raw_mod("Damage", "MORE", more, main.name, tag="GraspOfUndeath10")
    return models.main_group_only([mod], main), [{
        "label": label, "value": f"{more:g}% more",
        "basis": (f"each cast of {main.name} drains a nearby minion ({', '.join(sorted(set(minions))[:3])} to start; each "
                  f"one it kills Triggers Raise Husk, limit 10, 20 s, so the next cast finds a Husk): every cast, "
                  f"{more:g}% more (the bonus taken on every drain, not only where the minion survives it: UNVERIFIED)"),
        "confidence": "MEDIUM",
        "play": f"Keep a minion out to start the Husk chain: without one +0; with one {more:g}% more Damage"}]


# --- The Sands of Time (1.0 unique sceptre) -----------------------------------------------------------------------------
# "Trigger Suspend in Time on casting a Spell". Suspend in Time (SuspendInTimePlayer, 1.0 overlay; Triggered, Instant):
# "Creates a Sand Mimic of yourself, suspended in time at the point of casting the Triggering Spell. If you reach the
# Limit of Sand Mimics, they will all finish casting their Spells and disappear": sands_of_time_maximum_active_mimics 4,
# base_skill_effect_duration 5000, skill_used_by_sand_mimic_spell_damage_+%_final -50. PoB reads none of it (no
# SkillStatMap / Modules rule holds sand_mimic or sands_of_time). So each cast's Spell is cast again by its Mimic at 50%
# less damage, when the 4th Mimic stands: every Mimic casts if 3 more casts follow within its 5 s, at the build's own
# cast rate r (the main Spell's Speed at its share of the fight): 3 / r <= 5 s. Then Damage x1.5 on the main Spell (one
# half-damage recast a cast; read as a MORE on its hits: per-hit buildups take one bigger hit for one extra half hit,
# equal for linear buildup). Slower: the text names only the Limit, so a Mimic that expires first casts nothing (the
# headline, 0; row: if an expiring Mimic finishes its Spell too, x1.5). The recast taken as landing on a lone boss that
# stays put (cast "at the point of casting", MEDIUM). Only Spells the player casts (not triggered).
SANDS = re.compile(r"^Trigger Suspend in Time on casting a Spell$", re.I)
SANDS_LIMIT, SANDS_SECONDS, SANDS_LESS = 4, 5.0, 50.0


def sands_mods(lines, main, main_types, casts: float) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for The Sands of Time's Suspend in Time (the note above); `casts` the main Spell's casts a second."""
    from builder.search import models

    if main is None or not any(SANDS.match((t or "").strip()) for t in lines):
        return [], []
    label = "The Sands of Time: Sand Mimics recast your Spell*"
    types = set(main_types or ())
    if "Spell" not in types or "Triggered" in types:
        return [], [{"label": label, "value": 0, "confidence": "HIGH",
                     "basis": f"{main.name} isn't a Spell you cast: no Mimic"}]
    need = (SANDS_LIMIT - 1) / casts if casts > 0 else float("inf")
    more = 100 - SANDS_LESS
    if need > SANDS_SECONDS:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM-LOW",
                     "basis": (f"{casts:.2f} casts a second: the {SANDS_LIMIT}th Mimic comes {need:.1f} s after the "
                               f"first, past its {SANDS_SECONDS:g} s, so they expire without casting (the text names only "
                               f"the Limit); row: if an expiring Mimic still casts, x{1 + more / 100:.1f}"),
                     "play": (f"Cast at least {(SANDS_LIMIT - 1) / SANDS_SECONDS:.1f} times a second so the Mimics "
                              f"reach their Limit: without it +0; with it x{1 + more / 100:.1f}")}]
    mod = models.raw_mod("Damage", "MORE", more, main.name, tag="SandsOfTime10")
    return models.main_group_only([mod], main), [{
        "label": label, "value": f"x{1 + more / 100:.2f}",
        "basis": (f"{casts:.2f} casts a second: every {SANDS_LIMIT}th cast falls {need:.1f} s after the first Mimic, inside "
                  f"its {SANDS_SECONDS:g} s, so each Mimic recasts {main.name} at {SANDS_LESS:g}% less damage: one "
                  f"half-damage recast a cast (PoB reads none of it; the recast taken as landing on the boss: MEDIUM)"),
        "confidence": "MEDIUM",
        "play": f"Keep casting {main.name}: the Mimics recast it at half damage"}]


# --- Oro's Sacrifice: "Hits with this Weapon always Ignite targets that are on Full Life" (PARSE9, 16 Dec) --------------
# Mod UniqueLocalIgniteOnFullLife1, stat local_always_ignite_on_full_life: LOCAL, this weapon's Hits (game-27404403
# stat_descriptions). PoB 1.0 reads nothing (checked: no ModParser / ModCache rule; PARSE8's no-model screen POE2T29772
# moved nothing). Its window is MECH97's Full-Life window (conditions.enemy_full_life_up: the boss's shield stripped at
# the build's own DPS, ended by its first Bleed / Poison, x Full-Life entries / bars, R116 C2), the line itself being a
# Full-Life reader (ENEMY_FULL_LIFE_TEXT). "On Full Life" is checked as the Hit lands, so the hit that takes a shieldless
# boss off Full Life still Ignites (as Opening Blows read "before the Hit's damage": MEDIUM). So the boss carries the
# always-Ignite through the window w and for one Ignite's duration D (PoB's IgniteDuration, the build's duration lines
# in) after each of its e entries, over the build's own fight T (its pool / Full DPS): a = min(1 - w, e x D / T).
# PoB scores Ignite as its per-Ignite DPS x the Ignites up (CalcOffence: min(hit chance x chance x duration x hits a
# second x DPS multiplier, the Ignite limit)), so with the chance at 100% the Ignites up are the build's own / its chance
# (capped at the limit), and after the window at least the one always-Ignite. Added DPS = per-Ignite DPS x (w x (up at
# 100% - up) + a x (max(up, 1) - up)), capped at the limit; an added source following the what-if's own IgniteDPS
# (models.added_input; the factor fixed at the resolve). Weapon-local: an Attack main skill only (a Spell main: 0, said).
# No Ignite in PoB's main skill (no Fire in its hit, or a 0 chance): 0, said. MEDIUM-LOW.
FULL_LIFE_IGNITE = re.compile(r"^Hits with this Weapon always Ignite (?:targets|enemies) that are on Full Life$", re.I)
FULL_LIFE_IGNITE_FIELDS = ("IgniteDPS", "IgniteStackPotential", "IgniteStacksMax", "IgniteChancePerHit", "IgniteDuration")


def full_life_ignite_mods(lines, main_types, read: dict, window: float, entries: int, fight: float,
                          how: str = "") -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Oro's "always Ignite targets that are on Full Life" (the note above): `read` PoB's main-skill
    FULL_LIFE_IGNITE_FIELDS, `window` the boss's Full-Life share of the fight, `entries` its Full-Life entries, `fight`
    the fight's seconds."""
    from builder.search import models

    if not any(FULL_LIFE_IGNITE.match((t or "").strip()) for t in lines):
        return [], []
    note = {"label": "Oro's Sacrifice: always Ignite on Full Life*", "confidence": "MEDIUM-LOW",
            "play": "Open each Full-Life window (the fight's start, a heal to full) with the sword's Hits"}
    if "Attack" not in set(main_types or ()):
        return [], [{**note, "value": "0", "basis": "this weapon's own Hits only, and the main skill isn't an Attack: 0"}]
    dps = number(read.get("IgniteDPS"))
    chance = min(number(read.get("IgniteChancePerHit")) / 100.0, 1.0)
    limit = max(number(read.get("IgniteStacksMax")), 1.0)
    stacks = number(read.get("IgniteStackPotential")) * limit
    duration = number(read.get("IgniteDuration"))
    if dps <= 0 or chance <= 0 or stacks <= 0:
        return [], [{**note, "value": "0", "basis": "PoB gives the main skill no Ignite (no Fire in its Hit, or a 0 "
                                                    "chance), so an always-Ignite deals nothing: 0"}]
    up = min(stacks, limit)
    each = dps / up
    on = min(stacks / chance, limit)
    w = min(max(window, 0.0), 1.0)
    after = min(1.0 - w, max(entries, 1) * duration / fight) if fight > 0 and duration > 0 else 0.0
    held = min(limit, max(up, 1.0))
    added = each * (w * (on - up) + after * (held - up))
    basis = (f"Ignites up {up:.2f} at the build's {chance:.0%} chance, {on:.2f} at 100%; the boss on Full Life {w:.1%} of "
             f"the fight ({how or 'not read yet'}), then one {duration:.2f} s Ignite after each of {max(entries, 1)} "
             f"Full-Life entries ({after:.1%} of a {fight:.0f} s fight): +{added:,.1f} Ignite DPS (PoB reads none of it)")
    if added <= 0:
        return [], [{**note, "value": "+0 DPS", "basis": basis}]
    return ([models.added_input("FullLifeIgnite", added, field="IgniteDPS", factor=added / dps)],
            [{**note, "value": f"+{added:,.1f} Ignite DPS", "basis": basis}])


# --- Ashcaller: "Ancestral Boost has (15-25)% increased effect on your skills per summoned Spirit of Ngamahu" (PARSE9) --
# Mod UniqueAncestralBoostEffectPerAncestralSpirit1 (game-27404403; poe2db's stat "ancestral boost effect +% per summoned
# raging ancestral spirit"). PoB 1.0 reads nothing (no ModParser / ModCache rule names a Spirit of Ngamahu; readers2 over
# 13 lane tips: only MECHR5's comment naming it unread). Spirits come from the wand's granted Spirits of Ngamahu
# (SummonSpiritOfNgamahuPlayer, Persistent): one Spirit when you Hit with an Ancestrally Boosted Fire Spell (100%, max 1
# per action), lasting 12 s (base_skill_effect_duration), "Maximum number of Spirits of Ngamahu is equal to your maximum
# Fire Infusions" (its stat_descriptions mode 1; poe2db Spirits_of_Ngamahu the same, no other cap; checked 16 Dec).
# Maximum Fire Infusions: Misc BaseMaximumInfusionCount 3 + the build's "+N to maximum Fire Infusions" (Ashcaller's own
# +1) and "+N to maximum number of Elemental Infusions" lines (the build's texts). The build's own Boosted Hits: the main
# Fire Spell's casts a second x its Ancestrally Boosted share (r10_models10.boost_support_shares: Ngamahu's Fire,
# Ancestral Inferno and, once mech-r1 is merged, Ashcaller's own Infusion line), so Spirits held = min(limit, Boosted
# Hits a second x 12 s) (steady state: the build-up over the first limit / rate seconds not taken off, MEDIUM-LOW; the
# Spirits skill's duration modifiers not read, the lower reading). Its effect scales the Boost's own 30% more Damage and
# 25% increased Area (boost_support_mods) by (1 + per Spirit x Spirits). No Spirits skill enabled, or no Boosted cast:
# 0, said. Not read (named): the Spirits' own Ancestral Flame casts (their damage), an Attack's Ancestral Boost.
NGAMAHU_EFFECT = re.compile(r"^Ancestral Boost has (\d+(?:\.\d+)?)% increased effect on your skills per summoned Spirits? "
                            r"of Ngamahu$", re.I)
FIRE_INFUSION_MAX = re.compile(r"^\+?(\d+) to maximum (?:number of Elemental Infusions|Fire Infusions)$", re.I)
INFUSION_BASE_MAX, NGAMAHU_SPIRIT_SECONDS, NGAMAHU_SPIRITS = 3, 12.0, "Spirits of Ngamahu"


def spirits_held(lines, boosted_hits: float) -> tuple[float, str]:
    """(Spirits of Ngamahu up on average, how) from the build's Ancestrally Boosted Fire Spell Hits a second."""
    limit = INFUSION_BASE_MAX + sum(int(m.group(1)) for t in lines if (m := FIRE_INFUSION_MAX.match((t or "").strip())))
    rate = max(number(boosted_hits), 0.0)
    held = min(float(limit), rate * NGAMAHU_SPIRIT_SECONDS)
    return held, (f"{rate:.2f} Ancestrally Boosted Fire Spell Hits a second x {NGAMAHU_SPIRIT_SECONDS:g} s, at most your "
                  f"{limit} maximum Fire Infusions: {held:.2f} Spirits of Ngamahu")


def ngamahu_spirits(lines, skill_names, boosted_hits: float) -> tuple[float, float, str]:
    """(Ancestral Boost's increased effect in %, Spirits held, how) for Ashcaller's per-Spirit line (the note above)."""
    per = sum(float(m.group(1)) for t in lines if (m := NGAMAHU_EFFECT.match((t or "").strip())))
    if per <= 0:
        return 0.0, 0.0, ""
    if NGAMAHU_SPIRITS not in set(skill_names or ()):
        return 0.0, 0.0, f"{NGAMAHU_SPIRITS} isn't an enabled skill of the build, so no Spirit is summoned: 0"
    held, how = spirits_held(lines, boosted_hits)
    how += (f" x {per:g}% = +{per * held:.0f}% Ancestral "
            "Boost effect" + ("" if number(boosted_hits) > 0 else " (no Boosted cast: 0, no flat rate)"))
    return per * held, held, how


def scale_boost_mods(mods: list[dict], notes: list[dict], effect: float, how: str, tag: str) -> tuple[list, list]:
    """The Boost's own mods (tagged `tag`) x (1 + effect / 100), and a note saying so."""
    if not how:
        return mods, notes
    k = 1.0 + max(effect, 0.0) / 100.0
    scaled = [{**m, "value": round(m["value"] * k, 4)} if m.get("tag") == tag and m.get("type") in ("MORE", "INC") else m
              for m in mods]
    return scaled, notes + [{"label": "Ashcaller: Ancestral Boost effect per Spirit of Ngamahu*", "value": f"x{k:.2f}",
                             "basis": how + " (PoB reads none of it)", "confidence": "MEDIUM-LOW",
                             "play": "Keep casting Boosted Fire Spells at the boss to hold the Spirits: without them x1.00"}]


# --- "Gain N% of Physical Damage as Extra <Element> Damage per <Jewel> Socketed" (PARSE9; Echo of Kalandra, items-17) ----
# Stats local_physical_damage_%_to_gain_as_{fire_per_ruby,cold_per_sapphire,lightning_per_emerald,each_type_per_diamond}_
# jewel (game-27404403 stat_descriptions 19704-19752): LOCAL, the carrying weapon's own Hits. Carriers: Echo of Kalandra's
# IterExsilium*PerXJewel (10%) and the UniqueDamageGainedAs*PerSocketed*1 rows ((10-15)% / (2-5)%; their item UNVERIFIED,
# ITEMS21). PoB 1.0 reads none (no ModParser rule for "per <jewel> Socketed", checked by ITEMS21's grep). The count: the
# jewels of that base in the carrying item's OWN jewel sockets ("<slot> Jewel Socket N", JEWEL1's item_sockets), read
# from PoB's equipped items (bridge.equipped), so an imported or probe build counts too. Mods: PoB's
# PhysicalDamageGainAs<Type> BASE x count, Attack-scoped (the weapon's Hits; Echo is main-hand only, two-handed).
# "each Damage Types" (the Diamond): all five, Physical, Fire, Cold, Lightning and Chaos (PARSE10 for RESEARCH117 A13,
# MEDIUM-HIGH; checked: KW 18 lists the damage types as Physical, Fire, Cold, Lightning, Chaos; the stat says each_TYPE
# where the elemental stats say each_ELEMENT; PoB applies Physical-as-extra-Physical through its gain table, CalcOffence
# 4102-4123 / 158-172, so PhysicalDamageGainAsPhysical is read). Before, Physical was left out: an UNDERCOUNT.
# Not seen by a jewel what-if until the next resolve (the mods are the resolve's): the jewel trial doesn't yet prefer a
# base for these lines (an UNDERCOUNT in choice, named). No jewel of that base socketed: 0, said.
PER_JEWEL = re.compile(r"^Gain (\d+(?:\.\d+)?)% of Physical Damage as (?:Extra (Fire|Cold|Lightning) Damage|each Damage "
                       r"Types?) per (Ruby|Sapphire|Emerald|Diamond) Socketed$", re.I)
JEWEL_SOCKET_SLOT = re.compile(r"^(.+) Jewel Socket \d+$")
EACH_DAMAGE_TYPE = ("Physical", "Fire", "Cold", "Lightning", "Chaos")
PER_JEWEL_TAG = "PerJewelSocketed10"


def _plain(line: str) -> str:
    return re.sub(r"^(?:\{[^}]*\})*", "", line or "").strip()


def socketed_bases(slots: dict) -> dict[str, list[str]]:
    """{carrying slot: [jewel base per filled socket]} from PoB's equipped items (bridge.equipped's slots)."""
    found: dict[str, list[str]] = {}
    for slot, raw in (slots or {}).items():
        m = JEWEL_SOCKET_SLOT.match(slot)
        if not m:
            continue
        head = [_plain(x) for x in str(raw).split("\n")[:4]]
        base = next((b for b in ("Ruby", "Sapphire", "Emerald", "Diamond") if b in head), None)
        if base:
            found.setdefault(m.group(1), []).append(base)
    return found


def per_jewel_mods(slots: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the per-<jewel>-Socketed lines on any equipped item (the note above)."""
    from builder.search import models

    jewels = socketed_bases(slots)
    mods, notes = [], []
    for slot, raw in (slots or {}).items():
        if JEWEL_SOCKET_SLOT.match(slot):
            continue
        for line in str(raw).split("\n"):
            m = PER_JEWEL.match(_plain(line))
            if not m:
                continue
            pct, element, jewel = float(m.group(1)), m.group(2), m.group(3).capitalize()
            count = sum(1 for b in jewels.get(slot, []) if b == jewel)
            types = (element.capitalize(),) if element else EACH_DAMAGE_TYPE
            value = pct * count
            notes.append({"label": f"{slot}: Physical gained as extra per {jewel} Socketed*", "confidence": "MEDIUM",
                          "value": f"+{value:g}% as {', '.join(types)}" if value else "0",
                          "basis": (f"{pct:g}% x {count} {jewel} jewel(s) in this item's own sockets"
                                    + ("" if count else f" (no {jewel} socketed: 0)")
                                    + ("; 'each Damage Types' read as all five: Physical, Fire, Cold, Lightning, "
                                       "Chaos (RESEARCH117 A13, MEDIUM-HIGH)" if not element else "")
                                    + "; PoB reads none of it"),
                          "play": f"Socket {jewel} jewels in this item: without them +0%; with each +{pct:g}%"})
            if value > 0:
                mods += [models.raw_mod(f"PhysicalDamageGainAs{t}", "BASE", value, tag=PER_JEWEL_TAG,
                                        mod_flags=["Attack"]) for t in types]
    return mods, notes


# --- Ancestral Arbalest: "Place up to your Totem Limit when placing a Ballista Totem" (PARSE9) -------------------------
# Mod UniquePlaceAllTotems1 (game-27404403; ITEMS6's Ancestral Arbalest, offered). PoB 1.0 reads nothing (no ModParser /
# ModCache rule; PoB already scores every Ballista up at its limit, CalcOffence activeTotems), so the line moves only the
# player's time: Assumptions.main_totem_placing charges each totem placed x its placement time (TIME5). With the line one
# placement of a Ballista skill (SkillType TotemsAreBallistae: Artillery / Siege Ballista in the 1.0 overlay) puts down
# up to the limit, so the totems placed a second are placed in actions of `limit`: the time / limit (they expire together,
# being placed together; MEDIUM: the boss killing one re-placed alone would cost a whole action, not counted).
PLACE_ALL_BALLISTAE = re.compile(r"^Place up to your Totem Limit when placing a Ballista Totem$", re.I)
BALLISTA_TYPE = "TotemsAreBallistae"


def ballista_actions(lines, types, placed: float, limit: float) -> tuple[float, str]:
    """(placement actions a second, how) for `placed` totems a second of a skill with these `types` and Totem `limit`."""
    if not any(PLACE_ALL_BALLISTAE.match((t or "").strip()) for t in lines) or BALLISTA_TYPE not in set(types or ()):
        return placed, ""
    n = max(number(limit), 1.0)
    return placed / n, (f"Ancestral Arbalest places all {n:g} Ballistae at once: {placed:.3f} totems a second in "
                        f"{placed / n:.3f} placements")


# --- "Fangs of Agnar inflicts Bleeding" (PARSE9, manager 12:41's fresh list, scratch/parse9/unread_10.tsv) ---------------
# AgnarVerisiumImplicitColdBleed1, an implicit of one of the 1.0 Runemastered Vampiric Longsword bases (Agnar's;
# Data/Bases/sword.lua 608, with "Cold Damage also Contributes to Bleeding Magnitude", which PoB reads). PoB parses
# nothing of "<skill> inflicts Bleeding" (the 27404403 overlay sweep: unread). Read as that skill's Hits always
# inflicting Bleeding: BleedChance 100 BASE on the named skill (raw_mod's SkillName), so the weapon's other skills get
# none. MEDIUM: "inflicts" read as every Hit (the game's stat is fangs_of_agnar_attacks_inflict_bleeding_on_hit, no
# chance in it).
SKILL_BLEEDS = re.compile(r"^(.+?) inflicts Bleeding$")
SKILL_BLEEDS_TAG = "SkillInflictsBleed10"


def skill_bleeds_mods(lines: list[str], skill_names: set[str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for SKILL_BLEEDS lines whose skill the build uses (the note above)."""
    from builder.search import models

    mods, notes = [], []
    for name in dict.fromkeys(m.group(1) for t in lines if (m := SKILL_BLEEDS.match(_plain(t)))):
        used = name in skill_names
        notes.append({"label": f"{name}: inflicts Bleeding*", "confidence": "MEDIUM",
                      "value": "100% Bleed chance" if used else "0",
                      "basis": (f"the item's '{name} inflicts Bleeding': every Hit of {name} Bleeds (BleedChance 100 on "
                                f"{name} only); PoB parses nothing of the line" if used else
                                f"the build doesn't use {name}: 0"),
                      "play": f"Use {name}: without the line it Bleeds only from your other sources; with it every Hit"})
        if used:
            mods.append(models.raw_mod("BleedChance", "BASE", 100, skill=name, tag=SKILL_BLEEDS_TAG))
    return mods, notes
