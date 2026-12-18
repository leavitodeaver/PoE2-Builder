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
    # (TREADM1, A67-125: the ES-to-Ailment-Threshold line is tree10-c's tread3-es-to-ailment-threshold, PoB's % form)
    ("Add 30% of maximum Energy Shield to your Ailment Threshold", "tread3-es-to-ailment-threshold",
     ["Gain 30% of maximum Energy Shield as additional Ailment Threshold"]),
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


# --- Pass 2 ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("line, entry, lines", [
    ("20% increased Electrocution Duration", "tread-b-electrocution-duration", ["mod:EnemyElectrocuteDuration INC 20"]),
    ("20% increased effect of Intimidate", "tread-b-intimidate-effect",
     ["Enemies Intimidated by you take 2% increased Damage"]),
    ("5% increased Physical Damage per Blinded Enemy in your Presence", "tread-b-physical-per-blinded-enemy",
     ["5% increased Physical Damage against Blinded Enemies"]),
    ("50% reduced duration of Shock inflicted on you while you have a Totem", "tread-b-shock-on-you-with-totem",
     ["50% reduced Shock Duration on you while you have a Totem"]),
    ("You deal no Damage over Time", "tread-b-no-damage-over-time", ["100% less Damage over Time"]),
    # (TREADM1: every "Skills that have consumed a Frenzy Charge Gain" line is tread3-frenzy-consumed-lines', read by
    # models.frenzy_consumed_10_mods; PoB gets nothing)
    ("Skills that have consumed a Frenzy Charge Gain 15% of Damage as Extra Lightning Damage",
     "tread3-frenzy-consumed-lines", []),
    ("66% less effect of Archon Buffs on you", "tread-b-archon-effect-less", ["mult:ArchonEffectLess 66"]),  # (MECHR18: multiplicative)
])
def test_tree10_b_pass2_translations(line, entry, lines):
    found = ledger.translate(line)
    assert found is not None and found[0].id == entry and found[1] == lines


def test_model_regexes_take_the_1_0_wording():
    from builder.search import models as m

    em = m.ESCALATING_MAYHEM.search("10% increased Damage for each Hazard triggered in the last 8 seconds, up to 50%")
    assert em and float(em.group(1)) == 10 and float(em.group("window")) == 8 and float(em.group(3)) == 50
    old = m.ESCALATING_MAYHEM.search("10% increased Damage for each Hazard triggered Recently, up to 50%")
    assert old and old.group("window") is None and float(old.group(3)) == 50
    assert m.hazard_lines(["Hazards have 10% Surpassing Chance to Rearm"]) == (0.0, 10.0)
    assert m.hazard_lines(["Hazards have 25% chance to rearm after they are triggered"]) == (0.0, 25.0)
    # (TREADM1 merge: the 1.0 Surpassing Fissure line has ONE reader, TREAD4's FISSURE_SURPASSING / fissure_extra_chance;
    # TREAD2's widened FISSURE_CHANCE would have summed it a second time, A67-128)
    for text, value in (("15% Surpassing Chance to create an additional Fissure", 0.15),
                        ("Skills which create Fissures have a 20% chance to create an additional Fissure", 0.20)):
        assert m.fissure_extra_chance([text], 0.0) == value
    assert not m.FISSURE_CHANCE.match("15% Surpassing Chance to create an additional Fissure")
    assert m.AFTERSHOCK_LINES[0][0].match("10% Surpassing chance for Slam Skills you use yourself to cause an Aftershock")
    assert m.AFTERSHOCK_LINES[0][0].match("25% chance for Slam Skills you use yourself to cause an additional Aftershock")
    cs = m.COUNTERSTANCING.match("Successfully Parrying a Melee Hit grants 40% increased damage to your next Projectile Attack")
    assert cs and cs.group(3).title() == "Projectile"


def test_escalating_mayhem_counts_its_own_window(monkeypatch):
    from builder.search import models as m

    monkeypatch.setattr(m, "hazard_rate_on_boss", lambda *a, **k: (1.0, ["one a second"]))
    eight, _ = m.escalating_mayhem_model(["10% increased Damage for each Hazard triggered in the last 8 seconds, up to 50%"],
                                         {}, None, {})
    four, _ = m.escalating_mayhem_model(["5% increased Damage for each Hazard triggered Recently, up to 50%"], {}, None, {})
    assert eight[0]["scale"] == pytest.approx(50.0)  # (8 hazards x 10%, capped at 50)
    assert four[0]["scale"] == pytest.approx(20.0)   # (4 hazards x 5%)


# --- The 8 s consumed-charge model (the manager's ruling 10 Dec 23:16 (1)) ------------------------------------------------

def test_charge_8s_model_reads_the_builds_own_spending():
    from builder.search import r10_tread_b as t8

    texts = ["20% increased Armour if you've consumed an Endurance Charge in the past 8 seconds",
             "20% increased Critical Damage Bonus if you've consumed a Power Charge in the past 8 seconds",
             "12% increased Skill Speed if you've consumed a Frenzy Charge in the past 8 seconds"]
    assert [k for *_, k in t8.charge_8s_lines(texts)] == ["Endurance", "Power", "Frenzy"]
    # Power: one consumed every 4 s, evenly (tries 0.25/s all finding one): always within 8 s; PoB's stopgap off (none held)
    # Endurance: nothing consumes them, PoB's stopgap on (one held): corrected down by the whole line
    # Frenzy: random reading (no asked rate), 0.05/s: 1 - e^-0.4
    mods, notes = t8.charge_8s_model(texts, {"Power": (0.25, "Spark"), "Frenzy": (0.05, "x")},
                                     {"Endurance": 2, "Power": 0, "Frenzy": 1}, {"Power": 0.25})
    got = {m["line"]: m["scale"] for m in mods}
    assert got["1% increased Critical Damage Bonus"] == pytest.approx(20.0)
    assert got["1% increased Armour"] == pytest.approx(-20.0)
    assert got["1% increased Skill Speed"] == pytest.approx(12.0 * ((1 - __import__("math").exp(-0.4)) - 1.0), abs=1e-3)
    assert len(notes) == 3 and "Nothing in the build consumes Endurance" in notes[0]["play"]


def test_charge_8s_model_respects_a_ban_and_no_lines():
    from builder.search import r10_tread_b as t8

    line8 = "20% increased Armour if you've consumed an Endurance Charge in the past 8 seconds"
    assert t8.charge_8s_model([line8], {}, {"Endurance": 0}, forbidden={"tread-b-armour-if-consumed-endurance-8s"}) == ([], [])
    assert t8.charge_8s_model(["20% increased Armour"], {}, {}) == ([], [])
    # (0.5's "Recently" line is MECHC75's, not this model's)
    assert not t8.CHARGE_8S.match("20% increased Armour if you've consumed an Endurance Charge Recently")


def test_capped_attack_speed_per_dexterity():
    from builder.search import r10_tread_b as t8

    text = "1% increased Attack Speed per 20 Dexterity, up to a maximum of 12%"
    assert ledger.model_entry(text).id == "tread-b-model-capped-attack-speed-per-dex"
    for dex, value in ((139, 6.0), (240, 12.0), (400, 12.0)):
        mods, notes = t8.capped_dex_attack_speed([text], dex)
        assert mods[0]["line"] == "1% increased Attack Speed" and mods[0]["scale"] == pytest.approx(value)
    assert t8.capped_dex_attack_speed([text], 19)[0] == []
    assert t8.capped_dex_attack_speed([text], 300, {"tread-b-model-capped-attack-speed-per-dex"}) == ([], [])
