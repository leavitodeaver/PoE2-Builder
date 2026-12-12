"""R10 MODEL19 (the manager 04:15, AUDIT86 pass 382). A67-182 (an UNDERCOUNT): Conditions.charged_mark handed
mark_activations at_paid(stats) though stats' _main_share (main_time_share) already holds the cut, so Bloodhound's /
Freeze / Electrocute Marks (read through at_main_share) took the main's hits at the cut squared; now at_paid_share (one
cut), Sniper's (crits_per_second reads Speed straight) keeps at_paid. A67-181 (an OVERCOUNT where the cap binds):
Charged Shots I's refund of the main's Mana cost, Second Wind III's Life from the main's uses and a Devour main's Life
are tagged as the main's own income (MAIN_HIT_TAGS), as Fluke's refund. Pure: stand-in builds."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, models, recovery

CUTS = [0.0, 0.5, 1.0]


class Fake(SimpleNamespace):
    def call(self, method, **kw):
        if method == "activeSkills":
            return {"skills": list(self.skills)}
        if method == "useRates":
            return {"rates": [r for i in kw.get("indices") or [] for r in self.rates.get(i, [])]}
        if method == "groups":
            return {"groups": self.group_list}
        return {}

    def groups(self):
        return self.group_list

    def main_group(self):
        return self.group_list[0] if self.group_list else None


def _mark_conditions(cut, mark):
    build = Fake(main_cost_cut=cut, main_cost_cut_of=("Arc", 1),
                 group_list=[{"index": 2, "gems": [{"name": mark}, {"name": conditions.CHARGED_MARK}]}],
                 skills=[{"name": mark, "group": 2}], rates={2: [{"durationMod": 1.0}]})
    cond = object.__new__(conditions.Conditions)
    cond.build = build
    return cond


@pytest.mark.parametrize("cut", CUTS)
@pytest.mark.parametrize("mark", ["Bloodhound's Mark", "Freezing Mark", "Sniper's Mark"])
def test_charged_mark_cuts_the_mains_hits_once(cut, mark, monkeypatch):
    if mark not in models.MARKS:
        pytest.skip(f"{mark} isn't in models.MARKS")
    seen = {}
    monkeypatch.setattr(models, "mark_activations",
                        lambda skill, skills, stats, *a: (seen.setdefault("stats", stats), (1.0, "x"))[1])
    shared = {"Speed": 2.0, "HitChance": 100.0, "_main_share": cut}  # (main_time_share: the cut in it already)
    _mark_conditions(cut, mark).charged_mark(shared)
    got = seen["stats"]
    assert got is shared  # (at_paid_share: the share's cut only, every Mark; MODEL19 04:24: Sniper's too)
    assert models.hits_per_second(models.at_main_share(got, per_use=False)) == pytest.approx(2.0 * cut)
    seen.clear()
    _mark_conditions(cut, mark).charged_mark({"Speed": 2.0, "HitChance": 100.0})  # (no share: at_paid's one cut)
    assert models.hits_per_second(models.at_main_share(seen["stats"], per_use=False)) == pytest.approx(2.0 * cut)


def test_charged_shots_tags_the_mains_own_row():
    rows = recovery.charged_shots_refund([("Lightning Arrow", 30.0, 2.0, "main"), ("Gas Arrow", 20.0, 0.5, "side")],
                                         main="Lightning Arrow")
    assert [r.main for r in rows] == [1.0, 0.0]
    income = recovery.Income()
    recovery.extra_income(income, rows)
    assert income.main_hit.get("ManaExtraIncome") == pytest.approx(rows[0].per_second)
    assert [r.main for r in recovery.charged_shots_refund([("Lightning Arrow", 30.0, 2.0, "main")])] == [0.0]


def test_charged_shots_refunds_passes_the_main():
    src = inspect.getsource(assumptions.charged_shots_refunds)
    assert "main=main" in src


def test_second_wind_splits_the_main_groups_part(monkeypatch):
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices: (0.25, "its cooldown", False))
    build = Fake(objective=None, skills=[],
                 group_list=[{"index": 1, "gems": [{"name": "Arc"}, {"name": assumptions.SECOND_WIND}]},
                             {"index": 3, "gems": [{"name": "Frost Bomb"}, {"name": assumptions.SECOND_WIND}]}],
                 rates={1: [{"index": 1, "cooldown": 2.0}], 3: [{"index": 3, "cooldown": 4.0}]})
    hook = object.__new__(assumptions.Assumptions)
    hook.build = build
    total, how, own = hook.second_wind_life(1000.0, "Arc", 0.4, split=True)
    main_part = 0.4 * 2.0 * assumptions.SECOND_WIND_PCT / 100 * 1000.0  # (min(0.4, 1 / 2 s) x 2 s x 1% x Life)
    side_part = 0.25 * 4.0 * assumptions.SECOND_WIND_PCT / 100 * 1000.0
    assert own == pytest.approx(main_part) and total == pytest.approx(main_part + side_part)
    assert hook.second_wind_life(1000.0, "Arc", 0.4) == (total, how)  # (the old two-value reading unchanged)
    # (A67-184) at 1 use/s the 2 s cooldown binds (one use per 2 s): its Life doesn't fall with the pace, untagged
    total_b, _, own_b = hook.second_wind_life(1000.0, "Arc", 1.0, split=True)
    assert own_b == 0.0 and total_b == pytest.approx(0.5 * 2.0 * assumptions.SECOND_WIND_PCT / 100 * 1000.0 + side_part)


def test_life_income_tags_second_wind_and_devour():
    src = inspect.getsource(assumptions.Assumptions)
    assert 'income.add("LifeOnEventRecovery", life_s, wind_how, main=wind_main / life_s)' in src
    assert "main=1.0 if main == recovery.DEVOUR else 0.0)" in src
    income = recovery.Income()
    income.add("LifeOnConsumeRecovery", 12.0, "Devour", main=1.0)
    assert income.main_hit["LifeOnConsumeRecovery"] == pytest.approx(12.0)


# ---- the manager 04:24: Sniper's Mark's crits at the main's share of the fight (an OVERCOUNT before), cut once ----

@pytest.mark.parametrize("cut", CUTS)
@pytest.mark.parametrize("time_share", [0.5, 1.0])
def test_snipers_mark_crits_at_the_mains_share(cut, time_share):
    stats = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 50.0, "_main_share": time_share * cut}
    assert models.mark_crits(stats) == pytest.approx(2.0 * 0.5 * time_share * cut)
    plain = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 50.0}  # (no share: PoB's pace, the caller's cut only)
    assert models.mark_crits(plain) == pytest.approx(1.0)
    b = SimpleNamespace(main_cost_cut=cut)
    assert models.mark_crits(models.at_paid_share(b, stats)) == pytest.approx(2.0 * 0.5 * time_share * cut)  # (once)
    assert models.mark_crits(models.at_paid_share(b, plain)) == pytest.approx(cut)


def test_snipers_mark_activations_read_the_share(monkeypatch):
    sniper = models.Skill.of({"name": models.SNIPERS_MARK, "group": 2})
    monkeypatch.setattr(models, "mark_use", lambda *a, **k: SimpleNamespace(period=4.0, how="every 4 s", on_demand=False))
    full = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 50.0}
    at_full = models.mark_activations(sniper, [sniper], full)[0]
    at_half = models.mark_activations(sniper, [sniper], {**full, "_main_share": 0.5})[0]
    assert 0 < at_half < at_full  # (half the main's crits in the Mark's window: fewer Activations)
    src = inspect.getsource(models.mark_activations) + inspect.getsource(models.mark_model)
    assert "crits_per_second(stats)" not in src and src.count("mark_crits(stats)") >= 3


# ---- the manager 06:09 (AUDIT89 pass 383's note): the models pass's Marks at the main's share ----

@pytest.mark.parametrize("share", [1.0, 0.5])
def test_mark_model_snipers_share_reads_the_mains_share(share, monkeypatch):
    sniper = models.Skill.of({"name": models.SNIPERS_MARK, "group": 2})
    monkeypatch.setattr(models, "mark_use", lambda *a, **k: models.MarkUse(4.0, "every 4 s", None, on_demand=False))
    stats = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 50.0, "_main_share": share}
    mods, _ = models.mark_model([sniper], stats, None)
    # one Mark every 4 s against the main's crits at its share (1/s x share): it adds damage to 1 / (4 x share) of them
    want = min(1.0, 1 / (4.0 * share))
    got = [m for m in mods if "Curses" in str(m)]
    assert got and float(got[0]["scale"]) == pytest.approx(100 * (want - 1), abs=0.01)


def test_models_pass_hands_the_marks_the_share():
    src = inspect.getsource(assumptions.Assumptions.models)
    assert "shared = with_main_share(build, stats, main)" in src
    assert "{**shared, models.MAIN_PAID_KEY: None}" in src
    assert "mark_hits(stats)" in inspect.getsource(models.mark_model)


# ---- the manager 04:04 (b): Trickster's Shard's cliff at the cap's full-pace paid share ----

@pytest.mark.parametrize("paid, reached", [(None, True), (1.0, True), (0.5, False), (0.0, False)])
def test_trickster_reads_the_caps_paid_share(paid, reached):
    arc = models.Skill.of({"name": "Arc", "group": 1, "spell": True, "supportStats": {models.TRICKSTER_STAT: -50}})
    need = (models.TRICKSTER_LIMIT - 1) / models.TRICKSTER_SECONDS  # (0.6 casts a second)
    stats = {"Speed": 1.0, models.MAIN_PAID_KEY: 0.0}  # (the held cut isn't read: a cliff off it could flip the share)
    if paid is not None:
        stats[models.CAP_PAID_KEY] = paid
    mods, notes = models.trickster_model([arc], stats, arc)
    note = next(n for n in notes if n.get("entry") == models.TRICKSTER_ENTRY)
    assert (float(note["value"][1:]) > 1.0) == reached and (1.0 * (1.0 if paid is None else paid) >= need) == reached
    assert bool(mods) == reached


def test_models_pass_hands_trickster_the_caps_share():
    src = inspect.getsource(assumptions.Assumptions.models)
    assert 'models.CAP_PAID_KEY: getattr(build, "cost_cap_paid", None)' in src
