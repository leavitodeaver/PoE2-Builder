"""ENGINE3 (PLAN area H): golden recordings of what the search asks PoB, for the native engine to be proven against.

A recording holds, for one build, every call the search's own scoring made on a freshly booted PoB engine, in order:
the bridge method, its exact arguments and PoB's answer (or PoB's error), grouped in SESSIONS (one session = one engine
from boot). It says which code answered: the PoB pin (engine/pob-pin.json and the vendor checkout's HEAD), replay.py's
fingerprint (bridge.lua, bootstrap.lua, engine.py, lua.py, PoB's src/ and runtime/, the rules in force), the game-data
folders on disk, and the builder package that ran.

Why record the calls and not just PoB's output table: the native engine must answer THE SAME .call surface the bridge
offers (PLAN §3.2), so a recording is a script of calls plus the answers it must reproduce. Feeding a candidate engine
the recorded calls (answer_with) gives its answers to the same calls, and compare.py diffs the two.

Nothing here boots PoB by itself: Recorder wraps an engine the caller made (tools/engine2/record_golden.py makes them on
the probe server); Player answers from a recording with no PoB at all (offline tests, Linux, the shadow's PoB side).
Not imported by the search; the product's code path is unchanged.

File: <name>.golden.json.zst (zstd), one JSON object:
    {"format": 1, "kind": "engine3-golden", "build": {...}, "meta": {...},
     "texts": [<JSON text>, ...],                       every distinct argument / answer once (answers repeat a lot)
     "sessions": [{"name": "...", "calls": [[method, args_index, answer_index, error_or_null, milliseconds], ...]}]}
An answer index -1 means the call raised: its error text is the 4th item ("PobError: ..." / "LuaError: ...").
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import zstandard

FORMAT = 1
KIND = "engine3-golden"
LUA_RUN = "lua.run"  # engine.lua.run(code, chunk_name, *args): the preview installers (builder/preview) reach Lua directly


@dataclass
class Call:
    method: str
    args: Any  # the keyword arguments (a dict) for a bridge call; [code, chunk_name, *args] for lua.run
    answer: Any = None
    error: str | None = None  # "PobError: ..." / "LuaError: ..." when the call raised
    ms: float = 0.0

    def key(self) -> str:
        """The call as PoB receives it (method + arguments, keys sorted): two calls with one key are the same call."""
        return self.method + "\0" + json.dumps(self.args, sort_keys=True)


@dataclass
class Session:
    name: str
    calls: list[Call] = field(default_factory=list)


@dataclass
class Recording:
    build: dict
    meta: dict
    sessions: list[Session] = field(default_factory=list)

    def session(self, name: str) -> Session:
        found = next((s for s in self.sessions if s.name == name), None)
        if found is None:
            raise KeyError(f"no session {name!r} in the recording of {self.build.get('name')!r} "
                           f"(it has {[s.name for s in self.sessions]})")
        return found

    def call_count(self) -> int:
        return sum(len(s.calls) for s in self.sessions)


# -- which code answered ---------------------------------------------------------------------------------------------

def code_identity(root: Path | None = None) -> dict:
    """The PoB pin, replay.py's fingerprint, the rules in force, the game-data folders on disk and builder's path."""
    import builder
    from builder import ENGINE_DIR, POB_DIR, ROOT
    from builder.pob import replay

    root = root or ROOT
    pin = {}
    pin_path = ENGINE_DIR / "pob-pin.json"
    if pin_path.exists():
        pin = json.loads(pin_path.read_text(encoding="utf-8"))
    try:
        head = subprocess.run(["git", "-C", str(POB_DIR), "rev-parse", "HEAD"], capture_output=True, text=True,
                              timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        head = ""
    try:
        ours = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True,
                              timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        ours = ""
    data = root / "data"
    game = sorted(p.name for p in data.glob("game-*") if p.is_dir() and p.name[5:].isdigit()) if data.is_dir() else []
    snaps = sorted(p.name for p in data.glob("snapshot-*") if p.is_dir()) if data.is_dir() else []
    return {"pob_pin": pin.get("commit"), "pob_head": head, "fingerprint": replay.fingerprint(),
            "rules": replay.rules_tag(), "game_data": game, "game_snapshots": snaps, "builder_file": builder.__file__,
            "builder_commit": ours}


def xml_digest(xml: str) -> str:
    return hashlib.sha256(xml.encode("utf-8")).hexdigest()[:16]


# -- recording ------------------------------------------------------------------------------------------------------

class _LuaProxy:
    """engine.lua for a Recorder: run() recorded as a call; every other attribute (calls, ...) is the engine's own."""

    def __init__(self, owner: "Recorder") -> None:
        self._owner = owner

    def run(self, code: str, chunk_name: str, *args: str | bytes) -> list[bytes]:
        texts = [a.decode("utf-8") if isinstance(a, bytes) else a for a in args]
        started = time.perf_counter()
        try:
            out = self._owner._engine.lua.run(code, chunk_name, *args)
        except Exception as error:
            self._owner._row(LUA_RUN, [code, chunk_name, *texts], None, f"{type(error).__name__}: {error}", started)
            raise
        answer = [item.decode("utf-8", "surrogateescape") if isinstance(item, bytes) else item for item in out]
        self._owner._row(LUA_RUN, [code, chunk_name, *texts], answer, None, started)
        return out

    def __getattr__(self, name: str) -> Any:
        return getattr(self._owner._engine.lua, name)


class Texts:
    """Every distinct JSON text once (an index per text): a recording's arguments and answers repeat a lot (the same
    stats answer after a read-only call, the same build XML), and text is far smaller than the decoded objects. A
    Recorder holds only these while PoB runs (POE2T19600: a recording holding decoded answers, beside two engines,
    passed the probe server's 2 GB)."""

    def __init__(self) -> None:
        self.texts: list[str] = []
        self.index: dict[str, int] = {}

    def put(self, value: Any) -> int:
        text = json.dumps(value, separators=(",", ":"))
        found = self.index.get(text)
        if found is None:
            found = self.index[text] = len(self.texts)
            self.texts.append(text)
        return found


class RawSession:
    """A session as the Recorder keeps it: rows [method, args index, answer index (-1: raised), error, ms] into Texts."""

    def __init__(self, name: str, texts: Texts) -> None:
        self.name = name
        self.texts = texts
        self.rows: list[list] = []

    def __len__(self) -> int:
        return len(self.rows)

    def session(self) -> Session:
        t = self.texts.texts
        return Session(self.name, [Call(m, json.loads(t[a]), None if r < 0 else json.loads(t[r]), e, ms)
                                   for m, a, r, e, ms in self.rows])


class Recorder:
    """Stands in for an engine (PobEngine, ReplayEngine, a pool worker's): every .call and lua.run goes to it unchanged
    and is recorded with its answer (as JSON text: a caller that edits what it got can't change the recording), in the
    current session. The caller's code sees exactly the engine's answers. `texts`: share one table between Recorders
    whose sessions go in one file."""

    def __init__(self, engine: Any, session: str, texts: Texts | None = None) -> None:
        self._engine = engine
        self.texts = texts or Texts()
        self._session = RawSession(session, self.texts)
        self.raw: list[RawSession] = [self._session]
        self.lua = _LuaProxy(self)

    @property
    def sessions(self) -> list[Session]:
        """The sessions decoded (for tests and small recordings; record_golden.py writes the raw form)."""
        return [raw.session() for raw in self.raw]

    def _row(self, method: str, args: Any, answer: Any, error: str | None, started: float) -> None:
        self._session.rows.append([method, self.texts.put(args), -1 if error is not None else self.texts.put(answer),
                                   error, round((time.perf_counter() - started) * 1000, 2)])

    def call(self, method: str, **args: Any) -> Any:
        started = time.perf_counter()
        try:
            answer = self._engine.call(method, **args)
        except Exception as error:
            self._row(method, args, None, f"{type(error).__name__}: {error}", started)
            raise
        self._row(method, args, answer, None, started)
        return answer

    def __getattr__(self, name: str) -> Any:  # boot_seconds, log_tail, close, read_hits ...
        return getattr(self._engine, name)


# -- the file -------------------------------------------------------------------------------------------------------

def dumps(recording: Recording) -> bytes:
    texts = Texts()
    sessions = []
    for session in recording.sessions:
        rows = [[c.method, texts.put(c.args), -1 if c.error is not None else texts.put(c.answer), c.error, round(c.ms, 2)]
                for c in session.calls]
        sessions.append({"name": session.name, "calls": rows})
    return _pack(recording.build, recording.meta, texts, sessions)


def dumps_raw(build: dict, meta: dict, raw: list[RawSession]) -> bytes:
    """A recording straight from Recorders' raw sessions (one shared Texts), never decoded: what record_golden.py writes."""
    tables = {id(r.texts) for r in raw}
    if len(tables) != 1:
        raise ValueError("raw sessions from more than one Texts table")
    return _pack(build, meta, raw[0].texts, [{"name": r.name, "calls": r.rows} for r in raw])


def _pack(build: dict, meta: dict, texts: Texts, sessions: list[dict]) -> bytes:
    doc = {"format": FORMAT, "kind": KIND, "build": build, "meta": meta, "texts": texts.texts, "sessions": sessions}
    return zstandard.ZstdCompressor(level=12).compress(json.dumps(doc, separators=(",", ":")).encode("utf-8"))


def loads(raw: bytes) -> Recording:
    doc = json.loads(zstandard.ZstdDecompressor().decompress(raw, max_output_size=1 << 31))
    if doc.get("kind") != KIND:
        raise ValueError(f"not a golden recording (kind {doc.get('kind')!r})")
    if doc.get("format") != FORMAT:
        raise ValueError(f"golden recording format {doc.get('format')!r}; this code reads format {FORMAT}")
    texts = doc["texts"]
    sessions = []
    for s in doc["sessions"]:
        calls = [Call(m, json.loads(texts[a]), None if r < 0 else json.loads(texts[r]), e, ms)
                 for m, a, r, e, ms in s["calls"]]
        sessions.append(Session(s["name"], calls))
    return Recording(doc["build"], doc["meta"], sessions)


def save(recording: Recording, path: Path) -> Path:
    return write(dumps(recording), path)


def write(data: bytes, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)
    return path


def load(path: Path) -> Recording:
    return loads(Path(path).read_bytes())


# -- answering from a recording, and feeding a candidate --------------------------------------------------------------

class Diverged(AssertionError):
    """The caller asked the Player something other than the recording's next call: the recording can't answer it."""


class Player:
    """An engine answering from one recorded session, in order, with no PoB (offline). Each call must be the session's
    next call (same method, same arguments up to key order), else Diverged: a recording is never guessed from.
    A recorded error is raised again as the same PobError / LuaError text."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.at = 0
        self.lua = _PlayerLua(self)
        self.boot_seconds = 0.0

    def _next(self, method: str, args: Any) -> Call:
        if self.at >= len(self.session.calls):
            raise Diverged(f"{method}: the session {self.session.name!r} has only {len(self.session.calls)} calls")
        call = self.session.calls[self.at]
        asked = Call(method, json.loads(json.dumps(args)))
        if asked.key() != call.key():
            raise Diverged(f"call {self.at} of {self.session.name!r}: asked {method} "
                           f"{json.dumps(args, sort_keys=True)[:200]}, recorded {call.method} "
                           f"{json.dumps(call.args, sort_keys=True)[:200]}")
        self.at += 1
        if call.error is not None:
            from builder.pob.engine import PobError
            from builder.pob.lua import LuaError

            kind, _, text = call.error.partition(": ")
            raise (LuaError if kind == "LuaError" else PobError)(text)
        return call

    def call(self, method: str, **args: Any) -> Any:
        return json.loads(json.dumps(self._next(method, args).answer))

    def close(self) -> None:
        pass

    def log_tail(self, lines: int = 30) -> str:
        return ""


class _PlayerLua:
    def __init__(self, owner: Player) -> None:
        self._owner = owner
        self.calls = 0

    def run(self, code: str, chunk_name: str, *args: str | bytes) -> list[bytes]:
        texts = [a.decode("utf-8") if isinstance(a, bytes) else a for a in args]
        self.calls += 1
        call = self._owner._next(LUA_RUN, [code, chunk_name, *texts])
        return [item.encode("utf-8", "surrogateescape") for item in call.answer]


def answer_with(engine: Any, recording: Recording, sessions: Iterable[str] | None = None,
                fresh: Any = None) -> Recording:
    """A candidate engine's answers to the recording's calls: every call of each session sent to it in order, its
    answer (or error) recorded in the same layout. `fresh()` (if given) makes a new engine for each session after the
    first, as the recording's sessions each began on a freshly booted engine. The candidate never sees PoB's answers."""
    out = Recording(dict(recording.build), {"candidate": type(engine).__name__, "of": recording.meta})
    names = list(sessions) if sessions is not None else [s.name for s in recording.sessions]
    for number, name in enumerate(names):
        if number and fresh is not None:
            engine = fresh()
        recorder = Recorder(engine, name)
        for call in recording.session(name).calls:
            try:
                if call.method == LUA_RUN:
                    recorder.lua.run(*call.args)
                else:
                    recorder.call(call.method, **call.args)
            except Exception:  # (recorded as the candidate's error; the next call goes on)
                pass
        out.sessions.append(recorder.sessions[0])
    return out
