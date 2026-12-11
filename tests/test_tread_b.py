"""TREAD2 (R10): part B of the 1.0 tree lines PoB can't read (ledger/entries/tree10-b.yaml; passive_models' 1.0 flask
lines). Pure: the ledger's translations of the 1.0 preview tree's own texts (GGG 73854d1), and the flask-use model.
Real PoB's reading of every replacement on the 1_0 tree's nodes: scratch/tread2/prove_nodes.py (probe POE2T19852)."""
import pytest

from builder import ledger
from builder.search import passive_models as pm


@pytest.mark.parametrize("line, entry, lines", [
    ("12% increased Mana Cost Efficiency of Skills used by Totems", "tread-b-totem-mana-cost-efficiency",
     ["Skills used by Totems have 12% increased Mana Cost Efficiency"]),
    ("Opening Blows deal 60% increased Damage", "tread-b-opening-blows-damage",
     ["60% increased Damage with Hits against Enemies on Full Life"]),
    ("Add 30% of maximum Energy Shield to your Ailment Threshold", "tread-b-ailment-threshold-from-es",
     ["+30 to Ailment Threshold per 100 Maximum Energy Shield"]),
    ("1% increased Chaos Damage over Time per 1% Capped Chaos Resistance", "tread-b-chaos-dot-per-capped-chaos-res",
     ["1% increased Chaos Damage over Time per 1% Chaos Resistance"]),
    ("Unaffected by Bleeding", "tread-b-unaffected-by-bleeding", ["Immune to Bleeding"]),
    ("20% increased Armour if you've consumed an Endurance Charge in the past 8 seconds",
     "tread-b-armour-if-consumed-endurance-8s", ["20% increased Armour if you've consumed an Endurance Charge Recently"]),
    ("20% increased Critical Damage Bonus if you've consumed a Power Charge in the past 8 seconds",
     "tread-b-crit-bonus-if-consumed-power-8s",
     ["20% increased Critical Damage Bonus if you've consumed a Power Charge Recently"]),
    ("12% increased Skill Speed if you've consumed a Frenzy Charge in the past 8 seconds",
     "tread-b-skill-speed-if-consumed-frenzy-8s", ["12% increased Skill Speed if you've consumed a Frenzy Charge Recently"]),
    ("Skills which create Fissures deal 12% increased Damage", "tread-b-fissure-skill-damage",
     ["if:TreadBFissureMain 12% increased Damage"]),
])
def test_tree10_b_translations(line, entry, lines):
    found = ledger.translate(line)
    assert found is not None and found[0].id == entry and found[1] == lines


def test_fissure_condition_names_the_skill_type():
    found = [c for c in ledger.conditions() if c["id"] == "TreadBFissureMain"]
    assert found and found[0]["skill_types"] == ["CreatesFissure"]


FLASK_LINES = [
    "30% increased Spell Damage if you've used a Mana Flask in the past 8 seconds",
    "25% increased Mana Cost Efficiency of Attacks if you've",  # (PoB's first half of the split line carries the number)
    "used a Mana Flask in the past 8 seconds",
    "10% increased Mana Recovery Rate if you've used a Mana Flask in the past 8 seconds",
    "20% increased Deflection Rating if you've used a Life Flask in the past 8 seconds",
    "20% increased Evasion Rating if you've used a Life Flask in the past 8 seconds",
    "40% increased Life Regeneration rate if you've used a Life Flask in the past 8 seconds",
]


def test_flask_lines_are_model_reads():
    for text in FLASK_LINES:
        assert ledger.model_entry(text).id == "tread-b-flask-used-past-8s", text
        assert ledger.translate(text)[1] == []  # (nothing added to PoB: the model counts it)


def test_flask_used_model_reads_the_1_0_lines_at_an_8_second_window():
    # Mana Flask used every 16 s: on half the fight; Life Flask every 4 s: all of it
    mods, notes = pm.flask_used_model(FLASK_LINES, {"Life": (0.25, "x"), "Mana": (1 / 16, "y")})
    got = {m["line"]: m["scale"] for m in mods}
    assert got["1% increased Spell Damage"] == pytest.approx(15.0)
    assert got["1% increased Mana Cost Efficiency of Attacks"] == pytest.approx(12.5)
    assert got["1% increased Mana Recovery rate"] == pytest.approx(5.0)
    assert got["1% increased Deflection Rating"] == pytest.approx(20.0)
    assert got["1% increased Evasion Rating"] == pytest.approx(20.0)
    assert got["1% increased Life Regeneration rate"] == pytest.approx(40.0)
    assert all("8 s" in n["label"] for n in notes)
    # no flask equipped: nothing counted (no flat rate), each line said
    mods, notes = pm.flask_used_model(FLASK_LINES, {})
    assert mods == [] and len(notes) == 6 and all("no " in n["basis"] for n in notes)


def test_flask_used_model_keeps_the_0_5_lines():
    mods, _ = pm.flask_used_model(["10% increased Cast Speed if you've used a Mana Flask Recently"], {"Mana": (0.125, "y")})
    assert [(m["line"], m["scale"]) for m in mods] == [("1% increased Cast Speed", 5.0)]
