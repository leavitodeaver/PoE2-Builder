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
