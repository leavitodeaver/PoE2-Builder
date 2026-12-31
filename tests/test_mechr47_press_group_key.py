"""MECHR47 (the manager 19 Dec 18:30 row 1, MECHR46's round-3 design; an UNDERCOUNT): press choices were keyed by skill
NAME, so a side group holding the MAIN skill's name (a Fireball group with Flame Pillar beside the Fireball main) could
never be pressed (Search.press_candidates dropped it) and its consumers read 0 uses. Such a copy is now keyed
"<name>@<group index>" (models.press_group_key); press_choice / press_fit_of read it for that group's row only, the
ledger keys its fit / uses by it, and conditions.side_consumes / arcane_surge_sides skip the main GROUP, not the name."""
from types import SimpleNamespace

import pytest

from builder.search import conditions, models


MAIN = {"index": 5, "name": "Fireball", "speed": 2.0, "totalDPS": 100.0, "combinedDPS": 100.0}
SIDE = {"index": 4, "name": "Fireball", "speed": 2.0, "totalDPS": 100.0, "combinedDPS": 100.0}


def test_the_group_key_reaches_its_own_groups_row_only():
    key = models.press_group_key("Fireball", 4)
    assert key == "Fireball@4"
    assert models.press_group_split(key) == ("Fireball", 4)
    assert models.press_group_split("Fireball") is None
    assert models.press_group_split("_bypass_cut") is None
    choices = {key: 0.5}
    assert models.press_choice(SIDE, choices) == 0.5
    assert models.press_choice(MAIN, choices) is None  # (the main's own row: never pressed by the copy's key)
    assert models.press_choice({**SIDE, "name": "Fireball: Pillar"}, choices) == 0.5  # (a stat set's label)
    assert models.press_choice({**SIDE, "index": 3}, choices) is None  # (another copy)


def test_plain_name_keys_are_unchanged_and_the_group_key_wins_in_its_group():
    assert models.press_choice({"index": 2, "name": "Spark"}, {"Spark": 1.5}) == 1.5
    assert models.press_choice({"index": 2, "name": "Spark: Ball"}, {"Spark": 1.5}) == 1.5
    assert models.press_choice({"index": 2, "name": "Sparkle"}, {"Spark": 1.5}) is None
    both = {"Fireball": 0.25, "Fireball@4": 0.5}
    assert models.press_choice(SIDE, both) == 0.5
    assert models.press_choice(MAIN, both) == 0.25
    assert models.press_choice({**SIDE, "nameCopy": True}, both) is None  # (MECHR26's marks still win)


def test_the_fit_follows_the_group_key():
    choices = models.PressChoices({"Fireball@4": 0.5}, fits={"Fireball@4": 0.4})
    assert models.press_fit_of(SIDE, choices) == pytest.approx(0.4)
    assert models.press_fit_of(MAIN, choices) == 1.0


def test_press_model_presses_the_copy_at_its_group_keyed_rate():
    """The copy pressed 0.5/s against its Speed 2/s: ratio 0.25 (was 0: no key could reach it)."""
    _, notes = models.press_model([MAIN, SIDE], 5, {4}, choices={"Fireball@4": 0.5})
    side_note = next(n for n in notes if n["label"].startswith("Fireball: pressed"))
    assert side_note["value"] == "x0.250"
    _, notes = models.press_model([MAIN, SIDE], 5, {4}, choices={})
    assert next(n for n in notes if n["label"].startswith("Fireball: pressed"))["value"] == "x0.000"


def test_the_ledger_keys_the_copys_fit_and_uses_by_its_group():
    spent = [{"rate": SIDE, "ratio": 0.25, "time": 0.25, "weight": 100.0, "full": 100.0, "uses": 0.5}]
    asks = models.TimeAsks(cuts=[], objective=0.0, free="")
    scales, _ = models.player_time_ledger([MAIN, SIDE], MAIN, spent, {}, [], asks)
    assert models.PRESS_FIT + "Fireball@4" in scales
    assert models.PRESS_FIT + "Fireball" not in scales  # (the main's row no longer reads the copy's fit)
    assert scales.get(models.TIME_USES + "Fireball@4") == pytest.approx(0.5)
    assert "Fireball@4" not in scales  # (no SkillDPS entry carries a group: the share is merged under the name)
    main_share = scales[models.MAIN_SHARE]
    assert scales["Fireball"] == pytest.approx((main_share + 0.25) / 2, rel=0.05)


class _Build:
    """A stand-in: the Fireball main in group 5 (no consumer), a Fireball + Flame Pillar group 4 beside it."""

    def __init__(self, choices):
        self.objective = SimpleNamespace(press_choices=choices)
        self.ctx = SimpleNamespace(all_gems={"Flame Pillar": {"description": "Consumes Ignite on the enemy"},
                                             "Fireball": {"description": "Fires a ball"}})

    def main_group(self):
        return {"index": 5}

    def call(self, what, **kw):
        if what == "groups":
            return {"mainSocketGroup": 5, "groups": [
                {"index": 5, "gems": [{"name": "Fireball"}]},
                {"index": 4, "gems": [{"name": "Fireball"}, {"name": "Flame Pillar", "support": True}]}]}
        if what == "activeSkills":
            return {"skills": [{"name": "Fireball", "group": 5},
                               {"name": "Fireball", "group": 4, "consumes": {"Ignite": True}}]}
        if what == "useRates":
            return {"rates": [r for r in (MAIN, SIDE) if r["index"] in kw.get("indices", ())]}
        raise KeyError(what)


def test_a_side_copy_of_the_main_consumes_at_its_group_keyed_rate():
    got = conditions.side_consumes(_Build({"Fireball@4": 0.5}), "Fireball", caps={})
    assert got["Ignite"][0] == pytest.approx(0.5)
    assert "Fireball" in got["Ignite"][1]


def test_without_a_press_the_copy_consumes_nothing_and_the_main_group_never_counts():
    assert conditions.side_consumes(_Build({}), "Fireball", caps={}) == {}
    # (a plain "Fireball" rate would be the main's: the main group is not a side consumer)
    got = conditions.side_consumes(_Build({"Fireball": 0.5}), "Fireball", caps={})
    assert got["Ignite"][0] == pytest.approx(0.5)  # (the side group's row, by name, as before for a plain key)
    assert "(0.50 uses/s" in got["Ignite"][1] and got["Ignite"][1].count("Fireball (") == 1


def test_the_mana_rows_name_a_chosen_copy_by_its_group_key():
    """Assumptions.press_fit matches its spend rows to the chosen rates by name: a chosen copy's row carries its group
    key (models.press_group_key_of), so the Mana fit lands on the copy's rate, never on the main's name."""
    assert models.press_group_key_of(SIDE, {"Fireball@4": 0.5}) == "Fireball@4"
    assert models.press_group_key_of({**SIDE, "name": "Fireball: Pillar"}, {"Fireball@4": 0.5}) == "Fireball@4"
    assert models.press_group_key_of(MAIN, {"Fireball@4": 0.5}) is None
    assert models.press_group_key_of(SIDE, {"Fireball": 0.5}) is None


# (2) the manager 19 Dec 17:57: a cooldown-rated side copy of the main whose Mana the build can't pay was held under
# the skill's NAME (models.PRESS_MANA_COPIES' note): the cut reached the main's row and every Full DPS entry of the name.

class _ManaBuild:
    """The Comet main in group 1, a cooldown-rated copy of it in group 4 (no chosen rate)."""

    objective = SimpleNamespace(press_choices={}, press_scales={})

    def main_group(self):
        return {"index": 1, "gems": [{"name": "Comet"}]}

    def groups(self):
        return [{"index": 1, "gems": [{"name": "Comet"}]}, {"index": 4, "gems": [{"name": "Comet"}]}]

    def call(self, what, **kw):
        assert what == "useRates"
        return {"rates": [{"index": 4, "name": "Comet", "speed": 1.0, "cooldown": 4.0, "manaCost": 100.0}]}


def test_an_unchosen_copy_of_the_main_spends_under_its_group_key():
    from builder.search import assumptions

    rows: list = []
    total, _ = assumptions.side_mana_spend(_ManaBuild(), {}, owned={}, rows=rows)
    assert total > 0
    assert [r[0] for r in rows] == ["Comet@4"]


def test_the_copys_pool_hold_cuts_its_own_share_not_the_mains():
    """Equal damage, the copy asked 0.25 of its Speed: unheld, the name's scale is (1 + 0.25) / 2; held at 0.4 on the
    copy, (1 + 0.1) / 2. Before, the hold went on the whole "Comet" entry: (1 + 0.25) / 2 x 0.4."""
    main = {"index": 1, "name": "Comet", "speed": 1.0, "totalDPS": 100.0, "combinedDPS": 100.0}
    side = {"index": 4, "name": "Comet", "speed": 1.0, "cooldown": 4.0, "totalDPS": 100.0, "combinedDPS": 100.0}
    spent = [{"rate": side, "ratio": 0.25, "time": 0.0, "weight": 100.0, "full": 100.0}]
    asks = models.TimeAsks(cuts=[], objective=0.0, free="")
    free, _ = models.player_time_ledger([main, side], main, list(spent), {}, [], asks)
    held, _ = models.player_time_ledger([main, side], main, list(spent), {}, [], asks, {"Comet@4": 0.4})
    main_share = free[models.MAIN_SHARE]
    assert free["Comet"] == pytest.approx((main_share + 0.25) / 2)
    assert held["Comet"] == pytest.approx((main_share + 0.1) / 2)
    assert models.copy_hold({"Comet@4": 0.4}, main) == 1.0  # (the main's own row is never held by the copy's fit)
    assert models.copy_hold({"Comet": 0.4}, side) == 1.0  # (only a group key holds a copy)


# (3) the manager 19 Dec 17:57: assumptions.grisly_pyre read a side copy of the main (Fireball + Flame Pillar beside a
# plain Fireball main) AS the main: the main's Speed for its uses and the main's own Ignite skipped: 0 pillars.

def _pillar_build(choices):
    class Build:
        ailment_uptimes = {"Ignited": 0.5}
        ctx = SimpleNamespace(gems={})
        objective = SimpleNamespace(press_choices=choices)

        def groups(self):
            return [{"index": 1, "enabled": True, "skills": [{"name": "Fireball"}]},
                    {"index": 4, "enabled": True, "skills": [{"name": "Fireball"}]}]

        def call(self, what, **kw):
            if what == "useRates":
                return {"rates": [{"index": i, "name": "Fireball", "speed": 0.5} for i in kw.get("indices") or []]}
            if what == "stats":
                return {"Speed": 0.5, "HitChance": 100.0, "CritChance": 0.0, "IgniteDPS": 1000.0,
                        "IgniteDuration": 4.0, "IgniteChancePerHit": 50.0}
            if what == "getConfig":
                return {"input": {}}
            return {}
    return Build()


def test_a_side_copys_pillars_read_its_own_press_and_the_mains_ignite():
    from builder.search import assumptions

    main = models.Skill.of({"name": "Fireball", "group": 1})
    dps, notes = assumptions.grisly_pyre(_pillar_build({"Fireball@4": 0.2}), main, "Fireball",
                                         models.FLAME_PILLAR_SHARE, models.FLAME_PILLAR, group=4)
    applications = models.hits_per_second({"Speed": 0.5, "HitChance": 100.0, "CritChance": 0.0}) * 0.5
    remaining = 4.0 - min(1 / applications, 4.0) / 2
    late = models.bosses.still_there({}, *models.PILLAR_LANDING["Flame Pillar"])[0]  # (U405: it explodes 1.5 s later)
    assert dps == pytest.approx(0.2 * 0.5 * 0.25 * 1000.0 * remaining * late)  # (its 0.2 presses, not the main's 0.5 Speed)
    assert notes[0]["label"] == "Flame Pillar (Fireball (skill group 4))*"
    unpressed, _ = assumptions.grisly_pyre(_pillar_build({}), main, "Fireball", models.FLAME_PILLAR_SHARE,
                                           models.FLAME_PILLAR, group=4)
    assert unpressed == 0.0  # (no press, no source: 0)
    # the main's own Flame Pillar (group None or its own group): the main's Speed, as before
    own, own_notes = assumptions.grisly_pyre(_pillar_build({}), main, "Fireball", models.FLAME_PILLAR_SHARE,
                                             models.FLAME_PILLAR)
    assert own_notes[0]["label"] == "Flame Pillar (Fireball)*"


def test_the_play_guide_names_a_chosen_copy_by_its_group():
    """Search.press_guide_rows: a chosen side copy of the main reads "Fireball (skill group 4)", its var keeps the key."""
    from builder.search.inner import Search

    search = Search.__new__(Search)
    search.build = SimpleNamespace(objective=SimpleNamespace(press_choices={"Fireball@4": 0.5}, press_scales={}))
    search.press_rows = {"Fireball@4": {"row": {"index": 4, "name": "Fireball", "speed": 0.54},
                                         "without": 400.0, "with": 450.0}}
    rows = search.press_guide_rows()
    assert len(rows) == 1
    assert rows[0]["var"] == "press:Fireball@4"
    assert rows[0]["label"] == "Fireball (skill group 4): pressed 0.5 times a second*"
    assert "press Fireball (skill group 4) about 0.5 times a second" in rows[0]["play"]
    assert rows[0]["dps_with"] == 450.0 and rows[0]["dps_without"] == 400.0
