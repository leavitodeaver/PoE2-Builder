"""MECHB103: RESEARCH90 R90-1 and the manager's ruling (4 Dec 21:08): meta-gem Energy "modified by the percentage of the
enemy's Ailment Threshold the hit will deal" is UNCAPPED (models.META_ENERGY_UNCAPPED; capped at 1 the row), and each
hit is held to the Energy the gem can hold ("Triggers all Socketed Spells and loses all Energy on reaching maximum
Energy": one hit triggers at most once, the excess lost), for every crit / ailment / melee-hit source."""
import pytest

from builder.search import models
from builder.search.models import Inputs, Skill


@pytest.fixture(autouse=True)
def _old_energy_reading(monkeypatch):
    """(MECHB107) these tests check other readings on stand-in stats: the meta-gem Energy factor k, the base threshold
    and the pre-mitigation damage held at the old reading (tests/test_mechb107_energy_k.py tests them)."""
    monkeypatch.setattr(models, "META_ENERGY_K", "1")
    monkeypatch.setattr(models, "META_ENERGY_BASE_THRESHOLD", False)
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", False)
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECHBB1: R90-1's uncapped share is 0.5's; 1.0 caps it, line 867)

STATS = {"EnemyAilmentThreshold": 1000.0, "_boss_power": (20.0, ""), "Speed": 2.0, "HitChance": 100.0,
         "CritChance": 0.0}


def _rate(mods, name):
    return next(m["value"] for m in mods if m.get("kind") == "SkillData" and m.get("key") == "triggerRate"
                and m.get("skill") == name)


def _note(notes, start):
    return next(n for n in notes if n["label"].startswith(start))


def _melee(name="Mace Strike", speed=1.5, hit=2000.0, uses=0.0):
    return {"name": name, "uses": uses, "speed": speed, "why": "test", "final": 0.0, "melee": True, "spell": False,
            "cast_seconds": 0.0, "hitter": True, "row": {"HitChance": 100.0, "CritChance": 0.0,
                                                         "PhysicalHitAverage": hit}}


def test_threshold_share_is_uncapped_and_the_switch_caps_it(monkeypatch):
    assert models.threshold_share(3000.0, 1000.0) == pytest.approx(3.0)
    assert models.threshold_share(500.0, 0.0) == 1.0  # (the threshold not read: the whole Power, as before)
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", False)
    assert models.threshold_share(3000.0, 1000.0) == 1.0


def test_energy_hit_limit_holds_each_hit_to_the_maximum():
    # 2 hits/s giving 100 Energy a second (50 a hit) against a 30-a-hit limit: 60 kept; a hitless source kept whole
    assert models.energy_hit_limit([(100.0, 2.0), (7.0, 0.0)], 30.0) == pytest.approx((67.0, 2.0, 107.0))
    assert models.energy_hit_limit([(20.0, 2.0)], 30.0)[0] == pytest.approx(20.0)


def test_a_thundergods_wrath_hit_past_the_threshold_triggers_once_a_hit(monkeypatch):
    main = Skill("Arc", group=4, spell=True, triggered=True, cast_time=0.7)  # (69adb50413's shape)
    meta = Skill("Thundergod's Wrath", group=4, energy=True, level=20)
    mods, notes, _ = models.energy_model(Inputs(), dict(STATS), [main, meta], main, feeders={4: [_melee()]})
    basis = _note(notes, "Thundergod's Wrath triggers per second")["basis"]
    # 2000 against 1000: 200% of Power 20 x 3 = 120 Energy a hit, x1.57 = 188 past the 70 a round costs: each of the
    # 1.5 hits a second triggers Arc once, the rest lost
    assert "1.50 uses/s for 120.00 Energy a use" in basis
    assert "one hit fills Thundergod's Wrath at most once" in basis
    assert _rate(mods, "Arc") == pytest.approx(1.5)
    # (MECHB105: the cap and the fill limit on their own switches) capped at 1: 60 Energy a hit, x1.57 = 94.2, still
    # past the 70 a round costs: the fill limit (HIGH) still holds each hit to one trigger
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", False)
    capped, notes, _ = models.energy_model(Inputs(), dict(STATS), [main, meta], main, feeders={4: [_melee()]})
    assert _rate(capped, "Arc") == pytest.approx(1.5)
    assert "one hit fills Thundergod's Wrath at most once" in _note(notes, "Thundergod's Wrath triggers per second")["basis"]
    monkeypatch.setattr(models, "META_ENERGY_FILL_LIMIT", False)  # (the old reading: capped, no per-hit limit)
    old, notes, _ = models.energy_model(Inputs(), dict(STATS), [main, meta], main, feeders={4: [_melee()]})
    assert _rate(old, "Arc") == pytest.approx(1.5 * 60 * 1.57 / 70, abs=1e-3)


def _crit_main(crit_average):
    main = Skill("Spark", group=2, spell=True, cast_time=0.7)
    meta = Skill("Cast on Critical", group=13, energy=True, level=20)
    sky = Skill("Skyfall", group=13, spell=True, triggered=True, cast_time=1.0)
    stats = {**STATS, "CritChance": 50.0, "LightningCritAverage": crit_average}
    return main, [main, meta, sky], stats


def test_a_main_crit_past_the_threshold_gives_its_whole_share_up_to_one_trigger_a_crit(monkeypatch):
    main, skills, stats = _crit_main(3000.0)
    mods, notes, _ = models.energy_model(Inputs(), dict(stats), skills, main)
    basis = _note(notes, "Cast on Critical triggers per second (Skyfall)")["basis"]
    # 1 crit a second x Power 20 x 300% = 60 Energy a second (row, capped: 20)
    assert "for 60.00 Energy each" in basis and "row, capped at its Power (the old reading): 20.00" in basis
    rate = _rate(mods, "Skyfall")
    monkeypatch.setattr(models, "META_ENERGY_UNCAPPED", False)
    capped, _, _ = models.energy_model(Inputs(), dict(stats), skills, main)
    monkeypatch.setattr(models, "META_ENERGY_FILL_LIMIT", False)
    old, _, _ = models.energy_model(Inputs(), dict(stats), skills, main)
    # uncapped: 94.2 a crit against the round's 100, so a round takes 2 crits and the rest is lost: 0.5; capped with
    # the fill limit (MECHB105: its own switch): 31.4 a crit, a round takes 4 whole crits: 0.25; capped without it (the
    # old reading): 31.4 carried, 0.314 rounds a second
    assert rate == pytest.approx(0.5, abs=1e-3)
    assert _rate(capped, "Skyfall") == pytest.approx(0.25, abs=1e-3)
    assert _rate(old, "Skyfall") == pytest.approx(0.314, abs=1e-3)


def test_a_huge_crit_triggers_at_most_once_a_crit():
    main, skills, stats = _crit_main(100000.0)  # (100x the threshold: 2,000 Energy a crit before modifiers)
    mods, notes, _ = models.energy_model(Inputs(), dict(stats), skills, main)
    assert _rate(mods, "Skyfall") == pytest.approx(1.0)  # (one crit a second, one trigger each)


def test_an_ignite_past_the_threshold_gives_its_whole_share():
    share, how = models.ignite_energy_share({"IgniteDPS": 1000.0, "IgniteDuration": 4.0,
                                             "EnemyAilmentThreshold": 1000.0})
    assert share == pytest.approx(4.0) and "row, capped at 100%" in how
