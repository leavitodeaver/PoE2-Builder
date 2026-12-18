"""MECHR40 row 6: Blade Plunge's Fissures a plunge (= Blades) from its own count with quality, its supports' and the
build's chance lines (GEMR33's note: 1.0 has 3 + 0.05 a quality and Upheaval-type lines reach it)."""
from builder.preview import plunge
from builder.search import models


def test_fissures_a_plunge():
    assert plunge.fissures_a_plunge({}, {}, []) == 3.0
    assert plunge.fissures_a_plunge({models.FISSURE_BASE_STAT: 4}, {models.FISSURE_EXTRA_STAT: 2}, []) == 6.0
    line = "Skills which create Fissures have a 50% chance to create an additional Fissure"
    assert plunge.fissures_a_plunge({models.FISSURE_BASE_STAT: 4}, {}, [line]) == 4.5


def test_more_fissures_fill_the_limit_sooner():
    assert plunge.channel_units(3) == plunge.channel_units(3, plunge.LIMIT, 3)  # (the default unchanged)
    assert plunge.channel_units(3, 10, 4) == 2.5 * 8 + 2  # (8 primed, the 9th-12th: 2 more to the Limit 10)
    _, three_rows, _ = plunge.plunge_dps(1.5, 100.0, 1.0, 10, 20, 3)
    _, n4, per4 = plunge.plunge_dps(1.5, 100.0, 1.0, 10, 20, 4)
    every3, _, _ = plunge.plunge_dps(1.5, 100.0, 1.0, 10, 20, 3)
    every4, _, _ = plunge.plunge_dps(1.5, 100.0, 1.0, 10, 20, 4)
    assert every4 > every3  # (the "all under the boss" row grows)
