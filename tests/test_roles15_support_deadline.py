"""ROLES15 row 1 (PERF187's run1 proof POE2T33782; THE USER: "the search keeps the time asked"): the supports step
watches its deadline INSIDE a round. Round 4's three tasks began with the supports step (a line resumed at "supports"),
which no hard stop covers (Search.step arms Build.stop_at once a step has finished), and one supports_round never looked
at the clock: 86-128 s past a 75 s deadline. Pure, with a fake clock: each real trial costs 10 s."""
import pytest

from builder.search import gems as gems_mod
from builder.search.gems import Gems
from tests.test_speed9_no_repeat import SUPPORTS, fake_gems


@pytest.fixture
def timed(monkeypatch):
    """The SPEED9 fake build (Spark's shape: the screen's top moves all lose for real), a fake clock at 0 and each
    commit 10 s on it."""
    monkeypatch.delenv(gems_mod.SUPPORT_DEADLINE_SWITCH, raising=False)
    monkeypatch.delenv("POE2_SEARCH_NO_REPEAT", raising=False)
    monkeypatch.setattr(gems_mod, "WHATIF_SECONDS", [None])  # (no batch timed yet in this process)
    monkeypatch.setattr(gems_mod, "TRIAL_SECONDS", {"trial": None, "scout": None})  # (nor a trial / scout)
    now = [0.0]
    monkeypatch.setattr(gems_mod.clock, "now", lambda: now[0])
    g, build = fake_gems(monkeypatch)
    commit = g.commit

    def slow_commit(*args, **kwargs):
        now[0] += 10.0
        commit(*args, **kwargs)

    monkeypatch.setattr(g, "commit", slow_commit, raising=False)
    calls = []
    deltas = build.gem_deltas

    def counted(cases):
        calls.append(len(cases))
        return deltas(cases)

    build.gem_deltas = counted
    return g, build, now, calls


def test_no_new_trial_starts_past_the_window(timed, monkeypatch):
    g, build, now, _ = timed
    monkeypatch.setattr(gems_mod, "TRIAL_SECONDS", {"trial": 0.0, "scout": None})  # (only the window's end counts)
    monkeypatch.setattr(gems_mod, "note_trial_seconds", lambda kind, seconds: None)  # (kept at 0)
    with g.support_window(15.0):
        assert g.supports_round(full_sweep=True) is False
    # trial 1 at 0 s (ends at 10 s), trial 2 at 10 s (ends at 20 s): the third, at 20 s, is past 15 s and never starts
    assert len(build.committed) == 2
    assert now[0] == 20.0
    assert build.score == pytest.approx(1.0)  # (the lost trials taken back: the build as it was)


def test_a_trial_that_wouldnt_end_inside_the_window_doesnt_start(timed):
    g, build, now, _ = timed
    with g.support_window(15.0):
        g.supports_round(full_sweep=True)
    # trial 1 (no reading yet) at 0 s took 10 s; at 10 s another 10 s one would end at 20 s, past 15 s: not begun
    assert len(build.committed) == 1
    assert now[0] == 10.0 and gems_mod.TRIAL_SECONDS["trial"] == pytest.approx(10.0)


def test_the_trial_reading_is_a_decaying_high_water_mark_by_kind(monkeypatch):
    monkeypatch.setattr(gems_mod, "TRIAL_SECONDS", {"trial": None, "scout": None})
    gems_mod.note_trial_seconds("trial", 20.0)  # (POE2T34853: the first trial after a sweep, the skill chosen again)
    gems_mod.note_trial_seconds("trial", 4.0)  # (a short one: the mark decays, it doesn't drop to the mean)
    gems_mod.note_trial_seconds("scout", 2.0)
    assert gems_mod.TRIAL_SECONDS == {"trial": pytest.approx(20.0 * gems_mod.TRIAL_DECAY), "scout": pytest.approx(2.0)}
    gems_mod.note_trial_seconds("trial", 22.0)
    assert gems_mod.TRIAL_SECONDS["trial"] == pytest.approx(22.0)


def test_a_slow_trial_shuts_later_windows_only_a_few_times(timed, monkeypatch):
    """(ROLES17, AUDIT106 A67-481) a 22 s reading from an earlier build turns a trial away from 5 s windows; each such
    window halves it, so the third one lets a trial start. A window whose own time was up changes nothing."""
    gems, clock = timed[0], gems_mod.clock
    monkeypatch.setattr(gems_mod, "TRIAL_SECONDS", {"trial": 22.0, "scout": 3.0})
    turned = []
    for _ in range(4):
        with gems.support_window(clock.now() + 5.0):
            turned.append(gems.support_late("trial"))
            assert not gems.support_late("scout")
    assert turned == [True, True, True, False] and gems_mod.TRIAL_SECONDS == {"trial": 2.75, "scout": 3.0}
    with gems.support_window(clock.now() - 1.0):
        assert gems.support_late("trial")
    assert gems_mod.TRIAL_SECONDS["trial"] == 2.75


def test_off_the_round_runs_all_its_trials_as_before(timed, monkeypatch):
    g, build, now, _ = timed
    monkeypatch.setenv(gems_mod.SUPPORT_DEADLINE_SWITCH, "0")
    with g.support_window(15.0):
        g.supports_round(full_sweep=True)
    assert len(build.committed) == gems_mod.MAIN_TRIALS
    assert now[0] == 10.0 * gems_mod.MAIN_TRIALS


def test_a_round_started_past_the_window_reads_nothing(timed):
    g, build, now, calls = timed
    now[0] = 16.0
    with g.support_window(15.0):
        assert g.supports_round(full_sweep=True) is False
    assert calls == [] and build.committed == []


def test_a_gain_kept_before_the_window_closed_stays(timed, monkeypatch):
    from tests import test_speed9_no_repeat as base

    monkeypatch.setitem(base.OURS, "Biting Frost II", 0.3)  # (the first trial gains)
    g, build, now, _ = timed
    with g.support_window(5.0):
        assert g.supports_round(full_sweep=True) is True
    assert build.committed == [("Biting Frost II",)]
    assert build.score == pytest.approx(1.3)


def test_without_a_window_nothing_changes(timed):
    g, build, now, _ = timed
    assert getattr(g, "support_deadline", None) is None
    g.supports_round(full_sweep=True)
    assert len(build.committed) == gems_mod.MAIN_TRIALS


def test_the_window_nests_to_the_earlier_end_and_comes_back(timed):
    g, build, _, _ = timed
    with g.support_window(30.0) as outer:
        assert outer == 30.0 and g.support_deadline == 30.0 and build.gem_trial_deadline == 30.0
        with g.support_window(50.0) as inner:  # (a later inner deadline can't extend the outer window)
            assert inner == 30.0
        with g.support_window(20.0):
            assert g.support_deadline == 20.0 and build.gem_trial_deadline == 20.0
        assert g.support_deadline == 30.0 and build.gem_trial_deadline == 30.0
    assert g.support_deadline is None and build.gem_trial_deadline is None


def test_discover_scouts_stop_at_the_window(timed):
    class Sources:
        @staticmethod
        def would_enable(description):
            return True

    g, build, now, _ = timed
    g.conditions = Sources()
    g.ctx = type("Ctx", (), {"gems": {}})()
    options = [(1.5, (2, "Biting Frost II")), (1.4, (2, "Biting Frost I")), (1.3, (2, "Mana Flare"))]
    with g.support_window(5.0):
        found = g.discover(1, ["Spark", *SUPPORTS], options)
    assert len(found) == 1 and len(build.committed) == 1




def test_optimize_supports_settles_no_next_group_past_its_deadline(monkeypatch):
    """The step's group loop: the main group's rounds run to the deadline; the meta group's settle (SEARCH68) and its
    rounds never start past it, and the window is gone after the step."""
    monkeypatch.delenv(gems_mod.SUPPORT_DEADLINE_SWITCH, raising=False)
    monkeypatch.setenv(gems_mod.META_SUPPORT_SETTLE_SWITCH, "1")
    now = [0.0]
    monkeypatch.setattr(gems_mod.clock, "now", lambda: now[0])
    g = object.__new__(Gems)
    g.build = type("B", (), {"score": 1.0, "gem_trial_deadline": None})()
    g.checkpoint, g.rebuilt = None, True
    settles, rounds = [], []
    g.settle_still = lambda: settles.append(now[0])
    monkeypatch.setattr(g, "filled_granted_groups", lambda: [], raising=False)
    monkeypatch.setattr(g, "side_fill_groups", lambda: [], raising=False)
    monkeypatch.setattr(g, "free_groups", lambda: [], raising=False)
    monkeypatch.setattr(g, "_shortlist", lambda meta, index: ["x"], raising=False)
    monkeypatch.setattr(g, "rebuild_main", lambda deadline: False, raising=False)
    monkeypatch.setattr(gems_mod, "SUPPORT_PASS_RESTORE", False)

    def supports_round(full_sweep=False, meta=False, granted=None):
        rounds.append((meta, g.support_deadline))
        now[0] += 40.0  # (one round, past the 75 s deadline on its second)
        return True

    monkeypatch.setattr(g, "supports_round", supports_round, raising=False)
    g.optimize_supports(75.0)
    assert rounds == [(False, 75.0), (False, 75.0)]  # (main: at 0 s and 40 s; at 80 s the loop stops)
    assert settles == []  # (the meta group's settle never ran: 80 s is past 75 s)
    assert g.support_deadline is None and g.build.gem_trial_deadline is None


def test_off_the_next_group_still_settles_past_the_deadline(monkeypatch):
    monkeypatch.setenv(gems_mod.SUPPORT_DEADLINE_SWITCH, "0")
    monkeypatch.setenv(gems_mod.META_SUPPORT_SETTLE_SWITCH, "1")
    now = [0.0]
    monkeypatch.setattr(gems_mod.clock, "now", lambda: now[0])
    g = object.__new__(Gems)
    g.build = type("B", (), {"score": 1.0})()
    g.checkpoint, g.rebuilt = None, True
    settles = []
    g.settle_still = lambda: settles.append(now[0])
    monkeypatch.setattr(g, "filled_granted_groups", lambda: [], raising=False)
    monkeypatch.setattr(g, "side_fill_groups", lambda: [], raising=False)
    monkeypatch.setattr(g, "free_groups", lambda: [], raising=False)
    monkeypatch.setattr(g, "_shortlist", lambda meta, index: ["x"], raising=False)
    monkeypatch.setattr(g, "rebuild_main", lambda deadline: False, raising=False)
    monkeypatch.setattr(gems_mod, "SUPPORT_PASS_RESTORE", False)

    def supports_round(full_sweep=False, meta=False, granted=None):
        now[0] += 40.0
        return True

    monkeypatch.setattr(g, "supports_round", supports_round, raising=False)
    g.optimize_supports(75.0)
    assert settles == [80.0]  # (the old loop: the meta group settled at 80 s, then its round check stopped it)


def test_the_builds_window_field_is_its_own_never_carried_by_a_restore():
    from builder.search.state import Build

    assert "gem_trial_deadline" in Build.OWN_FIELDS



def test_a_what_if_batch_that_wont_end_inside_the_window_doesnt_start(timed, monkeypatch):
    g, build, now, calls = timed
    monkeypatch.setattr(gems_mod, "WHATIF_SECONDS", [0.5])  # (0.5 s a case: the sweep's cases need more than the 2 s left)
    now[0] = 10.0
    with g.support_window(12.0):  # (2 s left)
        assert g.supports_round(full_sweep=True) is False
    assert calls == [] and build.committed == []


def test_a_batch_that_fits_runs_and_its_seconds_are_read(timed, monkeypatch):
    g, build, now, calls = timed
    deltas = build.gem_deltas

    def slow(cases):  # (0.1 s a case on the fake clock)
        now[0] += 0.1 * len(cases)
        return deltas(cases)

    build.gem_deltas = slow
    with g.support_window(100.0):
        g.supports_round(full_sweep=True)
    assert calls and gems_mod.WHATIF_SECONDS[0] == pytest.approx(0.1)
    gems_mod.note_whatif_seconds(10, 3.0)  # (a slower batch: halfway to its 0.3 s a case)
    assert gems_mod.WHATIF_SECONDS[0] == pytest.approx(0.2)


def test_without_a_window_the_estimate_stops_nothing(timed, monkeypatch):
    g, build, now, calls = timed
    monkeypatch.setattr(gems_mod, "WHATIF_SECONDS", [100.0])
    g.supports_round(full_sweep=True)
    assert len(calls) >= 1 and build.committed

# ---- ROLES15 row 3 (ROLES14's open item (c)): a MODEL-rated item trigger's added cost a second, in the cost cap's
# fixed spends (Assumptions.press_mana / press_life, both side_mana_spend)

def _item_build(row):
    from types import SimpleNamespace

    groups = [{"index": 1, "gems": [{"name": "Boneshatter", "support": False}]},
              {"index": 2, "gems": [{"name": "Enfeeble", "support": False}]}]
    return SimpleNamespace(main_group=lambda: groups[0], groups=lambda: groups,
                           call=lambda name, **kw: {"rates": [dict(row)]})


# the bridge's useRates row for a ring's on-Hit Enfeeble a model rated at 0.5 a second, with "+10 to Total Mana Cost"
# and 4 added Life a use: manaCost / lifeCost a use, the per-second fields at the model's rate; PoB's speed 1.25
RATED = {"index": 2, "name": "Enfeeble", "itemTriggered": True, "itemTriggerRate": 0.5, "manaCost": 10.0,
         "lifeCost": 4.0, "manaPerSecond": 5.0, "lifePerSecond": 2.0, "speed": 1.25}


def test_a_rated_item_triggers_added_mana_is_charged_at_its_model_rate():
    from builder.search import assumptions

    total, how = assumptions.side_mana_spend(_item_build(RATED))
    assert total == pytest.approx(10.0 * 0.5)
    assert "Enfeeble 10.0 Mana x 0.5/s" in how


def test_a_rated_item_triggers_added_life_a_use_is_read_over_its_trigger_rate():
    from builder.search import assumptions

    total, how = assumptions.side_mana_spend(_item_build(RATED), field="lifeCost")
    # 4 Life a use x 0.5 a second; before, lifePerSecond / PoB's speed (2.0 / 1.25 = 1.6 a use) x 0.5 = 0.8
    assert total == pytest.approx(4.0 * 0.5)
    assert "Enfeeble 4.0 Life x 0.5/s" in how


def test_an_unrated_item_trigger_pays_nothing_a_second():
    from builder.search import assumptions

    row = {**RATED, "itemTriggerRate": None, "manaPerSecond": 0.0, "lifePerSecond": 0.0}
    assert assumptions.side_mana_spend(_item_build(row))[0] == 0.0
    assert assumptions.side_mana_spend(_item_build(row), field="lifeCost")[0] == 0.0


def test_the_rebuild_doesnt_start_when_a_trial_wont_fit_and_stays_owed(monkeypatch):
    """POE2T34852's timeline: rebuild_main began 0.6 s inside the deadline and its full-resolve commits ended 24 s past
    it. Now it starts only when a trial (its reading) fits; not begun, it isn't marked done."""
    monkeypatch.delenv(gems_mod.SUPPORT_DEADLINE_SWITCH, raising=False)
    monkeypatch.setattr(gems_mod, "SUPPORT_REBUILD", True)
    monkeypatch.setattr(gems_mod, "TRIAL_SECONDS", {"trial": 12.0, "scout": None})
    now = [59.4]
    monkeypatch.setattr(gems_mod.clock, "now", lambda: now[0])
    g = object.__new__(Gems)
    g.build, g.rebuilt, g.swept_ranking, g.support_deadline = None, False, ["Close Combat"], 60.0
    assert g.rebuild_main(60.0) is False
    assert g.rebuilt is False
