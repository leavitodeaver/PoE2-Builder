"""GEMR42 (MECHR58's coverage row #8, an OVERCOUNT): a skill whose own stats carry cannot_damage_bell_or_anvil (Tempest
Bell, Molten Forge, Forge of the Molten One, Brinerot Arc, Tempest of the Snowy Peaks ... in the 1.0 overlay) never
strikes Molten Forge's anvil or a Tempest Bell. Read from the skill's own stats (PoB's activeSkills levelStats), never a
name list."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.search import models
from builder.search import r10_gemr1 as g

OVERLAY = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27491293"


def _rows(*rows):
    return SimpleNamespace(call=lambda *a, **k: {"skills": list(rows)})


def test_the_screen_reads_the_skills_own_stat():
    build = _rows({"name": "Tempest Bell", "levelStats": {g.CANNOT_HIT_BELL_OR_ANVIL: 1}},
                  {"name": "Boneshatter", "levelStats": {"is_area_damage": 1}},
                  {"name": "Some Future Skill", "levelStats": {g.CANNOT_HIT_BELL_OR_ANVIL: 1}},
                  {"name": "Not Asked", "levelStats": {g.CANNOT_HIT_BELL_OR_ANVIL: 1}})
    got = g.cannot_hit_bell_or_anvil(build, ["Tempest Bell", "Boneshatter", "Some Future Skill"])
    assert got == {"Tempest Bell", "Some Future Skill"}  # (by its stat: a new carrier follows, no name list)
    assert g.cannot_hit_bell_or_anvil(build, []) == set()
    assert g.cannot_hit_bell_or_anvil(SimpleNamespace(call=lambda *a, **k: 1 / 0), ["Tempest Bell"]) == set()


def test_a_barred_hitter_is_named_in_the_note_and_feeds_nothing():
    added, _, notes = g.molten_forge_model(0.135, 7.4, 8.0, [], 40.0, True, 0.0, False, main_name="Tempest Bell",
                                           barred=("Tempest Bell",))
    assert added == 0.0
    assert "Tempest Bell left out" in notes[0]["basis"] and g.CANNOT_HIT_BELL_OR_ANVIL in notes[0]["basis"]
    with_hit, _, _ = g.molten_forge_model(0.135, 7.4, 8.0, [("Tempest Bell", 0.7, False)], 40.0, True, 0.0, False)
    assert with_hit > 0  # (the old reading counted the Bell's hits on the anvil)


def test_molten_forge_for_and_the_bell_builder_ask_the_screen():
    src = open(g.__file__, encoding="utf-8").read()
    body = src[src.index("def molten_forge_for("):src.index("def attack_crits(")]
    assert "cannot_hit_bell_or_anvil(build, asked)" in body and "main.name not in barred_set" in body
    from builder.search import assumptions
    a_src = open(assumptions.__file__, encoding="utf-8").read()
    assert "gemr42_bell.cannot_hit_bell_or_anvil(build, [found[2]])" in a_src
    # (a builder that can't hit the Bell lands no Strike on it: chance 0, no shockwave)
    mods, notes = models.tempest_bell_model(0.2, 0.7, ("X", 2.0, 0.0, True), 100.0, 30.0, 6.0, [])
    assert mods == [] and "0.00 landing" in notes[0]["basis"]


def test_only_skill_stat_sets_carry_the_stat_in_the_overlay():
    """The claim in r10_gemr1's comment (checked: every file of the 1.0 overlay 27491293's Data)."""
    data = OVERLAY / "Data"
    if not data.exists():
        pytest.skip("no 1.0 overlay 27491293")
    carriers = sorted(p.relative_to(data).as_posix() for p in data.rglob("*.lua")
                      if g.CANNOT_HIT_BELL_OR_ANVIL in p.read_text(encoding="utf-8", errors="replace"))
    assert carriers == ["Skills/act_int.lua", "Skills/act_str.lua", "Skills/other.lua"], carriers
    text = (data / "Skills" / "act_int.lua").read_text(encoding="utf-8", errors="replace")
    bell = text[text.index('skills["TempestBellPlayer"]'):]
    bell = bell[:bell.index('\nskills["')]
    assert bell.count(g.CANNOT_HIT_BELL_OR_ANVIL) == 3  # (all three of its sets)


@pytest.fixture(scope="module")
def engine10():
    if not (OVERLAY / "Data" / "Skills" / "act_int.lua").exists():
        pytest.skip("no 1.0 PoB data overlay 27491293")
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR", "POE2_TREE")}
    os.environ.pop("POE2_RULES", None)
    os.environ["POE2_TREE"] = "1.0"
    os.environ["POE2_POB_DATA"] = "1.0"
    os.environ["POE2_POB_DATA_DIR"] = str(OVERLAY)
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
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


def test_the_screen_on_real_pob(engine10):
    """Real PoB on the 1.0 overlay: Tempest Bell and Molten Forge carry the stat as PoB builds them; Boneshatter and
    Tempest Flurry don't (probes POE2T36300 / 36301 read the same)."""
    engine10.call("newBuild")
    engine10.call("setLevel", level=90)
    for i, gem in enumerate(("Tempest Bell 20/0 1", "Molten Forge 20/0 1", "Boneshatter 20/0 1",
                             "Tempest Flurry 20/0 1")):
        engine10.call("addSkillGroup", text=gem, main=(i == 0))
    build = SimpleNamespace(call=engine10.call)
    got = g.cannot_hit_bell_or_anvil(build, ["Tempest Bell", "Molten Forge", "Boneshatter", "Tempest Flurry"])
    print("screened", got)
    assert got == {"Tempest Bell", "Molten Forge"}
