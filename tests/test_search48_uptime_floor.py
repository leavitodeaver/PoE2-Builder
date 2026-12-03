"""SEARCH48: weigh_uptimes can't blow up a headline when the main skill's DPS is near 0 (MECH120's POE2T6817: Boyfist's
Hammer of the Gods, FullDPS 9e-62, two Crit Recently effects up 8.9%: uptime factor 1.7e152, headline 1.6e91)."""
from types import SimpleNamespace

from builder.search import inner
from builder.search.inner import UPTIME_MIN_DPS, Search, capped_uptime_factor

EFFECTS = {"conditionCritRecently": (0.089, {"label": "Crit Recently", "value": True}),
           "conditionSkillCritRecently": (0.089, {"label": "Skill Crit Recently", "value": True})}


def stub_search(monkeypatch, on: float, off: float, effects=EFFECTS):
    calls = []

    def without(search, var, info, on_stats, on_dps):
        calls.append(var)
        return off / on_dps, {}, {"D": off}

    monkeypatch.setattr(inner, "_part_time", lambda search: effects)
    monkeypatch.setattr(inner, "_without", without)
    # (SEARCH51: two Crit Recently boxes are one EITHER / OR group now; the stub's effects act independently, so the
    # group's all-off reading is the singles' product and the group adds nothing)
    monkeypatch.setattr(inner, "_off_stats", lambda search, infos: {"D": on * (off / on) ** len(infos)})
    monkeypatch.setattr(inner, "_uptime_floor_rows", lambda *a: [])
    objective = SimpleNamespace(dps=lambda stats: stats["D"], score=lambda stats: stats["D"] * objective.uptime_factor,
                                uptime_factor=1.0, floor_deltas=[])
    search = SimpleNamespace(build=SimpleNamespace(objective=objective, stats={"D": on}, score=0.0), play_notes={},
                             floor_without=lambda live, on_stats: [])
    return search, objective, calls


def test_a_near_zero_dps_is_not_weighed(monkeypatch):
    search, objective, calls = stub_search(monkeypatch, on=9.1e-62, off=1.6e8)
    Search.weigh_uptimes(search)
    assert objective.uptime_factor == 1.0 and calls == []  # (no ratio of noise, no recalculation)
    assert search.build.score < 1e-60  # (the near-zero headline stands; never 1.6e91)


def test_the_factor_never_passes_the_best_state_measured(monkeypatch):
    monkeypatch.setattr(inner, "UPTIME_BOUND", False)  # (SEARCH48's cap; SEARCH57's bound: test_search57_uptime_bound)
    # (each effect OFF gives 50x the DPS: the product (0.1 + 0.9 x 50)^2 = 2,034x would beat every state measured)
    effects = {k: (0.1, info) for k, (_, info) in EFFECTS.items()}
    search, objective, _ = stub_search(monkeypatch, on=100.0, off=5000.0, effects=effects)
    Search.weigh_uptimes(search)
    assert objective.uptime_factor == 50.0 and search.build.score == 5000.0


def test_buffs_are_weighed_as_before(monkeypatch):
    effects = {k: (0.5, info) for k, (_, info) in EFFECTS.items()}
    search, objective, _ = stub_search(monkeypatch, on=1000.0, off=500.0, effects=effects)
    Search.weigh_uptimes(search)
    assert abs(objective.uptime_factor - 0.75 * 0.75) < 1e-12


def test_follow_uptimes_caps_and_skips_too(monkeypatch):
    monkeypatch.setattr(inner, "UPTIME_BOUND", False)
    search, objective, calls = stub_search(monkeypatch, on=1e-62, off=1e8)
    search.uptime_cache = {}
    Search.follow_uptimes(search)  # (missing ratios at a near-zero DPS: nothing read, nothing changed)
    assert calls == [] and objective.uptime_factor == 1.0
    search.build.stats = {"D": 100.0}
    search.uptime_cache = {var: (1e70, {}) for var in EFFECTS}  # (ratios left from a broken state)
    Search.follow_uptimes(search)
    assert objective.uptime_factor == 1e70  # (capped at the largest ratio, not its square)


def test_the_cap_and_the_floor(monkeypatch):
    monkeypatch.setattr(inner, "UPTIME_BOUND", False)
    assert capped_uptime_factor(0.4, [0.5, 0.8]) == 0.4 and capped_uptime_factor(2034.0, [50.0, 3.0]) == 50.0
    assert capped_uptime_factor(1.2, []) == 1.0
    assert 9.1e-62 < UPTIME_MIN_DPS < 1.0
