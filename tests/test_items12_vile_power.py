"""ITEMS12: Vile Communion's Power Charge line ("Consume all Power Charges every 8 seconds to cause Mana Flasks to gain 20
Flask Charges per Power Charge Consumed"): a timed consume-all in the charge model (conditions.VILE_COMMUNION, the held
count a sawtooth) and its Mana Flask charges (flasks.VILE_POWER)."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from builder import ledger
from builder.search import conditions, flasks

POWER = "Consume all Power Charges every 8 seconds to cause Mana Flasks to gain 20 Flask Charges per Power Charge Consumed"


def test_the_line_reads_and_is_a_ledger_model():
    assert flasks.VILE_POWER.match(POWER).groups() == ("8", "20")
    entry = ledger.model_entry(POWER)
    assert entry is not None and entry.id == "model-items12-vile-communion-power"


def test_sawtooth():
    saw = conditions.vile_sawtooth
    assert saw(0.5, 3, 8) == pytest.approx(3 - 9 / 8)  # (full by 6 s, held 3 for the last 2 s)
    assert saw(0.25, 3, 8) == pytest.approx(1.0)  # (never full: 2 by the tick, 1 on average)
    assert saw(0.0, 3, 8) == 0.0 and saw(1.0, 0, 8) == 0.0


def test_the_charge_model_spends_and_holds_the_sawtooth():
    held = conditions._charges_held("Power")
    stats = {"PowerChargesMax": 3, "PowerChargesDuration": 15,
             "_consumers": {"Power": {conditions.VILE_COMMUNION: 1 / 8}}}
    count, basis = held(["Gain a Power Charge every 2 seconds"], stats)
    spend = stats["_consume_all"]["Power"][conditions.VILE_COMMUNION]
    assert spend[0] == pytest.approx(3 / 8) and spend[1] == pytest.approx(1 / 8)  # (3 a tick: the maximum)
    assert count == pytest.approx(1.9, abs=0.05) and "Vile Communion consumes all every 8 s" in basis
    assert stats["_charge_flow"]["Power"][0] == pytest.approx(3 / 8)  # (they count as consumed)
    # slower gains: it takes them all (2 a tick), 1 held on average
    stats = {"PowerChargesMax": 3, "PowerChargesDuration": 15,
             "_consumers": {"Power": {conditions.VILE_COMMUNION: 1 / 8}}}
    count, _ = held(["Gain a Power Charge every 4 seconds"], stats)
    assert stats["_consume_all"]["Power"][conditions.VILE_COMMUNION][0] == pytest.approx(0.25)
    assert count == pytest.approx(1.0)


def test_no_power_charge_gains_spend_and_give_none():
    build = SimpleNamespace(consume_all={"Power": {conditions.VILE_COMMUNION: (0.0, 1 / 8, "")}})
    assert flasks.vile_power_burst(build, [POWER]) == (0.0, 0.0)
    assert flasks.vile_power_burst(SimpleNamespace(consume_all={}), [POWER]) == (0.0, 0.0)


def test_the_flask_gains_a_burst_capped_at_half_its_maximum():
    build = SimpleNamespace(consume_all={"Power": {conditions.VILE_COMMUNION: (3 / 8, 1 / 8, "")}})
    burst, every = flasks.vile_power_burst(build, [POWER])
    assert burst == pytest.approx(60.0) and every == pytest.approx(8.0)
    gain = replace(flasks.Charges(), vile_burst=burst, vile_every=every)
    assert flasks.vile_flask_rate({"chargesMax": 80}, gain) == pytest.approx(40 / 8)
    assert flasks.vile_flask_rate({"chargesMax": 200}, gain) == pytest.approx(60 / 8)
    info = {"kind": "Flask", "chargesMax": 80}
    base = flasks.charges_per_second(info, flasks.Charges(), "Mana")
    assert flasks.charges_per_second(info, gain, "Mana") == pytest.approx(base + 5.0)
    assert flasks.charges_per_second(info, gain, "Life") == pytest.approx(flasks.charges_per_second(
        info, flasks.Charges(), "Life"))


def test_tidebreakers_anchor_drop_fires_on_the_boss_heavy_stuns_capped_by_its_cooldown():
    from builder.search import models

    mods, notes, full = models.anchor_drop_model(0.2, "test", [(3, 2.0)], 1)
    assert notes[0]["value"] == pytest.approx(0.2) and full == {3: None} and mods
    mods, notes, full = models.anchor_drop_model(1.5, "test", [(3, None)], 1)
    assert notes[0]["value"] == pytest.approx(0.5) and "Cooldown's cap" in notes[0]["basis"]  # (2 s: 0.5 a second)
    mods, notes, full = models.anchor_drop_model(0.0, "test", [(3, 2.0)], 1)
    assert notes[0]["value"] == 0 and full == {}
    entry = ledger.model_entry("Trigger Anchor Drop Skill when you Heavy Stun Rare and Unique Enemies")
    assert entry is not None and entry.raw["model"] == "anchor_drop"


def test_penance_is_in_the_preview_pool_and_its_grant_names_the_gem():
    import json
    from pathlib import Path

    from builder.ledger import item_lines, translate

    rows = json.loads((Path(__file__).resolve().parents[1] / "builder" / "preview" / "uniques.json")
                      .read_text(encoding="utf-8"))["uniques"]
    penance = next(u for u in rows if u["name"] == "Penance")
    assert penance["base"] == "Conscripted Instrument" and "Load Graven Stakes" in penance["raw"]
    entry, lines = translate("Grants Skill: Level (1-20) Load Graven Stakes")
    assert entry.id == "granted-items12-load-graven-stakes"
    assert item_lines(lines) == ["Grants Skill: Level (1-20) Graven Stakes"]
