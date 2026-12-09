"""R10 GEMB1 (the GEM2 lane): 1.0 support changes and new supports (1.0.0 lines 675, 680, 1076-1157, 1306-1361).

Every test pins the 1.0 behaviour (rules10 on, the default) and, where the 0.5 path is kept, POE2_RULES=0.5's.
"""

from types import SimpleNamespace

import pytest

from builder.search import assumptions, models
from builder.search.models import Skill


@pytest.fixture
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


# --- 1.0.0 line 675: Lightning Conduit's alternate quality +4 -> +2 bolts at 20 quality ---------------------------
def test_conduit_bolts_halve_the_alternate_quality_part_under_1_0(rules10):
    assert models.conduit_bolts(6) == pytest.approx(4.0)  # (own 2 + PoB's 0.5 +4 -> 1.0's +2)
    assert models.conduit_bolts(2) == 2.0 and models.conduit_bolts(1) == 1.0  # (no alternate quality: as read)
    assert models.conduit_bolts(None) == 0.0


def test_conduit_bolts_keep_0_5s_read(rules05):
    assert models.conduit_bolts(6) == 6.0


def test_main_conduit_reads_1_0_bolts(rules10):
    main = Skill(name=models.LIGHTNING_CONDUIT, level_stats={models.CONDUIT_BOLTS_STAT: 6})
    mods, notes = models.lightning_conduit_model(main, 0.5, "test")
    assert mods[0]["value"] == pytest.approx(200.0)  # (x(1 + 4 x 0.5))


def test_side_conduit_reads_1_0_bolts(rules10):
    conduit = {"name": models.LIGHTNING_CONDUIT}
    groups = [{"index": 1, "gems": [{"name": "Spark"}]}, {"index": 2, "fullDPS": True, "gems": [conduit]}]
    build = SimpleNamespace(groups=lambda: groups,
                            call=lambda name, **kw: {"skills": [{"name": models.LIGHTNING_CONDUIT, "group": 2,
                                                                 "levelStats": {models.CONDUIT_BOLTS_STAT: 6}}]})
    me = SimpleNamespace(build=build, shock_set_share=lambda index, skill, consumes: (0.25, "x"))
    mods, notes = assumptions.Assumptions.side_lightning_conduit(me, 1, set())
    assert [m["value"] for m in mods] == [pytest.approx(100.0)]  # (4 bolts x 25%)
    assert build.conduit_side[2][0] == pytest.approx(2.0)
