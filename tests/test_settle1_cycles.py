"""SETTLE1 (FIXUP8's row 2, POE2T31702-31705; the manager 17 Dec): the build settle had no loop detection.
FIXUP8's control (Sword Slash + Sand Scour pressed 0.1/s): the condition step settled stat set 3 to {Bleeding on, 5 Frenzy,
Hit Recently off}; the calculated skill's choice then tried sets 1-4, came back to set 3 and settled it ONCE from set 4's
leftovers to {0.1 Frenzy, Hit Recently on}; the next round flipped it back, forever. settle_still ran to its round cap and
the build reported whichever half the cap landed on (MECHR7's 'Strike 236 -> 966': up to x4 either way).
(1) The root cause, gems.SETTLED_INCUMBENT: the option calculated when resolve's choice starts is scored in the state the
build was just settled to for it, and if it stays the choice that state is put back, not settled again from the last
trial's leftovers. (2) The safety net, inner.SETTLE_CYCLES: settle_still remembers each round's state; on a repeat it walks
the cycle once more and keeps its LOWEST-scoring state (also the state inside a round), with a "Not finished" row."""
from types import SimpleNamespace

import pytest

from builder.search import gems as gems_module
from builder.search import inner, unfinished
from builder.search.gems import Gems
from builder.search.inner import Search


# -- a pure 2-cycle: the safety net ----------------------------------------------------------------------------------

class _ToggleBuild:
    """A build whose settle flips between two states forever (no choice involved): A scores 5.0, B 2.0."""

    def __init__(self, world):
        self.world = world
        self.objective = SimpleNamespace(dps=lambda stats: stats["dps"])

    @property
    def score(self):
        return {"A": 5.0, "B": 2.0}[self.world["state"]]

    @property
    def stats(self):
        return {"dps": {"A": 500.0, "B": 200.0}[self.world["state"]]}

    def snapshot(self):
        return {"state": self.world["state"]}

    def restore(self, snap):
        self.world["state"] = snap["state"]


def _toggle_search(start="A"):
    world = {"state": start, "resolves": 0}
    build = _ToggleBuild(world)

    def settle():
        world["state"] = "B" if world["state"] == "A" else "A"
        return True

    def resolve():
        world["resolves"] += 1
        return settle()

    gems = SimpleNamespace(scouting=True, owner_state=Gems.owner_state, conditions=None, assumptions=None, build=build)
    gems.put_incumbent = lambda saved: Gems.put_incumbent(gems, saved)
    search = SimpleNamespace(build=build, gems=gems, conditions=None, assumptions=None, SETTLE_ROUNDS=10,
                             resolve=resolve, settle=settle, settle_print=lambda: world["state"])
    search.settle_cycle = lambda period: Search.settle_cycle(search, period)
    return search, world


def test_a_pure_two_cycle_keeps_its_lower_state_with_a_note(monkeypatch):
    monkeypatch.setattr(inner, "SETTLE_CYCLES", True)
    search, world = _toggle_search("A")
    rounds = Search.settle_still(search)
    assert rounds == 2  # (A -> B -> A: the repeat seen on round 2, not the cap's 10)
    assert world["state"] == "B"  # (the lower of A 5.0 / B 2.0)
    cycle = search.settle_cycle_log[-1]
    assert cycle["period"] == 2 and sorted(cycle["dps"]) == [200.0, 500.0]
    rows = [r for r in unfinished.rows(search.build) if r["step"] == "settle"]
    assert len(rows) == 1 and "200.0" in rows[0]["detail"] and "500.0" in rows[0]["detail"]


@pytest.mark.parametrize("start", ["A", "B"])
def test_the_kept_state_does_not_depend_on_where_the_cycle_started(monkeypatch, start):
    monkeypatch.setattr(inner, "SETTLE_CYCLES", True)
    search, world = _toggle_search(start)
    Search.settle_still(search)
    assert world["state"] == "B"


def test_without_the_switch_the_round_cap_picks_the_half(monkeypatch):
    monkeypatch.setattr(inner, "SETTLE_CYCLES", False)
    search, world = _toggle_search("A")
    assert Search.settle_still(search) == 10 and world["state"] == "A"  # (10 flips: the cap's half, A's 5.0)


def test_a_build_at_rest_clears_an_old_cycle_row(monkeypatch):
    monkeypatch.setattr(inner, "SETTLE_CYCLES", True)
    search, world = _toggle_search("A")
    Search.settle_still(search)
    search.resolve = lambda: False
    Search.settle_still(search)
    assert not [r for r in unfinished.rows(search.build) if r["step"] == "settle"]


# -- FIXUP8's control, in miniature: the choice <-> condition loop ---------------------------------------------------

def _fixup8_stand_in(settled_incumbent: bool):
    """Four stat sets; set 3 is the best. Settling set 3 from ITS OWN state 'B' or 'A' rests on 'A' (key 3.0); settling
    it from another set's leftovers ('X<n>') reads 'B' (key 9.0: the trial's overcount, e.g. 5 Frenzy charges read where
    the build holds 0.1). Other sets rest at once (key 1.0)."""
    group = {"index": 1, "mainActiveSkill": 1,
             "skills": [{"name": "Sword Slash", "parts": [], "statSets": ["One", "Two", "Three", "Four"], "statSet": 3}]}
    world = {"set": 3, "cond": "B"}

    def key_of():
        if world["set"] != 3:
            return 1.0
        return {"A": 3.0, "B": 9.0}.get(world["cond"], 0.5)

    def set_group(**kw):
        world["set"] = kw.get("statSet")
        group["skills"][0]["statSet"] = world["set"]

    def settle():
        old = world["cond"]
        if world["set"] != 3:
            world["cond"] = f"X{world['set']}"
        else:
            world["cond"] = "A" if old in ("A", "B") else "B"
        return world["cond"] != old

    class Build:
        objective = SimpleNamespace(full=False, choice_key=lambda stats: (True, stats["k"]), dps=lambda stats: stats["k"])

        @property
        def stats(self):
            return {"k": key_of(), "TotalDPS": key_of()}

        @property
        def score(self):
            return key_of()

        def main_group(self):
            return group

        def set_group(self, **kw):
            set_group(**kw)

        def snapshot(self):
            return dict(world)

        def restore(self, snap):
            world.update(snap)
            group["skills"][0]["statSet"] = world["set"]

    build = Build()
    gems = SimpleNamespace(build=build, assumptions=None, conditions=None, settle=settle, choice_settles=1,
                           scouting=False, settled_choice=False, active_options=Gems.active_options,
                           on_no_damage_set=Gems.on_no_damage_set, owner_state=Gems.owner_state,
                           _infused_in_scored_state=lambda *a: None)
    gems.settled_incumbent = lambda g, o, a: Gems.settled_incumbent(gems, g, o, a)
    gems.put_incumbent = lambda saved: Gems.put_incumbent(gems, saved)
    gems._choose_active_skill = lambda s=True, a=(): Gems._choose_active_skill(gems, s, a)
    gems.choose_active_skill = lambda s=True, a=(): Gems.choose_active_skill(gems, s, a)
    search = SimpleNamespace(build=build, gems=gems, conditions=None, assumptions=None, SETTLE_ROUNDS=10, settle=settle,
                             settle_print=lambda: f"{world['set']}|{world['cond']}")
    search.resolve = lambda: Search.resolve(search)
    search.settle_cycle = lambda period: Search.settle_cycle(search, period)
    return search, world, settled_incumbent


@pytest.fixture
def switches(monkeypatch):
    def put(incumbent: bool, cycles: bool):
        monkeypatch.setattr(gems_module, "SETTLED_INCUMBENT", incumbent)
        monkeypatch.setattr(gems_module, "CHOICE_MEMO", "0")
        monkeypatch.setattr(inner, "SETTLE_CYCLES", cycles)
    return put


def test_the_old_choice_loops_and_the_cap_reports_the_trials_overcount(switches):
    switches(False, False)
    search, world, _ = _fixup8_stand_in(False)
    assert Search.settle_still(search) == 10  # (every round moves: the cap)
    assert (world["set"], world["cond"]) == (3, "B")  # (the trial's 9.0 reported: the overcount)


def test_the_settled_incumbent_reaches_one_consistent_state(switches):
    switches(True, False)
    search, world, _ = _fixup8_stand_in(True)
    rounds = Search.settle_still(search)
    assert rounds < 10  # (it comes to rest)
    assert (world["set"], world["cond"]) == (3, "A")  # (set 3 in its own settled state: 3.0)
    assert Search.resolve(search) is False  # (at rest: one more round moves nothing)


def test_the_safety_net_alone_keeps_the_cautious_half(switches):
    switches(False, True)
    search, world, _ = _fixup8_stand_in(False)
    rounds = Search.settle_still(search)
    assert rounds < 10
    assert (world["set"], world["cond"]) == (3, "A")  # (the state inside the round, 3.0, below the round's end, 9.0)
    assert search.settle_cycle_log[-1]["dps"] == [9.0, 3.0]
    assert [r for r in unfinished.rows(search.build) if r["step"] == "settle"]


def test_a_better_challenger_still_wins(switches):
    switches(True, True)
    search, world, _ = _fixup8_stand_in(True)
    world["cond"] = "A"
    search.gems.settled_choice = True
    original = search.build.__class__.stats

    # set 2 now beats set 3's settled 3.0
    def stats(self):
        k = 4.0 if world["set"] == 2 else original.fget(self)["k"]
        return {"k": k, "TotalDPS": k}
    search.build.__class__.stats = property(stats)
    try:
        Gems._choose_active_skill(search.gems)
    finally:
        search.build.__class__.stats = original
    assert world["set"] == 2


def test_the_incumbent_is_only_used_from_resolve(switches):
    switches(True, True)
    search, world, _ = _fixup8_stand_in(True)
    world["cond"] = "A"
    Gems._choose_active_skill(search.gems)  # (settled_choice False: every option tried as before)
    assert (world["set"], world["cond"]) == (3, "B")


def test_the_cycle_log_does_not_collide_with_search58s_count(monkeypatch):
    monkeypatch.setattr(inner, "SETTLE_CYCLES", True)
    search, world = _toggle_search("A")
    search.settle_cycles = 1  # (SEARCH58's _note_cycle count, set earlier in the same search)
    Search.settle_still(search)
    assert search.settle_cycles == 1 and search.settle_cycle_log[-1]["period"] == 2


def test_the_incumbent_put_back_keeps_the_resolvers_own_state_over_the_reload_hook():
    """(POE2T31917, Shield Charge bt3) Build.restore's after_load hook (Conditions.sync) rebuilds the active set from PoB's
    config and drops a condition held at 0 (multiplierRage 0.0): the saved resolver state must win, or the next resolve
    writes it again and every round 'moves'."""
    conditions = SimpleNamespace(active={"multiplierRage": {"value": 0.0}}, switched_off={"inDemonForm"})

    class Build:
        def restore(self, snap):
            conditions.active = {}  # (what Conditions.sync leaves: a 0 is not "on" in PoB's config)
            conditions.switched_off = set()

    gems = SimpleNamespace(build=Build(), conditions=conditions, assumptions=None)
    saved = {"snap": {}, "conditions": Gems.owner_state(conditions), "assumptions": None}
    Gems.put_incumbent(gems, saved)
    assert conditions.active == {"multiplierRage": {"value": 0.0}} and conditions.switched_off == {"inDemonForm"}
