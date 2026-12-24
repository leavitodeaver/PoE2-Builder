"""(ROLES18 for TRAIN191, GEMR44's find, an OVERCOUNT) A Combo-capped main skill's builder pays for its Strikes: one rotation, so
its cost slows the main and itself together (assumptions.COMBO_BUILDER_COST's note). No PoB; the figures are POE2T36344's."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models, press_charge
from builder.search.assumptions import COMBO_WHOLE, Assumptions
from tests.test_gemr44_combo_feed_cut import BELL, FLURRY, _build, _hook

ROW = {"index": 3, "name": FLURRY, "speed": 1.3427, "manaPerSecond": 37 * 1.3427, "manaCost": 37.0}
STRIKES = 1.3427 * (1 - 0.3175)


def test_main_cap_publishes_the_builders_uncut_strikes():
    cap = models.PressCap(0.3175 * 1.3427, f"Combo: 4 {FLURRY} Strikes a use", 0.0, "MEDIUM")
    build = _build(press=0.8, cost=0.3)
    _hook(build, cap).main_cap({"index": 1, "gems": []}, BELL)
    group, builder, row, strikes = getattr(build, COMBO_WHOLE)
    assert (group, builder, row["index"]) == (1, FLURRY, 3) and strikes == pytest.approx(STRIKES)
    # a main with no Combo cap clears it
    _hook(build, models.PressCap(9.0, "nothing", 0.0, "MEDIUM")).main_cap({"index": 1, "gems": []}, BELL)
    assert getattr(build, COMBO_WHOLE) is None


def cap(monkeypatch, on=True, group=1, main_group=1, pressed=0.0, tshare=1.0):
    """mana_cap for a Tempest Bell costing 22.4 Mana a second at its Combo's rate, on 19.4: (its cut, the groups press_mana skips)."""
    monkeypatch.setattr(assumptions, "COMBO_BUILDER_COST", on)
    monkeypatch.setattr(press_charge, "PAY_ORDER", True)
    monkeypatch.setattr(assumptions, "named_mains", lambda request: [])
    monkeypatch.setattr(assumptions, "main_time_share", lambda *a, **k: tshare)
    skipped = []

    def press_mana(self, main, found=None, skip=None):
        skipped.append(set(skip or ()))
        return pressed, "p"

    monkeypatch.setattr(Assumptions, "press_mana", press_mana)
    build = SimpleNamespace(stats={"ManaPerSecondCost": 22.4, "ManaRegenRecovery": 19.4, "CombinedDPS": 100.0},
                            call=lambda m, **kw: {"lines": []}, player_time_shares={}, ctx=SimpleNamespace(gems={}, request=None),
                            objective=SimpleNamespace(press_scales={}, busy=lambda: 0.0))
    setattr(build, COMBO_WHOLE, (group, FLURRY, ROW, STRIKES))
    mods, notes = Assumptions.mana_cap(SimpleNamespace(build=build, mods=[]), models.Skill(BELL, group=main_group, attack=True), {})
    return 1 + (mods[0]["value"] / 100 if mods else 0.0), notes, skipped[-1]


def test_the_builders_mana_slows_the_rotation(monkeypatch):
    # 22.4 for the Bells and 37 x 0.916 Strikes = 33.9 for the Flurry on 19.4 (before: 19.4 / 22.4)
    assert cap(monkeypatch, on=False)[0] == pytest.approx(19.4 / 22.4, rel=1e-3)
    cut, notes, skipped = cap(monkeypatch)
    assert cut == pytest.approx(19.4 / (22.4 + 37 * STRIKES), rel=1e-3)
    assert "its Combo builder" in notes[0]["basis"]
    # the presses the search chose for the builder on top are still press_mana's
    assert skipped == set()


def test_it_costs_only_the_time_the_main_has(monkeypatch):
    assert cap(monkeypatch, tshare=0.5)[0] == pytest.approx(19.4 / (0.5 * (22.4 + 37 * STRIKES)), rel=1e-3)


def test_another_mains_feed_costs_nothing(monkeypatch):
    assert cap(monkeypatch, group=7)[0] == pytest.approx(19.4 / 22.4, rel=1e-3)


# --- (A67-566, AUDIT110's finds on MECHR66) a builder that needs Glory: Sandblast ---------------------------------------
SAND = {"index": 5, "name": "Sandblast", "speed": 1.26, "manaCost": 30.0, "duration": 10.0}


def sand_build(monkeypatch, master=False, uses=None, **more):
    """A Tempest Bell main fed by a Sandblast whose Glory pays one use each 24 s, its disk lasting 20 s."""
    from builder.search import usage

    monkeypatch.setattr(usage.Usage, "has_passive", lambda self, name: master and name == usage.MARTIAL_MASTER)
    groups = [{"index": 5, "enabled": True, "gems": [{"name": "Sandblast"}]}]
    return SimpleNamespace(groups=lambda: groups, call=lambda what, **_: {"rates": [dict(SAND)]}, glory_pays={"Sandblast": 1 / 24},
                           sandblast_life=(20.0, "stub"), player_time_shares={"uses": uses} if uses is not None else {},
                           objective=SimpleNamespace(press_scales={}, busy=lambda: 0.0), **more)


def test_a_glory_builder_feeds_and_costs_what_its_glory_pays(monkeypatch):
    """An UNDERCOUNT: 1.26 x 0.6825 = 0.86 uses a second were charged to the main skill where the Glory pays 0.042."""
    build = sand_build(monkeypatch)
    name, strikes, how = _hook(build).combo_feed("Sandblast", 0.3175, 0.5)
    assert name == "Sandblast" and strikes == pytest.approx(0.5 / 24) and "what its Glory pays" in how
    assert getattr(build, COMBO_WHOLE)[2] == pytest.approx(1 / 24)
    # Martial Master: every Attack Hit builds Combo, the disk's one each 0.15 s; it stays on you while you use the main skill
    build = sand_build(monkeypatch, master=True)
    _, hits, how = _hook(build).combo_feed("Sandblast", 0.3175)
    assert hits == pytest.approx(20 / 24 / 0.15) and "Sand Disk" in how
    assert getattr(build, COMBO_WHOLE)[2] == pytest.approx(1 / 24)  # (its cost: the uses, not the hits)
    build.glory_pays = {"Sandblast": 0.0}
    assert _hook(build).combo_feed("Sandblast", 0.3175) is None


def test_a_builders_own_charged_presses_are_not_charged_again(monkeypatch):
    """An UNDERCOUNT: press_mana charges a Sandblast's presses already (once a Glory refill), and COMBO_WHOLE added them again."""
    whole = (1, "Sandblast", SAND, 1 / 24)
    owed = lambda uses, w=whole, pace=1.0: assumptions.combo_builder_owed(sand_build(monkeypatch, uses=uses), w, pace)  # noqa: E731
    assert owed({"5|Sandblast": 1 / 24}) == 0.0
    assert owed({"5|Sandblast": 1 / 48}) == pytest.approx(1 / 48)  # (half of them granted: the rest is owed)
    assert owed({"5|Sandblast": 0.0}, pace=0.5) == pytest.approx(0.5 / 24)
    slam = {"index": 5, "name": "Boneshatter", "speed": 0.25, "manaCost": 30.0, "cooldown": 4.0, "repeats": 1.0}
    assert owed({}, (1, "Boneshatter", slam, 0.17)) == 0.0  # (its cooldown's presses are all it can make)
    assert owed({}, (1, FLURRY, ROW, STRIKES)) == pytest.approx(STRIKES)  # (no presses of its own: all of them, as before)
    assert owed({"3|" + FLURRY: 0.3}, (1, FLURRY, ROW, STRIKES)) == pytest.approx(STRIKES)  # (on top: room for both)
    assert owed({"3|" + FLURRY: 1.0}, (1, FLURRY, ROW, STRIKES)) == pytest.approx(0.3427)


def test_the_disks_own_glory_row_stays(monkeypatch):
    """An UNDERCOUNT: the feed's Strikes replaced the row of the Sand Disk's hits that feed the other skills' Glory."""
    from builder.search import conditions

    disk = {"name": "Sandblast", "hits": 5.2, "how": "the disk"}
    monkeypatch.setattr(conditions, "_glory_lingering", lambda build, found, rows: rows)
    skills = [{"name": n, "disabled": False, "group": i, "attack": True, "types": ["Attack"]} for i, n in ((1, BELL), (5, "Sandblast"))]
    build = SimpleNamespace(side_rows=[disk], combo_feed=("Sandblast", 0.04, "fed"), glory_pays={"Sandblast": 0.04},
                            call=lambda what, **_: {"skills": skills})
    main = SimpleNamespace(name=BELL)
    assert [r["hits"] for r in conditions.glory_rows(build, main)] == [5.2]
    build.combo_feed = ("Sandblast", 6.0, "fed")
    assert [r["hits"] for r in conditions.glory_rows(build, main)] == [6.0]
    build.combo_feed, build.glory_pays = ("Sandblast", 0.04, "fed"), {}  # (another builder's feed: as before)
    assert [r["hits"] for r in conditions.glory_rows(build, main)] == [0.04]
