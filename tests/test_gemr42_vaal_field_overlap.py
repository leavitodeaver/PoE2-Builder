"""GEMR42 (AUDIT106 A67-509): Vaal Standard's Blood Fields form at the Banner's spot and lie inside its area, so a boss
still in a field is in the area too: the area's stay and the field's stay overlap and aren't multiplied. Each field second
is weighed by the chance the boss hasn't left the field since the placing (GEMR41 restarted that clock at every field)."""
from __future__ import annotations

import math

import pytest

from builder.preview import knight


def test_exposure_without_escape_is_the_cover():
    for args in ((10.0, 4.0, 8.0), (12.5, 4.0, 8.0), (12.5, 4.0, 4.0), (12.5, 6.0, 8.0), (3.0, 4.0, 8.0), (10.0, 4.0, 0.0)):
        assert knight.vaal_field_exposure(*args) == pytest.approx(knight.vaal_field_cover(*args))


def test_exposure_weighs_each_field_by_the_boss_still_there():
    k = 0.1  # [0, 4] and [8, 10] over a 10 s window
    want = (1 - math.exp(-0.4)) / k + (math.exp(-0.8) - math.exp(-1.0)) / k
    assert knight.vaal_field_exposure(10.0, 4.0, 8.0, k) == pytest.approx(want)
    assert knight.vaal_field_exposure(10.0, 4.0, 8.0, k) < knight.vaal_field_cover(10.0, 4.0, 8.0)
    # GEMR41's per-field restart read the second field as if it formed under the boss: higher
    restart = 6.0 * (1 - math.exp(-k * 4)) / (k * 4)
    assert want < restart


def test_with_the_escape_read_the_area_stay_is_not_multiplied():
    sources = [{"uses": 0.05, "stands": 8.0, "window": 10.0, "stay": 0.8}]
    got = knight.vaal_field_uptime(sources, 4.0, 8.0, 0.0)
    assert got == pytest.approx(0.05 * 6.0)  # (the stay 0.8 is inside the field's own reading)
    assert knight.vaal_field_uptime(sources, 4.0, 8.0) == pytest.approx(0.05 * 6.0 * 0.8)  # (no escape read: as GEMR41)
    assert knight.vaal_field_uptime(sources, 4.0, 8.0, 0.1) == pytest.approx(
        0.05 * knight.vaal_field_exposure(10.0, 4.0, 8.0, 0.1))


def test_the_escape_rate_follows_stay_share(monkeypatch):
    from builder.search import bosses, conditions

    assert knight.vaal_field_escape(None) is None
    monkeypatch.setattr(bosses, "relocations", lambda stats, reading="headline", gain=True: (0.1, 5.0, "t"))
    monkeypatch.setattr(bosses, "hit_radius", lambda stats, reading="headline": (1.0, "t"))
    monkeypatch.setattr(conditions, "ground_surface_scale", lambda stats: 1.0)
    k, fixed, how = knight.vaal_field_escape({"x": 1})
    assert k == pytest.approx(0.1 * math.exp(-3.0 / 5.0)) and fixed == pytest.approx(0.1) and "3.0 m" in how
    # the same k as bosses.stay_share's: its share over one field's seconds matches the exposure of one field
    share, _ = bosses.stay_share({"x": 1}, 2.0, 4.0)
    assert knight.vaal_field_exposure(4.0, 4.0, 8.0, k) / 4.0 == pytest.approx(share)
    monkeypatch.setattr(bosses, "relocations", lambda *a, **k: 1 / 0)
    assert knight.vaal_field_escape({"x": 1}) is None


def test_the_fight_from_row_reads_the_builds_distance(monkeypatch):
    """(GEMR42, GEMR41's open row) the preview's stats carry no _main_types: the row read every main at the ranged 5 m.
    Now PoB's enemyDistance (the conditions' choice), else the main skill's natural distance (melee 2 m)."""
    from types import SimpleNamespace

    from builder.search import conditions, context

    monkeypatch.setattr(context, "skill_types_of", lambda ctx, name: ["Melee", "Attack"] if name == "Boneshatter" else [])
    unset = SimpleNamespace(call=lambda *a, **k: {"input": {}}, ctx=None)
    assert knight.fight_metres(unset, "Boneshatter", {}) == pytest.approx(conditions.MELEE_DISTANCE)
    assert knight.fight_metres(unset, "Spark", {}) == pytest.approx(conditions.RANGED_DISTANCE)
    chosen = SimpleNamespace(call=lambda *a, **k: {"input": {"enemyDistance": 35}}, ctx=None)
    assert knight.fight_metres(chosen, "Boneshatter", {}) == pytest.approx(3.5)
    assert knight.fight_metres(unset, "Spark", {"_distance_choice": (1.0, "t")}) == pytest.approx(1.0)
    row = knight.vaal_spot_rows({"x": 1}, 100.0, unset, "Boneshatter")
    assert "(2 m from the boss) 100.0 (inside the field's 2.0 m)" in row
