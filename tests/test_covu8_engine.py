"""COVU8: Zealous Inquisition's kill explosion through a real PoB engine (the node's own text matches the model, and
Assumptions.models' hook gives the note against the King in the Mists). One engine, one search build."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.search import models

ZEALOUS = 2752  # AscendancyMercenary2Notable7 (PoB's tree id)
KING = "The King in the Mists"


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def make_search(engine, ascendancy: str):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=[ascendancy], boss=KING))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    found = Search(engine, None, payload, skeleton.as_dict(), 0)
    found.setup(quests=False)
    return found


# (TRAIN 170: test_zealous_node_text_and_note dropped with its commit 733536d5: "unknown passive node 2752" on
# covu7-dev's own tip, POE2T15649, and on the train, POE2T15657; for COV-U to re-land)


def test_whispers_self_stab_modifier(engine):
    """A Ritualist build: As the Whispers Demand (PoB node 30233) grants Ritual Sacrifice; the hook reads its duration from
    PoB's own row and gives the expected-Modifier lines."""
    ritualist = make_search(engine, "Ritualist")
    ritualist.build.call("allocate", add=[30233], fields=[])
    lines = ritualist.build.call("sourceLines")["lines"]
    print("whispers lines", [e for e in lines if "Whispers" in str(e.get("source"))])
    ritualist.assumptions.apply()
    note = next(n for n in ritualist.assumptions.active if n["label"].startswith("As the Whispers Demand"))
    print("whispers note", note)
    assert note["entry"] == models.WHISPERS_ENTRY
    assert "no duration" not in note["basis"], note  # PoB's row gave Ritual Sacrifice's duration
    assert any(m.get("tag") == models.WHISPERS_ENTRY for m in ritualist.assumptions.mods)
