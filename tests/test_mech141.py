"""MECH141: a spectre's TB -> GS trigger pairs (RESEARCH94 R94-4): the GS fires only at its TB's casts, and each TB
cast lands both skills' hits (models.spectre_trigger_mods)."""
import pytest

from builder.search import models

PALE = "Metadata/Monsters/LeagueHellscape/PaleFaction/HellscapePaleElite1_"
BAT = "Metadata/Monsters/MineBat/MineBatDesertCaveNoEmerge"
BREACH = "Metadata/Monsters/Breach/BreachElitePaleElite1"
ENTRY = models.SPECTRE_TRIGGER_ENTRY


def spectre(index, mid, skill):
    return {"index": index, "enabled": True,
            "skills": [{"id": "SummonSpectrePlayer", "name": "Summon Spectre", "minion": mid, "minionSkill": skill}]}


def at(mid, sid):
    return models.monster_skill_lists()[mid][0].index(sid) + 1


def test_pobs_data_carries_the_pairs_the_note_names():
    info = models.spectre_trigger_info()
    tb, gs = info["TBHellscapePaleLightningBoltSpammableLeft"], info["GSHellscapePaleEliteBoltImpact"]
    assert (tb["fires"], gs["fired_by"]) == (1, 1) and tb["damage"] and gs["damage"] and tb["sig"] == gs["sig"]
    assert (tb["cast"], tb["speed"], tb["eff"], gs["cast"], gs["eff"]) == (1.333, 15.0, 0.75, 1.0, 3.0)
    assert info["GSDesertBatZap"]["cooldown"] == 6.0 and not info["TBBreachElitePaleLightningBoltSpammableLeft"]["damage"]
    # the Pale Elite's FIRST skill (PoB's default) is the TB
    assert models.monster_skill_lists()[PALE][0][0] == "TBHellscapePaleLightningBoltSpammableLeft"


def test_a_chosen_gs_runs_at_its_tbs_rate_plus_the_tbs_own_bolt():
    mods, notes = models.spectre_trigger_mods([spectre(2, PALE, at(PALE, "GSHellscapePaleEliteBoltImpact"))])
    speed = 1.0 * 1.15 / 1.333
    assert mods == [{**models.raw_mod("Speed", "MORE", (speed - 1) * 100, tag=ENTRY, minion=True), "group": 2},
                    {**models.raw_mod("Damage", "MORE", 25.0, tag=ENTRY, minion=True), "group": 2}]
    assert notes[0]["value"] == f"x{speed * 1.25:.3f}" and notes[0]["rows"] == [
        f"the TB's own hit deals nothing (R94-4's reading): x{speed:.3f}"]


def test_a_chosen_tb_adds_the_impact_pob_misses():
    for skill in (None, at(PALE, "TBHellscapePaleLightningBoltSpammableLeft")):
        group = spectre(1, PALE, skill)
        if skill is None:
            del group["skills"][0]["minionSkill"]  # PoB's default: the first skill
        mods, notes = models.spectre_trigger_mods([group])
        assert mods == [{**models.raw_mod("Damage", "MORE", 400.0, tag=ENTRY, minion=True), "group": 1}]
        assert notes[0]["value"] == "x5.000"


def test_the_bat_keeps_pobs_rate_and_the_breach_tb_is_a_gap():
    mods, notes = models.spectre_trigger_mods([spectre(1, BAT, at(BAT, "GSDesertBatZap"))])
    assert mods == [] and notes[0]["value"] == "PoB's rate kept" and "TBDesertBatZap" in notes[0]["basis"]
    mods, notes = models.spectre_trigger_mods([spectre(1, BREACH, at(BREACH, "TBBreachElitePaleLightningBoltSpammableLeft"))])
    assert mods == [] and notes[0]["value"] == "0 (not in PoB's data)"


def test_other_skills_and_the_forbid_switch():
    assert models.spectre_trigger_mods([spectre(1, PALE, at(PALE, "TeleportHellscapePaleElite"))]) == ([], [])
    gs = [spectre(1, PALE, at(PALE, "GSHellscapePaleEliteBoltImpact"))]
    assert models.spectre_trigger_mods(gs, {ENTRY}) == ([], [])
    # spectre_stat_mods carries them, and forbidding MECH139's entry leaves this one
    assert models.spectre_stat_mods(gs)[0] == models.spectre_trigger_mods(gs)[0]
    assert models.spectre_stat_mods(gs, {models.SPECTRE_ENTRY})[0] == models.spectre_trigger_mods(gs)[0]


def test_a_cooldown_pair_or_a_different_hit_gets_no_number():
    text = ('skills["TBX"] = {\n\tcastTime = 2,\n\tbaseMods = {\n\t\tskill("cooldown", 4),\n\t},\n\tstatSets = {\n'
            '\t\tconstantStats = {\n\t\t\t{ "generic_skill_trigger_skills_with_id", 1 },\n\t\t},\n}\n'
            'skills["GSX"] = {\n\tcastTime = 1,\n\tstatSets = {\n\t\tconstantStats = {\n'
            '\t\t\t{ "generic_skill_trigger_id", 1 },\n\t\t},\n}\n')
    info = models.spectre_trigger_info(text)
    assert info["TBX"]["cooldown"] == 4.0 and info["TBX"]["fires"] == 1 and info["GSX"]["fired_by"] == 1
    assert not info["TBX"]["damage"] and info["GSX"]["sig"] == ((), None, 0.0, 0.0)


def test_ruzhans_trap_scores_its_tornado_hits_and_rows_the_swords_landing_hit():
    trap = next(c for c in models.DJINN_COMMANDS if c.name == "Ruzhan's Trap")
    assert trap.sets == (3,) and trap.row_sets == (1,)
    hits, how, rows = models.ruzhan_trap_hits(1.0)
    runes = 8 * (1.8 / 5) ** 2
    assert hits == pytest.approx(runes * 4 / 0.7) and "level 2" in rows and "half the runes" in rows
    assert models.ruzhan_trap_hits(10.0)[0] == pytest.approx(8 * 4 / 0.7)  # every rune under a huge boss
    tornado = {3: {"AverageHit": 500.0, "Cooldown": 8.0}, 1: {"AverageHit": 1220.0}}
    dps, mods, notes, presses = models.djinn_commands_model([(trap, tornado)], 0.0, radius=(1.0, "a 1 m boss"))
    assert dps == pytest.approx(500.0 * hits / 8.0, rel=1e-3) and "Ruzhan's Trap" in presses
    assert "landing hit (stat set 1, aimed at the boss): 1,220 a use, 152.5 DPS more" in notes[0]["basis"]
    # a row_sets hit never counts as the use's own hit (no tornado hit: nothing to score)
    dps, _, notes, _ = models.djinn_commands_model([(trap, {3: {}, 1: {"AverageHit": 1220.0}})], 0.0)
    assert dps == 0.0 and "PoB gave no hit" in notes[0]["basis"]


class _Tree:
    """A two-class tree: Witch (Lich / Abyssal Lich, one start node) and Ranger, a Lich notable Abyssal Lich swaps."""

    def __init__(self, variants):
        self.classes = {"Witch": ["Lich", "Abyssal Lich"], "Ranger": ["Deadeye"]}
        self.tree = {"classes": [{"name": "Witch", "ascendancies": [{"name": "Lich", "startNode": 1},
                                                                     {"name": "Abyssal Lich", "startNode": 1}]},
                                 {"name": "Ranger", "ascendancies": [{"name": "Deadeye", "startNode": 2}]}],
                     "nodes": [{"id": 10, "name": "Lich Notable", "type": "Notable", "ascendancy": "Lich",
                                "variants": variants},
                               {"id": 11, "name": "Plain", "type": "Notable", "variants": {}}]}


def test_an_ascendancy_keyed_variant_is_that_ascendancys_alone():
    from builder.request.constraints import ascendancy_class, passive_rules

    data = _Tree({"Abyssal Lich": {"name": "Abyssal Notable", "stats": ["x"]}})
    assert ascendancy_class(data, "Abyssal Lich") == "Witch" and ascendancy_class(data, "Nope") is None
    rules = passive_rules(data)
    assert rules["Lich Notable"]["ascendancies"] == ["Lich"]  # Abyssal Lich gets the other in its place
    assert rules["Abyssal Notable"] == {"ascendancies": ["Abyssal Lich"], "classes": ["Witch"],
                                        "note": "Abyssal Lich gets it in place of Lich Notable"}
    assert "Abyssal Lich gets Abyssal Notable in its place" in rules["Lich Notable"]["note"]
    # no variant: the group shares it, as before
    assert passive_rules(_Tree({}))["Lich Notable"]["ascendancies"] == ["Abyssal Lich", "Lich"]


def test_node_as_prefers_the_class_then_the_ascendancy_variant():
    from builder.search.context import Context

    node = {"name": "Base", "variants": {"Witch": {"name": "W"}, "Abyssal Lich": {"name": "A"}}}
    assert Context.node_as(node, "Witch", "Abyssal Lich")["name"] == "W"  # PoB's PassiveSpec order: class first
    assert Context.node_as(node, "Ranger", "Abyssal Lich")["name"] == "A"
    assert Context.node_as(node, "Ranger", "Deadeye")["name"] == "Base"


def test_a_spectres_summon_skill_gets_a_gap_note_only():
    summons = models.spectre_summon_skills()
    assert summons["SSMJellyfishNettlerMinions"] == 9 and summons["MudBurrowerMaggotSummon"] == 4
    mid = next(m for m, (sk, _) in models.monster_skill_lists().items() if "SSMJellyfishNettlerMinions" in sk)
    group = spectre(1, mid, at(mid, "SSMJellyfishNettlerMinions"))
    mods, notes = models.spectre_stat_mods([group])
    summon = [n for n in notes if n["entry"] == models.SPECTRE_SUMMON_ENTRY]
    assert mods == [] and len(summon) == 1 and summon[0]["value"] == "0 (not scored)"
    assert [n for n in models.spectre_stat_mods([group], {models.SPECTRE_ENTRY})[1]
            if n["entry"] == models.SPECTRE_SUMMON_ENTRY] == summon


def test_hailstorm_and_stormblast_falls_are_cut_like_comets():
    from builder.ledger import coverage

    assert models.DELAYED_LANDING["Hailstorm Rounds"] == 0.3 and models.DELAYED_LANDING["Stormblast Bolts"] == 0.15
    covered = coverage.stat_entries()
    for skill in ("Hailstorm Rounds", "Stormblast Bolts"):
        assert coverage.stat_covered(covered, "siege_cascade_fall_time_ms", skill) == (
            "model", "model-mech141-delayed-landing-falls")
        assert coverage.gem_stat_pattern_entry("siege_cascade_fall_time_ms", skill) is None
    stats = {"_boss": models.bosses.DEFAULT}
    main = models.Skill(name="Hailstorm Rounds") if "name" in models.Skill.__dataclass_fields__ else None
    if main is not None:
        mods, notes = models.delayed_landing_model(main, stats, 1.0)
        still = models.bosses.still_there(stats, 1.0, 0.3)[0]
        assert (mods == []) == (still >= 1 - 1e-9)


def test_a_shotgun_main_stands_point_blank_in_pobs_distance_too():
    from builder.search import conditions

    shotgun = {"_main_types": {"Attack", "Projectile"}, "_main_skill": "Fragmentation Rounds", "PresenceRadius": 30}
    assert conditions._boss_distance([], shotgun)[0] == conditions.MELEE_DISTANCE * 10
    assert "shotgun" in conditions._boss_distance([], shotgun)[1]
    plain = {**shotgun, "_main_skill": "Lightning Arrow"}
    assert conditions._boss_distance([], plain)[0] == conditions.RANGED_DISTANCE * 10
    chosen = {**shotgun, "_distance_choice": (4.0, "the search's pick")}  # the search's own choice still wins
    assert conditions._boss_distance([], chosen)[0] == 40.0


def test_side_spells_crits_feed_critical_weakness_on_spell_crit(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (R10 MECH146: these pin the 0.5 rules; tests/test_mech146.py the 1.0)
    line = ["Critical Hits with Spells apply 2 Stacks of Critical Weakness"]
    attack = models.Skill(name="Bow Shot", attack=True) if "attack" in models.Skill.__dataclass_fields__ else None
    stats = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 50.0}
    alone = models.critical_weakness_stacks(line, [], stats, attack, 5.0)
    assert alone[0] == 0.0 and "isn't a spell" in alone[1]
    with_side = models.critical_weakness_stacks(line, [], stats, attack, 5.0, side_spell_crits=[("Arc", 0.5)])
    assert with_side[0] == pytest.approx(2 * 0.5 * models.CRIT_WEAKNESS_SECONDS) and "Arc 0.50/s" in with_side[1]
    capped = models.critical_weakness_stacks(line, [], stats, attack, 5.0, side_spell_crits=[("Arc", 10.0)])
    assert capped[0] == models.CRIT_WEAKNESS_MAX


def test_roar_evidence_reads_a_roar_on_the_weapon_swap(monkeypatch):
    from builder.search import conditions

    class Fake:
        def call(self, name, **_):
            if name == "activeSkills":
                return {"skills": []}
            if name == "facts":
                return {"items": [{"slot": "Weapon 1 Swap", "type": "Talisman"}, {"slot": "Weapon 1", "type": "Spear"}]}
            raise AssertionError(name)

    seen = []
    monkeypatch.setattr(models, "roar", lambda skills, swap=frozenset(): seen.append(set(swap)) or (None, False))
    cond = object.__new__(conditions.Conditions)
    cond.build, cond.main_types = Fake(), {"Attack"}
    assert cond.roar_evidence() is None and seen == [{"Talisman"}]
