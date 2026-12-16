"""PBEXPORT8 (PBEXPORT7's routed find; a possible UNDERCOUNT): 1.0's Puppet Master I / II supports give a Surpassing
Chance for a stack whenever one of your minions is Revived (models.PUPPET_REVIVE_STAT 30 / 50, the overlay's
sup_int.lua). Revives a second come from the build's own minion deaths (models.minion_deaths); none: 0. Pure."""
import inspect

import pytest

from builder.search import assumptions, models


def test_revives_alone_feed_stacks():
    mods, notes = models.puppet_master_model([], [], None, 50.0, (0.5, "test deaths"))
    stacks = 0.5 * 0.5 * 8  # 0.25 stacks a second x 8 s = 2 held
    assert mods[0]["line"] == "Minions have 1% increased Skill Speed"
    assert mods[0]["scale"] == pytest.approx(3 * stacks, abs=1e-3)
    assert "Revives/s (test deaths)" in notes[0]["basis"] and "Killed and Revive" in notes[0]["play"]


def test_revives_and_commands_add():
    brutes = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 2, "persistent": True})
    texts = ["40% Surpassing Chance to gain a Puppet Master stack whenever you use a Command Skill"]
    uses, _ = models.command_uses([brutes])
    mods, notes = models.puppet_master_model([brutes], texts, None, 30.0, (1.0, "x"))
    gain = uses * 0.4 + 1.0 * 0.3
    assert mods[0]["scale"] == pytest.approx(3 * min(5, gain * 8), abs=1e-3)
    assert "Command uses/s" in notes[0]["basis"] and "Revives/s" in notes[0]["basis"]


def test_no_deaths_is_zero_with_the_reason_never_a_flat_rate():
    mods, notes = models.puppet_master_model([], [], None, 50.0, (0.0, "nothing in the build kills them"))
    assert mods == [] and notes[0]["value"] == 0
    assert "nothing in the build kills them" in notes[0]["basis"] and "not a flat guess" in notes[0]["basis"]


def test_without_the_support_nothing_changes():
    assert models.puppet_master_model([], []) == ([], [])
    brutes = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 2, "persistent": True})
    texts = ["40% Surpassing Chance to gain a Puppet Master stack whenever you use a Command Skill"]
    _, notes = models.puppet_master_model([brutes], texts)
    assert notes[0]["label"] == "Puppet Master (stacks from your Commands)"


def test_the_caller_reads_the_support_stat_and_the_builds_deaths():
    src = inspect.getsource(assumptions.Assumptions.models)
    assert "supportStats=[models.PUPPET_REVIVE_STAT]" in src and "models.minion_deaths(found, main, stats)" in src
