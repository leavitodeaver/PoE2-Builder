"""MODEL15 (GAP3, line 1221) through a real PoB engine under the 1.0 rules: a Frost Wall with Creeping Chill and a Power
Charge source reads the Creeping Chill ground's share (Conditions) and PoB's TotalDot for the skill (0 on PoB's 0.5 data,
said as an UNDERCOUNT; on the 1.0 data, x the share)."""
from __future__ import annotations

from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons
from tests.test_model15_totem_engine import engine  # noqa: F401 (the module fixture)


def test_creeping_chill_ground_damage_reads_its_share(engine, monkeypatch):  # noqa: F811
    monkeypatch.setenv("POE2_RULES", "1.0")
    payload = make_payload(BuildRequest(main_skill="Frost Wall", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Frost Wall"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    main = build.main_group()
    gems = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in main["gems"]
            if g["name"] != "Creeping Chill"]
    build.set_group(index=main["index"], gems=gems + [{"name": "Creeping Chill", "level": 1, "quality": 0}])
    amulet = chr(10).join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                           "Gain a Power Charge every 2 seconds", "+4 to Maximum Power Charges"])
    build.call("equip", slot="Amulet", raw=amulet, fields=[])
    search.settle()
    print("PROBE ground", getattr(build, "creeping_ground_up", None))
    note = next(n for n in search.assumptions.active if n["label"].startswith("Creeping Chill's ground damage"))
    print("PROBE note", note["value"], note["basis"][:600])
    share = (getattr(build, "creeping_ground_up", None) or (0.0, ""))[0]
    assert share > 0 and build.objective.entry_scales.get("Creeping Chill") == 0.0
