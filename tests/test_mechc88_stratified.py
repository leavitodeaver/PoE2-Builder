"""MECHC88 (RESEARCH84 R84-2): Undying Hate's Stratified Wards is a labelled gap: PoB's parser reads neither of its lines
with the Tribute condition (flasks.STRATIFIED_WARDS' note), so a build carrying it gets a row naming the gap."""
import pytest

from builder.search import flasks


def test_the_gap_row_comes_with_the_historic_line_only():
    line = "One Conquered Notable Passive Skill becomes Stratified Wards"
    rows = flasks.stratified_note(["+10 to Tribute", line])
    assert len(rows) == 1 and rows[0]["label"].startswith("Stratified Wards") and "overrideNode" in rows[0]["basis"]  # (COV77)
    assert flasks.stratified_note(["One Conquered Notable Passive Skill becomes Grand Tribute"]) == []


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.data import GameData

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


def test_pob_reads_neither_stratified_wards_line_with_its_tribute_condition(engine):
    """(real PoB) the gap the row names; if PoB ever reads them, this fails and the row should go."""
    from builder.search import timeless

    row = next(o for o in timeless.data()["historic_overrides"] if o["name"] == "Stratified Wards")
    got = engine.call("parseLines", lines=row["lines"] + ["+1 Charm Slot", "Charms gain 1 charges per Second"])["results"]
    assert [r["supported"] for r in got] == [False, False, True, True]
