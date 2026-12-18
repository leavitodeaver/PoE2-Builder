"""GEMR33 row 1b: Earthrend's extra Fissures (1.0 makes it a Fissure skill; models.FISSURE_SETS leaves it out)."""
import pytest

from builder.search import models, r10_gemr1 as g
from builder.search.models import Skill


def test_count_reads_supports_and_both_chances():
    n, how = g.earthrend_fissures({}, {}, [])
    assert n == 1.0 and "no extra" in how
    texts = ["Skills which create Fissures have a 50% chance to create an additional Fissure",
             "30% Surpassing Chance to create an additional Fissure",
             "20% Surpassing Chance to create an additional Fissure"]
    n, _ = g.earthrend_fissures({models.FISSURE_CHANCE_STAT: 10}, {models.FISSURE_EXTRA_STAT: 2}, texts)
    assert n == pytest.approx(1 + 2 + 0.6 + 0.5)


def test_surpassing_past_100_gives_a_second_extra():
    texts = ["30% Surpassing Chance to create an additional Fissure"] * 5
    assert g.earthrend_fissures({}, {}, texts)[0] == pytest.approx(2.5)


def test_factor_and_mod():
    assert g.earthrend_factor(1.0) == pytest.approx(1.0)
    assert g.earthrend_factor(3.0) == pytest.approx(2.0)  # 3 Fissures + 1 eruption over 1 + 1
    assert g.earthrend_factor(3.0, all_eruptions=True) == pytest.approx(3.0)
    main = Skill(name="Earthrend")
    mods, notes = g.earthrend_for(main, {}, {models.FISSURE_EXTRA_STAT: 2}, [])
    assert mods[0]["name"] == "DPS" and mods[0]["value"] == pytest.approx(100.0, rel=1e-3)
    assert mods[0][models.HIT_CUT_PER_USE] == pytest.approx(2.0)
    assert g.earthrend_for(main, {}, {}, []) == ([], [])
    assert g.earthrend_for(main, {}, {models.FISSURE_EXTRA_STAT: 2}, [], {g.EARTHREND_ENTRY}) == ([], [])
    assert g.earthrend_for(Skill(name="Sunder"), {}, {models.FISSURE_EXTRA_STAT: 2}, []) == ([], [])
