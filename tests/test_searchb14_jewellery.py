"""SEARCHB14 (AUDIT49 A49-1, WRONG): Gear.options kept the 3 highest-level bases per PoB subType; rings and belts have no
subType, so the search only ever saw Biostatic / Oneiric / Unset rings and Fine / Utility / Heavy belts (every rare ring
in 149 gate4 exports was Oneiric or Biostatic; NINJA1's rings are mostly Prismatic, Breach, Ruby, Gold, Topaz, Sapphire).
Every ring and belt base is now kept, as amulets are (POE2_SEARCH_ALL_JEWELLERY_BASES, ON; "0" = the old cut)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.gear import SWITCH_ALL_JEWELLERY
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_every_ring_and_belt_base_is_offered(engine, monkeypatch):
    payload = make_payload(BuildRequest(main_skill="Ice Nova"))
    skeleton = enumerate_skeletons(Context(payload), ["Ice Nova"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup()
    gear = search.gear

    def bases(slot):
        return {o.base for o in gear.options(slot) if not o.unique}

    rings, belts = bases("Ring 1"), bases("Belt")
    assert {"Prismatic Ring", "Pearl Ring", "Ruby Ring", "Kinetic Ring", "Oneiric Ring", "Biostatic Ring"} <= rings
    assert {"Invoking Belt", "Plate Belt", "Fine Belt"} <= belts
    assert len(rings) > 10 and len(belts) > 8
    monkeypatch.setenv(SWITCH_ALL_JEWELLERY, "0")
    gear._options.clear()
    assert len(bases("Ring 1")) == 3 and len(bases("Belt")) == 3  # (the old cut: the control arm)
    assert "Solar Amulet" in bases("Amulet")  # (amulets kept whole either way)
