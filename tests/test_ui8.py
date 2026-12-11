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


def test_save_into_a_deleted_request_saves_a_new_entry(tmp_path):
    # (UIBREAK1 F13) tab A has request 1 open; tab B deletes it; A's Save used to say 'Saved.' and write nothing
    store = RequestStore(tmp_path / "r.sqlite")
    first = store.save(BuildRequest(name="a"))
    assert store.save(BuildRequest(name="a2"), first) == first  # a normal update keeps the id
    store.delete(first)
    again = store.save(BuildRequest(name="a3"), first)
    assert again != first
    assert [r["name"] for r in store.list()] == ["a3"]
    assert store.get(again).name == "a3"
    # a deleted id is never handed out again (SQLite alone would reuse the highest one): a tab still holding it
    # can't overwrite somebody's new request
    store.delete(again)
    fresh, recreated = store.save_reporting(BuildRequest(name="b"))
    assert fresh > again and not recreated
    assert store.save_reporting(BuildRequest(name="a4"), again) == (fresh + 1, True)
    assert store.get(fresh).name == "b"


def test_save_endpoint_says_when_it_saved_a_new_entry(tmp_path, monkeypatch):
    from builder.web import app as web

    monkeypatch.setattr(web, "store", RequestStore(tmp_path / "r.sqlite"))
    body = BuildRequest(name="x").model_dump()
    made = web.save_request(web.SaveBody(request=body))
    assert "note" not in made
    same = web.save_request(web.SaveBody(id=made["id"], request=body))
    assert same["id"] == made["id"] and "note" not in same
    web.delete_request(made["id"])
    lost = web.save_request(web.SaveBody(id=made["id"], request=body))
    assert lost["id"] != made["id"] and "deleted" in lost["note"]
    assert [r["id"] for r in web.list_requests()] == [lost["id"]]
