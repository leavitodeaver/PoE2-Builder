"""POBAFIX3 on real PoB (POBA4C ranks 841 / 842): Morior Invictus' "reduced Critical Damage Bonus per Socket filled" and
Berek's Grip's "reduced Critical Hit Chance while you are Chilled" reach the boss's crits on you (models.crit_on_you_mods'
note); PoB alone reads both as 0."""
from __future__ import annotations

import faulthandler

import pytest

MORIOR_LINE = "Hits against you have 20% reduced Critical Damage Bonus per Socket filled"
BEREK_LINE = "Hits against you have 50% reduced Critical Hit Chance while you are Chilled"


def _armour(line: str | None) -> str:
    return "\n".join(["Rarity: UNIQUE", "Morior Invictus", "Grand Regalia", "Sockets: S S S S", "Rune: Desert Rune",
                      "Rune: Glacial Rune", "Rune: None", "Rune: None", "Implicits: 0",
                      "300% increased Armour, Evasion and Energy Shield", *([line] if line else [])])


def _ring(line: str | None) -> str:
    return "\n".join(["Rarity: UNIQUE", "Berek's Grip", "Two-Stone Ring", "Implicits: 1",
                      "+14% to Cold and Lightning Resistances", "+15 to Dexterity and Intelligence",
                      *([line] if line else [])])


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _crits(engine, armour: str, ring: str, chilled: bool) -> dict:
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, ItemOption, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark"))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.equip("Body Armour", ItemOption(name="Morior Invictus", base="Grand Regalia", type="Body Armour", sub_type=None,
                                          raw=armour, unique=True, price=0.0, confidence="found", level=1))
    build.equip("Ring 1", ItemOption(name="Berek's Grip", base="Two-Stone Ring", type="Ring", sub_type=None, raw=ring,
                                     unique=True, price=0.0, confidence="found", level=1))
    if chilled:
        build.set_config({"conditionChilled": True})
    for _ in range(3):
        search.settle()
    return build.call("stats", fields=["EnemyCritChance", "EnemyCritEffect"])


def test_the_boss_crits_on_you_read_both_lines(engine):
    plain = _crits(engine, _armour(None), _ring(None), chilled=True)
    lined = _crits(engine, _armour(MORIOR_LINE), _ring(BEREK_LINE), chilled=True)
    print("CRIT ON YOU without the lines", plain, "with", lined)
    # Berek's: Chilled all fight (PoB's box): 50% reduced Critical Hit Chance
    assert lined["EnemyCritChance"] == pytest.approx(plain["EnemyCritChance"] * 0.5, rel=0.02)
    # Morior's: 20% x 2 filled sockets = 40% reduced Critical Damage Bonus: the crit part of the effect x0.6 at the
    # lower chance
    chance, bonus_plain = lined["EnemyCritChance"] / 100, (plain["EnemyCritEffect"] - 1) / (plain["EnemyCritChance"] / 100)
    assert lined["EnemyCritEffect"] == pytest.approx(1 + chance * bonus_plain * 0.6, rel=0.02)
