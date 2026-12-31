"""U305: a skill your own strike sets off needs the strike. A finished Shattering Palm build was scored as its Freezing Explosion: no
Mana, none of your time, every strike's damage and explosions beside another attack pressed 1.68 times a second."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions, follow_ups, gems, models

PALM, BLAST = models.SHATTERING_PALM, models.SHATTERING_PALM_EXPLOSION
TYPES = {PALM: ["Attack", "Melee"], "Escape Shot": ["Attack"], "Repulsion": ["Spell"], "Comet": ["Spell", "Damage"],
         "Explosive Transmutation": ["Buff", "Persistent", "HasReservation", "Spell"], "Furious Slam": ["Attack"],
         "Dominate": ["Spell", "Minion"], BLAST: ["Attack", "Triggered", "InbuiltTrigger"]}


class Build:
    """A stand-in bridge: `groups`, the activeSkills rows' facts by name, and the useRates rows {(group, place): row}."""

    def __init__(self, groups, facts=None, rates=None, press=None):
        self._groups, self.facts, self.rates = groups, facts or {}, rates or {}
        self.objective = SimpleNamespace(press_scales=press or {}, entry_scales={}, full=True)
        self.ward_sustain = {}
        self.ctx = SimpleNamespace(gems={n: {"skillTypes": t} for n, t in TYPES.items()}, request=None)

    def groups(self):
        return self._groups

    def call(self, what, **kw):
        if what == "useRates":
            return {"rates": [dict(self.rates[(i, a)], index=i) for i, a in zip(kw["indices"], kw.get("actives") or [1] * len(kw["indices"]))]}
        if what == "activeSkills":
            return {"skills": [{"name": s["name"], "group": g["index"], **self.facts.get(s["name"], {})}
                               for g in self._groups for s in g["skills"]]}
        if what == "groups":
            return {"mainSocketGroup": 1, "groups": self._groups}
        if what == "stats":
            return {"SkillDPS": []}
        raise KeyError(what)


SET_OFF = {"triggered": True, "inbuiltTrigger": True}
FACTS = {PALM: {"levelStats": {models.SHATTERING_PALM_THRESHOLD: 12000.0}}, BLAST: SET_OFF}


def _palm(index, main):
    return {"index": index, "main": main, "fullDPS": True, "mainActiveSkill": 1,
            "skills": [{"name": PALM, "statSets": ["Melee"]}, {"name": BLAST, "statSets": ["Explosion"]}]}


OTHER = {"index": 1, "main": True, "fullDPS": True, "skills": [{"name": "Boneshatter"}]}


def _cut(build, **own):
    got = {}
    me = SimpleNamespace(build=build, cut_entries=lambda c, side=False: got.update(c), **own)
    return got, assumptions.Assumptions.child_entry_cuts(me, None)


def test_the_explosion_is_never_the_calculated_skill():
    me = SimpleNamespace(assumptions=SimpleNamespace(active=[]))
    for calculated in (1, 2):
        assert gems.Gems.never_sets(me, {**_palm(1, True), "mainActiveSkill": calculated}) == {(2, "Explosion")}


def test_the_main_strikes_number_holds_its_explosions_once():
    rates = {(1, 1): {"name": PALM, "speed": 1.25, "TotalDPS": 1250.0}, (1, 2): {"name": BLAST, "speed": 2.0, "TotalDPS": 800.0}}
    got, notes = _cut(Build([_palm(1, True)], FACTS, rates), palm_counted=True)
    assert got[BLAST] == pytest.approx(800.0) and "own number" in notes[0]["value"]
    # (GEM49's note ruled out: nothing holds them, so they come at the strikes made: 1,000 a hit against 12,000 = 1 in 13)
    got, _ = _cut(Build([_palm(1, True)], FACTS, rates), palm_counted=False)
    assert 800.0 - got[BLAST] == pytest.approx(800.0 * 1.25 / 13 / 2.0)


@pytest.mark.parametrize("press", [1.0, 0.4])
def test_a_side_strikes_explosions_come_with_its_strikes(press):
    """An OVERCOUNT before: PoB explodes nonstop."""
    rates = {(1, 1): {"name": "Boneshatter", "speed": 1.0, "TotalDPS": 50.0},
             (2, 1): {"name": PALM, "speed": 1.25, "TotalDPS": 1.25 * 24000}, (2, 2): {"name": BLAST, "speed": 2.0, "TotalDPS": 800.0}}
    got, notes = _cut(Build([OTHER, _palm(2, False)], FACTS, rates, {PALM: press}))
    assert 800.0 - got[BLAST] == pytest.approx(800.0 * 1.25 * press / 2 / 2.0)  # (24,000 a hit: every other strike)
    assert "50.0% of the strikes" in notes[0]["value"]


def test_the_share_that_shatters_is_one_rule():
    assert models.palm_shatters(24000.0, 12000.0) == 0.5 == models.palm_shatters(1000.0, 0.0)
    assert models.palm_shatters(1000.0, 12000.0) == pytest.approx(1 / 13)


def _group(*names):
    return {"index": 1, "main": True, "skills": [{"name": n} for n in names]}


@pytest.mark.parametrize("maker, second, facts, found", [
    (PALM, BLAST, SET_OFF, True),
    ("Escape Shot", "Ice Fragments", SET_OFF, True),
    ("Repulsion", "Repulsion Wave", {**SET_OFF, "cooldown": 1.0}, False),  # (its own cooldown: left as it was)
    ("Dominate", "Dominated Minion", {**SET_OFF, "minion": {"life": 1}}, False),  # (it acts by itself)
    ("Explosive Transmutation", "Transmutation Explosion", SET_OFF, False),  # (a reserved buff: other skills set it off)
    ("Furious Slam", "Implosion", {**SET_OFF, "grantedBySupport": True}, False),  # (pressed_options reads fromSupport)
    (PALM, "Curse on Hit", {"triggered": True, "itemTriggered": True}, False),
])
def test_what_your_own_press_sets_off_is_read_from_the_skills_data(maker, second, facts, found):
    build = Build([_group(maker, second)], {second: facts})
    assert follow_ups.own_seconds(build, 1) == ({second: maker} if found else {})
    build.facts[maker] = {"cooldown": 8.0}  # (its share of the time isn't its share of PoB's rate: left as it was)
    assert follow_ups.own_seconds(build, 1) == {}


def test_a_metas_triggered_spell_has_no_press_of_its_own():
    build = Build([_group("Cast on Critical", "Comet")], {"Comet": {"triggered": True}})
    assert follow_ups.own_seconds(build, 1) == {} == follow_ups.own_seconds(object(), 1) == follow_ups.own_seconds(build, None)
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build, a.mods = build, []
    assert "triggered (by data)" in a.main_free(1, "Comet")


def test_a_skill_your_strike_sets_off_needs_your_time():
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build, a.mods = Build([_palm(1, True)], FACTS), []
    assert a.main_free(1, BLAST) == "" == a.main_free(1, PALM)


def test_beside_other_damage_the_pressed_skill_stays_the_calculated_one():
    build = Build([_group("Escape Shot", "Ice Fragments")], {"Ice Fragments": SET_OFF})
    me = SimpleNamespace(build=build, ctx=SimpleNamespace(skill_types=lambda n: TYPES.get(n, [])))
    options = [(1, None, 1, None), (2, None, 1, None)]
    assert gems.Gems.pressed_options(me, build.groups()[0], options) == options[:1]
    silent = {**build.groups()[0], "skills": [{"name": "Escape Shot", "noDamageSets": [1]}, {"name": "Ice Fragments"}]}
    options = [(1, None, 1, None), (2, None, 1, None)]
    assert gems.Gems.pressed_options(me, silent, options) == options  # (a maker without damage of its own: every choice stays)
    build.facts = {"Ice Fragments": {**SET_OFF, "cooldown": 2.0}}
    assert gems.Gems.pressed_options(me, build.groups()[0], options) == options
