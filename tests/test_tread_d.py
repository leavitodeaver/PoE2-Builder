"""TREAD4 (part D of the 1.0 tree lines PoB can't read): the ledger's rewrites, the model readers and the items_only skip.
Pure (no PoB). Real PoB with the 1_0 tree: scratch/tread_d/work/apply_probe.py (probes POE2T19950-19954)."""

from __future__ import annotations

import pytest

from builder.ledger import translate
from builder.search import models
from builder.search.passive_models import FLASK_USED_LINES, flask_used_model


@pytest.mark.parametrize("line, entry, out", [
    # (TREADM1: the consumed-Frenzy Damage and Gain lines are tread3-frenzy-consumed-lines' (models.frenzy_consumed_10_mods),
    # ES to Stun Threshold tread3-es-to-stun-threshold's (the same PoB Stun Threshold base))
    ("15% increased Damage if you've consumed a Frenzy Charge in the past 8 seconds", "tread3-frenzy-consumed-lines", []),
    ("18% increased Fire Damage if you've consumed an Endurance Charge in the past 8 seconds",
     "tree10-d-endurance-consumed-fire-damage", ["18% increased Fire Damage if you've consumed an Endurance Charge Recently"]),
    ("Gain 15% of Damage as Extra Fire Damage if you've consumed an Endurance Charge in the past 8 seconds",
     "tree10-d-endurance-consumed-extra-fire",
     ["Gain 15% of Damage as Extra Fire Damage if you've consumed an Endurance Charge Recently"]),
    ("Skills that have consumed a Frenzy Charge Gain 15% of Damage as Extra Lightning Damage",
     "tread3-frenzy-consumed-lines", []),
    ("Add 12% of maximum Energy Shield to your Stun Threshold", "tread3-es-to-stun-threshold",
     ["Gain 12% of maximum Energy Shield as additional Stun Threshold"]),
    ("+1 to Ballista Totem Limit", "tree10-d-ballista-limit", ["+1 to maximum number of Summoned Ballista Totems"]),
    ("8% increased Attack Area of Effect while wielding a Quarterstaff", "tree10-d-attack-area-quarterstaff",
     ["8% increased Area of Effect for Attacks while wielding a Quarterstaff"]),
    ("2% increased Attack Speed with Swords per Enemy killed Recently, up to a maximum of 20%", "tree10-d-sword-speed-per-kill",
     ["2% increased Attack Speed with Swords per Enemy killed Recently, up to 20%"]),
    ("25% increased Mana Cost Efficiency of Channelling Skills", "tree10-d-channelling-mana-cost-efficiency",
     ["Channelling Skills have 25% increased Mana Cost Efficiency"]),
    ("50% reduced duration of Ignites inflicted on you while you have a Totem", "tree10-d-ignite-duration-on-you-totem",
     ["50% reduced Ignite Duration on you while you have a Totem"]),
    ("10% increased Critical Damage Bonus for each Enemy you've Pinned in the past 8 seconds", "tree10-d-crit-bonus-per-pinned",
     ["10% increased Critical Damage Bonus if you've Pinned an Enemy Recently"]),
    ("15% increased Spell Damage while wielding a Martial Weapon", "tree10-d-spell-damage-martial-weapon",
     ["LedgerCond:UsingMartialWeapon 15% increased Spell Damage"]),
    ("3% increased Damage with Shield Skills per 2% Chance to Block Attack Damage", "tree10-d-shield-skill-damage-per-block",
     ["LedgerSkillType:RequiresShield 3% increased Damage per 2% Chance to Block Attack Damage"]),
    ("50% more Armour from Equipped Boots while you have a Totem", "tree10-d-boots-armour-with-totem",
     ["LedgerSlot:Boots 50% more Armour while you have a Totem"]),
    ("Hits ignore Physical Damage Reduction of Pinned Enemy Monsters", "tree10-d-ignore-pdr-pinned",
     ["LedgerEnemyCond:Pinned Hits have 100% chance to ignore Enemy Monster Physical Damage Reduction"]),
    ("20% increased Skill Effect Duration for Plant Skills", "tree10-d-plant-skill-duration",
     ["20% increased Skill Effect Duration with Plant Skills"]),
])
def test_rewrites(line, entry, out):
    found = translate(line, tree=True)
    assert found is not None and found[0].id == entry
    assert found[1] == out


@pytest.mark.parametrize("line, entry", [
    ("Deal 20% more Damage for 8 seconds when you are Hit by an Enemy when on Low Life", "tree10-d-pain-attunement-model-read"),
    ("Gain Arcane Surge when you Shapeshift to Human form after", "tree10-d-surging-beast-head-model-read"),
    ("Banners also grant +25% to all Elemental Resistances for affected targets", "tree10-d-banner-res-for-model-read"),
    ("10% Surpassing chance for Shapeshift Slam Skills you use yourself to cause an Aftershock",
     "tree10-d-shapeshift-aftershock-model-read"),
    ("Recover 3% of maximum Life on Kill if you have used a Life Flask in the past 8 seconds",
     "tree10-d-flask-used-past-8s-model-read"),
])
def test_model_reads_add_no_line(line, entry):
    """A line a model reads gets no ledger line of its own (Pain Attunement's model would otherwise count twice)."""
    found = translate(line, tree=True)
    assert found is not None and found[0].id == entry and found[1] == []


def test_waveshaper_head_not_on_tree():
    """The 1.0 notable's first half shares Waveshaper's words: on the tree it must not become ES Recharge (an OVERCOUNT)."""
    head = "Increases and Reductions to Mana Regeneration Rate also"
    item = translate(head)
    assert item is not None and item[0].id == "uniques-waveshaper-mana-regen-to-es-recharge"
    on_tree = translate(head, tree=True)
    assert on_tree is None or on_tree[0].id != "uniques-waveshaper-mana-regen-to-es-recharge"


def test_model_regexes_take_1_0_words():
    assert models.BANNER_RES.match("Banners also grant +25% to all Elemental Resistances for affected targets")
    assert models.BANNER_RES.match("Banners also grant +25% to all Elemental Resistances to affected targets")
    total, _ = models.aftershock_chance(
        ["10% Surpassing chance for Shapeshift Slam Skills you use yourself to cause an Aftershock",
         "15% chance for Shapeshift Slam Skills you use yourself to cause an additional Aftershock"],
        [], yourself=True, mace=False, shapeshift=True)
    assert total == pytest.approx(25.0)


def _uses(life=0.0, mana=0.0):
    return {"Life": (life, "test"), "Mana": (mana, "test")}  # (TREADM1: "Any" is the model's own share)


def test_flask_lines_at_the_build_use_share():
    texts = ["25% increased Damage if you've used a Life Flask in the past 8 seconds",
             "2% of Damage is taken from Mana before Life if you've", "used a Mana Flask in the past 8 seconds",
             "6% increased Attack Speed if you've used a Flask in the past 8 seconds"]
    # Life flask every 16 s: on half the fight; no Mana flask use
    mods, notes = flask_used_model(texts, _uses(life=1 / 16))
    by_text = {m["line"]: m["scale"] for m in mods}
    assert by_text["1% increased Damage"] == pytest.approx(12.5)
    assert by_text["1% increased Attack Speed"] == pytest.approx(3.0)  # either flask: the Life one, half the fight
    assert "1% of Damage is taken from Mana before Life" not in by_text  # no Mana flask use: 0, a row says so
    assert any("Mana before Life" in n["label"] for n in notes)
    # both flasks half the fight each, independent: either on 75%
    mods, _ = flask_used_model(texts, _uses(life=1 / 16, mana=1 / 16))
    by_text = {m["line"]: m["scale"] for m in mods}
    assert by_text["1% increased Attack Speed"] == pytest.approx(6 * 0.75)
    assert by_text["1% of Damage is taken from Mana before Life"] == pytest.approx(1.0)


def test_no_flask_no_bonus():
    mods, notes = flask_used_model(["20% increased Damage if you've used a Life Flask in the past 8 seconds"], {})
    assert mods == [] and notes[0]["value"].startswith("0.00")


def test_flask_keys_have_a_pool():
    for key in FLASK_USED_LINES:
        assert key.split(":")[0] in ("Life", "Mana", "Any")


def test_fissure_surpassing_uncapped():
    texts = ["10% Surpassing Chance to create an additional Fissure"] * 6 + ["20% Surpassing Chance to create an additional Fissure",
                                                                            "15% Surpassing Chance to create an additional Fissure"]
    assert models.fissure_extra_chance(texts, 0.0) == pytest.approx(0.95)
    assert models.fissure_extra_chance(texts + ["Skills which create Fissures have a 50% chance to create an additional Fissure"],
                                       10.0) == pytest.approx(1.55)  # past 100%: Surpassing, one more and 55%
    assert models.fissure_extra_chance(["Skills which create Fissures have a 80% chance to create an additional Fissure"],
                                       40.0) == pytest.approx(1.0)  # 0.5's words alone: held to 100%


class _Build:
    def __init__(self, lines, sources):
        self._lines, self.decay_sources = lines, sources

    def main_group(self):
        return None

    def groups(self):
        return []

    def call(self, method, **_):
        assert method == "sourceLines"
        return {"lines": [{"text": t, "source": "passive:Decay"} for t in self._lines]}


def test_decay_inflicted_scales_each_source():
    from builder.preview import soul

    build = _Build(["17% increased Decay inflicted", "17% increased Decay inflicted",
                    "3% increased Decay inflicted per 100 maximum Life"], [("Herald of Chayula", 10.0, 1.0)])
    out, how = soul.decay_sources(build)
    assert out == [("Herald of Chayula", pytest.approx(13.4), 1.0)]
    assert "34% increased Decay inflicted" in how[-1]
    assert soul.decay_sources(_Build([], [("Herald of Chayula", 10.0, 1.0)]))[0] == [("Herald of Chayula", 10.0, 1.0)]


@pytest.mark.parametrize("line, entry", [
    ("Enemies you Heavy Stun while Shapeshifted are Intimidated for 6 seconds",
     "tree10-d-shapeshift-heavy-stun-intimidate-model-read"),
    ("Enemies your Undead Minions Critically Hit have 75% reduced Life Regeneration Rate for 4 seconds",
     "tree10-d-undead-minion-crit-regen-no-effect"),
])
def test_closed_without_a_line(line, entry):
    found = translate(line, tree=True)
    assert found is not None and found[0].id == entry and found[1] == []
