"""(MECHC101) COV74's two routed hooks: conditions._charge_rate gives a line naming several charge kinds joined by "or"
each kind its share of ONE charge, and reads "Enemies Hitting you have N% chance to gain ..." as the enemy's gain;
flasks.uses_per_second adds an item's own "N% Chance to gain a Charge when you kill an enemy". The helpers are COV-A's
(cov72-dev 00a6d083 / 76251ddc), read through getattr / globals(): the wiring tests stand them in when this tree lacks
them; the real-helper tests run only where the train carries them."""
from dataclasses import replace

import pytest

from builder.search import conditions, flasks, models

KILL = "13% chance to gain a Power, Frenzy, or Endurance Charge on kill"
ENEMY = "Enemies Hitting you have 10% chance to gain an Endurance, Frenzy or Power Charge"
STATS = {"_kills": (1.0, 1.0, "1 kill/s"), "Speed": 2.0}


def _stand_in(monkeypatch):
    """COV-A's contract: 1 / the kinds named in an 'or' list naming the kind; the enemy's gain is not yours."""
    import re

    def share(text, kind):
        m = re.search(r"((?:(?:Power|Frenzy|Endurance),?\s+)+or\s+(?:Power|Frenzy|Endurance))\s+Charge", text, re.I)
        named = {k for k in ("Power", "Frenzy", "Endurance") if m and k in m.group(1)}
        return 1 / len(named) if kind in named and len(named) > 1 else 1.0
    monkeypatch.setattr(models, "one_of_charge_share", share, raising=False)
    monkeypatch.setattr(models, "enemy_gains_charge", lambda t: t.strip().startswith("Enemies Hitting you"),
                        raising=False)


def test_the_charge_reader_takes_one_charge_of_the_kinds_named(monkeypatch):
    monkeypatch.delattr(models, "one_of_charge_share", raising=False)
    monkeypatch.delattr(models, "enemy_gains_charge", raising=False)
    whole = conditions._charge_rate(KILL, "Power", STATS)
    assert whole is not None and whole[0] > 0  # (without COV-A's helpers: as before)
    _stand_in(monkeypatch)
    for kind in ("Power", "Frenzy", "Endurance"):
        got = conditions._charge_rate(KILL, kind, STATS)
        assert got is not None and got[0] == pytest.approx(whole[0] / 3)
        assert "ONE charge" in got[1]
    assert conditions._charge_rate(ENEMY, "Power", STATS) is None
    single = "10% chance to gain an Endurance Charge on kill"
    monkeypatch.delattr(models, "one_of_charge_share")
    before = conditions._charge_rate(single, "Endurance", STATS)
    _stand_in(monkeypatch)
    assert conditions._charge_rate(single, "Endurance", STATS) == before  # (a single kind: untouched)


def test_the_share_is_taken_once_when_the_main_skill_cannot_gain_power(monkeypatch):
    _stand_in(monkeypatch)
    stats = {**STATS, "_main_no_power": "Flicker Strike", "_rolling": 0.5}
    plain = conditions._charge_rate(KILL, "Power", {**STATS, "Speed": 0.0, "CritChance": 0.0})
    got = conditions._charge_rate(KILL, "Power", stats)
    assert plain is not None and got is not None
    assert got[0] == pytest.approx(plain[0] * 0.5)  # (x 1/3 once, inside plain; x the away share)


@pytest.mark.skipif(not hasattr(models, "one_of_charge_share"), reason="COV-A's 00a6d083 not in this tree")
def test_with_cov_as_own_helpers():
    whole = conditions._charge_rate_shared(KILL, "Frenzy", STATS)
    got = conditions._charge_rate(KILL, "Frenzy", STATS)
    assert whole is not None and got is not None and got[0] == pytest.approx(whole[0] / 3)
    assert conditions._charge_rate(ENEMY, "Frenzy", STATS) is None


def _charm_gain(**kw):
    gain = flasks.Charges()
    return replace(gain, **kw)


def test_a_charms_own_charge_on_kill_feeds_its_uses(monkeypatch):
    info = {"kind": "Charm", "chargesMax": 40, "chargesUsed": 20, "duration": 4.0}
    raw = "25% Chance to gain a Charge when you kill an enemy"
    gain = _charm_gain(add_kills=2.0, charm_gain_inc=50.0)
    monkeypatch.delitem(flasks.__dict__, "local_kill_charges", raising=False)
    before = flasks.uses_per_second(info, gain, raw, None)
    monkeypatch.setitem(flasks.__dict__, "local_kill_charges", lambda text, g: 0.25 * g.add_kills if text else 0.0)
    after = flasks.uses_per_second(info, gain, raw, None)
    used = flasks.charges_per_use(info, gain)
    assert used > 0
    assert after[0] == pytest.approx(min(before[0] + 0.25 * 2.0 * 1.5 / used, 1 / 4.0))
    lone = _charm_gain(add_kills=0.0)  # (a lone boss: no kills, no charge from the line)
    with_line = flasks.uses_per_second(info, lone, raw, None)[0]
    monkeypatch.delitem(flasks.__dict__, "local_kill_charges")
    assert with_line == pytest.approx(flasks.uses_per_second(info, lone, raw, None)[0])
