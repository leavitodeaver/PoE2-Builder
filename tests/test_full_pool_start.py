"""(U288) A main skill that pays its costs with what its own hits bring rests in two states: paying, or held at nothing (no hits,
so nothing to pay with). A fight starts on a full pool, so the search reads such a build from its full pace. No PoB."""
from types import SimpleNamespace

import pytest

from builder.search import inner
from builder.search.assumptions import MANA_CAP_TAG
from builder.search.inner import Search


class Loop:
    """Cross Slash and The Hollow Mask in small: its hits put `box` on (Bleeding, Critical Hits), and with it on the income pays `alive`
    of the costs, else nothing. `needs`: rounds at full pace before the income is there."""
    settle, held_dead, from_full_pool, pool_key = Search.settle, Search.held_dead, Search.from_full_pool, Search.pool_key

    def __init__(self, alive=0.9, box=False, cut=0.0, reads_hits=True):
        self.alive, self.box, self.reads_hits, self.rounds, self.texts = alive, box, reads_hits, 0, ["The Hollow Mask"]
        self.assumptions = SimpleNamespace(mods=self._mods(cut), apply=self._apply)
        self.conditions = SimpleNamespace(resolve=self._resolve, distance=None)
        self.build = SimpleNamespace(main_cost_cut_of=("Cross Slash", 1), main_cost_cut=cut, call=self._call, _committed=lambda got: 0.0, score=0.0,
                                     stats={}, groups=lambda: [{"main": True, "gems": [{"name": "Cross Slash", "level": 20}]}],
                                     objective=SimpleNamespace(fields=[], dps=lambda stats: 100.0 * self.build.main_cost_cut, score=lambda stats: 0.0))

    def _mods(self, cut):
        line = {"skill": "Cross Slash", "tag": MANA_CAP_TAG, "value": -100.0 * (1 - cut)}
        return [{"skill": "Cross Slash", "tag": "other", "value": 5.0}, *([line] if cut < 1 else [])]

    def _call(self, what, **kw):
        return {"lines": [{"text": t} for t in self.texts]} if what == "sourceLines" else {"stats": {}}

    def _resolve(self):
        self.rounds += 1
        old, self.box = self.box, self.reads_hits and self.build.main_cost_cut > 0
        return old != self.box

    def _apply(self):
        cut = self.alive if self.box else 0.0
        self.assumptions.mods, self.build.main_cost_cut = self._mods(cut), cut
        return True

    press_sync = staticmethod(lambda: False)
    follow_uptimes = staticmethod(lambda: None)


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    monkeypatch.setattr(inner, "press_choices", lambda build: {})
    monkeypatch.setattr(inner, "note_settle", lambda *a: None)


def test_a_build_put_on_afresh_reads_the_state_it_reaches_from_a_full_pool(monkeypatch):
    dead, alive = Loop(), Loop(box=True, cut=0.9)
    dead.settle()
    alive.settle()
    assert dead.build.main_cost_cut == alive.build.main_cost_cut == 0.9
    monkeypatch.setattr(inner, "FULL_POOL_START", False)
    before = Loop()
    before.settle()
    assert before.build.main_cost_cut == 0.0  # (the state it was saved in: nothing, for good)


def test_a_build_that_cannot_pay_stays_at_nothing_and_is_asked_once():
    search = Loop(alive=0.0)
    search.settle()
    assert search.held_dead() and search.box is False  # (and its conditions are those of a skill that never hits)
    rounds = search.rounds
    search.settle()
    assert search.rounds == rounds + 1  # (the same build: no second look)
    search.texts = ["The Hollow Mask", "+50 to maximum Life"]
    search.settle()
    assert search.rounds > rounds + 2  # (other lines: asked again)


def test_a_skill_whose_hits_bring_nothing_costs_one_look():
    search = Loop(alive=0.0, reads_hits=False)
    search.settle()
    assert search.held_dead() and search.rounds == 2


def test_a_long_search_gives_it_a_tenth_of_its_time(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(inner, "clock", SimpleNamespace(now=lambda: now[0]))
    search = Loop()
    search.build.started, search.full_pool_seconds = 0.0, 20.0
    search.full_pool_tried = {str(i): False for i in range(inner.FULL_POOL_FREE)}
    search.settle()
    assert search.held_dead()
    now[0] = 1000.0
    search.settle()
    assert not search.held_dead()


def test_another_skills_cap_and_a_part_paid_main_are_left_alone():
    search = Loop(box=True, cut=0.4, alive=0.4)
    assert not search.held_dead()
    search.assumptions.mods = [{"skill": "Spark", "tag": MANA_CAP_TAG, "value": -100.0}]
    assert not search.held_dead()
    search.build.main_cost_cut_of = (None, None)
    search.assumptions.mods = search._mods(0.0)
    assert not search.held_dead()
