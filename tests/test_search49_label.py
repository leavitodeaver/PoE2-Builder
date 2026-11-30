"""SEARCH49 (MECHB78's POE2T0608): a skill group saved without a label crashed scoring (KeyError 'label' in
gems.supports_group and every other reader of g['label']): NINJA1's 438a23fe01 couldn't be scored at all. The bridge's
group descriptions (describeGroup, and the build summary's skill groups) now always give a string. Real PoB."""
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_a_group_saved_without_a_label_reads_an_empty_label(engine):
    from builder.pob import codes

    code = (Path(__file__).parent / "fixtures" / "codes" / "ninja_438a23fe01_unlabelled_group.txt").read_text(
        encoding="utf-8").strip()
    xml = codes.decode(code)
    assert "<SkillSet" in xml or "<Skill " in xml
    engine.call("loadXml", xml=xml)
    groups = engine.call("groups")["groups"]
    assert groups and all(isinstance(g.get("label"), str) for g in groups)
    assert any(g["label"] == "" for g in groups)  # (the saved build's unlabelled group)
