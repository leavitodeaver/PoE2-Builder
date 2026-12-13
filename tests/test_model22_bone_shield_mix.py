"""R10 MODEL22 (AUDIT89 A67-206): Bone Offering's shields lost a second (models._SHIELD_EXPLODED) come out of the Guard /
Ice Armour wrappers at the same weights as the deaths, not as the last variant's figure. Pure."""
from __future__ import annotations

import pytest

from builder.search import assumptions, models


def _kills(defence, *rest, **kw):
    """A stand-in boss_kills: deaths and shields lost both = the defence's 'x' (a guarded / armoured copy differs)."""
    x = defence["x"]
    models._SHIELD_EXPLODED[0] = 10 * x
    return x, "how"


def test_guarded_shields_mix_like_the_deaths(monkeypatch):
    monkeypatch.setattr(models, "with_guard", lambda d, amount: {"x": d["x"] / (1 + amount)})
    kill = assumptions.guarded_kills(_kills, [(1.0, 0.25), (3.0, 0.25)])
    rate, _ = kill({"x": 2.0})
    assert rate == pytest.approx(0.5 * 2.0 + 0.25 * 1.0 + 0.25 * 0.5)
    assert models._SHIELD_EXPLODED[0] == pytest.approx(10 * rate)  # (was the last variant's: 10 x 0.5)


def test_iced_shields_mix_like_the_deaths(monkeypatch):
    monkeypatch.setattr(models, "with_taken", lambda d, more: {"x": d["x"] * 0.5})
    kill = assumptions.iced_kills(_kills, 0.4)
    rate, _ = kill({"x": 2.0})
    assert rate == pytest.approx(0.4 * 1.0 + 0.6 * 2.0)
    assert models._SHIELD_EXPLODED[0] == pytest.approx(10 * rate)  # (was the armoured copy's: 10 x 1.0)
