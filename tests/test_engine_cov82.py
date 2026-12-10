"""COV82 (9 Dec 2026, re-reading the coverage report's flavour closes by meaning) through a real PoB engine.
Boots one PoB engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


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


def _tawhoa_dps(build) -> float:
    full = build.call("stats", fields=["SkillDPS"])
    return sum(d["dps"] for d in full.get("SkillDPS") or [] if d["name"] == models.TAWHOA)


def test_tawhoa_vengeance_takes_totem_damage_modifiers(engine):
    """base_skill_is_totemified (the game's "used by a totem" mark; poe2db shows it on Tawhoa's Vengeance) was closed as
    flavour, but PoB gives the skill no totem flag, so "Skills used by Totems" damage skipped it (an UNDERCOUNT). The
    bridge adds KeywordFlag.Totem to such a skill's cfg: a Totem-keyword Damage INC now raises Tawhoa's Vengeance."""
    payload = make_payload(BuildRequest(main_skill="Shockwave Totem", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Shockwave Totem"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = build.main_group()
    gems = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in group["gems"]]
    build.set_group(index=group["index"], gems=gems + [{"name": "Tawhoa's Tending", "level": 1, "quality": 0}])
    search.settle()
    base = list(search.assumptions.mods or [])
    before = _tawhoa_dps(build)
    totem = models.raw_mod("Damage", "INC", 100, tag="COV82Totem", keywords=["Totem"])
    build.call("setAssumptions", mods=base + [totem], fields=[])
    after = _tawhoa_dps(build)
    print("PROBE tawhoa totem damage", before, after, flush=True)
    assert before > 0
    assert after > before * 1.2
