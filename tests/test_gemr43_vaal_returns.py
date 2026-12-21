"""GEMR43 row 3 (RESEARCH132 Q2 (c)): a boss that walks back into a Blood Field is affected again. The headline keeps
'never returns' (the lower reading); vaal_field_back gives a labelled 'returns' row from the preset's own moves."""
import math

import pytest

from builder.preview import knight


def test_no_return_is_the_old_reading():
    for k in (0.05, 0.3):
        old = sum((math.exp(-k * a) - math.exp(-k * b)) / k for a, b in ((0.0, 4.0), (8.0, 10.0)))
        assert knight.vaal_field_exposure(10.0, 4.0, 8.0, k) == pytest.approx(old)
        assert knight.vaal_field_exposure(10.0, 4.0, 8.0, k, 0.0) == pytest.approx(old)


def test_returns_lie_between_never_returning_and_never_leaving():
    never_leaves = knight.vaal_field_exposure(10.0, 4.0, 8.0)
    gone = knight.vaal_field_exposure(10.0, 4.0, 8.0, 0.3)
    back = knight.vaal_field_exposure(10.0, 4.0, 8.0, 0.3, 0.2)
    assert gone < back < never_leaves


def test_returns_settle_at_the_two_rates_share():
    # a field standing the whole long window: the boss in it r / (k + r) of the time, once settled
    k, r = 0.5, 0.25
    got = knight.vaal_field_exposure(1000.0, 1000.0, 8.0, k, r)
    assert got / 1000.0 == pytest.approx(r / (k + r), rel=0.01)


def test_the_return_rate_reads_the_presets_moves(monkeypatch):
    from builder.search import bosses, conditions

    monkeypatch.setattr(bosses, "relocations", lambda stats, reading, gain=True: (0.1, 5.0, "test preset"))
    monkeypatch.setattr(bosses, "hit_radius", lambda stats: (1.0, "test"))
    monkeypatch.setattr(conditions, "ground_surface_scale", lambda stats: 1.0)
    b, how = knight.vaal_field_back({"x": 1})
    assert b == pytest.approx(0.1 * (1 - math.exp(-3.0 / 5.0)))
    assert "LOW" in how and "RESEARCH132" in how
    # the leave rate (vaal_field_escape) and the return rate share the preset's moves: every move goes one way or the other
    k = knight.vaal_field_escape({"x": 1})[0]
    assert k + b == pytest.approx(0.1)
    assert knight.vaal_field_back(None) is None
    monkeypatch.setattr(bosses, "relocations", lambda stats, reading, gain=True: (0.0, 0.0, "still"))
    assert knight.vaal_field_back({"x": 1})[0] == 0.0
