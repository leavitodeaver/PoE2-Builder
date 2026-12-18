"""MECHR39 (the 1.0 rename sweep): PoB 0.5 left Voltaic Barrier's beam unnamed; the 1.0 overlay names it "Voltaic Beam".
voltaic_beams finds it by its id and cuts PoB's own entry under its own name (was: only the unnamed one, so under 1.0
the model returned nothing and PoB's flat 1.4-a-second beam stayed in Full DPS)."""
from pathlib import Path
from types import SimpleNamespace

from builder.search import assumptions, models


class Fake:
    def __init__(self, beam_name, beam_id):
        self.objective = SimpleNamespace(press_scales={}, full=False)
        self.group = {"index": 2, "enabled": True, "fullDPS": True,
                      "skills": [{"name": "Voltaic Barrier", "id": "VoltaicBarrierPlayer"},
                                 {"name": beam_name, "id": beam_id}]}

    def groups(self):
        return [self.group]

    def call(self, name, **kw):
        assert name == "useRates"
        return {"rates": [{"TotalDPS": 70.0, "speed": 1.4} if kw["actives"] == [2] else {"speed": 1.0, "duration": 6}]}


def _cuts(build):
    cuts = []
    assumptions.voltaic_beams(build, SimpleNamespace(name="Boneshatter"), cuts.append)
    return cuts


def test_1_0_named_beam_found_by_id_and_cut_by_its_name():
    assert _cuts(Fake("Voltaic Beam", models.VOLTAIC_BEAM_ID)) == [{"Voltaic Beam": 70.0}]


def test_05_unnamed_beam_still_cut():
    assert _cuts(Fake("", None)) == [{"": 70.0}]


def test_overlay_names_the_beam():
    ov = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0"
    skills = ov / (ov / "current.txt").read_text(encoding="utf-8").strip() / "Data" / "Skills" / "other.lua"
    if not skills.is_file():
        import pytest
        pytest.skip("no 1.0 overlay here")
    text = skills.read_text(encoding="utf-8", errors="replace")
    at = text.index(f'skills["{models.VOLTAIC_BEAM_ID}"]')
    assert 'name = "Voltaic Beam"' in text[at:at + 120]
