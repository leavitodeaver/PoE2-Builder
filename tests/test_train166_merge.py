"""TRAIN 166's merge fixes (the train builder): code two lanes' commits needed only once both landed (AUDIT55 A55-2 (c);
the one storm cap of MECH-A's 90158151 and MECH-B's 6ba254b2). Pure tests: no PoB."""
from builder.search import models


def test_a_tamed_beast_reads_its_own_copys_alive_share():
    """AUDIT55 A55-2 (c): MECH-B's d9883d98 keys Build.minion_alive by copy (skill, group), and PoB names every Tamed
    Companion alike; models.beast_alive's name lookup found nothing there and read every beast alive all fight (an
    OVERCOUNT of its grounds, Beacons, Armour Break and auras). Each beast now reads its own copy's share."""
    name = "Companion: Starlit Harvester"
    alive = {(name, 9): 0.83, (name, 10): 0.70, ("Summon Skeletal Warriors", 3): 0.5}
    assert models.beast_alive(alive, name, 9)[0] == 0.83
    assert models.beast_alive(alive, name, 10)[0] == 0.70
    # (no group given: copy_get's first copy, not "alive all fight")
    assert models.beast_alive(alive, name)[0] == 0.83
    # (the old name-keyed table still reads, and no reading at all stays 1.0)
    assert models.beast_alive({name: 0.6}, name, 9)[0] == 0.6
    share, how = models.beast_alive(alive, "Companion: Quadrilla", 11)
    assert share == 1.0 and "alive all fight" in how
    assert models.beast_alive(None, name, 9)[0] == 1.0


def test_the_assumptions_pass_each_beasts_group():
    """AUDIT55 A55-2 (c): Assumptions.beast_alive_choices gives each beast choice its own group's share."""
    from builder.search import assumptions as A

    name = "Companion: Starlit Harvester"

    class Build:
        minion_alive = {(name, 9): 0.9, (name, 10): 0.4}

    a = object.__new__(A.Assumptions)
    a.build = Build()
    a.beast_choices = {9: {"skill": name, "group": 9}, 10: {"skill": name, "group": 10}}
    assert [c["alive"] for c in a.beast_alive_choices()] == [0.9, 0.4]
    assert a.beast_alive(name, 10)[0] == 0.4
