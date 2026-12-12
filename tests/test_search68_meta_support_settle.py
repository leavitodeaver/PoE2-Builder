"""SEARCH68 (MECHD22's find via the manager 9 Dec 00:42): a meta group's support trials read one settle against a baseline
the player-time ledger may hold a round behind a new time line, so every trial met a stale score. With
POE2_SEARCH_META_SUPPORT_SETTLE (ON) Gems.optimize_supports settles the build to rest (Search.settle_still) before a meta
group's first round and after each kept move there; never for the main group. Pure: a stand-in Gems."""
import pytest

from builder.search import gems as gems_module


def _gems(kept_rounds):
    g = gems_module.Gems.__new__(gems_module.Gems)
    log = []
    g.side_idle, g.side_names, g.checkpoint = {}, {}, None
    g.filled_granted_groups = lambda: []
    g.side_groups = g.free_groups = lambda: []
    g._shortlist = lambda meta, index: ["x"]
    g.rebuild_main = lambda deadline: False
    g.settle_still = lambda: log.append("settle") or 0
    left = {False: 0, True: kept_rounds}

    def supports_round(full_sweep=False, meta=False, granted=None):
        log.append(f"round meta={meta}")
        if left[meta]:
            left[meta] -= 1
            return True
        return False

    g.supports_round = supports_round
    return g, log


@pytest.mark.parametrize("switch", ["1", "0"])
def test_a_meta_groups_trials_start_from_a_settled_build(monkeypatch, switch):
    monkeypatch.setenv(gems_module.META_SUPPORT_SETTLE_SWITCH, switch)
    monkeypatch.setattr(gems_module, "SIDE_SUPPORTS", True)
    g, log = _gems(kept_rounds=1)
    g.optimize_supports(float("inf"), rounds=3, allow_sweep=False)
    settled = ["round meta=False", "settle", "round meta=True", "settle", "round meta=True"]
    # the main group: no settle (as before); the meta group: before its first round and after its kept move
    assert log == (settled if switch == "1" else [e for e in settled if e != "settle"])
