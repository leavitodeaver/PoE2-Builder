"""ITEMS13 (13 Dec 2026): Powertread's "20% chance when you spawn a Remnant for it to be a Power Charge Remnant instead",
both sides (r10_models10.POWER_REMNANT's note): Power Charges from the build's collected Remnants, and each
type-specific Remnant effect at 80%. Pure tests."""
from __future__ import annotations

import faulthandler

import pytest

from builder.search import conditions, r10_models10, recovery
from builder.search.assumptions import EXTRA_REMNANT_STAT, infusion_supply

faulthandler.disable()
LINE = "20% chance when you spawn a Remnant for it to be a Power Charge Remnant instead"


def skill(name, support=None, **extra):
    return {"name": name, "disabled": False, "levelStats": {},
            "supportStats": {EXTRA_REMNANT_STAT: support} if support else {}, **extra}


def test_the_line_gives_the_share_and_the_typed_keep():
    assert r10_models10.power_remnant_share([LINE]) == pytest.approx(0.2)
    assert r10_models10.power_remnant_share([LINE, LINE]) == pytest.approx(0.4)
    keep, how = r10_models10.typed_remnant_keep([LINE])
    assert keep == pytest.approx(0.8) and "Powertread" in how
    assert r10_models10.typed_remnant_keep(["+1 to Maximum Power Charges"]) == (1.0, "")


def test_the_charge_model_reads_the_line_as_a_power_charge_source_only():
    got = conditions._charge_rate(LINE, "Power", {"_power_remnants": (0.3, "20% x 1.5 Remnants")})
    assert got[0] == pytest.approx(0.3) and "1.5 Remnants" in got[1]
    assert conditions._charge_rate(LINE, "Frenzy", {"_power_remnants": (0.3, "")}) is None
    zero = conditions._charge_rate(LINE, "Power", {})
    assert zero[0] == 0.0 and "0, said" in zero[1]


def test_infusion_remnants_are_kept_at_80_percent():
    plain, _ = infusion_supply({"Frost Bomb": skill("Frost Bomb", cooldownRecovery=1.0)}, [], set())
    cut, used = infusion_supply({"Frost Bomb": skill("Frost Bomb", cooldownRecovery=1.0)}, [LINE], set())
    assert plain["Cold"] > 0 and cut["Cold"] == pytest.approx(plain["Cold"] * 0.8)
    assert any("Powertread" in u for u in used)


def test_life_remnants_own_recovery_at_80_percent_and_the_pickup_lines_whole():
    def run(texts):
        income = recovery.Income()
        recovery.remnant_income(income, {recovery.LIFE_REMNANTS: {"gain": 100.0, "levelStats": {}}},
                                {"Life": 1000.0}, texts, hits=2.0, crits=0.0, ailment_share=0.0, ailment_how="",
                                enemies=0.0)
        return income.rates["LifeRemnantRecovery"]

    assert run([LINE]) == pytest.approx(run([]) * 0.8)
    pickup = "Recover 2% of maximum Life when you collect a Remnant"
    assert recovery.REMNANT_PICKUP.search(pickup)
    own = run([]) * 0.8
    # the pickup part (2% of 1000 Life a Remnant) counts every Remnant: unchanged by the line
    assert run([LINE, pickup]) - own == pytest.approx(run([pickup]) - run([]))


def test_the_power_charges_box_takes_the_line_as_a_generator():
    box = next(c for c in conditions.CONDITIONS if c.var == "usePowerCharges")
    gens, _ = box.patterns()
    assert any(p.search(LINE) for p in gens)
    frenzy = next(c for c in conditions.CONDITIONS if c.var == "useFrenzyCharges")
    assert not any(p.search(LINE) for p in frenzy.patterns()[0])


def test_power_leylines_give_power_charges_at_the_users_75_percent():
    text = ("While active, the earth offers its lifeforce to you, revealing areas of latent Power. Standing over the area "
            "for the full duration causes the energy to dissipate and grants you a Power Charge.")
    got = conditions._charge_rate(text, "Power", {"_power_leylines": {"skill_leylines_lifetime_ms": 900,
                                                                       "skill_leylines_respawn_time_ms": 6000}})
    assert got[0] == pytest.approx(0.75 / 6.9) and "75%" in got[1] and "never standing on one: 0" in got[1]
    assert conditions._charge_rate(text, "Power", {})[0] == pytest.approx(0.75 / 6.9)  # (level 9's own numbers)
    assert conditions._charge_rate(text, "Frenzy", {}) is None
    box = next(c for c in conditions.CONDITIONS if c.var == "usePowerCharges")
    assert any(p.search(text) for p in box.patterns()[0])


def test_gloomforms_doubled_evasion_while_sprinting_is_a_sprint_row_gain_only():
    stats = {"MovementSpeedMod": 1.0, "enemySkillTime": 0.7, "EvadeChance": 0, "EffectiveBlockChance": 0}
    row = recovery.sprint_row(["Evasion Rating is doubled while Sprinting"], stats, "Xesht, We That Are One")
    assert row is not None and "Evasion Rating doubled (Gloomform)" in row["basis"]
    assert "count 0 in every number" in row["basis"]
