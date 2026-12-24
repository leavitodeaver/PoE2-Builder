"""(R10 MECHR67) Patch 1.0.1's changes to skills we model by hand, read from its export (game 27643583) or its notes. No PoB."""

import dataclasses
import json
import math
from types import SimpleNamespace

import pytest

from builder.search import bosses, live_stats, models, r10_gemr1


@pytest.fixture
def rules10(monkeypatch):
    from builder import rules10 as rules

    monkeypatch.setattr(rules, "on", lambda: True)


def export(monkeypatch, held):
    """The newest export holds these stat sets with these constants: {stat set: {stat: value}}."""
    monkeypatch.setattr(live_stats, "_folder", lambda: "made up")
    monkeypatch.setattr(live_stats, "_constants", lambda folder, name: held.get(name))
    monkeypatch.setattr(live_stats, "_series", lambda folder, name, stat: {})


BOMB = "ClusterTrapBombletPlayer"
BEFORE_101 = {BOMB: {r10_gemr1.CLUSTER_TRAP_WAIT_STAT: 1500.0}}
FROM_101 = {BOMB: {"base_skill_detonation_time": 3000.0}}


# --- a stat a patch takes off a skill ---
def test_a_stat_gone_from_a_set_the_export_holds(monkeypatch):
    export(monkeypatch, {"X": {"other": 1.0}})
    assert live_stats.value("X", "lost", 7.0) == 7.0  # (as before: a misnamed stat answers the typed number)
    assert live_stats.value("X", "lost", 7.0, gone=0.0) == 0.0
    assert live_stats.value("Y", "lost", 7.0, gone=0.0) == 7.0  # (the export lacks the whole set: nothing known)


def test_cyclones_end_row_goes_with_the_stat(rules10, monkeypatch):
    stat = "channel_end_duration_as_%_of_use_time"
    export(monkeypatch, {"CyclonePlayer": {"unused": 1.0}, "BladePlungePlayer": {stat: 80.0}})
    assert r10_gemr1.channel_end_row_pct("Cyclone") == 0 and r10_gemr1.channel_end_row_pct("Blade Plunge") == 80
    assert r10_gemr1.channel_end_note(SimpleNamespace(), "Cyclone", 2.0) == []
    assert r10_gemr1.channel_end_row_factor("Cyclone", 2.0, 0.3, dual=True) == 1.0


# --- Cluster Trap: when its bombs go off ---
def test_without_a_detonator_the_bombs_lie_their_whole_fuse(monkeypatch):
    for held in (BEFORE_101, FROM_101):
        export(monkeypatch, held)
        assert r10_gemr1.cluster_trap_delay(1.0, 0.0)[0] == pytest.approx(3.0)  # (was a mean of 1.5 and 3)
        assert r10_gemr1.cluster_trap_delay(0.85, 0.0)[0] == pytest.approx(2.55)
    assert "no Detonator skill" in r10_gemr1.cluster_trap_delay(1.0, 0.0)[1]


def test_a_detonator_sets_them_off_after_the_wait_and_at_once_from_1_0_1(monkeypatch):
    export(monkeypatch, BEFORE_101)
    before, how = r10_gemr1.cluster_trap_delay(1.0, 0.5)
    assert before == pytest.approx(1.5 + (1 - math.exp(-0.75)) / 0.5) and "from 1.50 s on" in how
    export(monkeypatch, FROM_101)
    after, how = r10_gemr1.cluster_trap_delay(1.0, 0.5)
    assert after == pytest.approx((1 - math.exp(-1.5)) / 0.5) and "s on (" not in how
    assert after < before < 3.0
    assert r10_gemr1.cluster_trap_delay(1.0, 1000.0)[0] == pytest.approx(0.001, abs=1e-4)  # (nonstop: at once)
    export(monkeypatch, BEFORE_101)  # (a fuse shorter than the wait: a Detonator can't lengthen it)
    assert r10_gemr1.cluster_trap_delay(0.4, 5.0)[0] == pytest.approx(1.2)


def test_the_build_s_own_detonators_give_the_rate(rules10, monkeypatch):
    from builder.preview import infiltrator

    export(monkeypatch, FROM_101)
    asked = []
    monkeypatch.setattr(bosses, "hit_radius", lambda s: (0.3, "r"))
    monkeypatch.setattr(bosses, "still_there", lambda s, r, d: (asked.append(d), (0.8, "there"))[1])
    rows = {"setRates": {"sets": [{"label": "Trap", "TotalDPS": 2.5}, {"label": "Projectiles", "TotalDPS": 0.9}]},
            "useRates": {"rates": [{"detonationTimeMod": 1.0}]}}
    asm = SimpleNamespace(build=SimpleNamespace(call=lambda what, **kw: rows[what]))
    main = SimpleNamespace(name="Cluster Trap", stat_set="Trap", group=1)
    parts = ["Explosive Shot 0.50/s (a Detonator)", "Flame Wall 1.00/s (a Detonator by Leave No Trace)"]
    monkeypatch.setattr(infiltrator, "_detonators", lambda build, m: (0.5, 1.0, parts))
    _, notes = r10_gemr1.cluster_trap_for(asm, main, {"index": 1}, {"AreaOfEffectMod": 1.0})
    assert asked == [pytest.approx((1 - math.exp(-1.5)) / 0.5)]  # (Leave No Trace's added ones are for grenades: not here)
    assert "Detonators: Explosive Shot 0.50/s (a Detonator)." in notes[0]["basis"] and "Flame Wall" not in notes[0]["basis"]
    monkeypatch.setattr(infiltrator, "_detonators", lambda build, m: (0.0, 0.0, []))
    _, notes = r10_gemr1.cluster_trap_for(asm, main, {"index": 1}, {"AreaOfEffectMod": 1.0})
    assert asked[-1] == pytest.approx(3.0) and "Detonators:" not in notes[0]["basis"]


# --- Concussive Trap's third part under its new name ---
@pytest.mark.parametrize("label, words", [("Embers", "cone counted on the boss"), ("Projectiles", "one explosion, at the boss's own")])
def test_concussive_traps_ignited_part_by_either_name(label, words):
    trap = models.Skill(models.CONCUSSIVE_TRAP, 1)
    sets = [{"label": "Shockwave", "TotalDPS": 4.80}, {"label": "Icy Blast", "TotalDPS": 50.16}, {"label": label, "TotalDPS": 11.95}]
    mods, notes = models.ailment_set_model(trap, "Icy Blast", sets, {"Freeze": 0.4, "Ignite": 0.5}, "test")
    more = next(m["value"] for m in mods if m["name"] == "DPS")
    assert 1 + more / 100 == pytest.approx((4.80 + 50.16 * 0.4 + 11.95 * 0.5) / 50.16, rel=1e-4)
    assert notes[0]["set_shares"] == {"Shockwave": 1.0, "Icy Blast": 0.4, label: 0.5} and words in notes[0]["basis"]
    # scored on that set with nothing Ignited: steered off it as before
    mods, _ = models.ailment_set_model(trap, label, sets, {}, "test")
    more = next(m["value"] for m in mods if m["name"] == "DPS")
    assert 1 + more / 100 == pytest.approx(4.80 / 11.95 * models.FIRESTORM_BOLTS_MARGIN, rel=1e-4)


# --- Queen's Procession's 2 Impales ---
QP = models.QUEENS_PROCESSION
MAIN_ROW = {"TotalDPS": 400.0, "AverageHit": 200.0, "HitChance": 100.0, "LedgerImpaleExtract": 1.0, "LedgerImpaleCount": 1.0,
            "LedgerImpaleEffect": 1.0}  # 2 hits a second, each Extracting one Impale; it Impales nothing itself
SWARM = {"name": QP, "TotalDPS": 100.0, "AverageHit": 50.0, "speed": 2.0, "cooldown": 0.33, "HitChance": 100.0,
         "CritChance": 0.0, "PhysicalHitAverage": 100.0, "LedgerImpaleChance": 100.0, "LedgerImpaleChanceCrit": 100.0,
         "LedgerImpaleCount": 2.0, "LedgerImpaleEffect": 3.0, "LedgerImpaleExtract": 0.0}  # each Impale: 30% x 3 x 100 = 90


def swarm_build(row=SWARM, bout=None):
    groups = [{"index": 1, "enabled": True, "skills": [{"name": "Whirling Slash"}], "gems": []},
              {"index": 4, "enabled": True, "skills": [{"name": QP}], "gems": []}]

    def call(what, **kw):
        if what == "useRates":
            return {"rates": [dict(row)] if 4 in kw["indices"] else []}
        return dict(MAIN_ROW) if what == "stats" else {"groups": groups, "disabled": []}

    return SimpleNamespace(call=call, groups=lambda: groups, main_group=lambda: groups[0], stats={"TotalDPS": 400.0},
                           ctx=SimpleNamespace(level=90), objective=None, queens_procession_bout=bout)


@pytest.fixture
def swarm(rules10, monkeypatch):
    from builder.search import assumptions, conditions

    monkeypatch.setattr(models, "press_choices", lambda build: None)
    monkeypatch.setattr(models, "minion_impale_sources", lambda build: [], raising=False)
    monkeypatch.setattr(assumptions, "minion_impale_sources", lambda build: [])
    monkeypatch.setattr(assumptions, "crystal_impale_sources", lambda *a, **k: [])
    monkeypatch.setattr(assumptions, "pob_disabled", lambda build: set())
    monkeypatch.setattr(assumptions, "impale_poisoned_share", lambda build: (0.0, ""))
    monkeypatch.setattr(conditions, "skill_use_rate", lambda rate, choices, *a, **k: (2.0, "nonstop"))
    return assumptions


def test_the_swarms_impales_count_only_while_it_sprints(swarm):
    main = models.Skill("Whirling Slash", 1)
    # not sprinting (the default): none of its Impales, though PoB lists the skill at a use rate
    build = swarm_build(bout=(1.0, False, True))
    assert swarm.impale(build, main, [])[1] == 0
    # what sprinting would be worth: 1 hit a second x 2 Impales, all Extracted by the main's 2 hits a second: 2 x 90
    assert build.queens_procession_impales == pytest.approx(180.0)
    assert swarm.impale(swarm_build(bout=(1.0, True, True)), main, [])[1] == pytest.approx(180.0)
    # more Impales than the main can Extract: held to its 2 a second
    build = swarm_build(bout=(5.0, False, True))
    assert swarm.impale(build, main, [])[1] == 0 and build.queens_procession_impales == pytest.approx(180.0)


def test_the_other_side_impale_readers_hold_it_too(swarm):
    from builder.preview import vortex

    assert vortex.impale_inflow_rows(swarm_build(bout=(1.0, False, True))) == []
    assert vortex.impale_inflow_rows(swarm_build(bout=(1.0, True, True))) == [(QP, 1.0, pytest.approx(2.0))]
    assert models.queens_procession_uses(SimpleNamespace(), QP, 3.0) == 0.0  # (never priced: it doesn't sprint)
    assert models.queens_procession_uses(SimpleNamespace(), "Spearfield", 3.0) == 3.0


def test_the_swarm_sprints_when_its_impales_pay_for_the_main_skills_time(rules10):
    stats = {"StunThreshold": 1e5}
    row = {"name": QP, "TotalDPS": 100.0, "speed": 2.0, "cooldown": 0.33}  # 50 a hit
    alone = models.queens_procession_model(90, stats, 1000.0, pob_row=row)[0]
    share_rate, played = alone["bout"]
    assert alone["added"] == 0 and alone["value"] == 0 and not played and share_rate > 0
    paid = models.queens_procession_model(90, stats, 1000.0, pob_row=row, impales=5000.0)[0]
    assert paid["bout"] == (share_rate, True) and paid["added"] < 0  # (the main skill's lost seconds)
    assert paid["value"] == pytest.approx(5000.0 + paid["added"], abs=0.1) and "Extract its Impales" in paid["play"]
    poor = models.queens_procession_model(90, stats, 1000.0, pob_row=row, impales=1.0)[0]
    assert poor["added"] == 0 and not poor["bout"][1] and "would add 1 DPS" in poor["basis"]


def test_on_1_0_0s_row_nothing_is_added_and_its_hits_dont_extract(swarm):
    old = {**SWARM, "LedgerImpaleChance": 0.0, "LedgerImpaleChanceCrit": 0.0, "LedgerImpaleCount": 1.0, "LedgerImpaleExtract": 1.0}
    build = swarm_build(old)
    me = SimpleNamespace(build=build, grant_mods=[], cut_entries=lambda cuts: None)
    build.queens_procession_impales = 5000.0  # (left from another row: a swarm that doesn't Impale takes none of it)
    real = build.call
    build.call = lambda what, **kw: {"StunThreshold": 1000.0} if what == "stats" and "Armour" in kw["fields"] else (
        {"SkillDPS": []} if what == "stats" and "SkillDPS" in kw["fields"] else real(what, **kw))
    rows = swarm.Assumptions.queens_procession_built(me, [{"group": 4, "name": QP}], [])
    assert build.queens_procession_bout[2] is False and "bout" not in rows[0] and "Impales" not in rows[0]["basis"]


# --- a stat a patch renames (A67-593) ---
MULTITRAP_ENTRY = "support-gem12-multitrap-less-damage"


def supported_trap(**support_stats):
    fields = {f.name: f for f in dataclasses.fields(models.Skill)}
    needed = {k: 0 for k, f in fields.items() if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING}
    return models.Skill(**{**needed, "name": "Fire Trap", "support_stats": support_stats, "level_stats": {}})


def multitraps_line(**support_stats):
    mods, notes = models.gem_stat_model([supported_trap(**support_stats)], stats={})
    return [m for m in mods if "Damage" in str(m)], [x for x in notes if x.get("entry") == MULTITRAP_ENTRY]


@pytest.mark.parametrize("stat, value", [("support_clustertrap_damage_+%_final", -30.0),  # (1.0.0c, game 27491293)
                                         ("support_multithrow_damage_+%_final", -20.0)])  # (1.0.1, game 27643583)
def test_multitraps_less_damage_is_counted_under_both_its_names(stat, value):
    mods, notes = multitraps_line(**{stat: value})
    assert len(mods) == 1 and len(notes) == 1, (mods, notes)
    assert f"{value:g}" in str(mods[0]) or f"{-value:g}% less" in str(mods[0]), mods
    assert multitraps_line(**{"support_other_damage_+%_final": value}) == ([], [])


@pytest.mark.parametrize("build, value", [("27491293", -30), ("27643583", -20)])
def test_each_exports_own_multitrap_stat_is_read(build, value):
    """The gem's real stats in the two exports, where this copy holds them: the entry must read one of them."""
    from builder import ROOT

    folder = next((p for p in sorted((ROOT / "data").glob(f"*{build}")) if (p / "tables" / "GrantedEffectStatSets.json").is_file()
                   and (p / "tables" / "Stats.json").is_file()), None)
    if folder is None:
        pytest.skip(f"no export of game {build} here")
    names = {r["_index"]: r["Id"] for r in json.loads((folder / "tables" / "Stats.json").read_bytes())}
    gem = next(r for r in json.loads((folder / "tables" / "GrantedEffectStatSets.json").read_bytes())
               if r["Id"] == "SupportMultiTrapPlayer")
    stats = {names[i]: v for i, v in zip(gem["ConstantStats"], gem["ConstantStatsValues"])}
    less = {k: v for k, v in stats.items() if k.endswith("_damage_+%_final")}
    assert list(less.values()) == [value]
    assert len(multitraps_line(**stats)[0]) == 1
