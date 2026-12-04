"""SEARCH58 (TIME5's finding via the manager 3 Dec ~03:30, an UNDERCOUNT of the gate's targets): a reference's main group
counts in Full DPS as the search's own builds' do, whatever its author ticked (gate4.tick_reference_main). Pure: a stand-in
build."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
import gate4  # noqa: E402


class Stand:
    def __init__(self, main):
        self.main, self.calls = main, []

    def main_group(self):
        return self.main

    def call(self, name, **kw):
        self.calls.append((name, kw))
        return {}


def test_an_unticked_main_is_ticked(monkeypatch):
    monkeypatch.setattr(gate4, "REF_MAIN_FULL", True)
    build = Stand({"index": 6, "fullDPS": False, "enabled": True})
    assert gate4.tick_reference_main(build) is True
    assert build.calls == [("setGroup", {"index": 6, "fullDPS": True, "fields": []})]


def test_a_ticked_or_missing_main_or_the_switch_off_changes_nothing(monkeypatch):
    monkeypatch.setattr(gate4, "REF_MAIN_FULL", True)
    for main in ({"index": 2, "fullDPS": True}, None, {"index": 3, "fullDPS": False, "enabled": False}):
        build = Stand(main)
        assert gate4.tick_reference_main(build) is False and build.calls == []
    monkeypatch.setattr(gate4, "REF_MAIN_FULL", False)
    build = Stand({"index": 6, "fullDPS": False})
    assert gate4.tick_reference_main(build) is False and build.calls == []
