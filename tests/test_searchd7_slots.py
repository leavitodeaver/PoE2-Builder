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
    """Spirit per minion (count groups) or per group (auras), the score each minion or group adds; groups switch on / off."""

    def __init__(self, spirit, per, worth, counts):
        self.spirit, self.per, self.worth, self.counts = spirit, per, worth, counts
        self.on = {g: True for g in per}
        self.score = self.refresh()

    def reserved(self):
        return sum(self.per[g] * self.counts.get(g, 1) for g in self.per if self.on[g])

    def call(self, what, **kw):
        if what == "setGemCount":
            self.counts[kw["group"]] = kw["count"]
            return {}
        return {"SpiritUnreserved": self.spirit - self.reserved()}

    def refresh(self):
        self.score = sum(self.worth[g] * self.counts.get(g, 1) for g in self.per if self.on[g])
        return self.score

    def set_group(self, index, enabled):
        self.on[index] = enabled

    def groups(self):
        return [{"index": g, "enabled": self.on[g], "label": f"group {g}", "gems": [{"name": self.names[g]}],
                 "skills": [{"name": self.names[g], "spiritReserved": self.per[g]}]} for g in self.per]


def test_the_search_score_picks_which_minion_or_persistent_skill_fits_the_spirit():
    """SEARCHD8 (the manager's brief 1 Dec: which count to trim is the player's choice, so the search's score picks it,
    not "the largest first"). 300 Spirit: 8 Skeletal Warriors (30 Spirit, worth 10 each), 3 Spectres (60, worth 1 each)
    and an aura (50, worth 2): 170 over. Largest-first would cut 6 Warriors (-60). The score drops 2 Spectres (-2), then
    leaves the last Spectre's group off (-1, frees 60) rather than the aura (-2) or a Warrior (-10)."""
    from builder.search import inner

    build = SpiritBuild(300, {1: 30, 2: 60, 3: 50}, {1: 10, 2: 1, 3: 2}, {1: 8, 2: 3})
    build.names = {1: "Skeletal Warrior", 2: "Spectre", 3: "Aura"}
    rows = {(1, 1): ({"name": "Skeletal Warrior", "count": 8, "own": [], "minion": True}, 8, "kept"),
            (2, 1): ({"name": "Spectre", "count": 3, "own": [], "minion": True}, 3, "kept")}
    search = type("S", (), {})()
    search.build, search.resolve = build, lambda: None
    open_groups = lambda: [g for g in build.groups() if g["enabled"]]  # noqa: E731
    notes, off = inner.Search.fit_spirit(search, rows, open_groups)
    assert build.call("stats")["SpiritUnreserved"] >= 0
    assert build.counts[1] == 8 and build.on[1]  # (every Warrior kept: they're worth the most)
    assert off == ["Spectre"] and build.on[3]  # (the aura stays)
    assert notes == []  # (its group is off, so no count note: fit_seed_limits says it switched off)


def test_a_count_trim_the_score_picks_is_said():
    """SEARCHD8: 300 Spirit, 8 Skeletal Warriors (30, worth 10 each) and 3 Spectres (60, worth 4 each): 120 over. One
    Spectre less costs 4 for 60 Spirit; a Warrior 10 for 30; the Spectres' group 12; the Warriors' 80. Two Spectres go."""
    from builder.search import inner

    build = SpiritBuild(300, {1: 30, 2: 60}, {1: 10, 2: 4}, {1: 8, 2: 3})
    build.names = {1: "Skeletal Warrior", 2: "Spectre"}
    rows = {(1, 1): ({"name": "Skeletal Warrior", "count": 8, "own": [], "minion": True}, 8, "kept"),
            (2, 1): ({"name": "Spectre", "count": 3, "own": [], "minion": True}, 3, "kept")}
    search = type("S", (), {})()
    search.build, search.resolve = build, lambda: None
    notes, off = inner.Search.fit_spirit(search, rows, lambda: [g for g in build.groups() if g["enabled"]])
    assert build.counts == {1: 8, 2: 1} and off == []
    assert len(notes) == 1 and "Spectre's saved count 3 lowered to 1" in notes[0] and "score" in notes[0]


class TiedBuild(SpiritBuild):
    """A score read on the main skill alone (constant), the Spirit reserved by a Full DPS group's minions (5f8320acfa,
    POE2T6187), Full DPS 100 a Spectre."""

    def refresh(self):
        self.score = 9.5573
        return self.score

    def call(self, what, **kw):
        out = super().call(what, **kw)
        if what == "stats":
            out["FullDPS"] = 100.0 * self.counts.get(2, 1) * self.on[2]
        return out


def test_on_an_equal_score_the_trim_keeps_most_full_dps():
    """SEARCHD8: 560 Spirit, 24 Spectres at 25 each (600): 40 over. Every trial scores the same, so the whole Spectre
    group off would read as free; the trims that keep most Full DPS go instead: 2 Spectres (24 -> 22)."""
    from builder.search import inner

    build = TiedBuild(560, {2: 25}, {2: 0}, {2: 24})
    build.names = {2: "Summon Spectre"}
    rows = {(2, 1): ({"name": "Spectre: Powered Zealot", "count": 24, "own": [], "minion": True}, 24, "kept")}
    search = type("S", (), {})()
    search.build, search.resolve = build, lambda: None
    notes, off = inner.Search.fit_spirit(search, rows, lambda: [g for g in build.groups() if g["enabled"]])
    assert off == [] and build.on[2] and build.counts[2] == 22
    assert "lowered to 22" in notes[0]


def test_cuts_are_ranked_per_spirit_freed_and_what_fits_again_is_put_back():
    """SEARCHD9 (AUDIT52 A52-6 on 7ae4a2b0): 300 Spirit; 2 Spectres at 40 (worth 0.5 each) and an aura at 100 (worth
    1.3): 280 + ... = 90 over. Per Spirit freed, one Spectre less costs 0.0125 and the aura 0.013, so a Spectre goes
    first (50 over); then the aura (50 free). The Spectre fits again (40 of the 50) and is put back: the aura alone is
    off, both Spectres kept. By score lost alone (before), the aura (1.3) read dearer than a Spectre (0.5) at every
    step: the 2 Spectres' count fell to 1 and the aura still had to go."""
    from builder.search import inner

    build = SpiritBuild(300, {1: 40, 2: 100, 3: 210}, {1: 0.5, 2: 1.3, 3: 50}, {1: 2})
    build.names = {1: "Summon Spectre", 2: "Aura", 3: "Main"}
    rows = {(1, 1): ({"name": "Spectre", "count": 2, "own": [], "minion": True}, 2, "kept")}
    search = type("S", (), {})()
    search.build, search.resolve = build, lambda: None
    notes, off = inner.Search.fit_spirit(search, rows, lambda: [g for g in build.groups() if g["enabled"] and g["index"] != 3])
    assert off == ["Aura"] and build.counts[1] == 2 and build.call("stats")["SpiritUnreserved"] >= 0
    assert notes == []


def test_a_switched_off_group_goes_back_on_when_a_later_cut_frees_enough():
    """SEARCHD9: 300 Spirit; aura A at 30 (worth 0.3, 0.01 a Spirit), aura B at 100 (worth 1.2, 0.012 a Spirit), main 260:
    90 over. A goes first (60 over), then B (40 free): A fits again (30 of 40) and goes back on."""
    from builder.search import inner

    build = SpiritBuild(300, {1: 30, 2: 100, 3: 260}, {1: 0.3, 2: 1.2, 3: 50}, {})
    build.names = {1: "Aura A", 2: "Aura B", 3: "Main"}
    search = type("S", (), {})()
    search.build, search.resolve = build, lambda: None
    notes, off = inner.Search.fit_spirit(search, {}, lambda: [g for g in build.groups() if g["enabled"] and g["index"] != 3])
    assert off == ["Aura B"] and build.on[1] and build.call("stats")["SpiritUnreserved"] >= 0
