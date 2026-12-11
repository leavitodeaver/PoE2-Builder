"""GEM64: relevel_added with RELEVEL_ALL raises every skill gem in every player group (an imported or requested one too) to
the highest level the build can PAY for (THE USER, 4 Dec: "it should use the highest skill level that can be paid for,
whether that cost is in mana, attributes, rage, whatever"). Pure: a stand-in build, no PoB."""
from types import SimpleNamespace

from builder.search import gems as gems_module


class Objective:
    def __init__(self, build):
        self.b = build

    def deficits(self, stats):
        return [("Skill costs: not enough Mana", 1.0, True)] if stats.get("ManaShort") else []


class Build:
    """One imported group (not a search-added label): a skill gem and a support. A level above `paid_to` can't pay its
    Mana cost; each level adds 0.01 to the score; above `worse_from` the score falls instead."""

    def __init__(self, level=3, paid_to=13, worse_from=99, label="", main=False):
        self.group = {"index": 1, "label": label, "main": main, "fromItem": False,
                      "gems": [{"name": "Essence Drain", "level": level, "quality": 0, "enabled": True, "support": False},
                               {"name": "Controlled Destruction", "level": 3, "quality": 0, "enabled": True,
                                "support": True}]}
        self.paid_to, self.worse_from = paid_to, worse_from
        self.objective = Objective(self)
        self.sets = []
        self._score()

    def _score(self):
        level = self.group["gems"][0]["level"]
        self.score = level * 0.01 if level < self.worse_from else -1.0
        self.stats = {"SpiritUnreserved": 50, "ManaShort": level > self.paid_to}

    def groups(self):
        return [self.group]

    def set_group(self, index, gems):
        for g, new in zip(self.group["gems"], gems):
            g["level"] = new["level"]
        self.sets.append(gems[0]["level"])
        self._score()

    def worse(self, before, tolerance=None):
        return self.score < before - 1e-9


def make(build, usable=20, on=True, monkeypatch=None):
    g = gems_module.Gems.__new__(gems_module.Gems)
    g.build = build
    g.ctx = SimpleNamespace(gems={"Essence Drain": {}}, request=SimpleNamespace(floors=SimpleNamespace(spare_spirit=0)))
    g.resolve = None
    g.relevel_notes = []
    g.usable_level = lambda name: usable
    monkeypatch.setattr(gems_module, "RELEVEL_ALL", on)
    return g


def test_an_imported_skill_gem_is_raised_to_the_highest_level_it_can_pay_for(monkeypatch):
    build = Build(level=3, paid_to=13)
    g = make(build, monkeypatch=monkeypatch)
    assert g.relevel_added()
    assert build.group["gems"][0]["level"] == 13  # (20 can't pay its Mana cost; the bisection finds 13)
    assert build.group["gems"][1]["level"] == 3  # supports keep theirs
    note = g.relevel_notes[0]
    assert note["from"] == 3 and note["usable"] == 20 and note["kept"] == 13
    assert "level 20: unpaid: Skill costs: not enough Mana" in note["why"]


def test_a_payable_top_level_is_taken_at_once(monkeypatch):
    build = Build(level=3, paid_to=20)
    g = make(build, monkeypatch=monkeypatch)
    assert g.relevel_added()
    assert build.group["gems"][0]["level"] == 20 and build.sets == [20]


def test_a_level_that_pays_but_scores_worse_is_not_taken(monkeypatch):
    monkeypatch.setenv(gems_module.RELEVEL_NONMONO_SWITCH, "0")  # (SEARCH70: the old stop at a worse top)
    build = Build(level=3, paid_to=20, worse_from=10)
    g = make(build, monkeypatch=monkeypatch)
    assert not g.relevel_added()
    assert build.group["gems"][0]["level"] == 3
    assert "level 20: worse" in g.relevel_notes[0]["why"]


def test_switch_off_keeps_an_imported_groups_level(monkeypatch):
    build = Build(level=3, paid_to=20)
    g = make(build, on=False, monkeypatch=monkeypatch)
    assert not g.relevel_added()
    assert build.group["gems"][0]["level"] == 3 and build.sets == []


def test_a_worse_top_level_looks_below_it_for_the_highest_that_scores_no_lower(monkeypatch):
    """(SEARCH70; MECHD24's mana-cap headline) a gain that rises then falls with the level: 20 scores lower than the own
    level 3, levels 4-9 higher; the bisection goes on past the worse levels and keeps 9."""
    monkeypatch.delenv(gems_module.RELEVEL_NONMONO_SWITCH, raising=False)
    build = Build(level=3, paid_to=20, worse_from=10)
    g = make(build, monkeypatch=monkeypatch)
    assert g.relevel_added()
    assert build.group["gems"][0]["level"] == 9
    assert "level 20: worse" in g.relevel_notes[0]["why"] and g.relevel_notes[0]["kept"] == 9
