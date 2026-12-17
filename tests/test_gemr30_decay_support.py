"""GEMR30 (the manager's 13:05 decision; MECHR26 row 418, an UNDERCOUNT): the Decay support's 100% more Decay inflicted
(support_decay_decay_inflicted_+%_final 100) doubles the Decay its group's Contagion / Essence Drain / Profane Ritual put
on the boss, the pool Soul Extraction removes (builder/preview/soul.py decay_sources)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import soul


class _Build(SimpleNamespace):
    def main_group(self):
        return {"index": 1, "gems": [{"name": "Soul Extraction", "level": 20}]}

    def groups(self):
        gems = [{"name": "Contagion", "level": 20}] + ([{"name": "Decay", "level": 1, "enabled": self.on}]
                                                        if self.held else [])
        return [self.main_group(), {"index": 2, "enabled": True, "skills": [{"name": "Contagion"}], "gems": gems}]

    def call(self, method, **kwargs):
        if method == "sourceLines":
            return {"lines": []}
        assert method == "useRates"
        return {"rates": [{"duration": 5.0, "speed": 1.0}]}


@pytest.fixture(autouse=True)
def _rate(monkeypatch):
    from builder.search import conditions, models

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda rate, choices=None: (0.2, "once a duration", False))
    monkeypatch.setattr(models, "press_choices", lambda build: {})


def test_decay_support_doubles_the_groups_decay():
    plain, _ = soul.decay_sources(_Build(held=False, on=True))
    doubled, how = soul.decay_sources(_Build(held=True, on=True))
    assert plain[0][1] == pytest.approx(2817 / 60)  # (Contagion 20: the 1.0 table)
    assert doubled[0][1] == pytest.approx(2 * 2817 / 60) and "the Decay support's 100% more" in " ".join(how)
    # a disabled Decay gem: nothing
    assert soul.decay_sources(_Build(held=True, on=False))[0][0][1] == pytest.approx(2817 / 60)


def test_soul_extraction_holds_more_decay_with_it():
    main = SimpleNamespace(name="Soul Extraction")
    plain = soul.soul_model(_Build(held=False, on=True), main, {})[0][0]["value"]
    doubled = soul.soul_model(_Build(held=True, on=True), main, {})[0][0]["value"]
    # Contagion 20 alone holds 2,817 / 160,087 of the level-20 removal; doubled, twice that (models.decay_on_target)
    assert doubled == pytest.approx(2 * plain, rel=1e-3) and doubled > plain
