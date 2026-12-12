"""MODEL21's real-PoB check for A67-186: a per-type Mind over Matter line alone (PoB's LightningDamageTakenFrom
ManaBeforeLife, as the 1.0 line "#% of Lightning Damage is taken from Mana before Life") reaches the search's stats as
LightningMindOverMatter, drains Mana (it drained 0 before: the shared figure alone), and chargeGain's mom weights it by
the boss's Lightning hits. Short."""
from __future__ import annotations

import pytest

from builder.request.schema import BuildRequest
from builder.search import models, recovery
from builder.search.assumptions import Assumptions
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons
from tests.test_model15_totem_engine import engine  # noqa: F401 (the module fixture)


def test_a_lightning_only_mind_over_matter_line_drains_mana(engine):  # noqa: F811
    payload = make_payload(BuildRequest(main_skill="Comet", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Comet"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    build = search.build
    build.call("setAssumptions", mods=[models.raw_mod("LightningDamageTakenFromManaBeforeLife", "BASE", 30)], fields=[])
    try:
        stats = Assumptions.cap_stats(build)
        drain, how = recovery.mom_mana_drain(stats)
        gain = build.call("chargeGain")
    finally:
        build.call("setAssumptions", mods=[], fields=[])
    print("PROBE MODEL21 mom", stats.get("sharedMindOverMatter"), stats.get("LightningMindOverMatter"),
          stats.get("LightningTakenHit"), "drain", drain, how, "gain mom", gain.get("mom"), flush=True)
    assert float(stats.get("sharedMindOverMatter") or 0) == pytest.approx(0)
    assert float(stats.get("LightningMindOverMatter")) == pytest.approx(30)
    if float(stats.get("LightningTakenHit") or 0) > 0:
        assert drain > 0 and "Lightning 30%" in how
        assert 0 < float(gain.get("mom")) <= 30
