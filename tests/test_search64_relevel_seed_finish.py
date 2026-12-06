"""SEARCH64 (GEM69's finding via the manager 5 Dec 18:11; THE USER 4 Dec: "it should use the highest skill level that can
be paid for, whether that cost is in mana, attributes, rage, whatever"): with POE2_SEARCH_RELEVEL_ALL=1, GEM64's relevel
step also runs at the SEED (a seeded task's start) and on the FINISHED build (finalize_task), not only inside the
persistent step. Pure: stand-ins, no PoB."""
import inspect
from types import SimpleNamespace

from builder.search import gems as gems_module
from builder.search import inner
from tests.test_gem64 import Build, make


def test_off_runs_nothing(monkeypatch):
    monkeypatch.setattr(gems_module, "RELEVEL_ALL", False)
    called = []
    search = SimpleNamespace(gems=SimpleNamespace(relevel_added=lambda: called.append(1) or True, relevel_notes=[]))
    assert inner.relevel_all(search, "seed") is False
    assert called == []


def test_on_raises_an_imported_gem_to_its_highest_payable_level_and_says_where(monkeypatch):
    build = Build(level=3, paid_to=13)
    gems = make(build, usable=20, on=True, monkeypatch=monkeypatch)
    search = SimpleNamespace(gems=gems)
    assert inner.relevel_all(search, "seed") is True
    assert build.group["gems"][0]["level"] == 13  # 20 can't pay its Mana cost; 13 is the highest that can
    assert build.group["gems"][1]["level"] == 3  # the support keeps its level
    assert [n["where"] for n in gems.relevel_notes] == ["seed"]
    assert gems.relevel_notes[0]["kept"] == 13


def test_on_a_payable_but_worse_level_is_not_taken_at_the_finish(monkeypatch):
    build = Build(level=3, paid_to=99, worse_from=10)
    gems = make(build, usable=20, on=True, monkeypatch=monkeypatch)
    search = SimpleNamespace(gems=gems)
    assert inner.relevel_all(search, "finish") is False
    assert build.group["gems"][0]["level"] == 3
    assert gems.relevel_notes[0]["where"] == "finish"


def test_notes_from_earlier_passes_keep_their_own_label(monkeypatch):
    build = Build(level=3, paid_to=13)
    gems = make(build, usable=20, on=True, monkeypatch=monkeypatch)
    gems.relevel_notes.append({"group": 1, "gem": "Essence Drain", "from": 1, "usable": 3, "kept": 3, "why": "",
                               "where": "seed"})
    inner.relevel_all(SimpleNamespace(gems=gems), "finish")
    assert [n["where"] for n in gems.relevel_notes] == ["seed", "finish"]


def _order(source: str, *needles: str) -> list[int]:
    return [source.index(n) for n in needles]


def test_the_seed_pass_runs_on_the_settled_seed_before_the_start_snapshot():
    source = inspect.getsource(inner.optimize_task)
    settle, relevel, start = _order(source, "search.settle_still()", 'relevel_all(search, "seed")',
                                    "start = search.build.snapshot()")
    assert settle < relevel < start
    assert source.index("search.setup_seed()") < settle


def test_the_finish_pass_runs_after_the_gear_polish_and_before_the_open_socket_fill_and_the_finish_passes():
    # (SEARCH65 / GEM74: moved before the fill, so the fill's supports are tried on the delivered levels)
    source = inspect.getsource(inner.finalize_task)
    polish, relevel, fill, play, finish = _order(source, "polish_finished(search, seconds, trace)",
                                                 'relevel_all(search, "finish")', '"open sockets"',
                                                 "    search.choose_play()\n", "finish_to_rest(search, finished_pass")
    assert polish < relevel < fill < play < finish


def test_the_finish_pass_is_on_by_default_without_relevel_all(monkeypatch):
    # (SEARCH65; GEM74's POE2T10880: the main skill delivered at level 1, level 19 paid for) RELEVEL_FINISH on: the
    # every-gem payable mode on the finished build even with RELEVEL_ALL off; the seed pass stays off
    import os

    assert inner.RELEVEL_FINISH is True or os.environ.get("POE2_SEARCH_RELEVEL_FINISH") == "0"
    monkeypatch.setattr(inner, "RELEVEL_FINISH", True)
    build = Build(level=1, paid_to=19)
    gems = make(build, usable=20, on=False, monkeypatch=monkeypatch)  # (RELEVEL_ALL off)
    assert inner.relevel_all(SimpleNamespace(gems=gems), "seed") is False and build.group["gems"][0]["level"] == 1
    assert inner.relevel_all(SimpleNamespace(gems=gems), "finish") is True
    assert build.group["gems"][0]["level"] == 19  # (20 can't pay its Mana cost)
    assert build.group["gems"][1]["level"] == 3  # (a support keeps its level)
    assert gems.relevel_notes[-1]["where"] == "finish"


def test_the_finish_pass_never_lowers_a_gem_and_takes_nothing_worse(monkeypatch):
    monkeypatch.setattr(inner, "RELEVEL_FINISH", True)
    build = Build(level=15, paid_to=99)  # (already above its usable level 12: left as it is, never lowered)
    gems = make(build, usable=12, on=False, monkeypatch=monkeypatch)
    inner.relevel_all(SimpleNamespace(gems=gems), "finish")
    assert build.group["gems"][0]["level"] == 15
    build = Build(level=3, paid_to=99, worse_from=10)
    gems = make(build, usable=20, on=False, monkeypatch=monkeypatch)
    assert inner.relevel_all(SimpleNamespace(gems=gems), "finish") is False
    assert build.group["gems"][0]["level"] == 3


def test_both_switches_off_runs_and_weighs_nothing(monkeypatch):
    monkeypatch.setattr(inner, "RELEVEL_FINISH", False)
    monkeypatch.setattr(gems_module, "RELEVEL_ALL", False)
    called = []
    search = SimpleNamespace(gems=SimpleNamespace(relevel_added=lambda **k: called.append(1) or True, relevel_notes=[]))
    assert inner.relevel_all(search, "finish") is False and called == []
    assert "if RELEVEL_FINISH or gems_module.RELEVEL_ALL:" in inspect.getsource(inner.finalize_task)


def test_without_every_the_persistent_step_keeps_its_old_reach(monkeypatch):
    # (relevel_added() with no argument reads RELEVEL_ALL as before: an imported group is not raised with it off)
    build = Build(level=3, paid_to=20)
    gems = make(build, usable=20, on=False, monkeypatch=monkeypatch)
    assert gems.relevel_added() is False and build.group["gems"][0]["level"] == 3


def test_the_relevel_notes_go_on_with_the_lines_state_so_the_delivered_build_keeps_its_rows():
    # (GEM70 via the manager 5 Dec 19:10: finalize's fresh Search on another worker read no notes; level_rows lost them)
    assert '"relevel_notes": [dict(n) for n in getattr(self.gems, "relevel_notes", [])]' in inspect.getsource(
        inner.Search.state)
    assert 'self.gems.relevel_notes = [dict(n) for n in state.get("relevel_notes") or []]' in inspect.getsource(
        inner.Search.load)
    # a carried note still matching the delivered build gives its row; one whose gem moved since gives none
    gems = gems_module.Gems.__new__(gems_module.Gems)
    gems.build = SimpleNamespace(groups=lambda: [{"index": 1, "gems": [{"name": "Despair", "level": 13}]}])
    gems.relevel_notes = [{"group": 1, "gem": "Despair", "kept": 13, "row": "Despair can't curse the boss"},
                          {"group": 1, "gem": "Essence Drain", "kept": 9, "row": "gone"}]
    assert gems.level_rows() == ["Despair can't curse the boss"]
