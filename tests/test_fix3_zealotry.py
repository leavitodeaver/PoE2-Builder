"""U506: "When you use a damaging Skill, Ruzhan emerges to Strike" (27643583, djinn_fire_slice; a 4 s cooldown): a strike
each cooldown at most, and none without a damaging Skill of yours (pure: no PoB engine)."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models, persist_press

ZEAL = next(c for c in models.DJINN_COMMANDS if c.skill == models.ZEALOTRY)
HITS = {1: {"AverageDamage": 400.0, "Cooldown": 4.0}}


def test_he_strikes_as_often_as_you_use_damaging_skills_up_to_his_cooldown():
    assert models.zealotry_plan(2.0, 4.0, "Punch", True)[:2] == (0.25, 0.0)
    assert models.zealotry_plan(0.1, 4.0, "Punch", True)[:2] == (0.1, 0.0)


def test_with_no_damaging_skill_the_weapons_own_attack_is_pressed_for_him():
    strikes, presses, how = models.zealotry_plan(0.0, 4.0, "Bow Shot", True, 0.0, 400.0)
    assert strikes == presses == 0.25 and "Bow Shot" in how and "without it: 0" in how
    assert models.zealotry_plan(0.0, 4.0, "Bow Shot", False, 0.0, 400.0)[:2] == (0.0, 0.0)  # (every button taken)
    off = models.zealotry_plan(0.0, 4.0, "Bow Shot", True, 500.0, 400.0)  # (its time costs a player main more)
    assert off[:2] == (0.0, 0.0) and "100.0 DPS" in off[2]


def test_the_model_takes_the_plan():
    rows = [(ZEAL, HITS)]
    assert models.djinn_commands_model(rows, 0.0)[0] == pytest.approx(100.0)  # (no plan: a strike every cooldown)
    assert models.djinn_commands_model(rows, 0.0, zeal=(0.1, 0.0, "x"))[0] == pytest.approx(40.0)
    none = models.djinn_commands_model(rows, 0.0, zeal=(0.0, 0.0, "every button is taken"))
    assert none[0] == 0.0 and none[1] == [] and "every button is taken" in none[2][0]["basis"]
    pressed = models.djinn_commands_model(rows, 100.0, zeal=(0.25, 0.25, "Punch is pressed"))
    assert pressed[0] == pytest.approx(100.0 - 100.0 * models.BASIC_ATTACK_SECONDS / 4)
    assert "weapon's own attack" in pressed[2][0]["play"] and pressed[3] == {}


def _build(cap=None, buttons=(), groups=()):
    return SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=cap), any_gems={}), groups=lambda: list(groups),
                           names=list(buttons))


@pytest.fixture
def counted(monkeypatch):
    from builder.search import gems
    monkeypatch.setattr(gems.Gems, "buttons", lambda self: list(self.build.names))


def test_a_button_must_be_free_for_it(counted):
    hits, name = HITS, "Bow Shot (sets off Ruzhan's Zealotry)"
    bow = {"source": "Default Attack", "skills": [{"name": "Bow Shot"}]}
    free, pressed = assumptions.zealotry_uses(_build(3, ["Soul Offering"], [bow]), None, 0.0, {}, hits, 0.0)
    assert free[0] == 0.25 and pressed == name
    full = assumptions.zealotry_uses(_build(1, ["Soul Offering"], [bow]), None, 0.0, {}, hits, 0.0)[0]
    assert full[0] == 0.0 and "max_buttons" in full[2]
    own = _build(2, ["Soul Offering"], [bow])  # (its own press of the pass before doesn't take its place)
    setattr(own, persist_press.PRESSES_LAST, {name: (0.25, "")})
    assert assumptions.zealotry_uses(own, None, 0.0, {}, hits, 0.0)[0][0] == 0.25
    own.djinn_presses_last = ("Ruzhan's Brand",)  # (a Command pressed beside it takes the last one)
    assert assumptions.zealotry_uses(own, None, 0.0, {}, hits, 0.0)[0][0] == 0.0


def test_side_skills_feed_him_without_the_attack(counted):
    plan, _ = assumptions.zealotry_uses(_build(1, ["Comet"]), None, 0.0, {"Comet": 0.2}, HITS, 0.0)
    assert plan[:2] == (0.2, 0.0) and "Comet 0.2" in plan[2]


@pytest.mark.parametrize("types, more, used", [({"Spell", "Hit"}, {}, True), ({"Mark", "Duration"}, {}, False),
                                               ({"Attack", "Minion"}, {}, False), ({"Attack"}, {"triggered": True}, False),
                                               ({"Attack"}, {"by_totem": True}, False)])
def test_whether_the_main_skill_is_a_damaging_skill_of_yours(monkeypatch, types, more, used):
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: types)
    assert assumptions.used_by_you(_build(), models.Skill("X", 1, **more)) is used
