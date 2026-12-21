"""MECHB73: the Runic Ward share of a triggered main skill, worked out again in every what-if (SEARCH44's option (ii))."""
import pytest

from builder.search import models


def test_the_ward_share_input_carries_what_the_bridge_needs_to_work_it_out_again():
    """The build's share (x UNIT), the skill, its planned rate, the other users' spend, the income, and the rate the
    committed SkillData holds (planned x share when held, else planned: the bridge finds the skill's copies by it)."""
    use = models.WardUse("Transmutation Explosion", "triggered", 0.30, 20.0, 3)
    held = models.ward_share_input(use, 1.5, 5.0, 0.6667)
    assert held["kind"] == "Derived" and held["name"] == models.WARD_SHARE_INPUT + "TransmutationExplosion" and held["fn"] == "wardShare"
    assert held["value"] == round(0.6667 * models.UNIT)
    args = held["args"]
    assert args["skill"] == "Transmutation Explosion" and args["planned"] == 0.30 and args["cost"] == 20.0 and args["others"] == 1.5
    assert args["income"] == 5.0 and args["committed"] == pytest.approx(0.30 * 0.6667, abs=1e-4)
    free = models.ward_share_input(use, 0.0, 50.0, 1.0)
    assert free["args"]["committed"] == 0.30 and free["value"] == models.UNIT


def ward_share(factor: float, base: float, args: dict) -> float:
    """engine/bridge.lua setDerived's "wardShare", as a fraction (the Lua's, mirrored for this test): the cost a use is
    the committed cost x this calculation's cost factor / the committed build's."""
    need = args["others"] + args["planned"] * args["cost"] * factor / base
    return 1.0 if need <= 0 else min(1.0, max(args["income"], 0.0) / need)


def test_a_cheaper_ward_cost_in_a_what_if_raises_the_share_and_a_dearer_one_lowers_it():
    """SEARCH44's 2b75b: a support's cost multiplier out, the Ward cost a use falls, so more explosions are paid for."""
    use = models.WardUse("Transmutation Explosion", "triggered", 0.30, 20.0, 3)
    share = min(1.0, 5.0 / (1.5 + 0.30 * 20.0))
    args = models.ward_share_input(use, 1.5, 5.0, share)["args"]
    assert ward_share(1.3, 1.3, args) == pytest.approx(share)  # (the committed build: its own share)
    assert ward_share(1.0, 1.3, args) > share and ward_share(1.6, 1.3, args) < share  # (a cost multiplier out / in)


@pytest.fixture(scope="module")
def engine():
    import faulthandler

    from builder.data import GameData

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


def test_the_support_screen_s_what_if_sees_a_support_move_the_ward_held_trigger_rate(engine):
    """SEARCH44's 2b75b (gate4-7890, Explosive Transmutation): Transmutation Explosion is triggered and costs Runic Ward,
    held to the share the build's Ward recovery pays for. A support with a cost multiplier out (Ignite III) makes each
    explosion cheaper: the screen's REMOVE what-if now reads the higher rate (planned x the new share) where it read the
    committed one, and the build reads its own committed rate again afterwards (no drift)."""
    import base64
    import json
    import zlib
    from pathlib import Path

    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search, boss_config, boss_stats
    from builder.search.skeletons import enumerate_skeletons

    row = json.loads((Path(__file__).parent / "fixtures" / "mechb73_2b75b_gate4_7890.json").read_text(encoding="utf-8"))
    request = BuildRequest.model_validate(row["request"])
    payload = make_payload(request)
    skeleton = enumerate_skeletons(Context(payload), request.require.skills[:1])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0, full=True)
    build = search.build
    build.objective.groups_enforced = False
    build.call("loadXml", xml=zlib.decompress(base64.urlsafe_b64decode(row["code"] + "==")).decode("utf-8"))
    build.call("resetConfig", **boss_config(request))
    build.boss_stats = boss_stats(request)
    build.refresh()
    search.settle()
    held = next(m for m in search.assumptions.mods if m.get("kind") == "Derived" and m.get("fn") == "wardShare")
    args = held["args"]
    assert args["skill"] == "Transmutation Explosion" and 0 < held["value"] < models.UNIT
    committed = build.call("stats", fields=["Speed"])["Speed"]
    assert committed == pytest.approx(args["committed"], rel=1e-6)
    group = build.main_group()
    slot = next(i + 1 for i, g in enumerate(group["gems"]) if g["name"] == "Ignite III")
    _, stats = build.gem_deltas([{"group": group["index"], "slot": slot, "remove": True}])[0]
    assert stats["Speed"] > committed * 1.1  # (SEARCH44's settle: 0.202 -> 0.244 a second)
    assert stats["Speed"] <= args["planned"] + 1e-9
    assert build.call("recalc", fields=["Speed"])["stats"]["Speed"] == pytest.approx(committed, rel=1e-9)  # (recalculated)


def test_the_aftershocks_notable_widens_a_delayed_aftershock_so_the_boss_is_more_often_still_inside():
    """NINJA1's line (the Aftershocks notable, PoB leaves it unparsed): Rampage's 0.3 s late Aftershocks on a radius
    x sqrt(1.3), so more of them find the boss; a triggered slam isn't one you use yourself."""
    from builder.search import bosses

    slam_types = {"Attack", "Melee", "Slam", "Area"}
    hymn = ["Slam Skills you use yourself cause an additional Aftershock",
            "Slam Skills you use yourself have 30% increased Aftershock Area of Effect"]
    stats = {"Speed": 1.0, "AreaOfEffectRadius": 15}
    wide = bosses.still_there(stats, 1.5 * 1.3 ** 0.5, models.AFTERSHOCK_DELAY["Rampage"])[0]
    narrow = bosses.still_there(stats, 1.5, models.AFTERSHOCK_DELAY["Rampage"])[0]
    assert narrow < wide < 1
    rampage = models.Skill("Rampage", 1, attack=True, melee=True)
    mods, notes = models.aftershock_model(hymn, stats, rampage, slam_types, [], {"Two Hand Mace"},
                                          translate=lambda t: None)
    assert next(m for m in mods if m["name"] == "DPS")["value"] == pytest.approx(100 * wide, abs=1e-3)
    assert "30% increased Aftershock Area of Effect" in notes[0]["basis"]
    assert models.aftershock_area_increase(hymn, False) == (0.0, [])  # (triggered / a totem: not "you use yourself")
    assert models.aftershock_area_increase(["40% increased Aftershock Area of Effect"], False)[0] == 40.0
