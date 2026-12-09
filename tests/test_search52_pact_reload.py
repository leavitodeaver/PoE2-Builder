"""SEARCH52 (the manager 30 Nov 21:32, SEARCHD6's hand-back): b15 stayed 'infeasible' on PoB's "You do not have enough
Mana to use" under Pyromantic Pact, because finalize_task's reload check joined the reloaded code's warnings back AFTER
1f2485f4's filter (replaced_cost_warnings). The real path, real PoB: example 15 (b15: Comet, Pyromantic Pact) seeded as the search seeds a paste, its
facts filtered as finalize_task does, then inner.reload_code (finalize_task's own reload step) on its exported code."""
from __future__ import annotations

import faulthandler
from pathlib import Path

import pytest

from builder.request.schema import BuildRequest
from builder.search.context import make_payload

CODES = Path(__file__).parent / "fixtures" / "codes"
NO_FLOORS = {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}
MANA = "You do not have enough Mana to use"


@pytest.fixture(scope="module")
def rules_05():
    """(TRAIN171) Pyromantic Pact's "Gain Infernal Flame instead of spending Mana" is 0.5's: 1.0 reworks the node and
    recovery.PACT_NO_MANA reads nothing under rules10 (MECHC103 a18840306, 1.0.0 line 753), so this reload path is
    tested under POE2_RULES=0.5, set before the engine boots."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("POE2_RULES", "0.5")
        yield


@pytest.fixture(scope="module")
def engine(rules_05):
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


def test_a_replaced_pools_cost_warning_stays_out_after_the_reload(engine):
    from builder.pob import codes
    from builder.search.inner import RESULT_FIELDS, Search, reload_code, replaced_cost_warnings, seed_task

    code = (CODES / "example15_comet_three_meta_groups.txt").read_text(encoding="utf-8").strip()
    payload = make_payload(BuildRequest(level=99, class_name="Witch", ascendancies=["Infernalist"], main_skill=None,
                                        seed_code=code, floors=NO_FLOORS))
    found = seed_task(engine, None, payload)
    search = Search(engine, None, payload, found["skeleton"], 0)
    search.setup_seed(quests=False)
    build = search.build
    search.settle()
    replaced = getattr(build, "cost_pools_replaced", None)
    assert replaced and "Mana" in replaced  # (Pyromantic Pact read: MECHC51's model)
    facts = replaced_cost_warnings(build.call("facts", fields=RESULT_FIELDS), replaced)
    xml = build.call("exportXml")["xml"]
    joined, reloaded, _ = reload_code(search, codes.encode(xml), facts)
    # the reloaded code carries PoB's Mana warning (what brought it back before the fix) ...
    assert any(str(w).startswith(MANA) for w in reloaded["warnings"])
    # ... and the checked warnings never do; it is kept, with why, in replaced_warnings
    assert not any(str(w).startswith(MANA) for w in joined["warnings"])
    assert any(str(w).startswith(MANA) and "Pyromantic Pact" in str(w) for w in joined.get("replaced_warnings") or [])
