"""GEMR35 (the manager 19 Dec 07:43 FOR GEM, from PARSE21; parse-3 18126cfc6 / 451dec25d): the gem lane's Heavy Stun
readers (Kinetic Overload, Retaliate's parry, the Retaliate Raise Shield taps) read each blocked / parried hit from the
mix (r10_gemr1.hit_mix: parse-3's recovery.hit_mix where present, else heavy_buildups), not one average hit. Pure."""
from types import SimpleNamespace

import pytest

from builder.search import models, recovery, r10_gemr1 as g


def test_one_hit_size_matches_the_old_climb():
    for mean in (0.25, 0.3, 0.07):
        more, hits = g.kinetic_factor(mean, 10)
        mix, fill = g.kinetic_mix([(1.0, mean)], 10)
        assert fill == pytest.approx(hits, abs=1e-6) and mix == pytest.approx(more, rel=2e-3)
    assert g.kinetic_mix([], 10) == (1.0, 0.0)


def test_a_mix_is_not_its_mean():
    """Half the hits fill the bar alone, half build 10%: the mean (55%) says 2 hits a climb at 0% / 55%; the mix
    climbs mostly in 10% steps until a big hit ends it."""
    mix = [(0.5, 1.0), (0.5, 0.1)]
    more, fill = g.kinetic_mix(mix, 10)
    mean_more, mean_hits = g.kinetic_factor(0.55, 10)
    assert fill != pytest.approx(mean_hits) and more != pytest.approx(mean_more)
    assert 1.0 < more < mean_more  # (the big hits end climbs early, at a low bar)


def test_hit_mix_prefers_parse3s_reader(monkeypatch):
    monkeypatch.setattr(recovery, "heavy_buildups", lambda s, sc: ([(1.0, 0.2)], "types"), raising=True)
    monkeypatch.delattr(recovery, "hit_mix", raising=False)
    assert g.hit_mix({}, 1.0) == ([(1.0, 0.2)], "types")
    monkeypatch.setattr(recovery, "hit_mix", lambda s, sc: ([(0.5, 1.2), (0.5, 0.1)], "skills"), raising=False)
    assert g.hit_mix({}, 1.0)[1] == "skills"


def test_taps_go_only_into_hits_that_dont_fill_the_bar(monkeypatch):
    shield = SimpleNamespace(name=models.RAISE_SHIELD)
    stats = {"_skills": [shield], "enemySkillTime": 0.7, "StunThreshold": 1000}
    monkeypatch.setattr(g, "hit_mix", lambda s, sc: ([(0.5, 1.5), (0.5, 0.2)], "mix"))
    got = models.retaliate_taps(stats, 0.35)
    assert got.taps > 0 and "20% of the bar" in got.how  # (the mean 85% would hold longer; 1.5 alone stuns)
    assert got.taps <= 0.5 / 0.7 + 1e-9  # (only the half of the blockable hits that don't fill it)
    monkeypatch.setattr(g, "hit_mix", lambda s, sc: ([(1.0, 1.5)], "mix"))
    assert models.retaliate_taps(stats, 0.35).taps == 0.0
