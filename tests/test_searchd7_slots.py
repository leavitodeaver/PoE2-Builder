"""SEARCHD7: a pasted build's skill-slot step (inner.Search.fit_skill_slots) never stops on a group the count doesn't
charge. No PoB engine."""
from __future__ import annotations


class SlotBuild:
    """A pasted build's groups and a slot count that charges only `costs` (as SEARCH51's count: a group led by an item-
    or tree-granted meta adds its own slot and fills it, net 0; THE USER, 30 Nov)."""

    def __init__(self, groups, costs, value):
        self.groups_ = groups
        self.costs = costs
        self.value = value  # group index -> the score's change when it goes (higher = it adds least)

    def groups(self):
        return self.groups_

    def call(self, what, fields=None):
        on = [g for g in self.groups_ if g["enabled"] and g["index"] in self.costs]
        return {"LedgerGemGroupsPoB": len(on), "LedgerSkillSlots": 9}

    def gem_deltas(self, cases, skip_ehp=False):
        return [(self.value[c["group"]], None) for c in cases]

    def set_group(self, index, enabled):
        next(g for g in self.groups_ if g["index"] == index)["enabled"] = enabled


def test_a_group_that_costs_no_slot_is_never_switched_off_for_slots():
    """SEARCHD7: a pasted build at 10 charged groups plus one granted-meta group the count doesn't charge, which adds the
    least: it stays on (tried, the count didn't move, put back) and the next-least charged group goes, not none."""
    from builder.search import inner

    gem = lambda n: {"name": n, "enabled": True, "support": False}  # noqa: E731
    groups = [{"index": i, "enabled": True, "fromItem": False, "label": f"g{i}", "gems": [gem(f"Skill {i}")]}
              for i in range(1, 12)]
    build = SlotBuild(groups, costs=set(range(1, 11)), value={i: -i for i in range(1, 12)} | {11: 5.0})
    search = type("S", (), {})()
    search.build, search.seed_notes, search.resolve = build, [], lambda: None
    spare = inner.Search.fit_skill_slots(search, lambda: [g for g in build.groups() if g["enabled"]])
    assert spare == ["Skill 1"]
    assert next(g for g in groups if g["index"] == 11)["enabled"]
    assert build.call("stats")["LedgerGemGroupsPoB"] == 9
    assert "more skill groups on than the build has skill slots (9)" in search.seed_notes[0]


class ReqBuild:
    """Groups with a gem requirement as PoB reads it after reducers (`reduced`): PoB's ReqStr is the largest enabled
    one; the build has `strength`."""

    def __init__(self, reduced, strength):
        self.reduced, self.strength = reduced, strength
        self.on = {i: True for i in reduced}

    def set_group(self, index, enabled):
        self.on[index] = enabled

    def call(self, what, fields=None):
        return {"Str": self.strength, "ReqStr": max([r for i, r in self.reduced.items() if self.on[i]] or [0])}


def test_a_gem_the_reducers_make_usable_goes_back_on():
    """SEARCHD7 (RESEARCH73 R73-4: requirement reducers first): three gems the raw rows called unusable at 100 Strength;
    PoB's reduced requirements are 150 (really unusable), 90 and 100 (usable): only the first stays off."""
    from builder.search import inner

    build = ReqBuild({1: 150, 2: 90, 3: 100}, strength=100)
    unusable = [({"index": i}, f"Gem {i}", "x") for i in (1, 2, 3)]
    for i in (1, 2, 3):
        build.set_group(i, False)
    search = type("S", (), {})()
    search.build = build
    after = inner.Search.usable_again(search, unusable, build.call("stats"), ["Str"], ["Str", "ReqStr"])
    assert [u[1] for u in unusable] == ["Gem 1"]
    assert build.on == {1: False, 2: True, 3: True} and after["ReqStr"] == 100
