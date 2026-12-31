"""(MECHR60, FRESH_AUDIT C6) The boss presets' game tables hold 1.0's rows (game 27491293) beside 0.5's, and every reader
takes the ones the rules in force ask for (builder/data/boss_tables.py). Pure: no PoB."""
from __future__ import annotations

import json

import pytest

from builder.data import boss_tables
from builder.search import boss_hits, bosses, models

FILES = ("boss_skill_hits", "boss_skill_areas", "boss_area_centres", "boss_minion_penalty")
KULEMAK, ABERRATION, PHASE1 = "Vessel of Kulemak", "The Aberration", "Atziri, the Red Queen"
OLD_SLAM, NEW_SLAM, BASIC = "MASKulemakMeleeTriggeredSlam", "GAKulemakMeleeTriggeredSlam", "MeleeAtAnimationSpeedBoss"
BASIC_BOSSES = ("The Raven Trickster", ABERRATION, KULEMAK, PHASE1, "Atziri, the Fell Serpent")


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")


def _hit(name, skill):
    return next((r["hit"]["Physical"][0] for r in boss_hits.skill_hits(name) if r["id"] == skill), None)


def test_1_0_rows_for_kulemak_and_the_aberration(rules10):
    base = 353.67 * 5.32  # (the level-82 monster damage x KulemakBoss's DamageMultiplier)
    assert _hit(KULEMAK, OLD_SLAM) == pytest.approx(0.8 * base, abs=0.1)
    assert _hit(KULEMAK, NEW_SLAM) == pytest.approx(1.5 * base, abs=0.1)
    assert _hit(ABERRATION, BASIC) == pytest.approx(353.67 * 3.2 * 1.8, abs=0.1)
    # the strongest of the basic attack's eight parts, 1.0's as 0.5's: Kulemak's biggest ordinary Physical hit stays
    assert _hit(KULEMAK, BASIC) == pytest.approx(1.8 * base, abs=0.1)
    assert boss_hits.hit_sizes(KULEMAK)["Physical"] == pytest.approx(0.65 * 1.8 * base, abs=0.1)
    assert models.boss_skill_areas(KULEMAK)[NEW_SLAM]["shape"] == "rectangle"
    assert bosses.area_centre_rows(KULEMAK)[NEW_SLAM]["origin"] == "caster_bone"
    assert bosses.monster_attack_crit("KulemakBoss") == 5


def test_0_5_rows_under_the_0_5_rules(rules05):
    base = 353.67 * 5.32
    assert _hit(KULEMAK, OLD_SLAM) == pytest.approx(base, abs=0.1) and _hit(KULEMAK, NEW_SLAM) is None
    assert _hit(ABERRATION, BASIC) == pytest.approx(353.67 * 4.0 * 1.8, abs=0.1)
    assert NEW_SLAM not in models.boss_skill_areas(KULEMAK) and NEW_SLAM not in bosses.area_centre_rows(KULEMAK)
    assert all(BASIC not in models.boss_minion_penalty(n) for n in BASIC_BOSSES)
    assert models.boss_minion_penalty(PHASE1)["MPSAtziriBloodSpearPulse"] == 50


def test_the_basic_attack_of_five_bosses_hits_minions_twice_as_hard_in_1_0(rules10, monkeypatch):
    for name in BASIC_BOSSES:
        assert models.boss_minion_penalty(name)[BASIC] == 100, name
    assert "MPSAtziriBloodSpearPulse" not in models.boss_minion_penalty(PHASE1)
    assert models.boss_minion_penalty("The King in the Mists")["GAVoodooKingVineCascadeBig"] == 300  # (unchanged)
    # one minion that lives through the attack once but not twice dies sooner
    life = 1.5 * 0.65 * 353.67 * 5.32 * 1.8
    args = ({}, life, 0.0, {"melee": True, "range": 12.0}, "Skeletal Warrior Minion", KULEMAK, 1.0, 1.0, 3.0, 0.0)
    now = models.minion_boss_kills(*args)[0]
    monkeypatch.setattr(models, "_BOSS_MINION_PENALTY", {})
    assert now > models.minion_boss_kills(*args)[0] > 0


def test_switching_the_rules_switches_every_table(monkeypatch):
    seen = {}
    for rules in ("1.0", "0.5", "1.0"):
        monkeypatch.setenv("POE2_RULES", rules)
        got = (_hit(KULEMAK, OLD_SLAM), boss_hits.mean_hits(KULEMAK)["Physical"], len(models.boss_skill_areas(KULEMAK)))
        assert seen.setdefault(rules, got) == got
    assert seen["1.0"] != seen["0.5"]


@pytest.mark.parametrize("name", FILES)
def test_each_file_changes_only_the_rows_1_0_changed(name):
    path = boss_tables.Path(boss_tables.__file__).resolve().parent / f"{name}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    old, new = boss_tables._presets(name, False), boss_tables._presets(name, True)
    assert old == data["presets"] and "27491293" in data["_source_10"]
    rows = lambda table, p: ({r["id"]: r for r in table[p]} if isinstance(table.get(p), list) else table.get(p, {}))
    for preset in set(old) | set(new):
        a, b, changed = rows(old, preset), rows(new, preset), data["presets_10"].get(preset, {})
        moved = {i for i in set(a) | set(b) if a.get(i) != b.get(i)}
        assert moved == set(changed), (preset, moved)  # (no listed row repeats 0.5's)
        assert {i for i, row in changed.items() if row is None} == set(a) - set(b)


def test_the_animation_lengths_are_1_0s():
    """(MECHR60) builder/data/anim_lengths.json is made from the 1.0 files: the Hooks monster's basic attack is 1.6 s now."""
    data = models.anim_lengths()
    assert data["snapshot"] == "snapshot-27643583"
    row = data["monsters"]["Metadata/Monsters/LeagueRitual/DryadFaction/HooksMonster/HooksMonster"]["MeleeAtAnimationSpeed"]
    assert row["ms"] == 1600 and row["table_ms"] == 1500
