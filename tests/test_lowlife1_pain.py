"""LOWLIFE1: Pain Attunement (1.0) reads the one Low Life state (lowlife.all_fight), pure (no PoB)."""

import pytest

from builder.search import recovery

COWARD_05 = "You are considered on Low Life while at 75% of maximum Life or below instead"
IDLE_HANDS = "You are considered on Low Mana while at 50% of maximum Mana or below instead"
SERPENT_LIFE = "You count as on Low Life while at 35% of maximum Mana or below"
SERPENT_MANA = "You count as on Low Mana while at 35% of maximum Life or below"
COWARD_10 = "You count as on Low Life"
PAYOFF = "20% increased Cast Speed when on Low Life"
MANA_PAYOFF = "25% more Attack damage while on Low Mana"


def entries(*texts, source="item:Belt"):
    return [{"source": source, "text": t} for t in texts]


def stats(life=1000, free_life=1000, mana=500, free_mana=500):
    return {"Life": life, "LifeUnreserved": free_life, "Mana": mana, "ManaUnreserved": free_mana}


def test_pain_reads_the_one_state(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    pain = "Deal 20% more Damage for 8 seconds when you are Hit by an Enemy when on Low Life"
    base = {**stats(), "EvadeChance": 0, "EffectiveBlockChance": 0, "enemySkillTime": 1.0}
    # Mana-conditional count-as line with full Mana: not on Low Life (was counted all fight)
    mods, rows = recovery.pain_attunement_10([pain, SERPENT_LIFE], base)
    assert not any(m["name"] == "Damage" for m in mods), rows
    # raised threshold: 50% unreserved under a 75% line is Low Life (was missed at a fixed 35%)
    mods, _ = recovery.pain_attunement_10([pain, COWARD_05], {**base, "LifeUnreserved": 500})
    assert any(m["name"] == "Damage" for m in mods)


