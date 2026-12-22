"""MECHR62 for TRAIN190 on real PoB (boots an engine): a gem whose pressed skill shares its name with its triggered part is charged once,
in time and in Mana, whether the request requires it or only its group's Full DPS tick holds it (AUDIT108 A67-541, GEMR44)."""
from __future__ import annotations

import pytest
from test_mechr62_engine import dps, engine, rest  # noqa: F401  (the engine fixture)

from builder.request.schema import BuildRequest, Choices
from builder.search import assumptions, models, press_charge
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

MACE = "Rarity: Rare\nProbe Mace\nSlim Mace\nImplicits: 0\nAdds 40 to 80 Physical Damage\n\n"
MODS = "+5000 to maximum Mana\n1000% increased Mana Regeneration Rate\n+300 to Dexterity\n+300 to Intelligence"


@pytest.mark.parametrize("name, pressed", [("Null Trap", "NullTrapThrowPlayer"), ("Freezing Trap", "FreezingTrapThrowPlayer"),
                                           ("Molten Forge", "MoltenForgeFallPlayer")])
def test_a_press_is_charged_once_required_or_not(engine, name, pressed):  # noqa: F811
    payload = make_payload(BuildRequest(main_skill="Boneshatter", require=Choices(skills=[name])))
    search = Search(engine, None, payload, enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0].as_dict(), 0, full=True)
    search.setup(quests=False)
    build = search.build
    build.call("equip", slot="Weapon 1", raw=MACE)
    build.call("setConfig", vars={"customMods": MODS}, fields=[])

    def group() -> dict:
        return next(g for g in build.groups() if any(n["name"] == name for n in g["gems"]))

    def charged_once() -> float:
        index = group()["index"]
        row = build.call("useRates", indices=[index], actives=[build.press_actives[index]])["rates"][0]
        scales = build.objective.press_scales
        uses = models.number(row["speed"]) * models.number(scales.get(name, 1.0))
        spend, how = assumptions.side_mana_spend(build, models.press_choices(build))
        print(name, round(dps(search), 2), "main's time", scales["_main_time"], "uses", uses, "Mana", spend, how)
        assert row["skillId"] == pressed and press_charge.own(build, name) is None and build.objective.busy() == 0
        assert 0 < scales["_main_time"] < 1
        assert scales["_main_time"] == pytest.approx(1 - uses * models.press_action(row), abs=0.01)  # (once: twice reads 0.05 or more lower)
        assert row["manaCost"] > 0 and spend == pytest.approx(row["manaCost"] * models.number(row["speed"]), rel=0.02)
        return dps(search)

    rest(search)
    assert group()["fullDPS"]
    required = charged_once()
    for request in {id(r): r for r in (build.ctx.request, search.ctx.request)}.values():
        request.require.skills.clear()
    rest(search)
    assert not group()["fullDPS"] and models.number((build.objective.press_scales or {}).get("_main_time", 1.0)) == 1.0  # (no damage, no time)
    build.call("setGroup", index=group()["index"], fullDPS=True)
    search.assumptions.apply()
    search.assumptions.apply()
    assert charged_once() == pytest.approx(required, rel=0.01)
