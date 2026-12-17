"""(MECHR13, AUDIT100 A67-393) The Wind Blade reader takes Slicing Winds' uptime for THIS pass, not the attribute a
later writer left from the previous pass."""
import sys
import types
from types import SimpleNamespace

import pytest

from builder.search import mechr1


def _fake_writer(up):
    calls = []

    def slicing_winds(build, main, stats):
        calls.append(stats)
        build.slicing_winds_up = 0.0
        build.slicing_winds_up = up(stats)
        return [], 0.0, []
    return slicing_winds, calls


def test_reads_this_pass_not_the_stale_attribute(monkeypatch):
    import builder.search as pkg
    writer, calls = _fake_writer(lambda stats: stats["charges"] * 6.0)
    fake = types.ModuleType("builder.search.r10_gemr1")
    fake.slicing_winds = writer
    monkeypatch.setitem(sys.modules, "builder.search.r10_gemr1", fake)
    monkeypatch.setattr(pkg, "r10_gemr1", fake, raising=False)
    build = SimpleNamespace(slicing_winds_up=0.9)  # (a previous candidate's uptime)
    assert mechr1.slicing_winds_uptime(build, object(), {"charges": 0.05}) == pytest.approx(0.3)
    assert len(calls) == 1
    # clamped to 0..1
    assert mechr1.slicing_winds_uptime(build, object(), {"charges": 1.0}) == 1.0


def test_without_the_writer_it_is_zero_not_stale(monkeypatch):
    import builder.search as pkg
    fake = types.ModuleType("builder.search.r10_gemr1")  # (a module with no slicing_winds)
    monkeypatch.setitem(sys.modules, "builder.search.r10_gemr1", fake)
    monkeypatch.setattr(pkg, "r10_gemr1", fake, raising=False)
    assert mechr1.slicing_winds_uptime(SimpleNamespace(slicing_winds_up=0.9), object(), {}) == 0.0
