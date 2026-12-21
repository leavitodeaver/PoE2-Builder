"""FIXUP13, AUDIT106 A67-498 (an OVERCOUNT question on mainrule-1): a REQUIRED Attack in its own group is put in Full
DPS (assumptions.named_main_groups). Is it counted at PoB's nonstop rate on top of the central skill's whole time? Real
PoB: three required bow Attacks, each in its own group (Lightning Arrow the central skill). Settled, each side group is
a pressed group with a press scale from the player-time ledger, and the central skill's share is cut by their time. In
the pass a required group first ENTERS Full DPS, models() had priced the presses before the flag was set (so that pass
counted it at PoB's rate x 1): Assumptions.press_entered prices it in the same pass (POE2_SEARCH_PRESS_ENTERED)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload

REQUIRED = ["Lightning Arrow", "Ice Shot", "Rain of Arrows"]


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


@pytest.fixture(scope="module")
def search(engine):
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    ctx = Context(make_payload(BuildRequest(class_name="Ranger", objective="boss", require={"skills": REQUIRED})))
    skeleton = enumerate_skeletons(ctx, ["Lightning Arrow"])[0][0]
    s = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
    s.setup(quests=False)
    for _ in range(3):
        if not s.resolve():
            break
    return s


def _side(search) -> dict[str, dict]:
    main = search.build.call("groups")["mainSocketGroup"]
    return {g["gems"][0]["name"]: g for g in search.build.groups()
            if g["gems"] and not g["fromItem"] and g["index"] != main and g["gems"][0]["name"] in REQUIRED}


def test_each_required_side_attack_is_priced_by_the_ledger(search):
    side = _side(search)
    assert set(side) == {"Ice Shot", "Rain of Arrows"}, side.keys()
    scales = search.build.objective.press_scales
    for name, group in side.items():
        assert group["fullDPS"], name
        assert name in scales, (name, sorted(scales))  # (a press share: never PoB's rate x the missing 1)
    print("FIXUP13 A67-498 press scales:", {k: round(v, 4) for k, v in scales.items() if not k.startswith("Best ")})
    if any(scales[name] > 1e-6 for name in side):  # (the presses take time: the central skill's share gives it up)
        assert scales.get("Lightning Arrow", 1.0) < 1.0, scales


def test_a_required_group_entering_full_dps_is_priced_in_the_same_pass(search, monkeypatch):
    from builder.search import assumptions

    build = search.build

    def one_pass_from_unflagged() -> dict:
        for group in _side(search).values():
            build.set_group(index=group["index"], fullDPS=False)
        build.objective.press_scales = {}
        search.assumptions.apply()
        return dict(build.objective.press_scales)

    with_guard = one_pass_from_unflagged()
    assert {"Ice Shot", "Rain of Arrows"} <= set(with_guard), sorted(with_guard)
    monkeypatch.setattr(assumptions, "PRESS_ENTERED", False)
    without = one_pass_from_unflagged()  # (the old order: priced before the flags were set)
    print("FIXUP13 A67-498 one pass, guard on:", sorted(with_guard), "off:", sorted(without))
    assert not ({"Ice Shot", "Rain of Arrows"} & set(without))
