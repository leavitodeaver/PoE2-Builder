"""1.0 preview skills' parts beyond their main hit (PREVIEW4; every number '1.0 preview, subject to change'). poe2db pages read
24 Nov 2026 (gems.json's sources):
- Earthrend: the fissure triggers a Buried Blade at its end, whose eruption (66%, the gem's own 66%) hits once: a second
  hit a use when the fissure ends at the boss (LOW). Its Blades (8 s, Limit 10) feed Galvanising Blades (supports.py).
- Blade of Night: every hit Engulfs the target in Darkness (6 s), which explodes for 94% when the target dies or is
  Immobilised. On a boss that is never killed mid-fight, the explosions are the build's own Immobilises: Freeze,
  Electrocute, Pin and Heavy Stun from the main skill (models.immobilise_rate, MECH-A's buildup rates). No Immobilise:
  0, said. Scored against Blade of Night's own 144% (the same modifiers taken to apply, LOW).
- Shadow Assault: three strikes; the Final Strike makes a Shade that dashes (Shade Dash 177%), and the other Shades
  teleport to the target and repeat the dash. A use is read as one strike, so a Final Strike every third use (LOW:
  PoB scores the gem as one hit a use; RESEARCH65 R65-18 reads the text as three strikes a use: a row, until a video
  shows which); Shades alive from that cadence (stealth.shades_alive: 6 s, the build's
  Shade Limit, stealth.shade_limit: 3 plus its "+N to Shade Limit" lines); each dash
  scored against Shadow Assault's 78% (LOW: the Shade's dash taken at its full 177%, no 50% less: the Ambush rule's
  "50% less" is for Shades repeating your Ambush, not their own dash, UNVERIFIED).
No flat rates: each from the main skill's own uses (PoB's Speed at its main share) and the build's own Immobilises.
The ratios here (94 / 144, 177 / 78, 66 / 66) are two parts of one gem shown at the same level, so they hold at any gem
level if both parts scale alike (LOW); the bridge's LedgerBaseMultiplier (PREVIEW5) would change nothing here and is used
only where the second part is another gem's (supports.py's giant sword).
"""

from __future__ import annotations

from typing import Any

from builder.preview import ASTERISK

FIELDS = ["AverageHit", "MainHand.AverageHit", "Speed", "HitChance", "LedgerBaseMultiplier", "LifeCost",
          "AreaOfEffectRadius", "TotalDPS", "CritChance", "CritMultiplier",  # (R10 NEWD1: the Master at Arms' Karui line and Blackguard Blades; NEWD2: new_nodes)
          "IgniteChancePerHit"]  # (MECHR42, A67-447: mechr1.ignite_spread_model's Ignited share)
ENGULF_PCT, BLADE_OF_NIGHT_PCT = 94.0, 144.0  # (the preview cards' fixed pair; GEMR39: only when no gem level is read)
# (GEMR39, the manager 19 Dec 20:18; an OVERCOUNT at every level) Blade of Night's Grasp of Darkness follows Blade of
# Night's gem level: overlay act_dex.lua BladeOfNightPlayer baseMultiplier (level 9 has none: 1.0) and its own
# EngulfedInDarknessPlayer (duplicity.GRASP_MULT, the same table Duplicity's uses); poe2db Blade_of_Night agrees (Blade of
# Night 100% / 141% / 172% at 9 / 16 / 20; EngulfedInDarknessPlayer 48% / 76% / 102%). The fixed 94 / 144 = 0.653 read
# x1.10 at gem 20 (102 / 172 = 0.593) and x1.36 at gem 9 (0.48). The explosion is scaled against the main hit by
# grasp(L) / Blade of Night(L) at its gem level L.
BLADE_OF_NIGHT_MULT = (0.55, 0.6, 0.67, 0.73, 0.78, 0.84, 0.9, 0.96, 1.0, 1.05, 1.11, 1.16, 1.22, 1.28, 1.34, 1.41, 1.48,
                       1.56, 1.63, 1.72, 1.8, 1.89, 1.99, 2.09, 2.19, 2.3, 2.41, 2.53, 2.66, 2.79, 2.93, 3.08, 3.23,
                       3.4, 3.57, 3.74, 3.93, 4.13, 4.33, 4.55)


def blade_of_night_engulf(level: float) -> tuple[float, float, str]:
    """(GEMR39) (Grasp of Darkness %, Blade of Night's own %, how) at Blade of Night's gem level; none read: the cards'
    94% / 144%."""
    from builder.preview import duplicity as dup

    if not level or level <= 0:
        return ENGULF_PCT, BLADE_OF_NIGHT_PCT, f"{ENGULF_PCT:g}% against {BLADE_OF_NIGHT_PCT:g}% (no gem level read)"
    lvl = min(max(int(round(level)), 1), len(BLADE_OF_NIGHT_MULT))
    grasp, own = dup.GRASP_MULT[lvl - 1] * 100, BLADE_OF_NIGHT_MULT[lvl - 1] * 100
    return grasp, own, f"{grasp:g}% against Blade of Night's {own:g}% at gem level {lvl} (the 1.0 data)"
DASH_PCT, SHADOW_ASSAULT_PCT = 177.0, 78.0
# (MECHR15, the manager 17 Dec 02:37 row 3; an OVERCOUNT ~x8.8 in Full DPS) Over the 1.0 overlay the Shadow Assault gem
# also grants its Shade's dash as a hidden active skill in the same group (act_dex ShadowAssaultShadeStabPlayer "Shade
# Dash", hidden = true, 281% at gem 20 against Shadow Assault's 125%). PoB scores it as if YOU attacked with it: real PoB
# POE2T31225 (scratch/mechr15/p31225.json, a Dagger skeleton with +300% Attack Speed / added Physical): FullDPS 2,852.6 =
# Strikes 117.3 + Shade Dash 2,735.4 at 4.36 attacks a second, and the search's Full DPS score was 3,086 (that plus this
# model's 233 dashes). The dash happens only through the Shade a Final Strike makes ("the Final Strike creating a Shade
# that dashes", the 1.0 description), which this model counts. So its Full DPS entry is scaled to 0 (the note's
# "full_dps") and it is never the calculated skill (gems.Gems.never_sets, HELPER_SKILLS).
# Shadow Extraction's hidden "Backstab" (ShadowExtractionBackstabPlayer, hidden = true) the same way: "Hitting an enemy
# that is Engulfed in Darkness Consumes the Debuff, manifesting a Shade that backstabs the enemy" (1.0 description), which
# this module's Shadow Extraction branch counts (backstab_share); POE2T31227: FullDPS 3,204 = Backstab 3,039 (scored as
# your own attack, no Engulf needed) + Shadow Extraction 165 (~x9.7).
HELPER_SKILLS = {"Shade Dash": "Shadow Assault",  # (a hidden helper skill: the skill whose model counts it)
                 "Backstab": "Shadow Extraction",
                 "Floating Sword Projectile": "Seething Metal",  # (preview.buried.seething_model, POE2T31233)
                 "Grasp of Darkness": "Blade of Night",
                 # (MECHR25, RESEARCH124 U4: Viper Strike's InbuiltTrigger burst, only on a dash or an Ambush-Empowered
                 # attack; mechr1.virulent_burst_note counts it for the main, a side group's entry 0: an UNDERCOUNT where
                 # a side Viper Strike dashes or Ambushes, named)
                 # (MECHR64, an OVERCOUNT: POE2T37151, Intimidate ticked, 50.98 -> 82.33 DPS) PoB scores the triggered
                 # Shockwave nonstop; intimidate.py counts the Empowered attacks' (2 a Warcry at the boss's 20 Power)
                 "Shockwave": "Intimidate",
                 # (MECHR64, an OVERCOUNT: POE2T37152, 98.36 -> 141.74 DPS) the support's hidden blast, nonstop in PoB;
                 # supports.py counts one a Shade that dies
                 "Shade Explosion": "Volatile Shades",
                 "Virulent Burst": "Viper Strike"}  # (its Engulf note, POE2T31233; Duplicity / Null Trap: see GRASP_MAKERS)
SEETHING_HELPER = "Floating Sword Projectile"  # (seething_model handles it in any group)
GRASP = "Grasp of Darkness"  # (1.0 EngulfedInDarknessPlayer, hidden; granted by these gems)
GRASP_MAKERS = ("Blade of Night", "Duplicity", "Null Trap",
                "Engulf in Darkness")  # (A67-403: the dagger mod ConquerorsDaggerEngulfInDarknessChaosSkills1's item skill,
# "Trigger Engulf In Darkness on Hit with Chaos Skills": PoB's gem "Engulf in Darkness", EngulfedInDarknessFromHitWithChaosSkillsPlayer,
# its skill "Grasp of Darkness" with the same explode-on-kill / Immobilise / Consume text, 1.0 overlay game-27434897)
ERUPTION_PCT, EARTHREND_PCT = 66.0, 66.0
# (RECHECK2 P3, 11 Dec: installed 1.0 build 27312575) GrantedEffectStatSetsPerLevel ShadowExtractionPlayer's damage
# multiplier: L1 60%, L10 115%, L11 121%, L20 187%; ShadowExtractionBackstabPlayer: L1 90%, L10 172%, L11 181%, L20 281%.
# The Backstab over the hit is 1.50 at every level 1-20 (90/60, 172/115, 181/121, 281/187), and only that ratio is used
# (each is scored against PoB's own Shadow Extraction hit): both at L11, the level poe2db's 122% / 177% sat near. Was
# 177 / 122 = 1.45 (the two read at different levels): an UNDERCOUNT of 3%.
SHADOW_EXTRACTION, EXTRACTION_PCT, EXTRACTION_HITS = "Shadow Extraction", 121.0, 2
PESTILENT_VOLLEY, VOLLEY_HIT_PCT, VOLLEY_EXPLOSION_PCT = "Pestilent Volley", 44.0, 548.0  # (NEWS1: poe2db 1.0, 8 Dec)
EXTRACTION_BACKSTAB_PCT = 181.0  # (RECHECK2 P3: L11, beside EXTRACTION_PCT's L11; R101-17: once per Engulf consumed)
# (RECHECK2 P3) KeywordPopups EngulfedInDarkness (27312575): "can be Consumed 1 additional time from Rare enemies ... or 2
# additional times from Unique enemies": 3 Consumes an Engulf on a Unique boss (was 1). ActiveSkills engulfed_in_darkness:
# "Targets that are Engulfed in Darkness also explode if they are killed or Immobilised, OR IF THE DEBUFF IS CONSUMED": a
# Backstab's Consume sets the explosion off too (was: one or the other). The explosion is EngulfedInDarknessPlayer, the
# Engulfing gem's secondary skill: 102% at L20 against Shadow Extraction's 187% at L20 (LOW: its level is the Engulfing
# gem's, not Shadow Extraction's; the same modifiers taken to apply).
ENGULF_CONSUMES_UNIQUE = 3
ENGULF_EXPLOSION_OVER_EXTRACTION = 102.0 / 187.0
# (MISSING6, an UNDERCOUNT for two daggers: was a row at 35% less) With two daggers a use Hits three times (main hand, off hand,
# main hand: its animation's areas, strikes.py; ShadowExtractionPlayer display_hits_X_additional_times_while_dual_wielding 1), at
# full damage: active_skill_damage_+%_final_while_dual_wielding -35 sits on ShadowExtractionBackstabPlayer, whose stat
# display_skill_hits_with_both_weapons_when_dual_wielding makes it one Hit with each dagger, and not on ShadowExtractionPlayer
# (checked: both skills' stat sets, game 27643583; second source for the 35%'s place UNVERIFIED). MEDIUM-HIGH
EXTRACTION_DUAL_HITS, EXTRACTION_DUAL_LESS = 3, 0.35
# (MECHR17, AUDIT102 A67-407 a) the ratios at the BUILD's gem levels, not at fixed ones: the Backstab over the hit read at
# L11 (181 / 121 = 1.496) and the explosion at L20 (102 / 187 = 0.545), where the explosion's ratio runs 0.42 (L1) to 0.57
# (L22) and its level is the Engulfing gem's. Each table: the skill's baseMultiplier, levels 1-40, 1.0 overlay
# game-27434897 (act_dex.lua ShadowExtractionPlayer / ShadowExtractionBackstabPlayer / EngulfedInDarknessPlayer "Grasp of
# Darkness"; other.lua EngulfedInDarknessFromHitWithChaosSkillsPlayer, the dagger mod's, the same table). The level is the
# socketed gem's (the group's "level"; +levels from gear not read: LOW); none: 20.
EXTRACTION_MULT = (0.6, 0.66, 0.73, 0.79, 0.85, 0.92, 0.98, 1.04, 1.09, 1.15, 1.21, 1.27, 1.33, 1.4, 1.47, 1.54, 1.62, 1.7,
                   1.78, 1.87, 1.96, 2.06, 2.17, 2.27, 2.39, 2.51, 2.63, 2.76, 2.9, 3.05, 3.2, 3.36, 3.53, 3.71, 3.89,
                   4.08, 4.29, 4.5, 4.73, 4.97)
BACKSTAB_MULT = (0.9, 0.99, 1.09, 1.19, 1.28, 1.38, 1.47, 1.56, 1.64, 1.72, 1.81, 1.9, 1.99, 2.09, 2.2, 2.31, 2.42, 2.55,
                 2.67, 2.81, 2.95, 3.09, 3.25, 3.41, 3.58, 3.76, 3.95, 4.15, 4.35, 4.57, 4.8, 5.04, 5.29, 5.56, 5.84, 6.13,
                 6.43, 6.76, 7.09, 7.45)
GRASP_MULT = (0.25, 0.28, 0.3, 0.33, 0.36, 0.39, 0.42, 0.45, 0.48, 0.51, 0.55, 0.58, 0.62, 0.67, 0.71, 0.76, 0.82, 0.88,
              0.95, 1.02, 1.1, 1.18, 1.28, 1.37, 1.48, 1.6, 1.72, 1.85, 1.99, 2.15, 2.32, 2.49, 2.69, 2.89, 3.12, 3.36,
              3.62, 3.9, 4.2, 4.52)
DEFAULT_GEM_LEVEL = 20


def _at(table: tuple, level: float | None) -> float:
    lvl = int(round(level or DEFAULT_GEM_LEVEL))
    return table[min(max(lvl, 1), len(table)) - 1]


def gem_level(build: Any, names: "tuple[str, ...] | str") -> float | None:
    """The highest socketed level of an enabled gem named in `names` in the build's enabled groups; None without one."""
    names = (names,) if isinstance(names, str) else tuple(names)
    try:
        groups, _main = _groups(build)
    except Exception:
        return None
    levels = [float(g.get("level") or 0) for group in groups for g in group.get("gems") or []
              if g.get("enabled", True) and g.get("name") in names and float(g.get("level") or 0) > 0]
    return max(levels) if levels else None


def extraction_ratios(build: Any) -> tuple[float, float, str]:
    """(the Backstab over Shadow Extraction's hit, the Engulf explosion over it, how) at the build's gem levels: Shadow
    Extraction's for both of its own, the Engulf makers' highest for the explosion (LOW: several makers at different
    levels read at the highest)."""
    ext = gem_level(build, SHADOW_EXTRACTION)
    maker = gem_level(build, GRASP_MAKERS)
    from builder.search import live_stats

    # (REL10, patch 1.0.1: the Backstab "now deals 197%-374% of attack damage at gem levels 7-20 (previously 147-281%)", an
    # UNDERCOUNT x0.75 from that patch on) the newest export's tables; the typed ones are 1.0.0's
    hit = _at(live_stats.multipliers("ShadowExtractionPlayer", EXTRACTION_MULT), ext)
    back = _at(live_stats.multipliers("ShadowExtractionBackstabPlayer", BACKSTAB_MULT), ext) / hit
    boom = _at(live_stats.multipliers("EngulfedInDarknessPlayer", GRASP_MULT), maker) / hit
    how = (f"at Shadow Extraction level {int(ext or DEFAULT_GEM_LEVEL)}"
           f"{'' if ext else ' (none read: 20)'} and the Engulf maker's {int(maker or DEFAULT_GEM_LEVEL)}"
           f"{'' if maker else ' (none read: 20)'} (1.0 baseMultipliers)")
    return back, boom, how
VOLLEY_KNIVES = 6  # (R101-18: one explosion per knife)


def backstab_share(engulfs: float, uses: float, consumes: int = ENGULF_CONSUMES_UNIQUE) -> float:
    """Shadow Extraction uses that find the boss Engulfed: one Backstab a use, `consumes` per application (a Unique boss's
    Engulf can be Consumed 3 times: RECHECK2 P3)."""
    return min(1.0, max(0.0, engulfs) * consumes / uses) if uses > 0 else 0.0


def extraction_more(share: float, backstab: float | None = None, dual: bool = False) -> float:
    """Shadow Extraction's damage a use over PoB's one hit: two hits, plus a Backstab (`backstab` x the hit; None: the
    L11 181 / 121) on `share` of uses. (MISSING6) `dual`, two daggers: three hits (EXTRACTION_DUAL_HITS' note) and a Backstab
    of both daggers at 35% less each."""
    ratio = EXTRACTION_BACKSTAB_PCT / EXTRACTION_PCT if backstab is None else backstab
    if dual:
        return EXTRACTION_DUAL_HITS + share * ratio * 2 * (1 - EXTRACTION_DUAL_LESS)
    return EXTRACTION_HITS + share * ratio


def null_trap_worth(engulfs: float, throws: float, seconds: float, uses: float, back_r: float, boom_r: float,
                    paid=lambda uses, thrown: 1.0) -> tuple[bool, float, str]:
    """(MECHR64, A67-544) (are Null Trap's `throws` a second worth their time to a Shadow Extraction main, the share of the
    fight they take, how): its damage a second over PoB's one hit, two hits, the Backstabs and the explosions their Consumes
    set off, at `uses` a second and the build's `engulfs` (the throws' among them), against the same without the throws.
    (MECHR65, A67-551) `paid`(uses, thrown): the share of those uses the Mana pays (duplicity.extraction_paid)."""
    busy = min(max(throws * seconds, 0.0), 1.0)

    def worth(engulfs: float, left: float, thrown: bool) -> float:
        left *= paid(uses * left, thrown)
        share = backstab_share(engulfs, uses * left)
        return left * (extraction_more(share, back_r) + share * boom_r)
    with_it, without = worth(engulfs, 1.0 - busy, True), worth(engulfs - throws, 1.0, False)
    return with_it > without, busy, (f"x{with_it:.2f} of its one hit with {throws:.3f} throws a second at {seconds:.2f} s each "
                                     f"({busy:.1%} of the fight), x{without:.2f} without them")


IMMOBILISE = {"freeze", "electrocute", "pin", "stun"}


def shade_dashes(uses: float, limit: int | None = None) -> tuple[float, int]:
    """(Final Strikes a second, Shades dashing at each): a Final Strike every third use; the new Shade plus the others
    alive (6 s, the build's Shade `limit`: stealth.shade_limit, default 3)."""
    from builder.preview.stealth import SHADE_LIMIT, shades_alive

    finals = uses / 3
    if finals <= 0:
        return 0.0, 0
    return finals, shades_alive(1 / finals, limit=SHADE_LIMIT if limit is None else limit)


def helper_side_notes(build: Any, done: dict) -> list[dict]:
    """(MECHR15, A67-401 AUDIT102 pass 406w; an OVERCOUNT x8-x19 of the group) PoB's Full DPS counts every active skill
    of every Full DPS group, so a SIDE group holding Shadow Assault / Shadow Extraction / Blade of Night still scored its
    hidden Shade Dash / Backstab / Grasp of Darkness at its own rate as YOUR attack, while skill_model's notes (which zero
    them and count the real dashes / backstabs / explosions) run only for the main skill. Every enabled group holding a
    parent (the gem enabled) and its helper gets the helper's entry at 0; `done` holds the entries the main's notes
    already set. A side group's real dashes / backstabs / explosions: side_shade_model / engulf_side_model (MECHR16).
    Grasp of Darkness: any of GRASP_MAKERS in the group (POE2T31237: one entry per maker, each at its own rate with no
    Immobilise; the explosion needs a kill, Immobilise or Consume, counted by the makers' notes). Seething Metal's swords
    are not here: preview.buried.seething_model reads its group wherever it sits."""
    out: list[dict] = []
    seen = set(done)
    for group in build.call("groups")["groups"]:
        if group.get("enabled") is False:
            continue
        gems = {g.get("name") for g in group.get("gems") or [] if g.get("enabled", True)}
        skills = {s.get("name") for s in group.get("skills") or []}
        for helper, parent in HELPER_SKILLS.items():
            if helper == GRASP:
                parent = next((m for m in GRASP_MAKERS if m in gems), parent)
            if helper == SEETHING_HELPER or helper in seen or parent not in gems or helper not in skills:
                continue
            seen.add(helper)
            out.append({"label": f"{helper}: {parent}'s hidden helper, not your attack{ASTERISK}", "value": "x0",
                        "full_dps": {helper: 0.0}, "confidence": "MEDIUM",
                        "basis": (f"PoB scores {parent}'s hidden {helper} in Full DPS at its own rate as if you used "
                                  f"it; it only happens through {parent} (its 1.0 description), so its entry is 0. "
                                  f"In a side Full DPS group its real {helper} hits are counted at the group's own "
                                  f"use rate (side_shade_model / engulf_side_model, MECHR16)"
                                  + (". Its explosion needs a kill, an Immobilise or a Consume (1.0 text), counted by "
                                     "Blade of Night's, Duplicity's and Shadow Extraction's notes and, for Null Trap, a "
                                     "side Blade of Night and the dagger mod, by engulf_side_model"
                                     if helper == GRASP else "")
                                  + (". It fires only on a dash or an Ambush-Empowered attack (1.0 text): counted for "
                                     "a Viper Strike main by its own note; beside the main, 0 (LOW)"
                                     if helper == "Virulent Burst" else "")
                                  + (". It fires once for each Shade that dies: supports.py's note counts them"
                                     if helper == "Shade Explosion" else "")
                                  + (". It fires only on the Melee Attacks Intimidate Empowers: intimidate.py's note counts "
                                     "the main skill's" if helper == "Shockwave" else "") + ASTERISK),
                        "play": (f"Warcry Intimidate next to the boss and attack{ASTERISK}" if helper == "Shockwave" else
                                 f"Make Shades beside the boss: each explodes as it dies{ASTERISK}" if helper == "Shade Explosion" else
                                 f"Make {parent} the main skill to have its {helper} counted{ASTERISK}")})
    # (GEMR39, RESEARCH130 Q4, an OVERCOUNT; real PoB POE2T35077) PoB scores Duplicity ITSELF as an attack in Full DPS
    # (29.1 DPS at gem 20 beside a Viper Strike, 1.21 uses a second; 14.7 as a main, GEMR38's POE2T35069), and the press
    # scale kept that at the chosen press rate. The game deals no hit on the press (a held bait stance: Channel; its one
    # damage line is the Shade's retaliation, poe2db agrees), and that retaliation is counted once a trigger by
    # skill_model's note. So its own entry is 0 wherever it sits; its press still takes the main skill's time.
    for group in build.call("groups")["groups"]:
        if group.get("enabled") is False or "Duplicity" in seen:
            continue
        if any(g.get("name") == "Duplicity" and g.get("enabled", True) for g in group.get("gems") or []) and any(
                s.get("name") == "Duplicity" for s in group.get("skills") or []):
            seen.add("Duplicity")
            out.append({"label": f"Duplicity: no hit of its own{ASTERISK}", "value": "x0",
                        "full_dps": {"Duplicity": 0.0}, "confidence": "MEDIUM-HIGH",
                        "basis": ("PoB scores Duplicity in Full DPS as an attack used at its own rate; the game deals "
                                  "no hit when you press it (a bait stance, RESEARCH130 Q4: its one damage line is "
                                  "the Shade's retaliation when the boss's Hit is baited), counted once a trigger by "
                                  "'Duplicity's Shade retaliating'. Its entry is 0" + ASTERISK),
                        "play": f"Press Duplicity as the boss winds up: the Shade's retaliation is its damage{ASTERISK}"})
    return out


# (MECHR16, the manager 17 Dec 03:43 rows 1-2) Engulf makers no note counted, and side groups' real Shade hits.
# Null Trap (1.0 act_dex NullTrapThrowPlayer: "Triggering Grasp of Darkness on each target Hit", 5 s cooldown) and the
# dagger mod ConquerorsDaggerEngulfInDarknessChaosSkills1 (1.0 other.lua EngulfedInDarknessFromHitWithChaosSkillsPlayer:
# "engulfed_in_darkness_triggered_on_hit_with_chaos_skill", no cooldown) Engulf the boss; the Engulf explodes "if they
# are killed or Immobilised, or if the Debuff is Consumed" (both skills' 1.0 descriptions, game-27434897). A boss isn't
# killed mid-fight, so the explosions are the build's own Immobilises while it is Engulfed, as Blade of Night's and
# Duplicity's notes count them. One Engulf at a time (one Debuff): the makers' uptimes combine as 1 - prod(1 - u), and
# only the part beyond Duplicity's (its own note) is added here.
DAGGER_ENGULF = "Engulf in Darkness"  # (PoB's gem name for the dagger mod's item skill; GRASP_MAKERS)


def _rows(build: Any, group: dict, name: str) -> dict | None:
    """The bridge's useRates row of `name` (an active skill of `group`, by its place in the group), or None."""
    skills = group.get("skills") or []
    k = next((i + 1 for i, s in enumerate(skills) if s.get("name") == name), None)
    if k is None:
        return None
    rows = build.call("useRates", indices=[group["index"]], actives=[k]).get("rates") or []
    return rows[0] if rows else None


def _per_use(row: dict | None) -> float:
    """One use's damage from a useRates row: PoB's TotalDPS over its Speed (a hit skill's AverageHit x hit chance)."""
    from builder.search import models

    speed = models.number((row or {}).get("speed"))
    return models.number((row or {}).get("totalDPS")) / speed if speed > 0 else 0.0


def _side_rate(build: Any, row: dict | None) -> tuple[float, str]:
    """(uses a second, why) of a non-main skill: conditions.skill_use_rate (its cooldown, or the search's chosen press
    rate; none: 0)."""
    from builder.search import conditions, models

    if row is None:
        return 0.0, "no rate read"
    rate, why, _ = conditions.skill_use_rate(row, models.press_choices(build))
    return rate, why


def _groups(build: Any) -> tuple[list[dict], Any]:
    result = build.call("groups")
    return [g for g in result.get("groups") or [] if g.get("enabled") is not False], result.get("mainSocketGroup")


def _gems(group: dict) -> set:
    return {g.get("name") for g in group.get("gems") or [] if g.get("enabled", True)}


def chaos_hit_rate(build: Any, main: Any, uses: float) -> tuple[float, str]:
    """(Chaos skill hits on the boss a second, how) for the dagger mod's Engulf: assumptions.chaos_skill_uses (the main
    at its uses when it has the Chaos type, every other Chaos skill at its own rate), one hit on the boss a use (LOW)."""
    from builder.search.assumptions import chaos_skill_uses

    return chaos_skill_uses(build, getattr(main, "name", None), uses)


def engulf_makers(build: Any, main: Any, stats: dict) -> list[tuple[str, float, float, str]]:
    """[(maker, Engulfs on the boss a second, the explosion's damage, how)] for Null Trap (main or side), a SIDE Blade of
    Night and the dagger mod: each from the build's own rates, the explosion from PoB's own Grasp of Darkness entry in
    the maker's group (its level and supports). Duplicity and a main Blade of Night are their own notes'."""
    from builder.search import models

    dup = _dup()
    groups, main_index = _groups(build)
    uses = models.number(models.at_main_share(stats).get("Speed"))
    out = []
    for group in groups:
        gems, is_main = _gems(group), group.get("index") == main_index
        for maker in (dup.NULL_TRAP, dup.BLADE_OF_NIGHT, DAGGER_ENGULF):
            if maker not in gems or (maker == dup.BLADE_OF_NIGHT and is_main):
                continue
            if maker == DAGGER_ENGULF:
                rate, why = chaos_hit_rate(build, main, uses)
            elif maker == dup.NULL_TRAP:  # (its own rows have no rate in PoB: duplicity.null_trap_rate)
                rate, why = dup.null_trap_rate(build, group)
            elif is_main:
                rate, why = uses, "the main skill's uses"
            else:
                rate, why = _side_rate(build, _rows(build, group, maker))
            out.append((maker, rate, _per_use(_rows(build, group, GRASP)), why))
    return out


def _dup():
    from builder.preview import duplicity

    return duplicity


# (MECHR16, A67-404 AUDIT102: one Engulf has ONE consumer) a side Shadow Extraction's hits Consume the Engulfs (up to
# ENGULF_CONSUMES_UNIQUE a Unique's, each a Backstab), and an Immobilise explodes one: both can't use the same Engulf.
# The play picks the Backstab (181% + its explosion against the explosion alone, as R101-34's main-Shadow-Extraction
# rule), so the side Shadow Extraction takes its Engulfs first and the Immobilise explosions (Duplicity's note, Blade of
# Night's, engulf_side_model's) share the rest: at most one an Engulf left.
def side_extraction_uses(build: Any, main: Any) -> tuple[float, str]:
    """(a SIDE Shadow Extraction's uses a second, how): every enabled non-main group holding it, at its own rate."""
    if main is None or main.name == SHADOW_EXTRACTION:
        return 0.0, ""
    groups, main_index = _groups(build)
    total, parts = 0.0, []
    for group in groups:
        if group.get("index") == main_index or SHADOW_EXTRACTION not in _gems(group):
            continue
        rate, why = _side_rate(build, _rows(build, group, SHADOW_EXTRACTION))
        total += rate
        parts.append(f"{rate:.3f}/s ({why})")
    return total, "; ".join(parts)


def engulfs_left(build: Any, main: Any, stats: dict) -> tuple[float, float, str]:
    """(the share of the build's Engulfs left for Immobilise explosions, the Engulfs a second, how): 1 - the Engulfs a
    side Shadow Extraction consumes (its uses / ENGULF_CONSUMES_UNIQUE, at most all) over every maker's Engulfs."""
    uses, uses_how = side_extraction_uses(build, main)
    if uses <= 0:
        return 1.0, 0.0, ""
    engulfs, _parts = engulf_rate_all(build, main, stats)
    if engulfs <= 0:
        return 1.0, 0.0, ""
    taken = min(engulfs, uses / ENGULF_CONSUMES_UNIQUE)
    return 1.0 - taken / engulfs, engulfs, (f"a side Shadow Extraction ({uses_how}) Consumes {taken:.3f} of the "
                                            f"{engulfs:.3f} Engulfs a second first (one consumer an Engulf, A67-404)")


def side_engulf(build: Any, main: Any, stats: dict) -> dict | None:
    """The count behind engulf_side_model: {"booms": explosions a second, "extra": the share of the fight the boss is
    Engulfed beyond Duplicity's, "each", "makers", "ups", "rate", "how", "u_dup"}; None where it doesn't run (no maker,
    or a Blade of Night / Shadow Extraction / Duplicity main, whose own notes count theirs)."""
    from builder.search import models

    dup = _dup()
    if main is None or main.name in (dup.BLADE_OF_NIGHT, dup.DUPLICITY, SHADOW_EXTRACTION):
        return None
    makers = engulf_makers(build, main, stats)
    if not makers:
        return None
    f, _all, f_how = engulfs_left(build, main, stats)
    makers = [(m, r * f, h, w) for m, r, h, w in makers]
    u_dup = 0.0
    if dup._group(build, dup.DUPLICITY) is not None:
        read = {**build.call("stats", fields=dup.FIELDS), **stats}
        baited, _ = dup.duplicity_rate(build, read)
        u_dup, _ = dup.engulf_uptime(main.name, baited * f, models.number(models.at_main_share(stats).get("Speed")))
    ups = [min(1.0, max(0.0, rate) * dup.ENGULF_SECONDS) for _m, rate, _h, _w in makers]
    left = 1.0 - u_dup
    for u in ups:
        left *= 1.0 - u
    extra = max(0.0, (1.0 - left) - u_dup)
    weight = sum(ups)
    each = sum(u * h for u, (_m, _r, h, _w) in zip(ups, makers)) / weight if weight > 0 else 0.0
    rate, how = models.immobilise_rate(stats, IMMOBILISE)
    booms = min(rate * extra, sum(r for _m, r, _h, _w in makers))  # (A67-404: at most one an Engulf left)
    if f_how:
        how = f"{how or 'none'}; {f_how}"
    return {"booms": booms, "extra": extra, "each": each, "makers": makers, "ups": ups, "rate": rate, "how": how,
            "u_dup": u_dup}


def engulf_share(build: Any, main: Any, stats: dict) -> tuple[float, str, bool]:
    """(MECHR67, FRESHFIX1 D67's other half; an UNDERCOUNT) (the share of the fight the boss is Engulfed in Darkness by
    every maker of the build, how, whether the main skill makes it): "Engulfed targets are Blinded for as long as they
    are Engulfed" (KeywordPopups EngulfedInDarkness, game 27491293; poe2db's page not read), read by conditions' Blinded
    box. (0, "", False) without a maker. Blade of Night as the main: 6 s a landed hit. A Shadow Extraction main Consumes
    Duplicity's first (duplicity.engulf_uptime)."""
    from builder.search import models

    dup = _dup()
    if main is None:
        return 0.0, "", False
    if main.name == dup.BLADE_OF_NIGHT:
        up = min(1.0, models.hits_per_second(models.at_main_share(stats)) * dup.ENGULF_SECONDS)
        return up, f"Blade of Night's hits Engulf it 6 s each: {up:.0%}", up > 0
    held = {g for group in _groups(build)[0] for g in _gems(group)}
    if not held & {dup.DUPLICITY, dup.NULL_TRAP, dup.BLADE_OF_NIGHT, DAGGER_ENGULF}:
        return 0.0, "", False
    up, how = 0.0, []
    if dup.DUPLICITY in held and main.name != dup.DUPLICITY:
        read = {**build.call("stats", fields=dup.FIELDS), **stats}
        baited, _ = dup.duplicity_rate(build, read)
        left = engulfs_left(build, main, stats)[0]
        up, said = dup.engulf_uptime(main.name, baited * left, models.number(models.at_main_share(stats).get("Speed")))
        how += [said] if up > 0 else []
    core = side_engulf(build, main, stats)
    if core is not None and core["extra"] > 0:
        up = min(1.0, max(up, core["u_dup"]) + core["extra"])
        how.append(", ".join(f"{m} {r:.3f}/s" for m, r, _h, _w in core["makers"]) + " x 6 s")
    return up, "; ".join(how), False


def engulf_side_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], float]:
    """(notes, added DPS): the Engulf explosions of engulf_makers' makers on the build's own Immobilises, beyond
    Duplicity's (side_engulf). Not with a Blade of Night main (it Engulfs on every hit: its own note), nor a Shadow
    Extraction main (its hits Consume the Engulf: R101-34, its own notes), nor a Duplicity main."""
    core = side_engulf(build, main, stats)
    if core is None:
        return [], 0.0
    makers, ups, each, rate, how = core["makers"], core["ups"], core["each"], core["rate"], core["how"]
    extra, u_dup = core["extra"], core["u_dup"]
    dps = core["booms"] * each
    parts = "; ".join(f"{m} {r:.3f}/s ({w}), {u:.0%} Engulfed, explosion {h:,.0f}"
                      for u, (m, r, h, w) in zip(ups, makers))
    return [{"label": f"Engulf in Darkness explosions ({', '.join(dict.fromkeys(m for m, *_ in makers))}){ASTERISK}",
             "value": f"{dps:,.0f} DPS", "confidence": "LOW",
             "basis": (f"each Engulf (6 s) explodes when the boss is Immobilised (1.0 Grasp of Darkness text): the "
                       f"build's own Immobilises {rate:.3f}/s ({how or 'none'}) x the share of the fight the boss is "
                       f"Engulfed beyond Duplicity's ({u_dup:.0%}, its own note): {extra:.0%} [{parts}], each "
                       f"{each:,.0f} (PoB's Grasp of Darkness hit in the maker's group, weighted by uptime). LOW: "
                       f"Engulf's base 6 s; the dagger mod's Engulfs one per Chaos skill use. No Immobilise: 0. Their "
                       f"Remnants and the Impales on the Engulfed boss feed the Ambush's Darkness "
                       f"(side_engulf_darkness){ASTERISK}"),
             "play": (f"Throw Null Trap / keep the boss Engulfed, then Freeze, Electrocute, Pin or Heavy Stun it: "
                      f"each Immobilise blows the Engulf up. Without an Immobilise: 0{ASTERISK}")}], dps


# (MECHR16, the manager 17 Dec 04:08 item 3: an UNDERCOUNT named in engulf_side_model's note) stealth.py's Darkness
# read Engulf from Duplicity (and a Blade of Night main) only: each explosion's Remnant (+3, duplicity.REMNANT_DARKNESS,
# taken as collected: LOW) and each Impale on an Engulfed boss (+1) from Null Trap / a side Blade of Night / the dagger
# mod too, over the uptime beyond Duplicity's (side_engulf).
def side_engulf_darkness(build: Any, name: str | None, stats: dict) -> tuple[float, float, str]:
    """(explosions a second, Darkness a second, how) from side_engulf's makers, for the main skill `name`."""
    from types import SimpleNamespace

    from builder.search import models

    dup = _dup()
    main = SimpleNamespace(name=name) if name else None
    x_booms, x_how = side_extraction_booms(build, main, stats)  # (MECHR17, A67-407 b)
    m_booms, m_how = main_extraction_booms(build, main, stats)  # (MECHR17, the manager 04:40 item 2)
    x_booms, x_how = x_booms + m_booms, "; ".join(x for x in (x_how, m_how) if x)
    x_gain = x_booms * dup.REMNANT_DARKNESS
    x_part = (f"{x_booms:.3f} Consume explosions/s x {dup.REMNANT_DARKNESS:g} (Remnants, collected: LOW; {x_how})"
              if x_booms > 0 else "")
    core = side_engulf(build, main, stats)
    if core is None:
        return x_booms, x_gain, x_part
    hits = models.number(models.at_main_share(stats).get("Speed")) * models.hit_fraction(stats)
    impales = (hits * min(models.number(stats.get("LedgerImpaleChance")), 100.0) / 100 + dup.side_impales(build)
               ) * core["extra"]
    gain = core["booms"] * dup.REMNANT_DARKNESS + impales * dup.IMPALE_DARKNESS
    makers = ", ".join(dict.fromkeys(m for m, *_ in core["makers"]))
    how = (f"{makers}: {core['booms']:.3f} Engulf explosions/s x {dup.REMNANT_DARKNESS:g} (Remnants, collected: LOW)"
           f" + {impales:.3f} Impales/s on the boss Engulfed {core['extra']:.0%} more of the fight x "
           f"{dup.IMPALE_DARKNESS:g}") if gain > 0 else ""
    how = "; ".join(x for x in (how, x_part) if x)
    return core["booms"] + x_booms, gain + x_gain, how


# (MECHR17, AUDIT102 A67-407 b: an UNDERCOUNT) a SIDE Shadow Extraction's Backstab Consumes the Engulf, and the Consume
# explodes it (1.0 Grasp of Darkness: "explode if they are killed or Immobilised, or if the Debuff is Consumed"; one
# explosion a Consume, RECHECK2 P3, LOW): side_shade_model counts their damage, but their Darkness Remnants (+3 each, taken
# as collected: LOW) didn't reach the Ambush's Darkness or Dark Fortune's Shadowcloak. Their count is the Backstabs:
# side_extraction_uses x backstab_share over every maker's Engulfs (engulf_rate_all), as side_shade_model reads them.
def side_extraction_booms(build: Any, main: Any, stats: dict) -> tuple[float, str]:
    """(a side Shadow Extraction's Consume explosions a second, how); 0 without one (or with an Extraction main)."""
    uses, uses_how = side_extraction_uses(build, main)
    if uses <= 0:
        return 0.0, ""
    engulfs, _parts = engulf_rate_all(build, main, stats)
    booms = uses * backstab_share(engulfs, uses)
    return booms, (f"a side Shadow Extraction {uses:.3f} uses/s ({uses_how}), {engulfs:.3f} Engulfs/s x "
                   f"{ENGULF_CONSUMES_UNIQUE} Consumes") if booms > 0 else ""


# (MECHR17, the manager 17 Dec 04:40 item 2: the same UNDERCOUNT for a MAIN Shadow Extraction) its Backstabs' Consume
# explosions (skill_model's note counts their damage: share x uses) leave Remnants too.
def main_extraction_booms(build: Any, main: Any, stats: dict) -> tuple[float, str]:
    """(a MAIN Shadow Extraction's Consume explosions a second, how): its uses x backstab_share over every maker's Engulfs
    (engulf_rate_all, as skill_model reads them); 0 for any other main."""
    from builder.search import models

    if main is None or main.name != SHADOW_EXTRACTION:
        return 0.0, ""
    uses = models.number(models.at_main_share(stats).get("Speed"))
    trap, _throws, seconds = _dup().null_trap_unpaid(build)  # (MECHR64: the throws' time, skill_model's own line)
    if trap is not None:
        uses *= 1.0 - min(_dup().null_trap_rate(build, trap)[0] * seconds, 1.0)
    engulfs, _parts = engulf_rate_all(build, main, stats)
    booms = uses * backstab_share(engulfs, uses)
    return booms, (f"Shadow Extraction (the main skill) {uses:.3f} uses/s, {engulfs:.3f} Engulfs/s x "
                   f"{ENGULF_CONSUMES_UNIQUE} Consumes") if booms > 0 else ""


# (MECHR17, MECHR16's open / A67-404) stealth.py's Darkness from Duplicity's Engulf explosions read every trigger's Engulf
# as left for an Immobilise, beside a side Shadow Extraction that Consumes them first (one consumer an Engulf): an
# OVERCOUNT of the Remnants. Held to engulfs_left's share as Duplicity's damage note is; no side Extraction: unchanged.
def duplicity_darkness(build: Any, name: str | None, read: dict, baited: float) -> tuple[float, str, float, str]:
    """(explosions a second, how, Darkness a second, how) of Duplicity's Engulfs for the main skill `name`, the Engulfs
    a side Shadow Extraction Consumes taken off (engulfs_left)."""
    from types import SimpleNamespace

    dup = _dup()
    f, engulfs, f_how = engulfs_left(build, SimpleNamespace(name=name), read) if name else (1.0, 0.0, "")
    explosions, boom = dup.engulf_explosions(read, name, baited * f)
    if f_how:
        explosions = min(explosions, f * engulfs if name == dup.BLADE_OF_NIGHT else baited * f)
        boom = f"{boom or 'none'}; {f_how}"
    gain, gained = dup.darkness_gain(read, name, baited * f, explosions, dup.side_impales(build))
    return explosions, boom, gain, gained


def engulf_rate_all(build: Any, main: Any, stats: dict) -> tuple[float, list[str]]:
    """(Engulf applications on the boss a second, how) from every maker, the main included: for a SIDE Shadow
    Extraction's Backstabs (the main's own model uses duplicity.engulf_applications plus the dagger mod)."""
    from builder.search import models

    dup = _dup()
    total, parts = dup.engulf_applications(build, stats, main.name)
    if main.name in (dup.BLADE_OF_NIGHT, dup.NULL_TRAP):
        uses = models.number(models.at_main_share(stats).get("Speed"))
        total += uses
        parts = [*parts, f"{main.name} (the main skill) {uses:.3f}/s"]
    for maker, rate, _h, why in engulf_makers(build, main, stats):
        if maker == DAGGER_ENGULF:
            total += rate
            parts = [*parts, f"the dagger mod's Engulf {rate:.3f}/s ({why})"]
    return total, parts


def side_shade_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], float]:
    """(notes, added DPS) in Full DPS: a SIDE Full DPS group's Shadow Assault dashes and Shadow Extraction's second hit,
    Backstabs and Consume explosions, at the group's own use rate (its press rate), as the main's notes count them;
    PoB's hidden entries are 0 (helper_side_notes)."""
    from builder.search import strikes

    if main is None or not getattr(getattr(build, "objective", None), "full", False):
        return [], 0.0
    groups, main_index = _groups(build)
    notes, added = [], 0.0
    for group in groups:
        if group.get("index") == main_index or group.get("fullDPS") is False:
            continue
        gems = _gems(group)
        if "Shadow Assault" in gems and main.name != "Shadow Assault":
            from builder.preview.stealth import shade_limit

            row = _rows(build, group, "Shadow Assault")
            uses, why = _side_rate(build, row)
            hit = _per_use(row)
            limit, limit_how = shade_limit(build)
            finals, shades = shade_dashes(uses, limit)
            if strikes.is_dual(row):  # (MISSING6: a dash Hits with each dagger; `hit` holds strikes.side's five Hits a series)
                hit *= 2 / strikes.count("Shadow Assault", "Strikes", True) if strikes.on() else 1
            dps = finals * shades * hit * DASH_PCT / SHADOW_ASSAULT_PCT
            added += dps
            notes.append({"label": f"Shadow Assault's Shade dashes (side group){ASTERISK}", "value": f"{dps:,.0f} DPS",
                          "confidence": "LOW",
                          "basis": (f"Shadow Assault {uses:.3f} uses/s ({why}): a Final Strike every third use, "
                                    f"{shades} dash(es) each ({limit_how}), each {DASH_PCT:g}% against its "
                                    f"{SHADOW_ASSAULT_PCT:g}% ({hit:,.0f} a use): the main's reading. No presses: 0{ASTERISK}"),
                          "play": f"Press Shadow Assault in combos of three: each Final Strike sends your Shades through{ASTERISK}"})
        if SHADOW_EXTRACTION in gems and main.name != SHADOW_EXTRACTION:
            row = _rows(build, group, SHADOW_EXTRACTION)
            uses, why = _side_rate(build, row)
            hit = _per_use(row)
            engulfs, sources = engulf_rate_all(build, main, stats)
            share = backstab_share(engulfs, uses)
            back_r, boom_r, lvl_how = extraction_ratios(build)  # (MECHR17, A67-407 a: the build's gem levels)
            # (MISSING6: three hits with two daggers, as the main skill's)
            dps = uses * hit * ((extraction_more(share, back_r, strikes.is_dual(row)) - 1) + share * boom_r)
            added += dps
            notes.append({"label": f"Shadow Extraction's second hit and Backstab (side group){ASTERISK}",
                          "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                          "basis": (f"Shadow Extraction {uses:.3f} uses/s ({why}), {hit:,.0f} a hit: its second hit, "
                                    f"and a Backstab (x{back_r:.3f} of the hit) plus the Engulf's explosion "
                                    f"(x{boom_r:.3f}; {lvl_how}) on "
                                    f"{share:.0%} of uses (Engulfs {engulfs:.3f}/s: "
                                    f"{'; '.join(sources) or 'no Engulf source'}; x{ENGULF_CONSUMES_UNIQUE} Consumes on a "
                                    f"Unique): the main's reading. No presses: 0{ASTERISK}"),
                          "play": f"Engulf the boss, then press Shadow Extraction: its hit Consumes it for a Backstab{ASTERISK}"})
    return notes, added


def skill_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods on the main skill, notes, added DPS beside it) for the main skill's 1.0 parts above."""
    from builder.search import models, press_charge, strikes

    if main is None:
        return [], [], 0.0
    _dup().set_throws(build, None)  # (MECHR64: duplicity.THROWS)
    hit = models.number(stats.get("AverageHit") or stats.get("MainHand.AverageHit"))
    uses = models.number(models.at_main_share(stats).get("Speed"))
    mods: list[dict] = []
    notes: list[dict] = []
    added = 0.0
    if main.name == "Earthrend":
        from builder.search import mechr1, r10_models10  # (MECHR7: "Buried Blades are Ancestrally Boosted")

        boost, boost_how = mechr1.buried_boost(r10_models10.build_lines(build))
        mods.append(models.with_hits_per_use(models.raw_mod(
            "DPS", "MORE", 100 * ERUPTION_PCT / EARTHREND_PCT * boost, main.name), 2))
        notes.append({"label": f"Earthrend's Buried Blade eruption{ASTERISK}", "value": f"x{1 + ERUPTION_PCT / EARTHREND_PCT * boost:.2f}",
                      "confidence": "LOW",
                      "basis": (f"each fissure ends in a Buried Blade whose eruption hits once ({ERUPTION_PCT:g}%, the "
                                f"gem's own {EARTHREND_PCT:g}%): a second hit a use, the fissure taken to end at the boss "
                                f"(its 1 m eruption)" + (f", x{boost:.2f}: {boost_how}" if boost != 1 else "")
                                + f". Row: x1 if it ends past the boss. Charged Blades' zaps need Lightning "
                                f"beams (not modelled: an UNDERCOUNT for a beam build){ASTERISK}"),
                      "play": f"Aim Earthrend so the fissure ends under the boss{ASTERISK}"})
    elif main.name == "Blade of Night":
        rate, how = models.immobilise_rate(stats, IMMOBILISE)
        f_bon, all_bon, f_how = engulfs_left(build, main, stats)  # (A67-404: a side Shadow Extraction's first)
        if f_how:
            rate, how = min(rate, f_bon * all_bon), f"{how or 'none'}; at most the Engulfs left: {f_how}"
        from builder.preview import duplicity as _dup39  # (GEMR39: at Blade of Night's gem level)
        bon_grasp, bon_own, bon_how = blade_of_night_engulf(_dup39.gem_level(build, "Blade of Night"))
        each = hit * bon_grasp / bon_own
        dps = rate * each
        added += dps
        # (MECHR15; real PoB POE2T31233: PoB's hidden Grasp of Darkness, the Engulf's explosion, 26.9 of a Blade of Night
        # skeleton's 213.6 Full DPS at its own rate with NO Immobilise; this note counts the explosions from the build's
        # Immobilises) PoB's entry goes to 0. (MECHR15, the manager 17 Dec 03:23: with Duplicity / Null Trap too) POE2T31237
        # (Blade of Night main + Duplicity and Null Trap side groups): PoB scores one Grasp of Darkness entry per maker,
        # 26.9 each at its own rate; the side copies' press cut left the main group's copy (26.9 of 215.1, +14%) beside
        # this note. The explosion needs a kill, an Immobilise or a Consume (checked: 1.0 ActiveSkills
        # engulfed_in_darkness 27434897, "explode if they are killed or Immobilised, or if the Debuff is Consumed";
        # poe2db Engulf_in_Darkness, duplicity.py's header), which this note, Duplicity's note and Shadow Extraction's
        # Consume note count, so the entry is 0 whichever makers are present. Null Trap's own Engulf explosions are no
        # model's: an UNDERCOUNT where the build Immobilises, named in helper_side_notes' note.
        notes.append({"label": f"Blade of Night's Engulf in Darkness explosions{ASTERISK}", "value": f"{dps:,.0f} DPS",
                      "full_dps": {GRASP: 0.0},
                      "confidence": "LOW",
                      "basis": (f"every hit Engulfs the boss (6 s), which explodes when Immobilised: the build's own "
                                f"Immobilises, {rate:.3f}/s ({how or 'none'}), each {bon_how}, {each:,.0f} (the same "
                                f"modifiers taken to apply; the triggering gem's level, R65-18, the 1.0 data and poe2db "
                                f"agree). No Immobilise source: 0. Its Remnants' Darkness "
                                f"(+5 each) goes to the Ambush (stealth.py){ASTERISK}"),
                      "play": (f"Freeze, Electrocute, Pin or Heavy Stun the boss while it is Engulfed: each one blows the "
                               f"Engulf up ({rate:.3f} a second here){ASTERISK}")})
    elif main.name == "Shadow Assault":
        from builder.preview.stealth import shade_limit  # (R10 NEWD5, A67-119: "+N to Shade Limit" by meaning)

        limit, limit_how = shade_limit(build)
        finals, shades = shade_dashes(uses, limit)
        # (MISSING6: ShadowAssaultShadeStabPlayer display_skill_hits_with_both_weapons_when_dual_wielding: a dash Hits with each dagger)
        each = hit * DASH_PCT / SHADOW_ASSAULT_PCT * (2 if strikes.main_dual(build, main.name) else 1)
        dps = finals * shades * each
        added += dps
        # (PREVIEW6; RESEARCH65 R65-18 reads "Strike rapidly three times" as all three strikes in one use, MEDIUM text;
        # whether one press is one strike or three is a question for a reveal video (THE USER's visuals rule): a row)
        finals3, shades3 = shade_dashes(3 * uses, limit)
        three = 2 * hit * uses + finals3 * shades3 * each
        notes.append({"label": f"Shadow Assault's Shade dashes{ASTERISK}", "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                      "full_dps": {"Shade Dash": 0.0},  # (MECHR15: PoB's own Shade Dash entry, HELPER_SKILLS' note)
                      "basis": (f"a Final Strike every third use ({finals:.3f}/s from {uses:.2f} uses/s; LOW: a use read as "
                                f"one strike) makes a Shade that dashes, and the other Shades repeat it: {shades} dash(es) "
                                f"each ({shades} Shade(s) alive, 6 s, {limit_how}), each {DASH_PCT:g}% against its "
                                f"{SHADOW_ASSAULT_PCT:g}%, {each:,.0f} (full damage, no 50% less: UNVERIFIED). Row: one "
                                f"dash a Final Strike, {finals * each:,.0f} DPS. Row (RESEARCH65 R65-18's reading of 'Strike rapidly three "
                                f"times': all three strikes in one use, MEDIUM text, not seen in a video): two more "
                                f"strikes a use and a Final Strike every use, {three:+,.0f} DPS instead of {dps:+,.0f} (about "
                                f"x{(hit * uses + three) / (hit * uses + dps) if hit * uses + dps > 0 else 1:.2f} on the skill "
                                f"if so){ASTERISK}"),
                      "play": f"Keep the three-strike combo going: every Final Strike sends your Shades through the boss{ASTERISK}"})
    elif main.name == SHADOW_EXTRACTION:  # (NEWS1, AUDIT67 A67-7: two hits of 122% a use, never one of 244%)
        from builder.preview import duplicity as dup

        back_r, boom_r, lvl_how = extraction_ratios(build)  # (MECHR17, A67-407 a: the build's gem levels)
        trap, throws, seconds = dup.null_trap_unpaid(build)  # (MECHR64, A67-544: duplicity.null_trap_unpaid's note)
        if trap is not None and throws > 0 and seconds > 0:
            spend = throws * dup.throw_cost(build, trap)  # (MECHR65, A67-551: duplicity.MANA_PAY's note)
            asked = dup.extraction_asked(build, stats, uses)
            thrown, busy, worth_how = null_trap_worth(
                engulf_rate_all(build, main, stats)[0], throws, seconds, asked, back_r, boom_r,
                lambda n, on: dup.extraction_paid(build, n, spend if on else 0.0))
            paid = dup.extraction_paid(build, asked * (1.0 - busy if thrown else 1.0), spend if thrown else 0.0)
            dup.set_throws(build, throws if thrown else 0.0)
            if thrown:
                press_charge.note(build, dup.NULL_TRAP, throws, "Shadow Extraction's model, for its Engulfs")
                mods.append({**models.raw_mod("DPS", "MORE", -100.0 * busy, main.name),
                             models.PLAYER_TIME_KEY: "Null Trap's throws"})
                uses *= 1.0 - busy
            notes.append({"label": f"Null Trap thrown for Shadow Extraction's Engulfs{ASTERISK}",
                          "value": f"{busy:.1%} of your time" if thrown else "not thrown", "confidence": "MEDIUM",
                          "basis": (f"Shadow Extraction does {worth_how}. The trap's group is outside Full DPS, so its own "
                                    f"damage isn't counted; its throws' time and Mana are (A67-544: before, neither), and "
                                    f"both are weighed in the choice (Mana for {paid:.0%} of the uses it has time for)"
                                    f"{ASTERISK}"),
                          "play": (f"Throw Null Trap each time it's ready: {throws:.3f} a second{ASTERISK}" if thrown else
                                   f"Don't throw Null Trap here: Shadow Extraction alone does more{ASTERISK}")})
        engulfs, sources = engulf_rate_all(build, main, stats)  # (MECHR16: plus the dagger mod's Engulfs)
        share = backstab_share(engulfs, uses)
        dual = strikes.main_dual(build, main.name)  # (MISSING6: two daggers, three hits)
        k = extraction_more(share, back_r, dual)
        mods.append(models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (k - 1), main.name),
                                             (EXTRACTION_DUAL_HITS + 2 * share) if dual else EXTRACTION_HITS + share))
        # (R101-34) one consumer per Engulf: an Immobilise while Engulfed explodes it instead. The play picks the Backstab
        # (177% against the explosion's 94-145%: Shadow Extraction right after each Engulf); the row lets every
        # Immobilise take one first.
        immobilise, _ = models.immobilise_rate(stats, IMMOBILISE) if engulfs > 0 else (0.0, "")
        eaten = extraction_more(backstab_share(max(0.0, engulfs - immobilise), uses), back_r, dual)
        # (RECHECK2 P3) each Consume also explodes the Engulf (ActiveSkills engulfed_in_darkness, 27312575)
        blast = share * uses * hit * boom_r
        added += blast
        notes.append({"label": f"Shadow Extraction's second hit and Backstab{ASTERISK}", "value": f"x{k:.2f}",
                      "confidence": "LOW",
                      "full_dps": {"Backstab": 0.0},  # (MECHR15: PoB's own Backstab entry, HELPER_SKILLS' note)
                      "basis": (f"'Hitting targets around you twice' (poe2db 1.0, 8 Dec, provisional; R101-17 HIGH): "
                                f"{EXTRACTION_DUAL_HITS if dual else EXTRACTION_HITS:g} hits of {EXTRACTION_PCT:g}% a use"
                                f"{' with two daggers' if dual else ''}; PoB scores one, the rest is "
                                f"this mod, tagged as hits a use (each hit's ailments and Armour as a {EXTRACTION_PCT:g}% "
                                f"hit). Backstab (x{back_r:.3f} of the hit, {lvl_how}; a Shade's): once per Engulfed in Darkness "
                                f"on the boss, the hit consuming it (R101-17): the build's Engulf applications "
                                f"{engulfs:.3f}/s ({'; '.join(sources) or 'no Engulf source: Blade of Night, Duplicity or Null Trap'}) "
                                f"x {ENGULF_CONSUMES_UNIQUE} Consumes each on a Unique boss (the 1.0 Engulfed in Darkness "
                                f"text) over {uses:.2f} uses/s = {share:.0%} of uses; the Shade taken to hit as you do, LOW. "
                                f"An Immobilise while Engulfed explodes it too (R101-34; whether that removes the Engulf isn't in the 1.0 files); the play "
                                f"picks the Backstab. Rows: if the build's Immobilises ({immobilise:.3f}/s) each took an "
                                f"Engulf first x{eaten:.2f}; without the Backstab x{extraction_more(0, dual=dual):.2f}; "
                                f"{'one dagger' if dual else 'two daggers'}: x{extraction_more(share, back_r, not dual):.2f}. Its Shades otherwise not "
                                f"counted{ASTERISK}"),
                      "play": (f"Engulf the boss (Blade of Night, Duplicity or Null Trap) before each Shadow Extraction: "
                               f"its hit consumes the Engulf for a {EXTRACTION_BACKSTAB_PCT:g}% Backstab ({share:.0%} of "
                               f"uses here). Without an Engulf: two {EXTRACTION_PCT:g}% hits only{ASTERISK}")})
        if blast > 0:
            notes.append({"label": f"Engulf explosions from Shadow Extraction's Consumes{ASTERISK}",
                          "value": f"{blast:,.0f} DPS", "confidence": "LOW",
                          "basis": (f"the Engulf explodes when its Debuff is Consumed (the 1.0 game files' Engulfed in "
                                    f"Darkness text): one explosion a Backstab, {share * uses:.3f}/s, each "
                                    f"{boom_r:.3f} of Shadow Extraction's hit ({hit:,.0f}): the explosion's "
                                    f"multiplier against its own, {lvl_how}. Row without it: 0{ASTERISK}")})
    elif main.name == PESTILENT_VOLLEY and getattr(main, "stat_set", None) not in (
            models.PLAIN_SUM[PESTILENT_VOLLEY] + models.DETONATED_SETS[PESTILENT_VOLLEY][0]
            + (models.DETONATED_SETS[PESTILENT_VOLLEY][1],)):
        # (NEWS1) PoB scores the explosion; the one projectile that hits, a second hit. (R10 MODEL20: the preview gem
        # only; on the real 1.0 gem's sets, models.detonated_set_model reads its knives, their explosion and the
        # Detonated cloud blast: models.PLAIN_SUM's note)
        k = 1 + VOLLEY_HIT_PCT / VOLLEY_EXPLOSION_PCT
        # (MECHR20, AUDIT103 NIT on a05bd939e) the row's knives: PoB's ProjectileCount (the build's extra and doubled
        # projectiles: mechr1.dagger_double_model's MORE), 6 when PoB gives none
        knives = models.number(stats.get("ProjectileCount")) or VOLLEY_KNIVES
        mods.append(models.with_hits_per_use(models.raw_mod("DPS", "MORE", 100 * (k - 1), main.name), 2))
        notes.append({"label": f"Pestilent Volley's projectile and explosion{ASTERISK}", "value": f"x{k:.2f}",
                      "confidence": "LOW",
                      "basis": (f"{knives:g} projectiles a use, but only one in a group can hit one target unless the skill says "
                                f"otherwise (the game's Projectile keyword; its card doesn't): one {VOLLEY_HIT_PCT:g}% hit, "
                                f"which lodges and explodes after 0.6 s for {VOLLEY_EXPLOSION_PCT:g}% Fire (PoB scores the "
                                f"explosion; the projectile's hit is this x{k:.2f}, taken at the explosion's damage per "
                                f"point, LOW: it is Physical and projectile-scaled). The other {knives - 1:g} land around the boss and "
                                f"explode within 0.6 m (one explosion per knife, R101-18 MEDIUM-HIGH; 1.6 m in a Poisoned "
                                f"target): how many catch it depends on an unpublished spread, UNVERIFIED, 0 (an "
                                f"UNDERCOUNT; row: all {knives:g} knives' explosions (PoB's projectile count) would "
                                f"be x{knives + VOLLEY_HIT_PCT / VOLLEY_EXPLOSION_PCT:.2f}). "
                                f"Its gas cloud and the +1 m explosion in a Poisoned target: not counted{ASTERISK}"),
                      "play": f"Fire Pestilent Volley point-blank so its volley lodges in the boss{ASTERISK}"})
    # (PREVIEW5) Duplicity's Engulf on the boss explodes on the build's own Immobilises (Blade of Night's own counted above)
    from builder.preview import duplicity as dup

    if main.name != dup.DUPLICITY and dup._group(build, dup.DUPLICITY) is not None:
        read = {**build.call("stats", fields=dup.FIELDS), **stats}
        baited, bait = dup.duplicity_rate(build, read)
        own = models.number(read.get("LedgerBaseMultiplier")) * 100
        # (PREVIEW6; RESEARCH65 R65-18) its attack damage = its Shade's retaliation, once a trigger, any main skill;
        # (GEMR38, FIXUP10 (3)) at Duplicity's gem level's 1.0 baseMultiplier, not the level-9 card's fixed 125%
        dup_pct, dup_pct_how = dup.retaliation_pct(dup.gem_level(build))
        back = dup.retaliation(hit, own, baited, dup_pct)
        added += back
        notes.append({"label": f"Duplicity's Shade retaliating{ASTERISK}", "value": f"{back:,.0f} DPS",
                      "confidence": "LOW",
                      "basis": (f"each Duplicity trigger ({baited:.3f}/s) leaves a Shade that takes the Hit and "
                                f"retaliates: its attack damage, {dup_pct_how}, read as that retaliation (RESEARCH65 R65-18, MEDIUM-LOW: the "
                                f"Engulf part is listed apart at 94%), against {main.name}'s {own:g}% (its damage "
                                f"effectiveness at its gem level; the Shade taken to carry the main skill's modifiers, "
                                f"LOW), one hit a trigger. Row: 0 if that damage is something else. No trigger or no "
                                f"yardstick: 0{ASTERISK}"),
                      "play": f"Press Duplicity into the boss's attacks: its Shade hits back each time{ASTERISK}"})
    # (NEWS1, R101-17) Shadow Extraction's next hit consumes the Engulf for its Backstab (counted above), so no explosion
    if (main.name not in (dup.BLADE_OF_NIGHT, dup.DUPLICITY, SHADOW_EXTRACTION)
            and dup._group(build, dup.DUPLICITY) is not None):
        f_dup, _all, f_how = engulfs_left(build, main, stats)  # (A67-404: a side Shadow Extraction's first)
        explosions, how = dup.engulf_explosions(read, main.name, baited * f_dup)
        explosions = min(explosions, baited * f_dup)
        if f_how:
            how = f"{how or 'none'}; {f_how}"
        grasp_pct, grasp_how = dup.engulf_pct(dup.gem_level(build))  # (GEMR39: at Duplicity's gem level, not 94%)
        each = hit * grasp_pct / own if own > 0 else 0.0
        dps = explosions * each
        added += dps
        notes.append({"label": f"Duplicity's Engulf in Darkness explosions{ASTERISK}", "value": f"{dps:,.0f} DPS",
                      "confidence": "LOW",
                      "basis": (f"each Duplicity trigger ({baited:.3f}/s) Engulfs the boss for 6 s; it explodes on the "
                                f"build's own Immobilises: {explosions:.3f}/s ({how or 'no trigger'}), each "
                                f"{grasp_how} against {main.name}'s {own:g}% (its damage effectiveness at its gem "
                                f"level), {each:,.0f} (the same modifiers taken to apply, LOW). No Immobilise or no trigger: "
                                f"0{ASTERISK}"),
                      "play": f"Immobilise the boss (Freeze, Electrocute, Pin, Heavy Stun) while Duplicity's Engulf is on it{ASTERISK}"})
    # (MECHR16) Engulf explosions from Null Trap / a side Blade of Night / the dagger mod, and side groups' Shade hits
    try:  # (MECHR67, D67: the boss is Blinded while Engulfed: conditions' Blinded box reads it, a resolve behind)
        build.engulf_up = engulf_share(build, main, stats)
    except AttributeError:  # (a test double without attributes)
        pass
    for part_notes, part_added in (engulf_side_model(build, main, stats), side_shade_model(build, main, stats)):
        notes += part_notes
        added += part_added
    # (R10 NEWD1) Echoing Strikes' afterimages of the main Strike (echoing.py), in this function's added DPS
    from builder.preview.echoing import echo_model

    _echo_mods, echo_notes, echo_added = echo_model(build, main, stats)
    added += echo_added
    notes += echo_notes
    from builder.preview.plunge import plunge_model  # (R10 NEWD1: Blade Plunge's Buried Blade explosions)

    _plunge_mods, plunge_notes, plunge_added = plunge_model(build, main, stats)
    added += plunge_added
    notes += plunge_notes
    from builder.preview.intimidate import intimidate_model  # (R10 NEWD1: Intimidate's Empowered Shockwaves)

    intim_mods, intim_notes, intim_added = intimidate_model(build, main, stats)
    mods += intim_mods
    added += intim_added
    notes += intim_notes
    from builder.preview.rain import rain_model  # (R10 NEWD1: Rain of Steel, Glory-gated by the build's Heavy Stuns)

    rain_mods, rain_notes, rain_added = rain_model(build, main, stats)
    mods += rain_mods
    added += rain_added
    notes += rain_notes
    from builder.preview.buried import seething_model  # (R10 NEWD1: Seething Metal's swords from the build's Blades)

    _seething_mods, seething_notes, seething_added = seething_model(build, main, stats)
    notes += seething_notes
    added += seething_added  # (MECHR15: 1.0's swords, in place of PoB's entry)
    from builder.search.r10_models10 import blade_presence_model  # (R10 MODEL11: 1.0's Buried Blades in your Presence)

    blade_mods, blade_notes, _blade_added = blade_presence_model(build, main, stats)
    mods += blade_mods
    notes += blade_notes
    from builder.search.r10_models10 import bleed_per_hit_model  # (R10 MODEL11: 1.0's Bleeding per Hit Recently)

    bleed_mods, bleed_notes, _bleed_added = bleed_per_hit_model(build, main, stats)
    mods += bleed_mods
    notes += bleed_notes
    from builder.search.r10_models10 import bleed_consumed_model  # (R10 MODEL12: 1.0's "if consumed Bleeding Recently")

    consumed_mods, consumed_notes, _consumed_added = bleed_consumed_model(build, main, stats)
    mods += consumed_mods
    notes += consumed_notes
    from builder.preview.master_at_arms import maa_model  # (R10 NEWD1: the Master at Arms, 1.0 preview)

    maa_mods, maa_notes, maa_added = maa_model(build, main, stats)
    mods += maa_mods
    added += maa_added
    notes += maa_notes
    from builder.search.mechr1 import ignite_spread_model  # (MECHR35: From the Ashes / Cracklecreep's spread, mapping)

    spread_mods, spread_notes, spread_added = ignite_spread_model(build, main, stats)
    mods += spread_mods
    added += spread_added
    notes += spread_notes
    from builder.preview.knight import knight_model  # (R10 NEWD2: the Knight, 1.0 preview)

    knight_mods, knight_notes, knight_added = knight_model(build, main, stats)
    mods += knight_mods
    added += knight_added
    notes += knight_notes
    from builder.preview.new_nodes import new_nodes_model  # (R10 NEWD2: 1.0 nodes on Infernalist / Acolyte / Blood Mage)

    new_mods, new_notes, new_added = new_nodes_model(build, main, stats)
    mods += new_mods
    added += new_added
    notes += new_notes
    from builder.preview.covenant import covenant_model  # (TREAD1: the Infernalist's Infernal Covenant, 1.0 preview)

    cov_mods, cov_notes = covenant_model(build, main, stats)
    mods += cov_mods
    notes += cov_notes
    from builder.preview.soul import soul_model  # (R10 NEWD3: Soul Extraction's Decay, after new_nodes' Decay sources)

    soul_mods, soul_notes, _soul_added = soul_model(build, main, stats)
    mods += soul_mods
    notes += soul_notes
    from builder.preview.weapon_rule import weapon_rule_model  # (R10 NEWD1: Cyclone's Dual Swords or Two Hand Sword)

    rule_mods, rule_notes = weapon_rule_model(build, main)
    if rule_mods:  # (a skill the game refuses with these weapons: nothing beside it either)
        return rule_mods, notes + rule_notes, 0.0
    # (NEWS1) Whispers of the Damned's Empowered Attacks, from the build's own cries (builder/preview/whispers.py)
    from builder.preview.whispers import whispers_model

    cry_mods, cry_notes = whispers_model(build, main, stats)
    mods, notes = mods + cry_mods, notes + cry_notes
    # (NEWS1, R101-32) Contingency Plan refreshes a trap main skill's cooldown (builder/preview/contingency.py)
    from builder.preview.contingency import contingency_model

    plan_mods, plan_notes = contingency_model(build, main, stats)
    mods, notes = mods + plan_mods, notes + plan_notes
    # (NEWS1, 9 Dec) Scrap Collector's Ordnance throws past a trap / grenade main skill's cooldown (traps.scrap_model)
    from builder.preview.traps import scrap_model

    scrap_mods, scrap_notes = scrap_model(build, main, stats)
    mods, notes = mods + scrap_mods, notes + scrap_notes
    # (RECHECK2B) the skills a trap weapon grants (Conduit, Release Toxins), at the build's own trap triggers (traps.py)
    from builder.preview.traps import granted_model

    trap_granted_mods, trap_granted_notes, _trap_granted_added = granted_model(build, main, stats)
    mods, notes = mods + trap_granted_mods, notes + trap_granted_notes
    # (NEWS1, 9 Dec) Blade Vortex's blades from the Impales the build's other skills put on the boss (vortex.py)
    from builder.preview.vortex import vortex_model

    vortex_mods, vortex_notes = vortex_model(build, main, stats)
    mods, notes = mods + vortex_mods, notes + vortex_notes
    # (NEWS1, 9 Dec) the Infiltrator's nodes the build has (provisional, fan wiki: builder/preview/infiltrator.py)
    from builder.preview.infiltrator import infiltrator_model

    infil_mods, infil_notes = infiltrator_model(build, main, stats)
    mods, notes = mods + infil_mods, notes + infil_notes
    # (NEWS1, 9 Dec) the Assassin's nodes beyond the Ambush (official text, RESEARCH103: builder/preview/assassin.py)
    from builder.preview.assassin import assassin_model

    asn_mods, asn_notes = assassin_model(build, main, stats)
    # (FIXUP6) PoB's own Death's Dagger entry, kept only at the build's Prey-kill rate (an entry_cut the caller tallies);
    # its note replaces the card-only one assassin_model leaves
    from builder.preview.assassin import DEATHS_DAGGER, deaths_dagger_entry

    dagger_notes = deaths_dagger_entry(build)
    if dagger_notes:
        asn_notes = [n for n in asn_notes if not str(n.get("label", "")).startswith(DEATHS_DAGGER)]
    mods, notes = mods + asn_mods, notes + asn_notes + dagger_notes
    # (R10 NEWS2) the Shadow's virtual ascendancy: the node lines PoB parses, Stolen Sight's buff, the allocation's note
    from builder.preview.shadow import shadow_model

    shadow_mods, shadow_notes = shadow_model(build, main, stats)
    mods, notes = mods + shadow_mods, notes + shadow_notes
    if added > 0:
        mods.append(models.added_input("PreviewSkills", added))
    return mods, notes, added
