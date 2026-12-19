"""MECHB89: MECH124's side minion rows count only the Reviving minions alive (models.minion_alive_model's share,
Build.minion_alive; MECHB87's (5)(e)). Pure."""
import pytest

from builder.search import conditions, models

WARRIOR_MINION = {"HitChance": 90.0, "Speed": 1.5}


def _skill(name, group, **summon):
    return models.Skill(name, group, summon={"persistent": True, "limit": 3, "duration": 0, **summon})


def test_a_persistent_side_minion_row_takes_its_alive_share():
    rates = [{"index": 2, "active": 1, "name": "Skeletal Warrior", "minion": WARRIOR_MINION}]
    skills = {(2, 1): _skill("Skeletal Warrior", 2)}
    full = conditions.side_minion_rows(rates, skills, main_index=1)[0][(2, "minions")]["speed"]
    rows, _, how = conditions.side_minion_rows(rates, skills, main_index=1, alive={"Skeletal Warrior": 0.4})
    assert rows[(2, "minions")]["speed"] == pytest.approx(full * 0.4) and "40% alive" in how
    # (no share read, or another skill's: all alive, as before)
    assert conditions.side_minion_rows(rates, skills, main_index=1, alive={"Other": 0.1})[0][(2, "minions")][
        "speed"] == pytest.approx(full)
    # (Temporary minions keep their own uptime count, untouched)
    temp = {(2, 1): models.Skill("Skeletal Warrior", 2, summon={"persistent": False, "limit": 3, "duration": 8})}
    rates_t = [{"index": 2, "active": 1, "name": "Skeletal Warrior", "minion": WARRIOR_MINION, "triggered": True,
                "speed": 0.5}]
    a = conditions.side_minion_rows(rates_t, temp, main_index=1)[0]
    b = conditions.side_minion_rows(rates_t, temp, main_index=1, alive={"Skeletal Warrior": 0.4})[0]
    assert a == b


def test_the_alive_share_by_skill_comes_from_the_alive_models_lines():
    skeletons = models.Skill("Summon Skeletal Warriors", group=3, summon={"limit": 6, "persistent": True})
    main = models.Skill("Spark", group=1, spell=True)
    stats = {models.MINION_BOSS_KILLS_STAT: {skeletons.name: (0.05, "x", {})}}
    mods, _ = models.minion_alive_model([skeletons, main], main, stats)
    alive = {m.get("skill"): models.minion_alive_share(m) for m in mods  # (MECHR45: either form)
             if models.minion_alive_share(m) is not None and m.get("skill")}
    assert 0 < alive[skeletons.name] < 1

