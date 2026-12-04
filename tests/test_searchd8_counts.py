"""SEARCHD8 (item 1): which pasted counts are Temporary minions for Archon of Undeath's limit, and the second cap pass
with the settled Archon value. No PoB engine."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import inner


def test_a_persistent_buff_whose_minions_dont_revive_is_temporary():
    """Raging Spirits' gem is Persistent, but its spirits don't revive (PoB has no RevivingMinion flag on it): Temporary.
    Skeletal Warriors revive: not. A minion skill PoB lists no summon for keeps the older reading by its types."""
    reviving = {(1, "Raging Spirits"): False, (2, "Skeletal Warrior"): True}
    assert inner.temporary_minions({"minion": True, "group": 1, "name": "Raging Spirits"},
                                   {"CreatesMinion", "Persistent"}, reviving)
    assert not inner.temporary_minions({"minion": True, "group": 2, "name": "Skeletal Warrior"},
                                       {"CreatesMinion", "Persistent"}, reviving)
    assert inner.temporary_minions({"minion": True, "group": 3, "name": "Raise Zombie"}, {"CreatesMinion"}, reviving)
    assert not inner.temporary_minions({"minion": False, "group": 1, "name": "Raging Spirits"}, set(), reviving)


class CountBuild:
    def __init__(self, counts, spirit=100.0):
        self.counts, self.spirit = counts, spirit

    def groups(self):
        return [{"index": 1, "enabled": True}]

    def call(self, what, **kw):
        if what == "gemCounts":
            return {"rows": [{"group": g, "gem": s, "count": c} for (g, s), c in self.counts.items()]}
        if what == "setGemCount":
            self.counts[(kw["group"], kw["gem"])] = kw["count"]
            return {}
        return {"SpiritUnreserved": self.spirit}


def search_with(build, early, settled):
    spirits = {"id": "base_number_of_raging_spirits_allowed", "value": 10}
    row = {"name": "Raging Spirits", "count": 24, "own": [spirits], "minion": True, "temporary": True, "group": 1,
           "gem": 1}
    search = SimpleNamespace(build=build, assumptions=SimpleNamespace(undeath_limit=settled), resolve=lambda: None,
                             kept_counts={(1, 1): (row, 0, "")}, counts_at=(False, early))
    return search


def test_the_temporary_cap_is_read_again_at_the_settled_archon_value():
    """c9b6284982 (POE2T6186): the count step read Archon of Undeath up 86% (before the attribute step switched off the
    Skeletons its Offerings need), 60% once settled. Limit 10 x1.55: 15 at 86% -> 13 at 60%."""
    build = CountBuild({(1, 1): 15})
    search = search_with(build, (0.86, 1.55), (0.60, 1.55))
    notes = inner.Search.refit_temporary_counts(search)
    assert build.counts[(1, 1)] == 13 and len(notes) == 1 and "-> 13" in notes[0]


def test_a_higher_settled_value_raises_the_count_only_while_the_spirit_fits():
    build = CountBuild({(1, 1): 13}, spirit=-5)
    search = search_with(build, (0.60, 1.55), (0.86, 1.55))
    assert inner.Search.refit_temporary_counts(search) == [] and build.counts[(1, 1)] == 13
    build = CountBuild({(1, 1): 13}, spirit=40)
    search = search_with(build, (0.60, 1.55), (0.86, 1.55))
    assert inner.Search.refit_temporary_counts(search) and build.counts[(1, 1)] == 15


def test_nothing_moves_when_the_value_didnt():
    build = CountBuild({(1, 1): 15})
    search = search_with(build, (0.86, 1.55), (0.86, 1.55))
    assert inner.Search.refit_temporary_counts(search) == [] and build.counts[(1, 1)] == 15


def test_raging_spirits_temporary_reading_carries_its_research_row():
    """(SEARCHD10; RESEARCH84 R84-3) Raging Spirits stays counted as Temporary (MEDIUM-HIGH) and its note gives the row
    at its own limit, 10, beside the Archon of Undeath mix."""
    spirits = {"id": "base_number_of_raging_spirits_allowed", "value": 10}
    row = {"name": "Raging Spirits", "count": 24, "own": [spirits], "minion": True}
    cap, why = inner.gem_count_cap(row, False, (0.6, 2.0), True)
    assert cap == 16 and "R84-3" in why and "MEDIUM-HIGH" in why and "not Temporary, 10" in why
    other = {**row, "name": "Raise Zombie"}
    assert "R84-3" not in inner.gem_count_cap(other, False, (0.6, 2.0), True)[1]
