"""FIX5, U502: the time your rolls, Light Stuns and other presses take is no part of a cooldown skill's own use."""
import inspect

import pytest

from builder.search import models
from builder.search.models import Skill


@pytest.fixture(autouse=True)
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(models, "COOLDOWN_LOST_TIME", True)


def _skill():
    return Skill("Frost Bomb", 2, spell=True, cooldown=3.0)


def _row(cast_rate, **extra):
    return {"index": 2, "active": 1, "name": "Frost Bomb", "cooldown": 3.0, "castRate": cast_rate,
            "cooldownRecoveryMod": 1.0, "repeats": 1, **extra}


LOST = [models.your_time(0.25, "RedFlashMoves"), models.your_time(0.2, "LightStunned"),
        models.line(models.TIME_LINE, -50.0, skill="Frost Bomb")]


def test_the_share_of_each_line_of_lost_time():
    assert models.time_left_for(LOST, "Frost Bomb") == pytest.approx(0.75 * 0.8 * 0.5)
    # (another skill doesn't read the main's own line; the rolls and stuns reach it)
    assert models.time_left_for(LOST, "Comet") == pytest.approx(0.6)
    assert models.time_left_for([], "Frost Bomb") == models.time_left_for(None, "Frost Bomb") == 1.0


def test_real_speed_lines_stay_in_the_use():
    real = [models.raw_mod("Speed", "MORE", -30.0, tag="BossChill"),
            models.raw_mod("Speed", "MORE", -20.0, "Frost Bomb"),
            models.line(models.TIME_LINE, 30.0, skill="Frost Bomb"),
            {**models.line(models.TIME_LINE, -30.0, skill="Frost Bomb"), models.PLAYER_TIME_KEY: False}]
    assert models.time_left_for(real, "Frost Bomb") == 1.0


def test_only_the_use_itself_is_added_to_the_cooldown():
    # a 1 s use, 70% of the time lost: PoB's CastRate 0.3. The cycle is 3 s + 1 s, not 3 s + 3.33 s
    mods, notes = models.cooldown_at_effect_1_0(_skill(), _row(0.3), 0.3)
    assert mods[0]["value"] == pytest.approx(1.0)
    assert "every 4.00 s" in notes[0]["value"] and "inside the use: a use every 6.33 s" in notes[0]["basis"]
    assert models.cooldown_at_effect_1_0(_skill(), _row(0.3))[0][0]["value"] == pytest.approx(1 / 0.3, abs=1e-3)


def test_time_that_does_not_fit_beside_the_cooldown_still_costs_uses():
    # 90% lost: 1 s of use is left in 10 s, longer than the 4 s cycle: PoB's own CastRate holds it
    _, notes = models.cooldown_at_effect_1_0(_skill(), _row(0.1), 0.1)
    assert "every 10.00 s" in notes[0]["value"]


def _call(row):
    def call(method, **kw):
        if method == "groups":
            return {"groups": [{"index": 2, "skills": [{"name": "Frost Bomb"}]}]}
        return {"rates": [row]}
    return call


def test_the_model_reads_the_installed_lines(monkeypatch):
    left = models.time_left_for(LOST, "Frost Bomb")
    mods, _ = models.cooldown_at_effect_mods(_call(_row(left)), [_skill()], LOST)
    assert mods[0]["value"] == pytest.approx(1.0)
    monkeypatch.setattr(models, "COOLDOWN_LOST_TIME", False)  # (the switch: as before)
    mods, notes = models.cooldown_at_effect_mods(_call(_row(left)), [_skill()], LOST)
    assert mods[0]["value"] == pytest.approx(1 / left, abs=1e-3) and "runs beside" not in notes[0]["basis"]


def test_a_later_round_gives_the_same_seconds():
    # (PoB's cooldown then holds the added second; the value doesn't move)
    left = models.time_left_for(LOST, "Frost Bomb")
    row = {**_row(left), "cooldown": 4.0, "cooldownAdded10": 1.0}
    mods, notes = models.cooldown_at_effect_mods(_call(row), [_skill()], LOST)
    assert mods[0]["value"] == pytest.approx(1.0) and "+ 3.00 s" in notes[0]["basis"]


def test_the_assumptions_hand_their_lines_over():
    from builder.search import assumptions
    assert assumptions.TARGET_WALK_TAG in models.LOST_TIME_TAGS and assumptions.BREACH_WALK_TAG in models.LOST_TIME_TAGS
    assert "cooldown_at_effect_mods(build.call, found, self.mods)" in inspect.getsource(assumptions)
