"""Blade Vortex (NEWS1; 1.0.0 line 86 "New Skill: Blade Vortex."; poe2db 1.0, read 8 Dec 2026, provisional).

Card (level 13): Attack, AoE, Sustained, Physical, Duration, Channelling; 15.3 Mana a second; Attack Speed 160% of base;
Attack Damage 25%; Dagger. Channel to Extract Impales on enemies within 6 m, making orbiting blades (up to 50, 5 Hits
each); "Blades deal 100% more damage for each additional Impale Extracted"; 40% more Attack Speed while Dual Wielding.
(poe2db's second block, levels 1-2 with a 6 s cooldown and "Deals (2-50) to (3-75) Physical", is the 0.5 data's PoE1
leftover: never read, RESEARCH101 R101-20.)

Reading (best judgment, THE USER's 8 Dec rule; RE-CHECK at 1.0, scratch/manager/r10/recheck/NEWS1.md):
- the channel itself hits nothing; its 25% is each blade Hit's damage (PoB scores one such Hit a use);
- each use Extracts every Impale on the boss and makes one blade of 5 Hits, x n for n Impales Extracted (100% more per
  additional one); no Impale on the boss: no blade, nothing;
- so a use is worth, on average, 5 x I / u blade Hits of 25%, I the Impales a second the build's OTHER skills put on
  the boss (each group's useRates row at its use rate: models.impale_parts, as assumptions.impale reads them) and u
  Blade Vortex's uses a second: if I >= u each use Extracts I / u; if I < u, I / u of uses Extract one. Its own hits
  don't Impale (1.0.0 line 565: a hit that can Impale can't Extract; MECHBB1).
- the Extraction's stored damage itself is the general Impale model's (assumptions.impale: every Attack group's hits
  Extract), not counted here.
Rows: no Impale source 0; the blades lasting past the fight's pace (50 cap) not counted.

RECHECK2 P3 (11 Dec 2026; the installed 1.0 files, build 27312575, snapshot-27312575), what changed:
- GrantedEffectStatSets BladeVortexPlayer: blade_vortex_number_of_extractions_per_use_time 1 ("Hits one Impaled target per
  Attack time to create a blade; Removes an Impale from a Corpse instead if no target was Hit"); KeywordPopups Impale:
  "Each Extracting Hit Extracts a single Impale". So a use Extracts ONE Impale (one blade), not every Impale on the boss:
  blades a second = min(uses, Impales a second). The old reading (x I / u when I > u) was an OVERCOUNT. More than one
  Impale an Extraction (extract_up_to_X_additional_impale_stacks_on_hit: Maligaro's Perfection, Excision, a dagger
  implicit) and the "100% more for each additional Impale Extracted" with it: not counted (an UNDERCOUNT, a row).
- BladeVortexStormPlayer blade_vortex_maximum_number_of_hits_per_blade by gem level: 5 at L1-6, 6 at L7-12, 7 at L13-18,
  8 at L19-24 (5 + (level - 1) // 6, to 11 at L37-40); was a flat 5 (an UNDERCOUNT past level 6).
- The channel hit itself (its set's damage L1 8%, L10 15%, L20 21%) on the Impaled target each use: not counted (an
  UNDERCOUNT; the blade's own damage per Hit isn't read from the files here: the card's 25% kept, LOW).
RECHECK2B (AUDIT80 A80-17, 11 Dec): a blade Hit's damage is the skill's per-level Attack Damage (BladeVortexPlayer
BaseMultiplier: 8% at L1, 16% at L13, 21% at L20; the Blades set has none of its own, UseSetAttackMulti False, and PoB's
1.0 export gives the skill one per-level multiplier; poe2db 11 Dec agrees, 15-21% at L11-20). gems.json's
damage_by_level carries it; the card's 25% was an OVERCOUNT x1.56 at L13 (x1.19 at L20).
RECHECK2B (the manager's ruling, 11 Dec: the game files win, both readings written): attack speed 200% of base (the files'
AttackSpeedMultiplier 100 is a delta, PoB x (1 + 100 / 100); poe2db 11 Dec agrees), was the 8 Dec card's 160% (an
UNDERCOUNT x1.25); dual wielding 30% more (the files' constant), was the card's 40%.
GEMR24 (row 4; RESEARCH122 Y7, an UNDERCOUNT: nothing read it, PoB maps neither stat): the 1.0 Blades set carries
blade_vortex_electified_blades_gain_damage_%_as_lightning 50 and blade_vortex_spectral_blades_gain_damage_%_as_chaos 50
(act_dex.lua BladeVortexPlayer); a blade takes the Extracted Impale's type (RESEARCH122 Y7, MEDIUM). The types' sources
(checked: every 1.0 Mods / PassiveSkills / AlternatePassiveSkills / GrantedEffectStatSets row carrying
local_ / main_hand_ / off_hand_ / impales_are_electrified or impales_are_spectral, game 27464856; RESEARCH122 Y7 as the
second source): Electrified from the dagger implicit "Impales inflicted with this Weapon are Electrified"
(DaggerImplicitLightningDamageAndElectricImpales1); Spectral from the Assassin's Target: Maligaro's Workshop ("Impales
inflicted are Spectral") and Ethereal Knives' Stealth set (EtherealKnivesStealthPlayer). PoB's ModCache parses all of
them to nothing. Counted (blade_types): the share of the Extracted Impales of each type as a DamageGainAs<type> BASE of
the stat's 50% x that share on the main skill (whose hits here are the blades): Spectral = 1 with the line from any source;
Electrified = 1 from a global line or both hands, from one weapon hand its hits' share (1 if the other hand holds no
weapon, else 1/2: dual wielding alternates hands, LOW). An Impale both Spectral and Electrified: counted once, as Spectral
(whether its blade gains both is UNVERIFIED: the cautious reading).
GEMR25 (row 3; was an UNDERCOUNT): Ethereal Knives' Stealth uses ("Does not Hit, but Impales targets as though Hitting";
"Impales inflicted are Spectral", its Stealth set) as a side skill: the build's Stealth entries a second
(r10_gemr1.stealth_entries_all) each spent on its next use, at most all its uses; the Spectral share = those uses' Impales
over every Impale a second (knives_stealth_share; MEDIUM-LOW: the entries' use is a play strategy, Stealth broken by a boss
Hit before the throw isn't read). Blade Vortex is a Channelling skill and can't Ambush (stealth.ambush_model), so the
entries aren't counted twice through the main skill. A Spectral line from another source already makes every Impale
Spectral (then this isn't added). (GEMR25 row 1) PoB's Default Attack copy of a pressed skill doesn't add Impales
(r10_gemr1.unpaid_press_copies).
GEMR26 (GEMR25 R2-5; was an UNDERCOUNT: nothing read it and PoB maps it nowhere; checked: git grep of the id and "Extracted
from Poisoned" over builder / engine / ledger on 7 tips, grep of vendor PoB src and the 1.0 overlay: only Data/Skills and
StatDescriptions, no SkillStatMap): the 1.0 Blades set's
blade_vortex_poisoned_blades_have_poison_effect_+%_final 500, "Blades Extracted from Poisoned targets Poison on Hit, with
500% more Magnitude" (blade_vortex_statset_2.lua; poe2db Blade Vortex 17 Dec, "Enhanced Blades": the same, 500%). While
the boss is Poisoned every blade is a poisoned blade, so (poisoned_blade_mods) PoisonChance BASE 100 and AilmentMagnitude
MORE 500 (Poison) on the main skill under the enemy's Poisoned condition: the Poisoned box's share weighs them
(weigh_uptimes). The SEED GATE: they're added only when the main skill has a Poison chance of its own beside them
(bridge.poisonChanceLeftOut, their source left out), else their 100% would switch the box on by itself. Once seeded, the
blades' own Poisons keep the boss Poisoned (real: each blade Hit re-Poisons), so the box's fixed point is right.
Not counted: other skills' Poisons as the seed (the Poisoned box reads the main skill's chance only, conditions.
ailment_uptime; checked: stats["_ailment_others"] is filled for Ignite and Shock alone, conditions.py on gem-10, and git grep
of gem-10 / mech-r1 / items-17 / fixup-2 / parse-3 / roles-1 / main finds no Poison feed: an UNDERCOUNT for a build whose only
Poison is a side skill's).
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

BLADE_VORTEX = "Blade Vortex"
VORTEX_BLADE_HITS = 5  # (level 1-6; blade_hits(level) for the rest: RECHECK2 P3)
VORTEX_CARD_LEVEL = 13  # (poe2db's card level: the default when no gem level is read)
LABEL = f"Blade Vortex's blades from Extracted Impales{ASTERISK}"


def blade_hits(level: float | None) -> int:
    """Hits a blade at gem `level` (the newest export's; 1.0.0's files: 5 + (level - 1) // 6)."""
    from builder.search import live_stats

    n = int(round(level or VORTEX_CARD_LEVEL))
    typed = VORTEX_BLADE_HITS + (max(n, 1) - 1) // 6
    # (REL10, patch 1.0.1: "Blades now last an additional hit before disintegrating at all levels") the newest export's
    return int(live_stats.value("BladeVortexStormPlayer", "blade_vortex_maximum_number_of_hits_per_blade", typed, max(n, 1)))


def damage_pct(level: float | None) -> float:
    """(RECHECK2B A80-17) a blade Hit's damage % at gem `level` (gems.json damage_by_level: the 1.0 files')."""
    from builder.preview.lua import _gems_file

    row = next(g for g in _gems_file()["gems"] if g.get("name") == BLADE_VORTEX)
    table = row["model"]["damage_by_level"]
    return float(table[min(max(int(round(level or VORTEX_CARD_LEVEL)), 1), len(table)) - 1])


def blade_hits_per_use(impales: float, uses: float, hits: int = VORTEX_BLADE_HITS) -> float:
    """Blade Hits (each of the skill's level damage) a use, on average: one Impale Extracted a use, so `hits` x min(1, Impales a second / uses)."""
    return hits * min(1.0, max(0.0, impales) / uses) if uses > 0 else 0.0


def _level(build: Any) -> float | None:
    try:
        groups = build.call("groups")["groups"]
    except Exception:
        return None
    return next((float(gem.get("level") or 0) or None for g in groups for gem in g.get("gems") or []
                 if gem.get("name") == BLADE_VORTEX), None)


def impale_inflow(build: Any) -> tuple[float, list[str]]:
    """(Impales a second the build's other enabled groups put on the boss, how)."""
    rows = impale_inflow_rows(build)
    return sum(r[2] for r in rows), [f"{name} {impales:.2f}/s" for name, _, impales in rows]


def impale_inflow_rows(build: Any) -> list[tuple[str, float, float]]:
    """(GEMR25) [(skill, uses a second, Impales a second)] for the build's other enabled groups that Impale the boss."""
    from builder.search import conditions, models

    main_index = (build.main_group() or {}).get("index") if hasattr(build, "main_group") else None
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False and g.get("index") != main_index]
    if not groups:
        return []
    choices = models.press_choices(build)
    out: list[tuple[str, float, float]] = []
    from builder.preview import knives
    from builder.search import r10_gemr1  # (GEMR25: PoB's Default Attack copy of a pressed skill counts once, its note)
    rates = build.call("useRates", indices=[g["index"] for g in groups])["rates"]
    unpaid = r10_gemr1.unpaid_press_copies(rates, choices, groups)
    for rate in rates:
        if str(rate.get("name") or "") == BLADE_VORTEX or rate.get("index") in unpaid:
            continue
        o = models.impale_parts(rate)
        if o["inflict"] <= 0:
            continue
        uses = models.number(rate.get("speed")) if rate.get("triggered") else conditions.skill_use_rate(rate, choices)[0]
        uses = models.queens_procession_uses(build, rate.get("name"), uses)  # (MECHR67: only while you sprint)
        speed = models.number(rate.get("speed"))
        hits = uses * (o["hits"] / speed if speed > 0 and o["hits"] > 0
                       else min(models.number(rate.get("HitChance")) or 100.0, 100.0) / 100)
        hits *= knives.side_knives(build, rate)[0]  # (GEMR25: a side knife skill's knives a throw, not PoB's one)
        if hits * o["inflict"] > 0:
            out.append((str(rate.get("name") or ""), uses, hits * o["inflict"]))
    return out


ELECTRIFIED_STAT = "blade_vortex_electified_blades_gain_damage_%_as_lightning"
SPECTRAL_STAT = "blade_vortex_spectral_blades_gain_damage_%_as_chaos"
BLADE_TYPE_GAIN = 50.0  # (both stats' 1.0 value at every level, act_dex.lua BladeVortexPlayer / other.lua)
WEAPON_ELECTRIFIED = "impales inflicted with this weapon are electrified"
GLOBAL_ELECTRIFIED = "impales you inflict are electrified"
GLOBAL_SPECTRAL = "impales inflicted are spectral"
WEAPON_SLOTS = ("Weapon 1", "Weapon 2")


ETHEREAL_KNIVES = "Ethereal Knives"


def knives_stealth_share(build: Any, stats: dict) -> tuple[float, str]:
    """(GEMR25, see the module note) (the Spectral share of the Impales a second, how) from a side Ethereal Knives
    used from Stealth: each Stealth entry a second (r10_gemr1.stealth_entries_all: Shroud, Duplicity, the Assassin's
    entries ...) spent on its next use, at most all of its uses; such a use doesn't Hit but Impales as though Hitting,
    so its Impales a use are its row's. Blade Vortex is a Channelling skill and can't Ambush, so it takes no entry."""
    from builder.search import r10_gemr1

    try:
        rows = impale_inflow_rows(build)
    except Exception:
        return 0.0, ""
    total = sum(r[2] for r in rows)
    knives = [r for r in rows if r[0] == ETHEREAL_KNIVES or r[0].startswith(f"{ETHEREAL_KNIVES}:")]
    uses = sum(r[1] for r in knives)
    if total <= 0 or uses <= 0:
        return 0.0, ""
    entries, how = r10_gemr1.stealth_entries_all(build, stats or {})
    if entries <= 0:
        return 0.0, ""
    stealthy = min(entries, uses)
    share = stealthy / uses * sum(r[2] for r in knives) / total
    return share, (f"{ETHEREAL_KNIVES} from Stealth {stealthy:.3f} of its {uses:.3f} uses/s ({'; '.join(how)}: each Stealth "
                   f"entry spent on its next use, a play strategy, MEDIUM-LOW), {share:.0%} of the Impales")


def blade_types(build: Any, stats: dict | None = None) -> tuple[float, float, str]:
    """(GEMR24, see the module note) (Electrified share, Spectral share, how) of the Impales the blades Extract.
    (GEMR25) With `stats`, a side Ethereal Knives used from Stealth adds its Spectral share (knives_stealth_share)."""
    try:
        lines = build.call("sourceLines")["lines"]
    except Exception:
        return 0.0, 0.0, ""
    texts = [(str(e.get("source") or ""), str(e.get("text") or "").lower()) for e in lines]
    spectral = [src for src, t in texts if GLOBAL_SPECTRAL in t]
    electric_all = [src for src, t in texts if GLOBAL_ELECTRIFIED in t]
    hands = {slot for slot in WEAPON_SLOTS for src, t in texts if src == f"item:{slot}" and WEAPON_ELECTRIFIED in t}
    s_share = 1.0 if spectral else 0.0
    knives_how = ""
    if not spectral and stats is not None:
        s_share, knives_how = knives_stealth_share(build, stats)
    if electric_all or hands == set(WEAPON_SLOTS):
        e_share, e_how = 1.0, ("every Impale (" + ", ".join(electric_all or sorted(hands)) + ")")
    elif hands:
        other = "Weapon 2" if "Weapon 1" in hands else "Weapon 1"
        held = (getattr(build, "equipped", None) or {}).get(other)
        weapon = held is not None and "weapon" in str(getattr(held, "category", "") or getattr(held, "type", "")).lower()
        e_share = 0.5 if weapon or other == "Weapon 1" else 1.0
        e_how = (f"the {next(iter(hands))} hand's Impales ({e_share:.0%}: "
                 + ("dual wielding alternates hands, LOW" if e_share < 1 else "its other hand holds no weapon") + ")")
    else:
        e_share, e_how = 0.0, ""
    how = "; ".join(x for x in (f"Spectral: every Impale ({', '.join(spectral)})" if spectral else
                                (f"Spectral: {knives_how}" if knives_how else ""),
                                f"Electrified: {e_how}" if e_share else "") if x)
    if s_share and e_share:  # (an Impale both types: counted once, as Spectral; UNVERIFIED)
        e_share = max(0.0, e_share - s_share)
        how += "; an Impale both Spectral and Electrified counted once, as Spectral (UNVERIFIED)"
    return e_share, s_share, how


def blade_type_mods(build: Any, main: Any, stats: dict | None = None) -> tuple[list[dict], str]:
    """(GEMR24) The blades' gained Lightning / Chaos (DamageGainAs<type> BASE on the main skill), how."""
    from builder.search import models

    e_share, s_share, how = blade_types(build, stats)
    mods = []
    if e_share > 0:
        mods.append(models.raw_mod("DamageGainAsLightning", "BASE", BLADE_TYPE_GAIN * e_share, main.name))
    if s_share > 0:
        mods.append(models.raw_mod("DamageGainAsChaos", "BASE", BLADE_TYPE_GAIN * s_share, main.name))
    if not mods:
        return [], ("its Electrified / Spectral blades' 50% gained as Lightning / Chaos: none (no Impale of those types: "
                    "the dagger implicit, Target: Maligaro's Workshop)")
    gained = ", ".join(f"{BLADE_TYPE_GAIN * x:g}% as {t}" for x, t in ((e_share, "Lightning"), (s_share, "Chaos")) if x)
    return mods, (f"its blades gain {gained} of their damage ({how}; {ELECTRIFIED_STAT} / {SPECTRAL_STAT} 50, the "
                  "1.0 files; PoB maps neither)")


POISONED_STAT = "blade_vortex_poisoned_blades_have_poison_effect_+%_final"
POISONED_MORE = 500.0  # (the 1.0 Blades set at every level, act_dex.lua BladeVortexPlayer; poe2db 17 Dec: 500%)
POISONED_TAG = "PoisonedBlades"  # (source "Assumption:PoisonedBlades": bridge.poisonChanceLeftOut leaves it out)


def poisoned_blade_mods(build: Any, main: Any) -> tuple[list[dict], str]:
    """(GEMR26, see the module note) the poisoned blades' 100% Poison chance and 500% more Poison Magnitude on the main
    skill while the boss is Poisoned (PoB's Poisoned box, weighed by its share), with the how; ([], how) with no OTHER
    Poison source (the seed gate: the blades' own 100% is on only while the boss is Poisoned, so it can't start it)."""
    from builder.search import models

    try:
        seed = models.number((build.call("poisonChanceLeftOut", leaveOut=f"Assumption:{POISONED_TAG}") or {})
                             .get("chance"))
    except Exception:
        seed = 0.0
    if seed <= 0:
        return [], ("its poisoned blades (Poison on Hit, 500% more Magnitude, while the boss is Poisoned): none, no other "
                    "Poison source on it to Poison the boss first (the blades' own Poison can't start itself)")
    mods = [models.raw_mod("PoisonChance", "BASE", 100.0, main.name, tag=POISONED_TAG, enemy_condition="Poisoned"),
            models.raw_mod("AilmentMagnitude", "MORE", POISONED_MORE, main.name, tag=POISONED_TAG, keywords=["Poison"],
                           enemy_condition="Poisoned")]
    return mods, (f"while the boss is Poisoned its blades Poison on Hit with {POISONED_MORE:g}% more Magnitude "
                  f"({POISONED_STAT} {POISONED_MORE:g}, the 1.0 files; PoB maps it nowhere), counted at the boss's "
                  f"Poisoned share: first Poisoned by its other {seed:.3g}% Poison chance a Hit, then kept Poisoned by "
                  f"the blades' own Poisons")


def vortex_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    from builder.search import models

    if main is None or main.name != BLADE_VORTEX:
        return [], []
    uses = models.number(models.at_main_share(stats).get("Speed"))
    impales, parts = impale_inflow(build)
    level = _level(build)
    hits = blade_hits(level)
    from builder.search import r10_gemr1  # (GEMR29: the channel's wind-up at each restart, without the dual-wield MORE)

    kept, kept_how = r10_gemr1.extraction_restarts(build, main.name, models.number(stats.get("Speed")))
    k = blade_hits_per_use(impales, uses * kept, hits) * kept
    mod = models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (k - 1), main.name), k)
    type_mods, type_how = blade_type_mods(build, main, stats) if k > 0 else ([], "")
    poison_mods, poison_how = poisoned_blade_mods(build, main) if k > 0 else ([], "")  # (GEMR26)
    type_how = ". ".join(x for x in (type_how, poison_how) if x)
    basis = (f"each use Extracts one Impale from the boss into a blade of {hits} Hits (gem level "
             f"{level or VORTEX_CARD_LEVEL:g}) at the skill's level damage ({damage_pct(level):g}%; the 1.0 game files: one Extraction a use, one Impale an "
             f"Extracting Hit): the build's other skills Impale {impales:.2f}/s "
             f"({'; '.join(parts) or 'no Impale source: no blade, 0'}) over {uses:.2f} uses/s = {k:.2f} blade Hits' "
             f"worth a use. Not counted (UNDERCOUNTS): the channel's own hit on the Impaled target, extra Impales an "
             f"Extraction (and their 100% more); the Extraction's stored "
             f"damage is the Impale model's" + (f". Restarts: {kept_how} (an Impale waits on the boss for the next "
                                                f"Extraction, so it costs blades only where the uses are the limit)"
                                                if kept_how else "")
             + (f". {type_how}" if type_how else "") + f"{ASTERISK}")
    return [mod, *type_mods, *poison_mods], [{"label": LABEL, "value": f"x{k:.2f}", "confidence": "LOW", "basis": basis,
                    "play": (f"Impale the boss with your other skills, then channel {main.name} beside it: every Impale "
                             f"it Extracts makes its blades stronger. Without Impales: no blades, 0{ASTERISK}")}]
