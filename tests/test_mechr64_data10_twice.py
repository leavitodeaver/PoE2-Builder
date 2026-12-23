"""MECHR64: PoB's 1.0 game data already holds 1.0's numbers, so a patch-note correction on top of it counts the change twice.
Each case runs over both data sets: PoB's 0.5 data (the correction applies) and the 1.0 overlay (it doesn't)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from builder.search import conditions, models

SKILLS = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27491293" / "Data" / "Skills"


@pytest.fixture(autouse=True)
def _rules(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


def _data(monkeypatch, old: bool) -> None:
    monkeypatch.setattr(models, "POB_DATA_05", old)


def _set(file: str, skill: str) -> str:
    if not (SKILLS / file).exists():
        pytest.skip("no 1.0 PoB data here")
    text = (SKILLS / file).read_text(encoding="utf-8")
    at = text.index(f'skills["{skill}"]')
    end = text.find('\nskills["', at + 10)
    return text[at:end if end > 0 else None]


@pytest.mark.parametrize("old, gain, cap", [(True, 4.0, 15257.0), (False, 6.0, 22886.0)])
def test_plague_bearer_stores_6_percent_on_either_data(monkeypatch, old, gain, cap):
    """An OVERCOUNT: over the 1.0 data it stored 8%, up to 34,329."""
    _data(monkeypatch, old)
    buff = models.Skill("Plague Bearer", group=3, level_stats={models.PLAGUE_GAIN: gain, models.PLAGUE_CAP: cap})
    nova = models.Skill("Plague Bearer", group=3, cast_time=1.0, level_stats={models.PLAGUE_AREA: 6})
    mods, notes = models.plague_bearer_model(buff, nova, 10_000.0, radius=1.8, distance=2.0, boss_radius=1.0)
    cooldown = next(m["value"] for m in mods if m.get("key") == "cooldown")
    assert cooldown == pytest.approx(22886 / 600, rel=1e-4)
    assert "stores 6.0%" in notes[0]["basis"] and ("0.5 data" in notes[0]["basis"]) == old


def test_accelerated_growths_explosion_is_scaled_over_0_5_data_only(monkeypatch):
    """An OVERCOUNT: x1.35 (tier I) and x2.03 (Malignant Growth) on a hit that already had 1.0's base."""
    gems = [{"name": "Malignant Growth", "level": 20}]
    _data(monkeypatch, True)
    assert models.ag_damage_10(gems)[0] == pytest.approx(563 / 278)
    _data(monkeypatch, False)
    assert models.ag_damage_10(gems) == (1.0, "")
    assert re.search(r"\[20\] = \{ 225, 338,", _set("sup_int.lua", "TriggeredExplosiveGrowthPlayerTwo"))


def test_eye_of_winters_gain_is_halved_over_0_5_data_only(monkeypatch):
    """An UNDERCOUNT: the 1.0 data's 50% gain at half its share."""
    skill = conditions.EYE_OF_WINTER
    var = conditions.ELEMENT_GAIN_VARS[skill]
    stats = {"_main_skill": skill, "_element_gain": {"Fire": (0.8, "test")}}
    value = conditions._element_gain(var, "Fire")
    seen = []
    monkeypatch.setattr(conditions, "_box", lambda share, how: seen.append(share) or (True, how))
    for old in (True, False):
        _data(monkeypatch, old)
        value([], stats)
    assert seen == [pytest.approx(0.4), pytest.approx(0.8)]
    assert "eye_of_winter_damage_%_to_gain_as_element_per_ground_effect_type\", 50" in _set("act_int.lua", "EyeOfWinterPlayer")


def test_herald_of_bloods_magnitude_is_the_game_files(monkeypatch):
    text = _set("act_str.lua", "HeraldOfBloodPlayer")
    rows = dict(re.findall(r"\[(\d+)\] = \{ (\d+), statInterpolation = \{ 1, \}, actorLevel", text))
    assert rows and {int(k): float(v) for k, v in rows.items()} == {
        int(k): models.herald_bleed_magnitude(int(k)) for k in rows}
