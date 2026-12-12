"""ENGINE3 (PLAN §3.2, area H): the SHADOW interface. A ShadowEngine sits behind the same .call surface as PobEngine,
sends every call to PoB and returns PoB's answer, sends the same call to a second engine (the native one), compares
the two answers (compare.Comparer, the same tables as the offline comparer) and logs each difference to a JSONL file.

OFF BY DEFAULT and not imported by the search: nothing in builder/search or builder/pob refers to this module (the
product's code path is unchanged). `POE2_ENGINE` stays `pob` (the default). `wrap(engine)` is the one switch a later
cut-over step would call: it returns the engine itself unless POE2_SHADOW=1, and even then only for a sampled share of
engines (POE2_SHADOW_SAMPLE, default 1.0), since a native engine must see EVERY call of an engine to keep its state in
step: sampling is per engine, never per call.

The native engine is a stub today (NativeEngine: it answers nothing, NotCovered for every method). The plumbing is
proven with PoB against PoB (tests/test_engine3_harness.py: two recordings of the same calls give zero differences, and
a deliberately broken copy is caught; tools/engine2/record_golden.py --shadow runs it live).
"""

from __future__ import annotations

import json
import os
import random
import time
from pathlib import Path
from typing import Any

from builder.engine2 import golden
from builder.engine2.compare import Comparer, Result

ENGINES = ("pob", "shadow")  # "native" joins when an area is cut over (PLAN §3.4); never before


def engine_mode() -> str:
    """POE2_ENGINE: "pob" (the default: today's path, unchanged) or "shadow". Anything else is an error, never a silent
    fallback. "native" is refused until a cut-over exists."""
    mode = os.environ.get("POE2_ENGINE", "").strip().lower() or "pob"
    if mode not in ENGINES:
        raise ValueError(f"POE2_ENGINE={mode!r}: one of {ENGINES} (pob is the default; native has no cut-over yet)")
    return mode


def shadow_on() -> bool:
    return engine_mode() == "shadow" or os.environ.get("POE2_SHADOW", "").strip().lower() in ("1", "true", "yes", "on")


class NotCovered(NotImplementedError):
    """The native engine doesn't answer this method (yet): not a difference, counted apart."""


class NativeEngine:
    """The native engine's stub (PLAN §3.2): the call surface, answering nothing yet. It takes every call (so a later
    version can keep its state in step with PoB's: loadXml, setGroup, equip ...) and raises NotCovered."""

    covers: frozenset[str] = frozenset()

    def call(self, method: str, **args: Any) -> Any:
        raise NotCovered(method)

    def close(self) -> None:
        pass


class ShadowEngine:
    """PoB's answer, always; the second engine's answer to the same call compared with it and every difference logged.
    Whatever the second engine does (an error, NotCovered, a crash), the caller gets PoB's answer or PoB's error, as
    without the shadow. `covers`: the methods compared (None = every method the second engine answers)."""

    def __init__(self, pob: Any, native: Any, log: Path | None = None, build: str = "", covers: set[str] | None = None,
                 comparer: Comparer | None = None, flush_every: int = 200) -> None:
        self.pob, self.native = pob, native
        self.build = build
        self.covers = covers
        self.comparer = comparer or Comparer()
        self.log_path = Path(log) if log else None
        self.flush_every = flush_every
        self.result = Result(build)
        self.not_covered = 0
        self.native_errors = 0
        self.index = 0
        self._pending: list[dict] = []
        self.lua = _ShadowLua(self)

    def call(self, method: str, **args: Any) -> Any:
        index = self.index
        self.index += 1
        pob_call = golden.Call(method, json.loads(json.dumps(args)))
        try:
            answer = self.pob.call(method, **args)
            pob_call.answer = json.loads(json.dumps(answer))
            raised = None
        except Exception as error:
            pob_call.error = f"{type(error).__name__}: {error}"
            answer, raised = None, error
        self._shadow(index, method, args, pob_call)
        if raised is not None:
            raise raised
        return answer

    def _shadow(self, index: int, method: str, args: dict, pob_call: golden.Call) -> None:
        native_call = golden.Call(method, pob_call.args)
        try:
            native_call.answer = json.loads(json.dumps(self.native.call(method, **args)))
        except NotCovered:
            self.not_covered += 1
            return
        except Exception as error:  # (the native engine's own failure: logged, never the caller's)
            self.native_errors += 1
            native_call.error = f"{type(error).__name__}: {error}"
        if self.covers is not None and method not in self.covers:
            return
        before = len(self.result.diffs)
        self.comparer.compare_answer(self.build, "shadow", index, method, pob_call, native_call, self.result)
        for diff in self.result.diffs[before:]:
            self._pending.append({"time": round(time.time(), 3), "build": self.build, **diff.row()})
        if len(self._pending) >= self.flush_every:
            self.flush()

    def flush(self) -> None:
        if not self._pending or self.log_path is None:
            self._pending.clear()
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a", encoding="utf-8") as out:
            for row in self._pending:
                out.write(json.dumps(row, default=str) + "\n")
        self._pending.clear()

    def close(self) -> None:
        self.flush()
        for engine in (self.native, self.pob):
            closer = getattr(engine, "close", None)
            if closer:
                closer()

    def __getattr__(self, name: str) -> Any:  # boot_seconds, log_tail, read_hits ...: PoB's own
        return getattr(self.pob, name)


class _ShadowLua:
    """engine.lua for a ShadowEngine: run() on PoB (its result returned) and on the second engine when it has a Lua
    (the preview installers change PoB's data: a second PoB must get them too); `calls` and the rest are PoB's."""

    def __init__(self, owner: ShadowEngine) -> None:
        self._owner = owner

    def run(self, code: str, chunk_name: str, *args: str | bytes) -> list[bytes]:
        out = self._owner.pob.lua.run(code, chunk_name, *args)
        other = getattr(self._owner.native, "lua", None)
        if other is not None:
            try:
                other.run(code, chunk_name, *args)
            except Exception:
                self._owner.native_errors += 1
        return out

    def __getattr__(self, name: str) -> Any:
        return getattr(self._owner.pob.lua, name)


def wrap(engine: Any, build: str = "", log: Path | None = None, native: Any = None) -> Any:
    """The engine itself unless the shadow is on (POE2_ENGINE=shadow or POE2_SHADOW=1) and this engine is sampled
    (POE2_SHADOW_SAMPLE, a share 0..1, default 1); then a ShadowEngine over it and `native` (default NativeEngine())."""
    if not shadow_on():
        return engine
    share = float(os.environ.get("POE2_SHADOW_SAMPLE", "1") or 1)
    if random.random() >= share:
        return engine
    log = log or Path(os.environ.get("POE2_SHADOW_LOG", "") or "shadow.jsonl")
    return ShadowEngine(engine, native if native is not None else NativeEngine(), log=log, build=build)
