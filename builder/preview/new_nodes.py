"""The six 1.0 ascendancy nodes added to EXISTING ascendancies (R10 NEWD2; the manager, 9 Dec 23:49 job (2); RESEARCH103
R103-4, research/ascendancies-1-0-official-r103.md: poe2db's datamined skill cards, MEDIUM; the node pages are 404, so
the nodes' own text and places aren't known). 1.0.0 lines 747 (Blood Mage: Dominion of Blood), 754-756 (Infernalist:
the Infernal Hound's Command, Loyal Pack, Vassal of K'Tash), 784-786 (Acolyte of Chayula: Order of the Keepers, Shared
Teachings, Herald of the Dreamer). Every line "subject to change": RE-CHECK at the 11 Dec data.

PoB 0.5 has these ascendancies but not these nodes, so a build takes one as a VIRTUAL node (build.new_nodes): it costs one
ascendancy point (LOW: the node's place and any small before it are unknown), which the tree's ascendancy round then
leaves free (Tree.ascendancy_points), and this module applies its effect. choose() (Tree.ascendancy_round) tries each
node for a point of the PoB allocation (its cheapest leaf) and keeps it only when the build scores higher.

Modelled (from the build's own sources, no flat rates):
- The Infernal Hound's Command: Instability (1.0.0 line 754, also without Loyal Pack): "Command one of your Infernal Hounds
  to charge at a target, leap at it and explode", 1632-2447 Fire (poe2db L20). Each hound explodes once a revival: the
  non-Companion 7.5 s (1.0.0 line 589: "Non-Companion Minions will continue to revive after 7.5 seconds"; the hound is no
  longer a Companion, line 754); 1 hound with Loyal Hellhound, 3 with Loyal Pack ("Summon 2 additional Infernal
  Hounds"). A press takes COMMAND_CAST of the player's time (LOW); pressed only when an explosion beats what the main skill
  deals in that time (the build plays to feed it, or doesn't press).
- Dreamer's Path (Shared Teachings): 531-797 Chaos around you, 1 s cooldown, instant; it sacrifices the Keeper of the Flame
  (Order of the Keepers), which revives on the Companion's 15 s timer (1.0.0 line 589; the card's "short delay", LOW):
  one use a Keeper revival; none without the Keeper.
GAPS (rows, 0, said): the explosions' minion / spell damage modifiers (base damage only: an UNDERCOUNT), the Keeper of
the Flame's and the Demon Magus' own DPS (a second build of socketed skills), Flame Training, Dreamer's Wrath (MISSING on
poe2db: Herald of Chayula's explosions need a Killing Blow, so 0 on a boss without it), Dominate's minions (from slain adds
for 15 s at 50% of monster damage). Dominate's Curse on the boss: modelled (RECHECK5B, DOMINATE_CHAOS' note).
"""

from __future__ import annotations

import functools
import os
from copy import deepcopy
from typing import Any, NamedTuple

from builder.preview import ASTERISK
from builder.search.traced import number_cache


class NewNode(NamedTuple):
    name: str
    skill: str  # the granted skill
    requires: str | None  # a PoB node of the ascendancy that must be allocated (the notes' "requires"), or None
    line: str  # 1.0.0 line


NEW_NODES: dict[str, tuple[NewNode, ...]] = {
    "Blood Mage": (NewNode("Dominion of Blood", "Dominate", None, "747"),),
    "Infernalist": (NewNode("Loyal Pack", "Summon 2 additional Infernal Hounds", "Loyal Hellhound", "755"),
                    NewNode("Vassal of K'Tash", "Summon Demon Magus", None, "756")),
    "Acolyte of Chayula": (NewNode("Order of the Keepers", "Keeper of the Flame", None, "784"),
                           NewNode("Shared Teachings", "Dreamer's Path", None, "785"),
                           NewNode("Herald of the Dreamer", "Herald of Chayula", None, "786")),
}
# (RECHECK2, 11 Dec: the installed 1.0 tree, PassiveSkills + graph in snapshot-27312575) each of the six sits behind a
# small: Dominion of Blood 65518 <- 47442 <- Sanguimancy; Loyal Pack 10694 <- 770 <- Loyal Hellhound; Vassal of K'Tash
# 13174 <- 23880 <- start; Order of the Keepers 18826 <- 17923 <- start; Shared Teachings 41076 <- 25779 <- Order of the
# Keepers; Herald of the Dreamer 34817 <- 32771 <- start. So each costs 2 points (Shared Teachings 2 after Order of the
# Keepers). This virtual path (the 0.5 tree under the 1.0 rules only; tree 1_0 allocates the real nodes) still charges
# one point: an UNDERCOUNT of the cost, said in CONFIDENCE. Shared Teachings already scores 0 without Order of the Keepers.
CONFIDENCE = ("MEDIUM (poe2db's datamined 1.0 skill cards, R103-4); the node's cost here one point, the 1.0 tree's two "
              "(each behind a small; Shared Teachings after Order of the Keepers: RECHECK2), an UNDERCOUNT of the cost")

HELLHOUND = "Loyal Hellhound"
HOUND_EXPLOSION = (1632.0, 2447.0)  # (poe2db 1.0, 9 Dec 2026, provisional) Command: Instability, L20
# (RECHECK2, 11 Dec) the installed 1.0's KeywordPopups [Reviving]: "Each Minion that dies adds up to 8 seconds to the
# Reviving Minion timer": the 1st death starts it at 8 s, the 2nd adds 4 (8/2), the 3rd 2.67 ...; [Companion]: Companions
# are Reviving Minions. So a lone death revives after 8 s, the hound's (was 7.5, 1.0.0 line 589: a small OVERCOUNT) and
# the Keeper's (was the 15 s Companion timer: an UNDERCOUNT). (RECHECK2B, AUDIT80 A80-15) Several deaths share ONE timer:
# k deaths since it started revive together after revive_timer(k) = 8 x (1 + 1/2 + ... + 1/k) s, so 3 hounds pressed
# together come back after 14.67 s, not 8 s each (was 3 / 8 = 0.375 presses a second: an OVERCOUNT x1.83 at 3 hounds;
# checked: data/snapshot-27312575 KeywordPopups 'Reviving' text). (MECHR60, an UNDERCOUNT of that reading) The timer never
# stands above its maximum: the same popup ends "with each addition to the timer capped at the maximum 8 seconds" (no
# addition is above 8, so it can only mean the timer), and GGG's 0.2.0e line 120, the rule's own patch note, says "still
# capped to a max of 7.5 seconds". So the hounds pressed one after another (COMMAND_CAST apart) are back 8 s after the
# LAST press: 10 s for 3, 0.3 presses a second (MEDIUM-HIGH on the cap, LOW on the presses' spacing). Not modelled: the
# build's OTHER minions' deaths, which join the same timer and would lengthen it (LOW, an OVERCOUNT where the boss kills them).
HOUND_REVIVE = 8.0
COMMAND_CAST = 1.0  # (LOW: the hound Command's own use time isn't on its card; models.COMMAND_CAST, Packleader's 1.0 s)
DREAMERS_PATH = (531.0, 797.0)  # (poe2db 1.0, 9 Dec 2026, provisional) L20
# (RECHECK2, 11 Dec) the installed 1.0 data: HeraldOfChayulaExplosionPlayer's CONSTANT skill_deal_X_chaos_damage_per_
# decay_consumed = 1 ("Deals 1 Chaos damage per Decay Consumed"), no per-level stat (checked: its GrantedEffectStatSets
# row's ConstantStats and every GrantedEffectStatSetsPerLevel row of the set: no float / additional stat). poe2db's L20
# "13" isn't in the files: kept as a row (was the headline: an OVERCOUNT x13 if the files are right).
WRATH_PER_DECAY = 1.0
WRATH_PER_DECAY_POE2DB = 13.0
DREAMERS_PATH_COOLDOWN = 1.0
KEEPER_REVIVE = 8.0  # (RECHECK2: KeywordPopups [Reviving], a lone death; was 1.0.0 line 589's 15 s Companion timer)
# (FIX3, U615; an UNDERCOUNT of the blast, an OVERCOUNT of its pace and of a fighting Keeper) The engine has the skill
# (ChayulaCloneBodySwapPlayer: a Spell of 1 s cooldown and no cast time, which it gives no uses a second, so its whole blast counted
# nothing) with your Spell damage, its supports, crits and the boss's resistance in its AverageDamage: that is one blast. The pace: the
# Keeper is a Companion (ChayulaClonePlayer: types Companion, CreatesCompanion; "Summon a Reviving Companion"), and "Companions now have
# a separate Revival Timer, reviving after 15 seconds" (1.0.0 line 593; the game's constant global_companion_resummon_time_ms 15000), so
# one blast each models.revive_seconds. And each blast "sacrifices" him: a Keeper who holds skills of his own can't both fight and be
# blown up at each revival, so the better of the two counts. POE2_DREAMERS_PATH=0: the bare base damage each 8 s, as before.
DREAMERS_PATH_OWN = os.environ.get("POE2_DREAMERS_PATH", "1") != "0"
DREAMERS_PATH_NAME, KEEPER_NAME = "Dreamer's Path", "Keeper of the Flame"


def dreamers_path(build: Any, stats: dict) -> dict:
    """{"hit", "hit_how", "every", "every_how", "keeper" (his own DPS with the skills he holds), "counted" (what the engine counts of the
    blast already)}; hit 0 where the engine has no such skill (a virtual node)."""
    from builder.search import models

    out = {"hit": 0.0, "hit_how": "", "every": models.COMPANION_REVIVE_SECONDS, "every_how": "", "keeper": 0.0, "counted": 0.0}
    try:
        groups = [g for g in build.groups() if g.get("enabled", True)]
        rows = build.call("activeSkills")["skills"]
    except Exception:  # noqa: BLE001 (a stand-in build without skill rows: the base damage at the Companions' timer)
        return out
    for group in groups:
        for n, skill in enumerate(group.get("skills") or [], 1):
            if skill.get("name") != DREAMERS_PATH_NAME:
                continue
            for row in build.call("setRates", index=group["index"], active=n).get("sets") or []:
                hit = models.number(row.get("AverageDamage"))
                if hit > out["hit"]:
                    out.update(hit=hit, hit_how="the engine's own hit: your Spell damage, its supports, Critical Hits and the boss's "
                                                "resistance in",
                               counted=models.number(row.get("TotalDPS")) if group.get("fullDPS") else 0.0)
    keepers = [models.Skill.of(r) for r in rows if r.get("name") == KEEPER_NAME and not r.get("disabled")]
    if any(k.summon for k in keepers):
        out["every"], out["every_how"] = models.revive_seconds([k for k in keepers if k.summon], stats)
    his = {x.get("name") for g in groups if any(y.get("name") == KEEPER_NAME for y in g.get("gems") or []) for x in g["gems"]
           if x.get("enabled", True) and not x.get("support")} - {KEEPER_NAME}
    if his:
        out["keeper"] = sum(models.number(e.get("dps")) * models.entry_count(e.get("count"))
                            for e in build.call("stats", fields=["SkillDPS"]).get("SkillDPS") or [] if e.get("name") in his)
    return out


def _rules_on() -> bool:
    from builder import rules10

    return rules10.on()


def _real_tree() -> bool:
    from builder.preview import real_tree

    return real_tree()


def grants() -> list[tuple[str, str, str]]:
    """(MAINRULE3) (node, granted skill, ascendancy) for the virtual nodes, where they are virtual (the 1.0 rules on the
    0.5 tree). The search's "who grants this skill" map (Context.granted_by) and the form's granted list read the tree,
    where these nodes aren't: a required Herald of Chayula (under 1.0 only Herald of the Dreamer grants it: no cut gem,
    data10.live_entry 'passive: Herald of the Dreamer (AscendancyMonk3Notable9)') was refused as granted by nothing
    (POE2T35264). On tree 1_0 the real nodes carry their own lines: none here."""
    if not _rules_on() or _real_tree():
        return []
    return [(n.name, n.skill, ascendancy) for ascendancy, nodes in NEW_NODES.items() for n in nodes]


def taken(build: Any, ascendancy: str | None) -> list[str]:
    """The virtual nodes the build holds for `ascendancy` (none under the 0.5 rules or for another ascendancy). (GGG1) On
    PoB's tree 1_0 the six are real nodes: the ones PoB has allocated (PoB parses none of their lines: real-PoB probe
    POE2T19663, scratch/ggg1/work/tree10_unparsed.tsv, so this module's models stay the only reading of them)."""
    if not _rules_on() or ascendancy not in NEW_NODES:
        return []
    if _real_tree():
        _ascendancy, held = _facts(build)
        return [n.name for n in NEW_NODES[ascendancy] if n.name in held]
    names = {n.name for n in NEW_NODES[ascendancy]}
    return [n for n in getattr(build, "new_nodes", None) or [] if n in names]


def points(build: Any, ascendancy: str | None) -> int:
    """Ascendancy points the virtual nodes hold (GGG1: none on tree 1_0, where PoB's own allocation counts them)."""
    if _real_tree():
        return 0
    return len(taken(build, ascendancy))


def _facts(build: Any) -> tuple[str | None, set[str]]:
    facts = build.call("facts", fields=[])
    return facts.get("ascendClassName"), {p.get("name") for p in facts.get("passives") or []}


def _config(build: Any, key: str) -> float:
    from builder.search import models

    try:
        return models.number(build.call("getConfig")["input"].get(key))
    except Exception:
        return 0.0


# (GEMR37, MECHR44 / the manager 19 Dec 12:36: an UNDER, the explosion stayed at its level-20 number while PoB's own
# minion damage rose with '+N to Level of all Skills') the Command's explosion is the hound's own skill
# GSPlayerHellHoundSuicideExplode (1.0 export game-27491293 GrantedEffectStatSets 5482: BaseEffectiveness 10,
# IncrementalEffectiveness 0.25, DamageIncrementalEffectiveness 0.0415; one level row, spell_minimum / maximum_base_fire
# damage 0.8 / 1.2 at StatInterpolations 3, the effectiveness kind). PoB's rule for such a stat (CalcTools 185-194, a
# set with under 5 level rows takes the actor's level): round(SkillDamageBaseEffectiveness (3.885209, Data/Misc.lua
# gameConstants) x 10 x (1 + 0.25 (A - 1)) x 1.0415^(A - 1) x 0.8 / 1.2), A the hound's level = PoB's minion level for
# the Summon Infernal Hound gem level (data.minionLevelTable: 2 x the gem level, 40 at 20; CalcActiveSkill 969-974). Checked:
# actor level 1 gives the export's own BaseResolvedValues 31-47, and gem level 20 (minion level 40) gives 1632-2447, exactly
# poe2db's L20 card (HOUND_EXPLOSION). The gem level is PoB's (the bridge's gemLevel, its +level lines applied); unread
# (a stand-in build): HOUND_EXPLOSION, said. Minion damage modifiers: hound_damage_mult below (GEMR37 round 2).
HOUND_EXPLODE_SET = "GSPlayerHellHoundSuicideExplode"
HOUND_SKILL = "Summon Infernal Hound"


def hound_explosion(gem_level: float) -> tuple[float, float, str]:
    """(min, max Fire, how) of the hound's Command explosion at the Summon Infernal Hound gem level (the note above);
    HOUND_EXPLOSION when the level or the export isn't read."""
    from builder.search import models

    level = models.pob_minion_level(int(gem_level)) if gem_level and gem_level >= 1 else 0.0
    got = _explode_at(min(max(level, 1.0), 100.0)) if level else None
    if got is None:
        return (*HOUND_EXPLOSION, "1632-2447 (poe2db L20, provisional: the hound's level or the export not read)")
    lo, hi = got
    return lo, hi, (f"{lo:,.0f}-{hi:,.0f} (the hound's own explosion at minion level {level:g}, gem level "
                    f"{gem_level:g}: PoB's effectiveness rule on the 1.0 export's {HOUND_EXPLODE_SET})")


@number_cache(maxsize=256)
def _explode_at(actor: float) -> tuple[float, float] | None:
    import re
    from builder.pob import data10
    from builder.search import support10_data

    try:
        folder = str(support10_data.newest_game_dir())
        row = next(r for r in support10_data._table(folder, "GrantedEffectStatSets") if r.get("Id") == HOUND_EXPLODE_SET)
        level = next(r for r in support10_data._table(folder, "GrantedEffectStatSetsPerLevel")
                     if r.get("StatSet") == row["_index"])
        text = data10.pob_data_file("Misc.lua").read_text(encoding="utf-8", errors="replace")
        base = float(re.search(r'\["SkillDamageBaseEffectiveness"\] = ([\d.]+)', text).group(1))
    except (OSError, StopIteration, AttributeError, KeyError, ValueError):
        return None
    values = level.get("FloatStatsValues") or []
    if len(values) != 2:
        return None
    eff = (base * float(row.get("BaseEffectiveness") or 1) * (1 + float(row.get("IncrementalEffectiveness") or 0)
           * (actor - 1)) * (1 + float(row.get("DamageIncrementalEffectiveness") or 0)) ** (actor - 1))
    return float(round(eff * values[0])), float(round(eff * values[1]))


def hound_gem_level(build: Any) -> float:
    """PoB's gem level of the build's Summon Infernal Hound (the bridge's gemLevel, +level lines applied); 0 unread."""
    from builder.search import models

    try:
        rows = build.call("activeSkills")["skills"]
    except Exception:  # (a stand-in build)
        return 0.0
    return max((models.number(r.get("gemLevel")) for r in rows if r.get("name") == HOUND_SKILL), default=0.0)


# (GEMR37 round 2, the manager 17:32: an UNDER) the explosion is the hound's own Fire Spell Area hit, which PoB never
# scores (not a PoB skill), so the minion's damage modifiers never reached it: your "Minions deal N% increased Damage"
# lines, the minion's own Damage / Fire / Elemental modifiers. The bridge's useRates minionFireSpellHit reads them off the
# hound's minion actor as PoB applies them (its modDB with your MinionModifier lines: (1 + INC / 100) x MORE over Damage,
# FireDamage, ElementalDamage at a Spell Hit Area cfg; the tool's own model mods left out). Unread (a stand-in build, an
# older bridge): x1, said.
# (GEMR37 round 3, the manager 17:52: the UNDER named here) and the hit's conversion, gains, penetration and crits as
# CalcOffence applies them to a Fire Spell Area hit (the bridge's useRates minionHoundHit): each damage type's share of
# the base Fire (global conversion of Fire scaled to 100%, gains from the unconverted base) x that type's OWN modifiers
# (PoB 1.0 scales a type by its final type's modifiers: calcDamage on the summed base) x (1 - its penetrated resistance)
# (calcPenResist: max(resist - pen, minimum) while resist > minimum; the boss's resistances from the config,
# Physical = enemyPhysicalReduction with no penetration), x the crit effect 1 + chance x (multiplier - 1) (the export's
# SpellCritChance, 0 for this explosion, + the minion's BASE crit, x INC x MORE, capped; the minion's crit multiplier
# with the enemy's SelfCrit terms). (GEMR37 round 4, the manager 18:07) and the boss's side as the hit step reads it:
# each type's resistance from the enemy's mods (calcResistForType: curses, exposure; clamped by the config maximum)
# and its damage taken ((1 + INC) x MORE over DamageTaken / XDamageTaken, + ElementalDamageTaken), and the type's
# Min / Max damage MOREs on the roll. Not read: Physical's armour per hit (the config's reduction), a second conversion
# step (none: the explosion has no skill conversion), resistances 'equal to yours'.
def hound_damage_mult(build: Any) -> tuple[float, str]:
    """(the hound's damage multiplier on its explosion, how) from the bridge's useRates minionFireSpellHit (the note above)."""
    from builder.search import models

    try:
        rows = build.call("activeSkills")["skills"]
        groups = sorted({r.get("group") for r in rows if r.get("name") == HOUND_SKILL and r.get("group") is not None})
        rates = build.call("useRates", indices=groups)["rates"] if groups else []
    except Exception:  # (a stand-in build)
        return 1.0, "its minion damage modifiers not read (x1)"
    got = [models.number(r.get("minionFireSpellHit")) for r in rates if r.get("minionFireSpellHit") is not None]
    if not got or got[0] <= 0:
        return 1.0, "its minion damage modifiers not read (x1)"
    return got[0], f"x{got[0]:.2f} from the hound's minion damage modifiers (PoB's, on a Fire Spell Area hit)"


HOUND_TYPES = ("Physical", "Lightning", "Cold", "Fire", "Chaos")


@functools.cache
def _explode_crit() -> float:
    """The explosion's own base crit chance (%) from the 1.0 export (GrantedEffectStatSetsPerLevel SpellCritChance, in
    hundredths: Spark 900 = 9%); 0 for GSPlayerHellHoundSuicideExplode (checked: game-27491293 row 45775) or unread."""
    from builder.search import support10_data

    try:
        folder = str(support10_data.newest_game_dir())
        row = next(r for r in support10_data._table(folder, "GrantedEffectStatSets") if r.get("Id") == HOUND_EXPLODE_SET)
        level = next(r for r in support10_data._table(folder, "GrantedEffectStatSetsPerLevel")
                     if r.get("StatSet") == row["_index"])
    except (OSError, StopIteration, KeyError, ValueError):
        return 0.0
    return float(level.get("SpellCritChance") or 0) / 100.0


def pen_resist(resist: float, pen: float, minimum: float = 0.0) -> float:
    """CalcOffence's calcPenResist: penetration lowers a resistance above the minimum, never below it."""
    return max(resist - pen, minimum) if resist > minimum else resist


def hound_hit_factor(build: Any, hit: dict, resist_of: Any, lo: float = 1.0, hi: float = 1.0) -> tuple[float, float, str]:
    """(the factor on the explosion's base Fire average before the boss's side, after it, how) from the bridge's
    minionHoundHit `hit` (the note above); resist_of(type) the boss's resistance % where the bridge gives none (an older
    bridge, Physical). (GEMR37 round 4) with the bridge's boss side: each type's resistance from the enemy's mods
    (curses, exposure) and its damage taken; the type's Min / Max damage MOREs on the roll `lo`-`hi`."""
    from builder.search import models

    types = hit.get("types") or {}
    base_crit = _explode_crit()
    chance = (base_crit + models.number(hit.get("critBase"))) * (1 + models.number(hit.get("critInc")) / 100) *         (models.number(hit.get("critMore")) if hit.get("critMore") is not None else 1.0)
    cap = models.number(hit.get("critCap")) or 100.0
    chance = min(max(chance, 0.0), cap, 100.0) / 100.0
    multi = 1.0 if hit.get("noCritMulti") else max(models.number(hit.get("critMulti")), 1.0)
    crit = 1.0 + chance * (multi - 1.0)
    pre = post = 0.0
    parts = []
    for name in HOUND_TYPES:
        row = types.get(name)
        if not row:
            continue
        share, mult = models.number(row.get("share")), max(models.number(row.get("mult")), 0.0)
        lo_more = models.number(row.get("minMore")) if row.get("minMore") is not None else 1.0
        hi_more = models.number(row.get("maxMore")) if row.get("maxMore") is not None else 1.0
        roll = (lo * lo_more + hi * hi_more) / (lo + hi) if lo + hi > 0 else 1.0
        mult *= max(roll, 0.0)
        taken = max(models.number(row.get("taken")), 0.0) if row.get("taken") is not None else 1.0
        config = resist_of(name)
        res = models.number(row.get("resist")) if row.get("resist") is not None else config
        eff = pen_resist(res, models.number(row.get("pen")), models.number(row.get("minPen"))) if name != "Physical" else res
        pre += share * mult
        post += share * mult * (1 - eff / 100) * taken
        if name != "Fire" or share != 1.0 or mult != 1.0 or eff != config or taken != 1.0:
            parts.append(f"{name} {share:.0%} x{mult:.2f}"
                         + (f" through {eff:g}%" + (f" (pen {res - eff:g})" if eff != res else "")
                            + (f" (the boss's {res:g}%, the config's {config:g}%)" if res != config else "") if eff != config else "")
                         + (f", the boss takes x{taken:.2f}" if taken != 1.0 else ""))
    how = "the hit as PoB applies the minion's modifiers: " + ("; ".join(parts) if parts else "all Fire, no modifiers")
    how += (f"; crits {chance:.0%} x{multi:.2f} (x{crit:.3f})" if chance > 0 else
            f"; no crits (the explosion's base crit {base_crit:g}%, no flat crit chance)")
    return pre * crit, post * crit, how


def hound_hit(build: Any) -> dict | None:
    """The bridge's minionHoundHit for the build's Summon Infernal Hound group; None unread (a stand-in, an older bridge)."""
    try:
        rows = build.call("activeSkills")["skills"]
        groups = sorted({r.get("group") for r in rows if r.get("name") == HOUND_SKILL and r.get("group") is not None})
        rates = build.call("useRates", indices=groups)["rates"] if groups else []
    except Exception:
        return None
    got = [r.get("minionHoundHit") for r in rates if isinstance(r.get("minionHoundHit"), dict)]
    return got[0] if got else None


def revive_timer(deaths: int, revive: float = HOUND_REVIVE, cast: float = COMMAND_CAST) -> float:
    """(RECHECK2B, A80-15; MECHR60's cap) seconds from the first of `deaths` presses, `cast` apart, to the revival: the 1st
    death starts the 1.0 Reviving timer at `revive` (8 s), the k-th adds revive / k, and the timer never stands above
    `revive`; every minion dead in that window revives when it ends."""
    left = now = 0.0
    for k in range(1, max(0, int(deaths)) + 1):
        wait = min(cast, left) if k > 1 else 0.0  # (a press never waits past the timer's end)
        now += wait
        left = min(left - wait + revive / k, revive)
    return now + left


def hound_presses(hounds: int, explosion: float, main_dps: float, cast: float = COMMAND_CAST,
                  revive: float = HOUND_REVIVE) -> tuple[float, float]:
    """(presses a second, the gain a press): each hound explodes once a timer cycle, every hound pressed in the cycle
    sharing the one Reviving timer (hounds / revive_timer(hounds) at most); pressed only when its explosion (after
    resistance) beats the main skill's damage in the press's time."""
    if hounds <= 0 or explosion <= 0 or revive <= 0:
        return 0.0, 0.0
    gain = explosion - max(0.0, main_dps) * cast
    return (hounds / revive_timer(hounds, revive, cast) if gain > 0 else 0.0), gain


def hound_plays(hounds: int, cast: float = COMMAND_CAST, revive: float = HOUND_REVIVE) -> list[tuple[float, float]]:
    """(presses a second, the share of the fight no hound is alive) of each way to press them: k of them one after another
    (one kept alive while k < hounds; all k = hounds: none alive from the last press to the timer's end), or (MECHR60: the
    cap makes holding cost presses) all but one, the last held until the timer is about to end."""
    plays = []
    for pressed in range(1, max(0, int(hounds)) + 1):
        cycle = revive_timer(pressed, revive, cast)
        if cycle <= 0:
            continue
        if pressed < hounds:
            plays.append((pressed / cycle, 0.0))
            continue
        last = (pressed - 1) * cast
        plays.append((pressed / cycle, max(0.0, min(1.0, (cycle - last) / cycle))))
        plays.append((pressed / hold_cycle(pressed, revive, cast), hound_burn_off(hounds, pressed, revive, cast)))
    return plays


def hold_cycle(pressed: int, revive: float = HOUND_REVIVE, cast: float = COMMAND_CAST) -> float:
    """One cycle with the last of `pressed` hounds held until the others' timer is about to end: its own addition, revive /
    pressed, on top."""
    return revive_timer(pressed - 1, revive, cast) + revive / max(pressed, 1)


def hound_burn_off(hounds: int, pressed: int, revive: float = HOUND_REVIVE, cast: float = COMMAND_CAST) -> float:
    """(AUDIT69 A67-71 (c)'s OVERCOUNT; RECHECK2B A80-15's shared timer) the share of the fight NO hound is alive to burn
    the boss when `pressed` of the `hounds` explode each timer cycle: 0 while one is kept alive; with all pressed, the
    last one is held until the others' timer is about to end, so none is alive only for its own addition, revive / k of
    the hold_cycle (LOW: the player times the last press; 1 for a lone hound)."""
    if hounds <= 0 or pressed <= 0:
        return 0.0
    if pressed < hounds:
        return 0.0
    cycle = hold_cycle(pressed, revive, cast)
    return min(1.0, (revive / pressed) / cycle) if cycle > 0 else 0.0


def hound_choice(hounds: int, explosion: float, main_dps: float, burn: float, cast: float = COMMAND_CAST,
                 revive: float = HOUND_REVIVE) -> tuple[float, float, float]:
    """(presses a second, burn-off share, net DPS) of the best play: never press, or press k of the hounds each shared
    Reviving cycle (hound_plays: k = hounds - 1 keeps one alive, k = hounds presses them all, at once or the last held).
    Net = the explosions - the main skill's damage in the presses' time - the hound's burn (`burn` DPS) while no hound is alive."""
    best = (0.0, 0.0, 0.0)
    if hound_presses(hounds, explosion, main_dps, cast, revive)[0] <= 0:
        return best
    for rate, off in hound_plays(hounds, cast, revive):
        net = rate * (explosion - max(0.0, main_dps) * cast) - max(0.0, burn) * off
        if net > best[2]:
            best = (rate, off, net)
    return best


def hound_burn(build: Any, stats: dict) -> tuple[float, str]:
    """(the hound's burn DPS on the boss, how): the tool's Infernal Hound burn (assumptions.infernal_legion, MECH-B's
    model) where the hound is the only burning minion; with Infernal Legion minions too, 0 (they keep the boss burning
    while the hound revives: the loss not taken, LOW)."""
    from builder.search import assumptions, models

    try:
        legion = any(g.get("name") in models.INFERNAL_LEGION and g.get("enabled", True)
                     for group in build.groups() if group.get("enabled", True) for g in group.get("gems") or [])
        if legion:
            return 0.0, "Infernal Legion minions keep the boss burning while the hound revives: no loss taken (LOW)"
        burn, _ = assumptions.infernal_legion(build, stats)
    except Exception as error:
        return 0.0, f"the hound's burn not read ({type(error).__name__}): no loss taken"
    return max(0.0, burn), f"the hound's burn {burn:,.1f} DPS (the tool's Infernal Hound model)"


# (AUDIT70's NIT on 4d9fb8bab) every stats field command_plan reads: TotalDPS here, IgniteDPS through hound_burn ->
# assumptions.infernal_legion. pressed_buttons fetches these, so it picks the same press rate as new_nodes_model.
COMMAND_FIELDS = ("TotalDPS", "IgniteDPS")


def command_plan(build: Any, have: set[str], stats: dict) -> dict:
    """(AUDIT69 A67-71's last-pass NIT: ONE reading for new_nodes_model and pressed_buttons) the Infernal Hound's Command
    for this build now: {hounds, boom (after Fire resistance), gain a press, burn, burn_how, presses, off}."""
    main_dps = _number(stats.get("TotalDPS"))
    hounds = 1 + (2 if "Loyal Pack" in have else 0)
    resist = _config(build, "enemyFireResist")
    lo, hi, boom_how = hound_explosion(hound_gem_level(build))  # (GEMR37: at the hound's own level)
    hit = hound_hit(build)  # (GEMR37 round 3: conversion, penetration, crits too)
    if hit is not None and hit.get("types"):
        keys = {"Physical": "enemyPhysicalReduction"}
        pre, post, how = hound_hit_factor(build, hit, lambda t: _config(build, keys.get(t, f"enemy{t}Resist")), lo, hi)
        avg = (lo + hi) / 2
        lo, hi, boom_how = lo * pre, hi * pre, f"{boom_how}; {how}"
        boom = avg * post
    else:
        mult, mult_how = hound_damage_mult(build)  # (GEMR37 round 2: the minion's damage modifiers)
        lo, hi, boom_how = lo * mult, hi * mult, f"{boom_how}; {mult_how}"
        boom = (lo + hi) / 2 * (1 - resist / 100)
    first, gain = hound_presses(hounds, boom, main_dps)
    burn, burn_how = hound_burn(build, stats) if first > 0 else (0.0, "")
    presses, off, _net = hound_choice(hounds, boom, main_dps, burn)
    return {"hounds": hounds, "resist": resist, "boom": boom, "boom_how": boom_how, "hit": (lo + hi) / 2,
            "gain": gain, "burn": burn, "burn_how": burn_how,
            "presses": presses, "off": off, "main_dps": main_dps}


def _number(value: Any) -> float:
    from builder.search import models

    return models.number(value)


def pressed_buttons(build: Any) -> list[str]:
    """(A67-71 (a); the last-pass NIT fixed, AUDIT69) The buttons this module's model presses for the build NOW (the same
    reading as new_nodes_model: command_plan, Dreamer's Path's nodes), not the last pass's: master_at_arms.granted_buttons'
    provider. Without a bridge (or on a failure) the last pass's list."""
    try:
        if not _rules_on():
            return []
        known = getattr(build, "class_ascendancy", None)
        if known is not None and known not in NEW_NODES:
            return []
        ascendancy, held = _facts(build)
        if ascendancy not in NEW_NODES:
            return []
        have = set(taken(build, ascendancy))
        out = []
        if ascendancy == "Infernalist" and HELLHOUND in held:
            stats = build.call("stats", fields=list(COMMAND_FIELDS)) or {}
            if command_plan(build, have, stats)["presses"] > 0:
                out.append("Command: Instability")
        if "Shared Teachings" in have and "Order of the Keepers" in have and getattr(build, "dreamers_path_pressed", True):
            out.append("Dreamer's Path")  # (U615: not pressed where a Keeper with skills of his own gives more)
        return out
    except Exception:
        return list(getattr(build, "new_nodes_buttons", None) or [])


# Dominate's Curse on the boss (RECHECK5B, the manager's START HERE item 3; RECHECK5's finding 4; was "never the boss").
# 1.0 files 27312575 (GrantedEffectStatSetsPerLevel, DominatePlayer): skill_curses_cannot_apply_to_targets_above_level 20
# at gem level 1 ... 74 at 15, 78 at 17, 0 from 18; base_skill_buff_chaos_damage_resistance_%_to_apply -47 / -48 / -49 at
# 18 / 19 / 20; base_skill_effect_duration 9 s; curse_delay_duration_ms 1500; cast 0.7 s. 0 = NO cap: the same per-level
# table as the six curse gems, read so by MECH100 (models.CURSE_LEVEL_STAT; poe2db's Despair table, 0 at 18-20); the
# stat's wording ("[Curse] does not apply to enemies above level {0}", skill_stat_descriptions.csd 66149) has no 0 case,
# and a 0 stat is not shown (UNVERIFIED in game: a labelled assumption, CLAUDE.md rule 5). The gem level the node grants:
# PoB's rule for tree-granted skills (CalcSetup getGrantedSkillLevel: the highest level whose requirement the character
# meets; PBEXPORT2's 1.0 data Skills/other.lua DominatePlayer: 78 / 84 / 90 for 18 / 19 / 20), the game's own rule
# UNVERIFIED (the PassiveSkills row holds no level). Under 18 the cap (78 at 17) is below the boss (82): 0. Played: cast
# at the boss as each Curse ends (a cycle of 9 s + the 1.5 s delay: up 9 / 10.5, the lower reading; recast before it ends
# if a refresh keeps it: a row), each cast 0.7 s of the player's time; a Unique boss takes 50% less Curse effect (PoB's
# boss presets, MonsterUnique13; 1.0 UNVERIFIED). Pressed only when the main hit's Chaos share gains more than the casts
# cost (Chaos damage over time not read for that choice: an UNDERCOUNT). Curse effect modifiers: not read (an UNDERCOUNT).
DOMINATE_CHAOS = {18: 47.0, 19: 48.0, 20: 49.0}
DOMINATE_REACH = 18  # (the lowest gem level whose cap is 0; 17's 78 is under the boss's 82)
DOMINATE_DURATION, DOMINATE_DELAY, DOMINATE_CAST = 9.0, 1.5, 0.7
UNIQUE_CURSE_LESS = 0.5


def dominate_level(character: int) -> int:
    """The gem level the node grants Dominate at, 18+ only (0 below: the curse is capped under the boss's level).
    (AUDIT80 A80-19: granted_level.granted_skill_level, the one rule every granted skill reads; an unread character
    level reads 20 there.)"""
    from builder.search.granted_level import granted_skill_level

    level = granted_skill_level(character)
    return level if level >= DOMINATE_REACH else 0


def dominate_curse(character: int, chaos_share: float, resist: float) -> tuple[float, float, float, str]:
    """(Chaos Resistance taken off the boss on average, its share of the player's time, the gain on the main hit, how)."""
    level = dominate_level(character)
    if level <= 0:
        return 0.0, 0.0, 0.0, (f"at character level {character} the node grants Dominate under gem level 18, whose curse "
                               f"can't apply above level 78 (the boss is 82): 0")
    up = DOMINATE_DURATION / (DOMINATE_DURATION + DOMINATE_DELAY)
    off = DOMINATE_CHAOS[level] * UNIQUE_CURSE_LESS * up
    cost = DOMINATE_CAST / (DOMINATE_DURATION + DOMINATE_DELAY)
    gain = max(chaos_share, 0.0) * off / max(100.0 - resist, 1.0)
    how = (f"gem level {level} (character level {character}; PoB's granted-skill rule): no level cap (0 from 18, as the "
           f"curse gems: UNVERIFIED in game), -{DOMINATE_CHAOS[level]:g}% Chaos Resistance x 50% on a Unique x {up:.0%} up "
           f"(9 s, 1.5 s delay, recast as it ends) = -{off:.1f}; {chaos_share:.0%} of the main hit is Chaos: "
           f"{gain:+.1%} against {DOMINATE_CAST:g} s of casting every {DOMINATE_DURATION + DOMINATE_DELAY:g} s "
           f"(-{cost:.1%})")
    return off, cost, gain, how


def dreamers_path_note(plan: dict, base: float, resist: float) -> tuple[float, bool, dict]:
    """(DPS added, pressed or not, the row) for dreamers_path's `plan`; `base` the bare hit where the engine has none."""
    hit, keeper = plan["hit"] or base, plan["keeper"]
    dps = hit * min(1 / DREAMERS_PATH_COOLDOWN, 1 / plan["every"])
    pressed = dps > keeper
    gain = max(dps - keeper - plan["counted"], 0.0) if pressed else 0.0
    instead = "" if keeper <= 0 else (
        f"; he holds skills of his own worth {keeper:,.0f} DPS, which end with every blast: "
        + (f"the blasts give more, so his damage is taken off ({gain:,.0f} DPS more in all)" if pressed else
           "he fights on and the blast isn't pressed"))
    how = plan["hit_how"] or (f"531-797 Chaos, poe2db L20, through the boss's {resist:g}% Chaos resistance: the base alone, an UNDERCOUNT")
    return gain, pressed, {
        "value": f"{dps:,.0f} DPS" if pressed else "not pressed", "confidence": "MEDIUM",
        "basis": (f"one blast each time your Keeper of the Flame is back, every {plan['every']:.3g} s "
                  f"({plan['every_how'] or 'a Companion revives after 15 s, 1.0.0 line 593'}): {hit:,.0f} a blast ({how}), {dps:,.0f} DPS; "
                  f"instant{instead}. Not counted: your other Companions' deaths on the same timer, and what else a hit by it sets off"),
        "play": ("Use Dreamer's Path next to the boss each time your Keeper of the Flame is back" if pressed else
                 "Leave Dreamer's Path alone: your Keeper of the Flame deals more alive")}


def new_nodes_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, added DPS) of the build's 1.0 nodes on Infernalist / Acolyte of Chayula / Blood Mage."""
    from builder.search import models

    build.decay_sources = []  # (R10 NEWD3: this pass's per-hit Decay sources for models.decay_on_target's consumers)
    if main is None or not _rules_on():
        return [], [], 0.0
    known = getattr(build, "class_ascendancy", None)  # (set at setClass: skip the facts call for other ascendancies)
    if known is not None and known not in NEW_NODES:
        return [], [], 0.0
    try:
        ascendancy, held = _facts(build)
    except Exception:
        return [], [], 0.0
    if ascendancy not in NEW_NODES:
        return [], [], 0.0
    have = set(taken(build, ascendancy))
    mods: list[dict] = []
    notes: list[dict] = []
    added = 0.0
    buttons: list[str] = []
    main_dps = models.number(stats.get("TotalDPS"))
    if ascendancy == "Infernalist" and HELLHOUND in held:
        plan = command_plan(build, have, stats)  # (the one reading pressed_buttons uses too)
        hounds, resist, boom, gain = plan["hounds"], plan["resist"], plan["boom"], plan["gain"]
        burn, burn_how, presses, off = plan["burn"], plan["burn_how"], plan["presses"], plan["off"]
        dps = presses * boom - burn * off  # (AUDIT69: the burn lost while no hound is alive, taken off)
        added += dps
        if presses > 0:
            buttons.append("Command: Instability")
            mods.append({**models.raw_mod("DPS", "MORE", -100 * presses * COMMAND_CAST, main.name),
                         models.PLAYER_TIME_KEY: "Command: Instability presses"})
        notes.append({"label": f"Infernal Hound: Command: Instability{' (Loyal Pack: 3 hounds)' if hounds > 1 else ''}"
                               f"{ASTERISK}",
                      "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                      "basis": (f"{hounds} hound{'s' if hounds > 1 else ''}, each exploding once a revival "
                                f"(the 1.0 Reviving keyword's ONE shared timer: {HOUND_REVIVE:g} s for a lone death, "
                                f"+{HOUND_REVIVE:g}/k for the k-th, never above {HOUND_REVIVE:g} s; {revive_timer(hounds):.2f} s "
                                f"for {hounds} pressed {COMMAND_CAST:g} s apart; "
                                f"revival-speed modifiers and the build's other minion deaths not read): "
                                f"{hounds / revive_timer(hounds):.2f} presses a second at most; each {plan['hit']:,.0f} "
                                f"Fire ({plan['boom_how']}) through the boss's {resist:g}% Fire "
                                f"resistance (a converted part through its own type's) = {boom:,.0f}, against {main.name}'s {main_dps:,.0f} DPS over a press "
                                f"({COMMAND_CAST:g} s, LOW): {'pressed' if presses > 0 else 'not pressed (the main skill deals more in that time)'}"
                                f" ({gain:+,.0f} a press). Its press rate is chosen here, not by Search.command_round "
                                f"(the hound's Command isn't a PoB skill: a labelled exception, A67-71 (b)); a button "
                                f"(master_at_arms.granted_buttons). The burn lost while no hound is alive (AUDIT69's "
                                f"OVERCOUNT, fixed): {burn_how or 'not pressed'}; off {off:.0%} of the fight at "
                                f"{presses:.3f} presses a second (all pressed one after another, or the last held until the shared timer is about to end, LOW), -{burn * off:,.1f} DPS; the "
                                f"press rate the best of never / k hounds each timer cycle (one kept alive or all pressed). Not counted: the "
                                f"the explosion's penetration / conversion / crits (an UNDERCOUNT); Loyal Pack's 2 "
                                f"extra hounds' Ignite auras (only the strongest Ignite counts on a boss){ASTERISK}"),
                      "play": (f"Command your Infernal Hounds to explode on the boss each time they revive (about "
                               f"{presses * 60:.0f} a minute; they share one revival timer){ASTERISK}" if presses > 0 else "")})  # (A80-15)
    if "Shared Teachings" in have:
        label = f"Shared Teachings: Dreamer's Path{ASTERISK}"
        if "Order of the Keepers" in have:
            resist = _config(build, "enemyChaosResist")
            boom = sum(DREAMERS_PATH) / 2 * (1 - resist / 100)
            rate = min(1 / DREAMERS_PATH_COOLDOWN, 1 / KEEPER_REVIVE)
            plan = dreamers_path(build, stats) if DREAMERS_PATH_OWN else None
            if plan is not None:
                gain, pressed, note = dreamers_path_note(plan, boom, resist)
                build.dreamers_path_pressed = pressed
                added += gain
                buttons += ["Dreamer's Path"] if pressed else []
                notes.append({"label": label, **note})
            else:
                added += rate * boom
                buttons.append("Dreamer's Path")
                notes.append({"label": label, "value": f"{rate * boom:,.0f} DPS", "confidence": "LOW",
                              "basis": (f"one use a Keeper revival ({KEEPER_REVIVE:g} s, the 1.0 Reviving keyword for a "
                                        f"lone death; 'after a short delay' on the card), {sum(DREAMERS_PATH) / 2:,.0f} Chaos "
                                        f"(531-797, poe2db L20, provisional) through the boss's {resist:g}% Chaos "
                                        f"resistance; instant. Not counted: spell damage modifiers (base only, an UNDERCOUNT), "
                                        f"Flame Training (no numbers anywhere: a GAP){ASTERISK}"),
                              "play": f"Use Dreamer's Path next to the boss each time your Keeper of the Flame is back{ASTERISK}"})
        else:
            notes.append({"label": label, "value": 0, "confidence": "MEDIUM",
                          "basis": f"it sacrifices your Keeper of the Flame (Order of the Keepers), not taken: 0{ASTERISK}"})
    if "Herald of the Dreamer" in have:
        # (MECHR63, an UNDERCOUNT of THE USER's build as the site runs it: the MAIN skill's hits alone were counted here,
        # and assumptions.herald_of_chayula_gem, which reads the build's other Attacks too, stood down for this passive)
        # ONE reader of the hits (search/decay_hits.attack_hits) for both; the explosions are that function's alone.
        # Here: the Decay as a source for Soul Extraction's reader (models.decay_on_target).
        from builder.search import decay_hits

        try:
            # (MECHR64, an OVERCOUNT of the Decay for Soul Extraction: PoB's nonstop rate on a private build) without the
            # Herald's own group, as the gem's reader: its Dreamer's Wrath is pressed about once a fight and priced there
            own = tuple(g["index"] for g in build.groups() if g.get("enabled", True)
                        and any(x.get("name") == models.HERALD_OF_CHAYULA for x in g.get("gems") or []))
            hits, herald_main, side = decay_hits.attack_hits(build, main, own)
        except Exception:  # noqa: BLE001 (a stand-in build with no skill rows: the main skill's hits alone)
            attack = bool(getattr(main, "attack", False))
            herald_main = "herald" in str(getattr(main, "name", "")).lower()
            hits, side = (models.hits_per_second(models.at_main_share(stats)) if attack else 0.0), []
        hits = 0.0 if herald_main else hits
        landed = hits + sum(h for _n, h in side)
        # (RECHECK2B A80-14) the granted Herald's level by the character's (PoB's tree-granted rule; unknown: 20)
        char_level = int(models.number(getattr(getattr(build, "ctx", None), "level", 0)) or 0)
        herald_level = models.granted_level_10(char_level)
        per_hit = models.decay_from_hits("Herald of Chayula", 1.0, herald_level)
        decay = models.decay_from_hits("Herald of Chayula", landed, herald_level)
        if decay > 0:
            build.decay_sources.append(("Herald of Chayula", decay, 1.0))
        others = ", ".join(f"{n} {h:.2f}" for n, h in side)
        notes.append({"label": f"Herald of Chayula: Decay on the boss{ASTERISK}", "value": f"{decay:,.1f} Decay a second",
                      "confidence": "MEDIUM",
                      "basis": (f"{per_hit:g} Decay per non-Herald Attack Hit (the granted Herald of Chayula at level "
                                f"{herald_level} (character level {char_level or 'unknown: 20 taken'}, PoB's granted-skill "
                                f"rule); the 1.0 files' resolved amount, 4 at L1 to 108 at L20; poe2db's '10' is a "
                                f"display stat: AUDIT80 A80-14): {main.name} "
                                + (f"lands {hits:.2f} Attack hits a second on the boss" if hits > 0 else
                                   "lands no non-Herald Attack hits")
                                + (f"; the build's other Attacks: {others}" if side else "")
                                + ". Before the build's increased Decay inflicted. A Decay source for "
                                  "models.decay_on_target (Soul Extraction); Dreamer's Wrath's explosions read the same "
                                  f"hits in their own row{ASTERISK}"),
                      "play": (f"Hit the boss with your attacks while Herald of Chayula is up: {decay:,.0f} Decay a "
                               f"second for your Decay skills{ASTERISK}" if decay > 0 else "")})
    gaps = {
        "Order of the Keepers": ("a Reviving Companion using socketed Quarterstaff skills (no Mana cost, 20% more Damage "
                                 "per different socketed skill): its skills are a second build the search doesn't make"),
        # (R10 NEWD4: GGG's 1.0.0 preview tree export 73854d1, node 23880's Demon Magus card: "Minion deals 15% more
        # Damage per different socketed Skill", "Spells cast by Minion cost 50% less", paid by you; poe2db's +20% final
        # per linked active skill was higher: an OVERCOUNT in the row's words, 0 in the score either way)
        "Vassal of K'Tash": ("a Reviving Demon Magus casting socketed Spells (15% more Damage per different socketed "
                             "Skill, its Spells cost 50% less and you pay them: GGG's tree 73854d1; poe2db's 30% less "
                             "cast speed / 100 Spirit not on the card): its spells are a second build"),
        "Herald of the Dreamer": ("Herald of Chayula's Killing-Blow explosion (adds only: the boss dies once); its Decay "
                                  "is a source and Dreamer's Wrath's explosions are counted (their own row)"),
        # (R10 NEWD4's "never the boss" came from the card's level-1 cap of 20; RECHECK5B: from gem level 18 the cap is 0,
        # DOMINATE_CHAOS' note: its Curse on the boss is modelled below; the Dominated minions stay a GAP)
        "Dominion of Blood": ("Dominate's Dominated minions: slain monsters fight for you 15 s (limit 12), from the "
                              "boss's adds only; a lone boss leaves none (its Curse on the boss: the row above)"),
    }
    if "Dominion of Blood" in have:
        typed = models.typed_averages(build.call("stats", fields=models.TYPED_FIELDS))
        total = sum(hit for hit, _ in typed.values())
        chaos = (typed.get("Chaos") or (0.0, 0.0))[0] / total if total > 0 else 0.0
        resist = _config(build, "enemyChaosResist")
        character = int(getattr(getattr(build, "ctx", None), "level", 0) or 0)
        off, cost, gain, how = dominate_curse(character, chaos, resist)
        # (AUDIT80 A80-18, an OVERCOUNT) Dominate is a Curse: it needs a free curse slot on the boss (PoB's limit, 1 by
        # default: CalcSetup EnemyCurseLimit; CalcPerform's slot rule), read from bridge.cursesInflicted. A build whose
        # curses already fill the slots gets no Dominate (0, with a row: "instead of" isn't compared here). And once
        # PoB's 1.0 overlay grants Dominate itself, PoB applies its curse: then PoB's own counts and the raw mod is
        # skipped (no double count).
        slots = build.call("cursesInflicted") or {}
        held = [str(n) for n in slots.get("slotNames") or []] or [str(c.get("name")) for c in slots.get("curses") or []]
        limit, used = slots.get("curseLimit"), slots.get("slotsUsed")
        if off > 0 and "Dominate" in held:
            how += "; PoB already applies Dominate's Curse (its 1.0 data): counted there, not again here"
            off = 0.0
        elif off > 0 and limit is not None and used is not None and models.number(used) >= models.number(limit):
            how += (f"; your curses ({', '.join(held) or 'unnamed'}) fill all {models.number(limit):g} curse slot(s) on "
                    f"the boss, so Dominate's would replace one (not compared here: 0, an UNDERCOUNT if it beats it)")
            off = 0.0
        pressed = off > 0 and (1 + gain) * (1 - cost) > 1
        if pressed:
            buttons.append("Dominate")
            mods.append(models.raw_mod("ChaosResist", "BASE", -off, enemy=True))
            mods.append({**models.raw_mod("DPS", "MORE", -100 * cost, main.name),
                         models.PLAYER_TIME_KEY: "Dominate casts"})
        notes.append({"label": f"Dominate: its Curse on the boss (1.0){ASTERISK}",
                      "value": f"-{off:.1f}% Chaos Resistance" if pressed else 0,
                      "confidence": "LOW (labelled assumption: a level cap of 0 = none, UNVERIFIED in game)",
                      "basis": how + ("" if pressed or off <= 0 else ": not cast (the casts cost more)") + ASTERISK,
                      "play": (f"Curse the boss with Dominate each time the Curse ends (without it: +0%; with it: "
                               f"{(1 + gain) * (1 - cost) - 1:+.1%} on {main.name}'s hits, more on its Chaos damage over "
                               f"time){ASTERISK}" if pressed else "")})
        from builder.search import missing6  # (MISSING6 U55 + U38: the monsters it raises, from adds and map packs)

        m6_mods, m6_note, m6_dps = missing6.dominated_for(
            build, main, stats, pressed or "Dominate" in held, DOMINATE_CAST,
            getattr(getattr(getattr(build, "ctx", None), "request", None), "forbid_ledger_entries", None) or ())
        if m6_note:
            mods, added = mods + m6_mods, added + m6_dps
            notes.append(m6_note)
            gaps.pop("Dominion of Blood", None)
            if m6_dps > 0 and "Dominate" not in buttons:
                buttons.append("Dominate")
    for name, what in gaps.items():
        if name in have:
            notes.append({"label": f"{name}{ASTERISK}", "value": 0, "confidence": "LOW",
                          "basis": f"{what}: 0, a GAP (an UNDERCOUNT) until the 11 Dec data{ASTERISK}"})
    build.new_nodes_buttons = buttons
    free = [n for n in NEW_NODES[ascendancy] if n.name not in have and (not n.requires or n.requires in held)]
    if free:
        notes.append({"label": f"{ascendancy}'s new 1.0 nodes{ASTERISK}", "value": "not taken", "confidence": CONFIDENCE,
                      "basis": (", ".join(f"{n.name} ({n.skill}; 1.0.0 line {n.line})" for n in free)
                                + ": each tried for a point of the ascendancy (the search keeps it only when the build "
                                  f"scores higher); RE-CHECK at the 11 Dec data{ASTERISK}")})
    return mods, notes, added


# The choice round (Tree.ascendancy_round) ------------------------------------------------------------------------

def _leaves(tree: Any, start: int, adjacency: dict, current: list[int], keep: set[int]) -> list[int]:
    """Allocated ascendancy nodes whose removal keeps the rest connected to the start (and not in `keep`)."""
    out = []
    have = set(current) | {start}
    for node in current:
        if node in keep:
            continue
        rest = have - {node}
        seen, todo = {start}, [start]
        while todo:
            for j in adjacency.get(todo.pop(), []):
                if j in rest and j not in seen:
                    seen.add(j)
                    todo.append(j)
        if seen == rest:
            out.append(node)
    return out


def choose(tree: Any) -> bool:
    """Each virtual node of the build's ascendancy tried for real: taken with a free point, or for the PoB allocation's
    cheapest leaf (node_deltas' what-if, never a required or prerequisite node); kept when the build scores higher (ties
    keep the current state). A taken node is tried out the same way (its point back to PoB's round). Once per main skill
    and PoB allocation. True when it changed."""
    from builder.search.tree import EPSILON, level_ascendancy_points

    if not _rules_on() or _real_tree():  # (GGG1: on tree 1_0 the search's ascendancy round allocates the real nodes)
        return False
    build = tree.build
    cap = level_ascendancy_points(build)  # (GGG6: the sets the character's level reached)
    facts = build.call("facts", fields=[])
    ascendancy = facts.get("ascendClassName")
    if ascendancy not in NEW_NODES:
        return False
    start, adjacency = tree.ctx.ascendancy_graph(ascendancy)
    if start is None:
        return False
    current = sorted(p["id"] for p in facts["passives"] if p["id"] in adjacency and p["id"] != start)
    main = (build.call("summary") or {}).get("mainSkill")
    key = (main, tuple(current), tuple(sorted(taken(build, ascendancy))))
    if getattr(build, "new_nodes_chosen_for", None) == key:
        return False
    names = {tree.ctx.nodes[i].get("name"): i for i in current}
    keep = {i for i in current if tree.ctx.nodes[i].get("name") in getattr(tree, "required_names", set())}
    keep |= {names[n.requires] for n in NEW_NODES[ascendancy] if n.requires in names and n.name in taken(build, ascendancy)}

    def rescore() -> float:
        if tree.resolve is not None:
            tree.resolve()
        build.refresh()
        return build.score

    changed = False
    required = getattr(tree, "required_names", None) or set()
    for node in NEW_NODES[ascendancy]:
        have = taken(build, ascendancy)
        before, snap, old = build.score, build.snapshot(), deepcopy(getattr(build, "new_nodes", None) or [])
        if node.name in required:
            # (MAINRULE3) the source of a required skill (Context.granted_by: a required Herald of Chayula's Herald of the
            # Dreamer): taken whatever it scores, never tried out
            if node.name in have or (node.requires and node.requires not in names):
                continue
            if tree.ascendancy_spent(current) + len(have) >= cap:
                leaves = _leaves(tree, start, adjacency, current, keep | ({names[node.requires]} if node.requires else set()))
                if not leaves:
                    continue
                deltas = list(build.node_deltas([{"add": [], "remove": [leaf]} for leaf in leaves]))
                build.allocate(remove=[max(zip((s for s, _ in deltas), leaves), key=lambda x: x[0])[1]], add=[])
            build.new_nodes = old + [node.name]
            rescore()
            changed = True
            facts = build.call("facts", fields=[])
            current = sorted(p["id"] for p in facts["passives"] if p["id"] in adjacency and p["id"] != start)
            names = {tree.ctx.nodes[i].get("name"): i for i in current}
            continue
        if node.name in have:
            build.new_nodes = [n for n in old if n != node.name]
            if tree.resolve is not None:
                tree._ascendancy_round()  # (its point back to PoB's allocation)
        else:
            if node.requires and node.requires not in names:
                continue
            removed = None
            if tree.ascendancy_spent(current) + len(have) >= cap:  # (A80-29: options cost no point; GGG6: cap by level)
                leaves = _leaves(tree, start, adjacency, current, keep | ({names[node.requires]} if node.requires else set()))
                if not leaves:
                    continue
                deltas = list(build.node_deltas([{"add": [], "remove": [leaf]} for leaf in leaves]))
                removed = max(zip((s for s, _ in deltas), leaves), key=lambda x: x[0])[1]
                build.allocate(remove=[removed], add=[])
            build.new_nodes = old + [node.name]
        if rescore() > before + EPSILON:
            changed = True
            facts = build.call("facts", fields=[])
            current = sorted(p["id"] for p in facts["passives"] if p["id"] in adjacency and p["id"] != start)
            names = {tree.ctx.nodes[i].get("name"): i for i in current}
        else:
            build.new_nodes = old
            build.restore(snap)
            build.refresh()
    build.new_nodes_chosen_for = (main, tuple(current), tuple(sorted(taken(build, ascendancy))))
    return changed
