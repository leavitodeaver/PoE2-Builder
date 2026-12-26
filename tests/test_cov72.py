"""COV72 (5 Dec 2026): COVU4's new template sources in the coverage audit (the manager's approval 17:32, all six), the
like-for-like benchmark, and SEARCHB21's joined unique lines. Engine-free: the audit reads the dumped coverage.json."""

import pytest

from builder.ledger import coverage


def test_minion_and_spectre_skill_ids_come_from_pobs_minion_files():
    ids = coverage.minion_skill_ids()
    assert ids.get("ArcSkeletonMageMinion") == "minion skill"  # a player's Skeletal Arsonist / Mage minion (Minions.lua)
    assert "spectre skill" in ids.values()  # Spectres.lua: the monsters players bind or tame


def test_pobs_alternate_quality_stats_and_their_stat_map_are_read_from_its_skill_files():
    assert coverage.pob_alt_quality_stats("ArcPlayer") == ["active_skill_projectile_damage_+%_final_for_each_remaining_chain"]
    assert coverage.pob_stat_map_names("number_of_chains", "ArcPlayer") == (["ChainCountMax"], [])
    assert coverage.pob_stat_map_names("no_such_stat_cov72", "ArcPlayer") is None


@pytest.mark.usefixtures("old_tree")
def test_class_switch_options_are_the_switchable_nodes_lines_only():
    options = coverage.class_switch_options()
    # COVU4's count (scratch/covu4/options.py): 95 lines; attribute nodes' +5 choices left out. (TRAIN 172: COV77 4a275b8ed
    # adds the ascendancy nodes' options, kind "ascendancy", the Abyssal Lich's among them)
    assert len([o for o in options if o[3] != "ascendancy"]) == 95
    assert not any(line in ("+5 to Strength", "+5 to Dexterity", "+5 to Intelligence") for _, _, line, _ in options)
    assert {kind for *_, kind in options} <= {"notable", "small", "ascendancy"}


def test_two_split_lines_of_one_unique_join_into_the_exclusive_rows_template():
    gaps = {"uniques": [
        {"unique": "Yoke of Suffering", "line": "Enemies take (15-20)% increased Damage for each Elemental Ailment type among"},
        {"unique": "Yoke of Suffering", "line": "your Ailments on them"},
        {"unique": "Other", "line": "never joined"},
    ]}
    joined = coverage.joined_unique_templates(gaps)
    assert coverage.template("Enemies take (15-20)% increased Damage for each Elemental Ailment type among your "
                             "Ailments on them") in joined
    assert not any("never joined" in t for t in joined)  # lines of two different uniques never join
    status = coverage.not_applied("ledger", "x", "translated", "Exclusive", False, joined,
                                  "Enemies take 15% increased Damage for each Elemental Ailment type among your "
                                  "Ailments on them")
    assert status[0] == "ledger"


def test_the_monster_side_filter_keeps_the_stats_that_also_skip_evasion():
    assert coverage.MONSTER_SIDE_STAT.search("base_skill_can_be_blocked")
    assert coverage.MONSTER_SIDE_STAT.search("base_skill_cannot_be_avoided_by_dodge_roll_or_evaded_or_blocked")
    # the audit leaves "evaded" ones out of the filter (MECHC96: a Spectre's hit can skip the boss's Evasion)


def test_the_benchmark_gives_the_like_for_like_figure_without_the_new_sources():
    def record(template, new_source=None):
        r = {"category": "gem-stat", "source": template, "source_kind": "active gem", "line": template, "status": "none",
             "reason": "", "mechanic": "damage", "weight": 1.0, "template": template, "group": template}
        if new_source:
            r["new_source"] = new_source
        return r
    bench = coverage.benchmark([record("a"), record("b", "minion skill"), record("c", "alt quality")])
    assert bench["like_for_like"] == {"open_templates_not_flavour": 1, "open_ranked_impact": 4.0}
    assert bench["total"]["open_templates_not_flavour"] == 3
    assert set(bench["new_sources"]) == {"minion skill", "alt quality"}


@pytest.fixture(scope="module")
def report():
    return coverage.audit()


def test_the_audit_ranks_the_new_sources_and_keeps_the_old_figure_comparable(report):
    records = report["records"]
    new = [r for r in records if r.get("new_source")]
    assert {r["new_source"] for r in new} >= {"minion skill", "spectre skill", "alt quality", "beast mod", "stat set",
                                             "class-switch option"}  # (COV73: the 7 'missing' uniques were renames)
    assert all(r["source_kind"] for r in new)
    old = [g for g in coverage.rank([r for r in records if not r.get("new_source")]) if g["mechanic"] != "flavour"]
    assert report["benchmark"]["like_for_like"]["open_templates_not_flavour"] == len(old)
    # (TRAIN173: '>=' while every new-source row is closed: COV81 84fa1cf94 hooked the last open one, Cull the Weak's
    # alternate-quality random charge; strictly more whenever a new-source row is open)
    new_open = [g for g in coverage.rank(new) if g["mechanic"] != "flavour"]
    total, like = (report["benchmark"][k]["open_ranked_impact"] for k in ("total", "like_for_like"))
    assert total > like if new_open else total == like


def test_new_source_rows_carry_their_weights_and_labels(report):
    records = report["records"]
    alt = [r for r in records if r.get("new_source") == "alt quality"]
    assert alt and all(r["source_kind"] == "alt quality" and "Advanced Thaumaturgy" in r["reason"] for r in alt)
    assert all(abs(r["weight"] - round(coverage.SOURCE_WEIGHT[r["gem_kind"]] / 3, 3)) < 1e-9 for r in alt)
    spectre = [r for r in records if r.get("new_source") == "spectre skill"]
    assert spectre and all(r["weight"] == 0.5 for r in spectre)
    flavour = [r for r in records if r.get("new_source") in ("minion skill", "spectre skill")
               and r["line"].startswith("base_skill_can_be_blocked")]
    assert flavour and all(r["mechanic"] == "flavour" and "UNVERIFIED" in r["reason"] for r in flavour)
    # (MECHR54; STALE before: 1.0's set has no chance_to_trigger_haemocrystals_%, game-27491293 / 1.0.0 line 1261) the
    # crystals' own damage stat, and the support's 1.0 trigger stat, are read by model-cov72-haemocrystals-crystals
    haemo = [r for r in records if r.get("new_source") == "stat set"
             and r["line"] == "support_haemocrystals_physical_damage_equal_to_%_of_remaining_bleed_damage"]
    assert haemo and haemo[0]["status"] == "model"  # (open in batch 1; batch 3 closes it: model-cov72-haemocrystals-crystals)
    trigger = [r for r in records if r["line"] == "trigger_haemocrystals_on_hit_vs_bleeding_enemy"]
    assert trigger and all(r["status"] == "model" for r in trigger)
    missing = {r["source"] for r in records if r.get("new_source") == "unique-missing"}
    assert "The Immortan" not in missing and "Reverie" not in missing  # (COV73; R93-12: renames, matched on Text2)
    assert all("UNVERIFIED" in r["reason"] for r in records if r.get("new_source") == "unique-missing")
    beast = [r for r in records if r.get("new_source") == "beast mod"]
    assert any(r["line"] == "Lightning Mirage" for r in beast)


def test_raised_shield_hits_that_are_blocked_never_light_stun(monkeypatch):
    """(RESEARCH92 R92-11, HIGH) the raised window is read with every Blockable hit Blocked and none Evaded."""
    from builder.search import recovery

    reads = []

    def fake(read, cadence="use"):
        reads.append(read)
        return 300.0 / read["StunThreshold"], "fake"

    monkeypatch.setattr(recovery, "_light_stuns", fake)
    recovery._light_stuns_raised({"StunThreshold": 1000.0, "_raised_share": 0.5, "EvadeChance": 40.0,
                                  "EffectiveBlockChance": 20.0})
    raised = reads[-1]
    assert raised["EffectiveBlockChance"] == 100.0 and raised["EvadeChance"] == 0.0
    assert reads[0]["EffectiveBlockChance"] == 20.0  # (the open window keeps the passive Block chance)


def test_raised_window_lands_only_hits_that_cant_be_blocked():
    from builder.search import boss_hits

    stats = {"EvadeChance": 0.0, "EffectiveBlockChance": 100.0}
    u, e = boss_hits.shares(stats)
    assert boss_hits.land_share(stats) == pytest.approx(u + e)


def test_seraphs_heart_two_buffs_one_roll_and_fulmination_per_use():
    from builder.search import models

    two, notes = models.seraphs_heart_model([20.0, 20.0], {"Fire": 0, "Cold": 0, "Lightning": 0, "Chaos": 0})
    assert two[0]["value"] == pytest.approx((0.6 + 0.4 * 0.1 - 1) * 100, abs=0.01)  # (R92-12: one roll at 40%)
    assert "independent rolls, 36%" in notes[0]["play"]
    gain, _ = models.fulmination_model(0.5, 4500.0, 1000.0, 100.0, 1.0, -71.0)  # (5 hits, Shocked from the first)
    assert gain == pytest.approx(0.5 * 4 * 290.0)  # (R92-13: each later use on the Shocked add hits the boss once)


# --- batch 3: Haemocrystals' crystals, Forge Hammer's recall link, Concoction's Mini Flask no-effect --------------------
def test_haemocrystals_crystals_from_another_skills_consumed_bleeding():
    from builder.search import models

    zero, notes = models.haemocrystals_model(2.0, 5.0, 0.0, 0.3)
    assert zero == 0 and "another skill" in notes[0]["basis"]
    dps, notes = models.haemocrystals_model(2.0, 5.0, 10000.0, 0.3)
    consumes = 1 / (0.5 + 1.0)  # (next hit 0.5 s after the Bleed lands, then the 1 s Consume immunity)
    each = 0.08 * 10000.0 * 4.5  # (8% of the Bleed's remaining 4.5 s)
    assert dps == pytest.approx(consumes * 4 * (1.3 / 2.5) ** 2 * each)
    assert f"+{consumes * 4 * each:,.1f} DPS" in notes[0]["basis"]  # (row: every crystal on the boss)
    big, _ = models.haemocrystals_model(2.0, 5.0, 10000.0, 2.0)
    assert big == pytest.approx(consumes * 4 * each)  # (a boss wider than the scatter catches every crystal)
    assert models.haemocrystals_model(2.0, 5.0, 10000.0, 0.3, forbidden={models.HAEMO_ENTRY}) == (0.0, [])


def test_batch3_stats_are_read_by_their_entries():
    found = {stat: coverage.stat_covered(coverage.stat_entries(), stat, skill) for stat, skill in (
        ("support_haemocrystals_physical_damage_equal_to_%_of_remaining_bleed_damage", "Haemocrystals"),
        ("chance_to_trigger_haemocrystals_%", "Haemocrystals"),
        ("supplementary_stat_container_attack_speed_+%_final", "Forge Hammer"))}
    assert found["chance_to_trigger_haemocrystals_%"] == ("model", "model-cov72-haemocrystals-crystals")
    assert found["supplementary_stat_container_attack_speed_+%_final"] == (
        "model", "model-read-cov72-forge-hammer-recall-speed")
    entry = coverage.gem_stat_pattern_entry("never_ignite", "Explosive Concoction")
    assert entry is not None and entry.id == "gem-stat-cov72-concoction-mini-flask-never-ignites"
    assert coverage.gem_stat_pattern_entry("never_ignite", "Fireball") is None  # (limited to the Concoction)


def test_the_forge_hammer_recall_constant_is_the_game_value():
    from builder.search import models

    assert models.FORGE_RECALL_SPEED == pytest.approx(1 + 70 / 100)  # (ForgeHammerRecallPlayer: 70% more)


def test_djinn_command_stage_stats_are_read_by_the_djinn_model_at_their_game_values():
    from builder.search import models

    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "djinn_damage_+%_final_per_teleport_in_sequence", "Kelari's Deception") == (
        "model", "model-read-cov72-djinn-command-stages")
    assert coverage.stat_covered(covered, "djinn_hand_slam_damage_+%_final_per_additional_stage", "Kelari's Judgment")
    assert models.DECEPTION_PER == pytest.approx(50 / 100) and models.JUDGMENT_PER_STAGE == pytest.approx(125 / 100)
    for stat in ("djinn_hand_slam_area_of_effect_+%_final_per_additional_stage",
                 "djinn_hand_slam_maximum_area_of_effect_+%_final", "djinn_hand_slam_minimum_area_of_effect_+%_final"):
        assert coverage.gem_stat_pattern_entry(stat, "Kelari's Judgment").id == "gem-stat-cov72-judgment-slam-area"


def test_the_areas_markdown_lists_the_new_categories():
    def row(category, template):
        return {"score": 1.0, "category": category, "mechanic": "damage", "template": template, "sources": 1,
                "examples": ["x"]}
    text = coverage.areas_markdown({"ranking": [row("beast", "Lightning Mirage"), row("unique-missing", "PoB has no unique X")]})
    assert "## K. Tamed-beast / Bound Undead modifiers nothing reads (1 open)" in text
    assert "## L. Uniques the game lists that PoB lacks (1 open)" in text


def test_beast_object_mods_take_their_own_mechanic_not_damage_by_default():
    assert coverage.BEAST_MOD_MECHANIC["Volatile Rocks"] == "damage"
    assert coverage.BEAST_MOD_MECHANIC["Healing Aura"] == "recovery"
    assert coverage.BEAST_MOD_MECHANIC["Benevolent Guardian"] == "defence"
    import json
    labels = {m.get("label") for m in json.loads((coverage.ROOT / "builder" / "data" / "beast_mods.json").read_text(
        encoding="utf-8"))["mods"].values() if m.get("kind") in ("object", "reported")}
    assert labels <= set(coverage.BEAST_MOD_MECHANIC)  # (every current label read; a new one shows "unclassified")
