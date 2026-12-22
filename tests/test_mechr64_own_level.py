"""MECHR64 row 6: hidden skills of 1.0 gems read at their own gem level, and PoB's nonstop entry for Intimidate's Shockwave."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import infiltrator, intimidate, skills, supports


def test_the_shockwave_grows_with_intimidates_gem_level():
    """145% at gem level 20 (TriggeredIntimidateShockwavePlayer, the 1.0 overlay); poe2db's 86% was read at every level."""
    assert intimidate.shockwave_pct(20)[0] == 145.0 and intimidate.shockwave_pct(1)[0] == 40.0
    assert intimidate.shockwave_pct(0)[0] == intimidate.SHOCKWAVE_PCT == 86.0  # (no level read: the card's)
    assert len(intimidate.SHOCKWAVE_MULT) == 40 and list(intimidate.SHOCKWAVE_MULT) == sorted(intimidate.SHOCKWAVE_MULT)
    at20 = intimidate.shockwave_dps(0.1, 2, 2.0, 1000.0, 290.0, intimidate.shockwave_pct(20)[0])
    assert at20 == pytest.approx(0.2 * 1000 * 145 / 290)


def test_the_shade_blast_and_shroud_are_read_at_one_level():
    """An UNDERCOUNT x1.96 at gem level 20: a level-10 blast (125%) stood against a level-20 Shroud (94%)."""
    blast, own, _how = supports.volatile_pct(20)
    assert (blast, own) == (245.0, 94.0) and blast / own / (125 / 94) == pytest.approx(1.96)
    assert supports.volatile_pct(10)[:2] == (123.0, 57.0)
    assert supports.volatile_pct(0)[:2] == (125.0, 94.0)
    assert len(supports.VOLATILE_MULT) == len(supports.SHROUD_MULT) == 40


def _volatile(skill: str, rates: dict, main: str = "Boneshatter", speed: float = 3.0):
    """supports.support_model of a build whose second group is `skill` with Volatile Shades; `rates`: {skill's place: useRates row}."""
    groups = [{"index": 1, "gems": [{"name": main}], "skills": [{"name": main}]}]
    group = {"index": 2, "gems": [{"name": skill, "level": 20}, {"name": "Volatile Shades"}],
             "skills": [{"name": skill}, {"name": "Shade Explosion"}]}
    if main == skill:
        groups = [{**group, "index": 1}]
    else:
        groups.append(group)

    def call(what, **kw):
        if what == "groups":
            return {"groups": groups, "mainSocketGroup": 1}
        if what == "useRates":
            return {"rates": [rates[k] for k in kw.get("actives") or [1]]}
        return {}
    build = SimpleNamespace(call=call, groups=lambda: groups, ctx=SimpleNamespace(gems={main: {"skillTypes": ["Attack"]}}, level=90))
    stats = {"Speed": speed, "HitChance": 100.0, "AverageHit": 100.0, "LedgerBaseMultiplier": 1.0}
    _mods, notes, added = supports.support_model(build, SimpleNamespace(name=main), stats)
    return added, next(n for n in notes if n["label"].startswith("Volatile Shades"))


def test_a_shade_blast_is_pobs_own_hit_once_a_shade():
    """An OVERCOUNT (POE2T37152): ticked, PoB's nonstop blast came on top. Now one blast a Shroud use, at PoB's own damage."""
    blast = {"name": "Shade Explosion", "speed": 0.5, "totalDPS": 20.0}  # (40 a blast)
    added, note = _volatile("Shroud", {1: {"name": "Shroud", "speed": 0.1, "cooldown": 10.0, "TotalDPS": 1.0}, 2: blast})
    assert added == pytest.approx(40 * 0.1, rel=0.15) and "PoB's own Shade Explosion" in note["basis"]


def test_shadow_assaults_shades_explode_too():
    """An UNDERCOUNT before (0): its Final Strike, every third use, creates a Shade."""
    blast = {"name": "Shade Explosion", "speed": 0.5, "totalDPS": 20.0}
    added, note = _volatile("Shadow Assault", {1: {"name": "Shadow Assault", "speed": 3.0}, 2: blast}, main="Shadow Assault")
    assert added == pytest.approx(3.0 / 3 * 40) and "Final Strike" in note["basis"]


def test_the_labyrinths_darts_follow_the_character_level():
    """An OVERCOUNT below character level 90: 116% is level 20's."""
    at = lambda level: infiltrator.dart_pct(SimpleNamespace(ctx=SimpleNamespace(level=level)))
    assert at(90) == (116.0, 20) and at(72) == (102.0, 17) and at(1) == (40.0, 1)
    assert at(0) == (116.0, 20)  # (unread: the project's level-20 rule)


@pytest.mark.parametrize("ticked_skill, parent", [("Shockwave", "Intimidate"), ("Shade Explosion", "Volatile Shades")])
def test_pobs_own_nonstop_entry_of_a_triggered_skill_is_out(ticked_skill, parent):
    """An OVERCOUNT (POE2T37151): Intimidate ticked added PoB's nonstop Shockwave, 50.98 -> 82.33 DPS; intimidate.py counts the
    two attacks a Warcry Empowers."""
    group = {"index": 2, "gems": [{"name": parent, "enabled": True}], "skills": [{"name": parent}, {"name": ticked_skill}]}
    build = SimpleNamespace(call=lambda what, **_: {"groups": [group]} if what == "groups" else {})
    notes = skills.helper_side_notes(build, {})
    assert {k: v for n in notes for k, v in n["full_dps"].items()} == {ticked_skill: 0.0}
    group["gems"][0]["name"] = "Raise Shield"  # (another gem's skill of that name isn't touched)
    assert skills.helper_side_notes(build, {}) == []


def test_bone_offerings_window_after_a_lost_shield_is_the_1_0_datas_own(monkeypatch):
    """An OVERCOUNT: PoB's 1.0 data gives the after-loss less at every gem level (-25 at 20); read back as quality, it made
    the 3 s window 4.7 s. 100 ms a quality point is already in the skill's own window stat (5 s at quality 20)."""
    from builder.search import models

    monkeypatch.delenv("POE2_RULES", raising=False)
    level_20 = {models.BONE_OFFERING_TAKEN: -25, models.BONE_OFFERING_THRESHOLD: 5, models.BONE_OFFERING_AFTER_LOSS: -25}
    want = (1.0, 0.75, 150.0, 8.0, 0.75)
    assert models.bone_offering_shield({**level_20, models.BONE_OFFERING_AFTER_MS: 3000}, 3000.0, 8.0) == pytest.approx((*want, 3.0))
    assert models.bone_offering_shield({**level_20, models.BONE_OFFERING_AFTER_MS: 5000}, 3000.0, 8.0) == pytest.approx((*want, 5.0))
