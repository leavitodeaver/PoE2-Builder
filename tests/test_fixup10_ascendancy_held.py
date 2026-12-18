"""(FIXUP10; ITEMS25's allocatedNodes class) bridge.allocatedNodes leaves ASCENDANCY passives out (the tree search's
removable list), so three readers that mean "every passive the build holds" were blind to them:
- inner.Search.setup_seed's ban check: a pasted / seed build holding a BANNED ascendancy passive kept it;
- focus.fingerprint and inner.granted_state: an ascendancy change read as "no structure change".
They now read state.held_passive_ids (allocatedNodes + the facts' ascendancy passives). Pure: a stub build."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

from builder.search import focus, inner
from builder.search.state import ascendancy_passive_ids, held_passive_ids

TREE_NODE, ASC_NOTABLE, ASC_START, CLASS_START = 100, 200, 300, 400


class StubBuild:
    def __init__(self, ascendancy: set[int]):
        self.ascendancy = set(ascendancy)
        self.equipped = {}

    def groups(self):
        return []

    def call(self, name, **_):
        if name == "allocatedNodes":  # (as the bridge: no class start, no ascendancy node)
            return {"nodes": [{"id": TREE_NODE, "name": "Tree", "depends": []}]}
        assert name == "facts"
        passives = [{"id": CLASS_START, "type": "ClassStart"}, {"id": TREE_NODE, "type": "Notable"},
                    {"id": ASC_START, "type": "AscendClassStart", "ascendancy": "Infernalist"}]
        passives += [{"id": i, "type": "Notable", "ascendancy": "Infernalist"} for i in sorted(self.ascendancy)]
        return {"passives": passives, "items": []}


def test_held_ids_add_the_ascendancy_passives_but_no_start_node():
    build = StubBuild({ASC_NOTABLE})
    assert ascendancy_passive_ids(build) == {ASC_NOTABLE}
    assert held_passive_ids(build) == {TREE_NODE, ASC_NOTABLE}


def test_a_banned_ascendancy_passive_is_seen_by_the_seed_ban_check():
    """The seed check is `held_passive_ids(build) & self.tree.forbidden` -> build.allocate(remove=...)."""
    source = inspect.getsource(inner.Search.setup_seed)
    assert "allocated = held_passive_ids(build)" in source
    assert 'build.call("allocatedNodes")' not in source
    forbidden = {ASC_NOTABLE}
    assert sorted(held_passive_ids(StubBuild({ASC_NOTABLE})) & forbidden) == [ASC_NOTABLE]  # (was [] before)


def test_focus_fingerprint_sees_an_ascendancy_change():
    search = SimpleNamespace(build=StubBuild({ASC_NOTABLE}))
    before = focus.fingerprint(search)
    search.build.ascendancy = {ASC_NOTABLE + 1}
    after = focus.fingerprint(search)
    assert before["tree"] != after["tree"]
    assert "passive tree" in focus.held_changes(before, after, {"kind": focus.SLOT, "slot": "Helmet"})
    assert focus.held_changes(before, after, {"kind": focus.TREE}) == []  # (the tree focus runs the ascendancy round)


def test_granted_state_sees_an_ascendancy_change():
    search = SimpleNamespace(build=StubBuild(set()))
    before = inner.granted_state(search)
    search.build.ascendancy = {ASC_NOTABLE}
    assert inner.granted_state(search) != before
