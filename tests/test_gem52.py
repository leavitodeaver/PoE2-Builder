"""GEM52: Twister's quality chance of an additional twister (models.twister_extra_model)."""
from __future__ import annotations

import pytest

from builder.search import models
from builder.search import recovery

TW = models.Skill(name="Twister", group=1, attack=True)
SEEN = {"ProjectileCount": 3, "ProjectileSpeedMod": 1.0, "Duration": 3.0, "AreaOfEffectRadiusMetres": 0.5}


def hits(stats):
    return recovery.twister_hits(stats, 1.0)[0]


def test_twenty_percent_is_the_expected_hits_over_the_roll():
    mods, notes = models.twister_extra_model(TW, 20, SEEN, hits)
    base, more = hits(SEEN), hits({**SEEN, "ProjectileCount": 4})
    assert more > base > 1
    want = (0.2 * more + 0.8 * base) / base
    assert mods[0]["value"] == pytest.approx(100 * (want - 1), abs=1e-3)  # (raw_mod rounds)
    assert notes[0]["value"] == f"x{want:.4f}"


def test_no_chance_no_hits_or_forbidden_moves_nothing():
    assert models.twister_extra_model(TW, 0, SEEN, hits) == ([], [])
    assert models.twister_extra_model(None, 20, SEEN, hits) == ([], [])
    assert models.twister_extra_model(TW, 20, SEEN, hits, {models.TWISTER_EXTRA_ENTRY}) == ([], [])
    # an open arena (the hits stay 1 whatever the count): a note, no mod
    mods, notes = models.twister_extra_model(TW, 20, SEEN, lambda s: 1.0)
    assert mods == [] and notes[0]["value"] == "x1.000"


def test_the_chance_caps_at_one_more_twister():
    full = models.twister_extra_model(TW, 100, SEEN, hits)[0][0]["value"]
    over = models.twister_extra_model(TW, 250, SEEN, hits)[0][0]["value"]
    assert over == pytest.approx(full)
    assert full == pytest.approx(100 * (hits({**SEEN, "ProjectileCount": 4}) / hits(SEEN) - 1), abs=1e-3)
