"""FIX2, U350: the pace the search chose for a minion's Command was kept under the names of the build's skills, so a change
that brought a skill or took one away forgot it: every Command at its cooldown again, all of it off your own time."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models

BRUTE = models.SKELETAL_BRUTE


def minions(limit=2, *more):
    """The build's skills: a Fireball, `limit` Brutes (their Roar is a Command), and the names in `more`."""
    return [models.Skill("Fireball", group=1), models.Skill(f"{BRUTE} Minion", group=2, summon={"limit": limit, "persistent": True}),
            *(models.Skill(n, group=3 + i) for i, n in enumerate(more))]


@pytest.fixture
def held():
    a = assumptions.Assumptions(SimpleNamespace(objective=None))
    a.main_skill = lambda: "Fireball"
    a.commands["read"] = frozenset({BRUTE})
    return a


def choose(a, share):
    """What Search.command_round leaves behind once it has chosen."""
    state = a.commands
    state["rates"][BRUTE] = None if share >= 1 else state["most"][BRUTE] * share
    state["trials"] = {BRUTE: {0.0: 1.0}}
    state["chosen_key"] = state["key"]
    state["memo"][state["key"]] = (dict(state["rates"]), dict(state["trials"]))


def pace(found):
    return next(s for s in found if BRUTE in s.name).summon.get("pressRate")


@pytest.mark.parametrize("share", [0.0, 0.5])
def test_a_skill_that_comes_or_goes_leaves_the_chosen_pace(held, share):
    held.command_press(minions())
    choose(held, share)
    most = held.commands["most"][BRUTE]
    assert pace(held.command_press(minions(2, "Frost Bomb"))) == pytest.approx(share * most)
    assert held.commands["chosen_key"] is None  # (the search still chooses anew for that build)
    assert pace(held.command_press(minions(2, "Frost Bomb", "Contagion"))) == pytest.approx(share * most)
    assert pace(held.command_press(minions())) == pytest.approx(share * most) and held.commands["chosen_key"] is not None


def test_pressed_whenever_ready_stays_so(held):
    held.command_press(minions())
    choose(held, 1.0)
    assert pace(held.command_press(minions(2, "Frost Bomb"))) is None


def test_more_minions_keep_the_share_not_the_number(held):
    held.command_press(minions(2))
    choose(held, 0.5)
    before = held.commands["most"][BRUTE]
    got = pace(held.command_press(minions(4)))
    assert held.commands["most"][BRUTE] > before and got == pytest.approx(held.commands["most"][BRUTE] / 2)


def test_minions_taken_out_and_put_back(held):
    held.command_press(minions())
    choose(held, 0.0)
    held.command_press([models.Skill("Fireball", group=1)])
    assert pace(held.command_press(minions(2, "Frost Bomb"))) == 0.0


def test_a_build_never_chosen_for_presses_at_its_cooldown(held):
    assert pace(held.command_press(minions())) is None and pace(held.command_press(minions(2, "Frost Bomb"))) is None


def test_the_play_guide_says_so(held):
    found = minions()
    held.command_press(found)
    choose(held, 0.0)
    changed = held.command_press(minions(2, "Frost Bomb"))
    mods, notes = held.command_choice_rows(changed)
    assert [m["value"] for m in mods] == [0.0]
    assert [n["value"] for n in notes] == ["not pressed"] and "before the last change" in notes[0]["label"]
