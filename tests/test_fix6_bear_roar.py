"""(U516) The Wild Bear Spirit's Roar: the time it stands there is no Maul's, and the boss it Taunts is Intimidated."""
import pytest

from builder.search import models


def test_the_boss_is_intimidated_eight_of_twelve_seconds_while_the_bear_lives():
    assert models.bear_roar_intimidate()[0] == pytest.approx(8 / 12)
    up, how = models.bear_roar_intimidate(0.3)
    assert up == pytest.approx(0.2) and "UNVERIFIED" in how


def test_the_roar_takes_its_time_off_the_maul():
    (mod,), how = models.bear_roar_maul({"Cooldown": 5.0})
    assert (mod["name"], mod["type"]) == ("DPS", "MORE") and mod["value"] == pytest.approx(-100 * 1.333 / 12, abs=0.01)
    assert mod["skill"] == models.WILD_PROTECTOR and mod["minion"] and "1.33 s every 12 s" in how
    assert models.minion_alive_share(mod) is None  # (it isn't read as the share he is alive)
    (fast,), _ = models.bear_roar_maul({"Cooldown": 2.5})  # (a hundred percent more Cooldown Recovery: twice as often)
    assert fast["value"] == pytest.approx(2 * mod["value"], abs=0.01)
    assert models.bear_roar_maul({})[0][0]["value"] == pytest.approx(mod["value"])


def test_the_switch_gives_the_old_numbers(monkeypatch):
    monkeypatch.setattr(models, "BEAR_SPIRIT_ROARS", False)
    assert models.bear_roar_intimidate()[0] == 0 and models.bear_roar_maul({"Cooldown": 5.0}) == ([], "")
