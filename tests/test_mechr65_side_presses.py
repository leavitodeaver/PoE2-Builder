"""MECHR65 row 4 (d): what the skills you use beside the main one feed (follow_ups.side_presses / side_hits), undercounts before."""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder.preview import knight, master_at_arms as maa
from builder.search import conditions, follow_ups, models, parse3_lines, parse7_lines, r10_models10

GEMS = {"Boneshatter": {"skillTypes": ["Attack", "Melee", "MeleeSingleTarget"], "tags": ["attack", "melee", "strike"]},
        "Earthquake": {"skillTypes": ["Attack", "Melee", "Slam", "Area"], "tags": ["attack", "melee", "slam"]},
        "Ancestral Warrior Totem": {"skillTypes": ["Slam", "UsedByTotem"]},
        "Spark": {"skillTypes": ["Spell"], "tags": ["spell"]}}


class Bridge:
    """A stand-in bridge: group 1 is the main skill, `side` the other groups' {name: its useRates row}."""

    def __init__(self, main="Spark", side=None, **more):
        self.side = side or {}
        self._groups = [{"index": i, "skills": [{"name": n}], "gems": [{"name": n}]} for i, n in enumerate([main, *self.side], 1)]
        self.ctx = SimpleNamespace(gems=GEMS, request=None)
        self.equipped, self.objective, self.main_name = {}, SimpleNamespace(press_scales={}), main
        self.__dict__.update(more)

    def groups(self):
        return self._groups

    def call(self, what, **kw):
        rows = {i: {"name": n, **row} for i, (n, row) in enumerate(self.side.items(), 2)}
        if what == "groups":
            return {"mainSocketGroup": 1, "groups": self._groups}
        if what == "useRates":
            return {"rates": [{**rows[i], "index": i} for i in kw["indices"] if i in rows]}
        if what == "activeSkills":
            return {"skills": [{"name": n, "group": i, "attack": "Attack" in GEMS[n]["skillTypes"],
                                "byTotem": "UsedByTotem" in GEMS[n]["skillTypes"]}
                               for i, n in enumerate([self.main_name, *self.side], 1)]}
        if what == "setRates":
            return {"sets": [{"AreaOfEffectRadius": 20.0}]}
        if what == "weaponDamage":
            return {"found": True, "damage": {"Physical": [100, 200]}, "crit": 5.0, "type": "Mace"}
        if what == "grantedAttackHit":
            return {"AverageDamage": 1000.0 * kw["mult"]}
        raise KeyError(what)


def test_side_strikes_and_slams_at_their_own_use_rates():
    quake = {"cooldown": 4.0, "speed": 1.0, "HitChance": 100.0}
    strike = {"cooldown": 2.0, "speed": 1.5, "HitChance": 100.0}
    build = Bridge(side={"Boneshatter": strike, "Earthquake": quake, "Ancestral Warrior Totem": {"cooldown": 1.0, "speed": 1.0}})
    rate = conditions.skill_use_rate({"name": "Boneshatter", "index": 2, **strike}, models.press_choices(build))[0]
    assert rate > 0 and follow_ups.side_strikes(build)[0] == pytest.approx(rate) and "Boneshatter" in follow_ups.side_strikes(build)[1]
    slams = follow_ups.side_slams(build)  # (not the totem's: "when you use a Slam")
    assert [s[0] for s in slams] == ["Earthquake"] and slams[0][2] == pytest.approx(2.0)
    # no cooldown, no duration, no rate the search chose: no source, 0; a triggered one isn't used
    assert follow_ups.side_strikes(Bridge(side={"Boneshatter": {"speed": 1.5}})) == (0, "")
    assert follow_ups.side_strikes(Bridge(side={"Boneshatter": {**strike, "triggered": True}})) == (0, "")


def test_the_side_switch_leaves_the_main_alone(monkeypatch):
    monkeypatch.setattr(follow_ups, "SIDE_PRESSES", False)
    build = Bridge(side={"Boneshatter": {"cooldown": 2.0, "speed": 1.5}}, side_rows=[{"name": "Boneshatter", "index": 2, "hits": 1.0}])
    assert follow_ups.side_strikes(build) == (0, "") and follow_ups.side_hits(build) == []


def test_side_hits_leave_out_totems_spells_and_the_other_weapon_set():
    rows = [{"name": "Boneshatter", "index": 2, "hits": 1.5}, {"name": "Ancestral Warrior Totem", "index": 3, "hits": 2.0}]
    build = Bridge("Spark", {"Boneshatter": {}, "Ancestral Warrior Totem": {}}, side_rows=rows)
    assert follow_ups.side_hits(build) == [("Boneshatter", 1.5)]
    build._groups[1]["set1"] = False  # (used from the second weapon set)
    assert follow_ups.side_hits(build, first_set=True) == [] and follow_ups.side_hits(build) == [("Boneshatter", 1.5)]
    spell = Bridge("Boneshatter", {"Spark": {}}, side_rows=[{"name": "Spark", "index": 2, "hits": 3.0}])
    assert follow_ups.side_hits(spell, attacks=True) == [] and follow_ups.side_hits(spell) == [("Spark", 3.0)]
    assert follow_ups.side_hits(SimpleNamespace()) == []


@pytest.mark.usefixtures("old_tree")
def test_a_side_strike_makes_honourbounds_waves(monkeypatch):
    monkeypatch.setattr(conditions, "boss_in_presence", lambda build, texts=None: {
        "_boss_in_presence": True, "_boss_presence_how": "test: inside"})
    stats = {"AverageHit": 1000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.0, "Speed": 2.0}

    def wave(side):
        build = Bridge("Spark", side)
        maa.before_call(build, "setClass", {"className": "Duelist", "ascendancy": "Knight"})
        _, notes, _ = knight.knight_model(build, SimpleNamespace(name="Spark"), stats)
        found = next((n for n in notes if n["label"].startswith("Honourbound's Waves of Justice")), None)
        return float(str(found["value"]).split()[0].replace(",", "")) if found else 0.0

    assert wave({}) == 0  # (a Spell main, no Strike: no Wave)
    assert wave({"Boneshatter": {"cooldown": 2.0, "speed": 1.5, "HitChance": 100.0}}) > 0


@pytest.mark.usefixtures("old_tree")
def test_side_slams_erupt_blades_and_share_the_trigger(monkeypatch):
    from builder.search import bosses

    monkeypatch.setattr(bosses, "hit_radius", lambda stats=None, reading="headline": (0.4, ""))
    stats = {"AverageHit": 1000.0, "HitChance": 100.0, "LedgerBaseMultiplier": 2.0, "Speed": 5.0, "AreaOfEffectRadius": 20.0}
    pct = maa.granted_pct("Blades of the Blackguard", maa.granted_level_of(Bridge()))

    def added(main, side):
        build = Bridge(main, side)
        maa.before_call(build, "setClass", {"className": "Duelist"})
        build.maa_alloc = {**maa.default_allocation(), "formative": "Blades of the Blackguard"}
        _, notes, dps = maa.maa_model(build, SimpleNamespace(name=main), stats)
        return dps, [n for n in notes if n["label"].startswith("Blades of the Blackguard")]

    quake = {"Earthquake": {"cooldown": 4.0, "speed": 1.0, "HitChance": 100.0}}
    uses = conditions.skill_use_rate({"name": "Earthquake", "index": 2, **quake["Earthquake"]}, None)[0]
    one = maa.blackguard_dps(1.0, 1000.0 * pct / 100, pct, 2.0, 0.4, pct)[0]
    none, rows = added("Spark", {})
    dps, side_rows = added("Spark", quake)
    assert dps - none == pytest.approx(uses * one, rel=1e-6) and len(side_rows) == len(rows) + 1
    # a main Slam at 5 uses a second already Triggers it every 0.5 s: the side one takes its share, adds no Trigger
    alone, _ = added("Earthquake", {})
    both, notes = added("Earthquake", {"Boneshatter": {"cooldown": 1.0, "speed": 1.5}})  # (a Strike: nothing)
    assert both == pytest.approx(alone) and alone > 0


def test_blood_moon_reads_your_other_hits():
    alone, _ = parse7_lines.blood_moon_model(1.0, 1.0, 0.5, 100.0, 8.0, 1.5)
    more, notes = parse7_lines.blood_moon_model(1.0, 1.0, 0.5, 100.0, 8.0, 1.5, side=[("Boneshatter", 1.0)])
    assert more == pytest.approx(alone * models.cooldown_trigger_rate(2.0, 0.5, 0.33, 3) / models.cooldown_trigger_rate(1.0, 0.5, 0.33, 3))
    assert more > alone and "Boneshatter 1.00" in notes[0]["basis"]
    assert parse7_lines.blood_moon_model(1.0, 1.0, 0.0, 100.0, 8.0, 1.5, side=[("Boneshatter", 9.0)])[0] == 0  # (never Frozen)


def test_other_attacks_refresh_the_bleed():
    line = ("item:Weapon 1", "Hits have 15% chance to refresh Bleeding Duration")
    read = {"Speed": 1.0, "HitChance": 100, "BleedDuration": 8, "BleedDPS": 9.0, "DualWieldDoubleHits": False}

    def life(weapons, side):
        return 1 + parse3_lines.bleed_refresh_model([line], weapons, read, "Eviscerate", True, 600.0, side=side)[0][0]["value"] / 100

    assert life({"Weapon 1"}, ()) == pytest.approx(math.expm1(1.2) / 1.2, rel=1e-3)
    assert life({"Weapon 1"}, [("Boneshatter", 1.0)]) == pytest.approx(math.expm1(2.4) / 2.4, rel=1e-3)
    assert life({"Weapon 1", "Weapon 2"}, [("Boneshatter", 1.0)]) == pytest.approx(math.expm1(1.2) / 1.2, rel=1e-3)  # (half each)


def test_critical_breaks_read_each_skills_own_crits():
    every = {"Boneshatter": {"skillTypes": ["Attack"]}}
    skill = {"name": "Boneshatter", "levelStats": {"apply_X_armour_break_on_hit": 300}, "supportStats": {}}
    groups = [{"index": 2, "gems": [{"name": "Boneshatter"}]}]

    def rate(lines, crit):
        row = {"index": 2, "name": "Boneshatter", "triggered": True, "speed": 2.0, "HitChance": 100.0, "CritChance": crit}
        return conditions.break_others([skill], {2: row}, groups, {"Boneshatter"}, 1, lines, every)[0]

    line = "Critical Hits Break 25% increased Armour"
    assert rate([line], 40.0)[1] == pytest.approx(rate([], 40.0)[1] * 1.10) and "Boneshatter's 40%" in rate([line], 40.0)[2]
    assert rate([line], 0.0)[1] == pytest.approx(rate([], 0.0)[1])
    # beside "Break 30% increased Armour", which _armour_broken applies after: (1 + 0.3 + 0.1) / 1.3 here
    assert rate([line, "Break 30% increased Armour"], 40.0)[1] == pytest.approx(rate([], 40.0)[1] * 1.4 / 1.3)
    assert r10_models10.crit_break_increase([line], {"CritChance": 40.0})[1].startswith("+10.0% increased")


def test_the_preview_skills_models_read_every_stun_and_pin_of_the_boss(monkeypatch):
    """Engulf, Rain of Steel and Sand of the Dunes read the main skill's own Stuns and Immobilises alone: a side source's
    buildup (build.buildup_others) and the Pin buildup were not among their stats."""
    from builder.search import assumptions

    asked = []

    class B(Bridge):
        def call(self, what, **kw):
            if what == "stats":
                asked.extend(kw["fields"])
                return {"Speed": 1.0, "HitChance": 100.0, "PinBuildupAvg": 0.0}
            if what == "getConfig":
                return {"input": {"conditionEnemyDazed": True}}
            return super().call(what, **kw)

    build = B(buildup_others={"Heavy Stun": 0.1, "Pin": 0.2, "how": "a side Slam"})
    build.ctx = SimpleNamespace(gems=GEMS, request=SimpleNamespace(boss="Arbiter of Ash"))
    monkeypatch.setattr(models, "main_stun_set", lambda b: False)
    monkeypatch.setattr(models, "dazed_share", lambda b: 0.5)
    stats = assumptions.preview_skill_stats(build)
    assert set(models.IMMOBILISE_FIELDS) <= set(asked) and len(asked) == len(set(asked))
    assert stats["_buildup_others"]["Pin"] == 0.2 and stats["_dazed_box"] is True and stats["_boss"] == "Arbiter of Ash"
    alone = {**stats, "_buildup_others": {}}
    assert models.buildup_rate(alone, "Pin") == 0 < models.buildup_rate(stats, "Pin")
