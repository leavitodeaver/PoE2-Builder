"""(PORT1, 10 Dec 2026) The product's OS-specific choices, checked without booting PoB: Windows keeps exactly what it
did (PoB's runtime/lua51.dll, no extra bootstrap arguments, the Steam default, node.exe), Linux gets the build
setup-linux.sh makes (vendor/luajit-linux), /proc memory readings, Steam's Linux folders and a Node on PATH."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from builder import ROOT
from builder.data import gamefiles
from builder.pob import lua, pool


def test_windows_loads_pobs_own_dll(tmp_path):
    assert lua.library_for(tmp_path, windows=True) == tmp_path / "lua51.dll"


def test_windows_bootstrap_gets_no_extra_arguments():
    # bootstrap.lua then reads PoB's runtime/ (?.dll, zlib1.dll) exactly as before PORT1
    assert lua.bootstrap_args(windows=True) == ()


def test_linux_loads_the_setup_build(tmp_path, monkeypatch):
    monkeypatch.delenv("POE2_LUAJIT_DIR", raising=False)
    assert lua.library_for(tmp_path, windows=False) == ROOT / "vendor" / "luajit-linux" / "libluajit.so"
    native, zlib = lua.bootstrap_args(windows=False)
    assert native == (ROOT / "vendor" / "luajit-linux").resolve().as_posix()
    assert zlib == "libz.so.1"
    monkeypatch.setenv("POE2_LUAJIT_DIR", str(tmp_path))
    assert lua.library_for(Path("unused"), windows=False) == tmp_path / "libluajit.so"
    assert lua.bootstrap_args(windows=False)[0] == tmp_path.resolve().as_posix()


def test_bootstrap_keeps_windows_strings():
    text = (ROOT / "engine" / "bootstrap.lua").read_text(encoding="utf-8")
    assert 'local pobSrc, nativeDir, zlibLibrary = ...' in text
    # without the Linux arguments the cpath and the zlib library are the strings they always were
    assert 'package.cpath = (nativeDir and nativeDir .. "/?.so;" or pobSrc .. "/../runtime/?.dll;") .. package.cpath' in text
    assert 'ffi.load(zlibLibrary or pobSrc .. "/../runtime/zlib1.dll")' in text


def test_setup_pins_the_commits_pob_builds_from():
    setup = (ROOT / "setup-linux.sh").read_text(encoding="utf-8")
    assert "LUAJIT_COMMIT=2460b3ff93a1c955de3d62cfc825de7d68dc272e" in setup  # PoB's Dockerfile and SimpleGraphic's port
    assert "LUAUTF8_COMMIT=d65ebfa4a00d6e582970ab729013bb2a629e74c9" in setup  # SimpleGraphic's libs/luautf8
    docker = ROOT / "vendor" / "PathOfBuilding-PoE2" / "Dockerfile"
    if docker.exists():
        assert "2460b3ff93a1c955de3d62cfc825de7d68dc272e" in docker.read_text(encoding="utf-8")
    for script in ("setup-linux.sh", "start.sh"):
        assert b"\r\n" not in (ROOT / script).read_bytes(), f"{script} must keep LF line ends"


def test_statm_resident():
    assert pool.statm_resident("123456 2000 300 1 0 5000 0\n", 4096) == 2000 * 4096
    assert pool.statm_resident("", 4096) == 0
    assert pool.statm_resident("garbage", 4096) == 0


@pytest.mark.skipif(not Path("/proc/self/statm").exists(), reason="Linux /proc only")
def test_process_memory_reads_proc():
    assert pool.process_memory(os.getpid()) > 1024 * 1024


def test_default_game_folder(tmp_path):
    assert gamefiles.default_game(windows=True) == Path(r"C:\Program Files (x86)\Steam\steamapps\common\Path of Exile 2")
    first = tmp_path / ".local/share/Steam/steamapps/common/Path of Exile 2"
    assert gamefiles.default_game(windows=False, home=tmp_path) == first  # nothing installed: the usual place
    flatpak = tmp_path / ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common/Path of Exile 2"
    flatpak.mkdir(parents=True)
    assert gamefiles.default_game(windows=False, home=tmp_path) == flatpak


def test_node_per_os(tmp_path, monkeypatch):
    monkeypatch.setattr(gamefiles, "ROOT", tmp_path)
    (tmp_path / "tools/node/node-v24.0.0-win-x64").mkdir(parents=True)
    (tmp_path / "tools/node/node-v24.0.0-win-x64/node.exe").write_bytes(b"")
    (tmp_path / "tools/node/node-v24.0.0-linux-x64/bin").mkdir(parents=True)
    (tmp_path / "tools/node/node-v24.0.0-linux-x64/bin/node").write_bytes(b"")
    assert gamefiles.node(windows=True).name == "node.exe"
    assert gamefiles.node(windows=False).as_posix().endswith("node-v24.0.0-linux-x64/bin/node")
    monkeypatch.setattr(gamefiles, "ROOT", tmp_path / "empty")
    monkeypatch.setattr(gamefiles.shutil, "which", lambda name: "/usr/bin/node" if name == "node" else None)
    assert gamefiles.node(windows=False) == Path("/usr/bin/node")


def test_no_new_windows_only_call_in_the_product():
    """The audit's list (PORT1 report, step 1): every Windows API use in builder/ is behind an os.name check. A new
    `ctypes.windll` / `WinDLL` / `add_dll_directory` elsewhere fails here, so it gets a Linux path when it's added."""
    allowed = {"builder/clock.py", "builder/pob/pool.py", "builder/pob/slots.py", "builder/pob/lua.py",
               # (TRAIN198, WIN1's window; each looked at: start.py's message box and web/__main__.py's right to the front stand behind
               # the system's check; windows.py is started on Windows alone (window/link.py command()), linux.py is its other half and
               # takes only the sums and the file of place.py, whose calls windows.py makes)
               "builder/start.py", "builder/web/__main__.py", "builder/window/place.py", "builder/window/windows.py",
               "builder/settings.py"}  # (TRAIN187: perf-186 7549ee417 job_memory_limit_mb / available_memory_mb, each behind os.name != "nt")
    found = set()
    for path in (ROOT / "builder").rglob("*.py"):
        if re.search(r"windll|WinDLL|add_dll_directory|winreg|msvcrt", path.read_text(encoding="utf-8", errors="replace")):
            found.add(path.relative_to(ROOT).as_posix())
    assert found <= allowed, sorted(found - allowed)
