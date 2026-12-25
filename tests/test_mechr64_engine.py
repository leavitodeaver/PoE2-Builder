"""MECHR64 for TRAIN191 on real PoB (boots an engine): a Null Trap outside Full DPS pays the time and Mana of the throws that Engulf the boss
for Shadow Extraction (AUDIT108 A67-544; POE2T37138 before: 93.74, POE2T37139 after: 79.31, 47.43 without the trap)."""
from __future__ import annotations

import pytest
from test_mechr62_engine import dps, engine, rest  # noqa: F401  (the engine fixture)

from builder.request.schema import BuildRequest, Choices
from builder.search import assumptions, models, press_charge
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

KNIFE = "Rarity: Rare\nProbe Dagger\nGlass Shank\nImplicits: 0\nAdds 40 to 80 Physical Damage\n\n"
MODS = "+300 to Dexterity\n+300 to Intelligence\n+300 to Strength\n+3000 to maximum Mana"


def test_an_unticked_null_trap_is_not_free(engine):  # noqa: F811
    payload = make_payload(BuildRequest(main_skill="Shadow Extraction", require=Choices(skills=["Null Trap"])))
    search = Search(engine, None, payload, enumerate_skeletons(Context(payload), ["Shadow Extraction"])[0][0].as_dict(), 0, full=True)
    search.setup(quests=False)
    build = search.build
    build.call("equip", slot="Weapon 1", raw=KNIFE)
    build.call("setConfig", vars={"customMods": MODS}, fields=[])
    rest(search)
    ticked = dps(search)
    for request in {id(r): r for r in (build.ctx.request, search.ctx.request)}.values():
        request.require.skills.clear()
    index = next(g["index"] for g in build.groups() if any(n["name"] == "Null Trap" for n in g["gems"]))
    build.call("setGroup", index=index, fullDPS=False)
    rest(search)
    unticked = dps(search)
    spend, how = assumptions.side_mana_spend(build, models.press_choices(build))
    throw = build.call("useRates", indices=[index], actives=[3])["rates"][0]
    print("ticked", ticked, "unticked", unticked, "Mana", spend, how, "throw", throw["skillId"], throw["manaCost"], throw["castRate"])
    assert throw["skillId"] == "NullTrapThrowPlayer" and press_charge.own(build, "Null Trap").uses == pytest.approx(0.2, abs=0.002)
    assert spend == pytest.approx(throw["manaCost"] * 0.2, rel=0.02)
    assert "Null Trap" not in search.upkeep_candidates()  # (its model charges it: the kept-up round doesn't, too)
    # the search still finds the better play, the trap's own damage counted for the same time
    search.include_in_full_dps()
    assert next(g for g in build.groups() if g["index"] == index)["fullDPS"]
    rest(search)
    assert dps(search) == pytest.approx(ticked, rel=0.005)
    build.call("setGroup", index=index, enabled=False)
    rest(search)
    alone = dps(search)
    print("alone", alone)
    assert alone < unticked < ticked
    busy = 0.2 / throw["castRate"]
    # two hits, a Backstab and an explosion on every use left, against two hits (1.0.1: the Backstab is 374% at level 20,
    # 281% before, so its ratio to the hit is read from the export, not typed)
    from builder.preview import skills as preview_skills

    back, boom, _ = preview_skills.extraction_ratios(build)
    print("back", back, "boom", boom)
    assert unticked == pytest.approx(alone / 2 * (2 + back + boom) * (1 - busy), rel=0.02)
