"""REFBUILD2 row 2: Sandblast's Sand Disk hits Ignite / Bleed the boss too (refbuild2.disk_ailment_model). Pure."""
import pytest

from builder.search import refbuild2

ROW = {"label": "Sand Disk", "Speed": 0.5, "IgniteDPS": 2000.0, "IgniteStackPotential": 0.2, "IgniteStacksMax": 1,
       "BleedDPS": 300.0, "BleedStackPotential": 0.1, "BleedStacksMax": 1}


def test_no_hits_no_ailments():
    assert refbuild2.disk_ailment_model(ROW, 0.0, {}) == (0.0, None)


def test_a_non_stacking_ailment_adds_only_what_it_beats_the_builds_own_by():
    # 6.67 hits/s = 13.3x PoB's 0.5 uses: Ignite instance 2000 / 0.2 = 10,000, up min(1, 0.2 x 13.3) = 100%
    added, note = refbuild2.disk_ailment_model(ROW, 1 / 0.15, {"Ignite": 4000.0, "Bleed": 0.0})
    ign = 1.0 * (10000.0 - 4000.0)
    bleed = 1.0 * 3000.0  # 300 / 0.1, up min(1, 0.1 x 13.3) = 100%
    assert added == pytest.approx(ign + bleed, rel=1e-6)
    assert "only the strongest counts" in note["basis"]


def test_a_weaker_disk_ailment_adds_nothing():
    added, _ = refbuild2.disk_ailment_model({**ROW, "BleedDPS": 0}, 1 / 0.15, {"Ignite": 50000.0})
    assert added == 0.0


def test_partial_uptime_follows_the_disk_hits():
    # 1 hit/s = 2x PoB's uses: Ignite up 0.4
    added, _ = refbuild2.disk_ailment_model({**ROW, "BleedDPS": 0}, 1.0, {"Ignite": 0.0})
    assert added == pytest.approx(0.4 * 10000.0)


def test_a_stacking_ailment_counts_every_active_stack():
    row = {"Speed": 0.5, "BleedDPS": 600.0, "BleedStackPotential": 0.1, "BleedStacksMax": 3}
    # instance = 600 / min(0.3, 3) = 2000; active = min(0.1 x 2 x 3, 3) = 0.6 at 1 hit/s
    added, note = refbuild2.disk_ailment_model(row, 1.0, {"Bleed": 0.0})
    assert added == pytest.approx(1200.0)
    assert "stacks x 2,000" in note["basis"] and "none of its own" in note["basis"]


STACKING = {"Speed": 0.5, "BleedDPS": 600.0, "BleedStackPotential": 0.1, "BleedStacksMax": 3}  # inst 2000, active 0.6


def test_a_main_that_fills_the_shared_cap_gets_nothing_from_a_weaker_disk():
    """FIXUP13, AUDIT106 A67-500 (an OVERCOUNT): the cap > 1 branch added the disk's stacks over the build's own with
    the shared cap unread. A main already holding all 3 stacks at 2,500 each (stronger than the disk's 2,000) leaves the
    disk 0; an own DPS with no stack count is taken as filling the cap (the lower reading)."""
    assert refbuild2.disk_ailment_model(STACKING, 1.0, {"Bleed": 7500.0}, {"Bleed": 3.0})[0] == pytest.approx(0.0)
    assert refbuild2.disk_ailment_model(STACKING, 1.0, {"Bleed": 7500.0}, {"Bleed": 9.0})[0] == pytest.approx(0.0)
    assert refbuild2.disk_ailment_model(STACKING, 1.0, {"Bleed": 7500.0})[0] == pytest.approx(0.0)
    assert refbuild2.disk_ailment_model(STACKING, 1.0, {"Bleed": 7500.0}, {"Bleed": None})[0] == pytest.approx(0.0)


def test_a_weaker_disk_fills_only_the_cap_the_main_leaves_free():
    # own 1 stack: 2 free, the disk's 0.6 all fit; own 2.8: 0.2 free
    assert refbuild2.disk_ailment_model(STACKING, 1.0, {"Bleed": 2500.0}, {"Bleed": 1.0})[0] == pytest.approx(1200.0)
    assert refbuild2.disk_ailment_model(STACKING, 1.0, {"Bleed": 7000.0}, {"Bleed": 2.8})[0] == pytest.approx(400.0)


def test_a_stronger_disk_displaces_the_weaker_own_stacks_net_of_them():
    # own 3 stacks x 500 = 1,500: the disk's 0.6 x 2,000 go first, 2.4 own stacks stay: 1,200 + 1,200 - 1,500 = 900
    added, note = refbuild2.disk_ailment_model(STACKING, 1.0, {"Bleed": 1500.0}, {"Bleed": 3.0})
    assert added == pytest.approx(900.0)
    assert "strongest first" in note["basis"]
    # never above the cap-unread reading, never below 0
    assert 0.0 <= added <= 1200.0


def test_the_reader_gives_the_model_the_mains_own_stacks(monkeypatch):
    """FIXUP13 (A67-500): assumptions.sandblast_disk reads the main's Bleed stacks (PoB's BleedStackPotential x
    BleedStacksMax) for the shared cap; a main holding all 3 stacks of a stronger Bleed leaves the disk's Bleed 0."""
    from types import SimpleNamespace

    from builder.search import assumptions, mechr1, models

    class B(SimpleNamespace):
        def groups(self):
            return [{"index": 1, "enabled": True, "skills": [{"name": "Archon"}]},
                    {"index": 2, "enabled": True, "mainActiveSkill": 1,
                     "skills": [{"name": mechr1.SANDBLAST, "statSets": ["Base", "Sand Disk"]}]}]

        def call(self, method, **kw):
            if method == "groups":
                return {"mainSocketGroup": 1}
            if method == "useRates":
                return {"rates": [{"speed": 0.5, "totalDPS": 0.0, "duration": 6.0}]}
            if method == "setRates":
                return {"sets": [{"label": "Sand Disk", **STACKING}]}
            if method == "stats":
                return {"SkillDPS": []} if kw.get("fields") == ["SkillDPS"] else self.main
            return {}

    monkeypatch.setattr(models, "PLAYER_TIME", False)
    for main, want in (({"BleedDPS": 7500.0, "BleedStackPotential": 1.0, "BleedStacksMax": 3}, 0.0),
                       ({"BleedDPS": 2500.0, "BleedStackPotential": 1 / 3, "BleedStacksMax": 3}, None)):
        b = B(objective=SimpleNamespace(press_scales={mechr1.SANDBLAST: 1.0}), main=main)
        total, notes = assumptions.sandblast_disk(b, None, {"BleedDPS": main["BleedDPS"]})
        disk = [n for n in notes if n.get("entry") == refbuild2.DISK_AILMENT_ENTRY]
        if want == 0.0:
            assert total == pytest.approx(0.0) and "3.0 stacks x 2,500" in disk[0]["basis"]
        else:  # (1 own stack: the disk's stacks fit in the 2 left free)
            assert total > 0 and "1.0 stacks x 2,500" in disk[0]["basis"]
