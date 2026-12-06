"""MECH118: His Winnowing Flame's 3 more Grisly Pyres on an Aggravated Ignite (models.grisly_pyre_model's `aggravated` /
`extra`; models.saitha_aggravation shared with saitha_ignite_mods). Pure: no PoB."""
import pytest

from builder.search import models

SAITHA = "Aggravating any Bleeding with this Weapon also Aggravates all Ignites on the target"


def test_no_aggravation_keeps_one_pillar():
    dps, how = models.grisly_pyre_model(1.0, 1.0, 1000.0, 4.0, 1.0, extra=3)
    assert dps == pytest.approx(0.30 * 1000 * 3.5)
    assert "x 1 Grisly Pyre of 30%" in how and "no Aggravated Ignite in the build" in how


def test_aggravated_share_adds_three_pillars_per_aggravated_use():
    plain, _ = models.grisly_pyre_model(1.0, 1.0, 1000.0, 4.0, 1.0)
    dps, how = models.grisly_pyre_model(1.0, 1.0, 1000.0, 4.0, 1.0, aggravated=0.5, extra=3, aggravated_how="test")
    assert dps == pytest.approx(plain * 2.5) and "x2.50 pillars a use" in how


def test_flame_pillar_support_takes_no_extra():
    plain, _ = models.grisly_pyre_model(1.0, 1.0, 1000.0, 4.0, 1.0, share=0.25)
    dps, _ = models.grisly_pyre_model(1.0, 1.0, 1000.0, 4.0, 1.0, share=0.25, aggravated=1.0, extra=0)
    assert dps == pytest.approx(plain)


def test_saitha_aggravation_matches_saitha_ignite_mods():
    texts = [SAITHA, "25% chance to Aggravate Bleeding on targets you Hit with Attacks"]
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 0, "BleedChancePerHit": 50, "IgniteChancePerHit": 50,
             "IgniteDuration": 4.0, "IgniteDPS": 1000.0}
    found = models.saitha_aggravation(texts, stats, "Spear Thrust", True)
    mods, notes = models.saitha_ignite_mods(texts, stats, "Spear Thrust", True)
    assert 0 < found["share"] < 1
    assert len(mods) == 1 and mods[0]["scale"] == pytest.approx(found["share"] * 100, abs=0.01)
    assert notes == [found["note"]]
    assert models.saitha_aggravation(["nothing"], stats, "Spear Thrust", True) is None
    assert models.saitha_aggravation(texts, stats, "Spear Thrust", False)["share"] == 0.0


DUSK = "Thorns Damage is Lucky against targets with Fully Broken Armour"


def test_dusk_skin_lucky_thorns_at_the_fully_broken_share():
    assert models.thorns_lucky_factor(["10 to 30 Physical Thorns damage"], (1.0, "x")) == (1.0, "")
    factor, how = models.thorns_lucky_factor([DUSK, "10 to 30 Physical Thorns damage"], (0.5, "test"))
    # (30 - 10) / (3 x 40) = 1/6 while Fully Broken, half the fight
    assert factor == pytest.approx(1 + 0.5 / 6) and "Fully Broken 50%" in how
    assert models.thorns_lucky_factor([DUSK, "10 to 30 Physical Thorns damage"], None)[0] == 1.0
    assert models.thorns_lucky_factor([DUSK], (1.0, "test"))[0] == 1.0


def test_thorns_model_takes_the_lucky_factor():
    hit = {"PhysicalHitAverage": 100.0}
    stats = {"_boss": "Arbiter of Ash", "Speed": 2.0, "HitChance": 90.0, "CritChance": 20.0, "EvadeChance": 0.0,
             "EffectiveBlockChance": 0.0, "enemySkillTime": 0.5}
    plain, _ = models.thorns_model(hit, ["10 to 30 Physical Thorns damage"], stats, None)
    lucky, notes = models.thorns_model(hit, [DUSK, "10 to 30 Physical Thorns damage"], stats, None,
                                       None, (1.0, "test"))
    assert plain > 0 and lucky == pytest.approx(plain * (1 + 1 / 6)) and "Lucky Thorns" in notes[0]["basis"]


def test_the_hold_down_holds_a_box_only_for_the_stat_set_it_went_on_with():
    """MECH118 (2b75e's finish cycle): a box on from 7% for one main-skill option is held at 5-7% for that option only;
    for another (choose_active_skill trying the main group's options in turn) it must reach 7% afresh."""
    from types import SimpleNamespace

    from builder.search.conditions import Conditions

    groups = {"set": "A"}
    build = SimpleNamespace(set_config=lambda changes: None,
                            main_group=lambda: {"index": 1, "mainActiveSkill": 1,
                                                "skills": [{"name": "Ice Nova", "statSet": groups["set"]}]})
    conditions = SimpleNamespace(active={}, found_uptimes={}, build=build)
    conditions._rage_edge_hold = Conditions._rage_edge_hold.__get__(conditions)  # (TRAIN 168: MECH-C 408fd4e1's resolve calls it)

    def evidence(up):
        def run():
            conditions.found_uptimes = {"conditionEnemyFrozen": up}
            return {"conditionEnemyFrozen": (True, "freeze")}
        return run

    resolve = Conditions.resolve.__get__(conditions)
    conditions.evidence = evidence(0.08)
    resolve()
    assert "conditionEnemyFrozen" in conditions.active  # on at 8% with set A
    conditions.evidence = evidence(0.06)
    resolve()
    assert "conditionEnemyFrozen" in conditions.active  # held at 6% for set A
    groups["set"] = "B"
    resolve()
    assert "conditionEnemyFrozen" not in conditions.active  # set B never reached 7%: off, as from off
    conditions.evidence = evidence(0.08)
    resolve()
    groups["set"] = "B"
    conditions.evidence = evidence(0.06)
    resolve()
    assert "conditionEnemyFrozen" in conditions.active  # B reached 7% itself: held for B


def test_whatif_factor_reads_the_share_from_the_whatif_stats():
    """MECH118 (SEARCH44's held item; b05 POE2T6782 / 6789): a support what-if's Shocked share from its own stats."""
    from types import MappingProxyType, SimpleNamespace

    from builder.search import conditions as c

    base = {"ShockChancePerHit": 20.0, "Speed": 2.0, "HitChance": 100.0, "ShockDuration": 4.0, "CritChance": 0.0}
    up = c.shock_share(base)
    cond = SimpleNamespace(uptimes={"conditionEnemyShocked": up}, _share_stats=MappingProxyType(dict(base)))
    factor = c.Conditions.whatif_factor.__get__(cond)
    cache = {"conditionEnemyShocked": (0.8, {})}
    assert factor({"ShockChancePerHit": 20.0}, cache) == 1.0  # nothing moved
    new = c.shock_share({**base, "ShockChancePerHit": 60.0})
    assert new > up
    assert factor({"ShockChancePerHit": 60.0}, cache) == pytest.approx((new + (1 - new) * 0.8) / (up + (1 - up) * 0.8))
    assert factor({"ShockChancePerHit": 60.0}, {}) == 1.0  # no ratio from the round: left as it is
    assert set(c.Conditions.whatif_fields.__get__(cond)()) >= {"ShockChancePerHit", "Speed"}


def test_scored_applies_the_whatif_factor_only_while_reweighing():
    from types import SimpleNamespace

    from builder.search.state import Build

    objective = SimpleNamespace(uptime_factor=1.0, prepare=lambda s: None,
                                score=lambda s: s["DPS"] * objective.uptime_factor)
    build = SimpleNamespace(evals=0, objective=objective, added_stats=lambda: {}, tick=lambda: None, stats={},
                            _uptime_reweigh=True, uptime_whatif=lambda s: 1.5)
    scored = Build._scored(build, [{"DPS": 10.0}])
    assert scored[0][0] == pytest.approx(15.0) and objective.uptime_factor == 1.0
    build._uptime_reweigh = False
    assert Build._scored(build, [{"DPS": 10.0}])[0][0] == pytest.approx(10.0)


def test_lucky_thorns_gains_only_on_the_ranged_share():
    """R71-7: flat-valued Thorns ("equal to P% of maximum Life") roll nothing, so the gain is on the ranges' share."""
    texts = [DUSK, "10 to 30 Physical Thorns damage", "Gain Physical Thorns damage equal to 10% of maximum Life"]
    factor, how = models.thorns_lucky_factor(texts, (1.0, "test"), {"Life": 200.0})
    # ranges' mean 20, flat 20: half the base gains the 1/6
    assert factor == pytest.approx(1 + 0.5 / 6) and "Emergent Instinct" in how and "gain nothing" in how


def test_uptime_whatif_is_off_by_default(monkeypatch):
    from builder.search import state

    monkeypatch.delenv("POE2_UPTIME_WHATIF", raising=False)
    assert state.uptime_whatif_enabled() is False
    monkeypatch.setenv("POE2_UPTIME_WHATIF", "1")
    assert state.uptime_whatif_enabled() is True
