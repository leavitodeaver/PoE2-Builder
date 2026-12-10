"""POBAFIX1: PoB-audit fixes in parked lanes' code (pure tests, no PoB)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from builder.search import flasks

ROOT = Path(__file__).resolve().parents[1]


def _flask_data_body() -> str:
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    start = text.index("function bridge.flaskData(args)")
    return text[start:text.index("\nend\n", start)]


def test_flask_data_reads_the_flasks_own_recovery_more():
    """Rank 689 (Blood of the Warrior's 90% less Life Recovered): bridge.flaskData scales lifeTotal / manaTotal by the
    flask's local FlaskRecovery MORE, which PoB's Item.lua leaves unread."""
    body = _flask_data_body()
    assert re.search(r'mod\.name == "FlaskRecovery" and mod\.type == "MORE"', body)
    assert "entry.lifeTotal = data.lifeTotal and data.lifeTotal * more" in body
    assert "entry.manaTotal = data.manaTotal and data.manaTotal * more" in body


def test_flask_readers_take_the_scaled_amount():
    """Every Life flask reader takes lifeTotal as the bridge sends it: a tenth in, a tenth out (no second scaling)."""
    gain = flasks.Charges()
    full = {"kind": "Flask", "lifeTotal": 1000.0, "duration": 3.0, "chargesUsed": 10}
    tenth = dict(full, lifeTotal=100.0, recoveryMore=0.1)
    assert flasks.use_amount(tenth, gain, "Life") == pytest.approx(flasks.use_amount(full, gain, "Life") * 0.1)


def _life(**kw) -> dict:
    return {"kind": "Flask", "pool": "Life", "lifeTotal": 1000.0, "duration": 4.0, "chargesUsed": 10, **kw}


def test_flask_rates_shorten_the_recovery_and_the_effect():
    """Ranks 49 / 64 / 437 / 466 / 505 / 523: the build's global flask rate, its Life flask rate and its Life Recovery
    rate shorten a Life flask's recovery (same total) and its effect; a Mana flask takes the Mana ones; charms none."""
    from dataclasses import replace

    gain = flasks.Charges(flask_rate_inc=50.0, life_flask_rate_inc=100.0, life_rate_mod=1.2, mana_flask_rate_inc=900.0)
    assert flasks.rate_divisor(_life(), gain) == pytest.approx(1.5 * 2.0 * 1.2)
    assert flasks.recovery_length(_life(), gain) == pytest.approx(4.0 / 3.6)
    assert flasks.duration(_life(), gain) == pytest.approx(4.0 / 3.6)
    mana = {"kind": "Flask", "pool": "Mana", "manaTotal": 100.0, "duration": 4.0}
    assert flasks.rate_divisor(mana, replace(gain, mana_rate_mod=0.5)) == pytest.approx(1.5 * 10.0 * 0.5)
    charm = {"kind": "Charm", "duration": 4.0}
    assert flasks.duration(charm, gain) == pytest.approx(4.0)
    assert flasks.rate_divisor(_life(), flasks.Charges()) == 1.0


def test_faster_recovery_raises_the_capped_rate_only():
    """One use per recovery length: a faster rate lets the charges' uses through (up to the new cap), never more
    Life per use."""
    from dataclasses import replace

    base = flasks.Charges(life_flask=10.0, life_effect_kept=True)  # 1 use / s, far above 1 / 4 s; drunk at full
    info = _life()
    slow = flasks.recovery_per_second(info, base, "Life", own=True)
    fast = flasks.recovery_per_second(info, replace(base, flask_rate_inc=100.0), "Life", own=True)
    assert slow == pytest.approx(1000.0 / 4.0)
    assert fast == pytest.approx(1000.0 / 2.0)
    assert flasks.use_amount(info, replace(base, flask_rate_inc=100.0), "Life") == pytest.approx(1000.0)


def test_pool_rate_row_switch(monkeypatch):
    """POE2_FLASK_POOL_RATE=0 (FLASK_POOL_RATE off): the row 'flasks unaffected by Life / Mana Recovery rate'
    (RESEARCH104 R104-37, LOW-MEDIUM)."""
    monkeypatch.setattr(flasks, "FLASK_POOL_RATE", False)
    gain = flasks.Charges(flask_rate_inc=50.0, life_rate_mod=2.0)
    assert flasks.rate_divisor(_life(), gain) == pytest.approx(1.5)


def test_charge_gain_sends_the_rates():
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    for field in ('flaskRateInc = inc("FlaskRecoveryRate")', 'lifeFlaskRateInc = inc("FlaskLifeRecoveryRate")',
                  'manaFlaskRateInc = inc("FlaskManaRecoveryRate")', "lifeRateMod = output.LifeRecoveryRateMod or 1",
                  "manaRateMod = output.ManaRecoveryRateMod or 1"):
        assert field in text
    gain = flasks.Charges.from_bridge({"flaskRateInc": 10, "lifeFlaskRateInc": 20, "manaFlaskRateInc": 30,
                                       "lifeRateMod": 1.1, "manaRateMod": 0.5})
    assert (gain.flask_rate_inc, gain.life_flask_rate_inc, gain.mana_flask_rate_inc, gain.life_rate_mod,
            gain.mana_rate_mod) == (10, 20, 30, 1.1, 0.5)


NEARBY_AURAS = ("Nearby Enemies are Blinded", "Nearby Enemies are Hindered, with 25% reduced Movement Speed",
                "Nearby Enemies are Covered in Ash", "Nearby Enemies take 50 Lightning Damage per second",
                "Nearby Enemies cannot deal Critical Hits")


def test_nearby_auras_try_the_presence_edge():
    """POBAFIX2, ranks 881 / 883: the bridge gates the item auras by your Presence (R103-10), so a ranged build with one
    also tries close range and its Presence edge; our own injected "Nearby Enemies take / deal N%" lines don't count."""
    from builder.search import conditions

    for line in NEARBY_AURAS:
        assert conditions.PRESENCE_LINE.search(line), line
        found = conditions.distance_candidates([line], {"Spell", "Projectile"}, presence_radius=4.4)
        assert conditions.MELEE_DISTANCE in found and 4.4 in found, line
    for line in ("Nearby Enemies take 10% increased Physical Damage", "Nearby Enemies deal 1% reduced Damage",
                 "Nearby Enemies are Blinded while Physical Aegis is not depleted"):
        assert not conditions.DISTANCE_LINE.search(line), line
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert 'bridge_env("POE2_NEARBY_ANY_DISTANCE") ~= "1"' in text


def test_electrocute_follows_its_duration_lines():
    """POBAFIX2, ranks 151 / 165 / 463: Electrocute's 5 s x the bridge's ElectrocuteDurationMod (the Ailment, Elemental
    Ailment and Lightning Ailment duration lines); 1 when the field wasn't fetched; Freeze / Pin unchanged."""
    from builder.search import models

    assert "ElectrocuteDurationMod" in models.IMMOBILISE_FIELDS
    assert models.immobilise_duration({}, "Electrocute") == pytest.approx(5.0)
    assert models.immobilise_duration({"ElectrocuteDurationMod": 1.6}, "Electrocute") == pytest.approx(8.0)
    assert models.immobilise_duration({"ElectrocuteDurationMod": 1.6, "FreezeDurationMod": 1.5}, "Freeze") == \
        pytest.approx(6.0)
    assert models.electrocute_duration_mod({"ElectrocuteDurationMod": -0.5}) == 0.0
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert 'field == "ElectrocuteDurationMod"' in text
    assert '"EnemyAilmentDuration", "EnemyElementalAilmentDuration", "EnemySapDuration"' in text
