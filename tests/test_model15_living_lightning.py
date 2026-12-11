"""MODEL15 (GAP3, the manager 11 Dec 14:04): Living Lightning reworked in 1.0. No minion: each Living Lightning fires 3
Living Bolts, the Matching one (KeywordPopups Matching), scored as the player's own hit (models.LL_BOLT_*_1_0, game
27312575)."""
from __future__ import annotations

import pytest

from builder.search import models


def test_bolt_tables_are_the_1_0_game_rows():
    # GrantedEffectStatSetsPerLevel 27312575: LivingLightningZapAttack BaseMultiplier -9000 (1) / -7400 (20) / -4900 (40);
    # LivingLightningZapSpell BaseResolvedValues [1, 2] / [3, 58] / [32, 612]
    assert models.LL_BOLT_ATTACK_DAMAGE_1_0[0] == pytest.approx(0.10)
    assert models.LL_BOLT_ATTACK_DAMAGE_1_0[19] == pytest.approx(0.26)
    assert models.LL_BOLT_ATTACK_DAMAGE_1_0[39] == pytest.approx(0.51)
    assert models.LL_BOLT_SPELL_DAMAGE_1_0[0] == (1, 2) and models.LL_BOLT_SPELL_DAMAGE_1_0[19] == (3, 58)
    assert models.LL_BOLT_SPELL_DAMAGE_1_0[39] == (32, 612)
    assert models.living_bolt_level(0) == 1 and models.living_bolt_level(45) == 40


def test_matching_bolt_follows_the_supported_skill_then_the_weapon():
    assert models.living_bolt_kind(True, False, "Wand")[0] == "attack"
    assert models.living_bolt_kind(False, True, "Bow")[0] == "spell"
    assert models.living_bolt_kind(False, False, "Talisman")[0] == "attack"  # (a Martial Weapon)
    assert models.living_bolt_kind(False, False, "Sceptre")[0] == "spell"
    assert models.living_bolt_kind(False, False, None)[0] == "spell"


def test_1_0_living_lightning_counts_three_bolts_and_no_minions():
    part = {"source": "Spark", "hits": 10.0, "uses": 2.0, "lightning": True, "cooldown": 0.0, "level": {},
            "zap": 100.0, "pob": 50.0, "bolt": ("spell", "the supported skill is a Spell"), "bolt_level": 20}
    total, notes = models.living_lightning_model([part], ten=True)
    # min(10 hits/s, 1 / 0.2 s cooldown, 5 / (3 x 0.25 s)) = 5 Living Lightnings/s x 3 Bolts = 15 Bolts/s, 4 shared
    assert total == pytest.approx(400.0)  # (the shared Bolt cooldown, the headline: 4 Bolts/s x 100)
    note = notes[0]
    assert note["label"].startswith("Living Lightning (1.0)") and note["minions_per_second"] == 0.0
    assert note["full_dps"] == {models.LIVING_LIGHTNING: 0.0}
    assert "Spell Bolt" in note["basis"] and "per Living Lightning 1,500.0 DPS (a row)" in note["basis"]
    # one per use: min(2 uses, 5, 6.67) x 3 = 6 Bolts/s, 4 shared: x 100 = 400
    assert "one per use instead: 400.0 DPS" in note["basis"]
    # a skill with no Lightning hit makes none
    total, _ = models.living_lightning_model([dict(part, lightning=False)], ten=True)
    assert total == 0.0


def test_0_5_living_lightning_unchanged():
    part = {"source": "Lightning Arrow", "hits": 2.0, "lightning": True, "cooldown": 0.2, "level": {}, "zap": 40.0}
    total, notes = models.living_lightning_model([part])
    assert total == pytest.approx(2.0 * 3 * 40.0) and notes[0]["label"].startswith("Living Lightning: 3 Zaps")
