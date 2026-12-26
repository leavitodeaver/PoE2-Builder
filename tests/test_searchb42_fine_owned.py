"""SEARCHB42 rows 1 and 2 (SEARCHB41's POE2T35576, run1fixed seed 3: quick coarse ON a fifth of OFF's DPS): the quick
fill leaves the fine pass's sockets open: the main's once its re-choice by real trials has started, and a damage group's
whose damage the score can't read yet. Pure: SEARCHB39's stand-ins, no PoB."""
from __future__ import annotations

import pytest

from builder.search import coarse_fill
from tests import test_searchb39_quick_coarse as b39
from tests.test_searchb39_quick_coarse import search  # noqa: F401 (the fixture)

DAMAGE_SIDE = {"skillTypes": ["Spell", "Damage", "Triggers"], "description": "Triggers socketed spells."}


@pytest.fixture(autouse=True)
def _data(monkeypatch):
    monkeypatch.setitem(b39.DATA, "Side", DAMAGE_SIDE)


def _reopened_main(search, reopen="re-chosen: Big"):
    search.coarse_parts = [{"kind": "supports", "part": "Main's group", "index": 1, "key": ["Main", "Big"],
                            "pick": ["Big", "Crit"], "passes": 0, "reopen": reopen}]
    search.build.gems[1] = ["Main", "Big"]


def test_a_main_whose_re_choice_started_keeps_its_open_sockets_for_real_trials(search, monkeypatch):
    monkeypatch.setitem(b39.DATA, "Side", {"skillTypes": ["Spell"], "description": "A curse spell."})
    _reopened_main(search)
    coarse_fill.quick_supports(search, coarse_fill.clock.now() + 60)
    assert search.build.gems[1] == ["Main", "Big"]  # (2 sockets still open: the fine pass's)
    assert 1 in search.quick_fine_owned and "re-choice" in search.quick_fine_owned[1]
    assert len(search.build.gems[2]) == 4  # (the buff side group: filled as before)


def test_a_cut_re_choice_counts_too(search):
    _reopened_main(search, "cut by the stop")
    coarse_fill.quick_supports(search, coarse_fill.clock.now() + 60)
    assert search.build.gems[1] == ["Main", "Big"]


def test_a_main_with_no_re_choice_yet_is_quick_filled(search):
    coarse_fill.quick_supports(search, coarse_fill.clock.now() + 60)
    assert len(search.build.gems[1]) > 1 and 1 not in search.quick_fine_owned


def test_a_damage_side_group_the_score_cannot_read_is_left_open(search):
    coarse_fill.quick_supports(search, coarse_fill.clock.now() + 60)
    assert search.build.gems[2] == ["Side"]
    assert "damage" in search.quick_fine_owned[2]


def test_a_damage_side_group_the_score_reads_is_quick_filled(search, monkeypatch):
    monkeypatch.setattr(search.gems, "light_role", lambda group: "damage", raising=False)
    coarse_fill.quick_supports(search, coarse_fill.clock.now() + 60)
    assert len(search.build.gems[2]) == 4 and 2 not in search.quick_fine_owned


def test_a_meta_group_whose_batch_reads_every_candidate_the_same_is_left_open(search, monkeypatch):
    monkeypatch.setattr(search.gems, "fill_targets", lambda side=None: [(False, None, "main"), (True, 2, "meta")])
    search.build.values = {}  # (every what-if reads the group as it stands)
    coarse_fill.quick_supports(search, coarse_fill.clock.now() + 60)
    assert search.build.gems[2] == ["Side"] and "what-if" in search.quick_fine_owned[2]
    # (the main, a melee attack the stand-in data reads no damage role for, is filled whatever its batch read)
    assert len(search.build.gems[1]) > 1


def test_the_switch_puts_every_socket_back_in_the_quick_fill(search, monkeypatch):
    monkeypatch.setenv("POE2_COARSE_FINE_OWNED", "0")
    _reopened_main(search)
    coarse_fill.quick_supports(search, coarse_fill.clock.now() + 60)
    assert len(search.build.gems[1]) > 2 and len(search.build.gems[2]) == 4 and not search.quick_fine_owned
