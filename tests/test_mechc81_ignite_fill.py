"""MECHC81 (RESEARCH75's R75-2; conditions.RAGE_IGNITE_FILL's note): "Gain N Rage when your Hit Ignites" rolls Sudden
Infuriation; the build's Hit sources share one roll per Rage-gaining Hit, at most 2 a second."""
import pytest

from builder.search import conditions as c

IGNITE = "Gain 1 Rage when your Hit Ignites a target"


def stats(**extra):
    return {"Speed": 3.0, "HitChance": 100, "MaximumRage": 30, "CritChance": 50, "IgniteChancePerHit": 40,
            "_main_types": {"Attack", "Melee"}, c.RAGE_FILL_ON_HIT_KEY: 0.16, c.RAGE_FILL_HELD_KEY: 20.0, **extra}


def test_ignite_rage_rolls_the_fill():
    st = stats(IgniteChancePerHit=1.6)  # (FIX1, U324: and the 38.4% that stands on the boss, 8 s x 3 hits/s x 1.6%)
    gain, events, how = c._rage_gain(IGNITE, st, True)
    assert events == pytest.approx(1.2)  # 3 hits/s x 40% Ignite chance
    assert gain / events == pytest.approx(1 + 0.16 * (30 - 20 - 1))
    assert "top up" in how and st["_rage_own_events"] == pytest.approx(1.2)


def test_ignite_row_off(monkeypatch):
    monkeypatch.setattr(c, "RAGE_IGNITE_FILL", False)
    st = stats()
    gain, events, _ = c._rage_gain(IGNITE, st, True)
    assert gain == pytest.approx(events * 1.0) and not st.get("_rage_own_events")


def test_one_roll_per_hit_shared_across_lines():
    st = stats()
    on_hit = c._rage_gain("Gain 1 Rage on Hit", st, True)   # 2 gains/s (the 0.5 s cap): rolls on all of them
    ignite = c._rage_gain(IGNITE, st, True)                  # its Hits already rolled: no roll of its own
    assert on_hit[0] / on_hit[1] == pytest.approx(1 + 0.16 * 9)
    assert ignite[0] == pytest.approx(ignite[1] * 1.0)
    assert st["_rage_own_events"] == pytest.approx(2.0)
    assert "rolls on 0.00" in ignite[2]
