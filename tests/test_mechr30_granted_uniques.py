"""MECHR30 turn 2 item 4: Flamewalker / Radiance at the level PoB built (the character level / attributes, 0.5.4 line
49), not the line's 20 alone."""
from builder.search import mecha2


def test_flamewalker_at_the_built_level():
    line = "Grants Skill: Level 20 Flamewalker"
    assert mecha2.flamewalker_fire(line, 14) < mecha2.flamewalker_fire(line) == mecha2.flamewalker_fire(line, 20)
    assert mecha2.flamewalker_fire("nothing", 14) is None


def test_radiance_at_the_built_level():
    texts = ["Grants Skill: Level 20 Radiance"]
    at20 = mecha2.radiance_ignite(texts, 4.0, 1.0, 1.0)
    at14 = mecha2.radiance_ignite(texts, 4.0, 1.0, 1.0, built_level=14)
    assert at14[2] < at20[2] and "level 14" in at14[1]
    assert mecha2.radiance_ignite(texts, 4.0, 1.0, 1.0, built_level=None)[2] == at20[2]
