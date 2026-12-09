"""RAMP17 (real PoB): Assumptions.self_curse_removal reads the build's Mana flask's own use rate for "Remove a Curse
when you use a Mana Flask" (flasks.uses_per_second, as es_flask_income), and 0 without a Mana flask. Needs the
game-data dump."""
from __future__ import annotations

import faulthandler

import pytest

FLASK = "Remove a Curse when you use a Mana Flask"


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_the_removals_ride_the_mana_flasks_uses(engine):
    from types import SimpleNamespace

    from builder.search import flasks
    from builder.search.assumptions import Assumptions
    from tests.test_engine_models import spark_with

    build = spark_with(engine, []).build
    build.equipped.pop("Flask 2", None)
    # (TRAIN 170: RAMP17's own 25913378 adds a third value, the "remove all" events a second, A64-11, and words the rate
    # as curses a second)
    assert Assumptions(build).self_curse_removal([FLASK])[:2] == (
        0.0, f"{FLASK}: 0.000 curses/s (no Mana flask equipped)")
    belt = chr(10).join(["Rarity: Rare", "Test Belt", "Fine Belt", "Item Level: 82", "Implicits: 0",
                         "Flasks gain 1 charges per Second"])
    mana = chr(10).join(["Rarity: Normal", "Ultimate Mana Flask", "Item Level: 82", "Implicits: 0"])
    build.call("equip", slot="Belt", raw=belt, fields=[])
    build.call("equip", slot="Flask 2", raw=mana, active=True, fields=[])
    build.equipped["Flask 2"] = SimpleNamespace(name="Ultimate Mana Flask", raw=mana)
    info = build.call("flaskData", raws=[mana])["results"][0]
    expected = flasks.uses_per_second(info, flasks.Charges.of(build), mana, "Mana")[0]
    rate, how, _ = Assumptions(build).self_curse_removal([FLASK])
    print("removals:", rate, how)
    assert expected > 0 and rate == pytest.approx(expected) and "Ultimate Mana Flask" in how
    assert Assumptions(build).self_curse_removal(["Some other line"]) == (0.0, "", 0.0)


def test_the_rod_bursts_read_the_boss_leaving_the_rod(engine):
    """(RAMP17 one-rule) Assumptions.rod_bursts passes the scored boss and the Rod's radius: on a moving default boss
    the note says the share in reach."""
    from builder.request.schema import BuildRequest
    from builder.search import bosses, models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Lightning Rod 20/0 1")
    group = next(g for g in build.groups() if g["main"])
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    main = next(s for s in found if s.name == "Lightning Arrow")
    stats = build.call("stats", fields=models.MODEL_FIELDS)
    mods, notes = search.assumptions.rod_bursts(group, main, stats)
    print(notes)
    if not mods:
        pytest.skip("no Rod uses on this skeleton")
    moving = bosses.relocations({"_boss": bosses.DEFAULT}, gain=False)[0] > 0
    assert ("in reach" in notes[0]["basis"]) == moving
