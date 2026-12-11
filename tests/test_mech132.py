"""MECH132: the two Culling Strike OVERCOUNTS (SYNERGY3 / SYNERGY2's other_culler, SEARCH60's unticked main)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import bosses, conditions as c
from builder.search.assumptions import Assumptions
from builder.search.objective import Objective


def test_a_side_cull_used_zero_times_saves_nothing():
    """A side skill with PoB's Cull that is used 0 times a second (other_culler's rated uses) Culls never: the scale
    is 0, or the main skill's own smaller Cull's share where it has one (before: PoB's whole price, an OVERCOUNT)."""
    mult = 1 / 0.95  # (5%; T = 1e7 / 1e6 = 10 s)
    other = {"name": "Glacial Cascade", "mult": mult, "hits": 0.0, "hitDps": 0.0, "split": {}, "rated": True,
             "uses_how": "0 presses*"}
    scale, how, conf = c.cull_window_scale(mult, 1.0, 1e7, 1e6, 5.0, 1e6, 0.0, None, 0.0, None, other)
    assert scale == 0.0 and conf == "MEDIUM" and "Glacial Cascade" in how and "used 0 times" in how
    main = 1 / 0.96  # (its own 4% at 10 hits/s: 4% - 1% = 3% saved)
    scale, how, _ = c.cull_window_scale(mult, main, 1e7, 1e6, 10.0, 1e6, 0.0, None, 0.0, None, other)
    own = c.cull_window_scale(main, main, 1e7, 1e6, 10.0, 1e6, 0.0)[0]
    assert scale == pytest.approx(own * (main - 1) / (mult - 1)) and "main skill's own" in how
    # (an unrated 0, the old shape, keeps PoB's price, labelled LOW, as before)
    assert c.cull_window_scale(mult, 1.0, 1e7, 1e6, 5.0, 1e6, 0.0, None, 0.0, None,
                               {k: v for k, v in other.items() if k != "rated"})[::2] == (1.0, "LOW")


def _assumptions(rates, choices=None, stats=None, skill_dps=None):
    class FakeBuild:
        def __init__(self):
            self.stats = {"FullDPS": 1e6, "SkillDPS": skill_dps or []}
            self.objective = SimpleNamespace(press_choices=choices or {}, whole_scales={}, cull_scale=1.0)
            self.ctx = SimpleNamespace(request=SimpleNamespace(boss=bosses.DEFAULT))
            self.equipped = {}

        def groups(self):
            return [{"index": 1, "gems": [{"name": "Spark"}], "fullDPS": True},
                    {"index": 2, "gems": [{"name": "Glacial Cascade"}], "fullDPS": True}]

        def main_group(self):
            return {"index": 1}

        def call(self, what, **_):
            if what == "useRates":
                return {"rates": rates}
            if what == "cullSplit":
                return {"critical": 0.0, "regular": 0.0, "inc": 1.0, "critChance": 0.0}
            return dict(stats or {})

    a = Assumptions.__new__(Assumptions)
    a.build = FakeBuild()
    return a


def test_other_culler_reads_the_side_skills_uses_not_its_speed():
    """other_culler's hits are the side skill's uses (skill_use_rate: cooldown, duration, the press choice, else 0) x
    hit chance, not its attack speed (SYNERGY3: pressed 0 times, it culled for the whole build, up to +2.7%)."""
    from builder.search import models
    mult = 1 / 0.95
    row = {"index": 2, "name": "Glacial Cascade", "speed": 3.0, "hitChance": 80.0, "cullMultiplier": mult,
           "hitDPS": 100.0}
    found = _assumptions([row]).other_culler(mult)
    assert found["rated"] and found["hits"] == 0.0 and "0 presses" in found["uses_how"]
    found = _assumptions([row], {"Glacial Cascade": 0.5}).other_culler(mult)
    assert found["hits"] == pytest.approx(0.5 * 0.8)
    found = _assumptions([dict(row, cooldown=4.0)]).other_culler(mult)  # (on its cooldown, capped at its speed)
    assert 0 < found["hits"] <= 0.25 * 0.8 + 1e-9
    found = _assumptions([dict(row, spell=True, triggered=True)]).other_culler(mult)  # (PoB's trigger rate)
    assert found["hits"] == pytest.approx(3.0 * 0.8)
    assert models.press_choices(_assumptions([row], {"Glacial Cascade": 0.5}).build) == {"Glacial Cascade": 0.5}
    # (of two side skills with PoB's multiplier, the one landing the most hits)
    two = [row, dict(row, index=3, name="Ice Strike", cooldown=1.0)]
    assert _assumptions(two).other_culler(mult)["name"] == "Ice Strike"


def test_an_unticked_mains_cull_is_priced_at_the_time_it_saves():
    """SEARCH60 (an OVERCOUNT on references and imports): with the main group not ticked into Full DPS, PoB builds no
    Full Culling DPS entry; the main's own CullMultiplier is now rescaled the same way (cull_scale), so the main-skill
    score (objective.main_cull) drops PoB's whole price where the Cull saves less."""
    boss = bosses.DEFAULT
    m = 1 / 0.95
    dps = c.boss_pool(boss) / 10  # (a 10 s fight)
    stats = {"CombinedDPS": dps * m, "CullMultiplier": m, "Speed": 1.0, "HitChance": 100.0, "TotalDPS": dps,
             "TotalDotDPS": 0.0, "FullDPS": 0.0}
    a = _assumptions([], stats=stats)
    a.build.stats = {"FullDPS": 0.0, "SkillDPS": []}
    a.build.groups = lambda: [{"index": 1, "gems": [{"name": "Spark"}]}]
    notes = a.cull_window()
    expect = c.cull_window_scale(m, m, c.boss_pool(boss), dps, 1.0, dps, 0.0, None,
                                 bars=c.life_bars(boss))[0]
    assert a.build.objective.cull_scale == pytest.approx(expect) and expect < 1.0
    assert "isn't in Full DPS" in notes[0]["basis"]
    objective = Objective.__new__(Objective)
    objective.cull_scale = a.build.objective.cull_scale
    assert objective.main_cull(stats) == pytest.approx((1 + (m - 1) * expect) / m)
    # (no Cull on the main: nothing read, nothing set)
    a = _assumptions([], stats=dict(stats, CullMultiplier=1.0, CombinedDPS=dps))
    a.build.stats = {"FullDPS": 0.0, "SkillDPS": []}
    a.build.groups = lambda: []
    assert a.cull_window() == [] and a.build.objective.cull_scale == 1.0


def test_other_culler_rates_a_companions_group_at_its_minions_own_attacks():
    """(MODEL12; SCOREDRIFT1, a small UNDERCOUNT since TRAIN 168-170) a tamed Companion attacks on its own: its group's
    Cull lands at the minion's own uses (useRates minionSpeed) x its hit chance, not at the group's presses (0)."""
    mult = 1 / 0.95
    row = {"index": 2, "name": "Tamed Companion", "speed": 0.0, "hitChance": 100.0, "cullMultiplier": mult,
           "hitDPS": 100.0, "minionSpeed": 1.6, "minionHitChance": 90.0}
    found = _assumptions([row]).other_culler(mult)
    assert found["hits"] == pytest.approx(1.6 * 0.9) and "minion" in found["uses_how"]
    found = _assumptions([dict(row, minionSpeed=None)]).other_culler(mult)  # (no minion read: the presses, as before)
    assert found["hits"] == 0.0
