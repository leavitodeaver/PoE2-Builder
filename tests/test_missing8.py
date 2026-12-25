"""MISSING8: the rows its lane took from MISSING_LIST.md (U100, U101 and on). Pure: the models' own arithmetic, no PoB."""
from __future__ import annotations

import pytest

from types import SimpleNamespace

from builder.search import bosses, missing8 as m8, models, objective, recovery


# --- U100: Energy Shield recovery, never more than what leaves the pool ------------------------------------------------
def shielded(shield=40.0, hit=1500.0, every=2.0, **more):
    return {"Life": 5000.0, "EnergyShield": shield, "Mana": 500.0, "LifeRegenRecovery": 200.0, "_boss": "pinnacle",
            "enemySkillTime": every, **{f"{t}TakenHit": hit for t in objective.RECOVERY_DAMAGE_TYPES}, **more}


@pytest.mark.parametrize("field", ["EnergyShieldRegenRecovery", "EnergyShieldLeechRate", "EnergyShieldOnEventRecovery"])
def test_a_small_energy_shield_takes_in_what_the_hits_took_off_it(field):
    read = objective.boss_recovery(shielded(**{field: 2500.0}))
    assert read["parts"]["EnergyShield"] == pytest.approx(read["hits"] * 40.0)  # (was 2,500 a second)
    large = objective.boss_recovery(shielded(shield=6000.0, **{field: 500.0}))
    assert large["parts"]["EnergyShield"] == pytest.approx(500.0)  # (a pool larger than the hits: as before)


def test_recharge_shares_the_same_room():
    stats = shielded(EnergyShieldRegenRecovery=5.0, EnergyShieldRecharge=1e6, EnergyShieldRechargeDelay=0.01)
    parts = objective.boss_recovery(stats)["parts"]
    hits = objective.boss_recovery(stats)["hits"]
    assert parts["EnergyShield"] + parts["Energy Shield recharge"] == pytest.approx(hits * 40.0)


def test_a_full_energy_shield_lets_the_rest_of_the_hit_through():
    spill = recovery.past_energy_shield(shielded(EnergyShieldRegenRecovery=2500.0))[1]
    taken, hits, _ = objective.boss_taken(shielded())
    assert spill == pytest.approx(sum(taken.values()) - hits * 40.0)  # (was 0: all of each hit read as refilled)


def test_a_small_pool_is_full_again_sooner():
    share = recovery.full_es_share(shielded(EnergyShieldRegenRecovery=200.0))[0]
    hits = objective.boss_recovery(shielded())["hits"]
    assert share == pytest.approx(1 - hits * 40.0 / 200.0)  # (was 0: a hit's whole 1,500 waited to be refilled)


def test_without_the_pool_in_the_stats_nothing_is_cut():
    stats = {k: v for k, v in shielded(EnergyShieldRegenRecovery=300.0).items() if k != "EnergyShield"}
    assert objective.boss_recovery(stats)["parts"]["EnergyShield"] == pytest.approx(300.0)


def test_a_steady_energy_shield_loss_is_still_refilled():
    lost = {"EnergyShieldRegenRecovery": -50.0, "EnergyShieldLeechRate": 100.0}
    assert objective.self_drain(shielded(shield=1000.0, **lost))[0] == 0.0
    assert objective.self_drain(shielded(shield=1000.0, EnergyShieldRegenRecovery=-50.0, LifeRegenRecovery=0.0))[0] == 1.0


# --- U101: Life sacrificed without a Life cost ------------------------------------------------------------------------
def test_life_sacrificed_past_what_comes_back_is_the_builds_own_loss():
    assert objective.self_drain(shielded())[0] == 0.0
    assert objective.self_drain(shielded(LifeSacrificed=-150.0))[0] == 0.0  # (200 a second comes back)
    drain, reading = objective.self_drain(shielded(LifeSacrificed=-2500.0))
    assert drain == pytest.approx(2300.0 / 2500.0) and reading["on_life"] == pytest.approx(2500.0)


# --- section 1: the damage over time of a Vortex / Tornado lying on the boss (U32's other half) -------------------------
@pytest.fixture
def standing(monkeypatch):
    monkeypatch.setattr(bosses, "stay_share", lambda *a, **k: (1.0, "stands still"))
    monkeypatch.setattr(bosses, "hit_radius", lambda *a, **k: (1.0, "1 m"))


def test_more_vortices_make_it_likelier_that_one_lies_there_never_more_than_one():
    assert m8.lies_on(2.0, 4.0, 1) == pytest.approx(0.25)
    assert m8.lies_on(2.0, 4.0, 8) == pytest.approx(1 - 0.75 ** 8)
    assert m8.lies_on(9.0, 4.0, 1) == 1.0 and m8.lies_on(1.0, 0.0, 1) == 1.0


def test_a_vortex_lasts_until_the_next_use_or_its_projectiles():
    share, life, _ = m8.burn_share(0.125, 15.0, 8, 4.0, 2.0)
    assert life == pytest.approx(8.0) and share == pytest.approx(1 - 0.75 ** 8)
    share, life, _ = m8.burn_share(1 / 30, 15.0, 8, 4.0, 2.0)
    assert life == 15.0 and share == pytest.approx((1 - 0.75 ** 8) / 2)
    used, life, _ = m8.burn_share(0.125, 15.0, 8, 4.0, 2.0, shots=12.0, copies=3)  # (24 projectiles: gone in 2 s of 8)
    assert life == pytest.approx(2.0)
    assert used == pytest.approx(0.25 * sum(1 - 0.75 ** n for n in range(1, 9)) / 8)
    assert m8.burn_share(0.0, 15.0, 8, 4.0, 2.0)[0] == 0.0


def burning_build(chosen="Impact", full=True, own=False, gem=None, side_uses=0.125, name="Blazing Vortex", dot=1000.0):
    groups = [{"index": 1, "enabled": True, "fullDPS": True, "skills": [{"name": name if own else "Main"}]}]
    if not own:
        groups.append({"index": 2, "enabled": True, "fullDPS": full, "skills": [{"name": name}]})
    calls = {"activeSkills": {"skills": [{"name": name, "levelStats": {models.TORNADO_HITS_STAT: 3}}]},
             "setRates": {"chosen": chosen, "sets": [{"label": "Impact"}, {"label": "Tornado", "TotalDot": dot, "Duration": 15.0,
                                                                          "AreaOfEffectRadius": 10}]}}
    build = SimpleNamespace(call=lambda what, **kw: calls[what], groups=lambda: groups, objective=SimpleNamespace(full=True),
                            ctx=SimpleNamespace(request=None, gems={"Main": gem or {}}))
    return SimpleNamespace(build=build, _side_rows=lambda index, pick: [({"name": name, "duration": 15.0}, side_uses, "cooldown")])


def main_of(name="Main", attack=False):
    return models.Skill.of({"name": name, "attack": attack, "group": 1})


def added(mods):
    return sum(m["args"]["fixed"] for m in mods) if mods else 0.0


def test_a_side_blazing_vortex_burns_the_boss_once(standing):
    whole = 1000.0 * (1 - 0.75 ** 8)
    mods, (note,) = m8.vortex_burn(burning_build(), main_of(), {"Speed": 2.0})
    assert added(mods) == pytest.approx(whole)  # (was 0 on the Impact set; not 8,000)
    assert note["entry"] == m8.VORTEX_BURN_ENTRY
    mods, _ = m8.vortex_burn(burning_build("Tornado"), main_of(), {"Speed": 2.0})
    assert added(mods) == pytest.approx(whole - 1000.0)  # (was 1,000, whole: the part no Vortex lies there goes)


def test_an_unused_vortex_adds_nothing(standing):
    assert m8.vortex_burn(burning_build(full=False), main_of(), {"Speed": 2.0}) == ([], [])
    assert added(m8.vortex_burn(burning_build(full=False), main_of(), {"Speed": 2.0}, ["Blazing Vortex"])[0]) > 0
    assert added(m8.vortex_burn(burning_build(side_uses=0.0), main_of(), {"Speed": 2.0})[0]) == 0
    assert added(m8.vortex_burn(burning_build("Tornado", side_uses=0.0), main_of(), {"Speed": 2.0})[0]) == -1000.0


def test_the_main_skills_own_vortices(standing):
    stats = {"Speed": 0.05}
    mods, _ = m8.vortex_burn(burning_build("Tornado", own=True), main_of("Blazing Vortex", True), stats)
    assert added(mods) == pytest.approx(1000 * 0.75 * (1 - 0.75 ** 8) - 750)  # (0.05 x 15 s: PoB's part stood at 75%)


def test_arrows_use_the_vortices_up(standing):
    bow = {"skillTypes": ["Attack", "Projectile"], "weaponTypes": ["Bow"]}
    fed = added(m8.vortex_burn(burning_build(gem=bow), main_of(attack=True), {"Speed": 2.0, "ProjectileCount": 6})[0])
    assert fed == pytest.approx(1000 * m8.burn_share(0.125, 15, 8, 4.0, 2.0, 12.0, 3)[0])
    assert 0 < fed < added(m8.vortex_burn(burning_build(gem=bow), main_of(), {"Speed": 2.0, "ProjectileCount": 6})[0])


def test_a_tornado_lands_on_the_boss_it_is_shot_at(standing):
    mods, (note,) = m8.vortex_burn(burning_build(name="Tornado Shot", side_uses=1 / 15), main_of(), {"Speed": 2.0})
    assert added(mods) == pytest.approx(1000.0) and "Physical" in note["play"]
