"""Soul Extraction (1.0 preview; R10 NEWD3, coverage row 972; the manager 10 Dec 03:31). 1.0.0 line 119 "New Occult Skill:
Soul Extraction"; line 972 "Tear the souls of enemies in front of you, dealing Chaos Damage. Removes Decay on the enemy
to do massively increased Damage." poe2db (read 10 Dec 03:40, level 9 only): a channelled Spell, 18.1 Chaos damage a
second, "+334.5 Chaos damage per second if target has Decay", "Removes 334.5 Decay from targets per second". New in 1.0:
not in the 0.5 game files nor PoB (checked: ActiveSkills / GrantedEffects / GrantedEffectStatSets / Stats for
soul_?extraction; PoB src/Data). No other lane models it (checked: git grep of every local branch's builder/ and tests/;
r10/shared_functions.tsv).

The gem (builder/preview/gems.json, installed by lua.py) is a Chaos damage-over-time channel at 18.1 a second, PoB
scaling it with the build's modifiers. The Decay part is here, through MECH147's one Decay reader (models.decay_on_target):
the boss holds Decay a share of the channel from the build's OWN Decay sources (no flat rate) against the Decay this
skill removes; while it does, the skill deals +334.5 a second, a MORE on the skill of 334.5 x share / 18.1 (the two
parts are the same skill's Chaos damage over time, scaled by the same modifiers: MEDIUM). (RECHECK4, 11 Dec: the
bonus and the removal now come from the 1.0 data by level, SOUL_*_PER_MINUTE_10: the bonus is 10x the base, the
removal 308.6 a second at 9; poe2db's card is a row. PoB's base in gems.json still follows Contagion's curve.)

The build's Decay sources (decay_sources): each other enabled group's Contagion / Essence Drain / Profane Ritual at its gem level
(models.decay_per_second_10), at the share of the fight its debuff is on the boss (its uses a second,
conditions.skill_use_rate: its cooldown, else once a duration, else the search's press choice, x its duration, capped
at 1); and the per-hit sources the 1.0 nodes set this pass (build.decay_sources: Herald of Chayula). Profane Decay
(Decaying Hex) is not counted here (its rate lives in MECH's support_dots: an UNDERCOUNT, said in the row).
"""

from __future__ import annotations

import re
from typing import Any

from builder.preview import ASTERISK

SOUL_EXTRACTION = "Soul Extraction"
SHOWN_LEVEL = 9
BASE_PER_S, DECAY_BONUS_PER_S, DECAY_REMOVED_PER_S = 18.1, 334.5, 334.5
# PoB ContagionPlayer's base_chaos_damage_to_deal_per_minute, levels 1-40 (vendor/PathOfBuilding-PoE2 act_int.lua)
CONTAGION_CURVE = (117, 169, 245, 332, 431, 544, 674, 822, 991, 1184, 1405, 1658, 1949, 2282, 2664, 3103, 3608, 4190,
                   4861, 5635, 6529, 7564, 8763, 10154, 11769, 13647, 15835, 18386, 21366, 24850, 28932, 33719, 39344,
                   45961, 53760, 62964, 73844, 86728, 102007, 120158)


# (RECHECK4, 11 Dec, the 1.0 files: DIFFERENT) SoulExtractionPlayer's per-level BaseResolvedValues (snapshot-27312575,
# GrantedEffectStatSetsPerLevel), a minute's: base_chaos_damage_to_deal_per_minute (floats 1), ..._if_target_has_decay
# (floats 10: EXACTLY 10x the base at every level) and base_decay_to_consume_per_minute (floats 10 at 1, 13.6 at 10, 17.6
# at 20: grows faster than the damage). At level 9: 23.4 / 233.8 / 308.6 a second, where poe2db's card read 18.1 / 334.5 /
# 334.5. The game data wins (the manager's ruling, 11 Dec 10:20; both written down). So the Decay MORE is 10 x the share
# (was 334.5 / 18.1 = 18.5 x: an OVERCOUNT x1.85), and the removal is its own table (more removed at high levels: a
# lower share). PoB's base damage still comes from gems.json (poe2db's 18.1 at 9 x Contagion's curve: x0.77 of the
# data's 23.4 at 9, x0.67 at 20: an UNDERCOUNT of the base, FOR the gem row's owner; a PoB-installed value, not
# changed here). The MORE is a ratio on PoB's base, so it holds whatever the base.
SOUL_BASE_PER_MINUTE_10 = (155, 227, 331, 451, 590, 751, 937, 1153, 1403, 1693, 2029, 2421, 2876, 3406, 4024, 4746, 5590,
                           6578, 7736, 9096, 10695, 12578, 14799, 17423, 20528, 24208, 28578, 33776, 39969, 47362, 56202,
                           66792, 79504, 94792, 113211, 135448, 162347, 194949, 234545, 282733)
SOUL_BONUS_PER_MINUTE_10 = (1554, 2271, 3308, 4509, 5899, 7508, 9370, 11528, 14028, 16928, 20294, 24207, 28758, 34060,
                            40241, 47459, 55898, 65777, 77360, 90958, 106948, 125779, 147990, 174230, 205280, 242085,
                            285785, 337761, 399692, 473616, 562016, 667924, 795043, 947915, 1132110, 1354479, 1623466,
                            1949492, 2345452, 2827329)
SOUL_REMOVED_PER_MINUTE_10 = (1554, 2361, 3573, 5050, 6843, 9010, 11619, 14755, 18516, 23021, 28412, 34858, 42562, 51771,
                              62777, 75935, 91673, 110506, 133059, 160087, 190368, 226402, 269341, 320582, 381821,
                              455119, 542991, 648502, 775403, 928288, 1101552, 1309130, 1558285, 1857914, 2218935,
                              2654780, 3181993, 3821005, 4597087, 5541566)


def soul_per_second_10(level: float) -> tuple[float, float, float]:
    """(RECHECK4) (base Chaos a second, + while the target has Decay, Decay removed a second) at gem `level` (1.0 data)."""
    at = min(max(int(round(level or 20)), 1), len(SOUL_BASE_PER_MINUTE_10)) - 1
    return (SOUL_BASE_PER_MINUTE_10[at] / 60, SOUL_BONUS_PER_MINUTE_10[at] / 60, SOUL_REMOVED_PER_MINUTE_10[at] / 60)


def level_ratio(level: float) -> float:
    """Contagion's curve at `level` over its level 9 (the card's level)."""
    at = min(max(int(round(level or 20)), 1), len(CONTAGION_CURVE))
    return CONTAGION_CURVE[at - 1] / CONTAGION_CURVE[SHOWN_LEVEL - 1]


def _gem_level(group: dict | None, name: str, default: float = 20.0, build: Any = None) -> float:
    """The level of `name`'s gem in `group`. (MECHR66, an UNDERCOUNT) With `build`, PoB's own for that group's copy (the
    bridge's activeSkills gemLevel: the build's "+N to Level of all ... Skills" lines applied), as GEMR39's readers take it: the
    Decay sources, the removers and Herald of Chayula read the bare gem's."""
    if build is not None and group is not None:
        from builder.search import models

        try:
            level = max((models.number(r.get("gemLevel")) for r in build.call("activeSkills")["skills"]
                         if r.get("name") == name and r.get("group") == group.get("index")), default=0.0)
        except Exception:  # noqa: BLE001 (a stand-in build: the gem's own)
            level = 0.0
        if level > 0:
            return level
    for gem in (group or {}).get("gems") or []:
        if gem.get("name") == name:
            return float(gem.get("level") or default)
    return default


# (GEMR30, the manager's 13:05 decision: GEMR30 owns these hunks; MECHR26 row 418, an UNDERCOUNT) The Decay support (1.0
# sup_int.lua SupportDecayPlayer, requires AppliesDecay: Contagion / Essence Drain / Profane Ritual; "Supports Skills that
# inflict Decay, causing the Skill to apply more Decay but deal less damage") carries support_decay_decay_inflicted_+%_final
# 100: 100% MORE Decay inflicted by the skills it supports (a final multiplier, apart from the tree's "increased Decay
# inflicted" below). No reader before (checked: git grep "support_decay_decay_inflicted" / "Decay support" over gem-10,
# mech-r1, parse-3, items-17, roles-1, fixup-2, pbexport-8, main: none; PoB maps it nowhere). Its 25% less damage is the
# bridge's (cd9fa8706). Read per group: a source group holding an enabled Decay support inflicts x2.
DECAY_SUPPORT = "Decay"
DECAY_SUPPORT_MORE = 100.0  # (support_decay_decay_inflicted_+%_final, game 27464856; the gem has one level)


def decay_support_more(group: dict | None) -> float:
    """The Decay support's x(1 + 100%) on a group's Decay inflicted where it is socketed and enabled there, else 1."""
    held = any(g.get("name") == DECAY_SUPPORT and g.get("enabled", True) for g in (group or {}).get("gems") or [])
    return 1 + DECAY_SUPPORT_MORE / 100 if held else 1.0


def decay_sources(build: Any) -> tuple[list[tuple[str, float, float]], list[str]]:
    """([(name, Decay a second, share of the fight on the boss)], how) of the build's Decay sources (the note above)."""
    from builder.search import conditions, models

    out = list(getattr(build, "decay_sources", None) or [])
    how = [f"{n} {r:,.1f}/s (the 1.0 node, its hits)" for n, r, _ in out]
    main = (build.main_group() or {}).get("index")
    choices = models.press_choices(build)
    for group in build.groups():
        if not group.get("enabled", True) or group.get("index") == main:
            continue
        skills = [s.get("name") for s in group.get("skills") or []]
        for at, name in enumerate(skills, start=1):
            # (RECHECK4, AUDIT80 A80-11: the 1.0 table's sources, Essence Drain included; was DECAY_PER_SECOND_10, the
            # notes' ends, which hold no Essence Drain. Profane Decay stays out: its rate is MECH's support_dots', said.)
            if name not in models.DECAY_PER_MINUTE_LEVELS_10 or name == models.PROFANE_DECAY:
                continue
            level = _gem_level(group, name, build=build)
            per = models.decay_per_second_10(name, level)
            support_more = decay_support_more(group)  # (GEMR30: the Decay support's 100% more Decay inflicted)
            per *= support_more
            rate = (build.call("useRates", indices=[group["index"]], actives=[at])["rates"] or [{}])[0]
            uses, why, _low = conditions.skill_use_rate(rate, choices)
            seconds = models.number(rate.get("duration"))
            up = min(1.0, uses * seconds) if seconds > 0 else 0.0
            if per > 0 and up > 0:
                out.append((name, per, up))
            how.append(f"{name} level {level:g}: {per:,.1f} Decay/s"
                       + (f" (x{support_more:g}: the Decay support's {DECAY_SUPPORT_MORE:g}% more Decay inflicted)"
                          if support_more != 1 else "")
                       + f" x {up:.0%} on the boss ({uses:.3f} uses/s: {why}; {seconds:g} s each)")
    inc, inc_how = decay_inflicted(build)  # (TREAD4: the 1.0 tree's "N% increased Decay inflicted")
    if inc and out:
        out = [(n, r * max(0.0, 1 + inc / 100), s) for n, r, s in out]
        how.append(inc_how)
    from builder.search import missing10

    passed, passed_how = missing10.passed_decay(build, out)  # (MISSING10 U112: Necrolyte, from the adds that die beside the boss)
    if passed > 0:
        out.append(("Necrolyte", passed, 1.0))
    if passed_how:
        how.append(passed_how)
    return out, how


# (MECHR58 row 1) The Decay removers' own rates (persist_press.DECAY_REMOVERS; checked by meaning there, MECHR57's
# decay_meaning.txt): base_decay_to_consume_per_minute by gem level 1-20 (the 1.0 overlay game-27491293
# Data/Skills/act_int.lua: SoulExtractionPlayer's set "Soul Extraction" = SOUL_REMOVED_PER_MINUTE_10 above; SoulrendPlayer's
# set "Damage over Time", its debuff (base_skill_effect_duration 800 ms; BuffDefinitions soulrend carries the matching
# base_decay_lost_per_minute)). Soul Extraction removes while it channels; Soulrend while its debuff is on the boss.
SOULREND = "Soulrend"
SOULREND_REMOVED_PER_MINUTE_10 = (1036, 1574, 2382, 3367, 4562, 6006, 7746, 9837, 12344, 15348, 18941, 23238, 28375,
                                  34514, 41851, 50623, 61115, 73671, 88706, 106725)
SOULREND_DEBUFF_S = 0.8  # (base_skill_effect_duration 800 on its Damage over Time set: the game's, used where PoB's row gives none)
REMOVED_PER_MINUTE_10 = {SOUL_EXTRACTION: SOUL_REMOVED_PER_MINUTE_10, SOULREND: SOULREND_REMOVED_PER_MINUTE_10}


def decay_remover_drains(build: Any, skip: tuple = ()) -> tuple[list[tuple[str, float, float]], list[str]]:
    """(MECHR58 row 1) ([(remover, Decay removed a second while removing, share of the fight it removes on the boss)],
    how) for the build's enabled non-main groups (and none in `skip`, group indices) holding a Decay remover: its
    level's rate (REMOVED_PER_MINUTE_10) x its uses a second at the rate the side-hit readers take (assumptions._skill_hits
    with per_hit False: its use rate, the press model's share, its hit chance) x each use's removing seconds (Soulrend:
    PoB's debuff duration, else the game's 0.8 s; Soul Extraction: one use's channel time, 1 / its speed). No row or no
    uses: not a drain (0, said). A Soulrend's Repeats re-apply the same debuff within the use (not added)."""
    from builder.search import assumptions, models

    out: list[tuple[str, float, float]] = []
    how: list[str] = []
    main = (build.main_group() or {}).get("index")
    press = getattr(getattr(build, "objective", None), "press_scales", None) or {}
    for group in build.groups():
        if not group.get("enabled", True) or group.get("index") == main or group.get("index") in skip:
            continue
        for at, active in enumerate(group.get("skills") or [], start=1):
            name = active.get("name")
            table = REMOVED_PER_MINUTE_10.get(name)
            if not table:
                continue
            level = _gem_level(group, name, build=build)
            per = table[min(max(int(round(level)), 1), len(table)) - 1] / 60.0
            uses, row = assumptions._skill_hits(build, group, at, press, per_hit=False)
            if name == SOULREND:
                each = models.number(row.get("duration")) or SOULREND_DEBUFF_S
            else:
                speed = models.number(row.get("speed"))
                each = 1.0 / speed if speed > 0 else 0.0
            share = min(1.0, max(uses, 0.0) * each)
            if per > 0 and share > 0:
                out.append((name, per, share))
            how.append(f"{name} level {level:g}: removes {per:,.1f} Decay/s x {share:.0%} of the fight ({uses:.3f} "
                       f"uses/s x {each:.2f} s each)")
    return out, how


def decay_after_removers(build: Any, sources: list[tuple[str, float, float]], skip: tuple = ()
                         ) -> tuple[list[tuple[str, float, float]], str]:
    """(MECHR58 row 1) (`sources` as the Herald's explosions get them after the build's Decay removers, how; "" when no
    remover drains: models.decay_pool_split)."""
    from builder.search import models

    try:
        drains, _how = decay_remover_drains(build, skip)
    except Exception as error:  # noqa: BLE001 (said in the row, not silent: the whole pool, as before)
        return list(sources), f"the build's Decay removers not read ({type(error).__name__}): the whole pool"
    left, _eaten, how = models.decay_pool_split(sources, drains)
    return left, how

# (R10 TREAD4, 1.0 PREVIEW tree GGG 73854d1; CLAIMS part D) The 1.0 tree's Decay smalls "N% increased Decay inflicted" (nine
# "Decay" nodes at 17%; 1.0.0 line 824 "12 new Decay Passive Skills"): more Decay a second from each of the build's sources
# above, so the boss holds Decay a larger share against the Decay a channel removes (models.decay_on_target). Read from
# the build's own passive and item lines (bridge.sourceLines); "per 100 maximum Life" forms are not this line.
DECAY_INFLICTED = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Decay inflicted$", re.I)
# (GEMR34; MECHR39's note FOR gem-10, an UNDERCOUNT: PoB 1.0 doesn't read it, ITEMS28 POE2T33051) Rathpith Globe's 1.0
# outcome UniqueMutatedVaalDamageOverTimeAndDecayPerLife1 "3% increased Decay inflicted per 100 maximum Life" (stat
# decay_inflicted_+%_per_100_max_life): N x floor(your maximum Life / 100) % on the same sum, PoB's stats Life. mech-r1
# reads the sibling Minion outcome (mechr1.per_life_minion_mods) and leaves this line here: one reader.
DECAY_INFLICTED_PER_LIFE = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Decay inflicted per (\d+) maximum Life$",
                                      re.I)


def decay_inflicted(build: Any) -> tuple[float, str]:
    """(summed % increased Decay inflicted, how) from the build's lines (the note above); 0 when they can't be read."""
    try:
        texts = [str(e["text"]) for e in build.call("sourceLines")["lines"]]
    except Exception as error:  # (said in the row, not silent)
        return 0.0, f"increased Decay inflicted not read ({type(error).__name__})"
    total = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
                for t in texts if (m := DECAY_INFLICTED.match(t.strip())))
    per_life = [m for t in texts if (m := DECAY_INFLICTED_PER_LIFE.match(t.strip()))]
    life_how = ""
    if per_life:
        try:
            life = float(build.call("stats", fields=["Life"]).get("Life") or 0)
        except Exception:  # (a stand-in build without stats: the per-Life lines count 0, said)
            life = 0.0
        add = sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1) * (life // float(m.group(3)))
                  for m in per_life if float(m.group(3)) > 0)
        total += add
        life_how = f" ({add:+g}% of it from the per-maximum-Life lines at {life:,.0f} Life)"
    return total, (f"x{max(0.0, 1 + total / 100):.2f} on each: {total:+g}% increased Decay inflicted (the build's "
                   f"lines){life_how}")


def soul_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, 0) for Soul Extraction as the main skill: its Decay bonus as a MORE at the boss's Decay share."""
    from builder import rules10
    from builder.search import models

    if main is None or getattr(main, "name", None) != SOUL_EXTRACTION or not rules10.on():
        return [], [], 0.0
    level = _gem_level(build.main_group(), SOUL_EXTRACTION, build=build)
    ratio = level_ratio(level)
    base, bonus, removed = soul_per_second_10(level)  # (RECHECK4: the 1.0 data; poe2db's card is the row below)
    try:
        sources, how = decay_sources(build)
    except Exception as error:  # (said in the row, not silent)
        sources, how = [], [f"the build's Decay sources not read ({type(error).__name__})"]
    # (MECHR66, a small OVERCOUNT; MECHR65's named gap) Dreamer's Wrath pressed beside the channel leaves the boss immune to
    # Decay for a second a press (persist_press.decay_kept's note): that second's Decay never lands, for this skill either.
    from builder.search import persist_press

    kept, kept_how = persist_press.decay_kept(persist_press.rate_of(build, persist_press.DREAMERS_WRATH), (SOUL_EXTRACTION,))
    if kept < 1.0:
        sources, how = [(n, r * kept, u) for n, r, u in sources], [*how, f"Dreamer's Wrath beside it: {kept_how}"]
    share, share_how = models.decay_on_target(sources, removed)
    more = bonus * share / base if base > 0 else 0.0
    mods = [models.raw_mod("Damage", "MORE", round(100 * more, 3), main.name, tag="SoulExtraction")] if more > 0 else []
    card = models.decay_on_target(sources, DECAY_REMOVED_PER_S * ratio)[0]  # (poe2db's card on Contagion's curve)
    card_more = DECAY_BONUS_PER_S / BASE_PER_S * card
    notes = [{
        "label": f"Soul Extraction: Decay removed for more damage{ASTERISK}", "value": f"x{1 + more:.2f}",
        "confidence": "LOW",
        "basis": (f"level {level:g} (the 1.0 data, RECHECK4): {base:,.1f} Chaos a second, "
                  f"+{bonus:,.1f} while the boss has Decay (10x the base), {removed:,.1f} Decay removed a second. Sources: "
                  + ("; ".join(how) if how else "none")
                  + f". {share_how}. So x{1 + more:.2f} on its damage over time (both parts the same skill's Chaos DoT). "
                  f"Rows: Decay held all channel x{1 + bonus / base:.2f}; no Decay source x1.00; poe2db's level-9 card "
                  f"(18.1 / +334.5 / 334.5 removed, on Contagion's curve) x{1 + card_more:.2f}. Not counted: Profane Decay "
                  f"(Decaying Hex; MECH's rate: an UNDERCOUNT)"
                  f"{ASTERISK}"),
        "play": (f"Keep Decay on the boss (Contagion, Profane Ritual, Herald of Chayula's hits) while you channel Soul "
                 f"Extraction: without Decay x1.00; with your sources x{1 + more:.2f}{ASTERISK}")}]
    return mods, notes, 0.0
