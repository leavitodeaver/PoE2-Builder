"""SEARCHD12: the open main-skill screen's relevance profile reads "shield" / "movement" only where the line means the
skill's thing (not Energy Shield, not Movement Speed), and the screen's draw follows the run's draw set (seed_base).
No PoB engine."""
from __future__ import annotations

from builder.search import screen_order
from tests.test_searchd8_screen_order import fake_ctx

SKILLS = {"Shield Wall": ["Attack", "RequiresShield", "Damage"], "Ice Nova": ["Spell", "Cold", "Damage"],
          "Flame Dash": ["Spell", "Movement", "Fire"]}


def test_energy_shield_lines_say_nothing_of_a_shield_skill():
    ctx = fake_ctx(["+50 to maximum Energy Shield", "20% faster start of Energy Shield Recharge"], skills=SKILLS)
    assert screen_order.profile(ctx, "Asc", ["requires shield", "spell"])["requires shield"] == 0
    rel = screen_order.relevance(ctx, list(SKILLS), "Asc")  # (Energy Shield's own definition names damage: both)
    assert rel["Shield Wall"] == rel["Ice Nova"]


def test_a_shield_line_still_counts():
    ctx = fake_ctx(["30% increased Block chance while holding a Shield", "+50 to maximum Energy Shield"], skills=SKILLS)
    assert screen_order.profile(ctx, "Asc", ["requires shield"])["requires shield"] == 1.0
    assert screen_order.relevance(ctx, list(SKILLS), "Asc")["Shield Wall"] == 1.0


def test_movement_speed_says_nothing_of_a_travel_skill():
    ctx = fake_ctx(["10% increased Movement Speed"], skills=SKILLS)
    assert screen_order.profile(ctx, "Asc", ["movement"])["movement"] == 0
    ctx = fake_ctx(["Movement Skills cost no Mana"], skills=SKILLS)
    assert screen_order.profile(ctx, "Asc", ["movement"])["movement"] == 1.0


def _screen(monkeypatch, seed_base: int, on: bool) -> list[str]:
    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    if on:
        monkeypatch.setenv(screen_order.SWITCH, "1")
    else:
        monkeypatch.delenv(screen_order.SWITCH, raising=False)
    request = {"schema_version": 1, "name": "open", "level": 99, "main_skill": None, "class_name": "Sorceress",
               "ascendancies": ["Stormweaver"],
               "floors": {"resists": {}, "max_hit": {}, "movement_speed": None, "survive_boss_hits": False}}
    run = run_module.Run(BuildRequest(**request), seconds=60.0, workers=1, seed_base=seed_base)
    seen: list[str] = []

    class Pool:
        def run_tasks(self, tasks, should_cancel=None, on_progress=None, on_result=None):
            for _, args in tasks:
                seen.extend(f"{s['main_skill']}|{s.get('weapon')}|{s.get('offhand')}" for s in args["skeletons"])
            return [[] for _ in tasks]

    run.skeletons(Pool())
    return seen


def test_the_screen_draw_follows_the_runs_draw_set(monkeypatch):
    """seed_base 0 (every run but a gate's --seed-base) keeps the old seeded order; another draw set draws another order
    of the same setups, with the switch off and on."""
    for on in (False, True):
        zero, two = _screen(monkeypatch, 0, on), _screen(monkeypatch, 2, on)
        assert sorted(zero) == sorted(two) and zero != two
    off = _screen(monkeypatch, 0, False)
    assert len(off) > 10 and off == _screen(monkeypatch, 0, False)  # (the same draw set: the same order)
