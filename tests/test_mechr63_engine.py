"""MECHR63 on real PoB (boots an engine): Mark of Siphoning in a Mark's group scores (row 3, a crash), and Void Illusion's
explosion counts at the copies the boss destroys, ticked in Full DPS or not (row 4)."""
from __future__ import annotations

import pytest
from test_mechr62_engine import dps, engine  # noqa: F401  (the engine fixture)

from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

MACE = "Rarity: Rare\nProbe Mace\nSlim Mace\nImplicits: 0\nAdds 40 to 80 Physical Damage\n\n"
MODS = "+5000 to maximum Mana\n+300 to Dexterity\n+300 to Intelligence\n+200 to Spirit"


@pytest.fixture(scope="module")
def mace(engine):  # noqa: F811
    payload = make_payload(BuildRequest(main_skill="Boneshatter"))
    search = Search(engine, None, payload, enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0].as_dict(), 0, full=True)
    search.setup(quests=False)
    search.build.call("equip", slot="Weapon 1", raw=MACE)
    search.build.call("setConfig", vars={"customMods": MODS}, fields=[])
    return search


def applied(search, label: str) -> list[dict]:
    search.assumptions.mods = None
    search.assumptions.apply()
    return [n for n in search.assumptions.active if str(n.get("label", "")).startswith(label)]


def test_mark_of_siphoning_scores(mace):
    group = mace.build.set_group(gems=[{"name": "Sniper's Mark", "level": 20}, {"name": "Mark of Siphoning II", "level": 1}],
                                 label="mark")
    notes = applied(mace, "Mark of Siphoning: leech while the boss is Marked")
    print("PROBE siphoning", notes)
    mace.build.call("setGroup", index=group["index"], enabled=False)
    assert len(notes) == 1


def test_void_illusions_explosion_is_counted_once_ticked_or_not(mace):
    build = mace.build
    applied(mace, "x")
    without = dps(mace)
    group = build.set_group(gems=[{"name": "Void Illusion", "level": 20}], label="void")
    got = {}
    for ticked in (False, True):
        build.call("setGroup", index=group["index"], fullDPS=ticked)
        notes = applied(mace, "Void Illusion: ")
        rows = build.call("stats", fields=["SkillDPS"])["SkillDPS"]
        scale = (build.objective.entry_scales or {}).get("")  # (PoB's row has no name, only the bridge's label)
        print("PROBE void", ticked, dps(mace), "without", without, notes, rows, scale)
        got[ticked] = dps(mace)
        assert notes and "no damage here" not in notes[-1]["basis"]
        if ticked:
            assert any(r.get("label") == "Explode Void Illusion" and models.number(r["dps"]) > 0 for r in rows)
            assert scale == pytest.approx(0.0, abs=0.01)  # (PoB's one explosion a second is out)
    assert got[True] == pytest.approx(got[False], rel=0.01) and got[False] >= without * 0.999
