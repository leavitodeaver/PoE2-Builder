"""FIX2, U357: a main skill that something else sets off fires as often as the build sets it off: a rule's own rate stands, 0 included,
and where no rule rates it, the build's other skills, kills, flasks or the boss's hits do. Never its Cooldown alone."""
from types import SimpleNamespace

import pytest

from builder.data import skill_parts
from builder.search import models, r10_gemr1
from builder.search.assumptions import Assumptions
from builder.search.models import Skill


def rate(mods):
    return next(m["value"] for m in mods if m.get("key") == "triggerRate")


def main_skill(name="Some Burst", skill_id="SomeBurstPlayer", group=1):
    return Skill(name, group, attack=True, triggered=True, skill_id=skill_id)


def test_a_rule_that_says_none_falls_stands():
    blades = models.falling_blade_model([(3, 0.5, "its buff", 0.0, "no Projectile Attack of the build hits the boss", 0.3)])[0]
    assert rate(blades) == 0
    assert models.rated_main(blades, "Falling Blade", 3)  # (before: a rate of 0 looked like no rule, and it got 4 a second)
    assert not models.rated_main(blades, "Falling Blade", 4) and not models.rated_main(blades, "Doom Blast", 3)
    assert models.rated_main(models.trigger_rate("Doom Blast", 0.0), "Doom Blast", 7)  # (a line by name reaches every copy)


FEEDERS = [
    {"name": "Boneshatter", "uses": 1.5, "crit": 20.0, "how": "pressed", "types": {"Attack", "Melee", "Slam"}, "hit": 0.9, "poison": 0.0},
    {"name": "Viper Strike", "uses": 2.0, "crit": 10.0, "how": "free", "types": {"Attack", "Melee"}, "hit": 1.0, "poison": 60.0},
    {"name": "Spark", "uses": 4.0, "crit": 30.0, "how": "triggered", "types": {"Spell"}, "hit": 1.0, "poison": 0.0},
]


@pytest.mark.parametrize("kind, events", [("hit", [1.35, 2.0, 4.0]), ("poison", [0.0, 1.2, 0.0]), ("slam", [1.5, 0.0, 0.0]),
                                          ("melee crit", [0.27, 0.2, 0.0])])
def test_each_other_skill_feeds_what_it_makes(kind, events):
    assert [f["events"] for f in models.set_off_feed(kind, FEEDERS)] == pytest.approx(events)


def test_the_build_decides_the_rate_and_the_cooldown_only_caps_it():
    slams = models.set_off_main_model(main_skill(), "slam", FEEDERS, 0.4, 0.4)[0]
    assert rate(slams) == pytest.approx(models.cooldown_trigger_rate(1.5, 1.0, 0.4), abs=1e-4)
    poison, notes = models.set_off_main_model(main_skill(), "poison", FEEDERS, 0.4, 0.5)
    assert rate(poison) == pytest.approx(models.cooldown_trigger_rate(0.8, 0.6, 0.5), abs=1e-4)  # (pressed in the 40 % left)
    assert "Press Viper Strike" in notes[0]["play"] and all(m["group"] == 1 for m in poison)
    fast = models.set_off_main_model(main_skill(), "hit", FEEDERS, 1.0, 4.0)[0]
    assert 0 < rate(fast) <= 0.25


def test_nothing_that_sets_it_off_is_none():
    mods, notes = models.set_off_main_model(main_skill(), "hit", [], 1.0, 0.1)
    assert rate(mods) == 0 and "Nothing in the build sets it off" in notes[0]["basis"]
    mods, _ = models.set_off_main_model(main_skill(), "kill", [], 0.0, 0.1, (0.0, "no adds"))
    assert rate(mods) == 0
    mods, _ = models.set_off_main_model(main_skill(), "Life Flask", [], 0.0, 4.0, (0.05, "a Life Flask"))
    assert rate(mods) == pytest.approx(0.05)


def test_the_list_names_skills_of_the_game():
    heads = set()
    for path in skill_parts._skills_files():
        heads |= {m.group(0).split('"')[1] for m in skill_parts.SKILL_HEAD.finditer(path.read_text(encoding="utf-8"))}
    assert set(models.SET_OFF_BY) <= heads
    assert set(models.SET_OFF_BY.values()) <= set(models.SET_OFF_WHAT) and set(models.SET_OFF_EACH) <= set(models.SET_OFF_WHAT)


class Pob(SimpleNamespace):
    def call(self, method, **kw):
        if method == "useRates":
            return {"rates": [self.rows[(kw["indices"][0], kw["actives"][0])]]}
        return {"sets": [{"Speed": 1.0, "CritChance": 0.0}]} if method == "setRates" else {}

    def groups(self):
        return self.sockets


def test_its_neighbours_feed_an_unlisted_one_and_a_kill_feeds_doom_blast():
    sockets = [{"index": 1, "enabled": True, "gems": [],
                "skills": [{"id": "SomeBurstPlayer", "name": "Some Burst"}, {"id": "SlashPlayer", "name": "Slash"}]}]
    ctx = SimpleNamespace(gems={}, any_gems={}, all_gems={}, request=SimpleNamespace(boss=None))
    build = Pob(sockets=sockets, ctx=ctx, rows={(1, 2): {"name": "Slash", "speed": 2.0, "HitChance": 100.0}},
                objective=SimpleNamespace(press_scales={}, busy=lambda: 0.0))
    owner = SimpleNamespace(build=build, escape_misses=lambda: set())
    owner.main_feeders = lambda *a, **k: Assumptions.main_feeders(owner, *a, **k)
    info = {"name": "Some Burst", "group": 1, "skillId": "SomeBurstPlayer", "cooldown": 0.25, "cooldownRecovery": 1.0, "triggered": True}
    mods, notes = Assumptions.set_off_main(owner, info)
    assert rate(mods) == pytest.approx(models.cooldown_trigger_rate(2.0, 1.0, 0.25), abs=1e-4) and notes[0]["confidence"] == "LOW"
    sockets[0]["skills"].pop()
    assert rate(Assumptions.set_off_main(owner, info)[0]) == 0
    doom, notes = Assumptions.set_off_main(owner, {**info, "name": "Doom Blast", "skillId": "DoomBlastPlayer", "cooldown": 0.15})
    assert rate(doom) < 0.5 and "kills" in notes[0]["basis"]  # (the boss preset's adds a second; before: 6.67)


def test_blood_nova_as_the_main_skill_is_not_added_a_second_time():
    group = {"index": 2, "enabled": True, "mainActiveSkill": 1, "skills": [{"id": r10_gemr1.BLOOD_NOVA_FLASK_ID, "name": "Blood Nova"}]}
    build = SimpleNamespace(groups=lambda: [group], main_group=lambda: group, sacrifice_life=None, call=lambda method, **kw: (
        {"rates": [{"AverageHit": 1000.0, "HitChance": 100.0, "cooldown": 4.0}]} if method == "useRates" else {"Life": 2000.0}))
    uses = lambda _: {"Life": (0.1, "a Life Flask")}
    dps, notes = r10_gemr1.blood_nova_flask(build, uses)
    assert dps == 0 and "main skill" in notes[0]["basis"] and build.sacrifice_life[0] == pytest.approx(0.1 * 0.25 * 2000)
    build.main_group, build.sacrifice_life = (lambda: {"index": 1}), None
    assert r10_gemr1.blood_nova_flask(build, uses)[0] == pytest.approx(100.0)
