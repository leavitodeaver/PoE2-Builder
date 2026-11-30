"""MECH123 (MECH-A), through a real engine: bridge.curseEffect gives Repulsion's own curse-effect terms (PoB gives the
curse no Curse buff, so cursesInflicted can't) and the boss's: PoB's default Boss preset halves curse effect on it
(CurseEffectOnSelf MORE -50, MonsterUnique13), so conditions.repulsion_fragility reads 10 Fragility. Needs the
game-data dump."""

from __future__ import annotations

import faulthandler

import pytest

from builder.search import conditions, models


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_repulsions_curse_effect_and_the_bosss_halving(engine):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    missing = engine.call("curseEffect", skill=models.REPULSION)
    assert missing["found"] is False and missing["bossMore"] == pytest.approx(0.5)
    engine.call("addSkillGroup", text=f"{models.REPULSION} 20/0 1")
    got = engine.call("curseEffect", skill=models.REPULSION)
    assert got["found"] is True and got["inc"] == pytest.approx(0) and got["more"] == pytest.approx(1)
    assert got["bossMore"] == pytest.approx(0.5)
    assert conditions.repulsion_fragility(got)[0] == pytest.approx(10.0)


def test_our_curse_uptime_scale_is_left_out_of_the_fragility(engine):
    # (models.curse_model scales a curse to its share on the boss with "1% more Effect of your Curses", tagged
    # CURSE_UPTIME_TAG; the Fragility count is the curse's strength while it is on: probe POE2T6877 read 0.0295 for
    # 6a7a3e26b8's 0.59 Blasphemy x a 5% share before the tag)
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spark 20/0 1", main=True)
    engine.call("addSkillGroup", text=f"{models.REPULSION} 20/0 1")
    scale = models.line("1% more Effect of your Curses", -95, skill=models.REPULSION, tag=models.CURSE_UPTIME_TAG)
    other = models.line("1% more Effect of your Curses", -10, skill=models.REPULSION)
    engine.call("setAssumptions", mods=[scale, other])
    got = engine.call("curseEffect", skill=models.REPULSION)
    assert got["more"] == pytest.approx(0.9)  # (the untagged line stays; the uptime scale is left out)
