"""(FIX3, U441) Brink keeps a Unique enemy Primed for Stun from 70 % of its bar to the fight's end, and no stun of it ever comes
(27643583, SupportBrinkPlayerTwo: "Stun buildup caused by Supported Skills cannot reach 100%"); (U442) Greentusk in the main hand:
"All Hits count as Consuming the Parried Debuff"."""
import math

import pytest

from builder.preview import rules10
from builder.search import mechr1, models

BRINK = f"Flag:{models.MECH_BRINK}"
STUN = {"Speed": 2.0, "HitChance": 100.0, "HeavyStunBuildupAvg": 5.0}


def test_brink_primes_for_good_where_the_same_hits_would_stun():
    rate, _ = models.heavy_stun_rate(STUN)
    assert rate > 0 and models.brink_primed_after(STUN) == math.inf  # (no Brink: its stuns are counted)
    with_brink = {**STUN, BRINK: True}
    assert models.heavy_stun_rate(with_brink)[0] == 0
    after = models.brink_primed_after(with_brink)
    fill = models.own_stun_per_hit(STUN) * models.hits_per_second(STUN) * models.stun_uncold(STUN) * models.bosses.threshold_scale(STUN)
    assert after == pytest.approx(0.7 / fill)
    assert models.brink_primed_after({**with_brink, "HeavyStunBuildupAvg": 0}) == math.inf
    assert models.brink_primed_after({**with_brink, "Flag:CannotStun": True}) == math.inf


def test_moment_of_vulnerability_on_a_boss_kept_primed(monkeypatch):
    nova = models.Skill("Ice Nova")
    with_brink = {**STUN, BRINK: True}
    after = models.brink_primed_after(with_brink)
    mods, notes = models.moment_of_vulnerability_model(nova, with_brink, True, None, 0.65, fight=after + 35, radius=4.0)
    length = models.bosses.of(with_brink).heavy_stun_s
    made = 4  # at 70 % and 10, 20 and 30 s later
    up = (3 * length + min(length, 5.0)) / (after + 35)
    want = (1 + models.MOV_SHARE / 100 * up) * (1 - 0.65 * made / (after + 35)) - 1
    assert mods[0]["scale"] == pytest.approx(100 * want, rel=1e-3)
    assert "no stun ever empties it" in notes[0]["basis"]
    # the fight over before the bar stands at 70 %: none, as before
    assert models.moment_of_vulnerability_model(nova, with_brink, True, None, 0.65, fight=after * 0.9, radius=4.0)[0] == []
    monkeypatch.setattr(models, "BRINK_PRIMED", False)
    assert models.moment_of_vulnerability_model(nova, with_brink, True, None, 0.65, fight=after + 35, radius=4.0)[0] == []


def test_greentusk_in_the_main_hand_counts_every_hit(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    line = "All Hits count as Consuming the Parried Debuff while in your Main Hand"

    class Build:
        def __init__(self, source, **hands):
            self.source, self.hands = source, hands

        def call(self, name, **_):
            return {"lines": [{"text": " " + line, "source": self.source}]} if name == "sourceLines" else self.hands

    main, off = mechr1.HAND_OF["Weapon 1"], mechr1.HAND_OF["Weapon 2"]
    assert mechr1.greentusk_consumes(Build("item:Weapon 1", **{main: 90.0})) == 1.0
    assert mechr1.greentusk_consumes(Build("item:Weapon 1", **{main: 90.0, off: 90.0})) == 0.5
    assert mechr1.greentusk_consumes(Build("item:Weapon 2", **{main: 90.0, off: 90.0})) == 0.0
    monkeypatch.setattr(mechr1, "GREENTUSK_ALL", False)
    assert mechr1.greentusk_consumes(Build("item:Weapon 1", **{main: 90.0})) == 0.0
