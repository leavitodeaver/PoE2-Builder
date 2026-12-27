"""(GEMR41, RESEARCH131 Q5, an OVERCOUNT) Vaal Standard's Blood Fields form in the placed Banner's area, 2 on placing then
one every 8 s over Cooldown Recovery, each lasting KeywordPopups BloodGround's 4 s default: a field stands under the boss
only part of a Banner's life, not "whenever the Banner stands"."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.preview import knight
from builder.search import conditions
from tests.test_knight import engine  # noqa: F401 (the real-PoB fixture)


def test_a_banners_fields_cover_the_opening_pair_then_4_s_of_every_8():
    # 10 s Banner: [0, 4] (the pair, one span), [8, 10] -> 6 s
    assert knight.vaal_field_cover(10.0, 4.0, 8.0) == pytest.approx(6.0)
    # 12.5 s: [0, 4] + [8, 12] -> 8 s
    assert knight.vaal_field_cover(12.5, 4.0, 8.0) == pytest.approx(8.0)
    # recovery x2 (a field every 4 s) or a field as long as the gap: the whole window
    assert knight.vaal_field_cover(12.5, 4.0, 4.0) == pytest.approx(12.5)
    # Persistent Ground's +50% (6 s fields) against 8 s: [0, 6] + [8, 12.5]
    assert knight.vaal_field_cover(12.5, 6.0, 8.0) == pytest.approx(10.5)
    assert knight.vaal_field_cover(3.0, 4.0, 8.0) == pytest.approx(3.0)
    assert knight.vaal_field_cover(0.0, 4.0, 8.0) == 0.0
    assert knight.vaal_field_cover(10.0, 4.0, 0.0) == pytest.approx(4.0)


def test_the_uptime_weighs_placements_and_the_boss_in_the_banners_area():
    sources = [{"uses": 0.05, "stands": 10.0, "window": 10.0, "stay": 0.8},
               {"uses": 0.02, "stands": 12.5, "window": 12.5, "stay": 1.0}]
    got = knight.vaal_field_uptime(sources, 4.0, 8.0)
    assert got == pytest.approx(0.05 * 6.0 * 0.8 + 0.02 * 8.0)
    # the old reading (whenever the Banner stands) is higher
    assert got < knight.standard_uptime(sources)
    # a stand-in source without window / stay reads its stands, stay 1; capped at 1
    assert knight.vaal_field_uptime([{"uses": 1.0, "stands": 10.0}], 4.0, 8.0) == 1.0


def test_the_field_seconds_read_ground_surface_duration_from_the_banners_supports():
    rows = {"skills": [{"name": "War Banner", "supportStats": {"ground_effect_duration_+%": 50}},
                       {"name": "Boneshatter", "supportStats": {"ground_effect_duration_+%": 200}}]}
    build = SimpleNamespace(call=lambda *a, **k: rows)
    seconds, how = knight.vaal_field_seconds(build)
    assert seconds == pytest.approx(6.0) and "UNVERIFIED" in how
    seconds, how = knight.vaal_field_seconds(SimpleNamespace(call=lambda *a, **k: {"skills": []}))
    assert seconds == pytest.approx(4.0) and "BloodGround" in how
    assert knight.vaal_field_seconds(SimpleNamespace(call=lambda *a, **k: 1 / 0))[0] == pytest.approx(4.0)


def test_the_spot_rows_read_the_banner_area_and_the_fight_distance(monkeypatch):
    monkeypatch.setattr(conditions, "_boss_metres", lambda stats: stats["_m"])
    row = knight.vaal_spot_rows({"_m": 1.5}, 100.0)
    area = 6.1  # (r10_mechc2.BANNER_METRES_10 under 1.0 rules; 6.0 otherwise)
    from builder.search import r10_mechc2
    area = r10_mechc2.banner_metres(conditions.BANNER_METRES)
    assert f"x{(2 / area) ** 2:.2f}" in row and "inside the field's 2.0 m" in row
    assert "0 (outside the field's 2.0 m)" in knight.vaal_spot_rows({"_m": 8.0}, 100.0)
    assert knight.vaal_spot_rows(None, 100.0) == "" and knight.vaal_spot_rows({"_m": 1.0}, 0.0) == ""


def test_the_vaal_fields_on_real_pob(engine, monkeypatch):
    """Real PoB: test_knight's Boneshatter Knight with War Banner and Bannerlord, the Vaal Standard: the timed headline
    sits under the old 'whenever the Banner stands' reading (a row now)."""
    import re

    from builder.preview.master_at_arms import real_passives
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons
    from tests.test_knight import BANNER_ALLOC

    monkeypatch.delenv("POE2_RULES", raising=False)
    ctx = Context(make_payload(BuildRequest(main_skill="Boneshatter", class_name="Duelist", ascendancies=["Knight"])))
    skeleton = enumerate_skeletons(ctx, ["Boneshatter"])[0][0]
    search = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.set_group(gems=[{"name": "War Banner", "level": 20, "quality": 0}])
    build.knight_alloc = {"nodes": list(BANNER_ALLOC), "standard": "Vaal Standard", "crusade": 1}
    if real_passives(build, "Knight") is not None:  # (the live tree reads the Knight's own nodes, not that made-up choice: taken as a player does)
        ids = {name: node for node, name in knight.REAL_NODES.items()}
        build.call("allocate", add=[*(ids[name] for name in BANNER_ALLOC), 44073, 48839], fields=[])  # (the picks: Vaal Standard, Crusade of Justice)
        alloc = knight.allocation(build)
        assert alloc["standard"] == "Vaal Standard" and set(BANNER_ALLOC) <= set(alloc["nodes"]), alloc
    search.resolve()
    row = next(n for n in search.assumptions.active if n.get("label", "").startswith("Bannerlord"))
    print("PROBE Vaal Standard", row["value"], row["basis"])
    value = float(row["value"].split()[0].replace(",", ""))
    old = float(re.search(r"the old reading, an OVERCOUNT by RESEARCH131\) ([\d,.]+)", row["basis"]).group(1)
                .replace(",", ""))
    assert "War Banner placed" in row["basis"] and "RESEARCH131" in row["basis"]
    assert 0 < value < old, (value, old)
