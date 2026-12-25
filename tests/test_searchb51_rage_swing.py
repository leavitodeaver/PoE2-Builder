"""SEARCHB51: a Rage that climbs all fight and the fight's length set each other (conditions.RAGE_SWING's note; THE USER's build
read 302,115 and 304,396 DPS in turn since TRAIN193): the settles come to rest where the two agree."""
import random
from types import SimpleNamespace

import pytest

from builder.search import conditions

VAR = conditions.RAGE_VAR


class _Stub:
    def __init__(self, held=None):
        self.active = {}
        self.build = SimpleNamespace(rage_held=held)


def settles(stub, read, rounds=12):
    """`rounds` settles of the reader `read`(the Rage PoB holds); the Rage written each round."""
    written = []
    for _ in range(rounds):
        have = (stub.active.get(VAR) or {}).get("value")
        found = conditions.Conditions._rage_edge_hold(stub, {VAR: (read(have or 0.0), "basis")})
        stub.active[VAR] = {"value": found[VAR][0], "evidence": found[VAR][1]}
        written.append(found[VAR][0])
    return written


def the_build(per_rage: float, pool: float = 14.5e6, base: float = 158_000.0):
    """The build's own loop: DPS = base + per_rage a Rage; the fight = pool / DPS; the Rage = _rage_ramp's average over it
    (1.2826 a second up to 30, nothing carried in: POE2T38609)."""
    def read(rage: float) -> float:
        fight = pool / (base + per_rage * rage)
        return 30.0 - conditions.ramp_deficit(30.0, 1.2825585114218259, 0.0, fight) / fight
    return read


@pytest.mark.parametrize("per_rage", [8_000.0, 18_900.0, 40_000.0])
def test_a_swinging_rage_comes_to_rest_where_the_fight_agrees(per_rage):
    read = the_build(per_rage)
    written = settles(_Stub(), read)
    assert max(written[8:]) - min(written[8:]) <= conditions.RAGE_SWING_REST
    if per_rage > 10_000:  # (a swing strong enough to step: the very same number, so a settle changes nothing)
        assert len(set(written[8:])) == 1
    assert read(written[-1]) == pytest.approx(written[-1], abs=0.002)  # and it is the agreeing point, not a side of the swing


def test_a_swing_that_never_dies_out_rests_too(monkeypatch):
    def read(rage):  # (a gain of exactly -1)
        return 31.0 - rage

    assert settles(_Stub(), read)[-1] == pytest.approx(15.5)
    monkeypatch.setattr(conditions, "RAGE_SWING", False)
    assert settles(_Stub(), read, rounds=6) == [31.0, 0.0, 31.0, 0.0, 31.0, 0.0]


@pytest.mark.parametrize("low, high, edge", [(39.96, 40.01, 40.0), (19.7, 20.1, 20.0), (19.95, 20.4, 20.0), (24.6, 25.05, 25.0)])
def test_a_flip_across_a_whole_rage_holds_its_lower_state(low, high, edge):
    written = settles(_Stub(), lambda r: low if r >= edge else high, rounds=16)
    assert set(written[10:]) == {low}


def test_a_smooth_swing_across_a_whole_rage_is_no_edge():
    """Before, a smooth swing of under half a Rage that crossed a whole one was held at its lower side (20.0 -> 19.8)."""
    stub = _Stub()
    stub.active[VAR] = {"value": 20.2}
    written = settles(stub, lambda r: 40.0 - r)
    assert written[-1] == pytest.approx(20.0, abs=0.001) and not hasattr(stub, "rage_edge")


def test_the_users_build_rests_on_the_rounded_steps_lower_side(monkeypatch):
    """(POE2T38614) Its readings: PoB's rounding lifts the damage 0.9% from 15.5 Rage up, and the charms lag a settle behind."""
    def build():
        held = [15.70]

        def read(rage):  # (Full DPS at the Rage held and the settle before's; the Rage its fight gives)
            full = (285_305.0 if rage >= 15.5 else 282_760.0) - (815.0 if held[0] >= 15.5 > rage else 0.0)
            held[0] = rage
            return 15.5514 - (full - 281_895.0) * 5.124e-5
        stub = _Stub()
        stub.active[VAR] = {"value": 15.70}
        return stub, read

    stub, read = build()
    written = settles(stub, read, rounds=14)
    assert len(set(written[6:])) == 1 and 15.45 < written[-1] < 15.5, written
    assert "rounded damage by a step" in stub.active[VAR]["evidence"]
    assert settles(stub, lambda r: 21.0, rounds=2) == [21.0, 21.0]  # (another build: read afresh)
    monkeypatch.setattr(conditions, "RAGE_SWING", False)
    assert len(set(settles(*build(), rounds=14)[8:])) > 1


@pytest.mark.parametrize("gain", [-0.3, -1.0, -3.0, -4.5])
@pytest.mark.parametrize("meet", [15.3, 15.99, 22.4])
def test_any_pull_comes_to_rest(gain, meet):
    """(as strong a pull as RAGE_SWING_MOST lets a step use, and a little more; THE USER's build pulls about once)"""
    written = settles(_Stub(), lambda r: min(30.0, max(0.0, meet + gain * (r - meet))), rounds=30)
    assert len(set(written[-5:])) == 1 and written[-1] == pytest.approx(meet, abs=0.09)


def test_a_rage_that_settles_by_itself_is_untouched(monkeypatch):
    for read in (lambda r: 20.0, lambda r: 10.0 + 0.6 * r, lambda r: 22.0 - 0.2 * r):
        monkeypatch.setattr(conditions, "RAGE_SWING", True)
        now = settles(_Stub(), read)
        monkeypatch.setattr(conditions, "RAGE_SWING", False)
        assert now == settles(_Stub(), read)


def test_a_changed_build_is_read_afresh():
    stub = _Stub()
    settles(stub, the_build(18_900.0))
    strong = the_build(18_900.0, base=400_000.0)
    written = settles(stub, strong, rounds=8)
    assert strong(written[-1]) == pytest.approx(written[-1], abs=0.002)
    assert settles(stub, lambda r: 30.0, rounds=3)[-1] == pytest.approx(30.0, abs=0.002)  # (the maximum all fight)


def held_at_a_step(low=19.55, high=20.02, edge=20.0):
    """A build held at the lower side of a flip across a whole Rage."""
    stub = _Stub()
    assert settles(stub, lambda r: low if r >= edge else high, rounds=16)[-1] == low and hasattr(stub, "rage_edge")
    return stub


def test_a_kept_change_that_reads_less_ends_the_hold():
    """(AUDIT112's A67-657) A change that moves the Rage by less than the hold's band kept the old build's, too high."""
    assert settles(held_at_a_step(), lambda r: 19.2, rounds=3) == [19.2] * 3


def test_a_hold_ends_once_pob_holds_another_rage():
    stub = held_at_a_step()
    stub.active[VAR] = {"value": 19.8}  # (another build's state put back: what the hold was read from is gone)
    assert settles(stub, lambda r: 19.8, rounds=2) == [19.8, 19.8] and not hasattr(stub, "rage_edge")


def test_no_build_near_a_held_one_is_read_too_high():
    """(A67-657) Made-up builds with a rounded step, each followed by one near it that settles by itself."""
    draw, holds = random.Random(51), 0
    for _ in range(400):
        meet, gain, jump = draw.uniform(12.0, 26.0), draw.uniform(-1.2, -0.3), draw.uniform(0.05, 0.4)
        stub = _Stub()
        settles(stub, lambda r: meet + gain * (r - meet) + (jump / 2 if r < meet else -jump / 2), rounds=14)
        holds += hasattr(stub, "rage_edge")
        near, pull = meet + draw.uniform(-0.45, 0.45), draw.uniform(-0.2, 0.3)
        assert settles(stub, lambda r: near + pull * (r - near), rounds=14)[-1] <= near + 0.02
    assert holds >= 20  # (it asks about builds that were held)


def test_a_step_never_leaves_the_two_readings():
    stub, before = _Stub(), None
    for raw in (12.0, 18.0, 11.0, 25.0, 3.0, 29.0, 2.0):
        after = settles(stub, lambda r, raw=raw: raw, rounds=1)[0]
        if before is not None:
            assert min(before, raw) - 1e-9 <= after <= max(before, raw) + 1e-9
        before = after


def test_the_guide_and_the_roar_read_the_same_rage():
    stub = _Stub(held=(1.0, "roar"))
    written = settles(stub, the_build(18_900.0), rounds=4)
    assert stub.build.rage_held[0] == written[-1]
    assert "where your Rage and the fight's length agree" in stub.active[VAR]["evidence"]


def test_a_rage_switched_off_forgets_the_swing():
    stub = _Stub()
    settles(stub, the_build(18_900.0))
    assert hasattr(stub, "rage_swing")
    assert conditions.Conditions._rage_edge_hold(stub, {}) == {}
    assert not hasattr(stub, "rage_swing")
