"""GAP5 on real PoB: over PoB's 1.0 data (the overlay) a support's triggered skill is named as in 0.5 ("Mana Flare", not
PoB's sanitised "Mana Flare ()" from the data's "Mana Flare (<<support_context_spell>>)"), so the tool's name lookups find
it; Electromagnetism's rift is 1.0's "Shocking Rift". Skipped without the 1.0 overlay folder."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27312575"


@pytest.fixture(scope="module")
def engine10():
    if not (OVERLAY / "Data" / "Skills" / "sup_int.lua").exists():
        pytest.skip("no 1.0 PoB data overlay")
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR")}
    os.environ.pop("POE2_RULES", None)
    os.environ["POE2_POB_DATA"] = "1.0"
    os.environ["POE2_POB_DATA_DIR"] = str(OVERLAY)
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    # (TRAIN176E) restore the three settings however the engine's start ends: in a no-PoB run PobEngine() is refused
    # (a skip), and before this the 1.0 overlay stayed switched on for every later test in the process (gem43 / gem54 /
    # gem57 failed looking for data\pob-<commit>-d10-<stamp>)
    try:
        engine = PobEngine()
        try:
            yield engine
        finally:
            engine.close()
    finally:
        if enabled:
            faulthandler.enable()
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


@pytest.mark.parametrize("text, name", [
    ("Spark 20/0 1\nMana Flare 1/0 1", "Mana Flare"),
    ("Spark 20/0 1\nStatic Shocks 1/0 1", "Static Shocks"),
    ("Ice Strike 20/0 1\nFan the Flames I 1/0 1", "Fan the Flames"),
    ("Spark 20/0 1\nElectromagnetism 1/0 1", "Shocking Rift"),
])
def test_triggered_skills_keep_their_plain_names_over_the_1_0_data(engine10, text, name):
    engine10.call("newBuild")
    engine10.call("setLevel", level=90)
    engine10.call("addSkillGroup", text=text, main=True)
    names = [s.get("name") for s in engine10.call("activeSkills")["skills"]]
    print("NAMES", names)
    assert name in names
    assert not any("(" in (n or "") and ")" in (n or "") and "()" in (n or "").replace(" ", "") for n in names)
