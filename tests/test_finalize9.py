"""FINALIZE9 (the manager 12 Dec 11:06; BUILDTEST9's bt44 F22): the reload check compares numbers within the re-settle
note's tolerance and keeps both values of every field that differs."""
from __future__ import annotations

from builder.search import inner


def test_reload_same_within_tolerance():
    assert inner.reload_same(10329.5, 10329.5)
    assert inner.reload_same(10329.5, 10330.0)  # 0.005% apart
    assert inner.reload_same(0, 0.0)
    assert not inner.reload_same(10000.0, 10100.0)  # 1% apart: past 0.5%
    assert not inner.reload_same("a", "b")
    assert not inner.reload_same(True, False)
    assert not inner.reload_same(None, 1.0)


def test_reload_tolerance_switch_off_is_exact(monkeypatch):
    monkeypatch.setattr(inner, "RELOAD_TOLERANCE", False)
    assert not inner.reload_same(10329.5, 10330.0)
    assert inner.reload_same(1.0, 1.0)


def test_reload_values_keeps_both_numbers():
    field = inner.RESULT_FIELDS[0]
    out = inner.reload_values({"stats": {field: 1.0}}, {"stats": {field: 1.001}})
    assert out == {field: [1.0, 1.001]}
    assert inner.reload_values({"stats": {field: 1.0}}, {"stats": {field: 1.0}}) == {}
