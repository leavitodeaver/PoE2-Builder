"""(FIX5, U707) What a Knight's Standard lays down lies scattered over the Banner's whole circle, so the boss meets a few of them."""
import math
import random
from types import SimpleNamespace

import pytest

from builder.preview import knight
from builder.preview import master_at_arms as maa
from builder.search import assumptions, bosses, missing10

BANNER = [{"name": "War Banner", "uses": 0.1, "stands": 10.0, "charging": 0.0, "window": 10.0, "stay": 1.0}]


def test_the_share_is_what_a_throw_of_the_dice_gives():
    """A still boss, and one walking a straight line out of the middle: counted over scattered stones."""
    dice, area, reach = random.Random(7), 6.0, 1.2
    stones = [(area * math.sqrt(dice.random()), dice.random() * math.tau) for _ in range(60000)]
    still = sum(r <= reach for r, _ in stones) / len(stones)
    assert knight.touch_share(reach, area) == pytest.approx(still, abs=0.004)
    length = 4.0  # (one move of 4 m: the stones within 1.2 m of its line, or of where it began)
    met = sum(r <= reach or (0 <= r * math.cos(a) <= length and abs(r * math.sin(a)) <= reach) for r, a in stones) / len(stones)
    strip = 2 * reach * length / (math.pi * area ** 2)
    assert met == pytest.approx(still + strip, abs=0.03)  # (the strip, a little less where it overlaps the first spot)
    # moves with exponential lengths, one in the window: the same strip at their mean length inside the circle
    mean = length * (1 - math.exp(-area / length))
    want = 1 - (1 - knight.touch_share(reach, area)) * math.exp(-0.1 * 10 * 2 * reach * mean / (math.pi * area ** 2))
    assert knight.touch_share(reach, area, 0.1, length, 10.0) == pytest.approx(want)
    assert knight.touch_share(reach, area) < knight.touch_share(reach, area, 0.1, length, 10.0, aged=True) < want
    assert knight.touch_share(9.0, area) == 1.0


def _standard(monkeypatch, standard, radius=61.0, boss=(0.3, 0.1, 5.0), spread=True):
    """The chosen Standard under a Banner of `radius` (tenths of a metre, PoB's unit), the boss (hit radius, moves a second, metres each)."""
    rune_rates = []
    monkeypatch.setattr(knight, "STANDARD_SPREAD", spread)
    monkeypatch.setattr(knight, "standard_sources", lambda *a: (BANNER, ["stub"]))
    monkeypatch.setattr(knight, "_recovery", lambda b: (1.0, "stub"))
    monkeypatch.setattr(knight, "knight_level", lambda b: 15)
    monkeypatch.setattr(maa, "granted_weapon_hit", lambda *a, **k: (100.0, "stub"))
    monkeypatch.setattr(knight, "flat_attack_hit", lambda *a, **k: (100.0, "stub"))
    monkeypatch.setattr(missing10, "runemark_allies", lambda b, rate: (rune_rates.append(rate) or [], "none"))
    monkeypatch.setattr(assumptions, "warcries_used_recently", lambda b: (4.0, "stub", None))
    monkeypatch.setattr(bosses, "hit_radius", lambda stats, reading="headline": (boss[0], "stub"))
    monkeypatch.setattr(bosses, "relocations", lambda stats, reading="headline", gain=True: (boss[1], boss[2], "stub"))

    def call(what, **kw):
        return {"sets": [{"AreaOfEffectRadius": radius}]} if what == "setRates" else {"skills": [], "groups": []}

    build = SimpleNamespace(call=call, groups=lambda: [{"index": 1, "skills": [{"name": "War Banner"}]}])
    _, notes, added = knight.standard_model(build, "Boneshatter", standard, {"Bannerlord"}, {}, {"_boss": None})
    return added, notes[-1], rune_rates


def test_a_still_boss_sets_off_the_runemarks_he_stands_on(monkeypatch):
    made = 0.1 * (6 + 10 / 0.75)
    added, note, rates = _standard(monkeypatch, "Kalguuran Standard", boss=(0.3, 0.0, 0.0))
    assert added == pytest.approx(made * (0.8 / 6.1) ** 2 * 100) and rates == [pytest.approx(made * (0.8 / 6.1) ** 2)]
    assert "every one set off: 193" in note["basis"] and "War Banner's 6.1 m" in note["basis"]
    moving = _standard(monkeypatch, "Kalguuran Standard")[0]
    assert added < moving < 0.15 * made * 100  # (his moves carry him over some more)
    smaller = _standard(monkeypatch, "Kalguuran Standard", radius=40.0, boss=(0.3, 0.0, 0.0))[0]
    assert smaller == pytest.approx(added * (6.1 / 4.0) ** 2)  # (a smaller Banner lays them closer)
    assert _standard(monkeypatch, "Kalguuran Standard", spread=False)[0] == pytest.approx(made * 100)


def test_the_stones_go_off_where_they_lie(monkeypatch):
    still, moving = (_standard(monkeypatch, "Karui Standard", boss=b)[0] for b in ((0.3, 0.0, 0.0), (0.3, 0.1, 0.1)))
    assert still == pytest.approx(0.1 * (3 + 10 / 1.4) * (1.3 / 6.1) ** 2 * 100) and moving == pytest.approx(still, rel=1e-3)
    assert _standard(monkeypatch, "Karui Standard", spread=False)[0] == pytest.approx(0.1 * (3 + 10 / 1.4) * 100)


def test_a_grown_whirlwind_reaches_further(monkeypatch):
    added, note, _ = _standard(monkeypatch, "Maraketh Standard", boss=(0.3, 0.0, 0.0))
    made, full = 0.1 * (3 + 10 / 2.2), knight.maraketh_stage3_rate(BANNER, 3, 2.2, 1.0)
    assert added == pytest.approx((full * (2.7 / 6.1) ** 2 + (made - full) / 4 * (2.1 / 6.1) ** 2) * 100)
    assert "you lead him into every one" in note["basis"]


def test_blood_fields_hold_him_by_their_share_of_the_circle(monkeypatch):
    share = (2.3 / 6.1) ** 2
    # 10 s: the opening pair for 4 s, one more from 8 s on; a boss that stays
    assert knight.vaal_field_scattered(10.0, 4.0, 8.0, share) == pytest.approx(4 * (1 - (1 - share) ** 2) + 2 * share)
    assert knight.vaal_field_scattered(10.0, 4.0, 8.0, 1.0) == pytest.approx(knight.vaal_field_cover(10.0, 4.0, 8.0))
    assert knight.vaal_field_scattered(10.0, 4.0, 8.0, share, 0.1) < knight.vaal_field_scattered(10.0, 4.0, 8.0, share)
    assert knight.vaal_field_scattered(10.0, 4.0, 1.0, 0.1) <= 10 * (1 - 0.9 ** 3)  # (at most three lie at once)
    new, note, _ = _standard(monkeypatch, "Vaal Standard", boss=(0.3, 0.0, 0.0))
    old, _, _ = _standard(monkeypatch, "Vaal Standard", boss=(0.3, 0.0, 0.0), spread=False)
    assert new / old == pytest.approx((4 * (1 - (1 - share) ** 2) + 2 * share) / 6) and "every field at the pole" in note["basis"]


def test_without_a_radius_the_level_20_banner_counts():
    metres, how = knight.banner_area(SimpleNamespace(groups=lambda: 1 / 0))
    assert metres == pytest.approx(6.1) and "level-20" in how
