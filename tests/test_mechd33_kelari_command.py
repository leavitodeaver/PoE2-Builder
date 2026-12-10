"""(MECHD33; AUDIT72 A67-92) Kelari's Malediction's Corpse Beetle Command: pressed one a corpse consumed (the beetle
model's own "Command the beetles as they come"), its Mana (78 at level 20) charged through Assumptions.press_mana."""
import pytest

from builder.search import models


def test_the_beetle_command_costs_its_game_data_mana():
    assert models.command_mana(models.KELARI, 20) == 78 and models.command_mana(models.KELARI, 1) == 7
    assert models.command_kind(f"Command: {models.KELARI}") == models.KELARI


def test_one_press_a_corpse_consumed(monkeypatch):
    skill = models.Skill(models.KELARI, group=2)
    monkeypatch.setattr(models, "kelari_beetle_explosions", lambda s, st: (1.6, "x"))
    presses, play = models.kelari_command_presses(skill, {})
    assert presses == pytest.approx(1.6 / models.KELARI_PER_CORPSE) and "as they come" in play
    monkeypatch.setattr(models, "kelari_beetle_explosions", lambda s, st: (0.0, "no corpse source"))
    assert models.kelari_command_presses(skill, {})[0] == 0.0


def test_press_mana_charges_the_beetle_command():
    from builder.search.assumptions import Assumptions

    class _Build:
        item_presses = {f"Command: {models.KELARI}": (0.5, "x")}

    a = Assumptions.__new__(Assumptions)
    a.build = _Build()
    spend, how = a.press_mana(models.Skill("Spark", group=1), [models.Skill(models.KELARI, group=2, level=20)])
    assert spend == pytest.approx(78 * 0.5) and models.KELARI in how


def test_a_command_row_in_a_side_group_is_not_charged_twice():
    """(POE2T18620: PoB lists a "Command" row in Kelari's Malediction's group) its Mana is item_presses', once."""
    from builder.search.assumptions import side_mana_spend

    class _Build:
        def main_group(self):
            return {"index": 1}

        def groups(self):
            return [{"index": 1, "gems": [{"name": "Spark"}]}, {"index": 4, "gems": [{"name": models.KELARI}]}]

        def call(self, what, **kw):
            return {"rates": [{"index": 4, "name": "Command", "manaCost": 78.0,
                               "skillId": "CommandCorpseBeetleExplodePlayer"}]}

    granted = {models.press_uses_key(4, "Command"): 0.5}
    assert side_mana_spend(_Build(), {}, granted=granted)[0] == pytest.approx(39.0)
    assert side_mana_spend(_Build(), {}, granted=granted, skip_ids=models.ITEM_CHARGED_COMMAND_IDS)[0] == 0.0
