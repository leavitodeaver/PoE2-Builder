"""MECHR12 (PARSE12's routed OVERCOUNT): 'when you Consume a Corpse' charge gains read at the corpses the build's own
consumers take (its corpse skills, Briskwrap's tick), not at every killed add (models.CORPSE_FLOW's note)."""
import pytest

from builder.search import conditions, flasks, models

BRISK_FRENZY = "25% chance to gain a Frenzy Charge when you Consume a Corpse"
PROFANE = ("Mark a Corpse with a profane rune, dealing Chaos damage over time to nearby enemies. When the ritual is "
           "complete the Corpse is consumed and you gain a Power Charge.")
DEVOUR = ("Shapeshift into a Wyvern and devour a Corpse or Cullable enemy, and additional nearby Corpses. For each enemy "
          "or corpse devoured, you regenerate life and gain a Power Charge. If the target is far enough away, you will "
          "leap to them and damage nearby enemies where you land. Targeting nearby enemies or corpses will not perform "
          "a leap or a Slam.")
KILLS = (2.0, 2.0, "the preset's adds")


def _flow(consumers, supply=2.0, texts=()):
    rows = [(n, u, models.DEVOUR_CORPSES_A_USE if n == "Devour" else 1.0) for n, u in consumers]
    tick = flasks.brisk_consumes(list(texts), supply, sum(u * e for _, u, e in rows))
    return models.corpse_flow(rows, supply, supply, tick, "test supply")


def test_briskwrap_alone_reads_its_tick_not_every_kill():
    flow = _flow([], texts=["Consume a Corpse in your Presence every 3 seconds"])
    rate, how = conditions._charge_rate_uncapped(BRISK_FRENZY, "Frenzy", {"_kills": KILLS, "_corpse_flow": flow})
    assert rate == pytest.approx(0.25 / 3)
    assert "Briskwrap" in how


def test_no_flow_keeps_the_old_reading():
    rate, _ = conditions._charge_rate_uncapped(BRISK_FRENZY, "Frenzy", {"_kills": KILLS})
    assert rate == pytest.approx(0.5)


def test_corpse_skills_plus_tick_capped_by_supply():
    texts = ["Consume a Corpse in your Presence every 3 seconds"]
    flow = _flow([("Profane Ritual", 0.5)], texts=texts)
    rate, _ = conditions._charge_rate_uncapped(BRISK_FRENZY, "Frenzy", {"_kills": KILLS, "_corpse_flow": flow})
    assert rate == pytest.approx(0.25 * (0.5 + 1 / 3))
    # skills asking more than the supply share it pro rata; the tick finds none spare
    flow = _flow([("Profane Ritual", 3.0), ("Bone Offering", 1.0)], texts=texts)
    assert flow["taken"]["Profane Ritual"] == pytest.approx(1.5)
    assert models.corpse_consume_events(flow)[0] == pytest.approx(2.0)


def test_profane_ritual_reads_its_own_consumes():
    flow = _flow([("Profane Ritual", 0.4), ("Bone Offering", 1.0)])
    rate, _ = conditions._charge_rate_uncapped(PROFANE, "Power", {"_kills": KILLS, "_corpse_flow": flow})
    assert rate == pytest.approx(0.4)
    rate, _ = conditions._charge_rate_uncapped(PROFANE, "Power", {"_kills": KILLS, "_corpse_flow": _flow([])})
    assert rate == 0.0


def test_devour_capped_by_its_own_uses():
    flow = _flow([("Devour", 0.2)], supply=5.0)
    stats = {"_kills": (5.0, 5.0, "adds"), "_corpse_flow": flow}
    rate, _ = conditions._charge_rate_uncapped(DEVOUR, "Power", stats)
    assert rate == pytest.approx(0.2 * models.DEVOUR_CORPSES_A_USE)


def test_lone_boss_reads_zero():
    flow = _flow([("Profane Ritual", 1.0)], supply=0.0, texts=["Consume a Corpse in your Presence every 3 seconds"])
    rate, _ = conditions._charge_rate_uncapped(BRISK_FRENZY, "Frenzy", {"_kills": (0.0, 0.0, ""), "_corpse_flow": flow})
    assert rate == 0.0
