"""RECHECK3E (real PoB): the bridge's 1.0 Overwhelming Presence mapping and Byrnabas's Storm Caster row read from
bridge.equipped. Needs the game-data dump."""
from __future__ import annotations

import faulthandler

import pytest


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


def test_overwhelming_presence_final_ids_map_as_more(engine):
    """1.0's ..._threshold_+%_final (the 1.0 overlay's act_str.lua 15003-15004) maps to the 0.5 entries' mods as MORE."""
    for kind, name in (("ailment", "EnemyAilmentThreshold"), ("stun", "EnemyStunThreshold")):
        old = engine.call("statMapTypes", stat=f"skill_overwhelming_pressure_aura_enemy_{kind}_threshold_+%")["mods"]
        new = engine.call("statMapTypes", stat=f"skill_overwhelming_pressure_aura_enemy_{kind}_threshold_+%_final")["mods"]
        assert old == [{"name": name, "type": "INC"}], old
        assert new == [{"name": name, "type": "MORE"}], new


def test_byrnabas_worn_gives_the_storm_caster_row(engine, monkeypatch):
    from builder.search import models

    monkeypatch.delenv("POE2_RULES", raising=False)
    engine.call("newBuild")
    raw = "\n".join(["Rarity: UNIQUE", "Byrnabas", "Wide Belt", "Implicits: 1", "Has 2 Charm Slots",
                     "+35% to Lightning Resistance", "Cannot be Shocked"])
    engine.call("equip", slot="Belt", fields=[], raw=raw)
    slots = engine.call("equipped").get("slots") or {}
    print(slots.get("Belt"))
    row = models.storm_caster_gap_row(slots)
    assert row is not None and "UNDERCOUNT" in row["value"]


def test_explosive_shot_main_gets_its_1_0_explosion_row(engine, monkeypatch):
    """Assumptions end to end (real PoB): an Explosive Shot main beside a Fire spell group gets the 1.0 explosion row;
    with an Ignite source read (build.ignite_sources, a round behind) its value is positive."""
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.delenv("POE2_RULES", raising=False)
    payload = make_payload(BuildRequest(main_skill="Explosive Shot", level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Explosive Shot"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    search.build.call("addSkillGroup", text="Flame Wall 20/0 1")
    search.assumptions.apply()
    search.assumptions.apply()
    rows = [n for n in search.assumptions.active if n.get("label", "").startswith("Explosive Shot: 1.0 explosion")]
    sources = getattr(search.build, "ignite_sources", None)
    print(rows, sources)
    assert len(rows) == 1, [n.get("label") for n in search.assumptions.active]
    assert (rows[0]["value"] > 0) == bool(sources), (rows, sources)
