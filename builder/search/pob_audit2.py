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
STAT_ONLY_WHILE_MOVING = frozenset({
    "Tame Beast", "Toxic Domain", "Toxic Growth", "Convalescence", "Feast of Flesh", "Wind Blast", "Requiem",
    "Predator's Mark", "Thrashing Vines", "Conductive Runes", "Grim Pillars", "Hollow Shell", "Meditate",
    "Ritual Sacrifice", "Soaring Midnight", "His Grave Command", "Primal Avatar",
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
