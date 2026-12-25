"""SEARCHB50, the part of FRESH1's D94 MECHR61 left open: a skill that only another allowed ascendancy can have was never tried as the
central skill. The skill screen sets everything up on one ascendancy, the first allowed (Abyssal Lich in a request that ticks
none), and dropped the 66 of 182 granted skills with no setup there. A required one is MECHR61's (Context.ascendancies)."""

from __future__ import annotations

from builder.request.schema import BuildRequest
from builder.search import run as run_module
from builder.search.skeletons import enumerate_skeletons, granted_candidates


def screened(monkeypatch, **fields):
    """The setups Run.skeletons lists for the open screen, before the draw puts them in order; no engine."""
    seen = {}

    class Stop(Exception):
        pass

    def stop(screen, *a, **k):
        seen["screen"] = list(screen)
        raise Stop

    run = run_module.Run(BuildRequest(level=90, objective="boss", **fields), workers=2, seconds=600)
    monkeypatch.setattr(run_module.screen_order, "order", stop)
    try:
        run.skeletons(None)
    except Stop:
        pass
    return run, seen["screen"]


def test_a_skill_of_another_allowed_ascendancy_gets_one_setup_after_the_rest(monkeypatch):
    run, screen = screened(monkeypatch, ascendancies=["Acolyte of Chayula", "Shaman"])
    first = run.ctx.ascendancies[0]
    away = [s for s in screen if s.ascendancy != first]
    names = [s.main_skill for s in away]
    assert away and len(set(names)) == len(names)  # (one each)
    assert screen[-len(away):] == away  # (the first ascendancy's setups keep their place)
    assert not set(names) & {s.main_skill for s in screen if s.ascendancy == first}
    only = {n for n in granted_candidates(run.ctx) if not any(s.ascendancy == first for s in enumerate_skeletons(run.ctx, [n])[0])}
    assert set(names) <= only


def test_one_ascendancy_screens_as_before(monkeypatch):
    run, screen = screened(monkeypatch, ascendancies=["Shaman"])
    assert {s.ascendancy for s in screen} == {"Shaman"}
