"""SEARCHB26 (GGG2 via the manager 11 Dec 03:48: no search result had any flask): the capped-pool real trial
(Build._rescore_model_items) equips a flask / charm case as Gear.put would: its on / off state ("active") and the search's
own flask recovery ("extra") for the trial, and the old item back with its own state after (state.FLASK_TRIALS). Before,
the trial equipped the raw alone and read a Mana flask with no recovery: bt9's Mana flasks read no gain on the screen
while put + settle read x1.17-1.28 DPS (POE2T17071). Pure: a stand-in build, no PoB."""
from builder.search import state

MANA_FLASK = "Rarity: Normal\nUltimate Mana Flask"
OLD_FLASK = "Rarity: Normal\nGargantuan Mana Flask"


class FakeObjective:
    fields = ["x"]

    def prepare(self, stats):
        return stats

    def score(self, stats):
        return float(stats.get("FlaskManaRecoveryRate", 0.0))


class FakeBuild(state.Build):
    def __init__(self, old=None, old_on=False):  # (no engine: only what the trial reads)
        self.calls = []
        self.old, self.old_on = old, old_on
        self.objective = FakeObjective()
        self.extra_stats = {"FlaskManaRecoveryRate": 5.0} if old else {}
        self.mana_cap_scale = 0.5  # (a Mana-capped build: the capped-pool trial runs)
        self.models_on_stats = False
        self.score, self.stats = 1.0, {}
        self.rescored = 0
        self.gem_settle = lambda: None

    def call(self, method, **kwargs):
        self.calls.append((method, kwargs))
        if method == "equipped":
            return {"slots": {"Flask 2": self.old}}
        if method == "chargeGain":
            return {"active": {"Flask 2": self.old_on}}
        return {}

    def _build_texts(self):
        return []

    def added_stats(self):
        return dict(self.extra_stats)


def flask_case():
    return {"slot": "Flask 2", "raw": MANA_FLASK, "active": True, "extra": {"FlaskManaRecoveryRate": 28.0}}


def equips(build):
    return [kw for method, kw in build.calls if method == "equip"]


def test_trial_carries_the_flask_state_and_puts_it_back(monkeypatch):
    monkeypatch.setattr(state, "FLASK_TRIALS", True)
    build = FakeBuild(old=OLD_FLASK, old_on=False)
    scored = build._rescore_model_items([flask_case()], [(0.0, {})])
    assert scored[0][0] == 28.0  # (the trial read the case's own recovery, not the old flask's)
    trial, back = equips(build)
    assert trial["raw"] == MANA_FLASK and trial["active"] is True
    assert back["raw"] == OLD_FLASK and back["active"] is False  # (the old item with its own state)
    assert build.extra_stats == {"FlaskManaRecoveryRate": 5.0}  # (the build's own recovery back)


def test_empty_slot_goes_back_empty_without_a_state(monkeypatch):
    monkeypatch.setattr(state, "FLASK_TRIALS", True)
    build = FakeBuild()
    build._rescore_model_items([flask_case()], [(0.0, {})])
    trial, back = equips(build)
    assert trial["active"] is True and back["raw"] is None and "active" not in back
    assert build.extra_stats == {}


def test_switch_off_is_the_old_trial(monkeypatch):
    monkeypatch.setattr(state, "FLASK_TRIALS", False)
    build = FakeBuild()
    scored = build._rescore_model_items([flask_case()], [(0.0, {})])
    assert scored[0][0] == 0.0  # (the old reading: no recovery in the trial)
    assert all("active" not in kw for kw in equips(build))
    assert not any(method == "chargeGain" for method, _ in build.calls)


def test_a_gear_case_is_untouched(monkeypatch):
    monkeypatch.setattr(state, "FLASK_TRIALS", True)
    build = FakeBuild()
    build.calls.clear()
    build._rescore_model_items([{"slot": "Ring 1", "raw": "Rarity: Normal\nRing\n+40 to maximum Mana"}], [(0.0, {})])
    assert all("active" not in kw for kw in equips(build))
    assert not any(method == "chargeGain" for method, _ in build.calls)
