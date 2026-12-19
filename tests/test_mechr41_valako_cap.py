"""MECHR41 (ROLES7's find, an UNDERCOUNT): beside the main skill, PoB's speed for Valako's Charge is the trigger rate
this model handed it the round before, so capping by it ratcheted the rate down every round (1 per 6,115 s in
POE2T33382). The cap is its own Cooldown (1 s at every level, the 1.0 overlay); as the main skill the rate may now
exceed PoB's. Pure tests (models.valako_rate / valako_model)."""
from builder.search import bosses, models

STATS = {"_boss": "Zarokh, the Temporal", "enemySkillTime": bosses.defence_hit_every("Zarokh, the Temporal"),
         "EvadeChance": 0, "EffectiveBlockChance": 0, "PhysicalEnemyDamage": 1000, "PhysicalTakenDamage": 600,
         "LightningEnemyDamage": 1000, "LightningTakenDamage": 1400, "LightningTakenHit": 700}


def test_a_small_pob_speed_no_longer_caps_the_rate():
    free, _ = models.valako_rate(STATS, 628, 1.0, 1.0)
    low, _ = models.valako_rate(STATS, 628, 1 / 6115, 1.0)  # (last round's tiny trigger rate as PoB's speed)
    assert free > 1 / 6115 and low == free


def test_capped_by_its_own_cooldown():
    fast = {**STATS, "_boss": "Arbiter of Divinity", "enemySkillTime": 0.05, "PhysicalTakenDamage": 1000,
            "LightningTakenDamage": 1000, "LightningTakenHit": 50000}
    rate, _ = models.valako_rate(fast, 628, 50.0, 1.0)
    assert 0 < rate <= 1.0


def test_main_skill_raised_above_pobs_rate():
    skill = models.Skill("Valako's Charge", 3)
    rate, _ = models.valako_rate(STATS, 628, 1 / 6115, 1.0)
    mods, (note,), used = models.valako_model(skill, True, STATS, 628, 1 / 6115, 1.0)
    assert used == rate and mods[0]["value"] > 0 and "UNDERCOUNT" in note["basis"]
