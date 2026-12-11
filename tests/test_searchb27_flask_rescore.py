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
    monkeypatch.setattr(state, "FLASK_RESCORE_ALL", True)
    build = FakeBuild()
    cases = [{"slot": "Ring 1", "raw": f"Rarity: Rare\nRing {i}\n+{i} to maximum Mana"} for i in range(6)]
    build._rescore_model_items(cases, [(0.0, {}) for _ in cases])
    assert len(tried(build)) == build.RESCORE_TOP
