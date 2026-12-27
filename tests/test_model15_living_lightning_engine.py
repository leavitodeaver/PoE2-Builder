"""MODEL15 (GAP3) through a real PoB engine under the 1.0 rules: Living Lightning's Bolts are scored as the player's own
Attack (Lightning Arrow) or Spell (Spark) hits (bridge grantedAttackHit's weapon / spell forms), PoB's own Living Lightning
entry out of Full DPS. (E0: the live 1.0.1 data names the gem Living Lightning I, its triggered skill Living Lightning.)"""
from __future__ import annotations

import pytest

from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons
from tests.test_model15_totem_engine import engine  # noqa: F401 (the module fixture)


def _with_living_lightning(engine, skill):  # noqa: F811
    payload = make_payload(BuildRequest(main_skill=skill, level=90))
    skeleton = enumerate_skeletons(Context(payload), [skill])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    main = build.main_group()
    gems = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in main["gems"]]
    build.set_group(index=main["index"], gems=gems + [{"name": "Living Lightning I", "level": 1, "quality": 0}], fullDPS=True)
    search.settle()
    return search, build


@pytest.mark.parametrize("skill,kind", [("Lightning Arrow", "Attack"), ("Spark", "Spell")])
def test_1_0_living_bolts_are_your_own_hits(engine, monkeypatch, skill, kind):  # noqa: F811
    monkeypatch.setenv("POE2_RULES", "1.0")
    search, build = _with_living_lightning(engine, skill)
    raw = build.call("grantedAttackHit", id="LivingBoltProbe", name="Living Bolt", weapon=kind == "Attack",
                     spell=kind == "Spell", melee=kind == "Attack", mult=0.26, crit=9.0,
                     damage={"Lightning": [3, 58]} if kind == "Spell" else None,
                     types=["Chains", "Lightning"] + (["Melee", "Hit"] if kind == "Attack" else []),
                     constants=[["active_skill_base_physical_damage_%_to_convert_to_lightning", 100]]
                     if kind == "Attack" else None)
    print("PROBE bolt", skill, raw)
    note = next(n for n in search.assumptions.active if n["label"].startswith("Living Lightning (1.0)"))
    print("PROBE note", note["value"], note["basis"][:900])
    assert raw.get("AverageDamage", 0) > 0 and raw.get("mainHand")
    assert f"a {kind} Bolt" in note["basis"] and float(note["value"].split()[0].replace(",", "")) > 0
    assert build.objective.entry_scales.get("Living Lightning") == 0.0
