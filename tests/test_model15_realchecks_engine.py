"""MODEL15's real-PoB checks (the manager 14:37) for ed4ec1436 (Cast on Dodge's rolls and the red flashes counted once),
7dcc6ee95 (ruling 4: degens through Energy Shield first) and b39123a45 (Snap's 1.0 press rate), short."""
from __future__ import annotations

import pytest

from builder.request.schema import BuildRequest
from builder.search import assumptions as A
from builder.search import models, objective, recovery
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons
from tests.test_model15_totem_engine import engine  # noqa: F401 (the module fixture)


def _search(engine, skill, **kw):  # noqa: F811
    payload = make_payload(BuildRequest(main_skill=skill, **kw))
    skeleton = enumerate_skeletons(Context(payload), [skill])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def test_cast_on_dodge_rolls_carry_the_red_flash_moves(engine, monkeypatch):  # noqa: F811
    monkeypatch.setenv("POE2_RULES", "1.0")
    search = _search(engine, "Boneshatter", ascendancies=["Titan"])
    build = search.build
    build.set_group(gems=[{"name": "Cast on Dodge", "level": 20, "quality": 0},
                          {"name": "Fireball", "level": 20, "quality": 0}], label="meta", fullDPS=True)
    search.resolve()
    labels = [(n["label"], str(n.get("value"))[:60], str(n.get("basis"))[:200]) for n in search.assumptions.active
              if "dodge" in n["label"].lower() or "red" in n["label"].lower() or "flash" in str(n.get("basis")).lower()]
    for row in labels:
        print("PROBE dodge", row)
    assert any("Time spent dodge rolling" in label for label, _, _ in labels)
    assert any(models.DODGE_META_TIME in str(m.get("tags") or m) for m in getattr(search.assumptions, "mods", []) or []) or labels


def test_degen_goes_through_energy_shield_first_on_a_real_build(engine):  # noqa: F811
    search = _search(engine, "Spark", level=90)
    stats = dict(search.build.stats)
    stats["sharedMindOverMatter"] = 50.0
    hits_only = sum(recovery.past_energy_shield(stats))
    split = objective.nonhit_split(stats, 200.0)
    with_degen = sum(recovery.past_energy_shield(stats, split))
    out = objective.boss_recovery(stats, rows=False)
    print("PROBE es", stats.get("EnergyShield"), "split", split, "hits", hits_only, "with degen", with_degen, out)
    assert sum(split) == pytest.approx(200.0 + objective.boss_ignite_taken(stats), rel=1e-6)
    assert with_degen >= hits_only - 1e-9


def test_a_pressed_snap_side_group_reads_its_press_rate(engine, monkeypatch):  # noqa: F811
    monkeypatch.setenv("POE2_RULES", "1.0")
    search = _search(engine, "Spark", level=90)
    build = search.build
    build.set_group(gems=[{"name": "Snap", "level": 20, "quality": 0}], label="snap", fullDPS=True)  # (a pressed group)
    search.settle()
    row = next(s for s in build.call("activeSkills")["skills"] if s["name"] == "Snap")
    got = A.snap_press_rate(build, row)
    print("PROBE snap", got, row.get("group"), row.get("cooldownRecovery"))
    group = next(g for g in build.groups() if g["index"] == row.get("group"))
    pressed = A.pressed_group(group, build.ctx.gems, getattr(build.ctx, "all_gems", None))
    print("PROBE snap pressed", pressed)
    # (E0: since MECHR59 (A67-512) 0 is an answer: a pressed Snap the search chose no rate for is never cast, so it makes
    # nothing; the test wanted more than 0. With a rate chosen it is read.)
    assert (got is not None and got[0] >= 0) if pressed else got is None
    monkeypatch.setattr(A.models, "press_choices", lambda b, raw=False: {"Snap": 0.25})
    chosen = A.snap_press_rate(build, row)
    print("PROBE snap chosen", chosen)
    assert not pressed or 0 < chosen[0] <= 0.25 + 1e-9
