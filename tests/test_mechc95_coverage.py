"""MECHC95: coverage templates closed by MECH-C models (pure: no PoB engine)."""
from builder.search import flasks

ZERPHI = "38% increased Corrupted Charms effect duration"


def test_corrupted_charm_duration_reads_the_line():
    assert flasks.corrupted_charm_duration([ZERPHI, "10% reduced Corrupted Charms effect duration"]) == 28
    assert flasks.corrupted_charm_duration(["38% increased Charm Effect Duration"]) == 0
    assert flasks.corrupted_charm_duration(None) == 0


def test_corrupted_charm_duration_only_lengthens_corrupted_charms():
    gain = flasks.Charges(charm_duration_inc=20, corrupted_charm_duration_inc=38)
    charm = {"kind": "Charm", "duration": 4.0}
    assert flasks.duration(charm, gain) == 4.0 * 1.2
    assert abs(flasks.duration({**charm, "corrupted": True}, gain) - 4.0 * 1.58) < 1e-9
    # a corrupted FLASK isn't a charm: the line doesn't touch it
    assert flasks.duration({"kind": "Flask", "duration": 4.0, "corrupted": True}, gain) == 4.0
