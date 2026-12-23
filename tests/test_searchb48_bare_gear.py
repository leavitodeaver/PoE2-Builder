"""SEARCHB48 row 4: a build that reaches the finish with empty or white gear slots gets one quick real item in each before
Spirit, jewels and the support sweep (POE2T37275: 10 plain white items delivered, 225 s spent on one support sweep)."""
import inspect
from types import SimpleNamespace

from builder.search import coarse_fill, inner


class _Build(SimpleNamespace):
    def snapshot(self):
        return {"score": self.score, "equipped": dict(self.equipped)}

    def restore(self, snap):
        self.score, self.equipped = snap["score"], dict(snap["equipped"])


def _search(monkeypatch, bare, fills):
    build = _Build(score=1.0, equipped={s: "white" for s in bare}, stats={}, stop_at=None, stopped=False)
    s = SimpleNamespace(build=build, weighed=0, asked=[], step=lambda phase, fn, *a: fn(*a))
    s.weigh_uptimes = lambda: setattr(s, "weighed", s.weighed + 1)
    s.settled = 0
    s.settle = lambda: setattr(s, "settled", s.settled + 1)
    monkeypatch.setattr(coarse_fill, "open_gear", lambda search: [k for k, v in build.equipped.items() if v == "white"])

    def quick(search, end, slots):
        s.asked.append((round(end - inner.clock.now()), list(slots)))
        done = [x for x in slots if x in fills]
        for slot in done:
            build.equipped[slot] = "rare"
            build.score += 1.0
        return done

    monkeypatch.setattr(coarse_fill, "quick_gear", quick)
    monkeypatch.setattr("builder.search.gear.shortfall_of", lambda build: 0.0)
    return s


def test_every_bare_slot_is_offered_a_real_item_and_the_trace_says_what_is_left(monkeypatch):
    s, trace = _search(monkeypatch, ["Weapon 1", "Helmet", "Ring 1"], {"Weapon 1", "Ring 1"}), []
    inner.bare_gear_round(s, 100.0, trace)
    assert s.asked == [(18, ["Weapon 1", "Helmet", "Ring 1"])]  # (BARE_GEAR_SECONDS a slot, not the whole room)
    assert trace[0][0].startswith("bare gear (3 slot(s) with no real item -> 1") and trace[0][1] == 3.0 and s.weighed == 1
    assert s.settled == 1  # (SEARCHB49, POE2T37390: else the next step's first trial is credited with the settle)


def test_gear_that_put_nothing_on_or_the_switch_off_does_not_settle(monkeypatch):
    s = _search(monkeypatch, ["Helmet"], set())
    inner.bare_gear_round(s, 100.0, [])
    assert s.settled == 0
    monkeypatch.setattr(inner, "BARE_GEAR_SETTLED", False)
    s = _search(monkeypatch, ["Helmet"], {"Helmet"})
    inner.bare_gear_round(s, 100.0, [])
    assert s.settled == 0 and s.weighed == 1


def test_it_stays_inside_the_room_the_required_last_steps_leave(monkeypatch):
    monkeypatch.setattr(inner, "BARE_GEAR_ALWAYS", False)  # (SEARCHB50: on, an empty slot always gets its seconds)
    s = _search(monkeypatch, ["Weapon 1", "Helmet", "Ring 1"], set())
    inner.bare_gear_round(s, 10.0, [])
    assert s.asked[0][0] == 10
    s, trace = _search(monkeypatch, ["Helmet"], {"Helmet"}), []
    assert inner.bare_gear_round(s, 2.0, trace) == 0.0 and not s.asked and "no time for them here" in trace[0][0]


def test_real_gear_or_the_switch_off_changes_nothing(monkeypatch):
    s, trace = _search(monkeypatch, [], set()), []
    assert inner.bare_gear_round(s, 100.0, trace) == 0.0 and not s.asked and not trace and not s.weighed
    s = _search(monkeypatch, ["Helmet"], {"Helmet"})
    monkeypatch.setattr(inner, "FINISH_BARE_GEAR", False)
    assert inner.bare_gear_round(s, 100.0, trace) == 0.0 and not s.asked and not trace


def test_the_finish_does_it_after_the_points_and_before_the_support_sweep():
    src = inspect.getsource(inner.finalize_task)
    at = src.index("bare_gear_round(search")
    assert src.index("spend_points_round(search, spend") < at < src.index("spend_spirit_round(search, window") < src.index(
        'search.step("supports"')


def test_the_support_sweep_ends_in_a_run_with_a_hard_end(monkeypatch):
    now = 1000.0
    monkeypatch.setattr(inner.clock, "now", lambda: now)
    hard = inner.FinalizeClock(400.0)
    assert inner.finalize_sweep_end(1040.0, hard, 300.0) == 1060.0  # (FINALIZE_SWEEP_MAX, longer than its window)
    assert inner.finalize_sweep_end(1090.0, hard, 300.0) == 1090.0  # (its window)
    assert inner.finalize_sweep_end(1090.0, hard, 330.0) == 1070.0  # (never the required last steps' time)
    assert inner.finalize_sweep_end(1040.0, hard, 399.0) == 1020.0  # (but always the least a sweep needs)
    assert inner.finalize_sweep_end(1040.0, inner.FinalizeClock(None), 300.0) is None  # (the processor clock: as before)
    monkeypatch.setattr(inner, "FINALIZE_SWEEP_MAX", 0.0)
    assert inner.finalize_sweep_end(1040.0, hard, 300.0) is None
