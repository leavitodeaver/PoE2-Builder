"""FINALIZE1 (BUILDTEST7 F2, 11 Dec): a delivered build never keeps unspent passive points for want of a step. When
SEARCHT1's tree pass reserves no time, run.py's plan reserves finalize's point spend (inner.spend_points_seconds), finalize
spends the points first (inner.spend_points_round, Tree.grow via tree_pass_round), and points still unspent at delivery
are a "Not finished" row (inner.spent_points_row) that the relaxations read. POE2_SEARCH_SPEND_POINTS=0: the old code.
Pure."""
import inspect
from types import SimpleNamespace

import pytest

from builder.search import inner, unfinished
from builder.search import run as run_module


@pytest.fixture(autouse=True)
def _defaults(monkeypatch):
    monkeypatch.delenv("POE2_SEARCH_SPEND_POINTS", raising=False)
    monkeypatch.delenv("POE2_SEARCH_FINALIZE_TREE", raising=False)  # (OFF by default since SEARCH73's launch flip)


def test_the_spend_reserve_sizes_and_switches(monkeypatch):
    assert inner.spend_points_seconds(300) == 30.0  # (bt3's run: 10% of it)
    assert inner.spend_points_seconds(60) == inner.SPEND_POINTS_MIN  # (a short run still gets its minimum)
    assert inner.spend_points_seconds(3600) == inner.SPEND_POINTS_MAX
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TREE", "1")  # (the tree pass spends them itself: no second reserve)
    assert inner.spend_points_seconds(600) == 0.0
    assert inner.spend_points_seconds(60) == inner.SPEND_POINTS_MIN  # (but its 60 s run gets no tree pass: 12 s < 15)
    monkeypatch.setenv("POE2_SEARCH_FINALIZE_TREE", "0")
    monkeypatch.setenv("POE2_SEARCH_SPEND_POINTS", "0")
    assert inner.spend_points_seconds(300) == 0.0


def _plan(monkeypatch, seconds, spend):
    monkeypatch.setenv("POE2_SEARCH_SPEND_POINTS", "1" if spend else "0")
    r = SimpleNamespace(seconds=seconds, request=None, workers=1, remaining=lambda: seconds)
    _, finalize = run_module.Run.plan(r, 6)
    return r, finalize


def test_the_plan_takes_the_spend_from_the_search_not_the_polish(monkeypatch):
    """The reserve comes out of the search's time (THE USER's time rule: the run ends near the seconds asked) and leaves
    the polish's own share (execute's `base`) as it was."""
    monkeypatch.setenv("POE2_SEARCH_REQUIRED_TAIL", "0")  # (FINALIZE5: the required tail's reserve off)
    on, f_on = _plan(monkeypatch, 300.0, True)
    off, f_off = _plan(monkeypatch, 300.0, False)
    assert on.spend_seconds == 30.0 and off.spend_seconds == 0.0
    assert f_on - f_off == pytest.approx(30.0)
    base = lambda r, f: (f - r.regrow_seconds - r.complement_seconds - r.tail_seconds - r.tree_pass_seconds
                         - r.spend_seconds)
    assert base(on, f_on) == pytest.approx(base(off, f_off))


def test_execute_hands_the_spend_to_finalize_task():
    src = inspect.getsource(run_module.Run.execute)
    assert '**({"spend": spend, "spend_fit": spend_fit} if spend > 0 else {})' in src
    # (the polish's window and the work clock's count take only the part that fits; the points get the whole window)
    assert "- tree_pass - spend_fit)" in src and "tree_pass + spend_fit" in src
    assert "spend = 0.0 if quick else spend_planned" in src  # (POE2T20704: an overrun search left the spend 0 s)
    assert "spend" in inspect.signature(inner.finalize_task).parameters


def test_finalize_spends_first_and_gives_the_unused_window_to_the_polish():
    src = inspect.getsource(inner.finalize_task)
    spend_at, polish_at = src.index("spend_points_round(search, spend, trace, borrow="), src.index("search.run(deadline")
    assert spend_at < src.index('"supports", search.gems.optimize_supports') < polish_at
    assert "deadline += spend if spend_fit is None else min(spend, spend_fit)" in src
    assert src.index("spent_points_row(search)") < src.index('"unfinished": unfinished.rows(build)')


class _Build:
    def __init__(self):
        self.score = 1.0


class _Tree:
    def __init__(self, left, spend_to=0, gain=0.5):
        self.left, self.spend_to, self.gain, self.calls = left, spend_to, gain, 0
        self.reclaim_rows = []

    def points_left(self):
        return self.left

    def quick_fill(self, deadline, rank=40):  # (FINALIZE4: the greedy fill spends nothing here: grow's tests as before)
        return 0


def _search(tree):
    build = _Build()

    def grow(deadline):
        tree.calls += 1
        if tree.left > tree.spend_to:
            tree.left = tree.spend_to
            build.score += tree.gain
            return True
        return False

    tree.grow = grow
    s = SimpleNamespace(build=build, tree=tree, weigh_uptimes=lambda: None)

    def step(phase, fn, *args):
        before = build.score
        fn(*args)
        return build.score > before + 1e-6

    s.step = step
    return s


def test_nothing_to_spend_uses_no_time_and_writes_no_row():
    s, trace = _search(_Tree(0)), []
    assert inner.spend_points_round(s, 30.0, trace) == 0.0
    assert s.tree.calls == 0 and trace == []
    assert inner.spent_points_row(s) is None and unfinished.rows(s) == []


def test_unspent_points_are_spent_and_leave_no_row():
    s, trace = _search(_Tree(110)), []
    inner.spend_points_round(s, 30.0, trace)
    assert s.tree.left == 0 and s.tree.calls >= 1
    # (FINALIZE5, A67-180: grow first in its window; it spent every point, so no closer row)
    assert len(trace) == 1 and trace[0][0].startswith("unspent points (") and "points left 110 -> 0" in trace[0][0]
    assert inner.spent_points_row(s) is None


def test_points_left_after_the_spend_are_a_not_finished_row_with_why(monkeypatch):
    s, trace = _search(_Tree(110, spend_to=3, gain=0.0)), []  # (grow stops early: nothing gains)
    inner.spend_points_round(s, 30.0, trace)
    row = inner.spent_points_row(s)
    assert row["step"] == "passive tree" and row["detail"].startswith("3 passive points unspent: no passive within reach")
    assert "3 passive points unspent" in unfinished.describe(row)
    s.points_stop = "time"
    assert "time ran out" in inner.spent_points_row(s)["detail"]
    assert len(unfinished.rows(s)) == 1  # (one row per step and part)
    s2 = _search(_Tree(1))  # (no spend ran at all: a short run's retry)
    assert inner.spent_points_row(s2)["detail"] == ("1 passive point unspent: finalize had no time left to spend them; "
                                                    "allocate them in game, or Continue")
    monkeypatch.setenv("POE2_SEARCH_SPEND_POINTS", "0")
    s3 = _search(_Tree(5))
    assert inner.spent_points_row(s3) is None


def test_the_relaxation_names_unspent_points_first():
    failing = [{"label": "Energy shield", "requested": "≥ 3,000", "delivered": "820"}]
    rows = [{"step": "passive tree", "part": "the main tree",
             "detail": "110 passive points unspent: time ran out while finalize was spending them; allocate them"},
            {"step": "gear round", "part": "Weapon 2 and the slots after it"}]
    hint = run_module.relaxations(failing, rows)[0]
    assert hint.startswith("lower the energy shield floor to 820")
    assert "but 110 passive points unspent (see Not finished)" in hint and "gear round didn't finish either" in hint
    assert run_module.relaxations(failing, rows[1:])[0].endswith(
        "; the gear round didn't finish (see Not finished), so Continue or a longer search can raise it")


# (FINALIZE1 item 2; BUILDTEST5's bt28) a named main the involvement check fails is the result's FIRST note

def _bt28_final():
    return {"dps": 2188.9, "main_dps": 0.708,
            "involvement": {"share": 0.0003, "required": 0.5, "main": "Tempest Bell", "sources": [
                {"name": "Quarterstaff Strike", "dps": 2060.0, "share": 0.941, "involved": 0.0,
                 "why": "deals its damage on its own"},
                {"name": "Tempest Bell", "dps": 0.7, "share": 0.0003, "involved": 1.0, "why": "the main skill's own"}]}}


def test_a_failed_involvement_check_is_a_warning_naming_the_real_sources():
    from builder.search import involvement

    final = _bt28_final()
    failing = [involvement.check_row("Tempest Bell", final["involvement"])]
    assert failing[0]["ok"] is False
    note = run_module.named_main_short("Tempest Bell", failing, final)
    # (MAINRULE1: rewritten from the 9 Dec "involved in only 0.0%" wording) the bar and the skill that sets it
    assert note.startswith("WARNING: you asked for Tempest Bell as the main skill, but Tempest Bell (1) does not "
                           "out-damage every skill you didn't name in the boss DPS above (2,189): Quarterstaff Strike, "
                           "a skill you didn't name, deals 2,060 of it")
    assert "fails the request" in note
    assert run_module.named_main_short(None, failing, final) is None  # (no main named)
    assert run_module.named_main_short("Tempest Bell", [], final) is None  # (the check passed)


def test_the_named_main_warning_goes_in_after_the_no_build_note_so_it_reads_first():
    src = inspect.getsource(run_module.Run)
    no_build = src.index('"No build that meets every requirement was found')
    first = src.index("self.notes.insert(0, named_zero or named_short)")
    assert no_build < first  # (inserted at 0 after it: the first note)
    assert "if source_note and not named_short:" in src  # (no second, overlapping WARNING)
    assert run_module.NAMED_MAIN_FIRST


# (FINALIZE1) unreserved Spirit: the persistent step in what the point spend leaves of the window, or a named row

class _SnapBuild(SimpleNamespace):
    """A build with snapshot / restore of its score and stats, and the hard-stop fields (Build.stop_at / stopped)."""

    def snapshot(self):
        return {"score": self.score, "stats": dict(getattr(self, "stats", {})),
                "equipped": dict(getattr(self, "equipped", {}))}

    def restore(self, snap):
        self.score, self.stats = snap["score"], dict(snap["stats"])
        if hasattr(self, "equipped"):
            self.equipped.clear()
            self.equipped.update(snap["equipped"])


def _stepper(build):
    def step(phase, fn, *args):
        before = build.score
        fn(*args)
        return build.score > before + 1e-6
    return step


def _spirit_search(unreserved, floor=0, gain=True):
    build = _SnapBuild(score=1.0, stats={"SpiritUnreserved": unreserved, "Spirit": 200}, stop_at=None, stopped=False)
    gems = SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(floors=SimpleNamespace(spare_spirit=floor))),
                           calls=0)

    def persistent_round(until=None):
        gems.calls += 1
        if gain and build.stats["SpiritUnreserved"] > 0:
            build.stats["SpiritUnreserved"] = 0
            build.score += 0.3
            return True
        return False

    gems.persistent_round = persistent_round
    s = SimpleNamespace(build=build, gems=gems, weigh_uptimes=lambda: None)
    s.step = _stepper(build)
    return s


def test_unreserved_spirit_gets_the_persistent_step_and_no_row():
    s, trace = _spirit_search(200), []
    inner.spend_spirit_round(s, 8.0, trace)
    assert s.gems.calls == 2 and s.spirit_stop == "no gain"  # (a round that added, then one that found nothing)
    assert s.build.stop_at is None and s.build.stopped is False
    assert trace[0][0] == "unspent spirit (200 -> 0 unreserved)"
    assert inner.spent_spirit_row(s, "ascendancy") is None


def test_spirit_within_the_spare_floor_is_left_alone():
    s, trace = _spirit_search(60, floor=100), []
    inner.spend_spirit_round(s, 8.0, trace)
    assert s.gems.calls == 0 and s.spirit_stop == "spent" and trace == []
    assert inner.spent_spirit_row(s, "ascendancy") is None


def test_spirit_left_with_no_try_is_named_only_when_the_pass_never_reached_persistent():
    s = _spirit_search(200)
    inner.spend_spirit_round(s, 0.5, [])  # (no time left in the window: nothing runs)
    assert s.gems.calls == 0
    row = inner.spent_spirit_row(s, "ascendancy")
    assert row["step"] == "spirit" and row["detail"].startswith("200 Spirit unreserved: the search's last pass stopped "
                                                                "before its persistent-skills step")
    s2 = _spirit_search(200)
    assert inner.spent_spirit_row(s2, None) is None  # (the line's pass finished: its persistent step ran)
    assert inner.spent_spirit_row(s2, "meta gems") is None  # (stopped after it)
    s2.spirit_stop = "time"
    assert "time ran out while finalize was trying" in inner.spent_spirit_row(s2, None)["detail"]


def test_a_persistent_round_past_the_window_is_stopped_and_put_back():
    """(POE2T20701: the persistent step took 57.6 s of a ~9 s window) the hard stop cuts a round past the window + grace;
    the build goes back to where the round started, the rounds kept before it stay, and the stop's flag doesn't leak."""
    from builder.search.state import OutOfTime

    s = _spirit_search(200)
    seen = {}

    def slow_round(until=None):
        assert until < s.build.stop_at  # (SEARCHB49: its trials end before the window does)
        seen["stop_at"] = s.build.stop_at
        s.build.score += 5.0  # (a half-made change the cut must undo)
        s.build.stopped = True
        raise OutOfTime()

    s.gems.persistent_round = slow_round
    trace = []
    inner.spend_spirit_round(s, 8.0, trace)
    assert seen["stop_at"] is not None and s.spirit_stop == "time"
    assert s.build.score == 1.0 and s.build.stop_at is None and s.build.stopped is False
    assert "time ran out while finalize was trying" in inner.spent_spirit_row(s, None)["detail"]


def test_before_persistent_is_the_pass_order():
    src = inspect.getsource(inner.Search.blocks)
    at = [src.index(f'("{phase}", ') for phase in inner.BEFORE_PERSISTENT]
    assert at == sorted(at) and at[-1] < src.index('("persistent", ')


def test_finalize_tries_spirit_after_the_points_in_the_same_window():
    src = inspect.getsource(inner.finalize_task)
    assert src.index("spend_points_round(search, spend, trace, borrow=") < src.index(
        "spend_spirit_round(search, window - clock.now(), trace)") < src.index("search.run(deadline")
    assert "spent_spirit_row(search, line_resume)" in src


# (FINALIZE1) allocated jewel sockets left empty: Jewels.fill in what is left of the window, or a named row

def _jewel_search(sockets, fills):
    equipped = {}
    build = _SnapBuild(score=1.0, equipped=equipped, stats={}, stop_at=None, stopped=False)

    def fill(socket, deadline, rebuild):
        if socket in fills:
            equipped[f"Jewel {socket}"] = "a jewel"
            build.score += 0.1
            return True
        return False

    jewels = SimpleNamespace(sockets=lambda: list(sockets), slot=lambda s: f"Jewel {s}", fill=fill)
    s = SimpleNamespace(build=build, jewels=jewels, weigh_uptimes=lambda: None)
    s.step = _stepper(build)
    return s


def test_empty_jewel_sockets_are_filled_and_the_rest_named():
    s, trace = _jewel_search([11, 22, 33], fills={11, 33}), []
    inner.spend_jewels_round(s, 10.0, trace)
    assert inner.empty_jewel_sockets(s) == [22] and trace[0][0] == "empty jewel sockets (2 of 3 filled)"
    row = inner.spent_jewels_row(s)
    assert row["detail"].startswith("1 allocated jewel socket empty: no jewel the search built or priced")
    s2 = _jewel_search([11], fills=set())
    inner.spend_jewels_round(s2, 0.5, [])  # (no time left in the window)
    assert "finalize had no time left to fill them" in inner.spent_jewels_row(s2)["detail"]
    s3 = _jewel_search([], fills=set())
    inner.spend_jewels_round(s3, 10.0, [])
    assert inner.spent_jewels_row(s3) is None


def test_finalize_fills_jewels_after_spirit_in_the_same_window():
    src = inspect.getsource(inner.finalize_task)
    assert src.index("spend_spirit_round(search, window - clock.now(), trace)") < src.index(
        "spend_jewels_round(search, window - clock.now(), trace)") < src.index("search.run(deadline")
    assert "spent_jewels_row(search)" in src


def test_a_cut_gear_round_with_no_flask_or_charm_says_their_slots_are_empty(monkeypatch):
    from builder.search.run import Run

    run = Run.__new__(Run)
    run.unfinished, run.should_cancel, run.request = [], (lambda: False), SimpleNamespace(focus=None)
    run.best = {"gear": {"empty": [], "resume": "Weapon 2"}}
    row = next(r for r in run.unfinished_rows({"flasks": []}) if r["step"] == "gear round")
    assert row["detail"].endswith("each kept the item it had; the flask and charm slots come after them and are empty")
    row = next(r for r in run.unfinished_rows({"flasks": [{"slot": "Flask 1"}]}) if r["step"] == "gear round")
    assert row["detail"].endswith("each kept the item it had")
    monkeypatch.setenv("POE2_SEARCH_SPEND_POINTS", "0")
    row = next(r for r in run.unfinished_rows({"flasks": []}) if r["step"] == "gear round")
    assert row["detail"].endswith("each kept the item it had")


def test_points_left_when_the_window_ends_borrow_from_the_polish(monkeypatch):
    """(POE2T20700: the 30 s window spent 93 of 114 points) points still unspent because the window ran out get up to
    SPEND_POINTS_POLISH_SHARE of the polish's window; spent, or stopped for no gain, borrow nothing."""
    calls = []

    def fake_round(search, seconds, trace, label="tree pass", weigh_first=True, room_end=None):  # (FINALIZE4: weigh_first; SEARCHB30: room_end)
        calls.append((round(seconds, 2), label))  # (FINALIZE4: the quick fill took a few microseconds first)
        search.tree.left = max(0, search.tree.left - 50)
        search.points_stop = "time"

    monkeypatch.setattr(inner, "tree_pass_round", fake_round)
    s = _search(_Tree(114))
    inner.spend_points_round(s, 30.0, [], borrow=18.0)
    assert calls == [(30.0, "unspent points"), (18.0, "unspent points, from the polish's time")]
    calls.clear()
    s = _search(_Tree(40))  # (all spent in the window: no borrow)
    inner.spend_points_round(s, 30.0, [], borrow=18.0)
    assert len(calls) == 1
    assert "borrow=SPEND_POINTS_POLISH_SHARE * polish_seconds" in inspect.getsource(inner.finalize_task)


# (FINALIZE1; BUILDTEST7 F3) a support-fill verdict read on other gear is retried by the late fill and never stated as the
# delivered build's reason

def _fill_gems():
    from builder.search.gems import Gems

    gems = Gems.__new__(Gems)
    group = {"index": 1, "enabled": True, "gems": [{"name": "Arc"}]}
    build = SimpleNamespace(equipped={"Boots": SimpleNamespace(raw="Rarity: Normal\nSimple Boots")}, score=1.0,
                            groups=lambda: [group], snapshot=lambda: {}, restore=lambda snap: None)
    gems.build, gems.fill_log, gems.calls = build, {}, []
    gems.fill_targets = lambda side=None: [(False, 1, "main")]
    gems.supports_group = lambda groups, meta, index=None: group
    gems.socket_use = lambda g, meta: (["Arc"], 1, 5)
    gems.count_rule = lambda n: None
    gems._fill_dead = lambda *a: False
    gems._fill_without_each = lambda *a: False

    def fill_sockets(index, meta, kind, entry, deadline):
        gems.calls.append(index)
        entry["tried"] = {"Elemental Focus": 0.175}
        entry["costs"] = {"Elemental Focus": ["Movement speed"]}
        return False

    gems._fill_sockets = fill_sockets
    return gems, build


def test_the_late_fill_retries_a_group_whose_gear_changed(monkeypatch):
    monkeypatch.setattr("builder.search.gems.fill_kinds", lambda: ("main",))
    gems, build = _fill_gems()
    gems.fill_open(1e18)
    assert gems.calls == [1]
    gems.fill_open(1e18, unseen=True)  # (same gear: seen, skipped as before)
    assert gems.calls == [1]
    build.equipped["Boots"] = SimpleNamespace(raw="Wanderlust")  # (finalize's filler boots, after the fill)
    assert gems.fill_stale(gems.fill_log[(1, ("Arc",))])
    gems.fill_open(1e18, unseen=True)
    assert gems.calls == [1, 1] and not gems.fill_stale(gems.fill_log[(1, ("Arc",))])
    monkeypatch.setenv("POE2_SEARCH_FILL_STALE", "0")  # (the old log: gems unchanged = seen)
    build.equipped["Boots"] = SimpleNamespace(raw="Birth of Fury")
    gems.fill_open(1e18, unseen=True)
    assert gems.calls == [1, 1]


def test_a_stale_verdict_is_never_the_open_sockets_reason(monkeypatch):
    monkeypatch.setattr("builder.search.gems.fill_kinds", lambda: ("main",))
    gems, build = _fill_gems()
    gems.fill_open(1e18)
    fresh = gems.open_sockets()[0]["reasons"]
    assert any("it costs: Movement speed" in r for r in fresh)  # (read on the gear it wears: stated)
    build.equipped["Boots"] = SimpleNamespace(raw="Wanderlust")
    stale = gems.open_sockets()[0]["reasons"]
    assert not any("it costs" in r for r in stale)
    assert stale == ["not tried as delivered: a later step changed the gear after the fill tried this group, and the "
                     "late fill didn't try it again (its time ran out, or it is off)"]


def test_a_stale_dead_support_verdict_is_not_stated_as_delivered(monkeypatch):
    """(FINALIZE3; AUDIT79 A67-147) the play guide's "X adds nothing (WARNING)" row rests on the fill's verdict: read on
    other gear (the filler boots came after), it says the support wasn't rechecked, never that it adds nothing."""
    gems, build = _fill_gems()
    build.objective, build.stats = SimpleNamespace(dps=lambda stats: 100.0), {}
    # (the group's one gem stands in for the support: dead_support_rows reads only names in the group)
    gems.fill_log[(1, ("Arc",))] = {"stamp": gems.fill_stamp(), "dead": {"Arc": {"tried": {"X": -0.1}}}}
    fresh = gems.dead_support_rows()
    assert len(fresh) == 1 and fresh[0]["label"].endswith("adds nothing (WARNING)")
    build.equipped["Boots"] = SimpleNamespace(raw="Wanderlust")
    stale = gems.dead_support_rows()
    assert len(stale) == 1 and "not rechecked as delivered" in stale[0]["label"]
    assert "adds nothing" not in stale[0]["label"] and "none of the" not in stale[0]["play"]
    monkeypatch.setenv("POE2_SEARCH_FILL_STALE", "0")  # (the old row)
    assert gems.dead_support_rows()[0]["label"].endswith("adds nothing (WARNING)")
