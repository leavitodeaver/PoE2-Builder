"""SEARCH60: a part-time effect's note carries its own model's confidence for the uptime (MECH132 via the manager 4 Dec:
AUDIT57 quoted 2b75e's Freeze / Chill uptimes as 'theory', SEARCH's blanket label). Pure, no PoB."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search.inner import uptime_confidence


def test_the_models_own_label_is_quoted():
    conditions = SimpleNamespace(uptime_confidence={"conditionEnemyChilled": "MEDIUM-HIGH"})
    text = uptime_confidence(conditions, "conditionEnemyChilled")
    assert text.startswith("the uptime MEDIUM-HIGH (its model's)")
    assert text.endswith("weighed as independent of the other part-time effects: theory")


def test_no_label_says_so_instead_of_theory():
    for conditions in (SimpleNamespace(), SimpleNamespace(uptime_confidence={})):
        text = uptime_confidence(conditions, "conditionEnemyFrozen")
        assert "its model gives no label (UNLABELLED)" in text
        assert not text.startswith("theory")
