"""MECHR34: "Hits from your Sand Disks inflict N Wind Blade" (Maraketh Artefacts / Edge of Confluence): the build's own
Sand Disk hits join the main's Wind Blades as one stream on the boss (10 at most)."""
import pytest

from builder import rules10
from builder.search import mechr1

LINE = "Hits from your Sand Disks inflict 1 Wind Blade"
ROW = {"TotalDPS": 1000.0, "AverageHit": 500.0, "CritChance": 0.0, "PhysicalHitAverage": 400.0,
       "PhysicalCritAverage": 800.0}


@pytest.fixture(autouse=True)
def _rules(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)


def test_line_read():
    assert mechr1.sand_disk_blades([LINE]) == 1
    assert mechr1.sand_disk_blades(["Hits from your Sand Disks inflict 2 Wind Blades"]) == 2
    assert mechr1.sand_disk_blades(["Hits from Sand Disks created by Supported Skills Break 5 Armour"]) == 0


def test_sources_main_set_and_dunes():
    sets = [{"label": "Strike", "PhysicalHitAverage": 999.0},
            {"label": "Sand Disks", "CritChance": 50.0, "PhysicalHitAverage": 100.0, "PhysicalCritAverage": 300.0}]
    got = mechr1.disk_blade_sources("Sand Scour", (3.0, 10.0, "how", "Sand Scour"), sets, (0.9, 50.0, "dunes"))
    assert [(h, p) for h, p, _w in got] == [(3.0, 200.0), (0.9, 50.0)]
    # another main's disks (a round behind: the attribute names its main) and a set without Physical add nothing
    assert mechr1.disk_blade_sources("Perforate", (3.0, 10.0, "how", "Sand Scour"), sets) == []
    assert mechr1.disk_blade_sources("Sand Scour", (3.0, 10.0, "how", "Sand Scour"), [{"label": "Sand Disks"}]) == []


def test_no_line_or_no_disks_unchanged():
    assert mechr1.wind_blade_model("X", True, 0.0, [], ROW, disks=[(3.0, 100.0, "d")]) == ([], [])
    assert mechr1.wind_blade_model("X", True, 0.0, [LINE], ROW, disks=[]) == ([], [])
    plain = mechr1.wind_blade_model("X", True, 1.0, [], ROW)
    same = mechr1.wind_blade_model("X", True, 1.0, [], ROW, disks=[(3.0, 100.0, "d")])
    assert plain[0] == same[0]


def test_disks_alone():
    # 0.4 disk hits/s (slower than one per 2 s): each blade goes off alone, 20% of 100 Physical
    mods, notes = mechr1.wind_blade_model("X", True, 0.0, [LINE], ROW, disks=[(0.4, 100.0, "d")])
    assert notes[0]["inflicted"] == pytest.approx(0.4)
    assert mods[0]["value"] == pytest.approx(100 * 0.4 * 0.2 * 100 / 1000)


def test_one_stream_with_the_main():
    # main 2 hits/s x 1 blade at 400; disks 3 hits/s x 1 blade at 100: 5 blades/s at a mean 220, cycle 10/5 + 2 = 4 s
    mods, notes = mechr1.wind_blade_model("X", True, 1.0, [LINE], ROW, disks=[(3.0, 100.0, "d")])
    assert notes[0]["inflicted"] == pytest.approx(5.0)
    assert mods[0]["value"] == pytest.approx(100 * (10 * 0.2 * 220 / 4.0) / 1000)
    alone = mechr1.wind_blade_model("X", True, 1.0, [], ROW)[0][0]["value"]
    assert mods[0]["value"] < alone  # weaker disk blades fill the shared cap: the cap binds the stream


def test_unique_plus_one_on_disk_hits():
    texts = [LINE, "Hits which inflict Wind Blades on Unique targets inflict +1 Wind Blade"]
    _m, notes = mechr1.wind_blade_model("X", True, 0.0, texts, ROW, disks=[(0.4, 100.0, "d")])
    assert notes[0]["inflicted"] == pytest.approx(0.8)


def test_dunes_source_reads_the_published_disks(monkeypatch):
    from types import SimpleNamespace

    from builder.preview import master_at_arms as maa

    monkeypatch.setattr(maa, "is_master", lambda build: True)
    build = SimpleNamespace(dunes_disks=(2.25, 0.2, "dunes"))
    assert maa.dunes_blade_source(build, 500.0) == (2.25, 100.0, "dunes")
    assert maa.dunes_blade_source(SimpleNamespace(dunes_disks=None), 500.0) is None
    assert maa.dunes_blade_source(build, 0.0) is None
