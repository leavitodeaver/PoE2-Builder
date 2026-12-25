"""POBA2's readers: corrections found by the audit of the gem stats PoB reads (area, behaviour, defence, recovery).
Results: scratch/manager/pobaudit/POBA2_results.tsv."""
from __future__ import annotations

from typing import Iterable

# (POBA2, template can_perform_skill_while_moving, 281 lines) "Usable while moving". The game carries it twice: the skill
# type UsableWhileMoving (ActiveSkills.ActiveSkillTypes) and the stat can_perform_skill_while_moving on the skill's stat
# sets (GrantedEffectStatSets). Our readers (Momentum, Volt, Run and Gun, knockback) took the TYPE only, but these player
# skills carry the STAT on every stat set with no type (game 26650308; PoB's Data/Skills the same; poe2db's Toxic
# Growth and Grim Pillars pages show the stat lines and no type, read 09 Dec 2026), and each also carries the
# move-while-using stats (movement_speed_+%_final_while_performing_action -70, acceleration 160, locked duration 50),
# which mean something only for a skill you move while using. So they are taken as usable while moving (MEDIUM: which
# of the two the game's movement code obeys is UNVERIFIED; RESEARCH asked in POBA2's hand-back). The other way round
# (the type with no stat: Reap, Blink, Black Powder Blitz, Walking Calamity, The Stars Answer, Verisium Manifestations,
# Manifest Rune, Flame Breath) stays usable as before: neither reading is dropped on an unverified claim (CLAUDE.md).
# Before: Momentum on Toxic Growth / Grim Pillars / Thrashing Vines / Conductive Runes / Wind Blast read x1 (an
# UNDERCOUNT), and Volt walked no metres while using Toxic Growth / Toxic Domain / Requiem.
# (checked: GrantedEffectStatSets x ActiveSkills of game 26650308, every *Player granted effect whose stat sets carry
# can_perform_skill_while_moving without the type, scratch/poba2/work/uwm_game.py; PoB Data/Skills the same 14 by name,
# scratch/poba2/work/uwm2.py; GraveCommandPlayer and PrimalAvatarPlayer are in the game, not in PoB's data;
# [DNT] Internecine Draw left out)
MOVING_STAT = "can_perform_skill_while_moving"
# (SEARCHB39, 20 Dec, an UNDERCOUNT for the 30 added: the list above was game 26650308's 17. Under the 1.0 data the
# engine runs (data/pob-data-1_0, every game-* version from 27312575 to 27491293 the same) 47 *Player skills carry the
# stat on a stat set with no UsableWhileMoving type, the old 17 among them: Sandblast, Herald of Chayula, Ready Stance,
# Blade Vortex, the traps ... THE USER's build (POE2T35036) held Sandblast standing for want of it.
# (checked: scratch/searchb39/uwm10.py over each 1.0 game-*/Data/Skills/*.lua, a skills[...] block whose text holds the
# stat and whose skillTypes lack the type, *Player ids; test_searchb39_uwm_list re-derives it from current.txt's
# version; second source: REFBUILD1's 19 Dec reading of 1.0 Sandblast, 'can_perform_skill_while_moving')
# (TRAIN193) 1.0.1 (27643583) gives eight of the thrown traps (Cluster, Concussive, Electrocution, Fire, Freezing, Null, Poison,
# Shrapnel) the UsableWhileMoving type itself, so they left this list; every reader passes the skill's types: nothing moves
STAT_ONLY_WHILE_MOVING = frozenset({
    "Blade Vortex", "Blood Sacrifice", "Chayula's Grasp", "Conductive Runes", "Conduit of the Stormy Seas",
    "Contingency Plan", "Convalescence", "Crushing Earth", "Detonate", "Feast of Flesh", "Forge of the Molten One",
    "Fungal Terrain", "Grim Pillars", "Herald of Chayula", "His Grave Command", "Hollow Shell", "Meditate",
    "Mountain's Wake", "Nightmare", "Predator's Mark", "Primal Avatar", "Rain of Steel", "Ready Stance", "Requiem",
    "Ritual Sacrifice", "Sandblast", "Self Sacrifice", "Shield Throw", "Shock and Awe", "Shroud", "Slicing Winds",
    "Soaring Midnight", "Tame Beast", "Tempest of the Snowy Peaks", "Thrashing Vines", "Toxic Domain",
    "Toxic Growth", "Weaver's Trap", "Wind Blast",
})


def usable_while_moving(name: str | None, types: Iterable[str] | None) -> bool:
    """Whether a skill can be used while moving: the game's UsableWhileMoving type OR its can_perform_skill_while_moving
    stat (STAT_ONLY_WHILE_MOVING, the skills with the stat and no type)."""
    return "UsableWhileMoving" in set(types or ()) or (name or "") in STAT_ONLY_WHILE_MOVING


# (POBA2, templates base_limit_+ (Overabundance I / II) and support_storm_skill_limit_+ (Morgana's Tempest); the same
# parse for the item / tree / Alloy / Soul Core "+N to Limit" lines, POBA3's templates 322 / 343 / 364 / 1247: one fix
# for the mechanic) PoB reads "+N to Limit" as N more stored COOLDOWN USES: SkillStatMap base_limit_+ and
# support_storm_skill_limit_+ -> AdditionalCooldownUses; ModParser 3411 ("+N to Limit for Elemental Skills") and
# 6157-6168 ("[Storm / Fissure / Orb] Skills have +N to Limit") the same. The game's Limit is how many of a skill's
# effects can be active at once (KeywordPopups Limit: "Certain skills can only have a limited number of effects active at
# once. If a new effect is created while at the maximum number of effects, the oldest effect will dissapear"); cooldown
# uses are a separate stat (base_added_cooldown_count, "+N Cooldown Use"), and Overabundance's stats are only base_limit_+
# and support_limit_skill_effect_duration_+%_final (game 26650308; PoB sup_*.lua). So for a cooldown skill with a Limit
# (Frost Bomb, Sniper's Mark, Sigil of Power, Forge Hammer, Gas Grenade, Rite of Restoration, Tempest Bell, the Marks;
# Mana Tempest with Morgana's Tempest; scratch/poba2/work/limitcd.py over PoB's Data/Skills) PoB's StoredUses (the
# fight ramp's opening stock, fight_ramp.py's RAMP5 note) holds uses the skill doesn't have, and its cooldown skips the
# server-tick rounding (CalcOffence 425): an OVERCOUNT. Fix: the same N back off as AdditionalCooldownUses on that
# skill (SkillName); the Limit itself stays our readers' (assumptions.limit_line_adds, GEM41). Overabundance III's
# skill_has_double_limit PoB doesn't map (nothing to take off).
LIMIT_SUPPORT_ADDS = {  # support name: (base_limit_+ / support_storm_skill_limit_+ value (PoB sup_*.lua), skill types)
    "Overabundance I": (1.0, ("Limit",)), "Overabundance II": (1.0, ("Limit",)), "Morgana's Tempest": (1.0, ("Storm",)),
}
import re as _re  # noqa: E402

LIMIT_POB_LINES = (  # the "+N to Limit" lines PoB parses to AdditionalCooldownUses, with the skill types it scopes them to
    (_re.compile(r"^Skills have \+(\d+) to Limit$", _re.I), ()),
    (_re.compile(r"^Storm Skills have \+(\d+) to Limit$", _re.I), ("Storm",)),
    (_re.compile(r"^Fissure Skills have \+(\d+) to Limit$", _re.I), ("CreatesFissure",)),
    (_re.compile(r"^Orb Skills have \+(\d+) to Limit$", _re.I), ("Orb",)),
    (_re.compile(r"^\+(\d+) to Limit for Elemental Skills$", _re.I), ("Fire", "Cold", "Lightning")),
)
LIMIT_USES_TAG = "POBA2LimitNotUses"


def limit_not_cooldown_uses(skills: list[tuple[str, set, list]], texts: list[str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes): AdditionalCooldownUses -N on each cooldown skill PoB gave N stored uses from "+N to Limit" (see
    above). `skills`: (name, skill types, its group's enabled supports) for each enabled skill with a cooldown."""
    from builder.search import models
    mods, notes = [], []
    for name, types, supports in skills:
        types = set(types or ())
        n = sum(int(m.group(1)) for t in texts for pattern, needs in LIMIT_POB_LINES
                if (m := pattern.match(t.strip())) and (not needs or set(needs) & types))
        n += sum(value for s in supports or () if s in LIMIT_SUPPORT_ADDS
                 for value, needs in [LIMIT_SUPPORT_ADDS[s]] if not needs or set(needs) & types)
        if n <= 0:
            continue
        mods.append(models.raw_mod("AdditionalCooldownUses", "BASE", -n, skill=name, tag=LIMIT_USES_TAG))
        notes.append({"label": f"{name}: \"+N to Limit\" isn't a cooldown use*", "value": f"-{n:g} stored use",
                      "confidence": "HIGH",
                      "basis": (f"PoB reads +{n:g} to Limit as {n:g} more stored cooldown use; the game's Limit is how "
                                "many of its effects can be active at once (KeywordPopups Limit), so the stored uses "
                                "(the fight's opening stock) are the skill's own (POBA2)")})
    return mods, notes


# (POBA2B, 10 Dec 2026; POBA1 rank 564 and the item / passive lines of the same wording; a CONDITION OVERCOUNT)
# "N% increased Magnitude of Poison you inflict on targets that are not Poisoned" and "N% chance to Poison on Hit
# against Enemies that are not Poisoned": PoB tags them MultiplierThreshold enemy PoisonStacks <= 1 (ModParser
# 2159-2160). Only the "# of Poisons on enemy" box (multiplierPoisonOnEnemy) sets that count, and we leave it unset: it
# also overrides PoB's own Poison stack count (real PoB POE2T18110: Spark + 100% Poison chance, stack potential 2.86 -> 2
# and Poison DPS 6.78 -> 6.25 at a count of 2, with no such line), so the lines counted on EVERY Poison however
# Poisoned the boss is (POE2T18110: +80% Magnitude, Poison DPS 6.78 -> 12.20). The same for Plague Bearer's alternate
# quality under Gemling Legionnaire's Advanced Thaumaturgy (poison_effect_+%_vs_non_poisoned_enemies, 2.5% a quality
# point: game GrantedEffectQualityStats AltStatValuesPermille 2500 = PoB's altQualityStats 2.5; its statMap carries the
# same threshold). Carriers (checked: game 26650308 Stats poison_effect_+%_vs_non_poisoned_enemies: PassiveSkills
# poison29 Low Tolerance and oracle_poison5 First Sting, Mods UniqueMutatedVaalPoisonEffectOnNonPoisoned, Plague
# Bearer's quality; PoB ModCache's lines with the PoisonStacks threshold: these two wordings only). So each is taken
# back off for the share of the fight the boss is Poisoned (assumptions.impale_poisoned_share: the resolver's Poisoned
# share): AilmentMagnitude INC -N x share (Poison), PoisonChance BASE -N x share. Labelled MEDIUM-LOW: the game fixes a
# Poison's Magnitude when it is inflicted, so the unpoisoned share of the fight stands for the share of the Poison
# damage from Poisons that landed on an unpoisoned boss; the chance line feeds the Poisoned share it is cut by (one pass).
# N is what PoB itself applies (A67-76, AUDIT69): the bridge's NOT_POISONED_FIELDS sum the player modDB's mods with that
# threshold, so Plague Bearer's buff comes at its real quality (the tree's "Skill Gem Quality" nodes raise it: real PoB
# POE2T18117, quality 20 + 4 -> 60%, where the gem's own 20 read 50%). Scope: PoB merges a Buff's mods into the player's
# modDB (CalcPerform 2152-2166, 3143-3144), so Plague Bearer's alternate quality reaches EVERY skill's Poison (POE2T18117:
# a Spark main beside Plague Bearer, Poison DPS 6.78 -> 10.84 with it, 6.78 with its group off); the take-back is as
# wide as PoB's add. Whether the game gives it to other skills' Poisons at all (its text has no "[Buff] grants", unlike
# the Heralds' alternate quality) is UNVERIFIED: if not, PoB overcounts the other skills by the whole bonus (RESEARCH).
NOT_POISONED_MAGNITUDE = _re.compile(
    r"^(\d+(?:\.\d+)?)% increased Magnitude of Poison you inflict on targets that are not Poisoned$", _re.I)
NOT_POISONED_CHANCE = _re.compile(r"^(\d+(?:\.\d+)?)% chance to Poison on Hit against Enemies that are not Poisoned$",
                                  _re.I)
PLAGUE_BEARER = "Plague Bearer"
GEMLING_QUALITY = _re.compile(r"^Gem Quality grants Socketed Skills an additional effect$", _re.I)
NOT_POISONED_FIELDS = ("NotPoisoned:Magnitude", "NotPoisoned:Chance")  # (the bridge's stats fields)
NOT_POISONED_TAG = "POBA2BNotPoisoned"


def not_poisoned_readers(texts: list[str], plague: bool) -> bool:
    """Whether the build may have a "not Poisoned" mod (a line, or Plague Bearer with Advanced Thaumaturgy's line)."""
    return any(NOT_POISONED_MAGNITUDE.match(t.strip()) or NOT_POISONED_CHANCE.match(t.strip()) for t in texts) or (
        plague and any(GEMLING_QUALITY.match(t.strip()) for t in texts))


def not_poisoned_lines(magnitude: float, chance: float, poisoned: float, how: str = "") -> tuple[list, list]:
    """(mods, notes): PoB's "not Poisoned" Poison Magnitude INC `magnitude` and Poison chance `chance` (the bridge's
    NOT_POISONED_FIELDS) taken back off for the boss's Poisoned share `poisoned` (see above)."""
    from builder.search import models
    magnitude, chance = max(float(magnitude or 0.0), 0.0), max(float(chance or 0.0), 0.0)
    share = min(max(float(poisoned or 0.0), 0.0), 1.0)
    if not (magnitude or chance) or share <= 0:
        return [], []
    mods = []
    if magnitude:
        mods.append(models.raw_mod("AilmentMagnitude", "INC", -magnitude * share, keywords=["Poison"],
                                   tag=NOT_POISONED_TAG))
    if chance:
        mods.append(models.raw_mod("PoisonChance", "BASE", -chance * share, tag=NOT_POISONED_TAG))
    parts = ([f"{magnitude:g}% increased Poison Magnitude"] if magnitude else []) + (
        [f"{chance:g}% chance to Poison"] if chance else [])
    notes = [{"label": "\"not Poisoned\" lines only while the boss isn't Poisoned*",
              "value": f"x{1 - share:.2f} of {' and '.join(parts)}", "confidence": "MEDIUM-LOW",
              "basis": (f"PoB counts them on every Poison (it never sees the boss Poisoned); the boss is Poisoned "
                        f"{share:.0%} of the fight{' (' + how + ')' if how else ''}, so they count for the other "
                        f"{1 - share:.0%} (POBA2B)"),
              "play": ("Lines that need an unpoisoned target only help a Poison that lands after the last one ran out: "
                       f"they count for {1 - share:.0%} of the fight here; keeping the boss Poisoned all fight gives them "
                       "nothing, gaps between Poisons give them more")}]
    return mods, notes


# (POBA2B, POBA1 rank 538) Ferocious Roar's "Attacks Empowered by Socketed Skills deal {0}% increased damage"
# (warcry_grant_damage_+%_to_exerted_attacks; meta_gem_stat_descriptions; "exerted" in a stat id is the text's Empowered,
# RESEARCH42 R42-12). Its only carrier is the Roar's hidden support SupportFerociousRoarPlayer, which supports the Warcry
# socketed in it: 30% at level 1 to 87% at 20, +1.5% a quality point (checked: game 26650308 GrantedEffectStatSets /
# PerLevel / QualityStats for every row holding the stat: stat set 313 and granted effect 250 only; PoB act_str.lua the
# same). PoB maps it to ExertIncrease (SkillStatMap 2709, ModParser 2702), and NOTHING reads ExertIncrease for damage:
# CalcOffence 3751 adds only EmpoweredIncrease to an Empowered attack (ModCache's "Empowered Attacks deal N% increased
# Damage"); CalcMirages 391 reads ExertIncrease only for a mirage's own skill; CalcSections only displays it (checked:
# every "ExertIncrease" / "EmpoweredIncrease" in PoB's Modules, Data and ModCache). An UNDERCOUNT: the Roar's Empowered
# attacks got none of it. Counted here as increased Attack damage on the main skill at the share of its uses the Roar's
# Warcry Empowers (Assumptions.empowered_uses(only=Ferocious Roar): its Empowers a use x the group's use rate, capped
# at the main skill's uses), the mean over its uses (an increase on some uses: averaged, MEDIUM).
ROAR_EMPOWERED_STAT = "warcry_grant_damage_+%_to_exerted_attacks"


def roar_empowered_lines(value, empowered: float, uses: float, main: str, how: str = "",
                         group: int | None = None) -> tuple[list, list]:
    """(mods, notes): Ferocious Roar's `value`% increased damage on `empowered` of the main skill's `uses` a second,
    for the main skill's own socket `group` (AUDIT70's note on 90433c000: PoB tags the line by skill NAME, so without
    the group a same-name copy in another group took the bonus too; models.in_group / main_group_only)."""
    from builder.search import models
    value, empowered, uses = float(value or 0.0), float(empowered or 0.0), float(uses or 0.0)
    if value <= 0 or empowered <= 0 or uses <= 0:
        return [], []
    share = min(empowered / uses, 1.0)
    mods = models.in_group([models.line("1% increased Attack Damage", value * share, skill=main)], group, {main})
    notes = [{"label": "Ferocious Roar: its Empowered attacks' increased damage*",
              "value": f"{value:g}% increased damage on {share:.0%} of {main}'s uses: +{value * share:.1f}% on average",
              "confidence": "MEDIUM",
              "basis": ("'Attacks Empowered by Socketed Skills deal N% increased damage' (the Roar's support stat "
                        f"{ROAR_EMPOWERED_STAT}); PoB maps it to ExertIncrease, which no damage calculation reads "
                        f"(POBA2B, an UNDERCOUNT before); the Roar's Warcry Empowers {share:.0%} of the uses"
                        + (f" ({how})" if how else "")),
              "play": ("Ferocious Roar's bonus reaches only the attacks its Warcry Empowers: use the Roar before the "
                       "attacks you want boosted")}]
    return mods, notes
