"""SEARCHB50, FRESH1's D48: a saved build picked up again (every improving step and the finish: Search.load) forgot which enemy the
request names. Its models then fell back to the default pinnacle boss: a mapping build read 2,024 DPS where the search had 56, a
Raven Trickster build 1,550 where it had 2,219 (scratch/freshplan1, POE2T37210)."""

from __future__ import annotations

import ast
import faulthandler
from pathlib import Path

import pytest

from builder.search import inner

# What setting a build up puts on the search that picking a saved one up doesn't, and why that is right. A new name here was
# forgotten in Search.load, as boss_stats was, until somebody has shown otherwise.
SETUP_ONLY = {
    "build.phase": "which step is running: each task sets its own",
    "self.radius_lost": "what reading the code dropped: a note of that task's own summary",
    "self.seed_usable": "read once, while the code is set up (usable_gems.fit_seed)",
}
# (MISSING6, 25 Dec) Set on searchb-s47 only: a branch without it (missing-4) failed on a row for a field it doesn't have
ELSEWHERE = {"self.play_loaded": "read once, right after the code was read (press_unpressed)"}


def fields_set(cls: ast.ClassDef, name: str) -> set[str]:
    found = set()
    for method in cls.body:
        if isinstance(method, ast.FunctionDef) and method.name == name:
            for node in ast.walk(method):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(
                    node, (ast.AnnAssign, ast.AugAssign)) else []
                found |= {ast.unparse(t).replace("self.build.", "build.") for t in targets if isinstance(t, ast.Attribute)}
    return found


def test_every_field_a_setup_puts_is_put_back_by_load():
    tree = ast.parse(Path(inner.__file__).read_text(encoding="utf-8"))
    search = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Search")
    put, back = fields_set(search, "setup") | fields_set(search, "setup_seed"), fields_set(search, "load")
    assert "build.boss_stats" in put and "build.boss_stats" in back
    assert put - back - set(ELSEWHERE) == set(SETUP_ONLY)


@pytest.fixture(scope="module")
def engine():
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


@pytest.mark.parametrize("fight", [{"objective": "mapping"}, {"objective": "boss", "boss": "The Raven Trickster"}],
                         ids=["mapping", "a named boss"])
def test_a_loaded_build_fights_the_enemy_the_request_names(engine, fight):
    """Mind over Matter: the enemy's hits take the Mana the attacks cost, so the enemy moves the DPS."""
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.skeletons import enumerate_skeletons

    request = BuildRequest(level=90, ascendancies=["Gemling Legionnaire"], main_skill="Ice Shot",
                           require={"passives": ["Mind Over Matter"]}, **fight)
    payload = make_payload(request)
    skeleton = enumerate_skeletons(Context(payload), ["Ice Shot"])[0][0].as_dict()
    made = inner.Search(engine, None, payload, skeleton, 0)
    made.setup(quests=False)
    made.settle_still()
    before, enemy, state = made.build.objective.dps(made.build.stats), dict(made.build.boss_stats), made.state()
    print("in the search", round(before, 2), enemy)
    again = inner.Search(engine, None, payload, skeleton, 1)
    again.load(state)
    assert enemy and again.build.boss_stats == enemy
    again.settle_still()
    after = again.build.objective.dps(again.build.stats)
    print("loaded back and settled", round(after, 2))
    assert after == pytest.approx(before, rel=1e-3)
