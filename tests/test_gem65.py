"""GEM65: the relevel step (RELEVEL_ALL) and a curse's level THRESHOLD (MECHB101 via the manager, 4 Dec 17:18): under the
level whose cap (skill_curses_cannot_apply_to_targets_above_level) reaches the boss's level a curse lands nothing on the
boss, so a payable raise that still can't reach is not kept, and the curse says in a plain row what level it needs and what
stops it; and every gem the step leaves lower says which cost stopped it (the manager's 13:19 ruling 2). Pure: a stand-in
build, no PoB."""
from types import SimpleNamespace

from builder.search import gems as gems_module

BOSS = 82


def cap_at(level):
    """The game's cap on the six capped curses (MECH100): 20 at 1 ... 78 at 17, none (0) from 18."""
    return 0.0 if level >= 18 else {15: 74.0, 16: 76.0, 17: 78.0}.get(level, 52.0)


class Objective:
    def deficits(self, stats):
        return [("Skill costs: not enough Mana", 1.0, True)] if stats.get("ManaShort") else []


class Build:
    """One imported group holding a skill gem `name` (a capped curse unless curse=False). A level above `paid_to` can't pay
    its Mana cost; a curse adds 1.0 to the score only from the level that reaches the boss, a level adds 0.001 anyway (a
    sliver: PoB's what-if of the curse on other things), so a capped raise is 'paid' and not worse."""

    def __init__(self, name="Despair", level=10, paid_to=20, curse=True):
        self.name, self.curse, self.paid_to = name, curse, paid_to
        self.group = {"index": 1, "label": "", "main": False, "fromItem": False,
                      "gems": [{"name": name, "level": level, "quality": 0, "enabled": True, "support": False}]}
        self.objective = Objective()
        self._score()

    def _score(self):
        level = self.group["gems"][0]["level"]
        reaches = not self.curse or cap_at(level) == 0 or BOSS <= cap_at(level)
        self.score = level * 0.001 + (1.0 if self.curse and reaches else 0.0)
        self.stats = {"SpiritUnreserved": 50, "ManaShort": level > self.paid_to, "Str": 50, "Dex": 50, "Int": 100}
        if self.curse:
            self.curse_level_caps = {self.name: cap_at(level)}
            self.curse_boss_level = BOSS if any(self.curse_level_caps.values()) else 0

    def groups(self):
        return [self.group]

    def set_group(self, index, gems):
        self.group["gems"][0]["level"] = gems[0]["level"]
        self._score()

    def worse(self, before, tolerance=None):
        return self.score < before - 1e-9


def make(build, usable=20, monkeypatch=None):
    g = gems_module.Gems.__new__(gems_module.Gems)
    g.build = build
    g.ctx = SimpleNamespace(gems={build.name: {}}, level=90,
                            request=SimpleNamespace(floors=SimpleNamespace(spare_spirit=0)))
    g.resolve = None
    g.relevel_notes = []
    g._requirements = {build.name: [{"level": lv, "levelRequirement": 60 + lv, "str": 0, "dex": 0, "int": 60 + 3 * lv}
                                    for lv in range(1, 21)]}
    g.usable_level = lambda name: usable
    monkeypatch.setattr(gems_module, "RELEVEL_ALL", True)
    return g


def test_a_curse_raised_to_its_reach_level_when_payable(monkeypatch):
    build = Build(level=14, paid_to=20)
    g = make(build, monkeypatch=monkeypatch)
    assert g.relevel_added()
    assert build.group["gems"][0]["level"] == 20
    assert g.level_rows() == []


def test_a_payable_raise_that_still_cant_reach_the_boss_is_not_kept_and_says_what_stops_it(monkeypatch):
    build = Build(level=14, paid_to=16)  # 17+ can't pay its Mana cost: the highest payable, 16, still can't curse level 82
    g = make(build, monkeypatch=monkeypatch)
    assert not g.relevel_added()
    assert build.group["gems"][0]["level"] == 14  # back to its own level: the raise would cost for nothing
    note = g.relevel_notes[0]
    assert note["kept"] == 14 and "level 16 still can't curse the boss (level 82): not kept" in note["why"]
    row = note["row"]
    assert row.startswith("Despair can't curse the boss (level 82): at gem level 14 it can't curse enemies above level 52")
    assert "It needs gem level 18" in row  # (20 was tried and reached; 18 is the data's level that lifts the cap)
    assert "can't be paid (Skill costs: not enough Mana)" in row
    assert g.level_rows() == [row]


def test_a_curse_whose_attributes_stop_short_of_the_reach_level_names_the_shortfall(monkeypatch):
    build = Build(level=10, paid_to=20)
    g = make(build, usable=15, monkeypatch=monkeypatch)  # Int allows 15 only
    assert not g.relevel_added()
    assert build.group["gems"][0]["level"] == 10
    row = g.relevel_notes[0]["row"]
    assert "It needs gem level 18 (the gem data lifts the cap at 18): Int short by 14 (100 of 114)" in row


def test_a_curse_already_at_its_usable_level_still_gets_its_row(monkeypatch):
    build = Build(level=15, paid_to=20)
    g = make(build, usable=15, monkeypatch=monkeypatch)
    assert not g.relevel_added()
    assert "can't curse the boss" in g.level_rows()[0]


def test_a_gem_left_lower_says_which_cost_stopped_it_and_the_row_follows_the_delivered_build(monkeypatch):
    build = Build(name="Essence Drain", level=3, paid_to=13, curse=False)
    g = make(build, monkeypatch=monkeypatch)
    assert g.relevel_added()
    assert build.group["gems"][0]["level"] == 13
    assert g.level_rows() == ["Essence Drain at gem level 13, not 20: level 14+ can't be paid "
                              "(Skill costs: not enough Mana)"]
    build.group["gems"][0]["level"] = 20  # a later step changed it: the row no longer describes the build
    assert g.level_rows() == []
