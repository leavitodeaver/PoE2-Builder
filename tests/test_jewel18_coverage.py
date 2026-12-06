"""(JEWEL18) Engine-free tests: Sacrifice of Loyalty's undead Power on RESEARCH94's R93-26 reading, His Grave Command's Bound
Undead counted as an Undead Minion (Normal in the headline, a Rare x5 row)."""
from builder.search import models

LINE = "You deal 1% more Damage per 2 total Power of your Undead Minions"


def _undead(limit, group=1):
    return models.Skill("Skeletal Warrior", group, summon={"persistent": True, "undead": True, "limit": limit,
                                                           "duration": 0})


def _bound(group=9):
    # (PoB's Tamed Companion frame: no CreatesUndeadMinion type, so no "undead" flag)
    return models.Skill(models.SOUL_CRYSTAL_GEM, group, summon={"persistent": True, "limit": 1, "duration": 0})


def test_bound_undead_counts_as_an_undead_minion_at_normal_power():
    skills = [_undead(3), _bound(9)]
    # without the Soul Crystal group named: 3 undead x Power 1 = 3: one whole step of 2 = +1%
    mods0, _ = models.sacrifice_of_loyalty_model([LINE], skills, None, {})
    assert mods0[0]["value"] == 1
    # with it: 4 x 1 = 4: +2%
    mods, notes = models.sacrifice_of_loyalty_model([LINE], skills, None, {}, {9})
    assert mods[0]["value"] == 2 and notes[0]["confidence"] == "LOW"
    basis = notes[0]["basis"]
    # the Rare row: 3 x 1 + 1 x 5 = 8: +4%
    assert "counted Rare (x5: Power 5) +4%" in basis and "R93-26" in basis
    assert "Power 0.5 each +1%" in basis and "Power 3 each +6%" in basis


def test_no_rare_row_without_a_bound_undead():
    mods, notes = models.sacrifice_of_loyalty_model([LINE], [_undead(7)], None, {}, set())
    assert mods[0]["value"] == 3 and "counted Rare" not in notes[0]["basis"]


def test_a_bound_undead_alone_is_counted():
    mods, notes = models.sacrifice_of_loyalty_model([LINE], [_bound(4)], None, {}, [4])
    # 1 x Power 1: no whole step of 2 (+0%); the Rare row 5: two steps (+2%)
    assert mods == [] and "+2%" in notes[0]["basis"]


def test_the_hook_passes_the_soul_crystal_groups():
    import inspect
    import builder.search.assumptions as assumptions
    src = inspect.getsource(assumptions.Assumptions.models)
    assert "sacrifice_of_loyalty_model(texts, found, main, stats, loyal_bound)" in src
    assert "models.soul_crystal_groups(build.groups())" in src


def test_offering_full_on_the_headline_revive_shows_the_own_base_row():
    # (POE2T0385's build: one Skeletal Cleric, its own reviveBase 12 s; Pain Offering 9.075 s) the 7.5 s headline revive
    # beats the spike: PoB's x1 stands, with a row for the skills' own 12 s base: 9.075 / 12 = 76%
    cleric = models.Skill("Skeletal Cleric Minion", 9, summon={"persistent": True, "limit": 1, "duration": 0,
                                                               "reviveBase": 12, "reviveSpeed": 1, "skeleton": True})
    mods, notes = models.offering_target_model([models.Skill("Pain Offering", 6), cleric], {6: []}, [],
                                               {"Pain Offering": 9.075})
    assert mods == [] and notes and notes[0]["value"] == "100%"
    assert "own 12 s revive, up 76%" in notes[0]["basis"]


ICE_SETS = [{"label": "Arrow", "TotalDPS": 300.0}, {"label": "Shards", "TotalDPS": 100.0}]


def test_ice_shot_scored_on_shards_counts_the_arrow_alone():
    mods, notes = models.ice_shot_shards_model("Ice Shot", "Shards", ICE_SETS)
    # PoB's 100 (a shard in place of the arrow) -> the arrow's 300: x3; row arrow + one shard: x4
    assert abs(mods[0]["value"] - 200.0) < 1e-9 and mods[0]["name"] == "DPS"
    assert notes[0]["value"] == "x3.000" and "x4.000" in notes[0]["basis"] and "R93-29" in notes[0]["basis"]


def test_ice_shot_on_the_arrow_set_is_pobs_with_a_row():
    mods, notes = models.ice_shot_shards_model("Ice Shot", "Arrow", ICE_SETS)
    assert mods == [] and notes[0]["value"] == "x1.000" and "x1.333" in notes[0]["basis"]


def test_ice_shot_model_only_for_ice_shot_and_its_entry():
    assert models.ice_shot_shards_model("Lightning Arrow", "Shards", ICE_SETS) == ([], [])
    assert models.ice_shot_shards_model("Ice Shot", "Shards", ICE_SETS, {models.ICE_SHOT_ENTRY}) == ([], [])


def test_ice_shot_entry_names_the_model():
    from pathlib import Path
    import yaml
    path = Path(__file__).resolve().parents[1] / "ledger" / "entries" / "gems-jewel18.yaml"
    entry = next(e for e in yaml.safe_load(path.read_text(encoding="utf-8")) if e["id"] == models.ICE_SHOT_ENTRY)
    assert entry["model"] == "ice_shot_shards_model" and hasattr(models, entry["model"])
    assert entry["stats"] == ["projectile_spread_radius"]
