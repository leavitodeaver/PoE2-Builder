"""The double-click (WIN1): how a PC without the window gets it, what the start does without one, where the window opens."""

import json
import re
import tomllib

import pytest

from builder import start
from builder.window import get
from builder.window.link import ROOT, NoWindow

if get.sys.platform == "win32":
    from builder.window import place
windows_only = pytest.mark.skipif(get.sys.platform != "win32", reason="Windows' own window")


def test_the_one_click_asks_for_the_package_and_everything_it_needs():
    """A helper left out would refuse the whole install (pycparser was, 30 Dec 2026: its condition holds a "!=")."""
    wanted = get.pinned()
    names = {line.split("==")[0] for line in wanted}
    packages = {p["name"]: p for p in tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]}
    assert {"pywebview", "pythonnet", "pycparser"} <= names
    for name in names:
        assert {d["name"] for d in packages[name].get("dependencies", [])} <= names, name
    assert all(re.fullmatch(r"[a-z0-9-]+==[0-9.a-z]+( --hash=sha256:[0-9a-f]{64})+", line) for line in wanted)


def test_only_what_is_missing_is_added():
    assert get.there("fastapi==0.0.1") and not get.there("surely-no-such-package==1.0")
    assert not get.elsewhere("implementation_name != 'PyPy'") and not get.elsewhere("sys_platform == 'win32'") and not get.elsewhere("")
    assert get.elsewhere("sys_platform == 'linux'") and get.elsewhere("sys_platform != 'win32'")


@windows_only
def test_no_click_is_offered_where_it_could_touch_another_copy(monkeypatch, tmp_path):
    monkeypatch.setattr(get.importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(get, "uv", lambda: "uv")
    monkeypatch.setattr(get, "ROOT", tmp_path)  # (no .venv of its own)
    assert not get.way()["click"] and "uv sync" in get.way()["how"]
    assert get.fetch() == "this can't be done from the page here"
    monkeypatch.setattr(get, "own_environment", lambda: True)
    assert get.way()["click"]


@windows_only
def test_without_a_window_the_console_stays_as_it_was(monkeypatch):
    def missing():
        raise NoWindow("no package")

    monkeypatch.setattr(start, "command", lambda: ["window"])
    assert start.as_before(["--browser"]) and not start.as_before([]) and not start.as_before(["--port", "1"])
    monkeypatch.setattr(start, "command", missing)
    assert start.as_before([])


def test_the_last_starts_log_is_kept_and_one_in_use_is_left_alone(tmp_path):
    path, log = start.open_log(tmp_path)
    log.write(b"the first start")
    if get.sys.platform == "win32":  # (there a file in use can't be renamed)
        second, other = start.open_log(tmp_path)
        other.close()
        assert second.name == "log-2.txt"
    log.close()
    path, log = start.open_log(tmp_path)
    log.close()
    assert path.name == "log.txt" and (tmp_path / "log-before.txt").read_text() == "the first start"


@windows_only
@pytest.mark.parametrize("box, inside", [
    ((100, 100, 900, 700), (100, 100, 900, 700)),  # it fits: untouched
    ((-500, -40, 300, 560), (0, 0, 800, 600)),  # off to the left and above
    ((9000, 9000, 9800, 9600), (1120, 440, 1920, 1040)),  # on a screen that is gone
    ((0, 0, 4000, 3000), (0, 0, 1920, 1040)),  # larger than this screen
])
def test_the_window_opens_whole_on_a_screen(box, inside):
    assert place.within(box, (0, 0, 1920, 1040)) == inside


@windows_only
def test_a_spoilt_place_counts_as_none(tmp_path):
    path = tmp_path / "place.json"
    assert place.read(path) is None
    for text in ("", "[]", '{"at": [1, 2]}', '{"at": [0, 0, 5, 5]}'):
        path.write_text(text)
        assert place.read(path) is None
    path.write_text(json.dumps({"at": [1, 2, 801, 602], "full": True}))
    assert place.read(path) == {"at": (1, 2, 801, 602), "full": True}
