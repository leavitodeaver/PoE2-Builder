"""MECHR53 row 1 (AUDIT106 A67-508): Forge Hammer's lodged time ends by its own rule (a recall or a Warcry), not by its
duration, so its use cycle carries no buff wait (models.FORGE_OWN_RULE). Pure: no PoB."""
from builder.search import conditions, models


def _hammer(**kw):
    row = {"index": 4, "name": "Forge Hammer", "skillId": "ForgeHammerPlayer", "speed": 0.12, "cooldown": 8.6,
           "duration": 10.0, "repeats": 1, "castRate": 1.6, "cooldownWaitsBuff": True}
    row.update(kw)
    return row


def test_a_side_forge_hammer_is_pressed_each_cooldown_not_cooldown_plus_lodged_duration():
    assert models.buff_wait(_hammer()) == 0.0
    assert abs(models.press_use_rate(_hammer())[0] - 1 / 8.6) < 1e-12
    assert abs(conditions.skill_use_rate(_hammer())[0] - 1 / 8.6) < 1e-12


def test_matched_by_its_granted_effect_id_too():
    assert models.buff_wait(_hammer(name="Forge Hammer (Impact)")) == 0.0
    assert models.own_wait_rule(None, "ForgeHammerPlayer")


def test_other_waiting_buffs_still_wait():
    row = _hammer(name="Refutation", skillId="RefutationPlayer", duration=4.0)
    assert models.buff_wait(row) == 4.0


def test_use_every_reads_the_same_rule():
    s = models.Skill("Forge Hammer", 1, False, True, True, False, False, 0.6, 8.6, 1.0,
                     cooldown_waits_buff=True, buff_wait=10.0)
    assert abs(models.use_every(s) - 8.6) < 1e-12


def test_the_switch_puts_mechr52s_reading_back(monkeypatch):
    monkeypatch.setattr(models, "FORGE_OWN_RULE", False)
    assert models.buff_wait(_hammer()) == 10.0
    assert abs(models.press_use_rate(_hammer())[0] - 1 / 18.6) < 1e-12


def test_a_waiting_buff_kept_up_isnt_cut_by_its_duration_again():
    """(MECHR53 row 6, inner.upkeep_use) a cooldown that waits for its buff is used once per C + D already."""
    from builder.search import inner
    row = {"name": "Contingency Plan", "speed": 1.0, "cooldown": 2.0, "duration": 6.0, "repeats": 1, "castRate": 1.0,
           "cooldownWaitsBuff": True}
    uses, _, _ = inner.upkeep_use(row)
    assert abs(uses - 1 / 8.0) < 1e-12
    plain = inner.upkeep_use({**row, "cooldownWaitsBuff": None})[0]
    assert abs(plain - 1 / 6.0) < 1e-12  # (SEARCH44's cut: once per its duration)
