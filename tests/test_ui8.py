"""UI8: UIBREAK1's findings on the request page (scratch/manager/workers/UI8.report.md)."""

from __future__ import annotations

from builder.request.schema import BuildRequest
from builder.web.store import RequestStore


def test_requests_db_env_override(tmp_path, monkeypatch):
    # (the manager 10 Dec) a test server keeps its own file: THE USER's data/requests.sqlite is never opened
    own = tmp_path / "sub" / "mine.sqlite"
    monkeypatch.setenv("POE2_REQUESTS_DB", str(own))
    store = RequestStore()
    assert store.path == own and own.exists()
    store.save(BuildRequest(name="test"))
    assert [r["name"] for r in RequestStore().list()] == ["test"]
    # an explicit path still wins over the variable
    other = tmp_path / "other.sqlite"
    assert RequestStore(other).path == other

