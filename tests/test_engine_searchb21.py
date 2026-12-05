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
