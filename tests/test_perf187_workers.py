"""PERF187 row 3: the worker count never exceeds what the memory room holds (builder.settings.memory_workers): the run's
job memory limit inside a job that has one (the PC queue: 4 GB a plain test, 8 GB a --gate run), else the RAM available
now less the user's headroom; ~1 GB a PoB worker (measured 820-866 MB on run1) and ~0.3 GB for the orchestrator."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from builder import settings


def test_the_count_is_the_room_less_the_orchestrator_over_a_workers_size(monkeypatch):
    monkeypatch.setattr(settings, "job_memory_limit_mb", lambda: 4096)
    assert settings.memory_workers() == 3  # (a plain queue test: 5 workers hit 4,097 MB, POE2T32781)
    monkeypatch.setattr(settings, "job_memory_limit_mb", lambda: 8192)
    assert settings.memory_workers() == 7
    monkeypatch.setattr(settings, "job_memory_limit_mb", lambda: None)
    monkeypatch.setattr(settings, "available_memory_mb", lambda: 18322)
    assert settings.memory_workers() == (18322 - settings.USER_HEADROOM_MB - settings.ORCHESTRATOR_MB) // 1000
    monkeypatch.setattr(settings, "available_memory_mb", lambda: 1000)
    assert settings.memory_workers() == 1  # (never below one)
    monkeypatch.setattr(settings, "available_memory_mb", lambda: None)
    assert settings.memory_workers() is None


def test_max_workers_takes_the_lower_of_processors_and_memory(monkeypatch):
    monkeypatch.setattr(settings, "in_queue", lambda: True)
    monkeypatch.setattr(settings, "available_processors", lambda: 14)
    monkeypatch.setattr(settings, "memory_workers", lambda: 3)
    assert settings.max_workers() == 3 and settings.workers() == 3 and settings.recommended_workers() == 3
    monkeypatch.setattr(settings, "memory_workers", lambda: None)
    assert settings.max_workers() == settings.POOL_MAX


@pytest.mark.skipif(os.name != "nt", reason="Windows job objects")
def test_a_process_in_a_4_gb_job_reads_its_limit_and_three_workers():
    """A child process that puts itself in a job of its own with a 4 GB committed-memory limit (as the queue's plain
    test does) reads the limit and holds 3 workers."""
    root = Path(__file__).resolve().parents[1]
    code = textwrap.dedent(f"""
        import ctypes, sys
        sys.path.insert(0, {str(root)!r})
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = ctypes.c_void_p
        k.GetCurrentProcess.restype = ctypes.c_void_p
        job = k.CreateJobObjectW(None, None)
        from builder import settings
        class Basic(ctypes.Structure):
            _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", ctypes.c_uint32),
                        ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", ctypes.c_uint32), ("f", ctypes.c_size_t),
                        ("g", ctypes.c_uint32), ("h", ctypes.c_uint32)]
        class Ext(ctypes.Structure):
            _fields_ = [("Basic", Basic), ("Io", ctypes.c_uint64 * 6), ("p", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                        ("q", ctypes.c_size_t), ("r", ctypes.c_size_t)]
        info = Ext()
        info.Basic.LimitFlags = 0x200
        info.JobMemoryLimit = 4096 * 1024 * 1024
        assert k.SetInformationJobObject(ctypes.c_void_p(job), 9, ctypes.byref(info), ctypes.sizeof(info)), ctypes.get_last_error()
        assert k.AssignProcessToJobObject(ctypes.c_void_p(job), ctypes.c_void_p(k.GetCurrentProcess())), ctypes.get_last_error()
        print(settings.job_memory_limit_mb(), settings.memory_workers())
    """)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.split() == ["4096", "3"]


def test_the_switch_off_reads_no_memory_count(monkeypatch):
    monkeypatch.setattr(settings, "MEMORY_AWARE", False)
    monkeypatch.setattr(settings, "job_memory_limit_mb", lambda: 4096)
    assert settings.memory_workers() is None
