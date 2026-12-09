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
