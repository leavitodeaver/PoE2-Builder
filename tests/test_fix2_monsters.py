"""FIX2, U326: the search ranks Spectres and tamed beasts by what the build then gets from them (their skill's time from its
animation, their projectiles' spread on the boss, their trigger pairs), not by Path of Building's bare numbers."""

import pytest

from builder import rules10
from builder.search import models

SPECTRE, BEAST = "SummonSpectrePlayer", "SummonBeastPlayer"


@pytest.fixture(autouse=True)
def live_rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert rules10.on()


def timed_skill(slower: bool) -> tuple[str, int, float]:
    """(monster id, its skill's number, x uses) of a monster skill whose animation lasts longer (or less long) than the
    table says, with no other model on it."""
    lists = models.monster_skill_lists()
    for mid, rows in sorted(models.anim_lengths()["monsters"].items()):
        for at, sid in enumerate((lists.get(mid) or [[]])[0], 1):
            row = rows.get(sid)
            if not row or not row.get("table_ms") or not row.get("ms"):
                continue
            ratio = row["table_ms"] / row["ms"]
            if not (ratio < 0.7 if slower else ratio > 1.3):
                continue
            mods = models.spectre_stat_mods([group(mid, at)])[0]
            if [m["tag"] for m in mods] == [models.ANIM_ENTRY]:
                return mid, at, ratio
    raise AssertionError("no such monster in the lists")


def group(mid: str, at: int, index: int = 1, gem: str = SPECTRE) -> dict:
    return {"index": index, "enabled": True, "gems": [], "skills": [
        {"id": gem, "name": "Spectre", "minion": mid, "minionSkill": at}]}


def rate(mid: str, at: int, dps: float, speed: float = 1.0, **more) -> dict:
    row = {"index": at, "name": "Slam", "TotalDPS": dps, "Speed": speed, "CastRate": speed, **more}
    return {"id": mid, "name": mid.split("/")[-1], "CombinedDPS": dps, "TotalDPS": dps, "Speed": speed, "CastRate": speed,
            "skill": at, "spiritFlat": 50.0, "skills": [row]}


def test_the_animation_changes_who_wins():
    """The row's own example: 5,300 against 5,000 in Path of Building's numbers, 2,800 against 7,100 in the game's."""
    slow, slow_at, slow_x = timed_skill(True)
    fast, fast_at, fast_x = timed_skill(False)
    bare = [rate(slow, slow_at, 5300.0), rate(fast, fast_at, 5000.0)]
    assert models.monster_best(bare, 100, 100, "beastList")[0] == slow
    got = models.monster_rates_in_game(bare, BEAST)
    best = models.monster_best(got, 100, 100, "beastList")
    assert best[0] == fast and best[1] == fast_at
    assert got[0]["CombinedDPS"] == pytest.approx(5300 * slow_x, rel=1e-3) and got[1]["skills"][0]["TotalDPS"] == pytest.approx(
        5000 * fast_x, rel=1e-3)
    assert "Path of Building alone: 5,000.0 DPS" in best[2]["basis"]
    assert [x[0] for x in models.monster_runners_up(got, 100, 100, "beastList", fast)] == [slow]
    assert bare[0]["TotalDPS"] == 5300.0  # (the answer itself is left alone)


def test_a_cooldown_still_holds_the_uses():
    """A skill held to one use in 5 s gains nothing from a shorter animation, and loses nothing while the longer one still
    fits; one near its cooldown's pace is held at it."""
    fast, fast_at, fast_x = timed_skill(False)
    slow, slow_at, slow_x = timed_skill(True)
    held = lambda mid, at, free, speed, cool: models.monster_rates_in_game(  # noqa: E731
        [rate(mid, at, 1000.0, speed, CastRate=free, Cooldown=cool)], SPECTRE)[0]["skills"][0]
    assert held(fast, fast_at, 1.0, 0.2, 5.0)["TotalDPS"] == pytest.approx(1000.0)
    assert held(slow, slow_at, 1.0, 0.2, 5.0)["TotalDPS"] == pytest.approx(1000.0)
    near = held(fast, fast_at, 1.0, 1.0, 1 / 1.1)  # (1 use a second, at most 1.1)
    assert near["Speed"] == pytest.approx(1.1) and near["TotalDPS"] == pytest.approx(1100.0)
    assert held(slow, slow_at, 1.0, 1.0, 1.0)["TotalDPS"] == pytest.approx(1000.0 * slow_x, rel=1e-3)


def test_the_present_monsters_own_lines_dont_count_for_the_others():
    """The lines of the monster the group holds sit on the group, so they are in every rated number: taken out once."""
    fast, fast_at, fast_x = timed_skill(False)
    slow, slow_at, slow_x = timed_skill(True)
    installed = models.monster_multipliers(models.spectre_stat_mods([group(slow, slow_at, 4)])[0])
    assert installed[4]["Speed"] == pytest.approx(slow_x, rel=1e-3) and installed[4]["Damage"] == 1.0
    seen = [rate(slow, slow_at, 5300.0 * slow_x, slow_x), rate(fast, fast_at, 5000.0 * slow_x, slow_x)]
    got = models.monster_rates_in_game(seen, BEAST, installed=installed[4])
    assert got[0]["TotalDPS"] == pytest.approx(5300 * slow_x, rel=1e-3)
    assert got[1]["TotalDPS"] == pytest.approx(5000 * fast_x, rel=1e-3)


def test_the_other_monster_models_count_too():
    """A lobbed throw that scatters round the boss lands rarely: x0.04 and up. Damage over time takes the Damage part."""
    lists, facts = models.monster_skill_lists(), models.spectre_spread_facts()
    mid, at = next((mid, at) for mid, (skills, _) in sorted(lists.items()) for at, sid in enumerate(skills, 1)
                   if sid in facts and models.spectre_spread_share(facts[sid], 0.3) < 0.5)
    lines = models.monster_multipliers(models.spectre_stat_mods([group(mid, at)], boss_radius=0.3)[0])[1]
    row = {**rate(mid, at, 1000.0), "CombinedDPS": 1500.0}
    got = models.monster_rates_in_game([row], SPECTRE, boss_radius=0.3)[0]
    assert lines["Damage"] < 0.5 and got["TotalDPS"] == pytest.approx(1000 * lines["Damage"] * lines["Speed"])
    assert got["CombinedDPS"] == pytest.approx(got["TotalDPS"] + 500 * lines["Damage"])


def test_nothing_changes_where_the_models_are_off():
    slow, slow_at, _ = timed_skill(True)
    bare = [rate(slow, slow_at, 5300.0)]
    got = models.monster_rates_in_game(bare, SPECTRE, {models.ANIM_ENTRY})
    assert got[0]["TotalDPS"] == 5300.0 and "pob" not in got[0]


def test_a_species_under_trial_is_scored_with_its_own_lines():
    """choose_beast_mods sets another species and scores it: the lines of the one before it must not stay on the group."""
    from builder.search.assumptions import Assumptions

    slow, slow_at, slow_x = timed_skill(True)
    fast, fast_at, fast_x = timed_skill(False)
    held = {"minion": (slow, slow_at)}

    class B:
        ctx = None

        def groups(self):
            return [group(*held["minion"], index=3, gem=BEAST), group(slow, slow_at, index=5, gem=BEAST)]

    a = Assumptions.__new__(Assumptions)
    a.build, a.beast_choices = B(), {3: {"lines": [{"line": "mine"}]}, 5: {"lines": [{"line": "other"}]}}
    old = models.spectre_stat_mods(B().groups())[0]
    a.mods = [*old, {"line": "kept"}, {"line": "beast", "tag": models.BEAST_TAG}]
    installed = models.monster_multipliers(a.beast_base(3))
    assert installed[3]["Speed"] == pytest.approx(slow_x, rel=1e-3)  # (nothing read yet: as installed)
    held["minion"] = (fast, fast_at)
    a.read_beast_lines(3)
    base = a.beast_base(3)
    now = models.monster_multipliers(base)
    assert now[3]["Speed"] == pytest.approx(fast_x, rel=1e-3) and now[5]["Speed"] == pytest.approx(slow_x, rel=1e-3)
    assert [m["line"] for m in base if "line" in m] == ["kept", "other"]
