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


def test_the_finish_pass_runs_after_the_open_socket_fill_and_before_the_play_choices_and_finish_passes():
    source = inspect.getsource(inner.finalize_task)
    fill, relevel, play, finish = _order(source, '"open sockets"', 'relevel_all(search, "finish")',
                                         "    search.choose_play()\n", "finish_to_rest(search, finished_pass")
    assert fill < relevel < play < finish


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
