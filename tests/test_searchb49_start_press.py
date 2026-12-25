"""SEARCHB49 (POE2T37322): a pressed skill whose rate nothing sets starts pressed, not at 0 until some later round has the time to
choose its rate. Fake engine, no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import gems, inner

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


def granted_search(required=(), cap=None):
    """The Archon granted by the ascendancy, as in THE USER's own code: no button until something presses it (Gems.buttons)"""
    search = search_for(required)
    build = search.build
    next(g for g in build.groups_list if g["index"] == 4)["fromItem"] = True
    search.ctx.request.max_buttons = cap
    search.gems.buttons = lambda: [n["name"] for g in build.groups_list for n in g["gems"]
                                   if g["enabled"] and (not g.get("fromItem") or n["name"] in gems.pressed_item_skills(build))]
    return search


def test_a_skill_the_ascendancy_grants_starts_pressed_too():
    """(POE2T37395: the Archon was left out, 57,880 DPS)"""
    search = granted_search()
    assert GLORY not in search.press_candidates()
    assert search.start_presses(meters=True) == [GLORY] and chosen(search) == {GLORY: 0.25}
    assert GLORY in search.gems.buttons() and not search.build.used_item_skills  # (its own press makes it a button now)
    search.press_sync()
    assert chosen(search) == {GLORY: 0.25}
    assert granted_search([GLORY]).start_presses() == [GLORY] and granted_search().start_presses() == []


def test_a_granted_skill_starts_pressed_only_where_the_button_cap_has_room():
    assert granted_search([GLORY], cap=4).start_presses() == [GLORY]  # (the main skill, the Mark, the Bolt)
    assert granted_search([GLORY], cap=3).start_presses() == []


def test_a_banned_skill_never_starts_pressed():
    """(AUDIT111 A67-575) a ban takes a granted skill's press, not the item or the passive that grants it"""
    for search in (granted_search([GLORY]), search_for([GLORY])):
        search.ctx.compiled = SimpleNamespace(filters=SimpleNamespace(forbidden_gems={GLORY}))
        assert search.start_presses(meters=True) == [] and chosen(search) == {}


@pytest.mark.parametrize("gain, kept", [(1.0, [GLORY]), (-1.0, []), (0.0, [])])
def test_a_delivered_code_starts_as_delivered_and_then_tries_what_it_left_unpressed(monkeypatch, gain, kept):
    """(AUDIT111 A67-576)"""
    search = search_for()
    search.seed_notes = []
    build = search.build
    before = build.score = 5.0
    monkeypatch.setattr(search, "_rescore", lambda: setattr(build, "score", before + gain), raising=False)
    monkeypatch.setattr(build, "snapshot", lambda: {"score": build.score, "press": chosen(search)}, raising=False)

    def restore(snap):
        build.score, build.objective.press_choices = snap["score"], dict(snap["press"])

    monkeypatch.setattr(build, "restore", restore, raising=False)
    assert search.press_unpressed() == [] and chosen(search) == {}, "a code from elsewhere: setup_seed pressed it already"
    search.play_loaded = True
    assert search.press_unpressed() == kept and chosen(search) == ({GLORY: 0.25} if kept else {})
    assert build.score == (before + gain if kept else before) and len(search.seed_notes) == len(kept)


def test_a_delivered_start_is_read_before_anything_is_pressed():
    import inspect

    text = inspect.getsource(inner.Search.setup_seed)
    assert "self.play_loaded = True" in text and text.index("self.play_loaded = True") < text.index("elif pressed := self.start_presses(")
    task = inspect.getsource(inner.optimize_task)
    assert task.index("start = search.build.snapshot()") < task.index("press_unpressed") < task.index("search.run(")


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
