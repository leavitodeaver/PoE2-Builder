"""R10 MECHAB1's 1.0 models (the second MECH-A worker: ailments, buildup, Armour Break, Exposure, grounds and the uniques /
supports that feed them; scratch/manager/r10/queues/MECHA2.tsv). Each model cites its 1.0.0 patch-note line
(scratch/manager/research/patchnotes/1.0.0.md); numbers the notes don't give are PROVISIONAL (poe2db 1.0, 8 Dec 2026) in one
named constant each, for the 11 Dec game-file export to replace; readings that can't be settled before 1.0 are on
scratch/manager/r10/recheck/MECHAB1.md. Pure functions: the Conditions / Assumptions hooks hand them the build's numbers."""
from __future__ import annotations

from builder import rules10
from builder.search import models
from builder.search.objective import number


# Brittle Armour (1.0.0 line 1197; an UNDERCOUNT for Cold hitters): "Brittle Armour: Now also has Fully Broken Armour you
# inflict with Supported Skill also increases Cold Damage Taken from Hits." Read as PoB reads its 0.5 twins ("fully broken
# armour you inflict also increases fire / cold and lightning damage taken from hits": ModParser's ArmourBreak<Element>
# DamageTaken flags, CalcPerform 727-742: the Fully Broken effect, 20 x (1 + increased effect), also on that element's
# damage taken from Hits): the boss's Cold damage taken from Hits rises by Fully Broken's 1.0 25% (models.FULLY_BROKEN_INC_10
# on PoB's 20) while it is Fully Broken, for the Full Breaks the supported (main) skill inflicts: its share of the Armour
# broken a second (1 - the other groups' Breaks over the total, conditions._break_endurance's split; MEDIUM: a Full Break
# credited to the sources in proportion to the Armour they break). PoB's flag can't be weighed by a share, so the 25% is
# a raw Cold damage taken INC on the boss under its ArmourFullyBroken condition (the box's ON arm), x the share. Not
# carried: the build's increased Fully Broken / Sundered effect lines on the Cold part (a small UNDERCOUNT, MEDIUM). The
# support on a side skill only: 0 (conditions reads it on the main skill only, as its Freeze-break; a GAP, labelled).
# Caveats checked: what changes it, by meaning: the Full Break share (the Armour Break model: every source), who completes
# the Full Breaks (the split above), Fully Broken's effect (the INC lines: not carried, above), Sundered Armour (its
# raise on the Cold part: not carried), the boss's Cold hits (only Cold damage from Hits gains).
BRITTLE_ARMOUR = "Brittle Armour"
FULLY_BROKEN_TAKEN_10 = 25.0  # % (1.0.0 line 561: "Fully Broken Armour now grants 25% increased Physical Damage taken")


def brittle_main_share(stats: dict) -> tuple[float, str]:
    """(the share of the boss's Full Breaks the main skill inflicts, how) when Brittle Armour supports it (conditions put
    stats["_brittle_break"]); (0.0, "") without it."""
    if not stats.get("_brittle_break"):
        return 0.0, ""
    total = number(stats.get("_break_rate_all"))
    scale = number(stats.get("_break_side_scale")) or 1.0
    side = sum(number(o[1]) for o in stats.get("_break_others") or []) * scale
    share = max(0.0, 1.0 - side / total) if total > 0 else 1.0
    return share, (f"{share:.0%} of the Armour broken is the supported main skill's" if share < 1
                   else "the supported main skill inflicts every Full Break")


def brittle_cold_mods(share: float, how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Brittle Armour's 1.0 Cold damage taken (the note above); none under 0.5 or without the support."""
    if not rules10.on() or share <= 0:
        return [], []
    value = FULLY_BROKEN_TAKEN_10 * min(share, 1.0)
    return ([models.raw_mod("ColdDamageTaken", "INC", value, enemy=True, enemy_condition="ArmourFullyBroken", hit_only=True)],
            [{"label": "Brittle Armour: Fully Broken also raises Cold damage taken (1.0)*",
              "value": f"+{value:.3g}% increased Cold damage taken from Hits while Fully Broken",
              "confidence": "MEDIUM (1.0.0 line 1197; RE-CHECK at 1.0: the effect's size taken as Fully Broken's 25%)",
              "basis": (f"Fully Broken Armour the supported skill inflicts also increases Cold damage taken from Hits: "
                        f"{FULLY_BROKEN_TAKEN_10:g}% x {min(share, 1.0):.0%} ({how}); the build's increased Fully Broken "
                        "effect lines and Sundered Armour not carried on the Cold part (a small undercount)")}])
