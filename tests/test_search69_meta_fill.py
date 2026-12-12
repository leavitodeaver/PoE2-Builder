"""SEARCH69 (the build tests' open meta sockets via the manager 9 Dec 05:37; THE USER's red flag on empty sockets): the
meta group and each granted meta join finalize's real-trial fill (gems.META_FILL_SWITCH, ON). Pure."""
from builder.search import gems


def test_the_meta_groups_join_the_fill_by_default(monkeypatch):
    monkeypatch.delenv(gems.META_FILL_SWITCH, raising=False)
    monkeypatch.delenv(gems.SIDE_FILL_SWITCH, raising=False)
    assert gems.fill_kinds() == ("main", "side", "meta", "granted")
    monkeypatch.setenv(gems.META_FILL_SWITCH, "0")
    assert gems.fill_kinds() == ("main", "side")
