"""MECHR58 row 1 (AUDIT106 21 Dec 12:55's leftover; an OVERCOUNT of the Herald of Chayula explosions): a Decay remover
(Soul Extraction, Soulrend) pressed beside the explosions eats part of the boss's one Decay pool first; the explosions
get the rest (models.decay_pool_split, soul.decay_remover_drains). Pure: stand-in builds."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import rules10
from builder.preview import soul
from builder.search import models


def test_split_gives_the_removers_their_demand_and_the_explosions_the_rest():
    src = [("Herald of Chayula", 100.0, 1.0), ("Contagion", 50.0, 0.5)]  # 125 a second inflicted
    left, eaten, how = models.decay_pool_split(src, [("Soulrend", 200.0, 0.25)])  # 50 a second demanded
    assert eaten == pytest.approx(50.0)
    assert sum(r * u for _n, r, u in left) == pytest.approx(75.0)
    assert "Soulrend" in how and "MECHR58" in how


def test_split_caps_at_the_inflicted_rate_and_is_inert_without_a_remover(monkeypatch):
    src = [("Herald of Chayula", 30.0, 1.0)]
    left, eaten, _how = models.decay_pool_split(src, [("Soul Extraction", 2668.0, 1.0)])
    assert eaten == pytest.approx(30.0) and sum(r * u for _n, r, u in left) == pytest.approx(0.0)
    assert models.decay_pool_split(src, []) == (src, 0.0, "")
    monkeypatch.setattr(models, "HERALD_REMOVER_SPLIT", False)  # (the switch off: the whole pool, as before)
    assert models.decay_pool_split(src, [("Soulrend", 500.0, 1.0)])[1] == 0.0


@pytest.mark.skipif(not rules10.on(), reason="1.0 rules")
def test_the_gem_model_takes_the_removers_share_off_its_explosions():
    base, _ = models.herald_of_chayula_gem_model(20, 2.0, [], 0.0, "Sword Slash")
    assert base == pytest.approx(216.0)  # (108 Decay a hit x 2 hits x 1 Chaos a Decay)
    cut, notes = models.herald_of_chayula_gem_model(20, 2.0, [], 0.0, "Sword Slash",
                                                    drains=[("Soulrend", 1778.75, 0.05)])  # 88.9 a second eaten
    assert cut == pytest.approx(216.0 - 1778.75 * 0.05)
    assert "remover" in notes[0]["basis"]
    gone, _ = models.herald_of_chayula_gem_model(20, 2.0, [], 0.0, "Sword Slash", drains=[("Soulrend", 1778.75, 1.0)])
    assert gone == pytest.approx(0.0)


class Fake(SimpleNamespace):
    def call(self, method, **kw):
        if method == "useRates":
            return {"rates": [r for i in kw.get("indices") or [] for r in self.rates.get(i, [])]}
        if method == "groups":
            return {"groups": self.group_list, "mainSocketGroup": 1}
        return {}

    def groups(self):
        return self.group_list

    def main_group(self):
        return self.group_list[0]


def _build(side_rows: dict, side_groups: list[dict]):
    groups = [{"index": 1, "skills": [{"name": "Sword Slash"}], "fullDPS": True}, *side_groups]
    obj = SimpleNamespace(busy=lambda: 0.0, press_scales={})
    return Fake(group_list=groups, rates={1: [{"name": "Sword Slash", "speed": 2.0, "HitChance": 100.0}], **side_rows},
                objective=obj)


def test_drains_read_the_build_rates_soulrend_debuff_and_soul_extraction_channel():
    rend = {"index": 2, "skills": [{"name": "Soulrend"}], "fullDPS": True, "gems": [{"name": "Soulrend", "level": 20}]}
    soul_x = {"index": 3, "skills": [{"name": "Soul Extraction"}], "fullDPS": True,
              "press": True, "gems": [{"name": "Soul Extraction", "level": 10}]}
    b = _build({2: [{"name": "Soulrend", "speed": 0.5, "HitChance": 100.0, "duration": 0.8}],
                3: [{"name": "Soul Extraction", "speed": 4.0, "HitChance": 100.0}]}, [rend, soul_x])
    b.objective.press_scales = {"Soul Extraction": 0.25}  # (the press model's share: a quarter of its nonstop rate)
    drains, how = soul.decay_remover_drains(b)
    got = {n: (r, u) for n, r, u in drains}
    assert got["Soulrend"][0] == pytest.approx(106725 / 60)
    assert got["Soulrend"][1] == pytest.approx(0.5 * 0.8)  # (uses x its debuff's seconds)
    assert got["Soul Extraction"][0] == pytest.approx(23021 / 60)
    assert got["Soul Extraction"][1] == pytest.approx(0.25)  # (uses x one channel use's 1 / speed)
    assert len(how) == 2
    assert soul.decay_remover_drains(b, skip=(2, 3))[0] == []


def test_no_remover_in_the_build_leaves_the_pool_whole():
    b = _build({}, [])
    src = [("Herald of Chayula", 80.0, 1.0)]
    assert soul.decay_after_removers(b, src) == (src, "")
