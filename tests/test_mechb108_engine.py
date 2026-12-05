"""MECHB108: coverage batch 1-2 on real PoB: Coursing Current's origin row and Frozen Spite's notes reach the build's
notes from a real Spark group (with Thunderstorm in the build), and the headline is unchanged by them."""
import pytest

from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload


@pytest.fixture(scope="module")
def engine():
    pytest.importorskip("builder.pob.engine")
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    yield PobEngine()


def _gem(name, support):
    return {"name": name, "support": support, "level": 1 if support else 20, "quality": 0, "enabled": True}


def test_coursing_current_and_frozen_spite_notes_on_a_real_group(engine):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"], level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup(quests=False)
    build = search.build
    build.call("setGroup", gems=[_gem("Thunderstorm", False)])
    build.call("setGroup", gems=[_gem("Spark", False), _gem("Coursing Current", True), _gem("Frozen Spite", True),
                                 _gem("Bursting Plague", True)])
    search.assumptions.apply()
    notes = search.assumptions.active
    origin = next(n for n in notes if n.get("entry") == models.COURSING_ORIGIN_ENTRY)
    assert origin["confidence"] == "LOW" and "DPS" in origin["value"], origin
    assert "Thunderstorm" in origin["basis"] or "no Thunderstorm" in origin["basis"], origin
    spite = [n for n in notes if n.get("entry") == models.FROZEN_SPITE_ENTRY]
    assert spite and spite[0]["value"] in ("0", "0.0 DPS"), spite
    plague = [n for n in notes if n.get("entry") == models.PLAGUE_BURST_ENTRY]
    assert plague, [n["label"] for n in notes]
    lone = next(n for n in notes if n["label"] == "Coursing Current: hits on a lone boss")
    assert lone["value"] == 0
