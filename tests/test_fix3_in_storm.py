"""FIX3 (MISSING_LIST U370): the ring lines "increased Skill Speed while in Storm Skills you use yourself" and "Enemies in your Storms have
-N% to all Elemental Resistances" count at the share of the fight you, or the boss, stand in your own Storms (builder/search/in_storm)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import ledger
from builder.search import bosses, in_storm, models


def test_the_ledger_reads_both_lines_on_an_item():
    entry, lines = ledger.translate("(10-12)% increased Skill Speed while in Storm Skills you use yourself")
    assert entry.on_items and ledger.item_lines(lines) == ["LedgerShare:OwnStorm (10-12)% increased Skill Speed"]
    entry, lines = ledger.translate("Enemies in your Storms have -(15-25)% to all Elemental Resistances")
    assert entry.on_items and ledger.item_lines(lines) == [
        "LedgerShare:BossInOwnStorm Nearby Enemies have (-15--25)% to all Elemental Resistances"]
    assert {c["id"]: c["own_storm"] for c in ledger.conditions() if c.get("own_storm")} == {"OwnStorm": "you", "BossInOwnStorm": "boss"}


def test_the_rings_own_words_are_the_ones_read():
    from builder.search import bloodforged

    words = [t for row in bloodforged.rows() if "Storm" in row["id"] and "Ring" in row["id"] for t in row["lines"]]
    assert len(words) == 2 and all(ledger.translate(t) for t in words)


@pytest.mark.parametrize("place, metres, walks, you, boss", [
    ("aimed", 2.0, 0.0, 0.4, 0.4),  # (within its 3 m: as long as the boss)
    ("aimed", 5.0, 0.0, 0.0, 0.4),  # (outside)
    ("landing", 5.0, 0.0, 0.4, 0.0),  # (round you, the boss 5 m off)
    ("landing", 2.0, 0.0, 0.4, 0.4),
    ("around", 5.0, 0.0, 0.5, 0.0),
    ("chases", 5.0, 0.0, 0.0, 0.5),
    ("aimed", 6.0, 2.0, 0.5 * 1.5 / 6, 0.4 * 5 / 6),  # (Advancing Storm: 1.5 s round you; its edge at the boss after 1 s of 6)
])
def test_where_the_storm_stands(place, metres, walks, you, boss):
    got = in_storm.shares(place, 0.5, 0.8, 3.0, metres, 1.0, 6.0, walks)
    assert got == pytest.approx((you, boss))


def test_several_storms_are_independent():
    assert in_storm.joined([0.5, 0.5]) == pytest.approx(0.75)
    assert in_storm.joined([]) == 0.0


class Build:
    """A build of one group with the bridge's answers a Storm needs."""

    def __init__(self, name="Firestorm", speed=1.0, distance=20, gems=(), radius=30, **row):
        self.name, self.speed, self.distance, self.gems, self.radius, self.calls = name, speed, distance, gems, radius, []
        self.skill = {"name": name, "group": 1, "spell": True, "disabled": False, **row}
        self.ctx = SimpleNamespace(request=SimpleNamespace(boss=None))
        self.stats, self.objective = {}, None

    def main_group(self):
        return {"index": 1, "mainActiveSkill": 1}

    def groups(self):
        return [{"index": 1, "enabled": True, "skills": [{"name": self.name}], "gems": [{"name": g, "enabled": True} for g in self.gems]}]

    def call(self, what, **args):
        self.calls.append(what)
        return {"getConfig": {"input": {"enemyDistance": self.distance}},
                "useRates": {"rates": [{"index": 1, "name": self.name, "speed": self.speed, "duration": 6.0}]},
                "setRates": {"sets": [{"AreaOfEffectRadius": 10, "AreaOfEffectRadiusSecondary": self.radius}]},
                "stats": {"Mana": 1000, "ManaRegenRecovery": 50, "ManaPerSecondCost": 0, "LifePerSecondCost": 0}}[what]


def read(build, main=None, exact=True):
    return in_storm.read(SimpleNamespace(build=build), [build.skill], main or build.name, exact)


def test_a_firestorm_cast_at_the_boss_you_stand_beside():
    build = Build()
    got = read(build)
    boss = {"_boss": bosses.DEFAULT, bosses.HELD_INPUT: None}
    stay = models.linger_stay(boss, 3.0, 6.0, 1.0, 1)[0]
    assert 0 < stay <= 1
    assert got["you"][0] == pytest.approx(stay) and got["boss"][0] == pytest.approx(stay)


def test_too_slow_a_cast_leaves_gaps():
    assert read(Build(speed=0.05))["you"][0] <= 0.05 * 6 + 1e-9


def test_from_range_the_boss_alone_is_in_it():
    got = read(Build(distance=60))
    assert got["you"][0] == 0.0 and got["boss"][0] > 0
    assert "outside its 3.0 m" in got["you"][1]
    wide = read(Build(distance=60, radius=70))
    assert wide["you"][0] > 0  # (a Storm wide enough to reach you)


def test_a_triggered_storm_is_not_one_you_use_yourself():
    got = read(Build(triggered=True))
    assert got["you"][0] == 0.0 and got["boss"][0] > 0
    assert "Triggered" in got["you"][1]


def test_no_storm_no_share_and_no_question_to_path_of_building():
    build = Build(name="Spark")
    assert read(build)["you"][0] == read(build)["boss"][0] == 0.0
    assert build.calls == []


def test_a_what_if_takes_the_games_own_radius():
    build = Build(radius=70)
    read(build, exact=False)
    assert "setRates" not in build.calls


def test_mana_tempest_stands_round_you_while_the_mana_lasts():
    got = read(Build(name="Mana Tempest", distance=50))
    assert got["you"][0] == 1.0 and got["boss"][0] == 0.0  # (50 a second back, 10 drained)
    skill = models.Skill(name="Mana Tempest")
    stats = {"Mana": 1000, "ManaRegenRecovery": 50, "ManaPerSecondCost": 100, "LifePerSecondCost": 0}
    assert models.mana_tempest_uptime(skill, stats, inside=True)[0] == 0.0  # (the casts alone outspend what comes back)
    stats["ManaPerSecondCost"] = 45
    drain = 0.01 * 1000 + 0.3 * 45
    on, off = 1000 / (45 + drain - 50), 1000 / 5
    assert models.mana_tempest_uptime(skill, stats, inside=True)[0] == pytest.approx(on / (on + off))


def test_the_switch(monkeypatch):
    monkeypatch.setattr(in_storm, "ON", False)
    assert read(Build())["you"][0] == 0.0
