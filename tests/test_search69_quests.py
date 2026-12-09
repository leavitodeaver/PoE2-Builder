"""SEARCH69 (COV79's note via the manager 9 Dec 01:45): the search takes every free quest-reward choice. PoB's list starts
at "None"; a reward the score can't see is still taken (on a tie: the current option, else the first listed); "None"
stays only when every option costs score; under the 1.0 rules the Seven Pillars reward is gone (1.0.0.md line 597).
Pure: a fake build holding PoB's quest list."""
import pytest

from builder.search.conditions import Conditions, quest_gone_at_10

QUESTS = [
    {"var": "questAct 2Valley of the TitansMedallion", "label": "Act 2: Valley of the Titans (Medallion)",
     "options": ["30% increased Charm Charges Gained\n\t+1 Charm Slot", "30% increased Charm Effect Duration\n\t+1 Charm Slot"]},
    {"var": "questAct 4Halls Of The DeadNgamahu's Test", "label": "Act 4: Halls Of The Dead (Ngamahu's Test)",
     "options": ["+5 to Strength", "+5% to Fire Resistance"]},
    {"var": "questInterlude 2QimahSeven Pillars", "label": "Interlude 2: Qimah (Seven Pillars)",
     "options": ["+5 to all Attributes", "5% increased Experience Gain\n\t-5% to all Elemental Resistances"]},
]
GAIN = {"+5 to Strength": 0.01, "+5% to Fire Resistance": 0.0, "+5 to all Attributes": 0.02,
        "5% increased Experience Gain\n\t-5% to all Elemental Resistances": -0.5}


class FakeBuild:
    def __init__(self, config=None):
        self.config = dict(config or {})

    @property
    def score(self):
        return 1.0 + sum(GAIN.get(v, 0.0) for v in self.config.values())

    def set_config(self, values):
        self.config.update(values)

    def call(self, name):
        if name == "questOptions":
            return {"quests": [{**q, "current": self.config.get(q["var"])} for q in QUESTS]}
        assert name == "getConfig"
        return {"input": dict(self.config)}


def _conditions(build):
    c = object.__new__(Conditions)
    c.build = build
    return c


def test_at_10_every_free_reward_is_taken_and_the_seven_pillars_is_gone(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    build = FakeBuild({"questInterlude 2QimahSeven Pillars": "+5 to all Attributes"})
    assert _conditions(build).choose_quests() is True
    assert build.config == {
        # the score sees neither Medallion option: the first listed is taken, not "None"
        "questAct 2Valley of the TitansMedallion": QUESTS[0]["options"][0],
        "questAct 4Halls Of The DeadNgamahu's Test": "+5 to Strength",
        "questInterlude 2QimahSeven Pillars": "None"}


def test_at_05_the_seven_pillars_is_chosen_by_score(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    build = FakeBuild()
    _conditions(build).choose_quests()
    assert build.config["questInterlude 2QimahSeven Pillars"] == "+5 to all Attributes"


def test_a_tie_keeps_the_current_option_and_a_second_pass_moves_nothing(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    second = QUESTS[0]["options"][1]
    build = FakeBuild({"questAct 2Valley of the TitansMedallion": second})
    c = _conditions(build)
    c.choose_quests()
    assert build.config["questAct 2Valley of the TitansMedallion"] == second
    assert c.choose_quests() is False


def test_none_stays_only_when_every_option_costs_score(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setitem(GAIN, "+5 to Strength", -0.1)
    monkeypatch.setitem(GAIN, "+5% to Fire Resistance", -0.2)
    build = FakeBuild()
    _conditions(build).choose_quests()
    assert build.config["questAct 4Halls Of The DeadNgamahu's Test"] == "None"


@pytest.mark.parametrize("quest,gone", [(QUESTS[2], True), (QUESTS[0], False), (QUESTS[1], False)])
def test_only_the_seven_pillars_is_gone_at_10(quest, gone):
    assert quest_gone_at_10(quest) is gone
