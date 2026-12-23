"""SEARCHB49 (POE2T37322): a pressed skill whose rate nothing sets starts pressed, not at 0 until some later round has the time to
choose its rate. Fake engine, no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import inner

from tests.test_press_round import BOLT, MAIN, MARK, FakeBuild, fake_search

GLORY = "Archon of Chayula"


def search_for(required=(), extra=None, times=None):
    """The press round's stand-in with a Glory skill beside the Mark; `times`: seconds a press takes, by name."""
    build = FakeBuild()
    names = {2: MARK, 3: BOLT, 4: GLORY, **(extra or {})}
    build.groups_list += [{"index": i, "main": False, "enabled": True, "fullDPS": False, "gems": [{"name": n, "support": False}]}
                          for i, n in names.items() if i > 3]
    speed = lambda n: 1.0 / (times or {}).get(n, 0.1)  # noqa: E731
    rows = {i: {"index": i, "name": n, "speed": speed(n), **({"cooldown": 2.0} if n == BOLT else {})} for i, n in names.items()}
    base = build.call
    build.call = lambda name, **kw: ({"rates": [rows[i] for i in kw["indices"] if i in rows]} if name == "useRates" else base(name, **kw))
    search = fake_search(build)
    search.ctx = SimpleNamespace(request=SimpleNamespace(require=SimpleNamespace(skills=[MAIN, *required])))
    return search


def chosen(search):
    return dict(search.build.objective.press_choices)


def test_a_code_starts_with_its_glory_skill_pressed():
    search = search_for()
    assert search.start_presses(meters=True) == [GLORY] and chosen(search) == {GLORY: 0.25}
    search.press_sync()  # (the first settle's own check keeps it: the skill has its row)
    assert chosen(search) == {GLORY: 0.25}


def test_a_setup_starts_with_what_the_request_requires_pressed():
    search = search_for([MARK, BOLT])
    assert search.start_presses() == [MARK], "a cooldown sets the Bolt's use, and nothing asks for the Archon"
    assert chosen(search) == {MARK: 0.25}
    assert search_for([GLORY]).start_presses() == [GLORY]
    assert search_for().start_presses() == []


def test_a_rate_already_chosen_is_left_alone():
    search = search_for([MARK])
    search.build.objective.press_choices = {MARK: 1.0, GLORY: 2.0}
    assert search.start_presses(meters=True) == [] and chosen(search) == {MARK: 1.0, GLORY: 2.0}


def test_many_required_skills_never_start_with_no_time_for_the_main_one():
    slow = {5: "Boneshatter", 6: "Sunder", 7: "Earthquake"}
    search = search_for(slow.values(), slow, {"Boneshatter": 0.8, "Sunder": 1.0, "Earthquake": 1.2})
    assert search.start_presses() == ["Boneshatter", "Sunder"]  # (0.25 a second each: 20% + 25% of the fight, 30% more doesn't fit)
    held = search_for([GLORY, *slow.values()], slow, {"Boneshatter": 0.8, "Sunder": 1.0, "Earthquake": 1.2, GLORY: 1.3})
    assert held.start_presses() == [GLORY, "Boneshatter", "Sunder"], "its Glory holds its uses, so it takes nobody's share"


def test_the_switch(monkeypatch):
    monkeypatch.setattr(inner, "START_PRESS", False)
    search = search_for([MARK])
    assert search.start_presses(meters=True) == [] and chosen(search) == {}


@pytest.mark.parametrize("where", ["setup", "setup_seed"])
def test_both_setups_press_before_their_first_settle(where):
    import inspect

    text = inspect.getsource(getattr(inner.Search, where))
    assert text.index("self.start_presses(") < text.index("self.resolve()")
