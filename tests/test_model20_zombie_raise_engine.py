"""R10 MODEL20 on real PoB (SYNERGY8 bt7; the manager 12 Dec 07:42 / 08:52): a Raise Zombie MAIN raises whenever a corpse
or Power Charge is there, up to its casts x its share of the fight (Assumptions.zombies_alive), not once a 20 s duration
(the press model's refresh, 0.05/s). The minion-count note carries the main's raise rate. Needs the game-data dump."""
from __future__ import annotations

import faulthandler
import re

import pytest

from builder.search import models


@pytest.fixture(scope="module")
def search():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    engine = PobEngine()
    payload = make_payload(BuildRequest(main_skill=models.RAISE_ZOMBIE, level=90))
    skeleton = enumerate_skeletons(Context(payload), [models.RAISE_ZOMBIE])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    yield search
    engine.close()
    if enabled:
        faulthandler.enable()


def test_a_raise_zombie_main_raises_at_its_casts_not_once_a_duration(search):
    _, notes = search.assumptions.wanted()
    found = [n for n in notes if n.get("label", "").startswith(f"{models.RAISE_ZOMBIE}:")]
    print("PROBE zombie", [(n["label"], n["basis"][:900]) for n in found])
    assert found
    basis = found[0]["basis"]
    assert "the main skill, raised whenever a corpse or Power Charge is there" in basis
    raises = float(re.search(r"([0-9.]+) raises/s", basis).group(1))
    assert raises > 0.2  # (the press model's refresh: 1 / 20 s = 0.05)


def test_the_corpses_not_the_casts_set_the_zombies():
    # (SYNERGY8 bt7's supply, 0.149 corpses/s; POE2T21287: the main raises at 1.118/s; the press model's 0.05/s before)
    before = models.zombie_alive_count(0.05, 0.0, 0.149, 10, 20)[0]
    after = models.zombie_alive_count(1.118, 0.0, 0.149, 10, 20)[0]
    assert before == pytest.approx(0.05 * 20) and after == pytest.approx(0.149 * 20)  # (x2.98)
    assert models.zombie_alive_count(1.118, 0.0, 0.0, 10, 20)[0] == 0.0  # (nothing to pay a raise: none)
