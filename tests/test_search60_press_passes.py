"""SEARCH60: the press round repeats its pass over the skills while any chosen rate changed (POE2_SEARCH_PRESS_PASSES;
SYNERGY2's Sunder, SYNERGY3's Snap, MECH131's Arbiter Firestorm via the manager 3 Dec: one pass in name order chose a
skill's rate while the skills after it sat at their old rates, never revisited). Fake engine, no PoB."""
from __future__ import annotations

import math

import builder.search.inner as inner

from tests.test_press_round import FakeBuild, fake_search

FIRST, SECOND = "Alpha Mark", "Beta Mark"  # (name order: FIRST is chosen first)


class TwoSkillBuild(FakeBuild):
    """Two pressed side skills (no cooldown, 10 uses/s each) whose effects don't stack: FIRST gives +30% per press a
    second (up to 1/s), SECOND +50%; the build gets the larger. Chosen with SECOND still at 0, FIRST is worth 1/s; once
    SECOND is pressed 1/s, FIRST only costs time, and only a second pass sees it."""

    def __init__(self):
        super().__init__(gain=0.0)
        self.groups_list[1]["gems"] = [{"name": FIRST, "support": False}]
        self.groups_list[2]["gems"] = [{"name": SECOND, "support": False}]

    def recalc(self):
        rates = self.objective.press_choices
        gain = max(0.3 * min(rates.get(FIRST, 0.0), 1.0), 0.5 * min(rates.get(SECOND, 0.0), 1.0))
        self.stats = {"CombinedDPS": 100.0 * (1.0 + gain)}

    def call(self, name, **kw):
        if name == "useRates":
            rows = {2: {"index": 2, "name": FIRST, "speed": 10.0}, 3: {"index": 3, "name": SECOND, "speed": 10.0}}
            return {"rates": [rows[i] for i in kw["indices"] if i in rows]}
        return super().call(name, **kw)


def _run(monkeypatch, passes: int):
    monkeypatch.setattr(inner, "PRESS_PASSES", passes)
    build = TwoSkillBuild()
    search = fake_search(build)
    search.press_round(float("inf"))
    return build, search


def test_one_pass_keeps_the_first_skill_chosen_on_the_old_state(monkeypatch):
    build, search = _run(monkeypatch, 1)
    # FIRST with SECOND at 0: 1/s (130 x 0.9 = 117) beats 0 (100); SECOND with FIRST at 1/s: 1/s (150 x 0.8 = 120)
    assert build.objective.press_choices == {FIRST: 1.0, SECOND: 1.0}
    assert abs(build.objective.dps(build.stats) - 120.0) < 1e-9
    assert search.press_passes_run == 1


def test_a_second_pass_drops_the_skill_the_later_choice_made_useless(monkeypatch):
    build, search = _run(monkeypatch, 3)
    # pass 2: FIRST with SECOND at 1/s: 0 (150 x 0.9 = 135) beats 1/s (120): dropped; pass 3 changes nothing and stops
    assert build.objective.press_choices == {SECOND: 1.0}
    assert abs(build.objective.dps(build.stats) - 135.0) < 1e-9
    assert abs(build.score - math.log1p(135.0)) < 1e-9
    assert search.press_passes_run == 3
    rows = {r["var"]: r for r in search.press_guide_rows()}
    assert set(rows) == {f"press:{SECOND}"}  # (the guide's rows read the last pass)


def test_passes_stop_once_nothing_changes(monkeypatch):
    # a single pressed skill: the second pass changes nothing, so a cap of 5 still makes only 2 passes
    monkeypatch.setattr(inner, "PRESS_PASSES", 5)
    build = FakeBuild()
    search = fake_search(build)
    search.press_round(float("inf"))
    assert build.objective.press_choices == {"Sniper's Mark": 1.0}
    assert search.press_passes_run == 2


def test_the_switch_defaults_to_one_pass():
    src = open(inner.__file__, encoding="utf-8").read()
    assert 'os.environ.get("POE2_SEARCH_PRESS_PASSES", "1")' in src


class PathBuild(FakeBuild):
    """SYNERGY2's Sunder shape: one pressed skill whose model lands in a state that depends on the path. Pressed up from
    below to 0.5/s it keeps its stacks (x1.6); reached from a higher rate it has lost them (x1.1). 1/s and 2/s read low."""

    def __init__(self):
        self.stacked = False
        self.last = 0.0
        super().__init__(gain=0.0)

    def recalc(self):
        rate = self.objective.press_choices.get("Sniper's Mark", 0.0)
        if rate != self.last:
            self.stacked = rate == 0.5 and self.last < rate  # (up from below keeps them; down from above loses them)
            self.last = rate
        factor = {0.0: 1.0, 0.25: 1.1, 0.5: 1.6 if self.stacked else 1.1, 1.0: 1.2, 2.0: 1.2}[rate]
        self.stats = {"CombinedDPS": 100.0 * factor}

    def snapshot(self):
        return {"choices": dict(self.objective.press_choices), "busy": self.objective.press_busy,
                "stacked": self.stacked, "last": self.last, "stats": dict(self.stats), "score": self.score}

    def restore(self, snap):
        self.objective.press_choices = dict(snap["choices"])
        self.objective.press_busy = snap["busy"]
        self.stacked, self.last, self.stats, self.score = snap["stacked"], snap["last"], dict(snap["stats"]), snap["score"]


def _path_run(monkeypatch, keep: bool):
    monkeypatch.setattr(inner, "PRESS_KEEP_TRIAL", keep)
    build = PathBuild()
    search = fake_search(build)
    search.press_round(float("inf"))
    return build


def test_the_pick_pressed_again_from_the_last_trial_lands_in_the_other_state(monkeypatch):
    monkeypatch.setattr(inner, "PRESS_CONFIRM", False)  # (SEARCHB48's check reads the pick again and keeps the state it read)
    build = _path_run(monkeypatch, False)
    # 0.5/s read 160 x 0.95 = 152 (up from below) and was chosen; pressed again from the 2/s trial it reads 110 x 0.95
    assert build.objective.press_choices == {"Sniper's Mark": 0.5}
    assert abs(build.objective.dps(build.stats) - 104.5) < 1e-9


def test_keep_trial_keeps_the_state_the_pick_was_read_in(monkeypatch):
    build = _path_run(monkeypatch, True)
    assert build.objective.press_choices == {"Sniper's Mark": 0.5}
    assert abs(build.objective.dps(build.stats) - 152.0) < 1e-9
    assert abs(build.score - math.log1p(152.0)) < 1e-9


def test_keep_trial_defaults_off():
    src = open(inner.__file__, encoding="utf-8").read()
    assert 'os.environ.get("POE2_SEARCH_PRESS_KEEP_TRIAL", "0") == "1"' in src
