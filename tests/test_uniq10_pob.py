"""R10 UNIQ10, on real PoB: Chaos Incarnate's, Benevolence's Ignite magnitude and Rally's ledger stand-ins move what they
should and nothing else (probes POE2T21150 / 21151, scratch/uniq10/probe1.py / probe2.py)."""

from __future__ import annotations

import faulthandler

import pytest

from builder.ledger import item_lines, translate

FIELDS = ["TotalDPS", "IgniteDPS", "IgniteEffMult", "FireHitAverage", "ChaosHitAverage"]


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _stand_ins(line: str) -> list[str]:
    return item_lines(translate(line)[1])


def _score(engine, skill: str, raws: list[str], fields: list[str]) -> dict:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    for raw in raws:
        engine.call("addItem", raw=raw)
    engine.call("addSkillGroup", text=skill, main=True)
    return engine.call("stats", fields=fields)


def _mace(*extra: str) -> str:
    return "\n".join(["Rarity: Rare", "Probe", "Flanged Mace", "Implicits: 0", "Adds 40 to 80 Fire Damage",
                      "Adds 10 to 30 Lightning Damage", *extra]) + "\n"


def test_chaos_incarnate_turns_an_attack_and_its_ignite_chaos_and_leaves_spells_alone(engine):
    keystone = _stand_ins("Chaos Incarnate")
    plain = _score(engine, "Boneshatter 20/0 1", [_mace()], FIELDS)
    chaos = _score(engine, "Boneshatter 20/0 1", [_mace(*keystone)], FIELDS)
    # PoB's default enemy: 50% Fire / Lightning resistance, 0% Chaos (POE2T21150: 122.6 -> 306.9)
    assert chaos["TotalDPS"] > 2 * plain["TotalDPS"]
    assert chaos["IgniteDPS"] > plain["IgniteDPS"] > 0  # (Chaos now feeds the Ignite)
    assert plain["IgniteEffMult"] == pytest.approx(0.5) and chaos["IgniteEffMult"] == pytest.approx(1.0)  # (Chaos res)
    spell_plain = _score(engine, "Fireball 20/0 1", [_mace()], FIELDS)
    spell_chaos = _score(engine, "Fireball 20/0 1", [_mace(*keystone)], FIELDS)
    assert spell_chaos == spell_plain and spell_plain["FireHitAverage"] > 0 and not spell_plain.get("ChaosHitAverage")


def test_the_weapon_ignite_magnitude_line_needs_its_stand_in(engine):
    """PoB parses "N% increased Magnitude of Ignite inflicted with this weapon" but no Ignite reads it (POE2T21151)."""
    keystone = _stand_ins("Chaos Incarnate")
    line = "250% increased Magnitude of Ignite inflicted with this weapon"
    without = _score(engine, "Boneshatter 20/0 1", [_mace(*keystone)], FIELDS)
    raw_line = _score(engine, "Boneshatter 20/0 1", [_mace(*keystone, line)], FIELDS)
    stood_in = _score(engine, "Boneshatter 20/0 1", [_mace(*keystone, line, *_stand_ins(line))], FIELDS)
    assert raw_line["IgniteDPS"] == pytest.approx(without["IgniteDPS"])
    assert stood_in["IgniteDPS"] == pytest.approx(3.5 * without["IgniteDPS"], rel=0.02)
    assert stood_in["TotalDPS"] == pytest.approx(without["TotalDPS"])  # (the hit is unchanged)


def test_the_weapon_ignite_stand_in_reaches_only_its_own_hand(engine):
    """(AUDIT82 A67-160; probe POE2T21162) Dual wielding, the line on the off-hand weapon: the off hand's Ignite x3.5,
    the main hand's unchanged (the former "LedgerSkillType:Attack" stand-in raised both)."""
    line = "250% increased Magnitude of Ignite inflicted with this weapon"
    fields = ["MainHand.IgniteDPS", "OffHand.IgniteDPS"]

    def dual(off_extra: list[str]) -> dict:
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("addSkillGroup", text="Boneshatter 20/0 1", main=True)
        engine.call("equip", slot="Weapon 1", raw=_mace())
        return engine.call("equip", slot="Weapon 2", raw=_mace(*off_extra), fields=fields)["stats"]

    plain = dual([])
    stood_in = dual([line, *_stand_ins(line)])
    assert plain["OffHand.IgniteDPS"] > 0
    assert stood_in["MainHand.IgniteDPS"] == pytest.approx(plain["MainHand.IgniteDPS"])
    assert stood_in["OffHand.IgniteDPS"] == pytest.approx(3.5 * plain["OffHand.IgniteDPS"], rel=0.02)


def test_rally_raises_the_minions_attacks_only(engine):
    sword = "Rarity: Rare\nProbe\nCommander Sword\nImplicits: 0\nAdds 100 to 200 Physical Damage\n"
    rally = "\n".join(_stand_ins("Rallies for 12% of Weapon Damage")) + "\n"
    fields = ["Minion.TotalDPS", "TotalDPS"]
    plain = _score(engine, "Raise Zombie 20/0 1", [sword], fields)
    rallied = _score(engine, "Raise Zombie 20/0 1", [sword + rally], fields)
    assert rallied["Minion.TotalDPS"] > 1.05 * plain["Minion.TotalDPS"] > 0  # (POE2T21150: 32.3 -> 36.6)
    mine = _score(engine, "Boneshatter 20/0 1", [_mace()], ["TotalDPS"])
    mine_rallied = _score(engine, "Boneshatter 20/0 1", [_mace(*_stand_ins("Rallies for 12% of Weapon Damage"))],
                          ["TotalDPS"])
    assert mine_rallied == mine  # (you are not your own Ally)


# ---- Wildwood Empowerment (Pragmatism, 1.0): probe POE2T21153, scratch/uniq10/probe3.py -----------------------------

_BELT = "Rarity: Rare\nProbe Belt\nRawhide Belt\nImplicits: 1\nHas 1 Charm Slot\n"
_PRAG = ("Rarity: Unique\nPragmatism\nExplorer Armour\nImplicits: 0\n(200-260)% increased Armour and Evasion\n"
         "+15% to all Elemental Resistances\n+17% to Chaos Resistance\nCannot use Charms\n+2 Charm Slots\n")
_WW = "Grants Wildwood Empowerment Bonuses based on your Charms\n"
_RUBY = "Rarity: Normal\nRuby Charm\n"
_BREATH = ("Rarity: Unique\nBreath of the Mountains\nSapphire Charm\nImplicits: 1\n"
           "Used when you take Cold damage from a Hit\n12% reduced Charges per use\nGrants a Power Charge on use\n")


def _wildwood(engine, body: str) -> tuple[dict, dict, list]:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Boneshatter 20/0 1", main=True)
    engine.call("equip", slot="Belt", raw=_BELT)
    engine.call("equip", slot="Body Armour", raw=body)
    engine.call("equip", slot="Charm 1", raw=_RUBY, active=True)
    engine.call("equip", slot="Charm 2", raw=_RUBY, active=True)
    stats = engine.call("equip", slot="Charm 3", raw=_BREATH, active=True,
                        fields=["FireResistTotal", "FireTakenHitMult", "CharmLimit"])["stats"]
    lines = [r for r in engine.call("sourceLines")["lines"] if str(r.get("source", "")).startswith("wildwood:")]
    return stats, engine.call("wildwoodSlots"), lines


def test_wildwood_gives_each_charms_bonus_once_and_lists_the_text_ones(engine, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    without, off, none = _wildwood(engine, _PRAG)
    with_, ww, lines = _wildwood(engine, _PRAG + _WW)
    assert not off["active"] and none == [] and without["CharmLimit"] == 0
    assert with_["FireResistTotal"] - without["FireResistTotal"] == 20  # two Ruby Charms: once
    assert with_["FireTakenHitMult"] < without["FireTakenHitMult"]
    assert ww["slots"] == 3 and [b["key"] for b in ww["bonuses"]] == ["Ruby Charm", "Breath of the Mountains"]
    assert {"source": "wildwood:Breath of the Mountains", "text": "Gain a Power Charge every 10 seconds"} in lines
    # (A67-158) Pragmatism's "Cannot use Charms" reaches the build's lines, which Charges.of reads for charms_unusable
    from builder.search import flasks

    texts = [r["text"] for r in engine.call("sourceLines")["lines"]]
    assert any(flasks.CHARMS_UNUSABLE.match(t.strip()) for t in texts)
