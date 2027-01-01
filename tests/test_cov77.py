"""COV77 (8-9 Dec 2026): the coverage ranking's list B (behaviour / defence / recovery). Pure: no PoB engine."""
import json
import re
from pathlib import Path

import pytest

from builder.ledger import coverage, entries
from builder.search import models, recovery

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data" / "Skills"


def _covered(stat: str, skill: str):
    return coverage.stat_covered(coverage.stat_entries(), stat, skill)


@pytest.mark.parametrize("stat, skill, status", [
    ("skill_cannot_be_stunned", "Charge", "ledger"),
    ("skill_cannot_be_knocked_back", "Eternal Hunt", "ledger"),
    ("skill_cannot_be_stunned", "Gas Arrow", "ledger"),
    ("base_is_projectile", "Basic Attack", "ledger"),
    ("base_is_projectile", "", "ledger"),
    ("active_skill_stun_threshold_+%_while_performing_action", "Runic Reprieve", "model"),
    ("projectile_firing_forward_distance_override", "Eye of Winter", "ledger"),
    ("magma_orb_impact_distance_%", "Rolling Magma", "model"),
    ("magma_orb_base_projectile_range", "Rolling Magma", "model"),
    ("magma_orb_minimum_action_distance", "Rolling Magma", "model"),
    ("chance_%_to_create_additional_remnant", "", "model"),
])
def test_cov77_entries_cover_their_stats(stat, skill, status):
    found = _covered(stat, skill)
    assert found is not None and found[0] == status, (stat, skill, found)


def test_unstunnable_minion_ruling_rests_on_no_minion_stun_reader():
    """The ruling's evidence: no Stun / Knockback reader in builder/search takes a minion (the MECHD14 note's claim)."""
    text = (ROOT / "builder" / "search" / "models.py").read_text(encoding="utf-8")
    assert "the boss's stuns on your minions aren't read anywhere" in text


def _skill_blocks() -> dict[str, str]:
    text = "".join(p.read_text(encoding="utf-8") for p in sorted(SKILLS.glob("*.lua")))
    return {b.split('"', 1)[0]: b for b in re.split(r'\nskills\["', text)[1:]}


def test_minion_projectile_sets_list_the_stat_where_the_bridge_reads_it():
    """Every open minion / spectre carrier lists base_is_projectile in a set's `stats` (installAreaDamageFlag reads
    set.stats), so the bridge flags any set PoB's data left unflagged."""
    ids = {"MPWExpeditionArbalestProjectile", "RisenArbalestBasicProjectile", "GSAbyssPitArtilleryMortarImpact",
           "SkelemancerSkelenado", "FireBombSkeletonMinion", "ShellMonsterDeathMortar", "QuillCrabSpikeBurst"}
    blocks = _skill_blocks()
    for sid in ids:
        sets = re.findall(r'\n\t\t\tstats = \{(.*?)\n\t\t\t\},', blocks[sid], re.S)
        assert any('"base_is_projectile"' in s for s in sets), sid
    bridge = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert 'if stat == "base_is_projectile" then' in bridge and "set.baseFlags.projectile = true" in bridge


def test_runic_reprieve_own_threshold_from_its_level_stats():
    scale, how = recovery.reprieve_own_threshold({models.ACTION_STUN_STAT: 100})
    assert scale == pytest.approx(2.0) and "100% increased" in how
    assert recovery.reprieve_own_threshold({}) == (1.0, "")
    assert recovery.reprieve_own_threshold(None) == (1.0, "")


def test_runic_reprieve_own_threshold_lowers_its_heavy_stun_share():
    from builder.search import bosses

    stats = {"PhysicalTakenHit": 3000, "FireTakenHit": 100, "StunThreshold": 2000, "enemySkillTime": 0.7,
             "_boss": bosses.DEFAULT}
    plain = recovery.reprieve_heavy_stun(stats, 1.0, 0.2)[0]
    raised = recovery.reprieve_heavy_stun(stats, recovery.reprieve_own_threshold({models.ACTION_STUN_STAT: 100})[0], 0.2)[0]
    assert 0 < raised < plain  # a doubled threshold: fewer of the boss's hits fill the bar alone


def test_rolling_magma_reads_the_impact_share_and_the_measured_hop():
    magma = models.Skill("Rolling Magma", attack=True)
    level = {models.MAGMA_IMPACT_STAT: 40, models.MAGMA_RANGE_STAT: 25, models.MAGMA_ACTION_MIN_STAT: 25}
    # boss 2 m away (melee), 1.0 m hit radius + 1.8 m impact (gem 20): the first impact 0.8 m from you (1.2 m short),
    # hops of 1.6 m: -1.2, 0.4, 2.0 land, 3.6 misses (R93-1's table: 3 a cast on a man-sized boss at melee)
    mods, notes = models.rolling_magma_model(magma, 5, 0.0, 1.8, 1.0, distance=2.0, level=level)
    assert mods[0]["value"] == pytest.approx(200.0)
    basis = notes[0]["basis"]
    assert "40% of the aim" in basis and "2.5 m hops (the range stat)" in basis and "the aim at least 2.5 m" in basis
    # the impact share read from the level stats: 100% puts the first impact on the boss
    on = models.magma_aim(2.0, {models.MAGMA_IMPACT_STAT: 100})[0]
    assert on == pytest.approx(0.0)


def test_beast_object_mods_named_are_modelled():
    entry = next(e for e in entries() if e.id == "cov77-beast-object-mods-named")
    text = json.dumps(entry.raw)
    for mod in ("MonsterManaSiphonAura2", "MonsterImmuneAura2"):
        assert mod in text and mod in models.BEAST_OBJECT_READERS
    for mod in (models.MAGMA_BARRIER_MOD, models.FINAL_GASP_MOD, models.KURGAL_MOD):
        assert mod in text


@pytest.mark.parametrize("line", ["15% chance to not destroy Corpses when Consuming Corpses",
                                  "25% chance to not destroy Corpses when Consuming Corpses",
                                  "Don't destroy Corpses when Consuming Corpses"])
def test_corpse_keep_lines_link_to_gem67s_model(line):
    from builder.ledger import model_entry

    entry = model_entry(line)
    assert entry is not None and entry.id == "model-cov77-corpse-keep-lines"
    assert models.corpse_keep_chance([line]) > 0


def test_bitter_dead_alternate_quality_keeps_corpses():
    assert "Bitter Dead" in models.CORPSE_KEEP_SKILLS and "Bitter Dead" in models.gem_stat_skills()
    dead = models.Skill("Bitter Dead", spell=True)
    dead.level_stats = {models.CORPSE_KEEP_SUPPORT: 10}
    assert models.corpse_keep_support({}, dead) == pytest.approx(1 / 0.9)
    assert _covered("base_chance_to_not_consume_corpse_%", "Bitter Dead")[0] == "model"


def test_offering_recoup_from_spike_deaths():
    line = "You Recoup 50% of Damage taken by your Offerings as Life"
    spikes = {"Pain Offering": {"rate": 0.1, "life": 2000.0, "up": 0.8}, "Bone Offering": {"none": "Umbral Well"}}
    entries_, how = models.offering_recoup_income([line], spikes)
    assert entries_[0]["pool"] == "Life" and entries_[0]["owner"] == models.OFFERING_RECOUP_OWNER
    assert entries_[0]["per_second"] == pytest.approx(0.5 * 0.1 * 2000 * 0.8)
    assert "no spike" in how
    none, none_how = models.offering_recoup_income([line], {})
    assert none == [] and "no Offering in the build" in none_how and none_how.endswith(": 0")
    assert models.offering_recoup_income(["10% increased Life"], spikes) == ([], "")


def test_offering_recoup_feeds_extra_income_through_recovery():
    from builder.search.recovery import Income, extra_income

    income = Income()
    got, _ = models.offering_recoup_income(["You Recoup 50% of Damage taken by your Offerings as Life"],
                                           {"Soul Offering": {"rate": 0.05, "life": 1000.0, "up": 1.0}})
    assert extra_income(income, got) == [] and income.rates["LifeExtraIncome"] == pytest.approx(25.0)


def test_offering_recoup_line_links_its_entry():
    from builder.ledger import model_entry

    assert model_entry("You Recoup 50% of Damage taken by your Offerings as Life").id == "model-cov77-offering-recoup"


def test_shockchain_arrow_rod_chains_covered_by_its_model():
    assert _covered("lightning_rod_number_of_chains_allowed", "Shockchain Arrow")[0] == "model"
    assert _covered("lightning_rod_number_of_chains_allowed", "Lightning Rod")[0] == "model"


def test_shockchain_arrow_carries_the_rod_stats_in_pob():
    text = (SKILLS / "act_dex.lua").read_text(encoding="utf-8")
    block = text[text.index('name = "Shockchain Arrow"'):]
    block = block[:block.index("\n\t},\n}") if "\n\t},\n}" in block else 20000]
    assert '{ "lightning_rod_number_of_chains_allowed", 8 }' in block
    assert models.SHOCKCHAIN_ROD in models.ROD_MAKERS and models.LIGHTNING_ROD in models.ROD_MAKERS


def test_rod_model_gives_the_with_shockchain_row():
    la = models.Skill(name="Lightning Arrow")
    mods, notes = models.rod_burst_model(la, 3.0, 3, 2, 1.0, 5000.0, "t", without_shockchain=1234.5)
    assert mods and "with Shockchain Arrow's lodged Rods bursting too" in notes[0]["basis"]
    assert "+1,234.5" in notes[0]["basis"]
    plain = models.rod_burst_model(la, 3.0, 3, 2, 1.0, 5000.0, "t")[1][0]["basis"]
    assert "Shockchain" not in plain


class _RodBuild:
    """A stub build for Assumptions.rod_bursts: Lightning Arrow main (index 0), the side groups' useRates rows."""

    def __init__(self, rows):
        self.rows = rows

    def groups(self):
        return [{"index": 0, "enabled": True, "main": True, "gems": [{"name": "Lightning Arrow"}]}] + [
            {"index": r["index"], "enabled": True, "gems": [{"name": r["name"]}]} for r in self.rows]

    def call(self, what, **kw):
        if what == "useRates":
            return {"rates": [r for r in self.rows if r["index"] in kw["indices"]]}
        if what == "activeSkills":
            return {"skills": [
                {"name": "Lightning Arrow", "levelStats": {models.ROD_BEAMS_STAT: 3, models.ROD_CHAINS_STAT: 2}},
                {"name": models.LIGHTNING_ROD, "levelStats": {"lightning_rod_number_of_chains_allowed": 8}},
                {"name": models.SHOCKCHAIN_ROD, "levelStats": {"lightning_rod_number_of_chains_allowed": 8}}]}
        raise AssertionError(what)


def _rod_bursts(rows):
    from builder.search.assumptions import Assumptions

    a = Assumptions.__new__(Assumptions)
    a.build = _RodBuild(rows)
    a.escape_misses = lambda: set()
    la = models.Skill(name="Lightning Arrow")
    return a.rod_bursts({"index": 0}, la, {"Speed": 3.0, "HitChance": 100.0})


def test_rod_bursts_give_shockchain_rods_to_lightning_arrow_as_a_row_only():
    """R101-74: a Shockchain rod has no damage of its own: Lightning Arrow chaining to it is the row, not the headline."""
    sc = {"index": 2, "name": models.SHOCKCHAIN_ROD, "triggered": True, "speed": 0.5, "AverageHit": 4000.0,
          "HitChance": 100.0, "instanceLimit": 10}
    rod = {"index": 1, "name": models.LIGHTNING_ROD, "triggered": True, "speed": 0.5, "AverageHit": 6000.0,
           "HitChance": 100.0, "instanceLimit": 10}
    assert _rod_bursts([sc]) == ([], [])
    both, both_notes = _rod_bursts([rod, sc])
    alone = models.added_total(_rod_bursts([rod])[0])
    assert models.added_total(both) == pytest.approx(alone) and alone > 0
    assert "with Shockchain Arrow's lodged Rods bursting too" in both_notes[0]["basis"]


def test_shockchain_chains_to_its_own_rods_release_shockwaves():
    sc = models.Skill(name=models.SHOCKCHAIN_ROD)
    mods, notes = models.shockchain_rod_model(sc, 1.0, 3, 5000.0, 2000.0, "t")
    # one Shocked hit a second makes one rod a second: up min(10, 20) = 10; 3 chains an arrow, at most 8 a rod
    assert models.added_total(mods) == pytest.approx(3 * 5000.0)
    assert "+6,000.0" in notes[0]["basis"] and "never bursting +0" in notes[0]["basis"]
    assert models.shockchain_rod_model(sc, 0.0, 3, 5000.0, 2000.0, "t") == ([], [])
    assert models.shockchain_rod_model(models.Skill(name="Lightning Arrow"), 1.0, 3, 5000.0, 2000.0, "t") == ([], [])
    slow = models.added_total(models.shockchain_rod_model(sc, 0.05, 3, 5000.0, 2000.0, "t")[0])
    assert slow == pytest.approx(0.05 * 1 * 5000.0)  # (one rod up: one chain an arrow)


def test_doedre_triggered_curse_keeps_its_areas_under_the_boss():
    toad = models.Skill(models.DARK_CONSEQUENCES, group=3, spell=True, triggered=True)
    despair = models.Skill("Despair", group=3, spell=True)
    hand = models.CurseUse("Despair", 1.0, "cast by hand", True, 8.0)
    fast = models.CurseUse("Despair", 1.0, "triggered", duration=8.0, rate=0.5)  # (4 areas laid a duration: Limit 2)
    slow = models.CurseUse("Despair", 1.0, "triggered", duration=8.0, rate=0.15)  # (1.2 areas)
    one = models.toad_model([toad, despair], [hand])[3]
    assert models.toad_model([toad, despair], [fast])[3] == pytest.approx(2 * one)
    assert models.toad_model([toad, despair], [slow])[3] == pytest.approx(1.2 * one)
    raised = models.toad_model([toad, despair], [fast], {"Despair": (3.0, models.CURSE_AREAS_WHY)})
    assert raised[3] == pytest.approx(3 * one) and "areas under the boss counted" in raised[1][0]["basis"]
    assert models.toad_areas_up(None, 2) == 1.0 and models.toad_areas_up(hand, 2) == 1.0
    assert _covered("maximum_curse_zones_allowed", "Doedre's Undoing")[0] == "model"


def test_energy_triggered_curse_use_carries_its_rate():
    text = (ROOT / "builder" / "search" / "models.py").read_text(encoding="utf-8")
    assert 'f"{lasts} each: {up:.0%} of the fight", duration=duration, rate=rate))' in text


def test_spread_hit_share_lobbed_and_flying():
    assert models.spread_hit_share(1.5, 0.3, True) == pytest.approx(0.04)
    assert models.spread_hit_share(0.3, 0.3, True) == 1.0
    flying = models.spread_hit_share(2.0, 0.3, False)
    assert 0.3 / 2.0 < flying < 1 and flying > models.spread_hit_share(2.0, 0.3, True)


def test_spectre_spread_facts_read_the_blocks():
    facts = models.spectre_spread_facts()
    spear = facts["MPWGoblinSpearThrow"]
    assert spear["spread"] == pytest.approx(1.5) and spear["lobbed"] and not spear["area"] and spear["count"] == 1
    assert facts["MMSBoneRabbleMortar"]["area"] and models.spectre_spread_share(facts["MMSBoneRabbleMortar"], 0.3) == 1.0
    assert facts["GPAPorcupineAntSpikeNova"]["area"]  # (its base_skill_area_of_effect_+%)
    assert facts["MMAPorcupineAntSpikeball"]["count"] == 1
    assert models.spectre_spread_share(facts["MPWDrudgeExplosiveGrenade"], 0.3) == 1.0  # (no damage of its own)
    web = facts["MPWBlackStriderWebProjectileSanctum"]
    p = models.spread_hit_share(web["spread"], 0.3, True)
    assert models.spectre_spread_share(web, 0.3) == pytest.approx(1 - (1 - p) ** web["count"])


def _spectre(index, mid, skill):
    return {"index": index, "enabled": True,
            "skills": [{"id": "SummonSpectrePlayer", "name": "Summon Spectre", "minion": mid, "minionSkill": skill}]}


def test_spectre_spread_mods_cut_the_crab_spikes_on_a_small_boss():
    crab = _spectre(1, "Metadata/Monsters/QuillCrab/QuillCrab", 2)
    sid = models.spectre_groups([crab])[0][3]
    mods, notes = models.spectre_spread_mods([crab], boss_radius=0.3)
    share = models.spectre_spread_share(models.spectre_spread_facts()[sid], 0.3)
    assert share < 1 and mods[0]["value"] == pytest.approx(100 * (share - 1), abs=0.01) and mods[0]["group"] == 1
    assert notes[0]["entry"] == models.SPECTRE_SPREAD_ENTRY and "biggest boss (1 m)" in notes[0]["rows"][0]
    big = models.spectre_spread_mods([crab], boss_radius=1.0)[0]
    assert not big or big[0]["value"] > mods[0]["value"]
    assert models.spectre_spread_mods([crab], {models.SPECTRE_SPREAD_ENTRY}) == ([], [])
    assert _covered("projectile_spread_radius", "Spear Throw")[0] == "model"
    assert _covered("projectile_spread_radius", "Ice Shot")[0] == "model"  # (JEWEL18's, not clashing)


def test_shield_raised_lightning_at_the_raised_share():
    line = "35% of Physical Damage taken as Lightning while your Shield is raised"
    mods, notes = models.shield_lightning_mods([line], 0.4, "taps")
    assert mods[0]["name"] == "PhysicalDamageTakenAsLightning" and mods[0]["value"] == pytest.approx(14.0)
    assert notes[0]["rows"] == ["raised all fight: 35%", "never raised: 0%"]
    none, none_notes = models.shield_lightning_mods([line], 0.0, "never")
    assert none == [] and none_notes[0]["value"] == "0%"
    assert models.shield_lightning_mods(["35% of Physical Damage taken as Lightning Damage"], 1.0, "x") == ([], [])


def test_shield_raised_lightning_reads_the_builds_raised_share():
    from builder.search.assumptions import Assumptions

    class B:
        pass

    a = Assumptions.__new__(Assumptions)
    a.build = B()
    line = "20% of Physical Damage taken as Lightning while your Shield is raised"
    assert a.cov77_shield_lightning("Resonating Shield", [line])[0][0]["value"] == pytest.approx(20.0)
    setattr(a.build, models.ITEM_PRESSES, {models.RAISE_SHIELD: (0.5, "taps")})
    assert a.cov77_shield_lightning("Spark", [line])[0][0]["value"] == pytest.approx(20 * 0.5 * 0.55)
    setattr(a.build, models.ITEM_PRESSES, {})
    assert a.cov77_shield_lightning("Spark", [line])[0] == []


def test_shield_raised_lightning_line_links_its_entry():
    from builder.ledger import model_entry

    line = "35% of Physical Damage taken as Lightning while your Shield is raised"
    assert model_entry(line).id == models.SHIELD_LIGHTNING_ENTRY


@pytest.mark.parametrize("stat, skill", [
    ("water_djinn_mana_wave_mana_regeneration_rate_+%", "Navira's Calming"),
    ("water_djinn_mana_wave_mana_regeneration_rate_+%", "Navira, the Last Mirage"),
    ("oasis_x_charges_for_life_and_mana_flasks_per_minute", "Navira's Oasis"),
])
def test_navira_stats_link_their_models(stat, skill):
    assert _covered(stat, skill)[0] == "model"
    assert models.NAVIRA_OASIS_CHARGES == 30.0


def test_spectre_minimum_distance_share():
    assert models.spectre_min_distance_share(2.0, 2.5, 1.0, 0.03, 3.5) == 1.0  # (fights from past it)
    assert models.spectre_min_distance_share(4.0, 0.5, 1.0, 0.0, 0.0) == 0.0  # (the boss never moves)
    assert models.spectre_min_distance_share(4.0, 0.5, 1.0, 0.05, 3.5) == pytest.approx(0.05)
    assert models.spectre_min_distance_share(2.0, 0.9, 3.0, 0.5, 3.5) == 1.0
    facts = models.spectre_min_distance_facts()
    # (FIXUP8: STALE under the 1.0.0c overlay) the leap's minimum distance is the data in force's: PoB 0.5 spectre.lua 40
    # (4.0 m), the 1.0 overlay game-27434897's 35 (3.5 m); the reader follows data10.pob_data_file
    assert facts["DTTMantisRatLeap"] in ((4.0, -0.7, 1.0), (3.5, -0.7, 1.0)) and facts["ShellMonsterFirehose"][2] == 3.0
    from builder.pob import data10
    least = 3.5 if "game-" in str(data10.pob_data_file("Skills/spectre.lua")) else 4.0
    assert facts["DTTMantisRatLeap"][0] == least


def test_spectre_minimum_distance_mods_cut_a_chosen_firehose():
    shell = _spectre(2, "Metadata/Monsters/ShellMonster/ShellMonster", 2)
    groups = models.spectre_groups([shell])
    assert groups and groups[0][3] == "ShellMonsterFirehose", groups
    mods, notes = models.spectre_min_distance_mods([shell])
    moves = models.bosses.relocations({"_boss": models.bosses.DEFAULT})[0]
    assert mods[0]["value"] == pytest.approx(100 * (min(1.0, moves * 3.0) - 1), abs=0.01) and mods[0]["group"] == 2
    assert notes[0]["entry"] == models.SPECTRE_MIN_DISTANCE_ENTRY and len(notes[0]["rows"]) == 2
    assert models.spectre_min_distance_mods([shell], {models.SPECTRE_MIN_DISTANCE_ENTRY}) == ([], [])


@pytest.mark.parametrize("stat, skill, status", [
    ("leap_slam_minimum_distance", "Leap", "model"),
    ("walk_emerge_extra_distance", "Dash", "model"),
    ("arc_chain_distance", "Arc", "ledger"),
    ("main_hand_base_maximum_attack_distance", "Slam", "ledger"),
    ("projectile_minimum_range", "Web Projectile", "ledger"),
])
def test_spectre_reach_entries_cover(stat, skill, status):
    assert _covered(stat, skill)[0] == status


def test_beast_gap_stats_ruled_and_listed_closed():
    assert set(models.BEAST_GAPS) == {"inflict_impale_X_times_on_hit"}  # (MON1: 1.0's "of Impaling", open)
    assert set(models.BEAST_NO_EFFECT) == {"chill_minimum_slow_%", "monster_slow_potency_+%_final",
                                           "base_self_critical_strike_multiplier_-%", "life_leeched_from_-permyriad",
                                           "mana_leeched_from_-permyriad", "energy_shield_leeched_from_-permyriad",
                                           "cannot_extract_impale"}  # (MON1)
    from builder.search import conditions
    assert 10 < conditions.CHILL_FLOOR  # (the Chill minimum's ruling)
    got = []
    coverage.new_source_records(ROOT / "data" / "game-26650308" / "tables", None,
                                lambda *a, **k: got.append(a) if str(a[1]).startswith("Beast stat") else None)
    ruled = [a for a in got if a[3] in models.BEAST_NO_EFFECT]
    assert len(ruled) == 7 and all(a[4] == "ledger" and a[5] == models.BEAST_NO_EFFECT_ENTRY for a in ruled)
    assert [(a[3], a[4]) for a in got if a not in ruled] == [("inflict_impale_X_times_on_hit", "none")]  # (open)
    assert any(e.id == models.BEAST_NO_EFFECT_ENTRY for e in entries())


def test_beast_soul_siphoner_and_shade_walker_lines():
    miss = models.beast_object_lines("MonsterAbyssSiphonAura1", 3, False, (0.5, True), 0.3)
    assert miss[0] == [] and "Soul Siphoner" in " ".join(miss[1])
    hit = models.beast_object_lines("MonsterAbyssSiphonAura1", 3, False, (1.6, False), 0.3)[0]
    assert hit and hit[0]["fn"] in models.ADDED_FNS
    shade = models.beast_object_lines("MonsterAbyssShadeWalker1", 4, False, (0.8, True), 0.3)
    assert shade[0] and "Shade Walker" in " ".join(shade[1])
    assert models.beast_object_lines("MonsterAbyssShadeWalker1", 4, False, (4.0, False), 0.3)[0] == []
    from builder.ledger.coverage import _ledger_texts
    text = _ledger_texts()
    for mod in ("MonsterAbyssSiphonAura1", "MonsterShroudWalker1", "MonsterShroudWalker2", "MonsterAbyssShadeWalker1"):
        assert mod in text, mod


def test_spectre_minimum_distance_says_it_reads_high_on_short_moves():
    rat = _spectre(3, "Metadata/Monsters/MantisRat/MantisRat", 2)
    groups = models.spectre_groups([rat])
    if not groups or groups[0][3] != "DTTMantisRatLeap":
        pytest.skip(f"the Mantis Rat's id differs here: {groups}")
    notes = models.spectre_min_distance_mods([rat], boss="The Aberration")[1]
    moves, metres, _ = models.bosses.relocations({"_boss": "The Aberration"})
    assert (metres < 4.0) == any("reads HIGH" in r for r in notes[0]["rows"])


def _new_sources(kind: str):
    got = []
    data = coverage.ROOT / "data" / "game-26650308" / "tables"
    coverage.new_source_records(data, None, lambda *row, **k: got.append(row) if k.get("new_source") == kind else None)
    return got


def test_blind_spot_sources_are_ranked_quest_rewards_tribute_notables_and_lich_options():
    """COV77's blind-spot hunt (9 Dec 2026): three game sources the ranking never listed now are."""
    quest = {row[3]: row[4] for row in _new_sources("quest reward")}
    assert "+2 Weapon Set Passive Skill Points" in quest and "+1 Charm Slot" in quest
    assert quest["+30 to Spirit"] == "pob"
    tribute = _new_sources("historic override")
    assert len(tribute) >= 20 and all(row[0] == "timeless" for row in tribute)
    # every option of a class-switch node is read, not only the first (the Abyssal Lich's 13 options, 15 lines)
    options = coverage.class_switch_options()
    assert sum(1 for *_, kind in options if kind == "ascendancy") >= 13


def test_tribute_notables_pob_reads_rank_as_pob_and_the_rest_stay_open():
    """COV77 (9 Dec): probe POE2T16311's parse sets (tests/test_engine_cov77_tribute.py pins them on real PoB)."""
    rows = {row[3]: (row[4], row[6]) for row in _new_sources("historic override")}
    assert rows["+1 to Maximum Power Charges if you have at least 100 Tribute"][0] == "pob"
    assert rows["Warcries Empower an additional Attack if you have at least 100 Tribute"][0] == "pob"
    assert "bridge" in rows["+1 Charm Slot if you have at least 100 Tribute"][1]
    assert rows["40% increased Glory generation if you have at least 100 Tribute"][0] != "pob"
    assert len(coverage.TRIBUTE_POB_READS) == 13 and len(coverage.TRIBUTE_BRIDGE_READS) == 7


def test_historic_override_lines_count_at_their_share_only_in_their_readers():
    """COV77 (9 Dec): an expected-mode Timeless jewel's override lines come apart from the build's lines
    (bridge.sourceLines' `overrides`), each at its share; Twice Bled's recoup takes it."""
    over = [{"text": "20% of Physical Damage prevented Recouped as Life if you have at least 100 Tribute", "share": 0.25},
            {"text": "", "share": 1.0}]
    assert models.weighted_texts(["a"], over) == [("a", 1.0), (over[0]["text"], 0.25)]
    assert models.weighted_texts(["a"], [{"text": "b", "share": 3}]) == [("a", 1.0), ("b", 1.0)]
    income = recovery.Income()
    recovery.hit_income(income, {"Life": 1000.0, "Tribute": 150.0}, [], prevented=100.0, prevented_how="t",
                        overrides=over)
    assert income.rates["LifePreventedRecoup"] == pytest.approx(0.20 * 0.25 * 100.0)
    low = recovery.Income()
    recovery.hit_income(low, {"Life": 1000.0, "Tribute": 50.0}, [], prevented=100.0, prevented_how="t", overrides=over)
    assert low.rates["LifePreventedRecoup"] == 0.0
    whole = recovery.Income()
    recovery.hit_income(whole, {"Life": 1000.0, "Tribute": 150.0}, [over[0]["text"]], prevented=100.0, prevented_how="t")
    assert whole.rates["LifePreventedRecoup"] == pytest.approx(20.0)


def test_toll_of_agony_and_calloused_marrow_as_historic_overrides_count_at_their_share(monkeypatch):
    from builder.search import boss_hits, bosses

    stats = {"_boss": "Arbiter of Ash", "Speed": 2.0, "HitChance": 90.0, "EvadeChance": 0.0,
             "EffectiveBlockChance": 0.0, "enemySkillTime": 0.5, "Tribute": 250}
    landed = boss_hits.land_share(stats) / bosses.benefit_skill_time(stats)
    low, high = models.THORNS_MELEE_SHARE["Arbiter of Ash"]
    toll = "25% chance for Thorns to Retaliate against Non-Melee Hits if you have at least 200 Tribute"
    hit = {"PhysicalHitAverage": 100.0}
    dps, notes = models.thorns_model(hit, [], stats, None, overrides=[{"text": toll, "share": 0.2}])
    assert dps == pytest.approx(100 * landed * (low + 0.2 * 0.25 * (1 - high))) and "x0.200" in notes[0]["basis"]
    assert models.thorns_model(hit, [], stats, None)[0] == pytest.approx(100 * landed * low)  # (no override: none)
    # (TRAIN 172: 1.0 removes Volatility and its sources, line 555 (volatility_model's 1.0 branch); the override share
    # is checked under the 0.5 rules, where the cycle still runs)
    monkeypatch.setenv("POE2_RULES", "0.5")
    marrow = "40% reduced Damage taken from Volatility if you have at least 100 Tribute"
    crits = {"Speed": 10.0, "HitChance": 100.0, "CritChance": 50.0, "Life": 5001.0, "Armour": 10000.0,
             "PhysicalDamageReductionMax": 90.0, "Tribute": 120.0}
    whole = models.volatility_model([marrow], crits, 100.0)[1][0]["basis"]
    part = models.volatility_model([], crits, 100.0, overrides=[{"text": marrow, "share": 0.5}])[1][0]["basis"]
    none = models.volatility_model([], crits, 100.0)[1][0]["basis"]
    assert "up to 92 " in whole and "up to 58 " in none and "x0.500" in part
    cap = lambda b: int(b.split("up to ")[1].split()[0])  # noqa: E731
    assert cap(none) < cap(part) < cap(whole)


def test_grand_tributes_pickup_range_counts_with_the_tribute_and_at_its_share():
    from builder.search import remnant_walk

    grand = "Remnants can be collected from 80% further away if you have at least 100 Tribute"
    assert remnant_walk.pickup_percent([grand])[0] == 0.0  # (Tribute not read: as before)
    assert remnant_walk.pickup_percent([grand], tribute=150.0)[0] == pytest.approx(80.0)
    assert remnant_walk.pickup_percent([grand], tribute=50.0)[0] == 0.0
    pct, used, _ = remnant_walk.pickup_percent([], tribute=150.0, overrides=[{"text": grand, "share": 0.25}])
    assert pct == pytest.approx(20.0) and "x0.250" in used[0]
    assert remnant_walk.pickup_percent([], tribute=150.0, overrides=[{"text": "Unrelated", "share": 1.0}])[0] == 0.0
