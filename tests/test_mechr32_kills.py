"""MECHR32: Ripping Blade / Heavy Blade ("... per Enemy killed Recently, up to a maximum of M%", recovery.KILLED_CAPPED)
at the build's own enemy Kills. Pure tests (no PoB)."""
from __future__ import annotations

import math

from builder.search import recovery

RIPPING = "2% increased Attack Speed with Swords per Enemy killed Recently, up to a maximum of 20%"
HEAVY = "Sword Skills have 3% increased Area of Effect per Enemy killed Recently, up to a maximum of 30%"


def test_capped_kill_mean_bounds_and_exact_value():
    assert recovery.capped_kill_mean(2, 20, 0.0) == 0.0
    assert math.isclose(recovery.capped_kill_mean(2, 20, 200.0), 20.0, rel_tol=1e-9)  # (a mapping clear: at the cap)
    lam = 1.0  # E[min(2 n, 20)], n ~ Poisson(1), by brute force
    want = sum(math.exp(-lam) * lam ** n / math.factorial(n) * min(2 * n, 20) for n in range(80))
    assert math.isclose(recovery.capped_kill_mean(2, 20, lam), want, rel_tol=1e-9)
    assert recovery.capped_kill_mean(2, 20, lam) < 2 * lam  # (the cap bites a little even at 1 Kill a window)
    want = sum(math.exp(-6) * 6 ** n / math.factorial(n) * min(3 * n, 30) for n in range(120))  # (30 / 3: an integer)
    assert math.isclose(recovery.capped_kill_mean(3, 30, 6.0), want, rel_tol=1e-9)


def test_capped_lines_are_read_at_the_enemy_kills_only():
    assert recovery.killed_recently_match(RIPPING) and recovery.killed_recently_match(HEAVY)
    mods, rows = recovery.killed_recently_lines([RIPPING, HEAVY], (0.25, 0.75, "adds"))
    lines = {m["line"]: m["scale"] for m in mods if m.get("kind") == "Line"}
    assert math.isclose(lines["1% increased Attack Speed with Swords"], recovery.capped_kill_mean(2, 20, 1.0), rel_tol=1e-5)
    area = [m for m in mods if m.get("kind") != "Line"]  # (PoB parses no "Sword Skills have ..." line: a raw Sword mod)
    assert len(area) == 1 and area[0]["name"] == "AreaOfEffect" and area[0]["modFlags"] == ["Sword"]
    assert math.isclose(area[0]["value"], recovery.capped_kill_mean(3, 30, 1.0), rel_tol=1e-5)
    # (the enemies' 0.25/s, never the 0.75/s with own minions Killed)
    assert all("on average" in r["value"] for r in rows)


def test_capped_lines_on_a_lone_boss_are_zero_and_said():
    mods, rows = recovery.killed_recently_lines([RIPPING], (0.0, 0.0, "no enemy dies before the boss"))
    assert mods == [] and rows and "no enemy Kills" in rows[0]["basis"] and rows[0]["value"].startswith("0.0%")
    mods, _ = recovery.killed_recently_lines([RIPPING], (0.0, 0.5, "own minions"))  # (own minions aren't Enemies)
    assert mods == []


def test_capped_line_doesnt_leak_into_the_other_killed_readers():
    assert not recovery.KILLED_RECENTLY.match(RIPPING) and not recovery.KILLED_EACH.match(RIPPING)
    assert recovery.KILLED_CAPPED.match("2% increased Attack Speed with Swords per Target killed Recently, up to a maximum "
                                        "of 20%")  # (1.0's Enemy -> Target wording)
