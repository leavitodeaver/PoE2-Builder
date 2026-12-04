"""MECHC78 (on loan, GEM paused): models.stun_set_model cuts PoB's Shockwave set with a "Damage" MORE line in BOTH
branches, so the Shockwave's ailments (Ignite) shrink with its hits whether or not another skill adds Heavy Stuns.
Before, a share above 0 sent "DPS", which left the Shockwave set's Ignite whole (an OVERCOUNT: THE USER's Boyfist,
objective 6,675 -> 4,952 with the fix, POE2T0725 / 0726)."""
import pytest

from builder.search import models
from builder.search.models import Skill
from tests.test_gem_description_mode import MAIN_STUN_STATS, _bone_sets


def cut(primed: float, scored: str = "Shockwave", name: str = "Boneshatter"):
    sets = _bone_sets() if name == "Boneshatter" else [{"label": "Wing Blast", "TotalDPS": 58.3, "Speed": 1.0},
                                                       {"label": "Shockwave", "TotalDPS": 330.5, "Speed": 1.0}]
    return models.stun_set_model(Skill(name, 1, attack=True, melee=True), scored, sets, MAIN_STUN_STATS, primed, "x")[0]


@pytest.mark.parametrize("name", ["Boneshatter", "Wing Blast"])
@pytest.mark.parametrize("primed", [0.0, 0.003, 2.0, 500.0])
def test_the_shockwave_cut_is_a_damage_line_in_both_branches(name, primed):
    mods = cut(primed, name=name)
    # (GEM62: the Damage line carries PoB's CalcArmourAsThoughDealing at 1 / its factor, so the boss's Armour sees the
    # hit as without it; still no "DPS" line)
    assert [m["name"] for m in mods] == ["Damage", models.ARMOUR_AS_THOUGH_LINE]
    assert (1 + mods[0]["value"] / 100) * (1 + mods[1]["value"] / 100) == pytest.approx(1, rel=1e-4)


def test_the_cut_is_a_damage_line_when_the_strike_is_scored_and_shockwaves_come():
    mods = cut(2.0, scored="Initial Strike")
    assert mods and mods[0]["name"] == "Damage" and mods[0]["value"] > 0  # (the Shockwaves add to the Strike)
