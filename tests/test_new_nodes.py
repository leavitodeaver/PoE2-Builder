"""The six 1.0 nodes on existing ascendancies (R10 NEWD2; RESEARCH103 R103-4, poe2db's datamined cards; 1.0.0 lines
747, 754-756, 784-786): virtual nodes the tool applies (builder/preview/new_nodes.py), a point each."""

from __future__ import annotations

import faulthandler
from types import SimpleNamespace

import pytest

from builder.data import GameData
from builder.preview import new_nodes as nn
from builder.request.schema import BuildRequest, Choices


class _Build:
    def __init__(self, ascendancy="Infernalist", passives=("Loyal Hellhound",), taken=(), fire=0.0, chaos=0.0):
        self.class_ascendancy = ascendancy
        self.new_nodes = list(taken)
        self._facts = {"ascendClassName": ascendancy, "passives": [{"name": p} for p in passives]}
        self._config = {"input": {"enemyFireResist": fire, "enemyChaosResist": chaos}}

    def call(self, method, **_):
        return {"facts": self._facts, "getConfig": self._config}[method]


def test_points_and_gating(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    build = _Build(taken=("Loyal Pack", "Order of the Keepers"))
    assert nn.taken(build, "Infernalist") == ["Loyal Pack"] and nn.points(build, "Infernalist") == 1
    assert nn.points(build, "Witch") == 0
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert nn.points(build, "Infernalist") == 0  # (1.0 content only)


def test_the_hound_command_is_pressed_only_when_it_beats_the_main():
    presses, gain = nn.hound_presses(3, 2000.0, 1000.0)
    assert presses == pytest.approx(3 / 7.5) and gain == pytest.approx(1000.0)
    assert nn.hound_presses(3, 2000.0, 3000.0)[0] == 0  # (the main deals more in the press's second)
    assert nn.hound_presses(0, 2000.0, 0.0) == (0.0, 0.0)


def test_the_model_reads_the_builds_hounds_and_keeper(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    main, stats = SimpleNamespace(name="Fireball"), {"TotalDPS": 500.0}
    boom = (1632 + 2447) / 2 * 0.5  # (50% Fire resistance)
    mods, notes, added = nn.new_nodes_model(_Build(fire=50), main, stats)
    assert added == pytest.approx(boom / 7.5)  # (Loyal Hellhound alone: one hound, line 754)
    assert any(m.get("playerTime") for m in mods)
    assert any("Loyal Pack" in n["basis"] for n in notes if "not taken" == n["value"])
    _, _, added3 = nn.new_nodes_model(_Build(fire=50, taken=("Loyal Pack",)), main, stats)
    assert added3 == pytest.approx(3 * boom / 7.5)
    assert nn.new_nodes_model(_Build(passives=()), main, stats)[2] == 0  # (no Loyal Hellhound: no hound)
    witch = _Build(ascendancy="Blood Mage", passives=())
    assert nn.new_nodes_model(_Build(ascendancy="Titan"), main, stats) == ([], [], 0.0)
    assert nn.new_nodes_model(witch, main, stats)[2] == 0
    chayula = _Build(ascendancy="Acolyte of Chayula", passives=(), taken=("Shared Teachings",), chaos=0)
    _, notes, added = nn.new_nodes_model(chayula, main, stats)
    assert added == 0 and any(n["label"].startswith("Shared Teachings") and n["value"] == 0 for n in notes)
    chayula.new_nodes.append("Order of the Keepers")
    _, notes, added = nn.new_nodes_model(chayula, main, stats)
    assert added == pytest.approx((531 + 797) / 2 / 15.0)  # (one use a Keeper revival)
    assert any(n["label"].startswith("Order of the Keepers") and n["value"] == 0 for n in notes)  # (a GAP row)


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_an_infernalist_takes_loyal_pack_for_a_point_on_real_pob(engine, monkeypatch):
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons
    from builder.search.tree import ASCENDANCY_POINTS

    monkeypatch.delenv("POE2_RULES", raising=False)
    request = BuildRequest(main_skill="Fireball", class_name="Witch", ascendancies=["Infernalist"],
                           require=Choices(passives=["Loyal Hellhound"]))
    ctx = Context(make_payload(request))
    skeleton = enumerate_skeletons(ctx, ["Fireball"])[0][0]
    search = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.tree.ascendancy_round()
    facts = search.build.call("facts", fields=[])
    assert "Loyal Hellhound" in {p["name"] for p in facts["passives"]}
    spent = search.build.call("summary").get("ascendancyAllocated", 0)
    assert spent + nn.points(search.build, "Infernalist") <= ASCENDANCY_POINTS
    assert search.tree.ascendancy_points() == ASCENDANCY_POINTS - nn.points(search.build, "Infernalist")
    assert any("Infernal Hound: Command" in n.get("label", "") for n in search.assumptions.active)
    # forced: Loyal Pack held, its point left free by PoB's round
    search.build.new_nodes = ["Loyal Pack"]
    search.tree._ascendancy_round()
    assert search.build.call("summary").get("ascendancyAllocated", 0) <= ASCENDANCY_POINTS - 1


def test_herald_of_chayula_is_a_decay_source(monkeypatch):
    """NEWD3 job (4): Herald of Chayula's 10 Decay per non-Herald Attack Hit, at the main skill's hits a second, a
    source for models.decay_on_target (build.decay_sources); a spell main or no node: none."""
    from builder.search import models

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.decay_from_hits("Herald of Chayula", 3.0) == pytest.approx(30.0)
    assert models.decay_from_hits("Contagion", 3.0) == 0.0  # (a per-second source, not a per-hit one)
    stats = {"TotalDPS": 500.0, "Speed": 2.0, "HitChance": 90.0}
    build = _Build(ascendancy="Acolyte of Chayula", passives=(), taken=("Herald of the Dreamer",))
    _, notes, added = nn.new_nodes_model(build, SimpleNamespace(name="Quarterstaff Strike", attack=True), stats)
    assert build.decay_sources == [("Herald of Chayula", pytest.approx(10 * 2.0 * 0.9), 1.0)]
    assert added == 0  # (no DPS by itself)
    assert any(n["label"].startswith("Herald of Chayula: Decay") for n in notes)
    share, _ = models.decay_on_target(build.decay_sources, 0.0)
    assert share == 1.0  # (the existing reader takes it: held all fight with no remover)
    nn.new_nodes_model(build, SimpleNamespace(name="Fireball", attack=False), stats)
    assert build.decay_sources == []
    nn.new_nodes_model(_Build(ascendancy="Titan"), SimpleNamespace(name="Fireball"), stats)
