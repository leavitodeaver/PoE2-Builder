"""MECHB102: meta gems' Energy from the right source (THE USER's 4 Dec question; AUDIT58 A58-5, RESEARCH89 R89-10;
models.META_OWN_SOURCE and models.MELEE_HIT_THRESHOLD): a triggered main feeds no side meta of any own-use kind
(Spellslinger, the melee kinds too), and a main a non-crit / non-ailment meta triggers is fed by its own source (your
spells / melee attacks / rolls, the boss's hits, charms, minion deaths, the adds you kill) instead of reading 0."""
from types import SimpleNamespace

import pytest

from builder.search import models
from builder.search.assumptions import Assumptions
from builder.search.models import Inputs, Skill


@pytest.fixture(autouse=True)
def _old_energy_reading(monkeypatch):
    """(MECHB107) these tests check other readings on stand-in stats: the meta-gem Energy factor k, the base threshold
    and the pre-mitigation damage held at the old reading (tests/test_mechb107_energy_k.py tests them)."""
    monkeypatch.setattr(models, "META_ENERGY_K", "1")
    monkeypatch.setattr(models, "META_ENERGY_BASE_THRESHOLD", False)
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", False)

STATS = {"EnemyAilmentThreshold": 1000.0, "_boss_power": (20.0, ""), "Speed": 2.0, "HitChance": 100.0,
         "CritChance": 0.0}


def _feeder(name, uses=0.0, speed=2.0, melee=False, spell=False, cast_seconds=0.0, **row):
    return {"name": name, "uses": uses, "speed": speed, "why": "test", "final": 0.0, "melee": melee, "spell": spell,
            "cast_seconds": cast_seconds, "hitter": True,
            "row": {"HitChance": 100.0, "CritChance": 0.0, **row}}


def _rate(mods, name):
    return next(m["value"] for m in mods if m.get("kind") == "SkillData" and m.get("key") == "triggerRate"
                and m.get("skill") == name)


def _note(notes, start):
    return next(n for n in notes if n["label"].startswith(start))


def _spellslinger_main():
    main = Skill("Ball Lightning", group=3, spell=True, triggered=True, cast_time=0.75)
    meta = Skill("Spellslinger", group=3, energy=True, level=20)
    return main, [main, meta]


def test_a_spellslinger_main_is_fed_by_the_spells_you_cast(monkeypatch):
    main, skills = _spellslinger_main()
    spark = _feeder("Spark", spell=True, cast_seconds=0.7, speed=2.0)
    mods, notes, groups = models.energy_model(Inputs(), dict(STATS), skills, main, feeders={3: [spark]})
    # Spark at will 2 casts/s x 0.2 Energy per 10 ms x 0.7 s = 14 Energy a cast: 28 Energy a second
    assert "Spark used at will in the time left, 2.00 uses/s for 14.00 Energy a use" in _note(
        notes, "Spellslinger triggers per second")["basis"]
    assert _rate(mods, "Ball Lightning") > 0 and 3 in groups
    monkeypatch.setattr(models, "META_OWN_SOURCE", False)  # (the old reading: 0, "nothing else feeds its Energy")
    old, notes, _ = models.energy_model(Inputs(), dict(STATS), skills, main, feeders={3: [dict(spark)]})
    assert _rate(old, "Ball Lightning") == 0.0
    assert "nothing else feeds its Energy" in _note(notes, "Spellslinger triggers per second")["basis"]


def test_a_melee_attack_feeds_no_spellslinger_and_a_spell_no_thundergods_wrath():
    assert models.feed_hit("cast", {}, _feeder("Mace Strike", melee=True), 20.0, 1000.0) == (0.0, 0.0)
    energy, _ = models.feed_hit("melee hit", {"HitChance": 100.0}, _feeder("Spark", spell=True), 20.0, 1000.0)
    assert energy == 0.0


def test_a_triggered_main_feeds_no_side_spellslinger(monkeypatch):
    main = Skill("Comet", group=2, spell=True, triggered=True, cast_time=1.0)  # (c4d2a585af's shape)
    coc = Skill("Cast on Critical", group=2, energy=True, level=20)
    sling = Skill("Spellslinger", group=5, energy=True, level=20)
    bolt = Skill("Lightning Bolt", group=5, spell=True, triggered=True, cast_time=0.5)
    skills = [main, coc, sling, bolt]
    stats = {**STATS, "Speed": 1.0}
    _, notes, _ = models.energy_model(Inputs(), dict(stats), skills, main)
    basis = _note(notes, "Spellslinger triggers per second")["basis"]
    assert "Comet is Triggered: its hits give no Energy" in basis
    monkeypatch.setattr(models, "META_OWN_SOURCE", False)  # (the old reading: Comet's trigger rate x its cast time)
    _, notes, _ = models.energy_model(Inputs(), dict(stats), skills, main)
    assert "Comet is cast 1.00 times per second" in _note(notes, "Spellslinger triggers per second")["basis"]


def test_a_side_spellslinger_is_fed_by_the_spells_the_ledger_grants():
    main = Skill("Ice Strike", group=1, attack=True, melee=True, cast_time=0.8)
    sling = Skill("Spellslinger", group=5, energy=True, level=20)
    bolt = Skill("Lightning Bolt", group=5, spell=True, triggered=True, cast_time=0.5)
    side = {5: [_feeder("Spark", uses=1.0, spell=True, cast_seconds=0.7)]}
    mods, notes, _ = models.energy_model(Inputs(), dict(STATS), [main, sling, bolt], main, side_feeders=side)
    basis = _note(notes, "Spellslinger triggers per second")["basis"]
    assert "Ice Strike is not a spell: no Energy" in basis and "Spark 1.00 uses/s" in basis
    assert _rate(mods, "Lightning Bolt") > 0


def test_thundergods_wrath_reads_the_hit_against_the_ailment_threshold(monkeypatch):
    stats = {**STATS, "PhysicalHitAverage": 250.0}
    main = Skill("Boneshatter", group=1, attack=True, melee=True)
    gain, how = models.energy_gain("Thundergod's Wrath", stats, main.name, main)
    # 2 hits/s x 3 per Power x Power 20 x (250 / 1000 of the Ailment Threshold)
    assert gain == pytest.approx(30.0) and "row, every hit at its full Power, the old reading: 120.00" in how
    monkeypatch.setattr(models, "MELEE_HIT_THRESHOLD", False)
    assert models.energy_gain("Thundergod's Wrath", stats, main.name, main)[0] == pytest.approx(120.0)


def test_a_thundergods_wrath_main_is_fed_by_your_melee_attacks(monkeypatch):
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", False)  # (MECHB103: the capped reading; R90-1's in test_mechb103)
    monkeypatch.setattr(models, "META_ENERGY_FILL_LIMIT", False)  # (MECHB105: its own switch now; the old reading)
    main = Skill("Arc", group=4, spell=True, triggered=True, cast_time=0.7)  # (69adb50413's shape)
    meta = Skill("Thundergod's Wrath", group=4, energy=True, level=20)
    strike = _feeder("Mace Strike", melee=True, speed=1.5, PhysicalHitAverage=2000.0)
    mods, notes, _ = models.energy_model(Inputs(), dict(STATS), [main, meta], main, feeders={4: [strike]})
    # 1.5 hits/s x 3 x Power 20 (the hit past the threshold: capped at 1) = 90 Energy a second
    assert "Mace Strike used at will in the time left, 1.50 uses/s for 60.00 Energy a use" in _note(
        notes, "Thundergod's Wrath triggers per second")["basis"]
    assert _rate(mods, "Arc") > 0


def test_a_cast_on_charm_use_main_reads_the_charges_spent(monkeypatch):
    main = Skill("Fireball", group=6, spell=True, triggered=True, cast_time=0.5)
    meta = Skill("Cast on Charm Use", group=6, energy=True, level=20)
    stats = {**STATS, "_charm_charges": 1.5, "_charm_basis": "test"}
    mods, notes, _ = models.energy_model(Inputs(), dict(stats), [main, meta], main)
    basis = _note(notes, "Cast on Charm Use triggers per second")["basis"]
    assert "Fireball is the spell it triggers, so it gives no Energy" in basis and "charms spend 1.50 charges" in basis
    assert _rate(mods, "Fireball") > 0
    monkeypatch.setattr(models, "META_OWN_SOURCE", False)
    assert _rate(models.energy_model(Inputs(), dict(stats), [main, meta], main)[0], "Fireball") == 0.0


def test_a_cast_on_dodge_main_rolls_at_will_and_charges_no_extra_roll_time():
    main = Skill("Ember Fusillade", group=7, spell=True, triggered=True, cast_time=0.6)  # (34c174978c's shape)
    meta = Skill("Cast on Dodge", group=7, energy=True, level=20)
    roll = {"name": models.DODGE_ROLL_FEEDER, "uses": 0.0, "speed": 1 / 0.75, "why": "", "row": {}, "final": 0.0,
            "metres": 4.6}
    stats = {**STATS, "_dodge_roll": {"metres": 4.6, "seconds": 0.75}, "_other_busy": 0.25}
    mods, notes, _ = models.energy_model(Inputs(), dict(stats), [main, meta], main, feeders={7: [roll]})
    basis = _note(notes, "Cast on Dodge triggers per second")["basis"]
    # the 75% of the time left at 1/0.75 rolls a second: 1.00 roll/s x 2 Energy a metre x 4.6 m
    assert "Dodge Roll used at will in the time left, 1.00 uses/s for 9.20 Energy a use" in basis
    assert "row, one roll every 2 s" in basis
    assert not any(n["label"].startswith("Time spent dodge rolling") for n in notes)
    assert _rate(mods, "Ember Fusillade") > 0


def test_a_reapers_invocation_main_is_fed_by_the_adds_your_melee_attacks_kill():
    main = Skill("Frostbolt", group=8, spell=True, triggered=True, cast_time=0.8)
    meta = Skill("Reaper's Invocation", group=8, energy=True, level=20)
    stats = {**STATS, models.ADD_KILLS_STAT: 0.5}
    strike = _feeder("Mace Strike", melee=True)
    _, notes, _ = models.energy_model(Inputs(), dict(stats), [main, meta], main, feeders={8: [strike]})
    assert "each killed with Mace Strike" in _note(notes, "Reaper's Invocation triggers per second")["basis"]
    _, notes, _ = models.energy_model(Inputs(), dict(stats), [main, meta], main,
                                      feeders={8: [_feeder("Spark", spell=True)]})
    assert "no melee attack you use kills" in _note(notes, "Reaper's Invocation triggers per second")["basis"]


class _Build:
    def __init__(self):
        self.objective = SimpleNamespace(press_scales={})
        self.ctx = SimpleNamespace(gems={}, all_gems={})

    def call(self, what, **kw):
        if what == "activeSkills":
            return {"skills": []}
        if what == "useRates":
            return {"rates": [{"index": 8, "name": "Spark", "speed": 2.0},
                              {"index": 11, "name": "Mace Strike", "speed": 1.5},
                              {"index": 12, "name": "Flame Wall", "speed": 1.0}]}
        raise KeyError(what)


def test_energy_feeders_give_each_kind_its_own_skills(monkeypatch):
    from builder.search import conditions
    monkeypatch.setattr(conditions, "daze_hitter", lambda gem, raw: gem is None and raw is None)
    monkeypatch.setattr(conditions, "use_ceiling", lambda row: models.number(row.get("speed")))
    a = Assumptions.__new__(Assumptions)
    a.build = _Build()
    main, skills = _spellslinger_main()
    found = [*skills, Skill("Spark", group=8, spell=True, cast_time=0.7),
             Skill("Mace Strike", group=11, attack=True, melee=True), Skill("Flame Wall", group=12, spell=True)]
    out = a.energy_feeders(found, main)
    assert [f["name"] for f in out[3]] == ["Spark", "Flame Wall"]  # (spells you cast, hit or not; no attack)
    assert out[3][0]["cast_seconds"] == pytest.approx(0.7)
    tw = [Skill("Arc", group=3, spell=True, triggered=True), Skill("Thundergod's Wrath", group=3, energy=True)]
    out = a.energy_feeders([*tw, *found[2:]], tw[0])
    assert [f["name"] for f in out[3]] == ["Mace Strike"]
    cod = [Skill("Ember Fusillade", group=3, spell=True, triggered=True), Skill("Cast on Dodge", group=3, energy=True)]
    out = a.energy_feeders(cod, cod[0], {"_dodge_roll": {"metres": 4.6, "seconds": 0.75}})
    assert out[3][0]["name"] == models.DODGE_ROLL_FEEDER and out[3][0]["speed"] == pytest.approx(1 / 0.75)
    monkeypatch.setattr(models, "META_OWN_SOURCE", False)
    assert a.energy_feeders(found, main) == {}


def test_an_imported_nested_meta_gets_no_energy(monkeypatch):
    main = Skill("Ice Strike", group=1, attack=True, melee=True)
    coc = Skill("Cast on Critical", group=5, energy=True, level=20)
    inner = Skill("Cast on Elemental Ailment", group=5, energy=True, level=20)  # (can't exist in the game)
    bolt = Skill("Lightning Bolt", group=5, spell=True, triggered=True, cast_time=0.5)
    stats = {**STATS, "CritChance": 50.0, "ColdCritAverage": 500.0, "ShockChanceOnHit": 50.0}
    mods, notes, _ = models.energy_model(Inputs(), dict(stats), [main, coc, inner, bolt], main)
    nested = _note(notes, "Cast on Elemental Ailment triggers per second (not counted)")
    assert "Meta Gems can never be socketed into other Meta Gems" in nested["basis"] and nested["value"] == 0
    assert len([m for m in mods if m.get("key") == "triggerRate" and m.get("skill") == "Lightning Bolt"]) == 1
    monkeypatch.setattr(models, "META_OWN_SOURCE", False)  # (the old reading: both metas trigger the bolt)
    mods, _, _ = models.energy_model(Inputs(), dict(stats), [main, coc, inner, bolt], main)
    assert len([m for m in mods if m.get("key") == "triggerRate" and m.get("skill") == "Lightning Bolt"]) == 2
