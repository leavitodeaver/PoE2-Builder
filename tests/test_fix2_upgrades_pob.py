"""U348 on the real PoB: every upgraded version that the recipes add is an item PoB reads, on the new base's numbers."""
from __future__ import annotations

import pytest

from builder import preview
from test_fix2_pob import engine  # noqa: F401  (the fixture: the newest 1.0 data)


@pytest.fixture(scope="module")
def copies(engine):  # noqa: F811
    from builder.data import GameData, data_dir
    from builder.search import base_variants

    data = preview.add_uniques(GameData(data_dir()))
    assert preview.install(engine, None)  # (the bases PoB lacks, as every search installs them)
    names = {b["name"] for b in data.bases}
    return {base_variants.ascii_name(u["name"]): (u, [c for c in base_variants.offered_copies(u, names) if c["index"] == 0], data)
            for u in data.uniques}


def worn(engine, kind, raw):  # noqa: F811
    engine.call("newBuild")
    engine.call("setLevel", level=95)
    engine.call("equip", slot="Weapon 2" if kind == "Shield" else kind, raw=raw)
    return engine.call("stats", fields=["Armour", "Evasion", "EnergyShield", "Ward"])


def test_the_armours_gain_runic_ward(engine, copies):  # noqa: F811
    seen = 0
    for name, (unique, made, data) in copies.items():
        kind = next((b["type"] for b in data.bases if b["name"] == unique["base"]), "")
        for c in made:
            if kind not in ("Helmet", "Body Armour", "Gloves", "Boots", "Shield"):
                continue
            plain, new = worn(engine, kind, unique["raw"]), worn(engine, kind, c["raw"])
            assert new["Ward"] > plain["Ward"], (name, c["base"], plain, new)
            seen += 1
    assert seen > 25


@pytest.mark.parametrize("name,skill,least", [
    ("Redbeak", "Cyclone", 3), ("Bluetongue", "Cyclone", 2), ("Greentusk", "Cyclone", 1.5), ("Shiversting", "Blade Plunge", 1.5),
    ("Hiltless", "Blade Plunge", 1.3), ("Winter's Bite", "Dagger Stab", 1.5), ("The Blood Thorn", "Falling Thunder", 2),
    ("Matsya", "Falling Thunder", 1.5), ("The Sentry", "Falling Thunder", 1.5), ("Nazir's Judgement", "Falling Thunder", 1.2)])
def test_the_weapons_hit_harder(engine, copies, name, skill, least):  # noqa: F811
    unique, made, _ = copies[name]
    got = []
    for raw in (unique["raw"], made[-1]["raw"]):
        engine.call("newBuild")
        engine.call("setLevel", level=95)
        engine.call("equip", slot="Weapon 1", raw=raw)
        engine.call("addSkillGroup", text=f"{skill} 20/0 1", main=True)
        got.append(engine.call("stats", fields=["MainHand.AverageHit", "AverageHit", "TotalDPS"]))
    print(name, got)
    hit = [g.get("MainHand.AverageHit") or g.get("AverageHit") or 0 for g in got]
    assert hit[0] > 0 and hit[1] > hit[0] * least, (name, got)


def test_redbeak_is_read_on_its_own_row(engine, copies):  # noqa: F811
    """Two uniques share the Runeforged Shortsword: Bluetongue's 47-71 is the row PoB keeps, Redbeak's is 74-110."""
    raw = copies["Redbeak"][1][0]["raw"]
    engine.call("newBuild")
    engine.call("equip", slot="Weapon 1", raw=raw)
    got = engine.lua.run("local w = build.itemsTab.items[build.itemsTab.slots['Weapon 1'].selItemId].base.weapon "
                         "return w.PhysicalMin .. ' ' .. w.PhysicalMax", "fix2_redbeak")
    said = got[0] if isinstance(got, (list, tuple)) else got
    assert (said.decode() if isinstance(said, bytes) else str(said)).split() == ["74", "110"]
