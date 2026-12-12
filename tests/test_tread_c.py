"""TREAD3 (part C of the 1.0 tree lines PoB can't read): the ledger's translations of the 1_0 tree's lines (pure).
Real PoB with tree 1_0: scratch/tread_c/work/probe_c.py (every replacement parses; the modifiers appear on the nodes)."""

import pytest

from builder import ledger

CASES = [
    ("Add 8% of maximum Energy Shield to your Stun Threshold", "tread3-es-to-stun-threshold",
     ["Gain 8% of maximum Energy Shield as additional Stun Threshold"]),
    ("Add 12% of maximum Energy Shield to your Ailment Threshold", "tread3-es-to-ailment-threshold",
     ["Gain 12% of maximum Energy Shield as additional Ailment Threshold"]),
    ("Add 50% of maximum Energy Shield to your Freeze Threshold", "tread3-es-to-freeze-threshold",
     ["Gain 50% of maximum Energy Shield as additional Freeze Threshold"]),
    ("Opening Blows have 30% increased Critical Damage Bonus", "tread3-opening-blows-crit-damage",
     ["30% increased Critical Damage Bonus against Enemies on Full Life"]),
    ("40% increased Melee Damage with Hits on targets within 2 metres", "tread3-melee-damage-close-range",
     ["40% increased Melee Damage with Hits at Close Range"]),
    ("3% increased Attack Speed per Enemy within 2 metres", "tread3-attack-speed-per-enemy-close",
     ["3% increased Attack Speed per Enemy in Close Range"]),
    ("20% Surpassing chance for Mace Slam Skills you use yourself to cause an Aftershock",
     "tread3-aftershock-mace-surpassing", ["Slam Skills have 20% more DPS while wielding a Mace"]),
    ("5% Surpassing chance for Slam Skills to cause an Aftershock", "tread3-aftershock-any-surpassing",
     ["Slam Skills have 5% more DPS"]),
    ("Hazards have 15% Surpassing Chance to Rearm", "tread3-hazard-rearm-surpassing",
     ["Hazards have 15% chance to Rearm after they are triggered"]),
    ("Enemies Pinned by you cannot deal Critical Hits", "tread3-pinned-cannot-crit",
     ["Pinned Enemies cannot deal Critical Hits"]),
    ("10% increased Reservation Efficiency of non-Minion Skills", "tread3-non-minion-reservation",
     ["Non-Minion Skills have 10% increased Reservation Efficiency"]),
    ("50% reduced duration of Chill inflicted on you while you have a Totem", "tread3-totem-chill-duration",
     ["50% reduced Chill Duration on you while you have a Totem"]),
    ("+1% to Maximum Elemental Resistances while you have a Totem", "tread3-totem-max-elemental-res",
     ["+1% to all Maximum Elemental Resistances while you have a Totem"]),
    ("Gain 25% of Cold Damage as Extra Fire Damage against Frozen targets", "tread3-cold-as-fire-vs-frozen",
     ["Gain 25% of Cold Damage as Extra Fire Damage against Frozen Enemies"]),
    ("Storm and Plant Spells:", "tread3-storm-plant-header", []),
    ("• deal 50% more damage", "tread3-storm-plant-damage",
     ["Storm and Plant Spells: deal 50% more damage cost 0% less have 0% less duration"]),
    ("• cost 50% less", "tread3-storm-plant-cost",
     ["Storm and Plant Spells: deal 0% more damage cost 50% less have 0% less duration"]),
    ("• have 75% less duration", "tread3-storm-plant-duration",
     ["Storm and Plant Spells: deal 0% more damage cost 0% less have 75% less duration"]),
    ("• Red: Ignite", "tread3-support-colour-immunity-red",
     ["Immunity to Ignite if a majority of your socketed support gems are Red"]),
    ("• Green: Shock", "tread3-support-colour-immunity-green",
     ["Immunity to Shock if a majority of your socketed support gems are Green"]),
    ("• Blue: Chill", "tread3-support-colour-immunity-blue",
     ["Immunity to Chill if a majority of your socketed support gems are Blue"]),
    ("Sword Skills have 3% increased Area of Effect per Enemy killed Recently, up to a maximum of 30%",
     "tread3-sword-aoe-per-kill", ["3% increased Area of Effect with Swords per Enemy killed Recently, up to 30%"]),
]


@pytest.mark.parametrize("line,entry_id,expected", CASES)
def test_tread3_translation(line, entry_id, expected):
    found = ledger.translate(line)
    assert found is not None, line
    entry, lines = found
    assert entry.id == entry_id
    assert lines == expected


def test_tread3_ids_unique_and_tagged():
    """Every TREAD3 entry is unique and labels its 1.0 preview source."""
    mine = [e for e in ledger.entries() if e.id.startswith("tread3-")]
    assert len({e.id for e in mine}) == len(mine)
    assert all("1.0 PREVIEW (GGG 73854d1)" in e.notes for e in mine)


CASES_2 = [
    ("15% increased Shade duration", "tread3-shade-duration", ["mult:ShadeDuration 15"]),
    ("12% increased damage with Shades", "tread3-shade-damage", ["mult:ShadeDamage 12"]),
    ("50% increased Damage with Shield Skills", "tread3-shield-skill-damage", ["if:TreadShieldSkillMain 50% increased Damage"]),
    ("Skills which create Fissures have 10% increased Duration", "tread3-fissure-duration",
     ["if:TreadFissureMain 10% increased Skill Effect Duration"]),
    ("+1 to Trap Limit", "tread3-trap-limit", ["mod:ActiveTrapLimit BASE 1"]),
    ("Attacks have 25% chance to Maim on Hit", "tread3-model-read-debuff-lines", []),
    ("Enemies are Maimed for 4 seconds after becoming Unpinned", "tread3-model-read-debuff-lines", []),
]


@pytest.mark.parametrize("line,entry_id,expected", CASES_2)
def test_tread3_translation_models(line, entry_id, expected):
    entry, lines = ledger.translate(line)
    assert entry.id == entry_id
    assert lines == expected


def test_tread3_shade_inputs_feed_the_ambush_model():
    """The Shade lines reach the Ambush model: longer-lived Shades and a bigger Shade part (stealth.shade_inputs)."""
    from builder.preview import stealth
    from builder.search import models

    lines = [{"text": "15% increased Shade duration", "source": "passive:1"},
             {"text": "20% increased Shade duration", "source": "passive:2"},
             {"text": "12% increased damage with Shades", "source": "passive:3"}]
    inputs = models.read_inputs(lines)
    assert inputs.total("ShadeDuration") == 35 and inputs.total("ShadeDamage") == 12

    class Build:
        def call(self, name, **_):
            assert name == "sourceLines"
            return {"lines": lines}

    seconds, part, how = stealth.shade_inputs(Build())
    assert seconds == pytest.approx(6.0 * 1.35) and part == pytest.approx(0.5 * 1.12)
    assert "Shade duration" in how and "damage with Shades" in how
    # a Shade made every 3 s: 2 alive at 6 s, 3 at 8.1 s
    assert stealth.shades_alive(3.0) == 2 and stealth.shades_alive(3.0, seconds=seconds) == 3
    more_plain = stealth.ambush_more(1.0, 1.0, 0, 2)[1]
    more_tree = stealth.ambush_more(1.0, 1.0, 0, 2, shade_damage=part)[1]
    assert more_plain == pytest.approx(2.0) and more_tree == pytest.approx(1 + 2 * 0.56)


def test_tread3_corpse_keep_reads_the_1_0_wording():
    from builder.search import models

    assert models.CORPSE_KEEP_LINE.match("15% chance to not destroy Corpses when Consuming them").group(1) == "15"
    assert models.CORPSE_KEEP_LINE.match("5% chance to not destroy Corpses when Consuming Corpses")
    assert ledger.model_entry("15% chance to not destroy Corpses when Consuming them").id == "tread3-corpse-keep-them"


def test_tread3_conditions_name_pob_skill_types():
    conditions = {c["id"]: c for c in ledger.conditions()}
    # (RECHECK2) 1.0 renamed the type ShieldSkill: either type, or a 1.0 Shield Skill by name
    assert conditions["TreadShieldSkillMain"]["skill_types_any"] == ["RequiresShield", "ShieldSkill"]
    assert conditions["TreadFissureMain"]["skill_types"] == ["CreatesFissure"]


def test_tread3_flask_used_past_8s_lines():
    """The 1.0 tree's "used a Flask in the past 8 seconds" lines count at the share the build's flask uses keep them on."""
    from builder.search import passive_models as pm

    tree = ["10% increased Attack Speed if you've used a Flask in the past 8 seconds",
            "50% increased Accuracy Rating if you've used a Life Flask in the past 8 seconds",
            "10% increased Cast Speed if you've used a Mana Flask in the past 8 seconds"]
    mods, notes = pm.flask_used_model(tree, {"Life": (0.0625, "x"), "Mana": (0.0, "none")})
    by = {m["line"]: m["scale"] for m in mods}
    assert by["1% increased Accuracy Rating"] == pytest.approx(25.0)  # 0.0625/s x 8 s = 50% of the fight
    assert by["1% increased Attack Speed"] == pytest.approx(5.0)  # either kind: Life's 50%
    assert "1% increased Cast Speed" not in by  # no Mana Flask uses: 0, with its note
    assert any("Life or Mana Flask" in n["play"] for n in notes)
    assert all(any(p.match(t) for p in pm.flask_used_patterns()) for t in tree)
    assert ledger.translate(tree[0])[0].id == "tread3-flask-used-past-8s"


def test_tread3_melee_totem_limit():
    entry, lines = ledger.translate("+1 to maximum number of Summoned Totems which use Melee Attacks")
    assert entry.id == "tread3-melee-totem-limit" and lines == ["if:TreadMeleeTotem +1 to maximum number of Summoned Totems"]
    # (RECHECK2, 27312575) Shockwave Totem carries base_skill_summons_melee_attacking_totems; Ancestral Warrior
    # Totem's limit is non-modifiable
    assert {c["id"]: c for c in ledger.conditions()}["TreadMeleeTotem"]["skills"] == "^Shockwave Totem$"


def test_tread3_stealth_side_lines():
    from builder.preview import stealth

    shares = stealth.stealth_side_shares(0.1, 2.0, 1.5)  # an Ambush every 10 s, 2 uses/s
    assert shares["alert"] == pytest.approx(0.85) and shares["ambush"] == pytest.approx(0.1 / 1.5)
    assert shares["stealth"] == pytest.approx(0.05)
    texts = ["30% increased Damage against High Alert Enemies", "40% increased Critical Damage Bonus with Ambushing Skills",
             "40% increased Mana Regeneration rate while in Stealth"]
    mods, notes = stealth.stealth_side_lines(texts, shares, "Shadow Assault")
    by = {(m["line"], m.get("skill")): m["scale"] for m in mods}
    assert by[("1% increased Damage", None)] == pytest.approx(25.5)
    assert by[("1% increased Critical Damage Bonus", "Shadow Assault")] == pytest.approx(40 * 0.1 / 1.5, abs=1e-3)
    assert by[("1% increased Mana Regeneration Rate", None)] == pytest.approx(2.0)
    assert stealth.stealth_side_lines(texts, stealth.stealth_side_shares(0.0, 2.0, 1.5), "x")[0] == []
    assert all(ledger.translate(t)[0].id == "tread3-stealth-side-lines" for t in texts)


def test_tread3_frenzy_and_heat_lines():
    from builder.search import models

    texts = ["25% increased Damage if you've consumed a Frenzy Charge in the past 8 seconds",
             "5% increased Skill Speed if you've consumed a Frenzy Charge in the past 8 seconds",
             "Skills that have consumed a Frenzy Charge Gain 15% of Damage as Extra Cold Damage"]
    mods, _ = models.frenzy_consumed_10_mods(texts, (0.0625, "x"), 0.5)
    by = {m["line"]: m["scale"] for m in mods}
    # (TREADM1: the Skill Speed line is r10_tread_b.charge_8s_model's / tread-b-skill-speed-if-consumed-frenzy-8s', not
    # read here: one reader per line)
    assert by["1% increased Damage"] == pytest.approx(12.5) and "1% increased Skill Speed" not in by
    assert by["Gain 1% of Damage as Extra Cold Damage"] == pytest.approx(15 * 0.125)
    assert models.frenzy_consumed_10_mods(texts, None, 0.5)[0] == []
    assert [ledger.translate(t)[0].id for t in texts] == ["tread3-frenzy-consumed-lines",
                                                         "tread-b-skill-speed-if-consumed-frenzy-8s",
                                                         "tread3-frenzy-consumed-lines"]
    main = models.Skill(name="Explosive Grenade")
    stats = {"Speed": 1.0}
    mods, _ = models.heat_consumed_model(main, stats, 2.5, "x",
                                         ["Skills consuming Heat Gain 15% of Damage as Extra Fire damage"])
    share = min(1.0, 2.5 / (models.heat_cost("Explosive Grenade") * 1.0))
    fire = sum(m["scale"] for m in mods if m["line"] == "Gain 1% of Damage as Extra Fire Damage")
    # (RECHECK2: the mod values are rounded to 4 places; under 0.5 the share is 1/6, so compare to 1e-3)
    assert fire == pytest.approx(50 * share + 15 * share, abs=1e-3) and len(mods) == 2
