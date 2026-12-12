"""(FINALIZE5; the manager 11 Dec 23:58) PoB workers save their compiled code even when started with
PYTHONDONTWRITEBYTECODE=1 (the Claude Code environment's), and the probe server's runs don't inherit it. Pure: no PoB
(a plain child Python, no engine)."""
from __future__ import annotations

import inspect
import os
import subprocess
import sys
from pathlib import Path

from builder.pob import pool

ROOT = Path(__file__).resolve().parents[1]


def test_a_worker_started_with_the_variable_set_still_writes_its_cache(tmp_path):
    (tmp_path / "f5_probe_mod.py").write_text("VALUE = 1\n", encoding="utf-8")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(ROOT)}
    script = tmp_path / "child.py"
    script.write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(tmp_path)!r})\n"
        "assert sys.dont_write_bytecode\n"  # (the variable took effect in the child)
        "from builder.pob.pool import allow_bytecode\n"
        "allow_bytecode()\n"
        "import f5_probe_mod\n", encoding="utf-8")
    subprocess.run([sys.executable, "-X", "utf8", str(script)], env=env, check=True, cwd=str(tmp_path), timeout=120)
    assert list((tmp_path / "__pycache__").glob("f5_probe_mod.*.pyc"))


def test_without_the_call_the_variable_writes_nothing(tmp_path):  # (the test above is not vacuous)
    (tmp_path / "f5_probe_mod.py").write_text("VALUE = 1\n", encoding="utf-8")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    subprocess.run([sys.executable, "-c", "import f5_probe_mod"], env=env, check=True, cwd=str(tmp_path), timeout=60)
    assert not (tmp_path / "__pycache__").exists()


def test_the_worker_allows_bytecode_before_any_import():
    src = inspect.getsource(pool._worker_main)
    assert src.index("allow_bytecode()") < src.index("from builder.pob.engine import PobEngine")


def test_the_probe_servers_runs_drop_the_variable():
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import probe_server as ps
    finally:
        sys.path.remove(str(ROOT / "tools"))
    env = ps.probe_env({"PATH": "p", "PYTHONDONTWRITEBYTECODE": "1"}, {}, "set")
    assert "PYTHONDONTWRITEBYTECODE" not in env and env["PATH"] == "p"
