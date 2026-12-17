"""(GEMR21) fight_ramp's CHANNEL_TRIGGERS match the 1.0 gem's own name, "Cast while Channelling" (lower-case w): a main
it feeds is cut by the busy share like any pressed main (before, it read as triggered: an OVERCOUNT)."""
import pytest

from builder.search import fight_ramp as fr
from tests.test_ramp10_meta_energy import _Build, pool  # noqa: F401  (the fixture, reused)


@pytest.mark.parametrize("name", ["Cast while Channelling", "Cast While Channelling"])
def test_the_1_0_name_is_cut_by_the_busy_share(pool, monkeypatch, name):  # noqa: F811
    b = _Build(100.0, {"Speed": 0.1, "CombinedDPS": 100.0, "TotalDPS": 100.0})
    b._main["gems"].append({"name": name, "support": False, "enabled": True})
    monkeypatch.setattr(b.objective, "busy", lambda: 0.5)
    assert fr.main_triggered(b) == (False, "fed by your own channel")
    assert "0.05 uses a second" in fr.main_uses_scale(b)[0]["basis"]
