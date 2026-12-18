"""GEMR30 (MECHR26 rows 31 / 32, an UNDERCOUNT): allow_minion_to_slam_as_a_player / allow_minion_to_warcry_as_a_player
sit on Summon Squire and Keeper of the Flame as well as the Spirit Vessel (1.0 overlay other.lua). A Warcry or Slam their
companion uses counts at PoB's minion Speed for the group; their Marks don't (the stats name Slams and Warcries only)."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions

GEMS = {"Infernal Cry": {"skillTypes": ["Warcry", "Area"]}, "Boneshatter": {"skillTypes": ["Slam", "Attack", "Melee"],
                                                                             "weaponTypes": ["One Hand Mace"]},
        "Sniper's Mark": {"skillTypes": ["Mark"]}, "Summon Squire": {"skillTypes": ["Minion", "Companion"]},
        "Keeper of the Flame": {"skillTypes": ["Minion", "Companion"]},
        "Earthshatter": {"skillTypes": ["Slam", "Attack", "Melee"], "weaponTypes": ["Staff", "One Hand Mace"]},
        "Spirit Vessel": {"skillTypes": []}}


def test_squire_warcry_counts_at_the_companions_rate(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    groups = [{"index": 2, "enabled": True, "gems": [{"name": "Infernal Cry"}, {"name": "Summon Squire"}]}]
    rates = lambda idx: [{"index": 2, "name": "Summon Squire", "minionSpeed": 0.2}]  # noqa: E731
    texts = ["Gain 10 Rage when you use a Warcry"]
    monkeypatch.setattr(conditions, "EVENT_WORDS", {"Warcry": conditions.EVENT_WORDS["Warcry"]})
    got, how = conditions.event_rates(groups, GEMS, "Boneshatter", {"Slam"}, 1.0, rates, texts)["Warcry"]
    assert got == pytest.approx(0.2) and "Summon Squire" in how and "warcry_as_a_player" in how
    assert conditions.companion_firsts(groups, GEMS) == {2: ("Infernal Cry", "Summon Squire")}
    # 0.5 rules: the 1.0 companions don't exist: not a companion group
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert conditions.companion_firsts(groups, GEMS) == {}


def test_squire_mark_is_its_own(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    groups = [{"index": 2, "enabled": True, "gems": [{"name": "Summon Squire"}, {"name": "Sniper's Mark"}]}]
    rates = lambda idx: [{"index": 2, "name": "Summon Squire", "minionSpeed": 0.5}]  # noqa: E731
    monkeypatch.setattr(conditions, "EVENT_WORDS", {"Mark": conditions.EVENT_WORDS["Mark"]})
    got, how = conditions.event_rates(groups, GEMS, "Boneshatter", {"Slam"}, 1.0, rates, ["when a Mark activates"])["Mark"]
    assert got == 0.0 and "its own" in how


def test_spirit_vessel_reading_unchanged(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    groups = [{"index": 3, "enabled": True, "gems": [{"name": "Spirit Vessel"}, {"name": "Infernal Cry"}]}]
    assert conditions.vessel_firsts(groups, GEMS) == {3: "Infernal Cry"}


def test_keeper_slam_feeds_slam_effects(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    groups = [{"index": 2, "enabled": True, "gems": [{"name": "Keeper of the Flame"}, {"name": "Earthshatter"}]}]

    class Build:
        ctx = SimpleNamespace(gems=GEMS)

        def call(self, name, **kw):
            if name == "activeSkills":  # (the player's copy is disabled by the bridge: not listed as usable)
                return {"skills": [{"name": "Earthshatter", "group": 2, "slam": True, "disabled": True}]}
            if name == "groups":
                return {"groups": groups}
            if name == "useRates":
                return {"rates": [{"index": 2, "name": "Keeper of the Flame", "minionSpeed": 0.3}]}
            raise KeyError(name)

    monkeypatch.setattr(assumptions.models, "press_choices", lambda build: {})
    total, names = assumptions.Assumptions.slam_feed(SimpleNamespace(build=Build()), SimpleNamespace(group=1))
    assert total == pytest.approx(0.3) and "Keeper of the Flame's companion" in names and "slam_as_a_player" in names
