"""MECHB92: a Ball Lightning a meta gem triggers is scaled to its balls on the boss (pure tests)."""
import pytest

from builder.search import models


def test_a_triggered_ball_counts_its_balls_on_the_boss_not_one_always_there():
    mods, notes = models.side_ball_lightning_model({6: 0.274}, {6: 18.0}, 1.0, "the boss's 1 m", 5.0)
    reach = models.ball_reach_seconds(1.8 + 1.0, models.BALL_LIGHTNING_SPEED, 5.0, models.BALL_LIGHTNING_LIFE)
    assert len(mods) == 1 and mods[0]["group"] == 6 and mods[0]["skill"] == models.BALL_LIGHTNING
    assert mods[0]["name"] == "DPS" and mods[0]["type"] == "MORE"
    assert mods[0]["value"] == pytest.approx(100 * (0.274 * reach - 1), abs=1e-3)
    assert 0.274 * reach < 1 and "OVERCOUNT" in notes[0]["basis"]
    # (no radius read: the base 1.8 m; no rate: nothing)
    assert models.side_ball_lightning_model({3: 0.5}, {}, 1.0, "", 5.0)[0][0]["value"] == pytest.approx(
        100 * (0.5 * reach - 1), abs=1e-3)
    assert models.side_ball_lightning_model({3: 0.0}, {}, 1.0, "", 5.0) == ([], [])


def test_the_main_group_name_is_bound_once_in_the_models_pass():
    """(MECHB93) Assumptions.models reads `group` as the MAIN skill's group all the way down (the set models' setRates);
    the side Ball Lightning's first build looped `for group in build.groups()` and left it at the last group, which cut
    871b4b3d86's Stampede x0.811 (probes POE2T10040-10047). Guard: `group` is bound once, at the top."""
    import ast
    import inspect
    import textwrap
    from builder.search import assumptions
    tree = ast.parse(textwrap.dedent(inspect.getsource(assumptions.Assumptions.models)))
    binds = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "group" and isinstance(n.ctx, ast.Store)]
    assert len(binds) == 1


def test_a_side_copy_beside_a_main_ball_lightning_is_scaled_from_the_mains_balls():
    """(MECHB93, GEM60's ae51f722eb) the main's hitTimeOverride is tagged by name, so the side copy already scores the
    main's balls in PoB: its line is its own balls over those."""
    reach = models.ball_reach_seconds(1.8 + 1.0, models.BALL_LIGHTNING_SPEED, 5.0, models.BALL_LIGHTNING_LIFE)
    mods, notes = models.side_ball_lightning_model({2: 0.844}, {2: 18.0}, 1.0, "r", 5.0, 2.323)
    assert mods[0]["value"] == pytest.approx(100 * (0.844 * reach / 2.323 - 1), abs=1e-3)
    assert "2.323 balls" in notes[0]["basis"]
    assert models.side_ball_lightning_model({2: 0.844}, {2: 18.0}, 1.0, "r", 5.0)[0][0]["value"] == pytest.approx(
        100 * (0.844 * reach - 1), abs=1e-3)
