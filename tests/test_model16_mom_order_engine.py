"""MODEL16's real-PoB check for A67-163 (the manager 17:12): on a real Mind over Matter Comet build the Mana cost cap
publishes the share of the cost it pays (COST_CAP_PAID, Build.added_stats) and boss_recovery nets only that, so the
Mana the cap gave to Mind over Matter counts once, on the survival side too. Short."""
from __future__ import annotations

import pytest

from builder.request.schema import BuildRequest
from builder.search import models, objective, recovery
from builder.search.assumptions import MANA_CAP_TAG, Assumptions
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons
from tests.test_model15_totem_engine import engine  # noqa: F401 (the module fixture)


def test_mind_over_matter_mana_counts_once_on_a_real_build(engine):  # noqa: F811
    payload = make_payload(BuildRequest(main_skill="Comet", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Comet"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    build, assumptions = search.build, search.assumptions
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    main = next(s for s in found if s.name == "Comet")
    build.call("setAssumptions", mods=[models.raw_mod("DamageTakenFromManaBeforeLife", "BASE", 100)], fields=[])
    try:
        stats = Assumptions.cap_stats(build)
        mods, _ = assumptions.mana_cap(main, {}, found)
        line = next((m for m in mods if m.get("tag") == MANA_CAP_TAG), None)
        cut = 1 + line["value"] / 100 if line else 1.0
        published = build.added_stats().get(objective.COST_CAP_PAID)
        drain = recovery.mom_mana_drain(stats)[0]
        old = objective.boss_recovery(stats, rows=False)["parts"]["Mana"]
        new = objective.boss_recovery({**stats, objective.COST_CAP_PAID: build.cost_cap_paid}, rows=False)["parts"]["Mana"]
    finally:
        build.call("setAssumptions", mods=[], fields=[])
    print("PROBE MODEL16 mom", stats.get("sharedMindOverMatter"), "cut", cut, "paid", build.cost_cap_paid, "published",
          published, "drain", drain, "Mana part old", old, "new", new, "regen", stats.get("ManaRegenRecovery"),
          "cost", stats.get("ManaPerSecondCost"), flush=True)
    assert float(stats.get("sharedMindOverMatter")) == pytest.approx(100)
    assert drain > 0
    assert build.cost_cap_paid == pytest.approx(cut, abs=1e-3)
    if cut < 1:
        assert published == pytest.approx(build.cost_cap_paid)
        assert new >= old - 1e-9
        assert new == pytest.approx(min(drain, new), rel=1e-6)  # (never past the drain)
