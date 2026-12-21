"""(GEMR37; PARSE21's on_worst_preset, the AUDIT29 A29-1 / MECHD4 rule boss_hits.gain_floor applies) the gem lane's
hit-mix readers are gains for the player: on the worst-case pinnacle each is read on every real preset and the LOWEST
is taken (r10_gemr1.floor_on_worst); a named boss reads its own. Pure."""
from types import SimpleNamespace

import pytest

from builder.search import boss_hits, models, r10_gemr1 as g, support10

WORST = "Worst"


@pytest.fixture
def two_presets(monkeypatch):
    monkeypatch.setattr(boss_hits, "_worst", lambda: WORST)
    monkeypatch.setattr(boss_hits, "real_readings",
                        lambda stats: [("Small", {**stats, "_boss": "Small", "_bars": 0.1}),
                                       ("Big", {**stats, "_boss": "Big", "_bars": 0.6})])
    # (each preset's hit mix: one hit size a preset; the composite's pooled mix the biggest)
    monkeypatch.setattr(g, "hit_mix", lambda st, sc=1.0: ([(1.0, st.get("_bars", 0.9))], st["_boss"]))


def test_a_named_boss_reads_its_own(two_presets):
    got, where = g.floor_on_worst({"_boss": "Big"}, lambda st: (st["_boss"],))
    assert got == ("Big",) and where == ""


def test_the_worst_case_takes_the_lowest_real_preset(two_presets):
    got, where = g.floor_on_worst({"_boss": WORST}, lambda st: (st["_bars"], st["_boss"]))
    assert got == (0.1, "Small") and "Small's" in where and "Big's" in where
    nested, _ = g.floor_on_worst({"_boss": WORST, "_real_read": True}, lambda st: (st["_boss"],))
    assert nested == (WORST,)  # (a reader called inside a real read doesn't recurse)


def test_retaliate_taps_on_the_worst_case_plan_on_the_lowest_preset(two_presets):
    shield = SimpleNamespace(name=models.RAISE_SHIELD)
    stats = {"_skills": [shield], "enemySkillTime": 0.7, "StunThreshold": 1000, "_boss": WORST}
    got = models.retaliate_taps(stats, 0.35)
    one = {name: models._retaliate_taps({**stats, "_boss": name, "_bars": b, "_real_read": True}, 0.35)
           for name, b in (("Small", 0.1), ("Big", 0.6))}
    gain = {n: (1 + 0.35 * t.share) * (1 - t.lost) for n, t in one.items()}
    low = min(gain, key=gain.get)
    assert got.share == pytest.approx(one[low].share) and got.how.startswith("worst case")
    assert gain[low] < max(gain.values())  # (the presets differ: the floor is a real choice)


def test_retaliates_parry_share_is_the_lowest_preset(two_presets, monkeypatch):
    monkeypatch.setattr(boss_hits, "evade_block", lambda st: (0.0, ""))
    parry = SimpleNamespace(name=models.PARRY_SKILLS[0])
    stats = {"_skills": [parry], "StunThreshold": 1000, "_boss": WORST}
    share, how, _ = support10.stun_buildup_share(None, stats)
    small = min(1.0, (2.0 + 0.1 / 0.5) / models.PARRY_EVERY)  # (the composite's 0.9 bar would hold 3.8 s)
    assert share == pytest.approx(small) and "Small's" in how
