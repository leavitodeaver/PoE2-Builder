"""(SEARCHB34) The coarse pass: every open part filled first, its picks named at the end when the fine pass never
judged them, and the end-of-run safety net said loudly. Pure: a stand-in search, no PoB."""

from __future__ import annotations

import types

import pytest

from builder.search import coarse_fill, inner, unfinished


class FakeBuild:
    def __init__(self):
        self.score = 1.0
        self.gems = {1: ["Sandblast"], 2: ["Main", "S1", "S2", "S3", "S4", "S5"]}
        self.equipped = {"Helmet": None, "Gloves": types.SimpleNamespace(name="Kept", raw="kept")}
        self.locked_slots = set()

    def groups(self):
        return [{"index": i, "enabled": True,
                 "gems": [{"name": n, "support": k > 0} for k, n in enumerate(names)]} for i, names in self.gems.items()]

    def snapshot(self):
        return {"gems": {k: list(v) for k, v in self.gems.items()}, "score": self.score,
                "equipped": dict(self.equipped)}

    def restore(self, snap):
        self.gems = {k: list(v) for k, v in snap["gems"].items()}
        self.score, self.equipped = snap["score"], dict(snap["equipped"])


class FakeGems:
    def __init__(self, build):
        self.build = build
        self.fill_log = {}

    def fill_targets(self, side=None):
        return [(False, None, "main"), (True, 1, "side")]

    def supports_group(self, groups, meta, index):
        want = 2 if index is None else index
        return next((g for g in groups if g["index"] == want), None)

    def socket_use(self, group, meta):
        names = [g["name"] for g in group["gems"]]
        return names, 1, max(0, 5 - (len(names) - 1))

    options = ("A", "B", "C", "D", "E", "F")
    shorts: dict = {}
    checkpoint = None

    def light_fill(self, deadline=None):
        self.calls.append(("supports", round(deadline - coarse_fill.clock.now())))
        return {}

    def _fill_options(self, index, names, first, groups):
        return [c for c in self.options if c not in names]

    def families(self, name):
        return {"af"} if name in ("A", "F") else {name}

    def _side_ranked(self, options, scored, trials):
        return list(options)[:trials]

    def _shorts(self):
        return dict(self.shorts(self.build) if callable(self.shorts) else self.shorts)

    def commit(self, index, names, group=None, resolve=True):
        self.calls.append(("commit", tuple(names)))
        self.build.gems[index] = list(names)


class FakeSearch:
    def __init__(self):
        self.build = FakeBuild()
        self.gems = FakeGems(self.build)
        self.calls = self.gems.calls = []
        self.gear = types.SimpleNamespace(white_slots=lambda: [], slots=["Helmet", "Gloves"],
                                          gear_round=self._gear_round, bare_short=None, bare_fill=self._bare_fill)
        self.budget = True
        self.tree = types.SimpleNamespace(points_left=lambda: 0)

    def gear_census(self):
        return {"empty": [s for s in ("Helmet", "Gloves") if self.build.equipped.get(s) is None]}

    def _gear_round(self, deadline, full, only):
        self.calls.append(("gear", tuple(only)))
        if self.budget:
            for slot in only:
                self.build.equipped[slot] = types.SimpleNamespace(name=f"Rare {slot}", raw=f"rare {slot}")

    def _bare_fill(self, reweigh=None, short=False):
        self.calls.append(("bare", reweigh, short))
        self.gear.bare_short = ["Helmet"]
        for slot in ("Helmet", "Gloves"):
            if self.build.equipped.get(slot) is None:
                self.build.equipped[slot] = types.SimpleNamespace(name=f"Plain {slot}", raw=f"plain {slot}")

    def step(self, phase, fn, *args):
        return fn(*args)

    def spend_ascendancy(self):
        return False

    def weigh_uptimes(self):
        pass


@pytest.fixture
def search(monkeypatch):
    monkeypatch.setenv("POE2_COARSE_QUICK", "0")  # (SEARCHB39: these test the full-trial pass)
    s = FakeSearch()

    def kept_stop(search, end, phase, fn, *args):
        return search.step(phase, fn, *args), False

    monkeypatch.setattr(inner, "kept_stop", kept_stop)
    monkeypatch.setattr(inner, "empty_jewel_sockets", lambda search: [])
    monkeypatch.setattr(inner, "_spare_spirit", lambda search: (0.0, 0.0))
    monkeypatch.setattr(inner, "relevel_all", lambda search, where, main_first=False: False)
    monkeypatch.setattr(coarse_fill, "_is_flask_slot", lambda slot: False)
    return s


def test_switch_reads_the_environment(monkeypatch):
    monkeypatch.delenv("POE2_SEARCH_COARSE_FILL", raising=False)
    assert not coarse_fill.on()
    monkeypatch.setenv("POE2_SEARCH_COARSE_FILL", "1")
    assert coarse_fill.on()


def test_planned_window_is_a_bounded_share():
    assert coarse_fill.planned_seconds(900, 300) == pytest.approx(180)  # (60% of the task)
    assert coarse_fill.planned_seconds(1800, 2000) == pytest.approx(450)  # (25% of the run)
    assert coarse_fill.planned_seconds(600, 10) == pytest.approx(10)  # (never past the task)


def test_census_names_every_open_part(search):
    found = coarse_fill.census(search)
    assert [s["skill"] for s in found["supports"]] == ["Sandblast"]  # (the main group is full)
    assert found["supports"][0]["open"] == 5
    assert found["gear"] == ["Helmet"]


def test_pass_fills_sockets_and_slots_and_records_picks(search, monkeypatch):
    monkeypatch.setattr(coarse_fill, "CHEAP_PICKS", False)  # (the per-pick route; the cheap one: its own tests)
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    assert row["whole"] and row["before"]["sockets"] == 5 and row["after"]["sockets"] == 0
    assert row["filled"]["supports"] == {"1": ["A", "B", "C", "D", "E"]} and row["filled"]["gear"] == ["Helmet"]
    # (the manager 19 Dec 04:58: the cheap sweep fills every socket FIRST, one commit a group; then gear; the supports
    # step finds nothing open, so light_fill doesn't run)
    # (POE2T33892: a commit a pick, best first; ROLES16: the group's own gems first, the baseline)
    assert [c[0] for c in search.calls] == ["commit"] * 6 + ["gear"]
    assert search.calls[0] == ("commit", ("Sandblast",))
    assert search.calls[5] == ("commit", ("Sandblast", "A", "B", "C", "D", "E"))
    kinds = {(p["kind"], p["part"]) for p in search.coarse_parts}
    assert kinds == {("supports", "Sandblast's group"), ("gear", "Helmet")}


def test_whole_build_runs_nothing(search):
    search.build.gems[1] += ["A", "B", "C", "D", "E"]
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="x", raw="x")
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    assert search.calls == [] and row["whole"] and row["filled"] == {}


def test_no_time_names_the_steps_not_reached(search):
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() - 1.0)
    assert search.calls == [] and row["cut"] == ["sweep", "gear", "supports"] and not row["whole"]


def test_unreached_picks_get_a_note_and_judged_ones_none(search):
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    rows = coarse_fill.unreached_notes(search)
    assert {r["part"] for r in rows} == {"Sandblast's group", "Helmet"}
    assert all(r["step"] == coarse_fill.NOTE_STEP for r in rows)
    assert "every legal support" in next(r for r in rows if r["part"] == "Sandblast's group")["detail"]
    # the full fill judged the group as it stands (uncut, not light); a whole gear round visited the slot (a finished
    # pass alone no longer counts for gear: the visit record does)
    names = tuple(search.build.gems[1])
    search.gems.fill_log[(1, names)] = {"cut": False}
    coarse_fill.count_passes(search, 1)
    assert [r["part"] for r in coarse_fill.unreached_notes(search)] == ["Helmet"]
    coarse_fill.mark_gear_round(search, ["Helmet", "Gloves"], None, None, False)
    assert coarse_fill.unreached_notes(search) == []
    assert not [r for r in unfinished.rows(search.build) if r["step"] == coarse_fill.NOTE_STEP]


def test_a_changed_part_counts_as_reached(search):
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    search.build.gems[1][-1] = "F"  # (the fine pass changed the group)
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="Other", raw="other")
    assert coarse_fill.unreached_notes(search) == []


def test_a_light_or_cut_fill_is_not_a_judgement(search):
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    names = tuple(search.build.gems[1])
    search.gems.fill_log[(1, names)] = {"cut": True}
    assert any(r["part"] == "Sandblast's group" for r in coarse_fill.unreached_notes(search))
    search.gems.fill_log[(1, names)] = {"cut": False, "light": ["A"]}
    assert any(r["part"] == "Sandblast's group" for r in coarse_fill.unreached_notes(search))


def test_parts_travel_in_the_state(search):
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    saved = coarse_fill.state(search)
    other = FakeSearch()
    coarse_fill.load(other, saved)
    assert coarse_fill.state(other) == saved and other.coarse_parts is not saved


def test_safety_net_is_said_loudly(search):
    search.gear.bare_short = ["Boots"]
    lines = coarse_fill.safety_net_notes(search, coarse_fill.open_sockets(search))
    assert len(lines) == 2 and lines[0].startswith("SAFETY NET FIRED") and "Sandblast's group (5)" in lines[1]
    assert {r["step"] for r in unfinished.rows(search.build)} == {coarse_fill.SAFETY_STEP}


def test_safety_net_quiet_when_nothing_fired(search):
    search.build.gems[1] += ["A", "B", "C", "D", "E"]
    assert coarse_fill.safety_net_notes(search, coarse_fill.open_sockets(search)) == []


def test_a_failing_step_puts_the_build_back(search, monkeypatch):
    from builder.pob.engine import PobError

    def broken(deadline=None):
        search.build.gems[1] += ["A"]
        raise PobError("boom")

    monkeypatch.setattr(search.gems, "light_fill", broken)
    search.gems.options = ()  # (nothing for the sweep: the socket reaches light_fill, which breaks)
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    assert search.build.gems[1] == ["Sandblast"] and row["filled"].get("gear") == ["Helmet"]


# (SEARCHB34 turn 2: the probe coarse fill, the gear visit record, the plain rows) ------------------------------------

def test_probe_switch_needs_the_coarse_pass(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_COARSE_PROBES", "1")
    monkeypatch.setenv("POE2_SEARCH_COARSE_FILL", "0")
    assert not coarse_fill.probes_on()
    monkeypatch.setenv("POE2_SEARCH_COARSE_FILL", "1")
    assert coarse_fill.probes_on()


def test_probe_reserve_follows_the_last_round_within_bounds():
    assert coarse_fill.probe_reserve(60) == pytest.approx(18)  # (no reading: the first share)
    assert coarse_fill.probe_reserve(60, [10.0, 5.0]) == pytest.approx(12)  # (the slowest x 1.2)
    assert coarse_fill.probe_reserve(60, [0.1]) == pytest.approx(6)  # (a whole build: the floor share)
    assert coarse_fill.probe_reserve(60, [100.0]) == pytest.approx(27)  # (never past the cap)


def test_count_passes_credits_only_new_passes(search):
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    coarse_fill.count_passes(search, 2)
    coarse_fill.count_passes(search, 2)  # (the same running count again: nothing more)
    assert {p["passes"] for p in search.coarse_parts} == {2}


def test_probe_picks_made_after_the_passes_get_none(search):
    coarse_fill.count_passes(search, 3)  # (the probe's passes ran first)
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    coarse_fill.count_passes(search, 3)  # (optimize_task's call after the try)
    assert {p["passes"] for p in search.coarse_parts} == {0}


def test_gear_visit_record(search, monkeypatch):
    from builder.search import gear as gear_module

    monkeypatch.setattr(gear_module, "slot_order_on", lambda: False)
    slots = ["Weapon 1", "Helmet", "Gloves", "Boots"]
    search.coarse_parts = [{"kind": "gear", "part": s, "key": "k", "pick": ["x"], "passes": 0} for s in slots]
    # a round that started at Gloves and stopped before Helmet visited Gloves, Boots, Weapon 1
    assert coarse_fill.mark_gear_round(search, slots, "Gloves", "Helmet", False) == ["Gloves", "Boots", "Weapon 1"]
    assert [p["part"] for p in search.coarse_parts if p.get("visited")] == ["Weapon 1", "Gloves", "Boots"]
    # a cut inside a slot: nothing can be read; an uncut whole round: every slot
    assert coarse_fill.mark_gear_round(search, slots, None, None, True) == []
    assert coarse_fill.mark_gear_round(search, slots, None, None, False) == slots
    monkeypatch.setattr(gear_module, "slot_order_on", lambda: True)
    assert coarse_fill.mark_gear_round(search, slots, "Gloves", "Helmet", False) == []


def test_a_visited_gear_pick_is_judged_without_passes(search):
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    coarse_fill.mark_gear_round(search, ["Helmet", "Gloves"], None, None, False)
    assert {r["part"] for r in coarse_fill.unreached_notes(search)} == {"Sandblast's group"}


def test_gear_visit_round_wraps_the_gear_step(monkeypatch):
    calls = []
    fake = types.SimpleNamespace(
        gear=types.SimpleNamespace(resume=None, slots=["Helmet"],
                                   gear_round=lambda d, f: calls.append((d, f)) or True),
        coarse_parts=[{"kind": "gear", "part": "Helmet", "key": "k", "pick": ["x"], "passes": 0}])
    assert inner.Search.gear_visit_round(fake, 5.0, True) is True
    assert calls == [(5.0, True)] and fake.coarse_parts[0]["visited"]


def test_not_finished_rows_read_plainly(search):
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    coarse_fill.unreached_notes(search)
    texts = [unfinished.describe(r) for r in unfinished.rows(search.build)]
    support = next(t for t in texts if t.startswith("Fine pass, Sandblast's group."))
    assert "keeps the coarse pass's pick (A, B, C, D, E)" in support
    assert "would have tried every legal support in each socket" in support and support.endswith("Continue can finish it.")


def test_a_slot_the_budget_cant_fill_gets_a_bare_base_now(search):
    search.budget = False  # (POE2T33860: no rare within the budget left)
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    assert ("bare", None, True) in search.calls  # (its short list, no per-slot reweigh)
    assert row["filled"]["gear"] == ["Helmet"] and search.gear.bare_short == []  # (not the end-of-run net)
    assert coarse_fill.safety_net_notes(search, []) == []


def test_groups_with_no_pick_are_not_reported_filled(search):
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    assert row["filled"]["supports"] == {"1": ["A", "B", "C", "D", "E"]}


def test_picks_kept_by_a_cut_are_counted(search, monkeypatch):
    from builder.search.inner import OutOfTime

    def cut(deadline=None):  # (POE2T33861: the hard stop cut light_fill after it had put picks in)
        search.build.gems[1] += ["A", "B"]
        raise OutOfTime()

    def kept_stop(search_, end, phase, fn, *args):
        try:
            return search_.step(phase, fn, *args), False
        except OutOfTime:
            return None, True

    search.gems.options = ()  # (the batch has nothing: light_fill's picks alone)
    monkeypatch.setattr(search.gems, "light_fill", cut)
    monkeypatch.setattr(inner, "kept_stop", kept_stop)
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    assert row["filled"]["supports"] == {"1": ["A", "B"]} and row["after"]["sockets"] == 3
    assert any(p["part"] == "Sandblast's group" and p["pick"] == ["A", "B"] for p in search.coarse_parts)


def test_passives_go_through_the_search_s_tree_grow_not_the_quick_fill(search, monkeypatch):
    left = [10]
    grown = []
    search.tree = types.SimpleNamespace(points_left=lambda: left[0],
                                        grow=lambda deadline: grown.append(deadline) or left.__setitem__(0, 4) or True)
    monkeypatch.setattr(inner, "quick_fill_round", lambda *a, **k: pytest.fail("the quick fill burns the fine pass's points"))
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    assert grown and row["filled"]["passives"] == 6
    assert any(p["kind"] == "passives" and p["pick"] == ["6 passive point(s) grown"] for p in search.coarse_parts)


def test_a_part_tried_and_left_open_isnt_tried_again_until_it_changes(search, monkeypatch):
    calls = []
    search.gems.options = ()  # (no legal support for the batch either)
    monkeypatch.setattr(search.gems, "light_fill", lambda deadline=None: calls.append(1) or {})  # (keeps nothing)
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="x", raw="x")
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    assert len(calls) == 1 and any(k.startswith("s:1:") for k in search.coarse_tried)
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)  # (the same state: skipped)
    assert len(calls) == 1 and row["before"]["sockets"] == 5 and not row["whole"]
    saved = coarse_fill.state(search)  # (the tried keys travel with the line)
    other = FakeSearch()
    coarse_fill.load(other, saved)
    assert other.coarse_tried == search.coarse_tried and all(p["kind"] != "_tried" for p in other.coarse_parts)
    search.build.gems[1].append("X")  # (the group changed: tried again)
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    assert len(calls) == 2


def test_a_step_cut_by_its_window_isnt_marked_tried(search, monkeypatch):
    def slow(deadline=None):
        coarse_fill.clock.now  # noqa: B018
        return {}

    monkeypatch.setattr(search.gems, "light_fill", slow)
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="x", raw="x")
    monkeypatch.setattr(coarse_fill, "_run_step", lambda s, name, end, found, rows: None)
    t = [0.0]
    monkeypatch.setattr(coarse_fill.clock, "now", lambda: t.__setitem__(0, t[0] + 60.0) or t[0])
    coarse_fill.coarse_pass(search, 100.0)
    assert not getattr(search, "coarse_tried", set())


def test_batch_puts_a_side_group_s_set_in_one_commit_with_no_family_clash(search, monkeypatch):
    monkeypatch.setattr(coarse_fill, "CHEAP_PICKS", False)
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="x", raw="x")
    search.gems.options = ("A", "F", "B", "C", "D", "E")  # (F shares A's family: skipped)
    done = coarse_fill.batch_side(search, coarse_fill.clock.now() + 100.0)
    assert done == {1: ["A", "B", "C", "D", "E"]}
    assert [c for c in search.calls if c[0] == "commit"][-1] == ("commit", ("Sandblast", "A", "B", "C", "D", "E"))
    assert len([c for c in search.calls if c[0] == "commit"]) == 6  # (ROLES16: + the baseline commit)


def test_batch_drops_the_last_pick_while_a_shortfall_grows(search):
    # (a shortfall grows while E is in the set: E comes off, the four others stay)
    search.gems.shorts = lambda build: {"Spirit": 5.0} if "E" in build.gems[1] else {}
    done = coarse_fill.batch_side(search, coarse_fill.clock.now() + 100.0)
    assert done == {1: ["A", "B", "C", "D"]} and search.build.gems[1] == ["Sandblast", "A", "B", "C", "D"]


def test_batch_keeps_nothing_when_every_set_costs_too_much(search):
    def commit(index, names, group=None, resolve=True):
        search.build.gems[index] = list(names)
        search.build.score = 1.0 - 0.05 * (len(names) - 1)  # (each pick -5%: past BATCH_SLACK)

    search.gems.commit = commit
    assert coarse_fill.batch_side(search, coarse_fill.clock.now() + 100.0) == {}
    assert search.build.gems[1] == ["Sandblast"] and search.build.score == 1.0


def test_batch_leaves_the_main_group_to_light_fill(search):
    search.build.gems[2] = ["Main", "S1"]  # (the main group open too)
    done = coarse_fill.batch_side(search, coarse_fill.clock.now() + 100.0)
    assert set(done) == {1} and search.build.gems[2] == ["Main", "S1"]


def _priced(search, budget, prices, spend_of=None):
    search.gems.ctx = types.SimpleNamespace(budget=budget, gem_price=lambda n: (prices.get(n, 0.0), None))
    search.build.spent = (spend_of or (lambda: sum(prices.get(n, 0.0) for g in search.build.gems.values() for n in g)))


def test_batch_set_never_overspends_together(search):
    # (AUDIT106 A67-465) each of A, B, C costs 2 of a 5 budget: affordable alone, not all three together. The set
    # trades down to the free ones after the first two priced picks
    _priced(search, 5.0, {"A": 2.0, "B": 2.0, "C": 2.0})
    done = coarse_fill.batch_side(search, coarse_fill.clock.now() + 100.0)
    assert done == {1: ["A", "B", "D", "E", "F"]} or done == {1: ["A", "B", "D", "E"]}
    assert search.build.spent() <= 5.0 + 1e-9


def test_batch_commit_over_budget_is_not_kept(search):
    # (the prices the set was chosen on said it fit, but the build's spend after the commit is over: guard)
    _priced(search, 5.0, {}, spend_of=lambda: 9.0 if len(search.build.gems[1]) > 1 else 1.0)
    assert coarse_fill.batch_side(search, coarse_fill.clock.now() + 100.0) == {}
    assert search.build.gems[1] == ["Sandblast"]


def test_batch_over_budget_already_may_not_grow_the_spend(search):
    # (a build over budget before the set: the set may not add to the spend; free picks still go in)
    _priced(search, 1.0, {"A": 2.0, "B": 0.5}, spend_of=lambda: 3.0 + sum(
        {"A": 2.0, "B": 0.5}.get(n, 0.0) for n in search.build.gems[1]))
    done = coarse_fill.batch_side(search, coarse_fill.clock.now() + 100.0)
    assert done and not {"A", "B"} & set(done[1])


def test_gear_visit_record_reads_the_exact_set_when_gear_has_it(search, monkeypatch):
    from builder.search import gear as gear_module

    monkeypatch.setattr(gear_module, "slot_order_on", lambda: True)  # (unreadable from the resume slot alone)
    slots = ["Weapon 1", "Helmet", "Gloves"]
    search.coarse_parts = [{"kind": "gear", "part": s, "key": "k", "pick": ["x"], "passes": 0} for s in slots]
    assert coarse_fill.mark_gear_round(search, slots, None, None, True, exact={"Gloves", "Weapon 1"}) == [
        "Weapon 1", "Gloves"]
    assert [p["part"] for p in search.coarse_parts if p.get("visited")] == ["Weapon 1", "Gloves"]


def test_gear_visit_round_passes_the_gear_s_own_set(monkeypatch):
    seen = {}

    def round_(d, f):
        fake.gear.last_round_visited = {"Helmet"}
        return False

    fake = types.SimpleNamespace(gear=types.SimpleNamespace(resume=None, slots=["Helmet", "Gloves"], gear_round=round_,
                                                            last_round_visited={"stale"}),
                                 coarse_parts=[])
    monkeypatch.setattr(coarse_fill, "mark_gear_round",
                        lambda s, slots, b, a, cut, exact=None: seen.update(exact=exact, cut=cut) or [])
    inner.Search.gear_visit_round(fake, 5.0, True)
    assert seen == {"exact": {"Helmet"}, "cut": False}


def _cost_cut_by(search, cut_of):
    """build.main_cost_cut follows the side group's gems (as Assumptions.publish_cost_cut refreshes it each pass)."""
    def commit(index, names, group=None, resolve=True):
        search.build.gems[index] = list(names)
        search.build.main_cost_cut = cut_of(search.build.gems[1])

    search.gems.commit = commit
    search.build.main_cost_cut = cut_of(search.build.gems[1])


def test_batch_set_may_not_slow_the_main_s_paid_pace(search):
    # (POE2T33868) E makes the side skill cost so much that the main's pools can't pay it: E comes off
    _cost_cut_by(search, lambda gems: 0.0 if "E" in gems else 1.0)
    done = coarse_fill.batch_side(search, coarse_fill.clock.now() + 100.0)
    assert done == {1: ["A", "B", "C", "D"]} and search.build.gems[1] == ["Sandblast", "A", "B", "C", "D"]


def test_shed_takes_side_supports_off_when_they_starve_the_main(search):
    # (POE2T33868: a later step moved the Mana sources; the side set now holds the main at x0)
    search.build.gems[1] = ["Sandblast", "A", "B"]
    _cost_cut_by(search, lambda gems: 0.0 if len(gems) > 1 else 1.0)
    search.build.score = 0.5

    def commit(index, names, group=None, resolve=True):
        search.build.gems[index] = list(names)
        search.build.main_cost_cut = 0.0 if len(names) > 1 else 1.0
        search.build.score = 0.5 if len(names) > 1 else 2.0

    search.gems.commit = commit
    shed = coarse_fill.shed_side(search, coarse_fill.clock.now() + 100.0)
    assert shed and shed[0]["removed"] == ["A", "B"] and search.build.gems[1] == ["Sandblast"]
    lines = coarse_fill.safety_net_notes(search, [])
    assert any("Side supports taken off" in line and "A, B" in line for line in lines)


def test_shed_keeps_side_supports_when_taking_them_off_loses(search):
    search.build.gems[1] = ["Sandblast", "A"]
    search.build.main_cost_cut = 0.5

    def commit(index, names, group=None, resolve=True):
        search.build.gems[index] = list(names)
        search.build.score = 1.0 if len(names) > 1 else 0.9  # (the main's cut comes from elsewhere: no gain off)

    search.gems.commit = commit
    assert coarse_fill.shed_side(search, coarse_fill.clock.now() + 100.0) == []
    assert search.build.gems[1] == ["Sandblast", "A"] and search.build.score == 1.0


def test_shed_does_nothing_when_the_main_is_paid(search):
    search.build.gems[1] = ["Sandblast", "A"]
    search.build.main_cost_cut = 1.0
    assert coarse_fill.shed_side(search, coarse_fill.clock.now() + 100.0) == []
    assert not [c for c in search.calls if c[0] == "commit"]


# (the manager 19 Dec 04:58: a cheap, complete first sweep; refill at once; where the seconds go) ---------------------

def test_sweep_fills_the_main_group_from_one_what_if_read(search):
    search.build.gems[2] = ["Main", "S1"]  # (the main group: 4 open)
    search.build.gems[1] = ["Sandblast", "A", "B", "C", "D", "E"]  # (the side group full)
    reads = []
    gain = {"A": 0.1, "B": 0.5, "C": 0.3, "D": 0.0, "E": 0.2, "F": 0.4}

    def gem_deltas(cases):
        reads.append(len(cases))
        return [(1.0 + gain[c["gem"]], {}) for c in cases]

    search.build.gem_deltas = gem_deltas
    done = coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0)
    assert len(reads) == 1  # (one what-if read for the group, not one a socket)
    assert done == {2: ["B", "F", "C", "E"]}  # (best first; A shares F's family, so F's higher read wins it)
    assert [c for c in search.calls if c[0] == "commit"][-1] == ("commit", ("Main", "S1", "B", "F", "C", "E"))


def test_sweep_replaces_a_barred_pick_with_the_next_in_the_order(search):
    # (C grows a shortfall: it is barred and F... shares A's family, so the set ends A, B, D, E and the open socket is
    # named with its reason)
    search.gems.shorts = lambda build: {"Spirit": 5.0} if "C" in build.gems[1] else {}
    done = coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0)
    assert done == {1: ["A", "B", "D", "E"]}
    assert "Spirit" in search.sweep_open[1]


def test_refill_after_a_step_fills_what_it_opened(search, monkeypatch):
    monkeypatch.setattr(coarse_fill, "on", lambda: True)
    search.build.equipped["Helmet"] = types.SimpleNamespace(name="x", raw="x")
    got = coarse_fill.refill(search, "tree")
    assert got == {1: ["A", "B", "C", "D", "E"]} and search.coarse_refills == 5
    search.build.gems[1] = ["Sandblast"]
    assert coarse_fill.refill(search, "gear (coarse)") == {}  # (inside the coarse pass: no refill)
    search._coarse_busy = True
    assert coarse_fill.refill(search, "tree") == {}


def test_refill_needs_the_switch(search, monkeypatch):
    monkeypatch.setattr(coarse_fill, "on", lambda: False)
    assert coarse_fill.refill(search, "tree") == {} and search.build.gems[1] == ["Sandblast"]


def test_pass_row_says_where_its_seconds_went(search):
    row = coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    assert set(row["steps"]) >= {"sweep", "gear"} and all(v >= 0 for v in row["steps"].values())


def test_sweep_skips_a_culprit_at_the_top_of_the_ranking(search):
    # (POE2T33892: the what-if's top pick makes the main's costs unpayable; the old shrink-from-the-end kept nothing)
    search.gems.shorts = lambda build: {"Skill costs": 1.0} if "A" in build.gems[1] else {}
    done = coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0)
    assert done == {1: ["B", "C", "D", "E", "F"]}  # (A barred; F, A's family, free again)


def test_sweep_does_not_redo_a_group_it_swept_as_it_stands(search):
    search.gems.options = ()
    coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0)
    search.gems.options = ("A",)
    assert coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0) == {}  # (same gems: skipped)


def test_sweep_lets_an_already_short_floor_grow_but_never_a_game_limit(search):
    # (POE2T33893) a request floor already short may grow while the score doesn't fall; a game limit never; a floor that
    # wasn't short may not become short
    def deficits(build):
        out = {"Survives the boss's Fire hit": 1.0 + 0.1 * ("A" in build.gems[1])}
        if "B" in build.gems[1]:
            out["Skill costs"] = 1.0
        if "C" in build.gems[1]:
            out["Fire resistance"] = 0.2
        return out

    search.gems.shorts = deficits
    kinds = {"Survives the boss's Fire hit": False, "Skill costs": True, "Fire resistance": False}
    search.build.objective = types.SimpleNamespace(
        deficits=lambda stats: [(k, v, kinds[k]) for k, v in deficits(search.build).items()])
    search.build.stats = {}
    done = coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0)
    assert "A" in done[1] and "B" not in done[1] and "C" not in done[1]


def test_a_step_that_fills_moves_the_hard_stop_boundary(search):
    # (POE2T33894: the next step's hard stop put the build back to before the sweep)
    marks = []
    search.checkpoint = lambda: marks.append(list(search.build.gems[1]))
    coarse_fill.coarse_pass(search, coarse_fill.clock.now() + 100.0)
    assert ["Sandblast", "A", "B", "C", "D", "E"] in marks


def test_the_swept_groups_travel_with_the_line(search):
    # (POE2T33895) the next task doesn't re-sweep a group swept as it stands
    search.gems.options = ()
    coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0)
    other = FakeSearch()
    coarse_fill.load(other, coarse_fill.state(search))
    assert other.coarse_swept == search.coarse_swept and all(p["kind"] != "_swept" for p in other.coarse_parts)
    other.gems.options = ("A",)
    assert coarse_fill.sweep(other, coarse_fill.clock.now() + 100.0) == {}


# (ROLES16 for SEARCHB37, the manager 19 Dec 17:57; THE USER: "why is mana cost lowering the overall score? there's no
# way a support that adds 20% damage to an ability but increases the skill cost 120% is a net loss for DPS") ---------

def _resettled(search, per_pick=0.0, stale=0.55):
    """The build's score as a group's turn begins was read on another settle: any commit (the group's own gems back
    included) reads `stale` lower, plus `per_pick` a support (POE2T34859: a no-change commit of Sword Slash's group read
    -0.5499)."""
    base = search.build.score

    def commit(index, names, group=None, resolve=True):
        search.calls.append(("commit", tuple(names)))
        search.build.gems[index] = list(names)
        search.build.score = base - stale + per_pick * (len(search.build.gems[1]) - 1)

    search.gems.commit = commit


def test_sweep_compares_each_pick_with_a_no_change_commit_of_its_group(search):
    _resettled(search)
    done = coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",))
    assert done == {1: ["A", "B", "C", "D", "E"]}  # (each pick reads 0.0 against the group put back the same way)
    assert ("commit", ("Sandblast",)) in search.calls  # (the baseline: the group's own gems, committed)


def test_without_the_baseline_commit_every_pick_reads_the_settle_gap(search, monkeypatch):
    monkeypatch.setattr(coarse_fill, "BASELINE_COMMIT", False)
    _resettled(search)
    assert coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",)) == {}  # (the old bug: all refused)


def test_a_support_worth_more_dps_than_its_cost_is_kept_though_it_cuts_the_main_s_pace(search):
    # +20% more damage, +120% cost: the main's pools now pay 90% of its uses, so the score reads 1.2 x 0.9 = 1.08 of
    # before. The score already holds the cost cut, so the pace check doesn't veto it a second time
    def commit(index, names, group=None, resolve=True):
        search.build.gems[index] = list(names)
        dear = "A" in search.build.gems[1]
        search.build.main_cost_cut = 0.9 if dear else 1.0
        search.build.score = 1.08 if dear else 1.0

    search.gems.commit = commit
    search.build.main_cost_cut = 1.0
    done = coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",))
    assert done[1][0] == "A" and "A" in search.build.gems[1]


def test_a_pick_that_cuts_the_pace_and_lowers_the_score_is_still_refused(search):
    # (within BATCH_SLACK, so only the pace check stops it)
    def commit(index, names, group=None, resolve=True):
        search.build.gems[index] = list(names)
        dear = "A" in search.build.gems[1]
        search.build.main_cost_cut = 0.9 if dear else 1.0
        search.build.score = 0.995 if dear else 1.0

    search.gems.commit = commit
    search.build.main_cost_cut = 1.0
    done = coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",))
    assert "A" not in done.get(1, []) and "A" not in search.build.gems[1]


def test_with_the_old_pace_rule_the_paying_support_is_refused(search, monkeypatch):
    monkeypatch.setattr(coarse_fill, "PACE_ONLY_WHEN_LOWER", False)

    def commit(index, names, group=None, resolve=True):
        search.build.gems[index] = list(names)
        dear = "A" in search.build.gems[1]
        search.build.main_cost_cut = 0.9 if dear else 1.0
        search.build.score = 1.08 if dear else 1.0

    search.gems.commit = commit
    search.build.main_cost_cut = 1.0
    assert "A" not in coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",)).get(1, [])


def test_shed_reads_its_baseline_on_a_no_change_commit(search):
    # (the shed's "score doesn't fall" read against a stale score would take supports off for the settle gap alone)
    search.build.gems[1] = ["Sandblast", "A"]
    search.build.main_cost_cut = 0.5
    search.build.score = 2.0  # (stale: any commit reads 1.0 with A, 0.9 without)

    def commit(index, names, group=None, resolve=True):
        search.build.gems[index] = list(names)
        search.build.score = 1.0 if len(names) > 1 else 0.9

    search.gems.commit = commit
    assert coarse_fill.shed_side(search, coarse_fill.clock.now() + 100.0) == []
    assert search.build.gems[1] == ["Sandblast", "A"]


def test_the_main_group_s_ranking_puts_the_build_back(search):
    # (ROLES16: build.gem_deltas settles its trials another way; rank_state / put_incumbent around it, as role_ranked)
    seen = []
    search.build.gem_deltas = lambda moves: [(float(-n), {}) for n, _ in enumerate(moves)]
    search.gems.rank_state = lambda: seen.append("saved") or {"snap": 1}
    search.gems.put_incumbent = lambda saved: seen.append(("back", saved["snap"]))
    order = coarse_fill._ranked(search, {"index": 2}, "main", ["Main"], ["A", "B"])
    assert order == ["A", "B"] and seen == ["saved", ("back", 1)]


def test_a_group_the_window_cut_is_swept_again_later(search, monkeypatch):
    monkeypatch.setattr(coarse_fill, "CHEAP_PICKS", False)
    # (POE2T35015: the main group's refill window ended after one refused pick; marked swept, it was never tried again)
    t = [0.0]
    monkeypatch.setattr(coarse_fill.clock, "now", lambda: t[0])

    def commit(index, names, group=None, resolve=True):
        search.build.gems[index] = list(names)
        t[0] += 6.0  # (a slow commit: the window ends after the baseline and one pick)

    search.gems.commit = commit
    first = coarse_fill.sweep(search, 10.0, ("side",))
    assert first == {1: ["A"]} and search.build.gems[1] == ["Sandblast", "A"]
    t[0] = 100.0
    again = coarse_fill.sweep(search, 1000.0, ("side",))
    assert again == {1: ["B", "C", "D", "E"]}  # (came back to the open sockets once there was time)


def test_a_group_swept_to_the_end_of_its_order_stays_swept(search, monkeypatch):
    monkeypatch.setattr(coarse_fill, "CHEAP_PICKS", False)
    search.gems.options = ("A",)
    assert coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",)) == {1: ["A"]}
    assert coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",)) == {}
    assert len([c for c in search.calls if c[0] == "commit"]) == 2  # (baseline + A; nothing redone)


def test_the_main_ranking_is_read_once_per_gem_state(search):
    # (POE2T35018: the main group was ranked three times in one task, 2-16 s each, and never committed)
    reads = []
    search.build.gem_deltas = lambda moves: reads.append(1) or [(float(-n), {}) for n, _ in enumerate(moves)]
    group = {"index": 2}
    assert coarse_fill._ranked(search, group, "main", ["Main"], ["A", "B"]) == ["A", "B"]
    assert coarse_fill._ranked(search, group, "main", ["Main"], ["A", "B"]) == ["A", "B"]
    assert len(reads) == 1
    coarse_fill._ranked(search, group, "main", ["Main", "A"], ["B"])  # (a new gem state: read again)
    assert len(reads) == 2


def test_the_hard_stop_inside_a_ranking_is_not_swallowed(search):
    # (POE2T35018: OutOfTime is an Exception; the legal-order fallback took it and the sweep went on past the stop)
    from builder.search.state import OutOfTime

    def stopped(moves):
        raise OutOfTime()

    search.build.gem_deltas = stopped
    with pytest.raises(OutOfTime):
        coarse_fill._ranked(search, {"index": 2}, "main", ["Main"], ["A", "B"])


# (SEARCHB37, POE2T35017 / 35018 / 35020: a resolve per pick cost ~10-25 s on run1fixed: CHEAP_PICKS) -------------------

def _two_routes(search, resolved_gap=0.0, resolved_of=None):
    """Cheap commits (resolve=False) read the score one way; a resolved commit reads it `resolved_gap` lower, or by
    `resolved_of(gems)`."""
    def commit(index, names, group=None, resolve=True):
        search.calls.append(("commit", tuple(names), resolve))
        search.build.gems[index] = list(names)
        n = len(search.build.gems[1]) - 1
        if resolve:
            search.build.score = resolved_of(search.build.gems[1]) if resolved_of else 1.0 - resolved_gap
        else:
            search.build.score = 1.0 + 0.0 * n

    search.gems.commit = commit


def test_cheap_picks_resolve_once_at_the_group_s_end(search):
    _two_routes(search)
    done = coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",))
    assert done == {1: ["A", "B", "C", "D", "E"]}
    resolves = [c for c in search.calls if c[0] == "commit" and c[2]]
    assert resolves == [("commit", ("Sandblast",), True), ("commit", ("Sandblast", "A", "B", "C", "D", "E"), True)]


def test_a_cheap_set_that_reads_lower_resolved_sheds_its_last_picks(search):
    # (resolved: the set with E reads 2% under the baseline; without E it holds)
    _two_routes(search, resolved_of=lambda gems: 0.98 if "E" in gems else 1.0)
    done = coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",))
    assert done == {1: ["A", "B", "C", "D"]} and search.build.gems[1] == ["Sandblast", "A", "B", "C", "D"]


def test_a_cheap_set_that_never_holds_resolved_leaves_the_group_as_it_was(search):
    _two_routes(search, resolved_of=lambda gems: 0.5 if len(gems) > 1 else 1.0)
    assert coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",)) == {}
    assert search.build.gems[1] == ["Sandblast"] and search.build.score == 1.0
    assert "resolved" in search.sweep_open[1]


def test_cheap_picks_switch_off_resolves_every_pick(search, monkeypatch):
    monkeypatch.setattr(coarse_fill, "CHEAP_PICKS", False)
    _two_routes(search)
    coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",))
    assert all(c[2] for c in search.calls if c[0] == "commit")


def test_the_supports_step_sweeps_outside_its_kept_stop(search, monkeypatch):
    # (POE2T35021: a set the sweep kept was put back by the step's kept_stop, which read the step's start on another settle)
    order = []
    monkeypatch.setattr(coarse_fill, "sweep", lambda search, end, kinds=None: order.append("sweep") or {})

    def kept_stop(search, end, phase, fn, *args):
        order.append(("kept_stop", phase))
        return None, True

    monkeypatch.setattr(inner, "kept_stop", kept_stop)
    coarse_fill._supports(search, coarse_fill.clock.now() + 100.0, [], True)
    assert order == ["sweep", ("kept_stop", "supports (coarse)")]


# (the manager 19 Dec 18:50, row 1: SEARCHB37's POE2T35023: on the cheap route Atziri's Impatience read +0.54 with nothing
# grown; only the resolve shows it makes the main unpayable, and shedding from the END sank the whole set) -------------

def test_a_culprit_at_the_front_of_a_cheap_set_is_found_and_dropped_alone(search):
    _two_routes(search, resolved_of=lambda gems: -1e6 if "A" in gems else 1.0)
    done = coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",))
    assert done == {1: ["B", "C", "D", "E"]} and search.build.gems[1] == ["Sandblast", "B", "C", "D", "E"]
    assert search.coarse_barred == {1: {"A"}}


def test_a_culprit_in_the_middle_is_found_by_bisection(search):
    _two_routes(search, resolved_of=lambda gems: 0.5 if "C" in gems else 1.0)
    done = coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",))
    assert done == {1: ["A", "B", "D", "E"]}
    resolves = [c for c in search.calls if c[0] == "commit" and c[2]]
    assert len(resolves) <= 1 + 1 + 3 + 1  # (baseline, the set, ~log2(5) prefixes, the set without C)


def test_a_barred_culprit_is_not_picked_again_by_a_later_sweep(search):
    _two_routes(search, resolved_of=lambda gems: -1e6 if "A" in gems else 1.0)
    coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",))
    search.build.gems[1] = ["Sandblast"]  # (a later step emptied the group)
    search.calls.clear()
    coarse_fill.sweep(search, coarse_fill.clock.now() + 100.0, ("side",))
    assert not any(c[0] == "commit" and "A" in c[1] for c in search.calls)
