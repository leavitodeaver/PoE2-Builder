"""POBA2D (R10, 1.0.0 line 556): Exposure's default is -30% under the 1.0 rules, -20% under 0.5. Pure (no PoB)."""

from __future__ import annotations

import re
from pathlib import Path

from builder.search import conditions

BRIDGE = Path(__file__).resolve().parents[1] / "engine" / "bridge.lua"


def test_exposure_default_follows_the_rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert conditions.exposure_default() == 30.0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert conditions.exposure_default() == 20.0
    monkeypatch.delenv("POE2_RULES", raising=False)  # (1.0 is the default)
    assert conditions.exposure_default() == 30.0


def test_the_engine_holds_the_same_numbers_and_installs_the_setter():
    text = BRIDGE.read_text(encoding="utf-8")
    ten = re.search(r"^BRIDGE_R10\.EXPOSURE_DEFAULT_10 = (\d+)$", text, re.M)
    old = re.search(r"^BRIDGE_R10\.EXPOSURE_DEFAULT_05 = (\d+)$", text, re.M)
    assert ten and float(ten.group(1)) == conditions.EXPOSURE_DEFAULT_10
    assert old and float(old.group(1)) == conditions.EXPOSURE_DEFAULT_05
    assert re.search(r"^\tBRIDGE_R10\.installExposureDefault\(\)", text, re.M)  # (in the install sequence)


def test_uptime_basis_names_the_rules_value(monkeypatch):
    line = "Attacks with this Weapon have 50% chance to inflict Exposure"
    stats = {"Speed": 2.0, "HitChance": 100.0, "_main_types": {"Attack"}}
    for rules, want in (("1.0", "-30%"), ("0.5", "-20%")):
        monkeypatch.setenv("POE2_RULES", rules)
        basis = conditions._exposure_uptime("Fire")([line], stats)[1]
        assert want in basis, basis
