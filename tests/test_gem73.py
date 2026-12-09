"""GEM73: GEM72's display-flag list checked against our models (pure tests, no PoB engine)."""
import pytest

from builder.search import models
from builder.search.models import Skill

GAS = Skill("Gas Grenade", 1, attack=True)
CLOUD = {"label": "Poison Cloud", "TotalDPS": 101.9, "PoisonDPS": 40.0, "PoisonStacksMax": 1, "PoisonStackPotential": 1}


def sets(cloud=CLOUD):
    return [{"label": "Impact", "TotalDPS": 18.6, "PoisonDPS": 0.0}, dict(cloud), {"label": "Explosion", "TotalDPS": 153.9}]


def test_gas_grenade_plain_part_is_the_impact_not_the_clouds_fake_hit():
    # (POE2T7224's numbers: Poison Cloud 101.9 as a Hit, Impact 18.6, Explosion 153.9)
    mods, notes = models.detonated_set_model(GAS, "Impact", sets(), 0.4, 0.0, "no Detonator", share=0.0)
    # (the Impact alone: x1, so no DPS line, not lifted to the cloud's 101.9)
    assert all(abs(m["value"]) < 1e-6 for m in mods if m["name"] == "DPS")
    assert "Impact" in notes[0]["set_shares"] and "Poison Cloud" not in notes[0]["set_shares"]
    added = [m for m in mods if m["name"] == "Added" + models.GAS_GRENADE_CLOUD_INPUT]
    assert len(added) == 1 and added[0]["value"] == pytest.approx(40.0 * 100)  # (one application, the whole fight)
    assert "no Hit" in notes[0]["basis"] and "added beside it" in notes[0]["basis"]
    name, one, held = notes[0]["poison_pool"]
    assert name == "AddedGasGrenadeCloud" and one == pytest.approx(40.0) and held == pytest.approx(1.0)
    assert models.poison_pool_label(name) == "Gas Grenade's cloud"


def test_gas_grenade_cloud_poison_applications_and_time_share(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 GEM77: 0.5's limit-based cap; 1.0's Necrotic cap: test_gem77)
    # three applications a cloud at a raised limit of 3: x3; half the fight used: x0.5
    cloud = dict(CLOUD, PoisonStacksMax=3, PoisonStackPotential=1 / 3)
    mods, _ = models.detonated_set_model(GAS, "Impact", sets(cloud), 0.4, 0.0, "", share=0.0, cloud=(3.0, 0.5))
    added = next(m for m in mods if m["name"] == "Added" + models.GAS_GRENADE_CLOUD_INPUT)
    assert added["value"] == pytest.approx(40.0 * 3 * 0.5 * 100)
    # at the default limit of 1, more applications don't stack (R60-12)
    mods, _ = models.detonated_set_model(GAS, "Impact", sets(), 0.4, 0.0, "", share=0.0, cloud=(3.0, 1.0))
    added = next(m for m in mods if m["name"] == "Added" + models.GAS_GRENADE_CLOUD_INPUT)
    assert added["value"] == pytest.approx(40.0 * 100)


def test_gas_grenade_cloud_scored_is_brought_down_to_its_real_hits():
    mods, notes = models.detonated_set_model(GAS, "Poison Cloud", sets(), 0.4, 0.0, "", share=0.5)
    dps = next(m for m in mods if m["name"] == "DPS")
    assert dps["value"] == pytest.approx(100 * ((18.6 + 153.9 * 0.5) / 101.9 - 1), abs=1e-3)
    assert not [m for m in mods if m["name"].startswith("Added")]  # (its own Poison is PoB's, not added again)
    assert notes[0]["poison_pool"][2] == 0.0


def test_gas_grenade_explosion_scored_with_detonations():
    mods, _ = models.detonated_set_model(GAS, "Explosion", sets(), 0.4, 0.0, "", share=0.5)
    dps = next(m for m in mods if m["name"] == "DPS")
    assert dps["value"] == pytest.approx(100 * ((18.6 + 153.9 * 0.5) / 153.9 - 1), abs=1e-3)


def test_other_detonated_skills_unchanged():
    # (Storm Lance has no no-hit plain set: its plain part is still the larger plain set)
    lance = Skill("Storm Lance", 1, attack=True)
    labels, det = models.DETONATED_SETS["Storm Lance"][0], models.DETONATED_SETS["Storm Lance"][1]
    rows = [{"label": labels[0], "TotalDPS": 50.0}, {"label": det, "TotalDPS": 80.0}]
    mods, notes = models.detonated_set_model(lance, labels[0], rows, 1.0, 0.0, "", share=0.0)
    assert "poison_pool" not in notes[0]
    assert not [m for m in mods if m["name"].startswith("Added")]


def test_lightning_spear_bolts_hit_only_other_enemies():
    # (GEM73, R95-11: the bolts fire at OTHER enemies; on a lone boss the spear's hit is the use's damage)
    sets = [{"label": "Spear", "TotalDPS": 100.0}, {"label": "Lightning Bolts", "TotalDPS": 160.0}]
    ls = Skill("Lightning Spear", 1, attack=True)
    mods, notes = models.lone_boss_set_model(ls, "Lightning Bolts", sets)
    assert mods[0]["name"] == "Damage" and mods[0]["value"] == pytest.approx(100 * (100.0 / 160.0 - 1), abs=0.01)
    assert notes[0]["entry"] == "model-gem73-lightning-spear-bolts"
    assert "other enemies" in notes[0]["basis"] and "R95-11" in notes[0]["basis"]
    assert models.lone_boss_set_model(ls, "Spear", sets) == ([], [])
    assert models.lone_boss_set_model(ls, "Lightning Bolts", sets, {"model-gem73-lightning-spear-bolts"}) == ([], [])
    # (Lightning Arrow's wording kept)
    la = Skill("Lightning Arrow", 1, attack=True)
    _, la_notes = models.lone_boss_set_model(la, "Beam", [{"label": "Projectile", "TotalDPS": 87.13},
                                                          {"label": "Beam", "TotalDPS": 92.75}])
    assert "R44-11" in la_notes[0]["basis"]


def test_molten_branches_take_the_shared_reach_share(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHBB5: 0.5 pinned; 1.0 lines 871 / 872 in test_r10_mechbb5)
    # (GEM73, A61-7: MECH-B's fissure_branch_reach share replaces the all-or-none `ranged` reading where given)
    makers = [("Volcanic Fissure", 0.25, 1.0, 12.0, 8.0, 1000.0, 1.0)]  # (3 casts lie at once)
    slams = [("Earthquake", 1.0)]
    every, _ = models.molten_aftershock_model(makers, slams, branches={"Volcanic Fissure": (2.0, 0.6)})
    part, notes = models.molten_aftershock_model(makers, slams, branches={"Volcanic Fissure": (2.0, 0.6)},
                                                 reach={"Volcanic Fissure": (0.25, "a test reach")})
    # 2 branches x 25% reach = 0.5 a Fissure: 3 x (1 + 0.5 x 0.6) x 1000
    assert models.added_total(part) == pytest.approx(3.0 * 1.3 * 1000.0)
    assert models.added_total(every) == pytest.approx(3.0 * 2.2 * 1000.0)  # (unchanged without `reach`)
    assert "a test reach" in notes[0]["basis"]
    none, notes = models.molten_aftershock_model(makers, slams, branches={"Volcanic Fissure": (2.0, 0.6)},
                                                 reach={"Volcanic Fissure": (0.0, "none reach")}, ranged=False)
    assert models.added_total(none) == pytest.approx(3.0 * 1000.0)
    assert "no branch reaches the boss: none reach" in notes[0]["basis"]
    # `reach` wins over `ranged` for its maker
    full, _ = models.molten_aftershock_model(makers, slams, branches={"Volcanic Fissure": (2.0, 0.6)},
                                             reach={"Volcanic Fissure": (1.0, "all")}, ranged=True)
    assert models.added_total(full) == pytest.approx(3.0 * 2.2 * 1000.0)
