"""MECHR10 (GEMR13 via the manager 19:34): Conditions.evidence publishes the charge model's full inputs on the build
(conditions.CHARGE_STATS), so a per-skill reader (gem-10's r10_gemr1.skill_frenzy_gains) can rate a gain line that
needs the kills, Mark uses or buildups; with lighter stats such a line reads 0. Pure."""
from __future__ import annotations

import inspect
from types import MappingProxyType, SimpleNamespace

from builder.search import conditions

LINE = "Gain a Frenzy Charge on Kill"


def _rate(stats):
    got = conditions._charge_rate(LINE, "Frenzy", stats)
    return 0.0 if got is None else got[0]


def test_charge_stats_reads_the_published_view_as_a_plain_dict():
    build = SimpleNamespace()
    assert conditions.charge_stats(build) == {}
    setattr(build, conditions.CHARGE_STATS, MappingProxyType({"_kills": (0.5, 0.5, "adds")}))
    got = conditions.charge_stats(build)
    assert got == {"_kills": (0.5, 0.5, "adds")} and isinstance(got, dict)


def test_a_kill_line_needs_the_full_stats():
    light = {"Speed": 2.0, "HitChance": 100}
    full = {**light, "_kills": (0.5, 0.5, "the boss preset's adds")}
    assert _rate(light) == 0.0
    assert _rate(full) > 0.0


def test_evidence_publishes_its_stats_on_the_build():
    src = inspect.getsource(conditions.Conditions.evidence)
    assert "setattr(self.build, CHARGE_STATS, self._share_stats)" in src
