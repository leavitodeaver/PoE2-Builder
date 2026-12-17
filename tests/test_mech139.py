"""MECH139: Vivid Stampede's Stag readers in conditions read the landings that reach the boss from the round's note
(MECHB110's 1d738e54, R92-8), on both the old note (no "landings": all 4) and the new."""
import pytest
from builder.search import conditions as c, models


@pytest.fixture(autouse=True)
def _no_animation_lengths(monkeypatch):
    """(COV84) spectre_stat_mods also returns models.spectre_animation_mods' Speed MORE and notes; these tests count
    the other spectre models' own, so the animation table is empty here (tests/test_cov84.py tests it)."""
    monkeypatch.setattr(models, "anim_lengths", lambda path=None: {"monsters": {}, "missing": {}})

GROUPS = [{"index": 1, "gems": [{"name": "Fireball"}]}, {"index": 4, "gems": [{"name": models.VIVID_STAMPEDE}]}]
OLD_NOTE = {"label": f"{models.VIVID_STAMPEDE}: 0.100 Stags a second, 4 landings each*", "value": "0.400 hits/s",
            "entry": models.VIVID_ENTRY}
NEW_NOTE = {"label": f"{models.VIVID_STAMPEDE}: 0.100 Stags a second, 2 landings each on the boss*",
            "value": "0.200 hits/s", "entry": models.VIVID_ENTRY, "stags": 0.1, "landings": 2}


def stag_row(speed):
    return {"name": models.VIVID_STAMPEDE, "speed": speed, "triggered": True, "HitChance": 100.0,
            "ShockChancePerHit": 50.0, "ShockEffectMod": 1.0, "ShockDuration": 4.0}


def test_the_note_is_found_among_the_rounds_notes():
    other = {"label": "Something else*", "entry": "x"}
    assert c.vivid_note([other, NEW_NOTE]) is NEW_NOTE
    assert c.vivid_note([other]) is None and c.vivid_note([]) is None


def test_reach_reads_the_note_and_falls_back_to_all_four():
    assert c.vivid_reach(None) == (4, [0, 1, 2, 3], "")
    assert c.vivid_reach(OLD_NOTE) == (4, [0, 1, 2, 3], "")  # (the old note: no "landings")
    count, leaps, how = c.vivid_reach(NEW_NOTE)
    assert (count, leaps) == (2, [0, 1]) and "LOW" in how  # (which leaps not said: the first, the lower reading)
    assert c.vivid_reach({**NEW_NOTE, "reach": [3, 4]})[:2] == (2, [2, 3])
    assert c.vivid_reach({**NEW_NOTE, "landings": 0})[:2] == (0, [])
    # the trigger rate is Stags x the landings counted: Stags back out of it
    assert c.vivid_stags(0.4, OLD_NOTE)[0] == pytest.approx(0.1)
    assert c.vivid_stags(0.2, NEW_NOTE)[0] == pytest.approx(0.1)
    assert c.vivid_stags(0.0, {**NEW_NOTE, "landings": 0})[0] == 0.0


def test_side_stag_shocks_count_stags_from_the_landings_that_reach():
    # old note: rate 0.4 landings/s = 0.1 Stags, 4 landings at 50%: 1 - 0.5^4 a Stag
    old = c.shock_others({4: stag_row(0.4)}, GROUPS, {models.VIVID_STAMPEDE}, 1, vivid=OLD_NOTE)[0]
    assert old[0][1] == pytest.approx(0.1) and old[0][2] == pytest.approx(1 - 0.5 ** 4)
    assert c.shock_others({4: stag_row(0.4)}, GROUPS, {models.VIVID_STAMPEDE}, 1)[0] == old  # (no note: the same)
    # new note: rate 0.2 = 0.1 Stags x 2 landings that reach: the same Stags (was 0.05 read as 4 a Stag), 1 - 0.5^2
    new, _, how = c.shock_others({4: stag_row(0.2)}, GROUPS, {models.VIVID_STAMPEDE}, 1, vivid=NEW_NOTE)
    assert new[0][1] == pytest.approx(0.1) and new[0][2] == pytest.approx(0.75)
    assert "2 landings at" in how and "reach the boss" in how


def test_the_morrigans_per_leap_shock_reads_only_the_leaps_that_reach():
    line = ["Stags have 20% more Shock Magnitude per leap"]
    assert c.stag_shock_scale(line)[0] == pytest.approx(1.6)  # (all 4: unchanged)
    assert c.stag_shock_scale(line, 1.0, 0.0, [0, 1])[0] == pytest.approx(1.2)  # (the first two)
    assert c.stag_shock_scale(line, 1.0, 0.0, [2, 3])[0] == pytest.approx(1.6)  # (the far two)
    assert c.stag_shock_scale(line, 1.0, 0.0, []) == (1.0, "")
    assert c.stag_shock_spread(1.0, 2) == pytest.approx(0.5) and c.stag_shock_spread(1.0) == pytest.approx(1.5)


def test_stag_ignites_count_one_burst_a_stag_over_the_landings_that_reach():
    others = [(models.VIVID_STAMPEDE, 0.4, 0.5, 4.0)]
    # no note / the old note: models.stag_burst's reading, unchanged
    stags, each, spread = models.stag_burst(0.4, 0.5)
    assert c.ignite_events(others) == [pytest.approx((stags, each, 4.0 + spread))]
    assert c.ignite_events(others, OLD_NOTE) == c.ignite_events(others)
    got = c.ignite_events([(models.VIVID_STAMPEDE, 0.2, 0.5, 4.0)], NEW_NOTE)[0]
    assert got[0] == pytest.approx(0.1) and got[1] == pytest.approx(0.75)
    # through ailment_uptime: the note rides on stats["_vivid"]
    stats = {"Speed": 0.0, "_ailment_others": {"Ignite": [(models.VIVID_STAMPEDE, 0.2, 0.5, 4.0)]}}
    assert c.ailment_uptime({**stats, "_vivid": NEW_NOTE}, "Ignite") > c.ailment_uptime(stats, "Ignite")


def test_a_stags_shocked_ground_counts_stags_from_the_note():
    stats = {"Speed": 0.25, "_sg_skill": (models.VIVID_STAMPEDE, 2000)}
    old = c.shocked_ground(stats, [])[0]  # (no note: 4 landings a Stag, as before)
    assert old > 0 and c.shocked_ground({**stats, "_vivid": OLD_NOTE}, [])[0] == pytest.approx(old)
    # the new note: 0.125 landings/s at 2 a Stag = 0.0625 Stags, the same ground as the old 0.25 at 4
    new, how = c.shocked_ground({**stats, "Speed": 0.125, "_vivid": NEW_NOTE}, [])
    assert new == pytest.approx(old) and "2 landings counted" in how


# ---- spectre / Tamed Companion skill stats PoB reads none of (models.SPECTRE_STATS' note) ----
HARPOONER = "Metadata/Monsters/KelpDreg/KelpDregCrossbowSniper"
CRAB = "Metadata/Monsters/QuillCrab/QuillCrab"
SERPENT = "Metadata/Monsters/SerpentClanMonster/SerpentClan1"
HYENA = "Metadata/Monsters/HyenaMonster/HyenaCentaurSpear"


def spectre_group(index, mid, skill=None, gem="SummonSpectrePlayer", enabled=True):
    entry = {"id": gem, "name": "Summon Spectre", "minion": mid}
    if skill is not None:
        entry["minionSkill"] = skill
    return {"index": index, "enabled": enabled, "skills": [entry]}


def test_spectre_stats_are_read_from_pobs_spectre_skills():
    stats = models.spectre_skill_stats()
    assert stats["MASKelpDregCrossbow"] == {models.SPECTRE_POISON_STAT: 20.0}
    assert stats["MPWKelpDregPuncture"] == {models.SPECTRE_POISON_STAT: 100.0}
    assert stats["QuillCrabSpikeBurst"][models.SPECTRE_FAR_STAT] == 20.0
    assert stats["HyenaCentaurMeleeStab"][models.SPECTRE_MAIM_STAT] == 30.0
    skills, reach = models.monster_skill_lists()[HARPOONER]
    assert skills == ["MASKelpDregCrossbow", "MPWKelpDregPuncture"] and reach == pytest.approx(5.5)
    sample = 'skills["X"] = {\n\tconstantStats = {\n\t\t{ "voll_slam_damage_+%_final_at_centre", 40 },\n\t},\n}\n'
    assert models.spectre_skill_stats(sample) == {"X": {models.SPECTRE_VOLL_STAT: 40.0}}


def test_the_chosen_skill_decides_and_unset_is_the_first():
    groups = [spectre_group(1, HARPOONER), spectre_group(2, HARPOONER, 2), spectre_group(3, HARPOONER, 2, enabled=False),
              spectre_group(4, HARPOONER, 2, gem="SomethingElse"), spectre_group(5, "no such monster", 1)]
    got = models.spectre_groups(groups)
    assert [(g[0], g[3]) for g in got] == [(1, "MASKelpDregCrossbow"), (2, "MPWKelpDregPuncture")]


def test_a_spectres_poison_chance_and_slam_centre_go_on_its_groups_minion():
    mods, notes = models.spectre_stat_mods([spectre_group(2, HARPOONER, 2), spectre_group(3, SERPENT, 2)])
    poison = [m for m in mods if m["name"] == "PoisonChance"]
    assert poison == [{**models.raw_mod("PoisonChance", "BASE", 100.0, tag=models.SPECTRE_ENTRY, minion=True),
                       "group": 2}]
    slam = [m for m in mods if m["name"] == "Damage"]
    assert len(slam) == 1 and slam[0]["value"] == 50.0 and slam[0]["group"] == 3 and slam[0]["minion"]
    assert any("area mean" in r for n in notes for r in n.get("rows", []))
    assert models.spectre_stat_mods([spectre_group(2, HARPOONER, 2)], {models.SPECTRE_ENTRY}) == ([], [])


def test_reverse_point_blank_follows_the_far_shot_ramp_at_the_monsters_attack_range():
    assert models.spectre_far_factor(0.5) == 1.0 and models.spectre_far_factor(3.0) == 0.0
    assert models.spectre_far_factor(1.75) == pytest.approx(0.5)
    mods, notes = models.spectre_stat_mods([spectre_group(1, CRAB, 2)], {models.SPECTRE_SPREAD_ENTRY})  # (COV77's own)
    assert mods == [] and "0.0% less at its 4 m attack range" in notes[0]["basis"]  # (the crab fights from 4 m)
    assert notes[0]["rows"] == ["closing to melee on the boss: 10% less (R94-5's row; the full 20% would be an UNDERCOUNT: the data gives no distance)"]  # (MECH141: R94-5)


def test_a_spectres_own_maim_sets_the_maimed_share():
    spectres = models.spectre_groups([spectre_group(4, HYENA, 1)])
    rows = {(4, "minions"): {"speed": 1.0, "HitChance": 100.0}}
    up, how = c.spectre_maim_share(spectres, rows)
    assert up == pytest.approx(1 - c.periodic_absent(0.3, 4.0)) and "30% a hit" in how
    assert c.spectre_maim_share(spectres, {})[0] == 0.0  # (no side minion row: no hits)
    assert c.spectre_maim_share(models.spectre_groups([spectre_group(4, HARPOONER, 1)]), rows) is None
    both = c.combine_maim((0.5, "support"), (0.5, "spectre"))
    assert both[0] == pytest.approx(0.75) and c.combine_maim(None, (0.2, "x")) == (0.2, "x")


def test_batch_3_bleed_gain_as_fire_and_stun_buildup_go_on_the_minion():
    stats = models.spectre_skill_stats()
    # (FIXUP9: STALE: Kelp Dreg's crossbow bleed chance is the data in force's: PoB 0.5 vendor Data/Skills/spectre.lua
    # 7971 holds 20, the 1.0.0c overlay data/pob-data-1_0/game-27464856 Data/Skills/spectre.lua 7935 holds 50)
    from builder.pob import data10
    bleed = 50.0 if data10.active() else 20.0
    assert stats["MASKelpDregCrossbowPhys"] == {models.SPECTRE_BLEED_STAT: bleed}
    assert stats["MPSBoneRabbleBurningArrow"] == {models.SPECTRE_FIRE_STAT: 30.0}
    # (FIXUP9: STALE: the headbutt's stun stat is 0.5's hit_damage_stun_multiplier_+% 100 (vendor spectre.lua, no PoB
    # statMap: ours to read); the overlay's is active_skill_hit_damage_stun_multiplier_+%_final 100, which PoB's own
    # SkillStatMap.lua 1676 maps (EnemyHeavyStunBuildup MORE): PoB's there, not read again)
    rows = [("MASKelpDregCrossbowPhys", "BleedChance", "BASE", bleed),
            ("MPSBoneRabbleBurningArrow", "PhysicalDamageGainAsFire", "BASE", 30.0)]
    if data10.active():
        assert models.SPECTRE_STUN_STAT not in stats["GAGoblinArenaBeastHeadbutt"]
    else:
        assert stats["GAGoblinArenaBeastHeadbutt"][models.SPECTRE_STUN_STAT] == 100.0
        rows.append(("GAGoblinArenaBeastHeadbutt", "EnemyHeavyStunBuildup", "INC", 100.0))
    owners = {sid: mid for mid, (skills, _) in models.monster_skill_lists().items() for sid in skills}
    for sid, name, kind, value in rows:
        mid = owners[sid]
        at = models.monster_skill_lists()[mid][0].index(sid) + 1
        mods, notes = models.spectre_stat_mods([spectre_group(7, mid, at)])
        assert {**models.raw_mod(name, kind, value, tag=models.SPECTRE_ENTRY, minion=True), "group": 7} in mods, sid
        assert sid in notes[0]["label"]


RIBRATTLE = "Metadata/Monsters/PitifulFabrications/Canopy/PitifulFabrication02"


def test_a_spectres_temporal_chains_carries_its_expiry_and_slow_onto_the_boss():
    stats = models.spectre_skill_stats()
    assert stats["AzmeriFabricationTemporalChains"] == {
        "base_skill_debuff_action_speed_+%_final_to_inflict": -30.0,
        "base_temporal_chains_other_buff_time_passed_+%_to_apply": -38.0}
    assert "AzmeriFabricationTemporalChains" in models.monster_skill_lists()[RIBRATTLE][0]
    # whichever skill is chosen (a curse acts all fight), once for two such spectres (curses don't stack)
    mods, notes = models.spectre_stat_mods([spectre_group(1, RIBRATTLE, 1), spectre_group(2, RIBRATTLE, 1)])
    half = models.bosses.UNIQUE_CURSE_EFFECT
    assert models.raw_mod("BuffExpireFaster", "MORE", -38 * half, tag=models.SPECTRE_ENTRY, enemy=True) in mods
    assert models.raw_mod("TemporalChainsActionSpeed", "INC", -30 * half, tag=models.SPECTRE_ENTRY,
                          enemy=True) in mods
    assert len(mods) == 2 and all("no Unique penalty" in n["rows"][0] for n in notes)
    # a stat the skill's own statMap maps is PoB's: not read
    sample = ('skills["T"] = {\n\tstatMap = {\n\t\t["base_temporal_chains_other_buff_time_passed_+%_to_apply"] = {\n'
              '\t\t},\n\t},\n\tconstantStats = {\n\t\t{ "base_temporal_chains_other_buff_time_passed_+%_to_apply", -25 },'
              '\n\t},\n}\n')
    assert models.spectre_skill_stats(sample) == {"T": {}}
