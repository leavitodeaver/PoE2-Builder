"""MECHB114: engine-free tests (TRAIN 168 rebase: MECHB107's pre-mitigation crit reading on a shield attack's hand)."""
import pytest

from builder.search import models


def test_premit_reads_the_offhand_of_a_shield_attack(monkeypatch):
    # (RAMP12 x MECHB107) a shield attack hits with the OFF hand only: its pre-mitigation crit is OffHand.<Type>StoredCritAvg
    monkeypatch.setattr(models, "META_ENERGY_PREMIT", True)
    stats = {"OffHand.PhysicalStoredHitAvg": 2_500.0, "OffHand.PhysicalStoredCritAvg": 6_000.0,
             "OffHand.PhysicalHitAverage": 2_000.0, "OffHand.PhysicalCritAverage": 5_000.0}
    typed, premit = models.premit_averages(stats)
    assert premit
    assert typed["Physical"] == pytest.approx((2_500.0, 6_000.0))


def test_splinter_life_stages_read_the_life_stat_and_time():
    support = {models.TOTEM_SPLINTER_STAT: 2, models.SPLINTER_ACTIONS_STAT: 1, models.SPLINTER_SPEED_STAT: -10,
               models.SPLINTER_DAMAGE_STAT: -20, models.SPLINTER_LIFE_STAT: -20}
    stages = models.splinter_life_stages(support)
    assert [m for m, _ in stages] == pytest.approx([1.0, 0.8, 0.64])
    span = [1.0, 2 / 0.9, 4 / 0.81]
    assert [s for _, s in stages] == pytest.approx([t / sum(span) for t in span])


def test_splinter_life_falls_back_to_the_damage_stat_and_none_without_the_support():
    stages = models.splinter_life_stages({models.TOTEM_SPLINTER_STAT: 2, models.SPLINTER_DAMAGE_STAT: -15,
                                          models.SPLINTER_SPEED_STAT: -7})
    assert [m for m, _ in stages] == pytest.approx([1.0, 0.85, 0.85 ** 2])
    assert models.splinter_life_stages({}) == []


def test_totem_boss_kills_weights_the_splinters_life(monkeypatch):
    from builder.search import assumptions
    seen = []

    def fake(defence, life, *a, **k):
        seen.append(life)
        return 1000.0 / life, "how"
    monkeypatch.setattr(assumptions, "boss_kills", fake)

    class Build:
        ctx = None
        def call(self, what, **kw):
            return {"input": {}} if what == "getConfig" else {}
    totem = models.Skill.of({"name": "Shockwave Totem", "group": 1, "totemLimit": 1,
                             "supportStats": {models.TOTEM_SPLINTER_STAT: 2, models.SPLINTER_LIFE_STAT: -20,
                                              models.SPLINTER_SPEED_STAT: -10, models.SPLINTER_ACTIONS_STAT: 1}})
    out = assumptions.totem_boss_kills(Build(), [totem], None, {"Shockwave Totem": {"totemLife": 1000.0}}, {"_boss": "x"})
    rate, how = out["Shockwave Totem"]
    stages = models.splinter_life_stages(totem.support_stats)
    assert rate == pytest.approx(sum(sh * 1000.0 / (1000.0 * m) for m, sh in stages))
    assert rate > 1.0 and "Splinter Totem" in how
    monkeypatch.setattr(models, "TOTEM_SPLINTER_LIFE", False)
    assert assumptions.totem_boss_kills(Build(), [totem], None, {"Shockwave Totem": {"totemLife": 1000.0}},
                                        {"_boss": "x"})["Shockwave Totem"][0] == pytest.approx(1.0)


def test_an_imported_fen_toad_tick_is_taken_off():
    from types import SimpleNamespace

    from builder.search import assumptions
    sets = []

    class Build:
        def groups(self):
            return [{"index": 3, "fullDPS": True, "label": "", "skills": [{"name": "Bursting Fen Toad"}]},
                    {"index": 4, "fullDPS": True, "label": "", "skills": [{"name": "Lightning Arrow"}]}]

        def set_group(self, **kw):
            sets.append(kw)
    me = SimpleNamespace(build=Build(), extra_groups=set(), UNTICK_SKILLS=assumptions.Assumptions.UNTICK_SKILLS,
                         UNTICK_WHY=assumptions.Assumptions.UNTICK_WHY)
    assert assumptions.Assumptions.untick_imported(me)
    assert sets == [{"index": 3, "fullDPS": False}]
    assert "on a Kill" in me.untick_notes[0]["basis"]
