"""MECHC98: Navira's Embrace as a play row (recovery.navira_embrace_row). Pure: no PoB."""
from builder.search import recovery

LINE = "Grants Skill: Navira, the Last Mirage"


def test_bubble_duration_rises_with_the_djinn_level():
    assert recovery.navira_embrace_seconds(1) == 5.0
    assert recovery.navira_embrace_seconds(100) == 15.0
    # poe2db's 11.77 s is the per-level part added at actor level ~68
    assert abs(recovery.navira_embrace_seconds(68) - 11.77) < 0.01


def test_row_only_with_the_grant_line():
    assert recovery.navira_embrace_row(["Grants Skill: Navira's Well"], 1000, 90, 6.0) is None


def test_ranged_boss_outside_the_bubble():
    row = recovery.navira_embrace_row([LINE], 2000, 90, 6.0)
    assert row["entry"] == recovery.NAVIRA_EMBRACE_ENTRY
    assert "absorbs 70% of each boss hit until 1,200 damage" in row["value"]
    assert "13.99 s every 15 s" in row["value"] and "93%" in row["value"]
    assert "not in the defences" in row["label"] and row["play"]


def test_melee_boss_inside_the_bubble_gets_nothing():
    row = recovery.navira_embrace_row([LINE], 2000, 90, 1.5)
    assert row["value"].startswith("0:") and row["play"] == ""


# The in-action movement penalty falling off (models.action_move_effective)
from builder.search import models  # noqa: E402

SPELL = {models.ACTION_MOVE_STAT: -70, models.ACTION_ACCEL_STAT: 160, models.ACTION_LOCKED_STAT: 50}


def test_penalty_falls_off_after_the_locked_half():
    eff, how = models.action_move_effective(SPELL, 2.0)  # a 0.5 s use: 0.25 s at x0.30, then 0.30 -> 0.70
    assert abs(eff - (-60.0)) < 0.01 and "x0.400 on average" in how
    eff, _ = models.action_move_effective(SPELL, 0.5)  # a 2 s use: x1 reached 0.4375 s after the lock
    assert abs((1 + eff / 100) - (0.3 * 1 + 0.65 * 0.4375 + 1 * 0.5625) / 2) < 1e-3


def test_rows_and_flat_cases():
    assert models.action_move_effective(SPELL, 2.0, "flat")[0] == -70.0
    eff, _ = models.action_move_effective(SPELL, 2.0, "of the penalised speed")
    assert abs(eff - (-67.0)) < 0.01
    assert models.action_move_effective({models.ACTION_MOVE_STAT: -70}, 2.0)[0] == -70.0  # no acceleration stat
    assert models.action_move_effective(SPELL, 0.0)[0] == -70.0  # no uses
    assert models.action_move_effective({}, 2.0)[0] == 0.0


def test_momentum_reads_the_average():
    # Momentum's 2 m at the use's end: a 1 s use at x0.30 flat walks 3.7 x 0.3 = 1.11 m; the fall-off reaches more
    eff, _ = models.action_move_effective(SPELL, 1.0)
    assert abs((1 + eff / 100) - (0.3 * 0.5 + 0.65 * 0.4375 + 1 * 0.0625)) < 1e-3  # x0.497: 1.84 m, not 1.11


# AUDIT60 A60-74: Retaliate's Stun Bar fills only from the parry plan's CHOSEN option (recovery.stun_bar_of)
from builder.search import recovery as _recovery  # noqa: E402


def _plan(how):
    return models.ParryPlan(0.2 if how else 0.0, 0.15 if how else 0.0, how)


def test_parry_chosen_reads_the_plans_option():
    assert _recovery.parry_chosen(None) == (True, True)
    assert _recovery.parry_chosen(_plan("Parry the boss's telegraphed hits ...")) == (True, False)
    assert _recovery.parry_chosen(_plan("Refutation cast on its cooldown ...")) == (False, True)
    assert _recovery.parry_chosen(_plan("Parry ...: x0.95 at best, not worth the time: not used")) == (False, False)


def test_unchosen_parries_fill_nothing_and_show_a_row(monkeypatch):
    seen = []

    def fake(build, found, main, parry_on=True, refute_on=True):
        seen.append((parry_on, refute_on))
        return (0.3 if parry_on else 0.0), ("Parry: ..." if parry_on else "the parry plan uses neither")

    monkeypatch.setattr(_recovery, "_stun_bar_of", fake)
    assert _recovery.stun_bar_of(None, [], None) == (0.3, "Parry: ...")  # no plan: the old reading
    fill, how = _recovery.stun_bar_of(None, [], None, _plan("Parry: x0.97 at best, not worth the time: not used"))
    assert fill == 0.0 and "Row: if you parried" in how and "30%" in how
    fill, how = _recovery.stun_bar_of(None, [], None, _plan("Parry the boss's telegraphed hits"))
    assert fill == 0.3 and "Row" not in how


# AUDIT60 A60-35: Perfection / Tasalio's Rhythm never-miss headline labelled LOW, with rows and the window lines
def test_rhythm_headline_low_with_rows_and_window_lines(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHCB1: pins the 0.5 Rhythm 5 x 10%, 30% shorter a stack (1.0: tests/test_r10_mechc2.py))
    main = models.Skill.of({"name": "Snipe", "group": 1})
    mods, notes = models.perfection_model(main, [models.TASALIO], 1.0, texts=[
        "Skills have a 100% longer Perfect Timing window"])
    assert mods[0]["value"] == 50.0
    note = notes[0]
    assert note["confidence"].startswith("LOW")
    assert "4 held x1.40, 3 held x1.30, 0 held x1.00" in note["basis"]
    assert "x0.50 of the plain one" in note["basis"] and "+100% window lines" in note["basis"]
    assert models.perfect_window_pct(["Skills have 80% longer Perfect Timing window during effect",
                                      "Skills have a 20% shorter Perfect Timing window"]) == 60.0


# AUDIT60 A60-54: Runic Extraction's Verisium Remnants at the supported skill's share of the killing blows
def test_extraction_at_the_supported_skills_damage_share():
    from builder.search import assumptions as A

    present = {"Lightning Arrow": {"name": "Lightning Arrow", "group": 2, "supportStats": {A.EXTRACTION_STAT: 35}},
               "Other": {"name": "Other", "group": 3}}
    upper, _ = A.extraction_remnants(present, 0.04, "adds")
    rate, how = A.extraction_remnants(present, 0.04, "adds", {"Lightning Arrow": 0.25})
    assert abs(upper - 0.014) < 1e-9 and abs(rate - 0.0035) < 1e-9
    assert "25% of the build's damage" in how and "row, every add killed by it: 0.014/s" in how

    class Fake:
        def call(self, name, **kw):
            if name == "stats":
                return {"FullDPS": 1000.0}
            return {"rates": [{"index": 2, "name": "Lightning Arrow", "combinedDPS": 400.0}]}

    assert A.extraction_shares(Fake(), present) == {"Lightning Arrow": 0.4}


# SEARCH65's route: the play guide's re-scoring what-ifs behind POE2_PLAY_GUIDE_WHATIFS (default on)
def test_play_guide_whatifs_switch(monkeypatch):
    from types import SimpleNamespace

    from builder.search import fight_ramp, minion_counts, play_guide

    calls = []

    class Build:
        stats = {}
        objective = SimpleNamespace(dps=lambda stats: 1000.0, life_factor=1.0)

        def call(self, name, **kw):
            return {"input": {}, "groups": []}

        def set_config(self, values):
            calls.append(("set_config", values))

    search = SimpleNamespace(build=Build(), conditions=SimpleNamespace(active={"conditionMoving": {"value": True}}),
                             assumptions=SimpleNamespace(apply=lambda: calls.append("apply")), uptime_rows=[],
                             usage=None, gems=SimpleNamespace())
    elsewhere = ("steady_rows", "minion_counts.guide_rows")  # (in fight_ramp and minion_counts, patched there)
    assert play_guide.TRIAL_ROWS[-2:] == elsewhere
    for name in play_guide.TRIAL_ROWS[:-2]:
        monkeypatch.setattr(play_guide, name, lambda *a, _n=name, **k: calls.append(_n) or ([] if _n == "bank_rows" else None))
    monkeypatch.setattr(fight_ramp, "steady_rows", lambda *a, **k: calls.append("steady_rows") or [])
    monkeypatch.setattr(minion_counts, "guide_rows", lambda search, headline, trials: calls.append("minions") or [] if trials else [])
    for name in ("boss_moving_row", "heavy_stunned_row", "consecrated_row"):
        monkeypatch.setattr(play_guide, name, lambda *a, **k: None)
    for name in ("kept_flask_rows", "curse_zone_rows", "time_rows"):
        monkeypatch.setattr(play_guide, name, lambda *a, **k: [])

    monkeypatch.setenv(play_guide.WHATIFS_SWITCH, "0")
    rows = play_guide.guide(search)
    assert calls == [] and rows[-1]["label"] == "(what-if rows skipped)"
    monkeypatch.delenv(play_guide.WHATIFS_SWITCH)
    rows = play_guide.guide(search)
    assert any(isinstance(c, tuple) and c[0] == "set_config" for c in calls) and "steady_rows" in calls and "bank_rows" in calls and "minions" in calls
    assert all(r["label"] != "(what-if rows skipped)" for r in rows)
