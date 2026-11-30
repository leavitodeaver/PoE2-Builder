"""SEARCH49 (b15's POE2T0573: Hayoxi's Fulmination, a Lineage support, in the main group AND the search's seeded curse
group, so PoB refused the delivered build): Gems.curse_round's seeds held elsewhere up to the game's limit
(used_supports) never go into a curse trial. Real PoB, on test_search29's fresh Spark skeleton."""
import faulthandler

import pytest

from builder import clock
from builder.data import GameData
from builder.request.schema import BuildRequest, Choices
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
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_a_seed_another_group_holds_to_its_limit_stays_out_of_the_curse_trials(engine, monkeypatch):
    from builder.search import gems as gems_module
    from builder.search.gems import CURSE_LABEL, Gems

    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"], require=Choices()))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    seeds = search.gems.curse_damage_supports()
    assert "Impending Doom" in seeds
    held = "Impending Doom"  # (stands for a Lineage seed another group holds: Hayoxi's Fulmination on b15)
    real = Gems.used_supports
    monkeypatch.setattr(Gems, "used_supports", lambda self, groups, except_group: real(self, groups, except_group) | {held})
    tried = []
    real_set = search.build.set_group

    def record(**kw):
        if kw.get("label") == CURSE_LABEL or kw.get("gems"):
            tried.append([g["name"] for g in kw.get("gems") or []])
        return real_set(**kw)

    monkeypatch.setattr(search.build, "set_group", record)
    monkeypatch.setattr(gems_module, "CURSE_SEEDS", True)
    monkeypatch.setattr(gems_module, "CURSE_SECONDS", 60.0)
    search.gems.curse_task = True
    search.gems.curse_round(clock.now() + 120)
    assert tried, "the curse round ran no trial"
    assert not any(held in names for names in tried), tried
