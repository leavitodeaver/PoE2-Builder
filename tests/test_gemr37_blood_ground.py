"""(GEMR37, AUDIT101 A67-400, an OVERCOUNT after the mech-r1 merge) Blade Plunge's Blood Ground (mech-r1's
build.plunge_blood_ground, scored alone), Knight's Vaal Standard Blood Fields and Blood Pool: only the strongest Blood
Ground applies (RESEARCH120 B33), so the three together add blood_ground_dps of all three, not their sum."""
from types import SimpleNamespace

import pytest

from builder.preview import knight
from builder.search import r10_gemr1
from tests.test_knight import BANNER_ALLOC, _build


def test_the_three_makers_add_up_to_the_strongest_ground_reading():
    plunge, vaal, pool = (40.0, 0.5), (30.0, 0.6), (20.0, 0.8)
    vaal_beyond = r10_gemr1.blood_ground_dps([vaal, plunge]) - r10_gemr1.blood_ground_dps([plunge])
    pool_beyond, _ = r10_gemr1.blood_pool_model(pool[0], 1.0, pool[1], "test", 0.0,
                                                [(vaal[0], vaal[1], "Vaal"), (plunge[0], plunge[1], "Plunge")])
    total = plunge[0] * plunge[1] + vaal_beyond + pool_beyond
    assert total == pytest.approx(r10_gemr1.blood_ground_dps([plunge, vaal, pool]))
    assert total < plunge[0] * plunge[1] + vaal[0] * vaal[1] + pool[0] * pool[1]


def _vaal(monkeypatch, plunge):
    from builder.search import conditions
    monkeypatch.setattr(conditions, "boss_in_presence", lambda build, texts=None: {"_boss_in_presence": True})
    stats = {"AverageHit": 1000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.0, "Speed": 2.0}
    build = _build()
    build.knight_alloc = {"nodes": list(BANNER_ALLOC), "standard": "Vaal Standard", "crusade": 1}
    build.plunge_blood_ground = plunge
    _mods, notes, added = knight.knight_model(build, SimpleNamespace(name="Boneshatter"), stats)
    return build, next(n for n in notes if n["label"].startswith("Bannerlord")), added


@pytest.mark.usefixtures("old_tree")
def test_the_vaal_fields_add_only_beyond_blade_plunges_ground(monkeypatch):
    build, row, _ = _vaal(monkeypatch, None)
    dot, up = build.vaal_blood_ground
    alone = float(row["value"].split()[0].replace(",", ""))
    assert alone == pytest.approx(dot * up, abs=1)
    plunge = (dot * 2, 0.5, 0.0)  # (a stronger ground half the fight)
    build, row, _ = _vaal(monkeypatch, plunge)
    beyond = r10_gemr1.blood_ground_dps([(dot, up), plunge[:2]]) - r10_gemr1.blood_ground_dps([plunge[:2]])
    assert float(row["value"].split()[0].replace(",", "")) == pytest.approx(beyond, abs=1)
    assert beyond < dot * up and "Blade Plunge's Blood Ground" in row["basis"] and "B33" in row["basis"]
