"""SEARCH51: the from-scratch score inside finalize (inner.fresh_score) sends progress. Its Search had report None, so it
sent nothing, and with f37472ec's settles to rest (up to inner.DISTANCE_SETTLES per stat-set option) the seed's finalize
on test_searchd1_engine's 2b75c went silent past the pool's 180 s limit and was lost (POE2T0118 / 0119 / 0121)."""
import inspect

import pytest

from builder.pob.pool import Cancelled
from builder.search import inner


class _Build:
    def progress(self):
        return {"skeleton": "finished", "phase": "finalize"}


def test_no_report_no_heartbeat():
    assert inner.heartbeat(None, _Build()) is None


def test_the_heartbeat_sends_the_tasks_own_progress_at_the_side_searchs_pace():
    sent = []
    send = inner.heartbeat(sent.append, _Build())
    send({"skeleton": "fresh", "phase": "settle"})
    send(None)  # (between progress sends: the cancel poll only)
    assert sent == [{"skeleton": "finished", "phase": "finalize"}, None]


def test_a_cancel_during_the_side_search_is_left_to_the_task():
    def report(payload):
        raise Cancelled()

    inner.heartbeat(report, _Build())({"phase": "settle"})  # (no raise: fresh_score runs to its end, as before)


def test_finalize_gives_fresh_score_the_heartbeat():
    assert "report" in inspect.signature(inner.fresh_score).parameters
    assert "Search(engine, report, payload, skeleton, 0, full=True)" in inspect.getsource(inner.fresh_score)
    assert "heartbeat(report, build)" in inspect.getsource(inner.finalize_task)


if __name__ == "__main__":
    pytest.main([__file__])
