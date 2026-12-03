"""SEARCH57 (GEM61's ask via the manager 3 Dec): Build.worse takes a tolerance; state.SETTLE_NOISE is the settle's own
0.1%-of-DPS rest line in score units; relevel_added uses it (a raise is kept unless the score fell past the settle's
noise); every other caller keeps EPSILON unless POE2_SEARCH_WORSE_NOISE=1. Pure: a stand-in with Build.worse's state."""
import math
from types import SimpleNamespace

from builder.search import gems, state


def judge(score, monkeypatch, noise=False, **kw):
    monkeypatch.setattr(state, "WORSE_NOISE", noise)
    stand_in = SimpleNamespace(score=score, phase="x", reverts={}, judging_keeps=lambda: False)
    return state.Build.worse(stand_in, -96.73023, **kw)


def test_the_settle_noise_is_a_tenth_of_a_percent_of_dps():
    assert math.isclose(state.SETTLE_NOISE, math.log1p(0.001))


def test_gem61s_roar_gap_is_worse_only_at_epsilon(monkeypatch):
    assert judge(-96.73038, monkeypatch)  # (the old check: 1.5e-4 below, past EPSILON)
    assert not judge(-96.73038, monkeypatch, tolerance=state.SETTLE_NOISE)
    assert not judge(-96.73038, monkeypatch, noise=True)
    assert judge(-96.73023 - math.log1p(0.01), monkeypatch, noise=True)  # (a real 1% DPS loss stays a loss)


def test_relevel_reads_the_settle_noise():
    assert gems.RELEVEL_TOLERANCE == state.SETTLE_NOISE  # (POE2_SEARCH_RELEVEL_NOISE unset)
    import inspect
    assert "build.worse(before, tolerance=RELEVEL_TOLERANCE)" in inspect.getsource(gems.Gems.relevel_added)
