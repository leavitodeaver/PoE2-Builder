"""MECHD15: the coverage slice "defence / recovery / speed" gem stats (pure: no PoB engine)."""
import pytest

from builder.ledger import coverage
from builder.search import bosses, models


def test_raise_shield_bash_light_stuns_one_telegraphed_hit_in_reach():
    rate, how = models.bash_light_stuns({"Raise Shield"}, [], False, 15.0)
    assert rate == pytest.approx(1 / models.PARRY_EVERY) and "always Light Stuns" in how


def test_raise_shield_out_of_reach_and_granted_by_text():
    rate, how = models.bash_light_stuns(set(), ["Grants Skill: Level 20 Raise Shield"], True, 50.0)
    assert rate == 0.0 and "beyond its bash" in how
    rate, _ = models.bash_light_stuns(set(), ["Grants Skill: Level 20 Raise Shield", "+3 metres to Melee Strike Range"],
                                      True, 50.0)
    assert rate == pytest.approx(0.2)


def test_parry_needs_an_attack_main_and_one_bash_per_hit_whatever_the_carriers():
    assert models.bash_light_stuns({"Parry"}, [], False, 15.0)[0] == 0.0
    assert models.bash_light_stuns({"Parry", "Raise Shield"}, [], True, 15.0)[0] == pytest.approx(0.2)


def test_cannot_stun_and_no_carrier_give_none():
    assert models.bash_light_stuns({"Parry"}, [], True, 15.0, cannot_stun=True)[0] == 0.0
    assert models.bash_light_stuns({"Fireball"}, [], True, 15.0) == (0.0, "")


def test_bash_stuns_join_the_boss_light_stun_stop():
    stats = {"Speed": 1.0, "PhysicalHitAverage": 0.0, "HitChance": 100.0}
    before = bosses._stop_parts(stats, ("Light Stun",))
    after = bosses._stop_parts({**stats, bosses.BASH_STUN_INPUT: (0.2, "Raise Shield")}, ("Light Stun",))
    assert before == []
    assert after and after[0][0] == "Light Stun"
    assert after[0][1] == pytest.approx(0.2 * bosses.light_stun_seconds(stats)[0])
    assert "from Raise Shield" in after[0][2]


def _reload_skill():
    return models.Skill(name="Galvanic Shards", group=1)


@pytest.fixture
def stunning(monkeypatch):
    monkeypatch.setattr(models, "heavy_stun_rate", lambda s: (0.1, "toy"))
    monkeypatch.setattr(models, "own_stun_per_hit", lambda s: 1.0)
    monkeypatch.setattr(models, "stun_uncold", lambda s: 1.0)
    monkeypatch.setattr(models, "hits_per_second", lambda s: 1.0)
    monkeypatch.setattr(models, "thorns_fill", lambda s, a: 0.0)
    monkeypatch.setattr(models, "others_fill", lambda s, a: 1.0)  # half the bar from other groups


def test_heavy_stun_reload_saves_half_a_reload_per_own_heavy_stun(stunning):
    skill = _reload_skill()
    stats = {"Speed": 2.0, "FiringRate": 4.0, "EffectiveBoltCount": 4.0, "EffectiveReloadTime": 1.0}
    more, why, play = models.heavy_stun_reload_share(skill, stats, skill)
    saved = 0.1 * 0.5 * 1.0 / 2  # 0.1 Heavy Stuns/s, half of them the main skill's, half a 1 s reload each
    assert more == pytest.approx((1 / (1 - saved) - 1) * 100)
    assert "50% of the bar" in why


def test_heavy_stun_reload_none_off_main_or_without_ammo(stunning):
    skill = _reload_skill()
    other = models.Skill(name="Fireball", group=2)
    stats = {"Speed": 2.0, "FiringRate": 4.0, "EffectiveBoltCount": 4.0, "EffectiveReloadTime": 1.0}
    assert models.heavy_stun_reload_share(skill, stats, other)[0] == 0.0
    assert models.heavy_stun_reload_share(skill, {**stats, "ChanceToNotConsumeAmmo": 100}, skill)[0] == 0.0
    assert models.heavy_stun_reload_share(skill, {**stats, "EffectiveReloadTime": 0}, skill)[0] == 0.0


def test_heavy_stun_reload_registered():
    assert models.SHARES["heavy_stun_reload"] is models.heavy_stun_reload_share


@pytest.mark.parametrize("stat, skill", [
    ("always_light_stun", "Raise Shield"),
    ("always_light_stun", "Parry"),
    ("active_block_cannot_be_stunned", "Shield Charge"),
    ("base_skill_buff_additional_maximum_all_elemental_resistances_%_to_apply", "Dread Banner"),
    ("base_skill_buff_ailment_threshold_+%_final_to_apply", "Dread Banner"),
    ("raise_shield_base_retaliation_duration_ms", "Raise Shield"),
    ("life_leech_from_source_not_removed_at_full_life", "Life Leech III"),
    ("storm_begin_slowing_down_when_at_X_units_from_target", "Chayula's Will"),
    ("storm_end_slowing_down_when_at_X_units_from_target", "Chayula's Will"),
    ("storm_min_slow_down_%_when_close_to_target", "Chayula's Will"),
])
def test_mechd15_model_entries_cover_their_stats(stat, skill):
    found = coverage.stat_covered(coverage.stat_entries(), stat, skill)
    assert found is not None and found[0] == "model"


def test_heavy_stun_reload_entry_is_a_share_gem_stat():
    entry = coverage.gem_stat_pattern_entry("crossbow_reload_on_heavy_stun", "Auto Reload")
    assert entry is not None and entry.raw["share"] == "heavy_stun_reload"


def test_heavy_stun_reload_reaches_gem_stat_model(stunning):
    skill = models.Skill(name="Galvanic Shards", group=1, support_stats={"crossbow_reload_on_heavy_stun": 1.0})
    stats = {"Speed": 2.0, "FiringRate": 4.0, "EffectiveBoltCount": 4.0, "EffectiveReloadTime": 1.0}
    mods, notes = models.gem_stat_model([skill], stats=stats, main=skill)
    mine = [m for m in mods if m.get("entry") == "support-mechd15-heavy-stun-reload"]
    assert mine and mine[0]["skill"] == "Galvanic Shards"
    assert any("more Attack Speed" in n["basis"] for n in notes if n.get("entry") == "support-mechd15-heavy-stun-reload")


def test_shield_charge_reads_as_unstunnable():
    assert models.ACTIVE_BLOCK_UNSTUNNABLE_STAT == "active_block_cannot_be_stunned"
    lost, how, rows = models.action_light_stun_lost({"StunThreshold": 1.0}, 0.0, 0.5, lambda s: 0.1, immune=True)
    assert lost == 0.05 and "can't be Stunned" in how


def test_dread_banner_aura_lines_under_banner_planted():
    mods, notes = models.dread_banner_mods({models.DREAD_MAX_RES_STAT: 4, models.DREAD_AILMENT_STAT: 60})
    assert [m["line"] for m in mods] == ["+1% to all Maximum Elemental Resistances", "1% more Elemental Ailment Threshold"]
    assert [m["scale"] for m in mods] == [4, 60]
    assert all(m["when"] == [{"pob": "BannerPlanted"}] for m in mods) and notes
    assert models.dread_banner_mods({}) == ([], [])


def test_untouchable_quarters_of_attack_time_at_main_share():
    skill = models.Skill(name="Rolling Slam", group=1)
    factor, why, _ = models.untouchable_share(skill, {"Speed": 1.0, "_main_share": 0.5}, skill)
    assert factor == pytest.approx(4 * 0.5)
    factor, _, _ = models.untouchable_share(skill, {"Speed": 1.5}, skill)  # 0.667 s: 2 whole quarters, all fight
    assert factor == 2
    assert models.untouchable_share(skill, {"Speed": 1.0}, models.Skill(name="Other", group=2))[0] == 0.0
    assert models.SHARES["untouchable"] is models.untouchable_share


def test_untouchable_reaches_gem_stat_model():
    skill = models.Skill(name="Rolling Slam", group=1,
                         support_stats={"evasion_+%_while_performing_action_per_250_ms_attack_time": 25.0})
    mods, notes = models.gem_stat_model([skill], stats={"Speed": 1.0, "_main_share": 1.0}, main=skill)
    mine = [m for m in mods if m.get("entry") == "support-mechd15-untouchable-evasion"]
    assert mine and mine[0]["scale"] == pytest.approx(100.0) and mine[0].get("skill") is None


def test_remnant_delay_entry_adds_nothing():
    entry = coverage.gem_stat_pattern_entry("remnant_delay_X_ms", "Remnant Potency II")
    assert entry is not None and not entry.replace


def test_khatal_stacks_from_collected_remnants():
    mods, notes = models.khatal_mods(0.3, "Frost Bomb")
    assert mods[0]["line"] == "1% increased Cooldown Recovery Rate" and mods[0]["scale"] == pytest.approx(15.0)
    mods, _ = models.khatal_mods(2.0, "x")
    assert mods[0]["scale"] == pytest.approx(40.0)  # capped at 8 stacks
    mods, notes = models.khatal_mods(0.0, "")
    assert mods == [] and notes[0]["value"] == "0"


def test_khatal_entry_covers_its_stat():
    found = coverage.stat_covered(coverage.stat_entries(), "support_lineage_remnants_grant_cdr_buff_on_collection",
                                  "Khatal's Rejuvenation")
    assert found is not None and found[0] == "model"
