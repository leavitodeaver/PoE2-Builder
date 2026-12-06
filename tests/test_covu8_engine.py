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
def search():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    engine = PobEngine()
    payload = make_payload(BuildRequest(main_skill="Boneshatter", ascendancies=["Witchhunter"], boss=KING))
    skeleton = enumerate_skeletons(Context(payload), ["Boneshatter"])[0][0]
    found = Search(engine, None, payload, skeleton.as_dict(), 0)
    found.setup(quests=False)
    yield found
    if enabled:
        faulthandler.enable()


def test_zealous_node_text_and_note(search):
    build = search.build
    build.call("allocate", add=[ZEALOUS], fields=[])
    texts = [e["text"] for e in build.call("sourceLines")["lines"]]
    print("zealous lines", [t for t in texts if "Explode" in t or "doubled" in t])
    assert any(models.ZEALOUS_LINE.match(t.strip()) for t in texts)
    search.assumptions.apply()
    note = next(n for n in search.assumptions.active if n["label"].startswith("Zealous Inquisition"))
    print("zealous note", note)
    assert note["entry"] == models.ZEALOUS_ENTRY
    assert KING in note["basis"] and "not doubled" in note["basis"]
