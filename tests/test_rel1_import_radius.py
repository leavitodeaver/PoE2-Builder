"""(R10 REL1; the manager 9 Dec 08:02, TREE1's turn 6; 1.0.0 line 1514) An imported 0.5 build loses, on its 1.0 load, the
passives only a jewel's radius held, the radius being 30% smaller: listed with the jewel, the points said to come back."""
from __future__ import annotations

import faulthandler
from pathlib import Path

import pytest

from builder.pob import codes
from builder.search import import10

CODES = Path(__file__).parent / "fixtures" / "codes"
EXAMPLE15 = CODES / "example15_comet_three_meta_groups.txt"
FROM_NOTHING_LOST = {"Brain Storm", "Chakra of Elements", "Brain Freeze", "Tempered Mind"}  # (TREE1's probes 16457-16460)


def test_spec_nodes_reads_the_active_spec():
    xml = ('<PathOfBuilding2><Tree activeSpec="2"><Spec nodes="1,2,3"/><Spec title="b" nodes="7, 5,x"/></Tree>'
           '</PathOfBuilding2>')
    assert import10.spec_nodes(xml) == [5, 7]
    assert import10.spec_nodes('<Tree><Spec nodes="4,3"/></Tree>') == [3, 4]
    assert import10.spec_nodes("<PathOfBuilding2/>") == []


def test_notes_name_the_jewel_and_the_points(monkeypatch):
    rows = [{"id": 1, "name": "Brain Storm", "jewel": "From Nothing", "centre": "Conduit"},
            {"id": 2, "name": "Tempered Mind", "jewel": "From Nothing", "centre": "Conduit"},
            {"id": 3, "name": "Gore Spike", "type": "Notable"}]
    jewel, other = import10.radius_notes(rows)
    assert jewel.startswith("From Nothing (around Conduit): 2 passives fall outside the 1.0 radius")
    assert "Brain Storm, Tempered Mind" in jewel and "2 points come back to spend" in jewel and "line 1514" in jewel
    assert "Gore Spike" in other and "not a jewel radius" in other

    class Build:
        def call(self, method, **args):
            raise AssertionError("no engine call under 0.5")

    monkeypatch.setenv("POE2_RULES", "0.5")
    assert import10.radius_losses(Build(), "<Tree><Spec nodes=\"1\"/></Tree>") == []


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_example_15_loses_from_nothings_four_notables(engine, monkeypatch):
    xml = codes.decode(EXAMPLE15.read_text().strip())
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setenv("POE2_OLD_CODES", "0")  # (U278: else this old code's passives are joined anew, and the jewel holds other ones)
    engine.call("loadXml", xml=xml)
    rows = import10.radius_losses(engine, xml)
    lost = {r["name"] for r in rows if r.get("jewel")}
    print("PROBE 1.0 dropped", rows)
    assert lost == FROM_NOTHING_LOST
    assert all(r["jewel"] == "From Nothing" for r in rows if r["name"] in FROM_NOTHING_LOST)
    assert any("4 passives fall outside the 1.0 radius" in n for n in import10.radius_notes(rows))

    # (E0: the live 1.0.1 data draws 1.0's radius whatever POE2_RULES says after the boot, so PoB drops the four either way;
    # 0.5's rules still list no loss, as they speak of 1.0's change. Was: PoB itself kept them under 0.5.)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert import10.radius_losses(engine, xml) == []
