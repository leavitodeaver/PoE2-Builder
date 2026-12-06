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

    fields = ["TotalDPS", "CombinedDPS", "FullDPS"]
    picked: list[str] = []

    def dps(lines: list[str], shocked: bool) -> float:
        # (SEARCHB22, POE2T12906 / 12911: TotalDPS read 0 on this build, whose main is Explosive Transmutation: the
        # first field the plain build fills is used for every case)
        engine.call("equip", slot="Amulet", raw="\n".join(YOKE + lines))
        out = engine.call("setConfig", vars={"conditionEnemyShocked": shocked}, fields=fields)["stats"]
        print(lines[:1], shocked, {f: out.get(f) for f in fields})
        if not picked:
            picked.append(next((f for f in fields if float(out.get(f) or 0) > 0), "TotalDPS"))
        return float(out.get(picked[0]) or 0)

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


BLOODBARRIER = ["Rarity: Unique", "Bloodbarrier", "Iron Buckler", "Implicits: 1", "Grants Skill: Parry",
                "10% increased Block chance", "+15% to Chaos Resistance",
                "Inflict Corrupted Blood for 5 seconds on Block, dealing 50% of",
                "your maximum Life as Physical damage per second"]


def test_bridge_reads_bloodbarriers_physical_dot_scaling(engine):
    """(SEARCHB22, R93-18) bridge.bloodbarrierScale finds PoB's BloodbarrierPlayer with the shield on and reads its
    Physical damage-over-time sums: a '40% increased Physical Damage' amulet line raises inc by 40, and a
    Bleeding line ('40% increased Magnitude of Bleeding you inflict') moves nothing."""
    row = json.loads(ET.read_text(encoding="utf-8"))["rows"][0]
    engine.call("loadXml", xml=codes.decode(row["code"]))
    engine.call("equip", slot="Weapon 2", raw="\n".join(BLOODBARRIER))
    engine.call("equip", slot="Amulet", raw="\n".join(YOKE[:4] + ["+35 to maximum Life"]))
    base = engine.call("bloodbarrierScale")
    print("without", base)
    if not base.get("found"):
        pytest.fail("PoB holds no BloodbarrierPlayer with the buckler in the off hand (the wand build of test_engine_cost_whatif)")
    engine.call("equip", slot="Amulet", raw="\n".join(YOKE[:4] + ["+35 to maximum Life",
                                                                   "40% increased Physical Damage"]))
    phys = engine.call("bloodbarrierScale")
    engine.call("equip", slot="Amulet", raw="\n".join(YOKE[:4] + ["+35 to maximum Life",
                                                                   "40% increased Magnitude of Bleeding you inflict"]))
    bleed = engine.call("bloodbarrierScale")
    print("phys", phys, "bleed", bleed)
    assert phys["inc"] == pytest.approx(base["inc"] + 40)
    assert bleed["inc"] == pytest.approx(base["inc"]) and bleed["more"] == pytest.approx(base["more"])
    assert 0 < base["eff"] <= 1.5


MURKSHAFT = ["Rarity: Unique", "Murkshaft", "Toxic Quiver", "Implicits: 1", "Grants Skill: Level 20 Bursting Fen Toad",
             "25% chance to Poison on Hit with Attacks", "Adds 8 to 15 Physical Damage to Attacks"]


def test_pob_gives_bursting_fen_toad_a_hit_and_its_trigger_chance(engine):
    """(SEARCHB22) models.fen_toad_model's inputs on real PoB: with a bow and Murkshaft, PoB makes a Bursting Fen Toad
    group whose useRates row has a hit (AverageHit, or per hand) and whose level stats carry the 25% chance."""
    row = json.loads(ET.read_text(encoding="utf-8"))["rows"][0]
    engine.call("loadXml", xml=codes.decode(row["code"]))
    engine.call("equip", slot="Weapon 1", raw="\n".join(["Rarity: Normal", "Crude Bow"]))
    engine.call("equip", slot="Weapon 2", raw="\n".join(MURKSHAFT))
    groups = [g for g in engine.call("groups")["groups"] if any(
        (n.get("name") if isinstance(n, dict) else n) == "Bursting Fen Toad" for n in [*(g.get("gems") or []),
                                                                                     *(g.get("skills") or [])])]
    print("toad groups", groups)
    assert groups
    rate = engine.call("useRates", indices=[groups[0]["index"]])["rates"][0]
    hit = float(rate.get("AverageHit") or rate.get("MainHand.AverageHit") or 0)
    level = next(r.get("levelStats") or {} for r in engine.call("activeSkills", levelStats=["Bursting Fen Toad"])["skills"]
                 if r.get("name") == "Bursting Fen Toad")
    print("rate", rate, "level", level)
    assert hit > 0
    assert float(level.get("trigger_toad_spawn_chance_%", 0)) == 25
