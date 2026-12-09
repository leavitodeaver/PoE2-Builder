"""R10 ITEMS1: uniques 1.0 brings back (1.0.0 lines 269-270, 343-346)."""
from __future__ import annotations

from builder.search.context import gone_unique


def test_thunderstep_back_only_with_its_10_text(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert gone_unique("Thunderstep", "Thunderstep\nOld text")
    assert not gone_unique("Thunderstep", "Thunderstep\nGrants Skill: Level 20 Thunderous Impact")
    assert gone_unique("Infernoclasp", "anything") and not gone_unique("Molten Tenet", None)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert gone_unique("Thunderstep", "Thunderstep\nGrants Skill: Level 20 Thunderous Impact")


def test_refutation_gone_in_10_only(monkeypatch):
    """(1.0.0 line 1044, GEM77's routed row) Refutation can no longer be obtained in 1.0."""
    from types import SimpleNamespace

    from builder.search.context import Context

    gems = [{"name": "Refutation", "levelRequirement": 1}, {"name": "Spark", "levelRequirement": 1}]
    fake = SimpleNamespace(data=SimpleNamespace(gems=gems), level=90)
    pick = Context.__dict__["gems"].func
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert set(pick(fake)) == {"Spark"}
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert set(pick(fake)) == {"Refutation", "Spark"}
