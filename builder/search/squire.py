"""SQUIRE2 (25 Dec 2026): a Squire build judged by its real worth (THE USER's find, SQUIRE1's report). MISSING_LIST U140 to U151.

Summon Squire (the Knight's Esteemed Mentor) is a second geared character: his own weapon and armour, melee skills socketed in
his gem, and what reaches him from you. Each section names the game's own lines (game 27643583, patch 1.0.1), what was read
before, the build-side sources that change the number ("Caveats checked") and how sure it is. What holds for any Linked minion
or any minion near a Banner is written for any minion, not for him.
"""
from __future__ import annotations

from builder.search.models import number, with_taken

# ---------------------------------------------------------------------------------------------------------------------
# 1. He lives as long as he should (U141 = U67, U142).
# - U141: "Squire takes 80% less Damage" is SquireCompanionPlayer's own stat active_skill_minion_damage_taken_+%_final -80
#   (poe2db Summon Squire: the same). PoB has no mapping for it, so the boss's hits reached him at full size. The mapping is
#   in the bridge (installSocketCompanions: DamageTaken MORE on the summon's minions), so every reader of a minion's
#   damage taken sees it (useRates minionDefence, minion_boss_kills). Of the 1.0.1 skills in the overlay the Squire alone
#   carries this stat (checked: every file of the overlay's Data/Skills); another skill that did would be read the same way.
# - U142: Holyflame Link (The Hallowed Monarch, "Grants Skill: Level (1-20) Holyflame Link"): "Linked Minions take
#   significantly less damage", flame_link_minions_take_damage_+%_final (-54 at level 20, a quarter point more a quality
#   point). A Link holds ONE ally ("Targets an Ally to apply a buff which Links you to them"): with N of the same minion one
#   of them is covered, so a minion's own deaths are the mean over the N.
# Which minion you Link is yours to pick: the main skill's minion, else the summon with the fewest minions (the Link covers
# the largest share of it). It has no duration in the 1.0.1 data; it breaks 5 s after you are out of its range
# (link_grace_period_ms_override 5000), so on a boss it is taken as kept up (MEDIUM: SQUIRE1's film shows it dropping in
# crowded maps, not on the boss). A dead minion must be Linked again when it is back: that cast isn't charged (LOW, small:
# it comes once a death).
# Caveats checked: Link lines that change it. PassiveSkills links1 to links11 (Link Skill Buff Effect 10 to 20%, "Link to
# an additional random Ally") are in the game's table but on no tree we hold (checked: "Twinned Tethers", "Strong Links",
# "Link Skill" in data/pob-tree-1_0 and data/ggg-tree; of the Mods rows with a link_skill stat the Monarch's own is the
# one found): not read.
# Gap, said: a Link on a temporary minion (Raise Zombie) isn't read.
LINKED_TAKEN = "flame_link_minions_take_damage_+%_final"
LINK_SKILLS = ("Holyflame Link",)  # (the Links that lower a Linked minion's damage taken in 1.0.1's data)
NO_LINK = "without the Link on it"  # (a labelled row: its own words are its key)


def link_taken(build) -> tuple[float, str]:
    """(the Linked minion's damage-taken multiplier, how) of the build's Link; (1, "") without one."""
    names = {x.get("name") for g in build.groups() if g.get("enabled", True)
             for x in [*(g.get("skills") or []), *(g.get("gems") or [])]}
    held = [n for n in LINK_SKILLS if n in names]
    if not held:
        return 1.0, ""
    best, how = 1.0, ""
    for row in build.call("activeSkills", levelStats=held)["skills"]:
        less = number((row.get("levelStats") or {}).get(LINKED_TAKEN))
        if row.get("name") in held and less < 0 and 1 + less / 100 < best:
            best = max(1 + less / 100, 0.0)
            how = f"{row['name']}: the Linked minion takes {-less:g}% less damage"
    return best, how


def linked_copy(build, copies: dict) -> tuple | None:
    """The (skill, group) of `copies` ({copy: its minions}) that you Link: the main skill's, else the one with the fewest
    minions (the first of equals)."""
    if not copies:
        return None
    main = build.main_group() if callable(getattr(build, "main_group", None)) else None
    index = (main or {}).get("index")
    mine = [c for c in copies if index is not None and c[1] == index]
    return mine[0] if mine else min(copies, key=lambda c: max(number(copies[c]), 1.0))


def linked_kills(kills, taken: float, count: float):
    """`kills` (assumptions.boss_kills: defence first) with one of `count` minions Linked (its hits x `taken`): the mean
    deaths a second of one of them."""
    if taken >= 1.0:
        return kills
    count = max(number(count), 1.0)

    def linked(defence, *rest, **kw):
        rate, how = kills(defence, *rest, **kw)
        covered = kills(with_taken(defence, taken), *rest, **kw)[0]
        return (covered + (count - 1) * rate) / count, how
    return linked
