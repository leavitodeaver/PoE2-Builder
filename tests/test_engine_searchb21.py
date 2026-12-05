"""SEARCHB21 coverage on real PoB: Yoke of Suffering's two-line "Enemies take N% increased Damage for each Elemental
Ailment type among / your Ailments on them" is applied by PoB itself through the unique's joined text (so its Exclusive
mod row needs no ledger reading): a Shocked boss takes more damage with the lines than without them, and the boss with
no ailment takes the same (the 2b75b delivered build of test_engine_cost_whatif)."""
from __future__ import annotations

import faulthandler
import json
from pathlib import Path

import pytest

from builder.data import GameData
from builder.pob import codes

ET = Path(__file__).resolve().parents[1] / "benchmarks" / "results" / "gate4-20261112-152004.json"
YOKE = ["Rarity: Unique", "Yoke of Suffering", "Bloodstone Amulet", "Implicits: 1", "+35 to maximum Life",
        "+12% to all Elemental Resistances", "20% increased Elemental Damage"]
LINES = ["Enemies take 20% increased Damage for each Elemental Ailment type among", "your Ailments on them"]


@pytest.fixture(scope="module")
def engine():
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


def test_pob_applies_yoke_of_sufferings_joined_ailment_line(engine):
    row = json.loads(ET.read_text(encoding="utf-8"))["rows"][0]
    engine.call("loadXml", xml=codes.decode(row["code"]))

    def dps(lines: list[str], shocked: bool) -> float:
        engine.call("equip", slot="Amulet", raw="\n".join(YOKE + lines))
        out = engine.call("setConfig", vars={"conditionEnemyShocked": shocked}, fields=["TotalDPS"])["stats"]
        return float(out.get("TotalDPS") or 0)

    plain, plain_shocked = dps([], False), dps([], True)
    yoke, yoke_shocked = dps(LINES, False), dps(LINES, True)
    print("without the lines", plain, plain_shocked, "with them", yoke, yoke_shocked)
    assert plain > 0
    assert yoke == pytest.approx(plain, rel=1e-6)  # (no ailment on the boss: nothing)
    assert yoke_shocked > plain_shocked * 1.02  # (Shocked: +20% damage taken, among the boss's other increases)


WAVESHAPER = ["Rarity: Unique", "Waveshaper", "Tideseer Mantle", "Implicits: 0", "+150 to maximum Energy Shield",
              "+30 to Spirit", "60% increased Mana Regeneration Rate"]
WAVE_LINES = ["Increases and Reductions to Mana Regeneration Rate also", "apply to Energy Shield Recharge Rate"]


def test_pob_applies_waveshapers_joined_mana_regen_to_recharge_line(engine):
    """Waveshaper's two-line "Increases and Reductions to Mana Regeneration Rate also / apply to Energy Shield Recharge
    Rate": PoB joins it (ManaRegenAppliesToEnergyShieldRecharge, CalcDefence 1123), so the Exclusive row needs no
    reading of ours: with the lines the item's 60% increased Mana Regeneration raises Energy Shield recharge."""
    row = json.loads(ET.read_text(encoding="utf-8"))["rows"][0]
    engine.call("loadXml", xml=codes.decode(row["code"]))

    def recharge(lines: list[str]) -> float:
        engine.call("equip", slot="Body Armour", raw="\n".join(WAVESHAPER + lines))
        return float(engine.call("stats", fields=["EnergyShieldRecharge"]).get("EnergyShieldRecharge") or 0)

    plain, wave = recharge([]), recharge(WAVE_LINES)
    print("Energy Shield recharge without the lines", plain, "with", wave)
    assert plain > 0 and wave > plain * 1.2
