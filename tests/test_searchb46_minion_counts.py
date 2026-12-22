"""(SEARCHB46 row 4; MECHR61's find, an UNDERCOUNT) Spare Spirit summons more of a persistent minion the build has, after
every other persistent skill had its turn (pure: a stand-in build charges Spirit as PoB does; one real-PoB test)."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from builder.search import minion_counts

MINION = {"CreatesMinion", "Persistent", "Minion"}


class Build:
    """Minion gems by group: {"name", "each": Spirit a minion past the `free` ones, "worth": score a minion, "summon"}."""

    def __init__(self, spirit: float, *gems: dict) -> None:
        self.spirit, self.gems = spirit, {i + 1: {"free": 0, "worth": 1.0, "count": 1, **g} for i, g in enumerate(gems)}
        self.calls: list[str] = []
        self.refresh()

    def standing(self, g: dict) -> int:
        return max(g["count"], g.get("fresh", 1))

    def left(self) -> float:
        return self.spirit - sum(g["each"] * max(g["count"] - g["free"], 0) for g in self.gems.values())

    def refresh(self) -> float:
        self.stats = {"SpiritUnreserved": self.left()}
        self.score = sum(g["worth"] * self.standing(g) for g in self.gems.values()) + self.bonus()
        return self.score

    def bonus(self) -> float:
        return 0.0

    def groups(self) -> list[dict]:
        return [{"index": i, "enabled": True, "gems": [{"name": g["name"], "skillId": f"id {g['name']}"}]} for i, g in self.gems.items()]

    def snapshot(self) -> dict:
        return {i: dict(g) for i, g in self.gems.items()}

    def restore(self, snap: dict) -> None:
        self.gems = {i: dict(g) for i, g in snap.items()}
        self.refresh()

    def call(self, what: str, **kw):
        self.calls.append(what)
        if what == "stats":
            return {"SpiritUnreserved": self.left()}
        if what == "setGemCount":
            self.gems[kw["group"]]["count"] = kw["count"]
            return {"stats": {"SpiritUnreserved": self.left()}}
        assert what == "activeSkills", what  # (bridge.gemCounts lists no gem at a count of 1: POE2T36887)
        # (as PoB: the skill's name isn't the gem's)
        return {"skills": [{"group": i, "skillId": f"id {g['name']}", "name": f"{g['name']} Minion", "summon": {
            "persistent": True, "duration": 0, "gemCount": g["count"], "desired": g.get("fresh", 1), "limit": self.standing(g),
            "limitFrom": "count" if g["count"] > 1 else "default",
            **(g.get("summon") or {})}} for i, g in self.gems.items()]}


def gems_of(build: Build, types: set = MINION, companions: tuple = ()) -> SimpleNamespace:
    return SimpleNamespace(build=build, resolve=build.refresh, ctx=SimpleNamespace(skill_types=lambda name: types),
                           creates_companion=lambda name: name in companions)


def fill(build: Build, floor: float = 0.0, **kw) -> bool:
    return minion_counts.fill(gems_of(build, **kw), floor, lambda b: None)


def test_spare_spirit_summons_as_many_as_it_holds():
    build = Build(100.0, {"name": "Skeletal Arsonist", "each": 30.0})
    assert build.left() == 70.0 and fill(build)
    assert build.gems[1]["count"] == 3 and build.left() == 10.0
    assert not fill(build)  # (nothing more fits)


def test_the_free_skeletal_warriors_are_counted():
    """A fresh gem (a count of 1) is 2 Warriors, both free: the third is the first that costs Spirit."""
    build = Build(50.0, {"name": "Skeletal Warrior Minion", "each": 20.0, "free": 2, "fresh": 2})
    assert build.left() == 50.0 and fill(build)
    assert build.gems[1]["count"] == 4 and build.left() == 10.0


def test_the_spirit_you_asked_to_keep_stays():
    build = Build(100.0, {"name": "Skeletal Arsonist", "each": 30.0})
    assert fill(build, floor=35.0) and build.gems[1]["count"] == 2 and build.left() == 40.0


def test_the_better_minion_gets_the_spirit():
    build = Build(100.0, {"name": "Weak", "each": 20.0, "worth": 1.0}, {"name": "Strong", "each": 20.0, "worth": 5.0})
    assert fill(build)
    assert build.gems[2]["count"] == 4 and build.gems[1]["count"] == 1


def test_no_gain_changes_nothing():
    build = Build(100.0, {"name": "Useless", "each": 20.0, "worth": 0.0})
    assert not fill(build) and build.gems[1]["count"] == 1


@pytest.mark.parametrize("gem, kw", [
    ({"name": "Summon Infernal Hound", "each": 10.0, "summon": {"fixed": 1}}, {}),  # (the game fixes its number)
    ({"name": "Tame Beast", "each": 10.0}, {"companions": ("Tame Beast",)}),  # (its own limit: Gems.companion_room)
    ({"name": "Imps", "each": 10.0, "summon": {"limitFrom": None}}, {}),  # (a Limit of its own)
    ({"name": "Imps", "each": 10.0, "summon": {"persistent": False}}, {}),
    ({"name": "Imps", "each": 10.0, "summon": {"duration": 8}}, {}),
    ({"name": "No charge", "each": 0.0}, {}),  # (PoB reserves nothing a minion: it would read as free)
    ({"name": "Before MECHR61", "each": 10.0, "summon": {"gemCount": None}}, {}),
])
def test_what_is_never_raised(gem, kw):
    build = Build(100.0, gem)
    assert not fill(build, **kw) and build.gems[1]["count"] == 1


def test_no_minion_gem_costs_no_pob_call_and_the_switch_turns_it_off(monkeypatch):
    build = Build(100.0, {"name": "Skeletal Arsonist", "each": 30.0})
    assert not fill(build, types={"Buff", "Persistent"}) and not build.calls
    monkeypatch.setenv(minion_counts.SWITCH, "0")
    assert not fill(build)


def test_a_better_buff_can_still_take_the_minions_spirit():
    build = Build(100.0, {"name": "Skeletal Arsonist", "each": 30.0, "count": 3})
    gems, seen = gems_of(build), []

    def again(worth: float) -> bool:
        seen.append(build.gems[1]["count"])
        build.gems[2] = {"name": "Herald", "each": 60.0, "free": 0, "worth": worth, "count": 1}
        build.refresh()
        return True

    assert minion_counts.refit(gems, lambda: again(9.0), lambda b: None) and seen == [1]
    assert 2 in build.gems and build.gems[1]["count"] == 1
    build = Build(100.0, {"name": "Skeletal Arsonist", "each": 30.0, "count": 3})
    gems = gems_of(build)
    assert not minion_counts.refit(gems, lambda: again(0.5), lambda b: None)
    assert 2 not in build.gems and build.gems[1]["count"] == 3  # (not better: as it was)


def test_the_persistent_step_ends_with_the_minions():
    """Gems.persistent_round: only when no other persistent skill raised the score."""
    import inspect

    from builder.search.gems import Gems

    source = inspect.getsource(Gems.persistent_round)
    assert "return minion_counts.fill(self, spare_floor, takeback_snapshot) or self.relevel_added()" in source
    assert "minion_counts.refit(self, again, takeback_snapshot)" in inspect.getsource(Gems.optimize_persistent)


SCEPTRE = ("Rarity: NORMAL\nRattling Sceptre\nItem Level: 80\nImplicits: 1\n"
           "{tags:minion}Grants Skill: Level 20 Skeletal Warrior Minion")


@pytest.mark.skipif(os.environ.get("POE2_REAL_POB") != "1", reason="real PoB only (POE2_REAL_POB=1)")
def test_a_sceptres_own_warriors_keep_a_raised_count():
    from builder.pob.engine import PobEngine

    engine = PobEngine()
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("equip", slot="Weapon 1", raw=SCEPTRE, fields=[])
    group = next(g for g in engine.call("groups")["groups"] if any("Skeletal Warrior" in gem["name"] for gem in g["gems"]))
    engine.call("setGemCount", group=group["index"], gem=1, count=4, fields=["SpiritUnreserved"])
    again = next(r for r in engine.call("gemCounts")["rows"] if "Skeletal Warrior" in r["name"])
    assert again["count"] == 4


def test_a_raised_count_is_a_step_in_the_play_guide():
    """(MECHR62, AUDIT108 A67-540: 13 Skeletal Snipers only stand if the player sets 13; the guide didn't say so)"""
    build = Build(100.0, {"name": "Skeletal Sniper", "each": 10.0, "worth": 2.0, "count": 6},
                  {"name": "Skeletal Warrior Minion", "each": 10.0, "free": 2, "fresh": 2, "count": 2},
                  {"name": "Skeletal Arsonist", "each": 10.0})
    build.objective = SimpleNamespace(dps=lambda stats: 100.0 * build.score)
    search = SimpleNamespace(build=build, gems=gems_of(build), settle=build.refresh)
    headline = 100.0 * build.score
    row, = minion_counts.guide_rows(search, headline)  # (the other two stand at what a fresh gem summons)
    assert row["play"].startswith('set Skeletal Sniper to 6 minions ("Set Minion Count"') and row["counted"] and row["kind"] == "player"
    assert row["dps_with"] == headline and row["dps_without"] == headline - 1000.0 and "with 1" in row["play"]
    assert build.gems[1]["count"] == 6 and 100.0 * build.score == headline  # (put back)
    quiet, = minion_counts.guide_rows(search, headline, trials=False)
    assert quiet["change"] == 0.0 and "set Skeletal Sniper to 6 minions" in quiet["play"]
