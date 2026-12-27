"""POBA3F (1.0.0 line 1428): the Idol of Thruldana's "Poisons you inflict deal Damage 10% slower" reaches PoB through the
bridge's parser line (PoisonSlower INC 10; CalcOffence 5243 / 5248 / 5400): each Poison lasts x1.1 as long and deals
x1/1.1 per second. Boots one real PoB engine; probe server only."""

from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

SLOWER = "Poisons you inflict deal Damage 10% slower"
FIELDS = ["PoisonDPS", "PoisonDuration", "TotalDPS"]


@pytest.fixture(scope="module")
def engine():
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


def test_poisons_slower_line_parses_and_slows_poison(engine, monkeypatch):
    from builder.search import assumptions as _assumptions

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(_assumptions, "BOSS_TIME_CUTS", False)
    payload = make_payload(BuildRequest(main_skill="Sunder"))
    ctx = Context(payload)
    skeleton = enumerate_skeletons(ctx, ["Sunder"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build

    def amulet(extra: list[str]) -> str:
        return "\n".join(["Rarity: Rare", "Test Amulet", "Gold Amulet", "Item Level: 82", "Implicits: 0",
                          "Adds 100 to 200 Physical Damage to Attacks", "100% chance to Poison on Hit", *extra])

    build.call("equip", slot="Amulet", raw=amulet([]), fields=[])
    before = build.call("stats", fields=FIELDS)
    build.call("equip", slot="Amulet", raw=amulet([SLOWER]), fields=[])
    after = build.call("stats", fields=FIELDS)
    print("PROBE slower before", before, "after", after)
    assert before["PoisonDPS"] > 0
    assert after["TotalDPS"] == pytest.approx(before["TotalDPS"], rel=1e-6)  # hits untouched
    assert after["PoisonDuration"] == pytest.approx(1.1 * before["PoisonDuration"], rel=1e-3)
    # each Poison's DPS is x1/1.1 (rateMod), but PoB's uptime of a not-always-up Poison grows with its duration, so
    # the whole Poison DPS falls by less: POE2T18244 read 245.52 -> 226.77 (x0.9236) on this build. Strictly between:
    assert before["PoisonDPS"] / 1.1 - 1e-6 < after["PoisonDPS"] < before["PoisonDPS"]


def test_thruldana_in_a_weapon_gives_poison_slower_under_1_0(engine, monkeypatch):
    """The socketed idol's 1.0 line parses to PoisonSlower INC 10. (E0: the live 1.0.1 data holds the line itself, so
    0.5's rules after the boot leave it: 0.5's text is no longer there to put back.)"""
    real = engine._real() if hasattr(engine, "_real") else engine  # (the probe's engine is a ReplayEngine)

    def slower() -> str:
        code = """
            local item = new("Item"):Item("Rarity: Rare\\nTest Maul\\nFelled Greatclub\\nSockets: S\\nRune: Idol of Thruldana")
            local out = { }
            for _, modLine in ipairs(item.runeModLines) do
                for _, mod in ipairs(modLine.modList or { }) do
                    if mod.name == "PoisonSlower" then out[#out + 1] = mod.type .. tostring(mod.value) end
                end
            end
            return table.concat(out, ",")"""
        answer = real.lua.run(code, "poba3f_slower")[0]
        return answer.decode() if isinstance(answer, bytes) else str(answer)

    monkeypatch.delenv("POE2_RULES", raising=False)
    real.sync_rules()
    assert slower() == "INC10"
    monkeypatch.setenv("POE2_RULES", "0.5")
    real.sync_rules()
    try:
        assert slower() == "INC10"
    finally:
        monkeypatch.delenv("POE2_RULES", raising=False)
        real.sync_rules()
