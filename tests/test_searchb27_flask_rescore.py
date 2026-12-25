"""SEARCHB27 (the manager 11 Dec 05:41: every unique flask read exactly +0.00000 on the gear screen): on a Mana-capped
build the what-if reads every Mana flask at the current score, so Build._rescore_model_items' top RESCORE_TOP real trials
went to the first 3 cases in list order (the plain bases) and the uniques after them never got one (POE2T17081, bt9).
With state.FLASK_RESCORE_ALL every flask / charm case gets a trial (up to FLASK_RESCORE_TOP); other cases keep
RESCORE_TOP. Pure: SEARCHB26's stand-in build, no PoB."""
from builder.search import state
from tests.test_searchb26_flask_trials import FakeBuild

NAMES = ["Ultimate Mana Flask", "Transcendent Mana Flask", "Gargantuan Mana Flask", "Lavianga's Spirits",
         "Melting Maelstrom", "Uhtred's Chalice"]


def flask_cases():
    return [{"slot": "Flask 2", "raw": f"Rarity: Unique\n{name}\nMana", "active": True,
             "extra": {"FlaskManaRecoveryRate": 10.0 + i}} for i, name in enumerate(NAMES)]


def tried(build):
    return [kw["raw"] for method, kw in build.calls if method == "equip" and kw.get("raw")]


def test_every_tied_flask_case_gets_a_trial(monkeypatch):
    monkeypatch.setattr(state, "FLASK_TRIALS", True)
    monkeypatch.setattr(state, "FLASK_RESCORE_ALL", True)
    build = FakeBuild()
    cases = flask_cases()
    scored = build._rescore_model_items(cases, [(0.0, {}) for _ in cases])  # (all tied, as the capped what-if reads)
    assert len(tried(build)) == 6
    assert [s for s, _ in scored] == [10.0 + i for i in range(6)]  # (Uhtred's, last in the list, read too)


def test_switch_off_tries_only_the_first_three(monkeypatch):
    monkeypatch.setattr(state, "TIED_TRIALS", False)  # (all tied here: the tie rule would try them all)
    monkeypatch.setattr(state, "FLASK_TRIALS", True)
    monkeypatch.setattr(state, "FLASK_RESCORE_ALL", False)
    build = FakeBuild()
    cases = flask_cases()
    scored = build._rescore_model_items(cases, [(0.0, {}) for _ in cases])
    assert len(tried(build)) == 3
    assert [s for s, _ in scored][3:] == [0.0, 0.0, 0.0]  # (the old screen zero of the uniques)


def test_the_flask_cap_bounds_the_trials(monkeypatch):
    monkeypatch.setattr(state, "FLASK_RESCORE_ALL", True)
    monkeypatch.setattr(state, "FLASK_RESCORE_TOP", 4)
    build = FakeBuild()
    cases = flask_cases()
    build._rescore_model_items(cases, [(0.0, {}) for _ in cases])
    assert len(tried(build)) == 4


def test_gear_cases_keep_rescore_top(monkeypatch):
    monkeypatch.setattr(state, "TIED_TRIALS", False)  # (all tied here: the tie rule would try them all)
    monkeypatch.setattr(state, "FLASK_RESCORE_ALL", True)
    build = FakeBuild()
    cases = [{"slot": "Ring 1", "raw": f"Rarity: Rare\nRing {i}\n+{i} to maximum Mana"} for i in range(6)]
    build._rescore_model_items(cases, [(0.0, {}) for _ in cases])
    assert len(tried(build)) == build.RESCORE_TOP


def put_backs(build):
    return [kw for method, kw in build.calls if method == "equip" and not kw.get("raw")]


def test_past_the_slot_deadline_only_the_first_three_run(monkeypatch):
    """(AUDIT78 A67-142) the extra flask trials start only while the slot's deadline hasn't passed; the RESCORE_TOP
    first ones run as before, and the last put-back recalculates (no skipped recalc left over)."""
    monkeypatch.setattr(state, "FLASK_RESCORE_ALL", True)
    monkeypatch.setattr(state.clock, "now", lambda: 100.0)
    build = FakeBuild()
    build.item_trial_deadline = 50.0
    cases = flask_cases()
    scored = build._rescore_model_items(cases, [(0.0, {}) for _ in cases])
    assert len(tried(build)) == build.RESCORE_TOP
    backs = put_backs(build)
    assert [kw.get("recalc", True) for kw in backs] == [False, False, True]
    assert [s for s, _ in scored][3:] == [0.0, 0.0, 0.0]


def test_before_the_deadline_every_flask_case_runs(monkeypatch):
    monkeypatch.setattr(state, "FLASK_RESCORE_ALL", True)
    monkeypatch.setattr(state.clock, "now", lambda: 10.0)
    build = FakeBuild()
    build.item_trial_deadline = 50.0
    cases = flask_cases()
    build._rescore_model_items(cases, [(0.0, {}) for _ in cases])
    assert len(tried(build)) == 6
    assert [kw.get("recalc", True) for kw in put_backs(build)] == [False] * 5 + [True]


def test_the_deadline_passing_mid_way_stops_there(monkeypatch):
    monkeypatch.setattr(state, "FLASK_RESCORE_ALL", True)
    times = iter([10.0, 10.0, 10.0, 60.0])  # (SEARCHB49: two reads before the trials; then at the put-backs from the 3rd on: the 4th starts, the 5th doesn't)
    monkeypatch.setattr(state.clock, "now", lambda: next(times, 60.0))
    build = FakeBuild()
    build.item_trial_deadline = 50.0
    cases = flask_cases()
    build._rescore_model_items(cases, [(0.0, {}) for _ in cases])
    assert len(tried(build)) == 4
    assert put_backs(build)[-1].get("recalc", True) is True


def test_no_deadline_falls_back_to_the_hard_stop(monkeypatch):
    monkeypatch.setattr(state, "FLASK_RESCORE_ALL", True)
    monkeypatch.setattr(state.clock, "now", lambda: 100.0)
    build = FakeBuild()
    build.stop_at = 50.0
    cases = flask_cases()
    build._rescore_model_items(cases, [(0.0, {}) for _ in cases])
    assert len(tried(build)) == build.RESCORE_TOP


def gear_cases(n):
    return [{"slot": "Boots", "raw": f"Rarity: Rare\nBoots {i}\n+{i} to maximum Mana"} for i in range(n)]


def test_gear_cases_tied_at_the_cut_get_a_trial(monkeypatch):
    """(the manager's Q2 ruling; POE2T17089 bt6 Boots) cases tied with the 3rd best on the what-if are tried too."""
    monkeypatch.setattr(state, "TIED_TRIALS", True)
    build = FakeBuild()
    cases = gear_cases(6)
    quick = [5.0, 4.0, 3.0, 3.0, 3.0, 1.0]  # (two more at the cut's 3.0; the 1.0 is below it)
    build._rescore_model_items(cases, [(q, {}) for q in quick])
    assert sorted(tried(build)) == sorted(cases[i]["raw"] for i in range(5))


def test_tied_trials_off_is_the_old_top_three(monkeypatch):
    monkeypatch.setattr(state, "TIED_TRIALS", False)
    build = FakeBuild()
    cases = gear_cases(6)
    build._rescore_model_items(cases, [(q, {}) for q in [5.0, 4.0, 3.0, 3.0, 3.0, 1.0]])
    assert len(tried(build)) == 3


def test_no_tie_no_extra_trial(monkeypatch):
    monkeypatch.setattr(state, "TIED_TRIALS", True)
    build = FakeBuild()
    cases = gear_cases(6)
    build._rescore_model_items(cases, [(q, {}) for q in [6.0, 5.0, 4.0, 3.0, 2.0, 1.0]])
    assert len(tried(build)) == 3


def test_tied_trials_off_by_default():
    assert state.TIED_TRIALS is (__import__("os").environ.get("POE2_SEARCH_TIED_TRIALS", "0") == "1")


def test_tied_extras_are_capped(monkeypatch):
    monkeypatch.setattr(state, "TIED_TRIALS", True)
    build = FakeBuild()
    cases = gear_cases(10)
    build._rescore_model_items(cases, [(q, {}) for q in [5.0, 4.0] + [3.0] * 8])
    assert len(tried(build)) == build.RESCORE_TOP + state.TIED_TOP
