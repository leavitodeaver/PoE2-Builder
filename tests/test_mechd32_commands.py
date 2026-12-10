"""(MECHD32, the manager's 01:55 item (c)) A Command with a hit model of its own whose presses a Command reader also
reads is pressed at the rate command_press_time charges (the search's choice), its time charged once, one button."""
import pytest

from builder.search import models


def _skills():
    main = models.Skill("Fireball", group=1)
    sniper = models.Skill("Skeletal Sniper Minion", group=2, summon={"limit": 2, "persistent": True})
    brute = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 1, "persistent": True})
    return main, sniper, brute


def test_read_rates_follow_the_readers():
    main, sniper, brute = _skills()
    alone = models.command_read_rates([main, sniper, brute], main, general=False)
    assert models.SNIPER not in alone and models.SKELETAL_BRUTE in alone  # (the Brutes: Intimidate, always read)
    read = models.command_read_rates([main, sniper, brute], main, general=True)
    rows, fit = models._command_rows([main, sniper, brute], True)
    want = next(one + (rate - one) * fit for rate, one, _, _, _, m in rows if m == models.SNIPER)
    assert read[models.SNIPER] == pytest.approx(want)
    for kind in (models.SNIPER, models.MIST_RAVEN, models.AZMERIAN_WOLF):
        assert kind in models.COMMAND_CHOOSABLE


def test_a_read_rate_counts_the_gross_and_charges_no_time():
    hunt = {"AverageDamage": 100.0, "Cooldown": 15.0}
    # (alone: a huge main skill makes it a net loss, so 0)
    dps, mods, notes = models.eternal_hunt_model(hunt, 1e6, 0.0)
    assert dps == 0 and "net loss" in notes[0]["basis"]
    dps, mods, notes = models.eternal_hunt_model(hunt, 1e6, 0.0, read_rate=0.1)
    assert dps == pytest.approx(models.ETERNAL_HUNT_HITTING * 100.0 * 0.1)
    assert not any(m.get(models.TIME_DEDUCTED) for m in mods)
    assert notes[0]["uses"] == pytest.approx(0.1)
    zero, mods, notes = models.eternal_hunt_model(hunt, 0.0, 0.0, read_rate=0.0)
    assert zero == 0 and mods == [] and "not pressed" in notes[0]["basis"]
    dive = {"AverageDamage": 500.0, "Cooldown": 12.0}
    dps, mods, _ = models.mist_raven_model(dive, 1e6, 0.0, 0.0, read_rate=0.05)
    assert dps == pytest.approx(500.0 * 0.05)
    assert not any(m.get(models.TIME_DEDUCTED) for m in mods)
    roar = {"AverageDamage": 300.0, "Cooldown": 8.0}
    dps, mods, _ = models.shattering_roar_hit_model(roar, 1e6, 0.0, 1.0, "test", None, read_rate=0.2)
    assert dps > 0 and not any(m.get(models.TIME_DEDUCTED) for m in mods)
    impact, cloud = {"AverageDamage": 200.0, "Cooldown": 6.0}, {}
    dps, mods, notes = models.sniper_gas_arrow_model(impact, cloud, {}, 0.0, "", False, 0.0, 1e6, 0.0, read_rate=0.25)
    assert dps == pytest.approx(200.0 * 0.25) and notes[0]["uses"] == pytest.approx(0.25)
    assert not any(m.get(models.TIME_DEDUCTED) for m in mods)
