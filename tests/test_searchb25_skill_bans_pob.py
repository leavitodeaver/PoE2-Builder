"""(SEARCHB25) the real-PoB check for skill_bans.py: the bridge's applied lines (sourceLines, what Gems.worn_bans reads)
carry a worn item's ban (Tyranny's Grip's line; a plain Ceremonial Halberd's implicit), and The Empty Roar's ban covers a
real warcry gem's types. (That PoB itself disables the skill is its ModParser / CalcActiveSkill code, not re-tested here.)
Real PoB: run through the queue or the probe server (passed: probe server, 10 Dec 08:50, POE2T17065)."""

from __future__ import annotations

import faulthandler

import pytest

from builder.search import skill_bans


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


def unique_raw(name: str) -> str:
    from builder.data import GameData

    data = GameData()
    return next(u["raw"] for u in data.uniques if u["name"] == name)


def texts(engine) -> list[str]:
    return [line["text"] for line in engine.call("sourceLines")["lines"]]


def test_a_worn_ban_reaches_the_applied_lines(engine):
    from builder.data import GameData
    from builder.search.context import normal_item

    engine.call("newBuild")
    assert not skill_bans.bans_in(texts(engine))
    engine.call("equip", slot="Weapon 1", raw=unique_raw("Tyranny's Grip"), fields=[])
    projectile_attacks = frozenset({"Attack", "Projectile"})
    assert projectile_attacks in skill_bans.bans_in(texts(engine))
    halberd = next(b for b in GameData().bases if b["name"] == "Ceremonial Halberd")
    engine.call("equip", slot="Weapon 1", raw=normal_item(halberd), fields=[])
    assert projectile_attacks in skill_bans.bans_in(texts(engine))  # the base's implicit, a Normal item
    engine.call("equip", slot="Weapon 1", raw=None, fields=[])
    assert not skill_bans.bans_in(texts(engine))


def test_the_empty_roar_bans_a_warcry_gem(engine):
    from builder.data import GameData

    gems = GameData().gems
    warcries = [n for n, g in (gems.items() if isinstance(gems, dict) else ((g["name"], g) for g in gems))
                if "Warcry" in (g.get("skillTypes") or []) and not g.get("support")]
    assert warcries
    engine.call("newBuild")
    engine.call("equip", slot="Weapon 1", raw=unique_raw("The Empty Roar"), fields=[])
    bans = skill_bans.bans_in(texts(engine))
    gem = gems[warcries[0]] if isinstance(gems, dict) else next(g for g in gems if g["name"] == warcries[0])
    assert skill_bans.banned(gem["skillTypes"], bans)
