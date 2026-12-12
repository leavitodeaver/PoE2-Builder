"""(SEARCH72; FASTA2's 17783 / 17784) A call failing on "unknown gem <a preview gem>" installs the preview content into the
engine again and is retried once; any other error is raised as before."""
from types import SimpleNamespace

import pytest

from builder import preview
from builder.pob.engine import PobError
from builder.search.state import Build


class Engine:
    def __init__(self, fail_times, message):
        self.fail_times, self.message, self.calls, self.lua_runs = fail_times, message, 0, []
        self.lua = SimpleNamespace(run=lambda code, name: self.lua_runs.append(name))

    def call(self, method, **kwargs):
        self.calls += 1
        if self.fail_times > 0:
            self.fail_times -= 1
            raise PobError(self.message)
        return {"ok": True}


def build(engine):
    b = Build.__new__(Build)
    b.engine, b._stonefist = engine, None
    b.ctx = SimpleNamespace(request=SimpleNamespace(preview_1_0=True))
    return b


def test_an_unknown_preview_gem_reinstalls_and_retries(monkeypatch):
    monkeypatch.setattr(preview, "on", lambda request: True)
    installed = []
    monkeypatch.setattr(preview, "install", lambda engine, request: installed.append(1) or True)
    e = Engine(1, "gemDeltas: bridge.lua:6689: unknown gem Abundant Remnants I\nstack traceback:\n...")
    b = build(e)
    assert b.call("gemDeltas", cases=[]) == {"ok": True}
    assert e.calls == 2 and installed == [1] and "preview_1_0_reset" in e.lua_runs and b.preview_reinstalls == 1


def test_other_errors_and_a_second_failure_are_raised(monkeypatch):
    monkeypatch.setattr(preview, "on", lambda request: True)
    monkeypatch.setattr(preview, "install", lambda engine, request: True)
    with pytest.raises(PobError):
        build(Engine(1, "setGroup: unknown gem On Kill Monster Explosion")).call("setGroup")  # (not a preview gem)
    with pytest.raises(PobError):
        build(Engine(1, "boom")).call("facts")
    with pytest.raises(PobError):
        build(Engine(2, "unknown gem Abundant Remnants I")).call("gemDeltas")  # (retried once only)
