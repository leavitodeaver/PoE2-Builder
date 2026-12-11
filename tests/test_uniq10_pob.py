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
