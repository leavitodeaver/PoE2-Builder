"""(U362) Lightning Warp and His Vile Intrusion on the real Path of Building: a bare build before and after the rule."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest, Choices
from builder.search import near_death
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

FIELDS = ["TotalDPS", "AverageDamage", "Speed"]


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


@pytest.fixture(scope="module")
def warp(engine):
    payload = make_payload(BuildRequest(main_skill="Lightning Warp", ascendancies=["Stormweaver"], require=Choices()))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Warp"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def read(build, mods):
    return build.call("setAssumptions", mods=mods, fields=FIELDS)["stats"]


def rule(build, main="Lightning Warp"):
    return near_death.model(build, build.call("activeSkills")["skills"], main)


def test_the_warp_alone_counts_for_the_part_under_the_cull_threshold(warp):
    build = warp.build
    share, _ = near_death.threshold(build)
    plain = read(build, [])
    mods, notes = rule(build)
    ours = read(build, mods)
    print("PROBE warp alone", plain, ours, share, notes)
    assert 0 < share < 0.2 and plain["TotalDPS"] > 0
    assert ours["TotalDPS"] == pytest.approx(plain["TotalDPS"] * share, rel=0.02) and ours["Speed"] == pytest.approx(plain["Speed"])
    assert notes[0]["label"].startswith("Lightning Warp")
    read(build, [])


def test_with_ball_lightning_it_is_played_in_turn(warp):
    build = warp.build
    plain = read(build, [])
    build.call("setGroup", gems=[{"name": "Ball Lightning", "level": 20}], fullDPS=False, fields=[])
    mods, notes = rule(build)
    ours = read(build, mods)
    skills = build.call("activeSkills")["skills"]
    warps, ball = (near_death.copies(build, skills, name, "Lightning Warp") for name in ("Lightning Warp", "Ball Lightning"))
    share, _ = near_death.threshold(build)
    print("PROBE warp with balls", plain, ours, warps, ball, notes)
    assert ball.pace > 0 and ball.each >= 1 and ball.mana > 0 and warps.mana > 0
    right, turns = near_death.with_balls(share, warps.uses, ball.made, near_death.in_turn(warps, ball))
    assert 0.2 < right < 1 and turns == ("in turn" in notes[0]["basis"])
    assert ours["TotalDPS"] == pytest.approx(plain["TotalDPS"] * right, rel=0.02)
    read(build, [])


def test_the_whole_settling_holds_it(warp):
    """The rule is in the lists that every settling applies, and stays the same when settled again."""
    build = warp.build
    warp.resolve()
    first = build.call("stats", fields=FIELDS)
    warp.resolve()
    again = build.call("stats", fields=FIELDS)
    print("PROBE settled", first, again)
    assert again["TotalDPS"] == pytest.approx(first["TotalDPS"], rel=0.02) and first["TotalDPS"] < first["AverageDamage"] * first["Speed"]


def test_a_trial_that_puts_in_his_vile_intrusion_is_judged_at_once(warp):
    """Without the skill in the build its line stands already, so a what-if doesn't read it at full strength."""
    build = warp.build
    mods, _ = rule(build)
    kept = [m for m in mods if m["skill"] == "His Vile Intrusion"]
    assert len(kept) == 1
    raw = "\n".join(["Rarity: UNIQUE", "Probe Ring", "Sapphire Ring", "Item Level: 80", "Implicits: 0", "Grants Skill: Level 20 His Vile Intrusion"])
    build.call("equip", slot="Ring 1", raw=raw, fields=[])
    group = next((g for g in build.groups() if any(s["name"] == "His Vile Intrusion" for s in g.get("skills") or [])), None)
    print("PROBE groups", [(g["index"], [s["name"] for s in g.get("skills") or []]) for g in build.groups()])
    assert group is not None
    rows = []
    for given in ([], kept):
        read(build, given)
        row = build.call("useRates", indices=[group["index"]])["rates"][0]
        rows.append(row["totalDPS"])
    print("PROBE his vile intrusion", rows)
    share, _ = near_death.threshold(build)
    assert rows[0] > 0 and rows[1] == pytest.approx(rows[0] * share, rel=0.15)  # (13 to 19 damage: rounded)
    build.call("equip", slot="Ring 1", raw=None, fields=[])
    read(build, [])
