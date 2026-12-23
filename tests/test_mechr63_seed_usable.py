"""MECHR63 row 2 (the manager 22 Dec 07:41): a seeded start never goes from usable to unusable. THE USER's build was usable
as pasted; the setup's Sceptre left it 10 Dexterity short, and the search measured everything on gems it can't use."""
from __future__ import annotations

import pytest
from test_parse19_seed_weighed import FakeSearch, fake, task  # noqa: F401  (optimize_task on a stand-in search)
from test_searchb46_usable_gems import Build, gem, levels, search

from builder.search import inner, usable_gems


def seeded(have, turned=None, usable=True):
    made = search(Build([{"gems": [gem("Spark")]}], have=have), turned=turned)
    made.seed_usable, made.seed_notes = usable, []
    return made


def test_a_start_the_setup_made_short_moves_attribute_passives_first():
    made = seeded((50, 50, 150), turned={"Int": 160})
    assert usable_gems.fit_seed(made)
    assert levels(made.build) == [("Spark", 20, True)] and not usable_gems.lacking(made.build)
    assert made.seed_notes and "short of Intelligence (150 of 160)" in made.seed_notes[0] and "still short" not in made.seed_notes[0]


def test_and_lowers_a_gem_only_where_the_tree_cant_pay():
    made = seeded((50, 50, 150))
    assert usable_gems.fit_seed(made)
    assert levels(made.build) == [("Spark", 18, True)] and not usable_gems.lacking(made.build)


@pytest.mark.parametrize("have, usable", [((50, 50, 200), True), ((50, 50, 150), False)])
def test_a_met_start_and_one_short_as_pasted_are_left_alone(have, usable):
    made = seeded(have, usable=usable)
    assert not usable_gems.fit_seed(made)
    assert levels(made.build) == [("Spark", 20, True)] and not made.seed_notes and "resolve" not in made.build.calls


def test_the_switch_turns_it_off(monkeypatch):
    monkeypatch.setenv(usable_gems.SWITCH, "0")
    assert not usable_gems.fit_seed(seeded((50, 50, 150)))


@pytest.mark.parametrize("changed", [True, False])
def test_the_start_is_fitted_before_it_is_weighed_and_settled_again_only_if_changed(fake, changed):  # noqa: F811
    order = []
    fake.setattr(inner, "SEED_WEIGHED", True)
    fake.setattr(inner, "relevel_all", lambda *a, **k: order.append("levels"))
    fake.setattr(inner.usable_gems, "fit_seed", lambda made: order.append("fit") or changed)
    fake.setattr(FakeSearch, "settle_still", lambda self: order.append("settle"))
    weigh = FakeSearch.weigh_uptimes
    fake.setattr(FakeSearch, "weigh_uptimes", lambda self: order.append("weigh") or weigh(self))
    task()
    assert order[:order.index("weigh")] == ["settle", "levels", "fit"] + ["settle"] * changed
