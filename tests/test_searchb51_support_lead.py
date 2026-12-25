"""SEARCHB51 (SEARCHB50's last finding on THE USER's Ice Shot request): where the main group deals next to nothing and another of the
player's groups most of the damage, the main skill's support steps work on that group. Pure: stand-ins for the build."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import inner, support_lead
from builder.search.gems import Gems


def group(index, name, supports=(), main=False, label="", from_item=False, enabled=True, more=()):
    return {"index": index, "enabled": enabled, "main": main, "label": label, "fromItem": from_item,
            "gems": [{"name": n, "support": False, "enabled": True, "level": 1, "quality": 0} for n in (name, *more)]
            + [{"name": n, "support": True, "enabled": True, "level": 1, "quality": 0} for n in supports],
            "skills": [{"name": n} for n in (name, *more)]}


def row(name, dps, source=None, count=1):
    return {"name": name, "source": source, "dps": dps, "count": count}


def a_build(groups, rows, added=None, owners=None, full=True):
    objective = SimpleNamespace(full=full, entry_scales={}, press_scales={}, on_death=set(), added_owners=owners or {},
                                added_report=lambda: added or {}, busy=None)
    return SimpleNamespace(groups=lambda: groups, stats={"SkillDPS": rows}, objective=objective, score=1.0)


def the_gems(build, **attrs):
    gems = Gems.__new__(Gems)
    gems.build, gems.ctx = build, SimpleNamespace(all_gems={}, gems={})
    gems.shortlist, gems.swept_ranking, gems.rebuilt = None, [], False
    for name, value in attrs.items():
        setattr(gems, name, value)
    return gems


@pytest.fixture(autouse=True)
def plain_rows(monkeypatch):
    """(the busy time and the pooled damage over time have their own tests)"""
    from builder.search import objective

    monkeypatch.setattr(objective, "busy_back", lambda objective, entry: 0.0)
    monkeypatch.setattr(objective, "pooled_dot_change", lambda objective, stats, entry: 0.0)
    monkeypatch.delenv("POE2_SEARCH_SUPPORT_LEAD", raising=False)


CLERIC = group(1, "Skeletal Cleric", ("Meat Shield I",), main=True)
ICE_SHOT = group(2, "Ice Shot")
MARK = group(3, "Freezing Mark")


def test_the_gem_that_deals_the_damage_gets_the_main_support_steps():
    """(the finish of POE2T37640: Skeletal Cleric the main skill at 0 DPS, Ice Shot beside it 87 to 99% of the damage, 1 to 3 supports)"""
    groups = [CLERIC, ICE_SHOT, MARK]
    gems = the_gems(a_build(groups, [row("Skeletal Cleric", 0.0), row("Ice Shot", 870.0), row("Freezing Mark", 130.0)]))
    assert gems.supports_group(groups, False)["index"] == 2
    assert [g["index"] for g in gems.side_groups()] == [1, 3]  # (the main group takes its turn among the side groups)


def test_the_main_groups_open_sockets_are_filled_after_it():
    groups = [CLERIC, ICE_SHOT, MARK]
    gems = the_gems(a_build(groups, [row("Ice Shot", 870.0)]), free_groups=lambda: [], side_fill_groups=lambda: [MARK])
    assert gems.fill_targets(side=False) == [(False, None, "main"), (True, None, "meta"), (True, 1, "main")]
    gems.side_fill_groups = lambda: [CLERIC, MARK]
    assert gems.fill_targets(side=True) == [(False, None, "main"), (True, None, "meta"), (True, 1, "main"), (True, 3, "side")]


@pytest.mark.parametrize("rows, why", [
    ([row("Skeletal Cleric", 60.0), row("Ice Shot", 940.0)], "the main skill deals its share"),
    ([row("Skeletal Cleric", 0.0), row("Ice Shot", 450.0), row("Freezing Mark", 450.0), row("A trigger", 100.0)], "no other deals most"),
    ([row("Skeletal Cleric", 0.0), row("Ice Shot", 300.0), row("Fever Ring", 700.0)], "no group deals most of it"),
    ([], "nothing deals damage yet"),
])
def test_the_main_group_keeps_its_place(rows, why):
    groups = [CLERIC, ICE_SHOT, MARK]
    gems = the_gems(a_build(groups, rows))
    assert gems.supports_group(groups, False)["index"] == 1, why
    assert [g["index"] for g in gems.side_groups()] == [2, 3]


def test_outside_full_dps_and_switched_off_it_is_the_main_group(monkeypatch):
    groups = [CLERIC, ICE_SHOT]
    rows = [row("Ice Shot", 1000.0)]
    assert the_gems(a_build(groups, rows, full=False)).supports_group(groups, False)["index"] == 1
    gems = the_gems(a_build(groups, rows))
    gems.hold_main = True  # (a one-part run on the main group: focus.focus_steps)
    assert gems.supports_group(groups, False)["index"] == 1
    monkeypatch.setenv("POE2_SEARCH_SUPPORT_LEAD", "0")
    assert the_gems(a_build(groups, rows)).supports_group(groups, False)["index"] == 1


def test_a_group_whose_supports_arent_the_players_never_leads():
    """An item's own skill, a group that is switched off, and one a meta step fills."""
    from builder.search import models

    granted = group(4, sorted(models.GRANTED_FILLED)[0], more=("Comet",), from_item=True)
    for other in (group(2, "Ice Shot", enabled=False), granted):
        groups = [CLERIC, other]
        assert the_gems(a_build(groups, [row(other["gems"][-1]["name"], 1000.0)])).supports_group(groups, False)["index"] == 1


def test_damage_our_models_add_counts_for_the_skill_that_owns_it():
    groups = [CLERIC, group(2, "Queens Procession"), group(3, "Ice Shot")]
    named = a_build(groups, [row("Ice Shot", 100.0)], added={"Queens Procession Swarm": 900.0})
    assert support_lead.dealt(named, groups) == {3: 100.0, 2: 900.0}
    owned = a_build(groups, [row("Ice Shot", 100.0)], added={"Ground": 900.0}, owners={"Ground": {"Ice Shot": 2.0, "Queens Procession": 1.0}})
    assert support_lead.dealt(owned, groups) == {3: pytest.approx(700.0), 2: pytest.approx(300.0)}
    assert the_gems(owned).supports_group(groups, False)["index"] == 3


def test_when_the_lead_changes_the_ranking_starts_again():
    """The shortlist and the rebuild were the other group's."""
    groups, rows = [CLERIC, ICE_SHOT], [row("Skeletal Cleric", 900.0), row("Ice Shot", 100.0)]
    build = a_build(groups, rows)
    gems = the_gems(build)
    assert gems.supports_group(groups, False)["index"] == 1
    gems.shortlist, gems.swept_ranking, gems.rebuilt = ["Meat Shield II"], [(1.0, "Meat Shield II")], True
    assert gems.supports_group(groups, False)["index"] == 1 and gems.rebuilt  # (the same group: kept)
    rows[0]["dps"] = 0.0
    assert gems.supports_group(groups, False)["index"] == 2
    assert (gems.shortlist, gems.swept_ranking, gems.rebuilt) == (None, [], False)


def test_a_support_the_request_asks_for_stays_on_the_main_group():
    """(the main group treated as a side one: its required supports are still counted as required)"""
    groups = [group(1, "Skeletal Cleric", ("Meat Shield I", "Feeding Frenzy I"), main=True), ICE_SHOT]
    build = a_build(groups, [row("Ice Shot", 1000.0)])
    taken = []
    gems = the_gems(build, required_supports={"Feeding Frenzy I"}, take_dead=None)
    gems.socket_use = lambda group, meta: ([g["name"] for g in group["gems"]], 1, 3)
    build.snapshot, build.restore = dict, lambda snap: None
    gems.commit = lambda index, names, group=None, resolve=True: taken.append(names)
    build.score_of = None

    class Seen(Exception):
        pass

    def commit(index, names, group=None, resolve=True):
        taken.append(names)
        raise Seen

    gems.commit = commit
    with pytest.raises(Seen):
        gems._fill_dead(1, True, "main", {}, float("inf"))
    assert taken == [["Skeletal Cleric", "Feeding Frenzy I"]]  # (Meat Shield I is the one it takes out)


def test_the_report_and_the_rule_read_the_same_damage():
    """(inner.dps_sources shows what support_lead counts)"""
    build = a_build([CLERIC, ICE_SHOT], [row("Ice Shot", 400.0, count=2), row("Freezing Mark", 200.0)])
    build.objective.entry_scales = {"Freezing Mark": 0.5}
    shown = {r["name"]: r["dps"] for r in inner.dps_sources(build.objective, build.stats, {})}
    assert shown == {"Ice Shot": 800.0, "Freezing Mark": 100.0}
    assert [(name, dps) for _, name, _, dps in support_lead.full_rows(build.objective, build.stats)] == [
        ("Ice Shot", 800.0), ("Freezing Mark", 100.0)]
