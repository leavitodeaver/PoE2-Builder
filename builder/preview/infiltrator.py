"""The Infiltrator's nodes (NEWS1; 1.0.0 line 82): GGG's OFFICIAL text (post 683's screenshots, RESEARCH103 R103-2,
MEDIUM-HIGH until the 11 Dec PassiveSkills: RE-CHECK); (R10 NEWD4) the small nodes are GGG's tree export 73854d1's
(shadow.PATH_SMALLS). Dissimulation / Deceptive Coin aren't Infiltrator nodes: (R10 NEWD5, AUDIT75 A67-119) the
export has them as MAIN-TREE notables (5207 / 19206, "+1 to Shade Limit"), read by meaning with every other "+N to
Shade Limit" line (stealth.shade_limit).

Not allocatable in PoB 0.5 (no Shadow class or ascendancy in its tree): (R10 NEWS2, AUDIT69 A67-62) the tool allocates
it as a virtual ascendancy on 1.0 requests (builder/preview/shadow.py). Each model below switches on for a node the
build has (allocated: the virtual allocation, else facts' passives whose ascendancy is "Infiltrator", a 1.0 PoB tree);
a choice node's option also by its granted skill or item in the build. Lines PoB parses (pob_text, POE2T15129) go
to PoB as assumption lines (shadow.shadow_model); these models cover what PoB can't:
- Expert Planning: +1 Cooldown Use (extra_cooldown_uses; RECHECK2 P3: 1.0's Contingency Plan refreshes nothing, so it adds
  no sustained throw there: a stored use is a burst only);
- Leave No Trace: non-Persistent Area Fire skills are Detonators, and what Detonators set off deals 20% more
  (leave_no_trace_model);
- Maligaro's Workshop: Spectral Impale's 60% explosion and Neurotoxin (spectral_model), with The Grand Heist's
  Maligaro's Perfection (one more Impale Extracted a hit);
- The Lord's Labyrinth: Dart Traps each time the build's Hazards detonate (labyrinth_model below);
- The Grand Heist's Izaro's Prototype: pulses detonating and rearming the Hazards (izaro_factor), on the main Hazard
  skill's hits and in Dart Traps' count;
- The Grand Heist's Cadigan's Masterwork: its random Runic Modifiers' average, in rows no score counts (masterwork_rows);
- the rest (Cadigan's Forge's Runic Ward, Maligaro's Extraction, Perfect
  Crime's Scapegoat Shades, Stolen Sight's more Accuracy / Evasion) unscored, each named in a note.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from builder.preview import ASTERISK

HERE = Path(__file__).parent
INFILTRATOR = "Infiltrator"
EXPERT_PLANNING = "Expert Planning"
LORDS_LABYRINTH = "The Lord's Labyrinth"
# Dart Traps (RECHECK2 P3, 11 Dec: the installed 1.0 files, build 27312575; was poe2db's 8 Dec card: 120%, 0.40 s, 5
# uses): GrantedEffects ReleaseDartsPlayer (ActiveSkills release_darts): base_number_of_projectiles 4, projectiles_nova,
# skill_is_triggered_when_your_hazard_triggers, global_maim_on_hit, global_poison_on_hit; GrantedEffectsPerLevel:
# StoredUses 6, Cooldown 300 ms at every level; damage (GrantedEffectStatSetsPerLevel) L1 40%, L10 75%, L18 107%, L19
# 111%, L20 116%. Taken at level 20 (LOW: the level the node grants it at isn't read here): 120% was an OVERCOUNT of 3%;
# the 0.30 s cooldown raises the cap (an UNDERCOUNT before). Its ActiveSkillTypes hold no Hazard (it is Triggered by
# Hazards, not one: the comment below).
DART_PCT = 116.0  # (level 20's)
# (MECHR64, an OVERCOUNT below character level 90) at the level the node grants it (granted_level's shared rule), its
# baseMultiplier at levels 1-40 (game-27491293 overlay other.lua ReleaseDartsPlayer): 0.75 at 10, 1.02 at 17.
DART_MULT = (0.4, 0.44, 0.48, 0.53, 0.57, 0.61, 0.65, 0.69, 0.72, 0.75, 0.79, 0.82, 0.86, 0.9, 0.94, 0.98, 1.02, 1.07,
             1.11, 1.16, 1.21, 1.26, 1.31, 1.37, 1.43, 1.49, 1.55, 1.61, 1.68, 1.75, 1.82, 1.9, 1.98, 2.06, 2.15,
             2.24, 2.34, 2.43, 2.54, 2.64)
DART_COOLDOWN = 0.30
DART_STORED_USES = 6
DART_PROJECTILES = 4
DART_ON_BOSS = 1  # (the Projectile group rule: one of a group hits one target unless the skill says otherwise; row: 4)
LEAVE_NO_TRACE = "Leave No Trace"
DETONATED_MORE = 20.0  # (official: "Skills detonated by Detonators deal 20% more Damage")
MALIGAROS_WORKSHOP = "Maligaro's Workshop"
SPECTRAL_EXPLOSION = 0.60  # (Spectral Impale: "an explosion ... equal to 60% of the stored damage")
NEUROTOXIN_TAKEN = 0.20  # (Neurotoxin: "the target also takes 20% increased Chaos damage for the duration")
NEUROTOXIN_SECONDS, NEUROTOXIN_IMMUNE = 5.0, 12.0
GRAND_HEIST = "The Grand Heist"
MALIGAROS_PERFECTION, IZAROS_PROTOTYPE, CADIGANS_MASTERWORK = ("Maligaro's Perfection", "Izaro's Prototype",
                                                              "Cadigan's Masterwork")
# (ITEMS27; RESEARCH126 C6, scratch/research126/answers.txt) Maligaro's Extraction's level is NOT fixed: the skill is the
# arm base's inherent skill (BaseItemTypes MaligarosPerfectionArm -> ItemInherentSkills row 57), the table every
# sceptre and FourAmuletB1a-c grant through, which PoB 1.0 shows as "Grants Skill: Level (1-20)": it most likely rises
# with the arm's ITEM level (MEDIUM on the mechanism; LOW on what item level a node-granted arm has: taken as the
# character's, so PoB runs it at the highest level the character's level allows, up to 20: the skill's
# levelRequirement, 90 for level 20). GGG's 1.0 screenshot "Level 1" is one reading (RESEARCH103). Rows: level 1 and
# level 20, from the Blades set's per-level hit (game 27464856 / overlay other.lua MaligarosPerfectionPlayer
# "Blades" baseMultiplier: level 1 0.33, level 20 1.03). VIDEO / in-game: the arm's tooltip at two character levels.
MALIGAROS_EXTRACTION = "Maligaro's Extraction"
MALIGARO_BLADES_MULT = dict(enumerate((0.33, 0.36, 0.4, 0.44, 0.47, 0.51, 0.54, 0.57, 0.6, 0.63, 0.66, 0.7, 0.73, 0.77,
                                        0.81, 0.85, 0.89, 0.93, 0.98, 1.03), start=1))


def maligaro_level_rows(build: Any, main: Any) -> list[dict]:
    """Rows: Maligaro's Extraction at level 1 / level 20 against the level PoB runs it at (never 'fixed')."""
    level = None
    try:
        skills = build.call("activeSkills")["skills"]
        level = max((int(s.get("gemLevel") or 0) for s in skills if s.get("name") == MALIGAROS_EXTRACTION), default=None)
    except Exception:  # (a fake build in a test; the row still names both levels)
        level = None
    rows = []
    for at, why in ((1, "GGG's 1.0 screenshot, one reading"), (20, "the highest roll, character level 90")):
        if level and level >= 1:
            ran = MALIGARO_BLADES_MULT.get(level)  # (past 20, e.g. +levels: no ratio, the level named)
            value = f"x{MALIGARO_BLADES_MULT[at] / ran:.2f} Blades hit vs level {level}" if ran else f"level {at}"
        else:
            value = f"level {at}"
        rows.append({"label": f"Maligaro's Extraction at level {at} (row){ASTERISK}", "value": value, "confidence": "LOW",
                     "basis": (f"{why}; its level rises with the arm's item level (RESEARCH126 C6, MEDIUM; the arm's "
                               f"item level LOW), never fixed; Blades baseMultiplier {MALIGARO_BLADES_MULT[at]:.2f} "
                               f"(game 27464856){ASTERISK}")})
    return rows


PERFECT_CRIME = "Perfect Crime"
SCAPEGOAT_COOLDOWN = 3.0  # (the Scapegoat card, level 18: "being Hit Triggers the creation of a Shade near you")
# (R10 NEWD4: GGG's tree export 73854d1 node 42151 option 42117, '1.0.0 preview', 1.0 PREVIEW: subject to change)
# "Pulses every 2.5 seconds" (the screenshots read 2 s); Cooldown Recovery applies to it
IZARO_PULSE = 2.5
# the same card: "Detonated Hazards deal 30% less Damage" (new in the export: the screenshot reading OVERCOUNTED)
IZARO_DETONATED_LESS = 0.30
IZARO_TOTEM_SECONDS = 10.0  # ("Totem duration is 10 seconds": one cast per duration to keep it up)
IZARO_CAST_FALLBACK = 0.6  # (s; RECHECK2 P3: GrantedEffects IzarosPrototypePlayer CastTime 600, 27312575; used only when PoB gives none)
NOT_SCORED: tuple[str, ...] = ()  # (R10 NEWS4: Cadigan's Forge and Stolen Sight scored since; see their models below)
CADIGANS_FORGE = "Cadigan's Forge"
STOLEN_SIGHT = "Stolen Sight"
# (R10 NEWS4) Cadigan's Forge (GGG's tree export 73854d1, node 15622; 1.0 PREVIEW): "+1 to maximum Runic Ward per 5 Armour
# and Evasion on Equipped Body Armour", "+2 ... per 5 Energy Shield". "Armour and Evasion" read as their sum (UNVERIFIED;
# row: per 5 of the lower of the two, as if both had to be met), from the body armour's own values (PoB's ArmourOn /
# EvasionOn / EnergyShieldOnBody Armour: its base, local mods and quality, CalcDefence 815-853).
FORGE_WARD_PER_5_AE = 1.0
FORGE_WARD_PER_5_ES = 2.0


def nodes() -> list[dict]:
    return json.loads((HERE / "infiltrator.json").read_text(encoding="utf-8"))["nodes"]


def allocated(build: Any) -> frozenset[str]:
    """The Infiltrator nodes the build has: (R10 NEWS2, AUDIT69 A67-62) the virtual ascendancy's allocation
    (builder/preview/shadow.py: PoB 0.5 has no Shadow, so its facts never list these nodes), else facts' passives with
    ascendancy 'Infiltrator' (a 1.0 PoB tree)."""
    from builder.preview import shadow

    virtual = shadow.nodes_of(build, INFILTRATOR)
    if virtual is not None:
        return virtual
    try:
        passives = build.call("facts", fields=[]).get("passives") or []
    except Exception:  # (a stand-in build without the read: none)
        return frozenset()
    # (TREAD1) GGG's 1.0.0 preview tree (1_0, GGG 73854d1) names the three heist targets "Target: Maligaro's Workshop",
    # "Target: The Lord's Labyrinth", "Target: Cadigan's Forge": read without the prefix, as this module names them
    return frozenset(TARGET_PREFIX.sub("", str(p.get("name"))) for p in passives if p.get("ascendancy") == INFILTRATOR)


TARGET_PREFIX = re.compile(r"^Target: ")


# (MISSING1 U43, 24 Dec 2026) Cadigan's Masterwork: "Accompanies you with a Masterwork Verisium Sentry that grants you random
# Runic Modifiers. The Modifiers granted change randomly between areas." How many: the skill's own stats by its level
# (ascendancy_cadigans_masterwork_chance_%_for_1_mod / 2_mods / 3_mods: 60 / 30 / 10 at level 1, 52 / 35 / 13 at 18).
# WHICH: no file read ties the Sentry to a list. Taken as (LOW, an inference) the PLAYER versions of the Expedition's Runic
# Modifiers, one chance each, no two the same: 25 Mods rows PlayerExpedition(Monster)ModRune*, the same numbers in 27491293
# and in patch 1.0.1's 27643583 (scratch/missing1/out/arch2.py). Second source: the web's gem pages (mobalytics, 24 Dec)
# give the chances and no list. So nothing is scored: an average, in its own rows, outside the headline.
MASTERWORK_ODDS = ("ascendancy_cadigans_masterwork_chance_%_for_1_mod", "ascendancy_cadigans_masterwork_chance_%_for_2_mods",
                   "ascendancy_cadigans_masterwork_chance_%_for_3_mods")
MASTERWORK_ODDS_18 = (52.0, 35.0, 13.0)  # (GGG's screenshot of the skill at level 18; the overlay's row agrees)
RUNIC_POOL = {  # the row's rune: what it gives, in amounts a plain average can add up
    "Fire": {"gain": 15}, "Cold": {"gain": 15}, "Lightning": {"gain": 15}, "Tempest": {}, "Momentum": {"move": 15},
    "Bloodletting": {}, "Stone": {"defences": 60}, "Adaptive": {"max_res": 5}, "Arcane": {"life_as_es": 30}, "Toxic": {},
    "Electrocuting": {"gain": 10}, "Protective": {}, "Cyclonic": {}, "Vision": {}, "Prismatic": {"res": 15},
    "Gasp": {"gain": 15}, "Opulent": {}, "Wisdom": {}, "Life": {"life": 15}, "Bond": {}, "Ward": {"life_as_ward": 35},
    "Soul": {"mana": 20}, "Death": {}, "Time": {"cooldown": 50},
    "Power": {"gain": 20, "speed": 20, "move": 20, "life_as_ward": 20}}
RUNIC_BESIDE = ("not in that figure, each in the same 1 area of {one:.0f}: Soul (100% increased Damage on full Mana), Death (Unholy "
                "Might; Culling Strike at twice the Life), Time (50% increased Cooldown Recovery), Toxic (35% chance to Poison, "
                "with any damage), Cyclonic (10% chance of Exposure and of Withered, and 100 Armour Break, a Hit)")


def masterwork_rows(build: Any, stats: dict) -> list[dict]:
    """Cadigan's Masterwork's rows: the average of its random Runic Modifiers for this build; no part of any score."""
    odds, level_how = MASTERWORK_ODDS_18, "at level 18"
    try:
        for row in build.call("activeSkills", levelStats=[CADIGANS_MASTERWORK])["skills"]:
            got = row.get("levelStats") or {}
            if row.get("name") == CADIGANS_MASTERWORK and float(got.get(MASTERWORK_ODDS[0]) or 0) > 0:
                odds = tuple(float(got.get(s) or 0) for s in MASTERWORK_ODDS)
                level_how = f"at your level {row['gemLevel']}" if row.get("gemLevel") else "at your skill's level"
                break
    except Exception:  # (a stand-in build without the reads)
        pass
    count = sum(n * p for n, p in enumerate(odds, 1)) / 100
    share = count / len(RUNIC_POOL)
    mean = {k: share * sum(v.get(k, 0) for v in RUNIC_POOL.values())
            for k in ("gain", "speed", "life_as_ward", "life_as_es", "life", "defences")}
    dps = float((stats or {}).get("TotalDPS") or 0)
    more = (1 + mean["gain"] / 100) * (1 + mean["speed"] / 100) - 1
    label = "Cadigan's Masterwork (The Grand Heist)"
    pool = (f"1 to 3 random Runic Modifiers an area ({odds[0]:g} / {odds[1]:g} / {odds[2]:g}% {level_how}), {count:.2f} on "
            f"average; taken as drawn evenly from the game's {len(RUNIC_POOL)} player versions of the Expedition's Runic "
            f"Modifiers (LOW: no file or page read says which the Sentry draws from, UNVERIFIED), so each is on in "
            f"about 1 area of {1 / share:.0f}")
    return [
        {"label": f"{label}: average damage, outside the headline{ASTERISK}",
         "value": f"about +{more:.1%}" + (f" of your main skill's hits (+{dps * more:,.0f} DPS)" if dps > 0 else ""),
         "confidence": "LOW",
         "basis": (f"{pool}. The figure: damage gained as extra Elemental damage (10 to 20% from Fire, Cold, Lightning, "
                   f"Electrocuting, Gasp and Power: {mean['gain']:.1f}% on average) and Power's 20% increased Skill Speed "
                   f"({mean['speed']:.1f}%). At most: other \"gain as extra\", increased speed and the boss's "
                   f"resistances make it smaller; {RUNIC_BESIDE.format(one=1 / share)}. An area without one of these "
                   f"gives nothing, so your DPS never counts it{ASTERISK}")},
        {"label": f"{label}: average defences, outside the headline{ASTERISK}",
         "value": (f"about {mean['life_as_ward']:.1f}% of your Life as Ward, {mean['life_as_es']:.1f}% of it as Energy Shield, "
                   f"+{mean['life']:.1f}% increased Life, +{mean['defences']:.1f}% increased defences"),
         "confidence": "LOW",
         "basis": (f"{pool}. From Ward and Power (35 and 20% of maximum Life as Ward), Arcane (30% of it as Energy Shield), "
                   f"Life (15% increased) and Stone (60% increased Armour, Evasion and Energy Shield). Beside them, not "
                   f"averaged: Adaptive (+5% to maximum Elemental Resistances), Prismatic (+15% to them), Protective (100 "
                   f"Ward), Momentum and Power (15 and 20% movement speed){ASTERISK}")}]


def heist_option(build: Any) -> str | None:
    """The Grand Heist's chosen option: its name among the build's Infiltrator nodes, or its granted skill (a group's
    gem) or item (an equipped item's name) in the build; None without The Grand Heist."""
    have = allocated(build)
    if GRAND_HEIST not in have and not have & {MALIGAROS_PERFECTION, IZAROS_PROTOTYPE, CADIGANS_MASTERWORK}:
        return None
    names = set(have)
    try:
        names |= {str(g.get("name")) for grp in build.call("groups")["groups"] for g in grp.get("gems") or []}
        names |= {str(i.get("name")) for i in build.call("facts", fields=[]).get("items") or []}
    except Exception:  # (a stand-in build without the reads)
        pass
    return next((o for o in (MALIGAROS_PERFECTION, IZAROS_PROTOTYPE, CADIGANS_MASTERWORK) if o in names), None)


def scapegoat_shades(build: Any, stats: dict) -> tuple[float, str]:
    """(Shades a second Perfect Crime's Scapegoat makes, how): one each landing boss Hit (duplicity.boss_hit_rate: the
    boss preset's cadence), at most every 3 s over the build's global Cooldown Recovery. A Persistent buff: always on
    with the node (no press). Its Shades (and every other Shade) take 20% of your Hit damage: their life from the boss
    preset's Hits (perfect_crime_soak, AUDIT69 A67-65), read in stealth.ambush_model."""
    from builder.preview import duplicity

    if PERFECT_CRIME not in allocated(build):
        return 0.0, ""
    hits, _, how = duplicity.boss_hit_rate(stats)
    try:
        groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    except Exception:
        groups = []
    recovery = recovery_ratio(build, groups)[0] if groups else 1.0
    rate = min(hits, recovery / SCAPEGOAT_COOLDOWN)
    return rate, (f"Scapegoat's Shades {rate:.3f}/s (each landing boss Hit, at most every "
                  f"{SCAPEGOAT_COOLDOWN / recovery:.2f} s: {how})")


SHADE_LIFE = 1433.0  # (the Scapegoat card, level 18: "Shades have 1433 maximum Life"; Perfect Crime's line names no
# other Shade Life, so every Shade is taken to have it: LOW). (RECHECK2 P3, 11 Dec: the installed 1.0 files give
# Scapegoat's skill_shade_base_maximum_life by level: 1433 is its L18 value, 1747 at L20; the level the node grants it at
# isn't read here, so L18 stays, documented)
# (R10 NEWD4) the small 60377 on Perfect Crime's only route (GGG's tree export 73854d1: in from Stolen Sight through it):
# "Shades have 20% increased maximum Life", so with Perfect Crime every Shade has 1433 x 1.2
SHADE_LIFE_SMALL = 0.20  # (R10 NEWS4: no longer added here; read by meaning with every other Shade Life line below)
SHADE_SOAK = 0.20  # (Perfect Crime: "20% of Damage from Hits is taken from your nearest Shade's Life before you")


# (PARSE8, 16 Dec) Sorrowshroud (1.0 unique body armour, offered): "Shades cannot be damaged by enemies while you have no
# Equipped Helmet" (PoB parses nothing; still5.tsv). With no Helmet in the build's Helmet slot, Perfect Crime's soak (20%
# of each landing Hit taken from the nearest Shade) never kills a Shade: perfect_crime_soak's Hits-to-kill becomes
# SHADES_UNHARMED, so the Shades at an Ambush (stealth.shades_at_ambush) and the soaked share (perfect_crime_share) read
# them as living their duration (Sorrowshroud's other line: forever, to the Shade Limit). With a Helmet: as before. The
# Helmet slot is the search's choice: a build giving up its Helmet for this pays for it in its own defences (PoB's).
SHADES_UNHARMED_LINE = re.compile(r"^Shades cannot be damaged by enemies while you have no Equipped Helmet$", re.I)
SHADES_UNHARMED = 10 ** 9  # (Hits to kill a Shade: never)


def unharmed_shades(build: Any) -> bool:
    """(PARSE8) SHADES_UNHARMED_LINE is on the build and its Helmet slot is empty."""
    try:
        texts = [str(e.get("text") or "").strip() for e in build.call("sourceLines")["lines"]]
    except Exception:  # noqa: BLE001 (a stand-in build)
        return False
    if not any(SHADES_UNHARMED_LINE.match(t) for t in texts):
        return False
    try:  # (PoB's own slots: the search's build.equipped cache can lag a direct equip; real PoB POE2T29778)
        return not (build.call("equipped").get("slots") or {}).get("Helmet")
    except Exception:  # noqa: BLE001 (a stand-in build without the read)
        return not (getattr(build, "equipped", None) or {}).get("Helmet")


def perfect_crime_soak(build: Any, stats: dict) -> tuple[int, float, str] | None:
    """(NEWS2, AUDIT69 A67-65) With Perfect Crime, every Shade (Shroud's, Bloodstalker's, Into The Shadows', Scapegoat's)
    takes 20% of each landing boss Hit: (landing Hits that kill one, seconds between landing Hits, how) from the boss
    preset: its average landed Hit after your mitigation (boss_hits.type_taken: PoB's {Type}TakenHit weighted by the
    preset's damage types; 'taken ... before you' read as after mitigation, as PoE's other 'taken from X before you'
    lines: best judgment, RE-CHECK at 1.0) and its landing cadence (duplicity.boss_hit_rate). None without the node, or
    with no landing Hit or hit size read (then the Shades are read as living their 6 s, said in the note)."""
    from builder.preview import duplicity
    from builder.search import boss_hits

    if PERFECT_CRIME not in allocated(build):
        return None
    hits, _, how = duplicity.boss_hit_rate(stats)
    try:
        read = {**build.call("stats", fields=[f"{t}TakenHit" for t in boss_hits.TYPES]), **stats}
    except Exception:  # (a stand-in build without the read)
        read = dict(stats)
    taken = boss_hits.type_taken(read)
    if hits <= 0 or taken <= 0:
        return None
    soak = SHADE_SOAK * taken
    # (R10 NEWS4) every "Shades have N% increased maximum Life" the build has, by meaning (the 1.0 tree's 9 Shade Life
    # nodes, Dissimulation, Substitution, items; on the 0.5 path the virtual route's small 60377: stealth.tree_lines)
    from builder.preview.stealth import ambush_inputs

    inc = ambush_inputs(build)["shade_life"]
    from builder.search import r10_gemr1 as gemr4_rs  # (R10 GEMR4: Resilient Shades' 50% more Shade Life)
    rs_more, rs_how = gemr4_rs.resilient_shades_life(build)
    life = SHADE_LIFE * (1 + inc / 100) * rs_more
    kill = max(1, math.ceil(life / soak - 1e-9))
    # (PARSE10 for RESEARCH117 A22, LOW-MEDIUM) Sorrowshroud with no Helmet: "taken from your nearest Shade's Life before
    # you" is a pool move, and "cannot be damaged by enemies" is about enemy damage, so the soak still drains the Shade
    # (reading (c)): the headline keeps the same Hits-to-kill. PARSE8's endless soak (reading (a), the largest, an
    # OVERCOUNT risk) is a row only (perfect_crime_model's note), as is (b) none soaked. In-game R116-13 settles it.
    unharmed = (" Sorrowshroud with no Helmet: read as the soak still draining the Shade's Life (RESEARCH117 A22, "
                "LOW-MEDIUM); rows in the note." if unharmed_shades(build) else "")
    return kill, 1 / hits, (f"Perfect Crime: 20% of each landing boss Hit ({taken:,.0f} after your mitigation, the "
                            f"preset's average) is {soak:,.0f} off the nearest Shade's {life:,.0f} Life ({SHADE_LIFE:,.0f}"
                            f" {inc:+g}% from the build's Shade Life lines{', ' + rs_how if rs_how else ''}): "
                            f"{kill} Hit(s) kill one, a landing Hit every {1 / hits:.2f} s ({how}).{unharmed}")


def perfect_crime_share(hit_every: float, cooldown: float, kill: int, seconds: float, limit: int,
                        span: float = 240.0) -> float:
    """(R10 NEWS4) The share of the boss's landing Hits a Scapegoat Shade takes 20% of: a Hit every `hit_every` s makes a
    Shade when Scapegoat is ready (`cooldown` s; made after that Hit, so it doesn't soak it), each later Hit wears the
    nearest living Shade down (RECHECK2 P3: shade_takes_%_damage_before_you's text "taken from your nearest Shade's Life";
    was 'newest'), which dies after `kill` Hits or `seconds`; at most `limit` held."""
    if hit_every <= 0 or kill <= 0:
        return 0.0
    ready, alive, soaked, hits = 0.0, [], 0, 0
    t = 0.0
    while t <= span:
        alive = [s for s in alive if t - s[0] < seconds]
        hits += 1
        if alive:
            soaked += 1
            alive[-1][1] += 1
            if alive[-1][1] >= kill:
                alive.pop()
        if t >= ready:
            alive = (alive + [[t, 0]])[-limit:]
            ready = t + cooldown
        t += hit_every
    return soaked / hits if hits else 0.0


def perfect_crime_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(R10 NEWS4) Perfect Crime's defence: "20% of Damage from Hits is taken from your nearest Shade's Life before you",
    at the share of the boss's landing Hits a Shade is alive to take it (perfect_crime_share: Scapegoat's Shades only, at
    the preset's cadence; the build's other Shade makers would raise it: an UNDERCOUNT), given to PoB as less Damage taken
    from Hits. Rows: every Hit soaked; none."""
    from builder.preview import duplicity
    from builder.preview.stealth import SHADE_LIMIT, shade_inputs, shade_limit
    from builder.search import models

    soak = perfect_crime_soak(build, stats)
    if soak is None:
        return [], [{"label": f"Perfect Crime's 20% to your Shades{ASTERISK}", "value": 0, "confidence": "LOW",
                     "basis": f"no landing boss Hit or hit size read: 0 (said, not a zero claim){ASTERISK}"}]
    kill, every, how = soak
    try:
        groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    except Exception:
        groups = []
    recovery = recovery_ratio(build, groups)[0] if groups else 1.0
    seconds = shade_inputs(build)[0]
    limit = shade_limit(build)[0] if hasattr(build, "call") else SHADE_LIMIT
    share = perfect_crime_share(every, SCAPEGOAT_COOLDOWN / recovery, kill, seconds, limit)
    less = 100 * SHADE_SOAK * share
    # (PARSE10, RESEARCH117 A22) Sorrowshroud with no Helmet: the endless soak is a row, never the headline
    endless = (100 * SHADE_SOAK * perfect_crime_share(every, SCAPEGOAT_COOLDOWN / recovery, SHADES_UNHARMED, seconds,
                                                      limit) if unharmed_shades(build) else None)
    return ([models.line("1% less Damage taken from Hits", less, tag="PerfectCrime")] if less > 0 else []), [{
        "label": f"Perfect Crime's 20% to your Shades{ASTERISK}", "value": round(less / 100, 3), "confidence": "LOW",
        "basis": (f"{how}; Scapegoat makes a Shade on a landing Hit at most every {SCAPEGOAT_COOLDOWN / recovery:.2f} s, "
                  f"each living {'until killed' if seconds == float('inf') else f'{seconds:.1f} s'}: a Shade takes 20% of {share:.0%} of the boss's landing Hits, "
                  f"{less:.1f}% less Damage taken from Hits (given to PoB). The build's other Shades (Shroud, "
                  f"Bloodstalker, Into The Shadows) aren't counted here (an UNDERCOUNT). Rows: every Hit soaked 20.0%, "
                  f"none 0"
                  + (f" (Sorrowshroud, no Helmet: the headline reads the soak still draining the Shade's Life, "
                     f"RESEARCH117 A22 LOW-MEDIUM; rows, UNVERIFIED: a Shade that can't be damaged soaks without dying, "
                     f"{endless:.1f}% (kept out of the headline: an endless soak would OVERCOUNT); it soaks none, 0)"
                     if endless is not None else "")
                  + f". 1.0 PREVIEW (GGG's tree export 73854d1, node 1226){ASTERISK}"),
        "play": f"Stay near your Shades: the nearest takes a fifth of each Hit{ASTERISK}"}]


def stolen_sight_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(R10 NEWS4) Stolen Sight on a 1.0 tree (the 0.5 path's virtual Shadow scores it in shadow.shadow_model): the same
    lines while the build Blinds the boss (its Blinded box), else 0 with the reason."""
    from builder.preview import shadow
    from builder.search import models

    try:
        blinded = bool(((build.call("getConfig") or {}).get("input") or {}).get("conditionEnemyBlinded"))
    except Exception:  # (a stand-in build without the read)
        blinded = False
    mods = [models.line(text, 1.0, tag=INFILTRATOR) for text in shadow.STOLEN_SIGHT_LINES] if blinded else []
    return mods, [{"label": f"Stolen Sight{ASTERISK}", "value": "on" if blinded else 0, "confidence": "MEDIUM",
                   "basis": ("Stolen Sight: 20% more Accuracy and Evasion Rating and 30% increased Critical Hit Chance (the 1.0 "
                             "game files' popup) while a Blinded enemy is in your Presence; your Blind Magnitude "
                             "modifiers would raise them (not applied: an UNDERCOUNT): "
                             + ("the boss is Blinded by the build (its Blinded box): applied" if blinded else
                                "the build doesn't Blind the boss (its Blinded box off): 0")
                             + f"; 'Enemies Blinded by you have 30% reduced Critical Hit Chance' PoB's{ASTERISK}"),
                   "play": f"Blind the boss to keep Stolen Sight{ASTERISK}"}]


def forge_ward(armour: float, evasion: float, energy_shield: float, lower: bool = False) -> float:
    """Cadigan's Forge's maximum Runic Ward from the body armour's own values (FORGE_WARD_PER_5_*); `lower`: the row
    reading 'per 5 of the lower of Armour and Evasion'."""
    ae = min(armour, evasion) if lower else armour + evasion
    return FORGE_WARD_PER_5_AE * math.floor(max(0.0, ae) / 5) + FORGE_WARD_PER_5_ES * math.floor(max(0.0, energy_shield) / 5)


# (MISSING2 U15, 24 Dec 2026) "Chosen Skill has 100% increased Runic Ward Cost Efficiency and no Reservation"
# (infilitrator_stolen_kalguuran_skill_ward_cost_efficiency_+% 100 / _no_reservation 1, the same in game 27491293 and
# 27643583). The chosen skill is the allocated option's "Grants Skill: ..." line; PoB builds its group (at the level your
# character level gives) and the tool rates it as any granted skill: a candidate main skill, a pressed skill beside another
# main at the finish (Search.include_granted), Leylines / Remnants of Kalguur by their own models.
FORGE_EFFICIENCY = 100.0
FORGE_GRANT = re.compile(r"^Grants Skill: (?:Level \S+ )?(.+?)\s*$", re.I)


def forge_chosen(build: Any) -> str | None:
    """The skill chosen at Cadigan's Forge, by PoB's name for it, or None where no option (or no such group) is read."""
    try:
        lines = build.call("sourceLines")["lines"]
        chosen = next((m.group(1) for e in lines if CADIGANS_FORGE in str(e.get("source"))
                       and (m := FORGE_GRANT.match(str(e.get("text"))))), None)
        if chosen is None:
            return None
        return next((s["name"] for g in build.groups() for s in g.get("skills") or []
                     if str(s.get("name")).casefold() == chosen.casefold()), None)
    except Exception:  # noqa: BLE001 (a stand-in build without the reads)
        return None


def cadigans_forge_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(R10 NEWS4) Cadigan's Forge's maximum Runic Ward from the equipped body armour, given to PoB; (MISSING2 U15) its
    Chosen Skill's Runic Ward Cost Efficiency too (its Reservation: bridge.nodeGrantNoReservation)."""
    from builder.search import models

    chosen = forge_chosen(build)
    fields = ["ArmourOnBody Armour", "EvasionOnBody Armour", "EnergyShieldOnBody Armour"]
    try:
        got = {**build.call("stats", fields=fields), **stats}
    except Exception:  # (a stand-in build without the read)
        got = dict(stats)
    a, e, es = (models.number(got.get(f)) for f in fields)
    ward, low = forge_ward(a, e, es), forge_ward(a, e, es, lower=True)
    mods = [models.line("+1 to maximum Runic Ward", ward, tag=INFILTRATOR)] if ward > 0 else []
    if chosen is not None:
        mods.append(models.line("1% increased Runic Ward Cost Efficiency", FORGE_EFFICIENCY, skill=chosen, tag=INFILTRATOR))
    chosen_how = (f"Its Chosen Skill, {chosen}: 100% increased Runic Ward Cost Efficiency given to PoB (a Ward cost of 100 "
                  "is 50; a second copy of that skill you socket yourself reads it too), and no Reservation of its own"
                  if chosen is not None else
                  "Its Chosen Skill's 100% increased Runic Ward Cost Efficiency: not scored (no chosen option read: a GAP, an "
                  "UNDERCOUNT for a build using that skill)")
    return mods, [{"label": f"Cadigan's Forge's Runic Ward{ASTERISK}", "value": round(ward), "confidence": "LOW",
                   "basis": (f"the body armour's {a:,.0f} Armour + {e:,.0f} Evasion (+1 a 5) and {es:,.0f} Energy Shield "
                             f"(+2 a 5): +{ward:,.0f} maximum Runic Ward, given to PoB. Row: per 5 of the lower of "
                             f"Armour and Evasion +{low:,.0f} (UNVERIFIED which). {chosen_how}. "
                             f"1.0 PREVIEW (GGG's tree export 73854d1, node 15622){ASTERISK}"),
                   "play": f"Wear a body armour with high Armour, Evasion or Energy Shield for Cadigan's Forge's Runic "
                           f"Ward{ASTERISK}"}]


def extra_cooldown_uses(build: Any) -> int:
    """Expert Planning's +1 Cooldown Use (non-Instant skills: every trap skill here)."""
    return int(EXPERT_PLANNING in allocated(build))


# Hazards (AUDIT68 A67-50: not only traps). A skill is a Hazard skill when the game data says so: its gem's "hazard" tag
# or PoB's SkillType Hazard (PoB's gem dump: Brambleslam, Caltrops, Conductive Runes, Ice Shards, Spearfield, Trail of
# Caltrops and the Hazard supports), or models.HAZARD_SKILLS (MECHB31: the game files' is_hazard stat sets); KeywordPopups
# "Hazard": objects created in the world, destroyed when traversed by an enemy; 1.0.0 lines 590 / 1727 (Conductive
# Runes a Hazard in 1.0). (checked: PoB gems.json tags, PoB SkillType 203, KeywordPopups 415, 1.0.0 lines 590-594 /
# 1323-1324 / 1727; AUDIT68's search.) The 1.0 trap skills: every trap card on poe2db 1.0 carries the Hazard tag (re-read
# 9 Dec: Fire, Electrocution, Freezing, Null, Cluster, Concussive, Shrapnel Trap and Dart Traps; Fire Trap a Detonator
# too), so builder/preview/gems.json's trap rows carry PoB's Hazard skill type (Hazard supports link to them); the
# TrapTool test stays for a trap row without it. (RECHECK2 P3, the installed 1.0 files 27312575: ActiveSkillType
# 'Hazard' is on the 9 trap throws (Shrapnel, Poison, Fire, Concussive, Freezing, Electrocution, Null, Cluster, Weaver's
# Trap) and on Spearfield, Bonespear Field, Ice Shards, Fungal Terrain, Caltrops, Brambles' patch, Ruzhan's Gambit,
# Conductive Runes, Runemark and Chayula's Grasp; Dart Traps (release_darts) does NOT carry it: it is triggered by
# Hazards. models.HAZARD_SKILLS carries the ones PoB 0.5 lacks.)
# Rearm (1.0.0 lines 1323-1324: Rearm I 25%, Rearm II 35% chance to rearm after a trigger; 0.5's 20 / 30): one more
# detonation at that chance (a rearmed Hazard taken to rearm once: the lower reading; row: again and again, 1 / (1 - p)).
# (A67-51: the Rearm numbers and every other rearm source live in models.hazard_rearm)


def _gem(build: Any, name: str) -> dict:
    from builder.preview import gem_rows
    from builder.search.context import gem_named

    gem = gem_named(getattr(build, "ctx", None), name)
    row = next((r for r in gem_rows() if r.get("name") == name), {})
    return {**row, **gem, "model": row.get("model") or {}}


def is_hazard(build: Any, name: str) -> bool:
    """(A67-51) models.hazard_skill on the preview-merged gem row (one Hazard set for every reader)."""
    from builder.search import models

    return models.hazard_skill(_gem(build, name), name)


def rearm_chance(group: dict, name: str = "", texts: list[str] | None = None) -> float:
    """(A67-51) models.hazard_rearm: the build's rearm lines + the group's Rearm supports (1.0's numbers under 1.0)."""
    from builder.search import models

    return models.hazard_rearm(texts or [], group, name)


def recovery_ratio(build: Any, groups: list[dict]) -> tuple[float, str]:
    """(AUDIT68 A67-52) The build's GLOBAL Cooldown Recovery multiplier: PoB's own (bridge useRates' cooldownRecoveryMod,
    calcLib.mod over the skill's CooldownRecovery: INC and MORE) on every enabled cooldown skill the build has, the
    LOWEST taken: a global line reaches them all, a skill's local one (a support, its quality, a skill-only line) only
    raises its own, so the least of them is what a skill with no local line gets (Dart Traps, Izaro's Prototype's
    pulse). Before: one gem's preview-row base over its PoB cooldown (its local recovery and the stand-in's base gap in:
    an OVERCOUNT). No cooldown skill to read: 1.0 (an UNDERCOUNT with a global Cooldown Recovery line)."""
    from builder.search import models

    indices = [g["index"] for g in groups if g.get("enabled") is not False and g.get("index") is not None]
    rows = build.call("useRates", indices=indices)["rates"] if indices else []
    found = [(models.number(r.get("cooldownRecoveryMod")), r.get("name")) for r in rows
             if models.number(r.get("cooldown")) > 0 and models.number(r.get("cooldownRecoveryMod")) > 0]
    if not found:
        return 1.0, "no cooldown skill to read it from: 1.0 (an UNDERCOUNT with Cooldown Recovery)"
    mod, name = min(found)
    return mod, f"PoB's global Cooldown Recovery x{mod:.2f} (the least on the build's cooldown skills: {name})"

def darts_per_use(uses: float, detonations: float, darts_on_boss: int = DART_ON_BOSS, recovery: float = 1.0) -> float:
    """Darts hitting the boss a main-skill use: one Dart Traps trigger a Hazard detonation, capped by Dart Traps' own
    0.30 s cooldown sped by the build's recovery (6 stored uses, the 1.0 files; recovering one at a time: UNVERIFIED)."""
    if uses <= 0:
        return 0.0
    triggers = min(max(0.0, detonations), max(1.0, recovery) / DART_COOLDOWN)
    return darts_on_boss * triggers / uses


def izaro_factor(pulses: float, placed: float, seconds: float, limit: float | None = None) -> float:
    """Izaro's Prototype: detonations of a Hazard skill against its own (each Hazard once), with the totem's `pulses` a
    second detonating and rearming every Hazard lying within its 4 m (the totem taken as standing at the boss: LOW):
    the Hazards lying = min(the Limit, `placed` a second x their `seconds`), each set off every pulse while they last;
    at least the one detonation each gets without it (a Hazard whose duration PoB doesn't give: 1, the lower bound)."""
    if pulses <= 0 or placed <= 0 or seconds <= 0:
        return 1.0
    lying = placed * seconds if limit is None else min(float(limit), placed * seconds)
    return max(1.0, pulses * lying / placed)


def detonations(build: Any, main: Any, stats: dict) -> tuple[float, list[str], list[dict]]:
    """(Hazard detonations a second, how, groups) from the shared reader (models.hazard_sources, AUDIT68 A67-51: the
    Hazard set, the placing rates, rearm from every source): each skill's Hazards placed on the boss a second x (1 + its
    rearm), or Izaro's Prototype's pulses where the build has it and they give more (izaro_factor)."""
    from builder.search import models

    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    if "Duration" not in stats:
        stats = {**stats, "Duration": main_duration_limit(build, main)[0]}
    pulses = (recovery_ratio(build, groups)[0] / IZARO_PULSE
              if heist_option(build) == IZAROS_PROTOTYPE and izaro_use(build) is not None else 0.0)
    total, parts = 0.0, []
    for row in models.hazard_sources(build, main, stats, gem_of=lambda n: _gem(build, n)):
        rearm = row["rearm"]
        again = max(1 + rearm, izaro_factor(pulses, row["placed"], row["seconds"], row["limit"]))
        each = row["placed"] * again
        if each > 0:
            total += each
            parts.append(f"{row['name']} {each:.3f}/s" + (f" (x{again:.2f} " + (
                "Izaro's pulses" if again > 1 + rearm else "Rearm") + ")" if again > 1 else ""))
    return total, parts, groups


def main_duration_limit(build: Any, main: Any) -> tuple[float, float | None]:
    """(the main Hazard skill's Hazard duration s from PoB, 0 if none; its Limit from models.HAZARD_LAYOUTS or None)."""
    from builder.search import models

    try:
        seconds = models.number(build.call("stats", fields=["Duration"]).get("Duration"))
    except Exception:
        seconds = 0.0
    layout = models.HAZARD_LAYOUTS.get(main.name)
    return seconds, (layout[2] if layout else None)


def izaro_use(build: Any) -> tuple[float, float, str] | None:
    """(AUDIT68 A67-55) (casts a second, seconds a cast, how) of Izaro's Prototype as the build uses it: a pressed skill;
    (AUDIT69 A67-62) USED while The Grand Heist's option is held on the virtual Infiltrator (shadow.granted_buttons puts
    its button on the cap: no PoB group exists, the 1.0 skill isn't in PoB's gem data), or as an enabled skill in the
    build's groups (a 1.0 PoB); kept up = one cast a Totem duration (conditions.skill_use_rate on its row: once per its
    duration; no row: 1 / 10 s); its cast time PoB's, else IZARO_CAST_FALLBACK (LOW). None: not used."""
    from builder.preview import shadow
    from builder.search import conditions, models

    group = next((g for g in build.call("groups")["groups"] if g.get("enabled") is not False
                  and any(x.get("name") == IZAROS_PROTOTYPE and x.get("enabled", True) for x in g.get("gems") or [])),
                 None)
    if group is None and IZAROS_PROTOTYPE not in shadow.granted_buttons(build):
        return None
    row = None if group is None else next((r for r in build.call("useRates", indices=[group["index"]])["rates"]
                                           if r.get("name") == IZAROS_PROTOTYPE), None)
    rate, how = (conditions.skill_use_rate(row, models.press_choices(build))[:2] if row else
                 (1 / IZARO_TOTEM_SECONDS, f"one cast a {IZARO_TOTEM_SECONDS:g} s Totem duration"))
    cast = models.number((row or {}).get("castTime"))
    return rate, cast or IZARO_CAST_FALLBACK, how + ("" if cast else f"; its cast {IZARO_CAST_FALLBACK:g} s (unpublished: LOW)")


def izaro_time_mod(build: Any, main: Any) -> tuple[list[dict], float]:
    """(A67-55) (the player-time charge of keeping Izaro's Prototype up, as a DPS MORE on the main skill with the time
    ledger's PLAYER_TIME_KEY, the share of time)."""
    from builder.search import models

    use = izaro_use(build)
    if use is None:
        return [], 0.0
    share = min(1.0, use[0] * use[1])
    return ([{**models.raw_mod("DPS", "MORE", -100.0 * share, main.name),
              models.PLAYER_TIME_KEY: "Izaro's Prototype's casts"}] if share > 0 else []), share


def izaro_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) Izaro's Prototype on a main Hazard skill's own hits: x izaro_factor over its Rearm (PoB's)."""
    from builder.search import models

    label = f"Izaro's Prototype (The Grand Heist, Infiltrator){ASTERISK}"
    if izaro_use(build) is None:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": (f"The Grand Heist's Izaro's Prototype is taken but the build doesn't use the skill (a "
                               f"pressed Totem: not among its skills): 0. Row: used, one cast a 10 s Totem{ASTERISK}")}]
    time_mods, share = izaro_time_mod(build, main)
    charged = (f"; its casts take {share:.1%} of your time (one a {IZARO_TOTEM_SECONDS:g} s Totem, charged to the "
               f"main skill: the time ledger's)")
    if not is_hazard(build, main.name):
        return time_mods, [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": (f"{main.name} isn't a Hazard skill: the pulses detonate the build's Hazards (their Dart "
                               f"Traps counted with The Lord's Labyrinth), not its hits{charged}{ASTERISK}")}]
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    recovery, rec_how = recovery_ratio(build, groups)
    pulses = recovery / IZARO_PULSE
    rate = models.number(models.at_main_share(stats).get("Speed"))
    per, _ = models.hazards_on_boss(main, stats)
    seconds, limit = main_duration_limit(build, main)
    try:
        texts = [e.get("text") for e in build.call("sourceLines")["lines"]]
    except Exception:  # (a stand-in build without the read)
        texts = []
    rearm = next((rearm_chance(g, main.name, texts) for g in groups if g.get("index") == main.group), 0.0)
    factor = izaro_factor(pulses, rate * per, seconds, limit)
    # (NEWD4) the totem holds the Hazards in stasis (enemies can't trigger them), so every detonation is a pulse's, at
    # 30% less: best judgment that "Detonated" means the pulse's detonations (RE-CHECK at 1.0)
    dealt = factor * (1 - IZARO_DETONATED_LESS)
    more = max(dealt, 1 + rearm) / (1 + rearm) - 1
    basis = (f"the totem pulses every {IZARO_PULSE / max(recovery, 1e-9):.2f} s ({IZARO_PULSE:g} s / {recovery:.2f} "
             f"recovery: {rec_how}), detonating and rearming every Hazard within 4 m (the totem taken as kept up at the "
             f"boss: LOW){charged}; ")
    if seconds <= 0:
        return time_mods, [{"label": label, "value": 0, "confidence": "LOW",
                     "basis": basis + (f"PoB gives {main.name}'s Hazards no duration, so each is taken to detonate once, "
                                       f"as without it (the lower bound; an UNDERCOUNT: each lasting d s detonates "
                                       f"{pulses:.2f} x d times; RE-CHECK at 1.0){ASTERISK}")}]
    if more <= 0:
        return time_mods, [{"label": label, "value": 0, "confidence": "LOW",
                     "basis": basis + f"{main.name}'s Rearm already gives as much (the pulses' x{factor:.2f} detonations at "
                                       f"{IZARO_DETONATED_LESS:.0%} less damage: x{dealt:.2f}){ASTERISK}"}]
    return ([models.raw_mod("DPS", "MORE", 100 * more, main.name)] + time_mods,
            [{"label": label, "value": f"x{(1 + more) * (1 - share):.2f}", "confidence": "LOW",
              "basis": basis + (f"{main.name}'s {rate * per:.2f} Hazards a second on the boss, each lasting "
                                f"{seconds:.2f} s" + (f" (Limit {limit:g})" if limit else "") +
                                f": x{factor:.2f} detonations at {IZARO_DETONATED_LESS:.0%} less damage each (x{dealt:.2f}), "
                                f"over its Rearm's x{1 + rearm:.2f}; net of its casts "
                                f"x{(1 + more) * (1 - share):.2f}. Row: without it x1. Best judgment, "
                                f"RE-CHECK at 1.0{ASTERISK}"),
              "play": (f"Raise Izaro's Prototype at the boss and keep {main.name}'s Hazards inside its 4 m: each "
                       f"pulse sets them all off and rearms them{ASTERISK}")}])


def _rate(build: Any, g: dict, name: str) -> float:
    from builder.search import conditions, models

    row = next((r for r in build.call("useRates", indices=[g["index"]])["rates"] if r.get("name") == name), None)
    if not row:
        return 0.0
    return (models.number(row.get("speed")) if row.get("triggered") else
            conditions.skill_use_rate(row, models.press_choices(build))[0])


def _detonators(build: Any, main: Any) -> tuple[float, float, list[str]]:
    """(the build's Detonator uses a second (PoB's Detonator type), Leave No Trace's added ones (non-Persistent Area Fire
    skills), how), every enabled gem but the main itself, each at its own rate."""
    from builder.search import conditions

    base, extra, parts = 0.0, 0.0, []
    for g in build.call("groups")["groups"]:
        if g.get("enabled") is False:
            continue
        for gem in g.get("gems") or []:
            # (AUDIT68 NIT: a Fire area skill in the main's own group is read too; only the main itself is left out)
            if not gem.get("enabled", True) or (g.get("index") == main.group and gem.get("name") == main.name):
                continue
            types = set(_gem(build, gem.get("name")).get("skillTypes") or [])
            if conditions.DETONATOR in types:
                r = _rate(build, g, gem.get("name"))
                base += r
                parts.append(f"{gem.get('name')} {r:.2f}/s (a Detonator)")
            elif {"Area", "Fire"} <= types and "Persistent" not in types:
                r = _rate(build, g, gem.get("name"))
                extra += r
                parts.append(f"{gem.get('name')} {r:.2f}/s (a Detonator by Leave No Trace)")
    return base, extra, parts


def grenade_set_off_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) Leave No Trace on a grenade main: each grenade waits its fuse (PoB's DetonationTime) and a Detonator
    use in that wait sets it off (the wait uniform, as models.grenade_fuse_share: min(1, Detonations x fuse)); those
    deal 20% more. Best judgment (RE-CHECK at 1.0): Detonator skills set grenades off (1.0's 'detonated' wording, lines
    926 / 1760); the earlier set-off's effect on the boss still being in the blast is the fuse model's, not re-read."""
    from builder.search import models

    label = f"Leave No Trace (Infiltrator){ASTERISK}"
    base, extra, parts = _detonators(build, main)
    fuse = models.number(stats.get("DetonationTime")) or models.number(
        build.call("stats", fields=["DetonationTime"]).get("DetonationTime"))
    early = min(1.0, (base + extra) * fuse) if fuse > 0 else 0.0
    if early <= 0:
        return [], [{"label": label, "value": 0, "confidence": "LOW",
                     "basis": (f"nothing sets {main.name}'s grenades off before their fuse ("
                               f"{'; '.join(parts) or 'no Detonator and no non-Persistent Area Fire skill beside it'}"
                               f"{'' if fuse > 0 else '; no fuse read'}): 0{ASTERISK}"),
                     "play": (f"Use a Fire area skill beside {main.name}: with Leave No Trace it sets the grenades off, "
                              f"and they deal 20% more{ASTERISK}")}]
    more = DETONATED_MORE / 100 * early
    return ([models.raw_mod("DPS", "MORE", 100 * more, main.name)],
            [{"label": label, "value": f"x{1 + more:.2f}", "confidence": "LOW",
              "basis": (f"{main.name}'s grenades wait {fuse:.2f} s; {'; '.join(parts)}: {early:.0%} set off by a "
                        f"Detonator first (the wait uniform), each x1.2: x{1 + more:.2f}. Best judgment: Detonators "
                        f"set grenades off (RE-CHECK at 1.0){ASTERISK}"),
              "play": f"Keep a Fire area skill going beside {main.name} to set its grenades off{ASTERISK}"}])


def leave_no_trace_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) Leave No Trace on a main skill with a part Detonators set off (models.DETONATED_SETS): its set-off
    share with the build's Detonators + its non-Persistent Area Fire skills (any group, the main itself left out; each at
    its own rate), that part x 1.2, against the set-off share with the Detonators alone (what the existing model scores);
    a grenade main: grenade_set_off_model."""
    from builder.search import models

    label = f"Leave No Trace (Infiltrator){ASTERISK}"
    if main.name not in models.DETONATED_SETS and "Grenade" in (_gem(build, main.name).get("skillTypes") or []):
        return grenade_set_off_model(build, main, stats)
    if main.name not in models.DETONATED_SETS:
        return [], [{"label": label, "value": 0, "confidence": "LOW",
                     "basis": (f"{main.name} has no part a Detonator sets off (models.DETONATED_SETS: spears, bolts, "
                               f"spikes, Gas Grenade's cloud; grenades): 0{ASTERISK}")}]
    plain_labels, det_label = models.DETONATED_SETS[main.name][:2]
    base, extra, parts = _detonators(build, main)
    uses = models.number(models.at_main_share(stats).get("Speed"))
    s_base = models.detonated_share(main.name, uses, base)
    s_all = models.detonated_share(main.name, uses, base + extra)
    skills = next((g.get("skills") or [] for g in build.call("groups")["groups"] if g.get("index") == main.group), [])
    pos = next((n for n, x in enumerate(skills, 1) if x.get("name") == main.name), 1)
    sets = build.call("setRates", index=main.group, active=pos).get("sets") or []
    dps = {x.get("label"): models.number(x.get("TotalDPS")) for x in sets}
    plain = max((dps.get(k, 0.0) for k in plain_labels), default=0.0)
    det = dps.get(det_label, 0.0)
    now = plain + s_base * det
    if s_all <= 0 or det <= 0 or now <= 0:
        return [], [{"label": label, "value": 0, "confidence": "LOW",
                     "basis": (f"nothing sets off {main.name}'s {det_label} ({'; '.join(parts) or 'no Detonator and no '
                               'non-Persistent Area Fire skill beside it'}): 0. Row: a Fire area skill beside it "
                               f"(Fire Trap, Fireball ...) is a Detonator with this node{ASTERISK}"),
                     "play": (f"Use a Fire area skill beside {main.name} to set off its {det_label}: it's a Detonator "
                              f"with Leave No Trace, and what it sets off deals 20% more{ASTERISK}")}]
    more = (plain + s_all * det * (1 + DETONATED_MORE / 100)) / now - 1
    return ([models.raw_mod("DPS", "MORE", 100 * more, main.name)],
            [{"label": label, "value": f"x{1 + more:.2f}", "confidence": "LOW",
              "basis": (f"{main.name}'s {det_label} set off by {'; '.join(parts)}: {s_all:.0%} of it a use (Detonators "
                        f"alone {s_base:.0%}), x{1 + DETONATED_MORE / 100:g} (official, R103-2): {plain:.0f} + "
                        f"{s_all:.2f} x {det:.0f} x 1.2 over {now:.0f} = x{1 + more:.2f}. Best judgment: 'detonated by "
                        f"Detonators' read as the parts Detonator skills set off (RE-CHECK at 1.0){ASTERISK}"),
              "play": (f"Keep a Fire area skill beside {main.name} setting off its {det_label}{ASTERISK}")}])


# (AUDIT68 on 88d29a282: PoB's Impale damage already holds the boss's GENERIC damage taken, so the Chaos path takes only
# the Chaos-specific one; before, a generic damage-taken debuff counted twice on that part)
# (AUDIT69 A67-66) PoB's Impale damage also holds the boss's PhysicalDamageTaken (a Physical-taken debuff): divided out
# of the part that becomes Chaos ("phys"), so it doesn't stay on Chaos damage
SPECTRAL_TAKEN_KINDS = {"hit": {"names": ["ChaosDamageTaken"],
                               "flags": ["Hit", "Area", "Attack"], "keywords": ["Hit", "Attack"]},
                        "phys": {"names": ["PhysicalDamageTaken"],
                                 "flags": ["Hit", "Attack"], "keywords": ["Hit", "Attack"]}}


def chaos_against_physical(chaos_resist: float, taken: float, armour: float, hit: float) -> tuple[float, float]:
    """(A67-54, R101-56: 'unscalable' blocks the dealer's modifiers only) (the boss's multiplier on a Chaos hit: (1 -
    its Chaos resistance) x its damage taken; the share of a Physical hit its Armour lets through: 1 - A / (A + 10 x
    hit), PoB's Armour formula, as the Plague Bearer nova reads it)."""
    chaos = max(0.0, 1 - chaos_resist / 100) * (taken or 1.0)
    physical = 1 - armour / (armour + 10 * hit) if armour > 0 and hit > 0 else 1.0
    return chaos, max(physical, 1e-6)


def neurotoxin_uptime(chaos_per_second: float, threshold: float) -> float:
    """Neurotoxin's share of the fight on the boss from the build's own Chaos: 1% a second per 5% of the boss's Ailment
    Threshold dealt as Chaos a second, so 100% in 5 x threshold / Chaos s, then 5 s Immobilised, then 12 s immune."""
    if chaos_per_second <= 0 or threshold <= 0:
        return 0.0
    build_up = 5 * threshold / chaos_per_second
    return NEUROTOXIN_SECONDS / (build_up + NEUROTOXIN_SECONDS + NEUROTOXIN_IMMUNE)


def spectral_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) Maligaro's Workshop's Spectral Impale and Neurotoxin on the main skill's own Impales
    (models.impale_model), with Maligaro's Perfection's one more Impale Extracted a hit where the build has it.
    (AUDIT68 A67-54) The Extracted part (now Chaos) and the explosion take the boss's Chaos resistance and damage taken
    (R101-56), against the Physical part as PoB mitigated it (its Armour at the hit's own ratio); Neurotoxin's uptime
    from the build's own build-up against the boss's Ailment Threshold (PoB's EnemyAilmentThreshold)."""
    from builder.search import models

    label = f"Spectral Impale (Maligaro's Workshop, Infiltrator){ASTERISK}"
    row = build.call("stats", fields=[*models.IMPALE_FIELDS, "EnemyAilmentThreshold"])
    impale, how = models.impale_model(row)
    if impale <= 0:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": (f"{main.name} Extracts no Impales of its own ({how or 'no Impale chance'}): 0. Row: an "
                               f"Impale source (the Impale support, Bonestorm ...){ASTERISK}")}]
    scale, said = 1.0, ""
    if heist_option(build) == MALIGAROS_PERFECTION:
        part = models.impale_parts(row)
        taken = min(part["inflict"], part["extract"])
        more_taken = min(part["inflict"], 2 * part["extract"])  # (each Extracting hit takes two)
        scale = more_taken / taken if taken > 0 else 1.0
        said = f"; Maligaro's Perfection's extra Extraction x{scale:.2f} (two Impales an Extracting hit, the Impales inflicted the cap)"
    config = (build.call("getConfig") or {}).get("input") or {}
    got = build.call("enemyTaken", kinds=SPECTRAL_TAKEN_KINDS) or {}
    taken_mult = models.number(got.get("hit")) if got.get("found") else 1.0
    phys_taken = (models.number(got.get("phys")) or 1.0) if got.get("found") else 1.0
    hit = models.number(row.get("PhysicalHitAverage") or row.get("MainHand.PhysicalHitAverage"))
    chaos, physical = chaos_against_physical(models.number(config.get("enemyChaosResist")), taken_mult,
                                             models.number(config.get("enemyArmour")), hit)
    physical = physical * phys_taken  # (A67-66: the Physical-taken PoB put in the Impale comes off with the Armour)
    spectral = impale * scale / physical * chaos  # (the Extracted part, now Chaos)
    explosion = SPECTRAL_EXPLOSION * spectral
    uptime = neurotoxin_uptime(spectral + explosion, models.number(row.get("EnemyAilmentThreshold")))
    best = NEUROTOXIN_SECONDS / (NEUROTOXIN_SECONDS + NEUROTOXIN_IMMUNE)
    total = models.number(row.get("TotalDPS"))

    def k_of(up: float, chaos_m: float = chaos, phys: float = physical) -> float:
        part = impale * scale / phys * chaos_m
        added = part * (1 + SPECTRAL_EXPLOSION) * (1 + NEUROTOXIN_TAKEN * up) - impale
        return added / (total + impale) if total + impale > 0 else 0.0
    k = k_of(uptime)
    return ([models.raw_mod("DPS", "MORE", 100 * k, main.name)],
            [{"label": label, "value": f"x{1 + k:.2f}", "confidence": "LOW",
              "basis": (f"{main.name}'s Impales {impale:.0f} DPS ({how}){said}: Extracted as Chaos and exploding for 60% "
                        f"of the stored damage, both through the boss's Chaos resistance and damage taken (x{chaos:.2f}; "
                        f"R101-56: 'unscalable' blocks your modifiers only) against the Physical part's x{physical:.2f} "
                        f"after Armour and its Physical damage taken; Neurotoxin's 20% increased Chaos taken up {uptime:.0%} of the fight (its build-up "
                        f"from that Chaos against the boss's Ailment Threshold, then 5 s held, 12 s immune). Rows: the "
                        f"best case ({best:.0%} up) x{1 + k_of(best):.2f}; no mitigation x{1 + k_of(uptime, 1.0, 1.0):.2f}; "
                        f"Neurotoxin 0 x{1 + k_of(0.0):.2f} (RESEARCH103 R103-7, MEDIUM: a boss IS Immobilised by it, its popup has "
                        f"no boss exception; RE-CHECK at 1.0){ASTERISK}")}])


def dart_pct(build: Any) -> tuple[float, int]:
    """(Dart Traps' Attack Damage %, the level) at the level The Lord's Labyrinth grants them."""
    from builder.search.granted_level import granted_skill_level

    level = granted_skill_level(int(getattr(getattr(build, "ctx", None), "level", 0) or 0))
    return round(DART_MULT[min(max(level, 1), len(DART_MULT)) - 1] * 100, 2), level


def labyrinth_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods on the main skill, notes) for The Lord's Labyrinth's Dart Traps (see above)."""
    from builder.search import models

    label = f"The Lord's Labyrinth's Dart Traps (Infiltrator){ASTERISK}"
    gem = _gem(build, main.name)
    if "Attack" not in (gem.get("skillTypes") or []):
        return [], [{"label": label, "value": 0, "confidence": "LOW",
                     "basis": (f"Dart Traps are Attacks scored against the main skill's own Attack Damage; {main.name} "
                               f"isn't an Attack: 0 (row: an Attack main with the build's Hazards){ASTERISK}")}]
    own = models.number(gem["model"].get("damage_pct")) or 100 * models.number(
        build.call("stats", fields=["LedgerBaseMultiplier"]).get("LedgerBaseMultiplier"))
    uses = models.number(models.at_main_share(stats).get("Speed"))
    total, parts, groups = detonations(build, main, stats)
    recovery, rec_how = recovery_ratio(build, groups)
    darts = darts_per_use(uses, total, recovery=recovery)
    from builder.search import missing10  # (U62: the darts Maim the boss; conditions reads the share a resolve behind)

    build.dart_maim, maim_mods = missing10.dart_maim(
        darts * uses * min(models.number(stats.get("HitChance")) or 100.0, 100.0) / 100, missing10.dart_quality(build))
    pct, dart_level = dart_pct(build)
    k = darts * pct / own if own > 0 else 0.0
    if k <= 0:
        return [], [{"label": label, "value": 0, "confidence": "LOW",
                     "basis": (f"Dart Traps fire when one of the build's Hazards detonates, and {main.name}'s build "
                               f"uses no Hazard skill (traps, Caltrops, Spearfield, Conductive Runes, Ice Shards, "
                               f"Brambles ...): 0. Row: a Hazard skill beside it fires them{ASTERISK}"),
                     "play": (f"Add a Hazard skill (a trap, Caltrops, Spearfield ...) beside {main.name}: each "
                              f"detonation fires Dart Traps{ASTERISK}")}]
    every = darts_per_use(uses, total, DART_PROJECTILES, recovery) * pct / own
    return ([models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * k, main.name), 1 + darts), *maim_mods],
            [{"label": label, "value": f"x{1 + k:.2f}", "confidence": "LOW",
              "basis": (f"each detonation of the build's Hazards ({'; '.join(parts)}: {total:.3f}/s) Triggers Dart "
                        f"Traps, at most {recovery / DART_COOLDOWN:.2f} a second (its {DART_COOLDOWN:g} s cooldown x {recovery:.2f} "
                        f"recovery: {rec_how}): {darts:.2f} dart(s) on the boss a {main.name} use, one of its 4 (the "
                        f"Projectile group rule), each {pct:g}% (granted at level {dart_level}) against {main.name}'s {own:g}% (the same weapon and "
                        f"modifiers taken to apply, LOW): x{1 + k:.2f}. Rows: all 4 darts x{1 + every:.2f}; a side "
                        f"Hazard skill's use taken to set off one Hazard on the boss (a lower bound); its Poison not "
                        f"counted (an UNDERCOUNT). {build.dart_maim[1] if build.dart_maim else ''}. Official node text (RESEARCH103); RE-CHECK at "
                        f"1.0{ASTERISK}"),
              "play": (f"Keep the boss on your Hazards ({', '.join(p.split(' ')[0] for p in parts)}): each detonation "
                       f"fires Dart Traps around it{ASTERISK}")}])


def infiltrator_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the build's Infiltrator nodes: Dart Traps, and a note naming what isn't scored."""
    if getattr(build, "dart_maim", None):  # (MISSING10 U62: labyrinth_model sets it again below)
        build.dart_maim = None
    if main is None:
        return [], []
    have = allocated(build)
    if not have:
        return [], []
    mods, notes = [], []
    for node, model in ((LORDS_LABYRINTH, labyrinth_model), (LEAVE_NO_TRACE, leave_no_trace_model),
                        (MALIGAROS_WORKSHOP, spectral_model)):
        if node in have:
            m, n = model(build, main, stats)
            mods, notes = mods + m, notes + n
    from builder.preview import shadow

    virtual = shadow.is_shadow(build)
    for node, model in ((PERFECT_CRIME, perfect_crime_model), (CADIGANS_FORGE, cadigans_forge_model),
                        (STOLEN_SIGHT, stolen_sight_model)):
        if node in have and not (virtual and node == STOLEN_SIGHT):  # (the virtual Shadow scores Stolen Sight itself)
            m, n = model(build, main, stats)
            mods, notes = mods + m, notes + n
    option = heist_option(build)
    if option == IZAROS_PROTOTYPE:
        m, n = izaro_model(build, main, stats)
        mods, notes = mods + m, notes + n
    elif option == MALIGAROS_PERFECTION and MALIGAROS_WORKSHOP not in have:
        notes.append({"label": f"Maligaro's Perfection (The Grand Heist){ASTERISK}", "value": 0, "confidence": "LOW",
                      "basis": (f"its extra Impale Extracted a hit is scored with Maligaro's Workshop's Spectral Impale "
                                f"only (an UNDERCOUNT without it); Maligaro's Extraction: scored where it is a skill of "
                                f"the build, its level rising with the arm's item level (the level rows){ASTERISK}")})
    elif option == CADIGANS_MASTERWORK:
        notes += masterwork_rows(build, stats)  # (MISSING1 U43: an average, no part of the score)
    # (ITEMS27; AUDIT106 A67-443: after the chain, so it never cuts the Cadigan's branch off)
    if option == MALIGAROS_PERFECTION or getattr(main, "name", None) == MALIGAROS_EXTRACTION:
        notes += maligaro_level_rows(build, main)
    unscored = [n for n in NOT_SCORED if n in have]
    if unscored:
        notes.append({"label": f"Infiltrator nodes not scored{ASTERISK}", "value": 0, "confidence": "LOW",
                      "basis": (f"{', '.join(unscored)}: defence or parts with no parseable line (infiltrator.json "
                                f"says what each would do; Perfect Crime's Scapegoat Shades and Stolen Sight's more "
                                f"Accuracy: UNDERCOUNTS). Official text (RESEARCH103): RE-CHECK at the 11 Dec "
                                f"PassiveSkills{ASTERISK}")})
    return mods, notes
