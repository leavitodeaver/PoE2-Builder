"""MECHR29: FIXUP10's items for mech-r1 (known failures over the 1.0 overlay). Pure: no engine."""

from __future__ import annotations

import pytest

from builder.search import conditions, models


def test_find_weakness_1_0_gem_counts_its_stacks_with_no_more_to_cancel(monkeypatch):
    # (item 3, an UNDERCOUNT: the 1.0 gem has only the stacks stat, so a gate on the 0.5 MORE never opened)
    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, hits, notes = models.find_weakness_10(0.0, 0.3, 2.0, "Spark", stacks=5.0)
    assert mods == [] and notes and hits
    # 5 a hit x 2 hits/s x 8 s caps at 10; x the 30% Full Life share = 3 on average, over 8 s
    assert hits[0][1] == pytest.approx(10 * 0.3 / models.CRIT_WEAKNESS_SECONDS_10)
    assert models.find_weakness_10(0.0, 0.3, 2.0, "Spark") == ([], [], [])  # (neither stat: nothing)
    old = models.find_weakness_10(100.0, 0.3, 2.0, "Spark")  # (0.5 data: the MORE cancelled, 5 stacks as before)
    assert len(old[0]) == 1 and old[1] == hits


@pytest.mark.parametrize("text, kind", [
    ("Supports any Skill that Hits, giving it a chance to grant an Endurance Charge when causing a Heavy Stun. ", "stun"),
    ("Supports Skills that Hit, causing those Hits to Break Armour based on a portion of Physical damage dealt. On Fully "
     "Breaking Armour with Supported Skills, you have a chance to gain an Endurance Charge.", "break"),
    ("Supports Skills that Hit, causing the Skill to have a chance based on the target's Power to grant an Endurance "
     "Charge when Fully Breaking target Armour.", "break"),
])
def test_the_1_0_endurance_support_texts_reach_the_charge_model(text, kind):
    # (item 4, an UNDERCOUNT: the 1.0 descriptions matched no key, so 0 Endurance Charges from these supports)
    assert conditions.ENDURANCE_SUPPORT_TEXT.get(text.strip()) == kind


def test_enduring_impact_1_0_rate_from_the_main_skills_heavy_stuns(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    value = conditions.endurance_supports()["Enduring Impact II"]
    assert value == ("stun", pytest.approx(0.15 * models.BOSS_POWER))
    monkeypatch.setattr(models, "heavy_stun_rate", lambda stats: (0.1, "test"))
    rate, how = conditions.endurance_support_rate("stun", {"_endurance_supports": {"stun": (value[1], "Enduring Impact II")}})
    assert rate == pytest.approx(0.3) and "Enduring Impact II" in how


class _ParryBuild:
    def __init__(self, row):
        self.row = row

    def call(self, name, **kw):
        assert name == "parriedDuration"
        return {"skills": {"Parry": self.row}}


def test_parried_seconds_on_1_0_data_apply_pobs_own_multiplier(monkeypatch):
    # (item 1, an UNDERCOUNT: no base in the 1.0 Parry, so the 2 s fallback dropped every Parried Debuff Duration line)
    from builder.search import mecha2

    monkeypatch.delenv("POE2_RULES", raising=False)
    seconds, how = mecha2.parried_seconds(_ParryBuild({"ParryDebuffMod": 1.5, "DurationMore": 1.5}))
    assert seconds["Parry"] == pytest.approx(models.PARRIED_SECONDS * 1.5 * 1.5)
    # PoB's own figure wins where it gives one (0.5 data: the multiplier is already inside it)
    assert mecha2.parried_seconds(_ParryBuild({"ParryDebuffDuration": 3.0, "ParryDebuffMod": 1.5}))[0]["Parry"] == 3.0
    assert mecha2.parried_seconds(_ParryBuild({}))[0]["Parry"] == pytest.approx(models.PARRIED_SECONDS)
