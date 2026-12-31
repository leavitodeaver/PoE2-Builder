"""An ascendancy whose passives grant skills or open others (tree.WARBANDS, on by default): Master at Arms' warbands, and a granted skill
that every try of the round holds. A build was delivered with 0 of 8 ascendancy points spent (POE2T39948, 30 Dec 2026). Stand-ins only."""

import math
from types import SimpleNamespace

import pytest

from builder.search import tree
from tests.test_ggg3_ascendancy_spend import _Build, _tree


def graph():
    from builder.preview.master_at_arms import REAL_FANS, REAL_LESSONS

    start, small, lessons, blank = 1, 42459, 635, 65349
    core = {start: [small], small: [start, lessons], lessons: [small, blank, *REAL_FANS], blank: [lessons], **{i: [lessons] for i in REAL_FANS}}
    adjacency = {**core, lessons: [*core[lessons], *REAL_LESSONS], **{i: [lessons] for i in REAL_LESSONS}}
    nodes = {i: {"name": str(i), "type": "Notable", "stats": []} for i in adjacency}
    nodes[blank]["stats"] = ["Select a Warband to reveal new Passive Skills"]
    return start, core, {lessons: list(REAL_LESSONS)}, adjacency, nodes


def allocations(points=6):
    start, core, options, adjacency, nodes = graph()
    plain = SimpleNamespace(ascendancy_points=lambda: points, free_nodes=lambda core: (frozenset(), {}), ctx=SimpleNamespace(nodes=nodes),
                            bfs_order=lambda start, ids, adjacency: sorted(set(ids) - {start}))
    return tree.Tree.allocations(plain, start, core, options, set(), adjacency)


def test_each_warband_comes_with_its_own_four_passives():
    from builder.preview.master_at_arms import LESSONS, REAL_FANS, REAL_LESSONS

    found = allocations()
    assert len(found) == 3
    for ids in found:
        lesson = next(REAL_LESSONS[i] for i in ids if i in REAL_LESSONS)
        assert sorted(REAL_FANS[i] for i in ids if i in REAL_FANS) == sorted(LESSONS[lesson]) and 65349 not in ids


def test_a_warbands_option_goes_in_before_the_passives_it_opens(monkeypatch):
    from builder.preview.master_at_arms import LESSONS, REAL_FANS, REAL_LESSONS

    option = next(i for i, name in REAL_LESSONS.items() if name == "Conduit of the Stormy Seas")
    fans = [i for i, name in REAL_FANS.items() if name in LESSONS["Conduit of the Stormy Seas"]]
    adjacency = {1: [635], 635: sorted([1, option, *fans]), option: [635], **{i: [635] for i in fans}}
    members = {635, option, *fans}
    assert tree.Tree.bfs_order(1, members, adjacency)[:2] == [635, option]
    monkeypatch.setenv(tree.WARBANDS, "0")
    assert tree.Tree.bfs_order(1, members, adjacency) == [635, *sorted([option, *fans])]


@pytest.mark.parametrize("switch, spent", [("1", {17}), ("0", set())])
def test_after_a_loss_an_allocation_without_the_granted_skill_is_tried(monkeypatch, switch, spent):
    """Passive 5 grants a skill that takes the main skill's time; the seven best what-ifs all hold it."""
    monkeypatch.setenv(tree.WARBANDS, switch)
    notables = list(range(10, 18))
    build = _Build(set(), {**{i: 1.0 for i in notables}, 5: -10.0}, {**{i: 1.5 for i in notables}, 17: 1.2})
    ascendancy = {1: [5, *notables], 5: [1], **{i: [1] for i in notables}}
    found = _tree(build, ascendancy, {i: "Notable" for i in notables}, [*([5, i] for i in notables[:-1]), [17]],
                  {5: ["Grants Skill: Level 20 Thrown Blade"]})
    assert found.ascendancy_round(None) == bool(spent) and build.alloc == spent


def test_off_the_allocations_are_as_before(monkeypatch):
    monkeypatch.setenv(tree.WARBANDS, "0")
    assert len(allocations()) == 3 * math.comb(13, 4)
