"""GAP2 G2-04: under 1.0 Targes grant Parry instead of Raise Shield (1.0.0 line 1432), bases and uniques alike (pure)."""
import json
from pathlib import Path

import pytest

from builder.search import items10

POB = Path(__file__).resolve().parents[1] / "data" / "pob-bb52d6b368"


@pytest.fixture
def rules_10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


def test_every_pob_targe_grants_parry_under_1_0(rules_10):
    bases = json.loads((POB / "bases.json").read_text(encoding="utf-8"))["bases"]
    targes = [b for b in bases if b["name"].endswith(" Targe")]
    assert len(targes) >= 41
    for base in targes:
        out = items10.implicit_10(base)
        assert "Grants Skill: Parry" in out["implicit"] and "Raise Shield" not in out["implicit"], base["name"]
    other = next(b for b in bases if b["type"] == "Shield" and not items10.is_targe_10(b)
                 and "Raise Shield" in (b.get("implicit") or ""))
    assert items10.implicit_10(other)["implicit"] == other["implicit"]  # Tower / Crest shields keep Raise Shield


def test_a_1_0_class_name_and_venerable_defender_count(rules_10):
    assert items10.is_targe_10({"name": "Anything", "type": "Shield", "shieldClass": "Targes"})
    assert items10.is_targe_10({"name": "Runemastered Venerable Defender", "type": "Shield"})
    assert not items10.is_targe_10({"name": "Stratified Targe", "type": "Body Armour"})


def test_0_5_rules_keep_raise_shield(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    base = {"name": "Stratified Targe", "type": "Shield", "implicit": "Grants Skill: Raise Shield"}
    assert items10.implicit_10(base) is base


def test_a_unique_targe_grants_parry(rules_10):
    uniques = json.loads((POB / "uniques.json").read_text(encoding="utf-8"))["uniques"]
    wheel = next(u for u in uniques if u["name"] == "Arvil's Wheel")
    raw = items10.unique_10(wheel)["raw"]
    assert "Grants Skill: Parry" in raw and "Raise Shield" not in raw
