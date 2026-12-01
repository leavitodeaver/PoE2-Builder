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


def test_ancestral_bond_and_archon_of_undeath_raise_the_cap():
    """SEARCHD7 (RESEARCH77 R76-8): Overabundance III isn't the only doubler. Ancestral Bond doubles a totem's limit (PoB
    leaves "Your Totem Limit is doubled" unparsed); Archon of Undeath's 100% more Limit for Temporary minions counts at
    its share of the fight (MECH-C's (up, factor)), never on a persistent summon or a non-minion."""
    from builder.search.inner import gem_count_cap

    def row(**kw):
        return {"name": "X", "count": 10, "own": [], "supports": [], "limitLines": 0, "cooldown": None, "totemLimit": 0,
                "minionLimitLines": 0, "minion": False, **kw}

    totems = {"id": "base_number_of_totems_allowed", "value": 3}
    assert gem_count_cap(row(own=[totems], totemLimit=3))[0] == 3
    cap, why = gem_count_cap(row(own=[totems], totemLimit=3), bond=True)
    assert cap == 6 and "Ancestral Bond" in why
    spirits = {"id": "base_number_of_raging_spirits_allowed", "value": 6}
    assert gem_count_cap(row(own=[spirits], minion=True), undeath=(0.5, 2.0), temporary=True)[0] == 9
    assert gem_count_cap(row(own=[spirits], minion=True), undeath=(0.5, 2.0), temporary=False)[0] == 6
    assert gem_count_cap(row(own=[spirits], minion=True), undeath=None, temporary=True)[0] == 6


class SpiritBuild:
    def __init__(self, spirit, per):
        self.spirit, self.per, self.counts = spirit, per, {}

    def call(self, what, **kw):
        if what == "setGemCount":
            self.counts[(kw["group"], kw["gem"])] = kw["count"]
            return {}
        return {"SpiritUnreserved": self.spirit - sum(self.per[k] * c for k, c in self.counts.items())}


def test_a_persistent_summon_count_is_held_to_the_spirit():
    """SEARCHD7 (R76-8): a persistent summon has no Limit; Spirit sets the count. 8 Skeletal Warriors (30 Spirit each)
    and 3 Spectres (60 each) on 300 Spirit: trimmed one minion at a time, largest count first, until it fits."""
    from builder.search import inner

    build = SpiritBuild(300, {(1, 1): 30, (2, 1): 60})
    build.counts = {(1, 1): 8, (2, 1): 3}
    rows = {(1, 1): ({"name": "Skeletal Warrior", "count": 8, "own": [], "minion": True}, 8, "kept"),
            (2, 1): ({"name": "Spectre", "count": 3, "own": [], "minion": True}, 3, "kept")}
    build.groups = lambda: [{"index": 1, "enabled": True}, {"index": 2, "enabled": True}]
    search = type("S", (), {})()
    search.build, search.resolve = build, lambda: None
    notes = inner.Search.fit_minion_counts_to_spirit(search, rows)
    assert build.call("stats")["SpiritUnreserved"] >= 0
    assert build.counts == {(1, 1): 4, (2, 1): 3}  # (8 -> 4 Warriors: 120 + 180 = 300)
    assert len(notes) == 1 and "lowered to 4" in notes[0]
