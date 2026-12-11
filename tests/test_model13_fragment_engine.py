"""R10 MODEL13 through a real PoB engine: the Fragment lines' SkillName-tagged modifiers reach PoB's own Ice Fragments
row (a hidden triggered skill) and leave the main skill alone."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _build(engine, main: str):
    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    return search.build


def _fragment_rows(build):
    out = {}
    for group in build.groups():
        for i, skill in enumerate(group.get("skills") or [], start=1):
            if skill.get("name") in ("Ice Fragments", "Escape Shot"):
                rows = build.call("useRates", indices=[group["index"]], actives=[i])["rates"]
                if rows:
                    out[skill["name"]] = float(rows[0].get("TotalDPS") or 0)
    return out


def test_fragment_mods_reach_pobs_ice_fragments_row_only(engine):
    from builder.search import r10_models10

    build = _build(engine, "Escape Shot")
    build.call("setAssumptions", mods=[], fields=[])  # (the bare build both ways: settle's own assumptions out)
    before = _fragment_rows(build)
    mods, notes = r10_models10.fragment_mods(["Fragment Skills deal 50% increased Damage",
                                              "Fragments have a 20% chance to Detonate a second time"],
                                             ["Ice Fragments"])
    build.call("setAssumptions", mods=mods, fields=[])
    after = _fragment_rows(build)
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE MODEL13 fragment", before, after, notes[0]["value"], flush=True)
    assert before.get("Ice Fragments", 0) > 0
    ratio = after["Ice Fragments"] / before["Ice Fragments"]
    assert 1.2 < ratio <= 1.5 * 1.2 + 1e-3  # (x1.2 more, and +50% on top of the row's own increases)
    if "Escape Shot" in before:
        assert after["Escape Shot"] == pytest.approx(before["Escape Shot"])
