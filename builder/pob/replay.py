"""PoB's answers, recorded once and replayed, so most test runs boot no PoB engine (PERF1, 12 Nov 2026).

Why: every test engine is a whole Path of Building in LuaJIT (hundreds of MB, seconds to boot, a processor busy
while it calculates), and most tests check OUR code with numbers PoB produced. The user shares this PC with two
other projects and wants PoE2's runs lighter "without losing accuracy". So nothing here may change an answer.

How an answer is keyed (everything that can change it):
- the engine's whole history: an answer is stored under a hash chain of EVERY call made on that engine since it
  booted, each with its exact JSON arguments (the bytes PoB would get). The build, the request, the ledger entries
  and the model assumptions all reach PoB only through those calls, so a change in any of them changes the chain;
- a fingerprint of the code that answers: engine/bridge.lua, engine/bootstrap.lua, builder/pob/engine.py and lua.py,
  the vendor PoB commit and every file under PoB's src/ and runtime/ (path, size, time changed). Recordings made
  under another fingerprint are never read (and are deleted). The rules in force (builder/rules10.py on(): 1.0 by
  default, POE2_RULES=0.5) are part of it as a suffix ("-r10" / "-r05", R10 REL1: the bridge answers differently under
  1.0), and of each call's chain link (a module may switch them between calls); a save deletes only another DISK
  fingerprint's folders, so 0.5 and 1.0 recordings of the same code live side by side. The bridge reads no file under data/ itself
  (checked 12 Nov 2026: no io.open / io.lines / loadfile / dofile in engine/bridge.lua, and bootstrap.lua opens
  PoB's own files only; data/ reaches PoB through call arguments).

A call the recording doesn't hold (a new test, a changed argument, a search that got further in its time) is never
guessed: the engine boots the real PoB, runs every call made so far on it again, checks each stored answer against
the real one (ReplayMismatch if they differ: loud, never a pass on a stale answer), answers the new call for real
and records it. After that it replays again where it can, and catches the real engine up only when it must.

Replay is opt-in for now: POE2_REPLAY_POB=1. Without it, or with POE2_REAL_POB=1 (the manager's merge trains; it
wins), everything runs against the real PoB: no stored answer is read; the recording is refreshed as a by-product.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path
from contextlib import contextmanager
from typing import Any, Callable, Iterator

import zstandard

from builder import ENGINE_DIR, POB_DIR, ROOT, rules10
from builder.pob.engine import PobEngine, PobError, gc_pause
from builder.pob.lua import LuaError

RECORDINGS = ROOT / "data" / "pob-recordings"
FORMAT = 2  # the recording files' layout (Store); part of the fingerprint
TIMING_KEYS = frozenset({"seconds"})  # the bridge's own stopwatch readings: never equal twice, never a build's number
MEMORY_WORDS = ("not enough memory", "MemoryError")  # (GEM38) what the PC ran out of, not what PoB answers


class ReplayMismatch(AssertionError):
    """The real PoB gave a different answer from the recorded one for the same history: the recording was stale
    (something the fingerprint doesn't cover changed) or PoB isn't deterministic there. Tests before this one may
    have passed on the old answers: rerun with POE2_REAL_POB=1."""


def memory_error(answer: str | None) -> bool:
    """Is this stored answer a PoB / Lua error saying the PC ran out of memory (GEM38, the manager 23 Nov 18:10)? Such an
    error says nothing about the build: POE2T7294 stored "facts: not enough memory" and POE2T7295 replayed it as PoB's
    answer, failing the test in that folder on every later replay. It is never kept, and one already in a recording
    reads as missing, so the real PoB answers it and overwrites it (old recordings heal without being edited). An
    ordinary answer that merely holds these words isn't one: only the error forms _ask writes are read."""
    if not answer or not answer.startswith(('{"PobError"', '{"LuaError"')):
        return False
    value = json.loads(answer)
    text = str(value.get("PobError") or value.get("LuaError") or "")
    return any(word in text for word in MEMORY_WORDS)


def _on(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() not in ("", "0", "false", "no")


def real_pob() -> bool:
    """Real PoB unless POE2_REPLAY_POB=1 asks for replay; POE2_REAL_POB=1 wins over it. Replay is opt-in for now
    (PERF1, 12 Nov 2026): the first replayed suite found PoB's sourceLines answer differing between two engines
    with the same history (ReplayMismatch, in test_engine_items after a clock-cut search), not yet explained."""
    return _on("POE2_REAL_POB") or not _on("POE2_REPLAY_POB")


_fingerprint: str | None = None


_TAG_MEMO: dict = {}  # (PERF185) {"key": the switches + file stats the last tag was read under, "tag": it, "files": [...]}
# (PBEXPORT11) over the real data folder its files are stat'ed / read at most this often; POE2_TAG_RECHECK_SECONDS sets it
# (0: every call, the old behaviour, for timing it)
try:
    TAG_RECHECK_SECONDS = float(os.environ.get("POE2_TAG_RECHECK_SECONDS", "") or 0.5)
except ValueError:
    TAG_RECHECK_SECONDS = 0.5


def _stat_sig(path: Path | None) -> tuple | bytes | None:
    """Size + time of <path>; for the two tiny marker files (current.txt, APPROVED) their bytes, since a same-size rewrite
    within the file system's time tick (up to ~16 ms on NTFS) would keep size + time."""
    if path is None:
        return None
    try:
        if path.name in ("current.txt", "APPROVED"):
            return path.read_bytes()
        stat = os.stat(path)
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_size


def _cheap_key(data10: Any) -> tuple:
    """(PBEXPORT11) The part of _tag_key that needs no file system call: the switches, the patched functions, the folders."""
    env = tuple(os.environ.get(name) for name in ("POE2_RULES", "POE2_TREE", data10.VARIABLE, data10.DIR_VARIABLE))
    patched = tuple(id(getattr(data10, name, None)) for name in
                    ("active", "wanted", "approved", "checks_passed", "manifest", "overlay_dir", "stamp", "stamp_of",
                     "tag", "live_json_path"))
    return env, id(rules10.on), patched, str(data10.OUT_DIR), str(data10.ROOT)


def _windowed(data10: Any) -> bool:
    """(PBEXPORT11) Is the re-check window used? Only over the real data folder (data/pob-data-1_0 under the real root):
    a test's stand-in folder (tmp_path) is re-checked on every call, so a marker it writes is seen at once."""
    return data10.OUT_DIR == ROOT / "data" / "pob-data-1_0" and data10.ROOT == ROOT


def _tag_key(data10: Any) -> tuple:
    """(PERF185) Everything rules_tag()'s answer depends on, read cheaply: the switches (POE2_RULES via rules10, POE2_TREE,
    POE2_POB_DATA, POE2_POB_DATA_DIR), the data10 functions and folders a test may patch (by identity), and the size +
    time of each file the last full read opened (current.txt, APPROVED, the overlay's manifest.json and Data/, live.json).
    A changed file or switch gives a new key, so the tag is still "read at every call" in effect, at ~5 stats a call
    instead of ~23 file operations, two 87 KB JSON parses and a sha256 (POE2T30754: 10-16 ms a PoB call on a loaded PC)."""
    files = tuple(_stat_sig(path) for path in _TAG_MEMO.get("files", ()))
    return _cheap_key(data10), files


def _tag_files(data10: Any) -> list[Path]:
    """The files a full rules_tag() read opens (their stats key the memo)."""
    files = [data10.OUT_DIR / "current.txt", data10.OUT_DIR / data10.APPROVAL_FILE]
    try:
        folder = data10.overlay_dir()
    except Exception:  # (a patched stand-in that raises: no memo key beyond the switches)
        folder = None
    named = [folder] if folder is not None else []
    override = os.environ.get(data10.DIR_VARIABLE, "").strip()
    if override and override.lower() != "off":
        named.append(Path(override))
    try:  # (the folder current.txt names, even before it holds a manifest: its arrival must re-read the tag)
        named.append(data10.OUT_DIR / (data10.OUT_DIR / "current.txt").read_text(encoding="utf-8").strip())
    except OSError:
        pass
    for path in named:
        files += [path / "manifest.json", path / "Data"]
    if folder is not None:
        build = (data10.manifest(folder) or {}).get("game_build") or "?"
        files.append(data10.live_json_path(build))
    return list(dict.fromkeys(files))  # (the named folder is usually the overlay itself: each path stat'ed once)


def rules_tag() -> str:
    """(PERF185) _rules_tag(), memoized on _tag_key(): the same answer, read again whenever a switch, a patched function or
    one of the files it reads changes. (U252; E0, 25 Dec: under POE2_TREE too; before, it was read in full every call there:
    82 to 90% of a real-PoB test worker's time with the live tree on, 148.6 -> 41.9 s on the same two tests side by side,
    POE2T38816 / 38817.) The tree's own stamp is still asked on every call (tree10 keeps it for the process).
    (PBEXPORT11, MECHR49's profile POE2T35370: _tag_key's ~5 stats + 2 marker reads on EVERY call were ~16 s of a ~42 s
    finalize) Over the real data folder the files are checked at most every TAG_RECHECK_SECONDS; the switches and the
    patched functions are still compared on every call, so those move the tag at once. A new approval, current.txt or
    overlay the manager writes is seen within the window; a stand-in folder (a test's) is re-checked every call."""
    from builder.data import tree_switch
    from builder.pob import data10, tree10

    tree = (tree10.stamp() or "none") if tree_switch() is not None and rules10.on() else None
    now = time.monotonic()
    if "files" in _TAG_MEMO and _TAG_MEMO.get("tree") == tree:
        key = _TAG_MEMO.get("key")
        if (key is not None and now - _TAG_MEMO.get("checked", -1e9) < TAG_RECHECK_SECONDS and _windowed(data10)
                and key[0] == _cheap_key(data10)):
            return _TAG_MEMO["tag"]
        if key == _tag_key(data10):
            _TAG_MEMO["checked"] = now
            return _TAG_MEMO["tag"]
    _TAG_MEMO.clear()
    _TAG_MEMO["files"] = _tag_files(data10)
    key = _tag_key(data10)  # (stats taken BEFORE the read: a file changed meanwhile gives a stale key, so a re-read)
    _TAG_MEMO["tag"] = _rules_tag()
    _TAG_MEMO["key"] = key
    _TAG_MEMO["tree"] = tree
    _TAG_MEMO["checked"] = now
    return _TAG_MEMO["tag"]


def _rules_tag() -> str:
    """(R10 REL1) The rules in force, as the fingerprint's suffix: "r10" (the 1.0 rules, the default) or "r05".
    (GGG1) Under the 1.0 rules with POE2_TREE unset or 1.0 a new engine's builds are on PoB tree 1_0 (builder/pob/tree10.py):
    "r10t10-" and a stamp of that tree file, so its answers are never replayed for a 0_5 engine, or after the tree is
    rebuilt.
    (PBEXPORT1) With PoB data regenerated from the 1.0 files in force (builder/pob/data10.py: POE2_POB_DATA=1.0),
    "-d10-" and the overlay's stamp follow, so those answers are never replayed for an engine on PoB's own data."""
    if not rules10.on():
        return "r05"
    from builder.data import tree_switch  # (GGG2; AUDIT76 A67-124: the ONE reader of POE2_TREE)
    from builder.pob import data10

    # (PBEXPORT1) engines started with PoB data regenerated from the 1.0 files: "-d10-" and the overlay's stamp
    data = data10.tag()  # (PBEXPORT8) = ("-d10-" + stamp()) if active() else "", the overlay resolved once
    if tree_switch() is None:
        return "r10" + data
    from builder.pob import tree10

    stamp = tree10.stamp() or "none"
    return "r10t10-" + stamp + data


def fingerprint(pob_dir: Path = POB_DIR) -> str:
    """Hash of everything on disk that decides PoB's answer to a call (see the module's head), then "-" and the rules
    in force (rules_tag(): read at every call, never cached, since a test may switch them)."""
    return f"{_disk_fingerprint(pob_dir)}-{rules_tag()}"


def _disk_fingerprint(pob_dir: Path = POB_DIR) -> str:
    global _fingerprint
    if _fingerprint is not None and pob_dir == POB_DIR:
        return _fingerprint
    digest = hashlib.sha256()
    for path in (ENGINE_DIR / "bridge.lua", ENGINE_DIR / "bootstrap.lua", Path(__file__).with_name("engine.py"),
                 Path(__file__).with_name("lua.py")):
        digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    try:
        head = subprocess.run(["git", "-C", str(pob_dir), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        head = ""
    digest.update(b"pob " + head.encode() + b"\0")
    for part in ("src", "runtime"):
        base = pob_dir / part
        rows = []
        for folder, _, files in os.walk(base):
            for name in files:
                stat = os.stat(os.path.join(folder, name))
                rows.append(f"{os.path.relpath(os.path.join(folder, name), base)}|{stat.st_size}|{stat.st_mtime_ns}")
        digest.update("\n".join(sorted(rows)).encode("utf-8", "surrogateescape") + b"\0")
    digest.update(b"CI=" + os.environ.get("CI", "").encode() + b"\0")  # bootstrap.lua hands it to PoB
    # answers recorded under one collector pause are never replayed under another; the pause in force is part of the
    # fingerprint (unset = the default, so unset and POE2_LUA_GC_PAUSE=200 share their recordings)
    digest.update(b"GC_PAUSE=" + str(gc_pause()).encode() + b"\0")
    # the recording file's own layout (PERF25: format 2, each answer once, read line by line): a file of another format
    # sits under another fingerprint, so it is never read, and the first save deletes it
    digest.update(b"FORMAT=" + str(FORMAT).encode() + b"\0")
    value = digest.hexdigest()[:20]
    if pob_dir == POB_DIR:
        _fingerprint = value
    return value


def difference(stored: Any, real: Any, path: str = "answer") -> str:
    """Where two answers first differ, in words (for ReplayMismatch: PERF1's first mismatch gave no way to tell a
    reordered list from a changed number)."""
    if isinstance(stored, dict) and isinstance(real, dict):
        if stored.keys() != real.keys():
            return f"{path}: keys differ (only recorded: {sorted(stored.keys() - real.keys())[:5]}, only real: {sorted(real.keys() - stored.keys())[:5]})"
        if list(stored) != list(real) and all(stored[key] == real[key] for key in stored):
            return f"{path}: the same keys and values, the keys in another order"
        for key in stored:
            if stored[key] != real[key]:
                return difference(stored[key], real[key], f"{path}.{key}")
    if isinstance(stored, list) and isinstance(real, list):
        if len(stored) != len(real):
            return f"{path}: {len(stored)} items recorded, {len(real)} real"
        texts = [sorted(json.dumps(item, sort_keys=True) for item in side) for side in (stored, real)]
        if texts[0] == texts[1]:
            first = next(index for index, (a, b) in enumerate(zip(stored, real)) if a != b)
            return f"{path}: the same {len(stored)} items in another order (first at [{first}]: {json.dumps(stored[first])[:160]} recorded, {json.dumps(real[first])[:160]} real)"
        for index, (a, b) in enumerate(zip(stored, real)):
            if a != b:
                return difference(a, b, f"{path}[{index}]")
    if isinstance(stored, str) and isinstance(real, str) and "\n" in stored and "\n" in real:
        # a long text (exportXml's XML): its first 200 characters are the same in both and say nothing
        ours, theirs = stored.split("\n"), real.split("\n")
        if sorted(ours) == sorted(theirs):
            first = next(index for index, (a, b) in enumerate(zip(ours, theirs)) if a != b)
            return (f"{path}: the same {len(ours)} lines in another order (first at line {first + 1}: "
                    f"{ours[first].strip()[:160]!r} recorded, {theirs[first].strip()[:160]!r} real)")
        for index, (a, b) in enumerate(zip(ours, theirs)):
            if a != b:
                return f"{path}: line {index + 1} of {len(ours)} / {len(theirs)}: {a.strip()[:200]!r} recorded, {b.strip()[:200]!r} real"
        return f"{path}: {len(ours)} lines recorded, {len(theirs)} real"
    return f"{path}: {json.dumps(stored)[:200]} recorded, {json.dumps(real)[:200]} real"


def unordered(value: Any) -> str:
    """The value as text with every list's items sorted: equal for two answers that differ in order alone."""
    if isinstance(value, dict):
        return "{" + ",".join(f"{json.dumps(key)}:{unordered(value[key])}" for key in sorted(value)) + "}"
    if isinstance(value, list):
        return "[" + ",".join(sorted(unordered(item) for item in value)) + "]"
    return json.dumps(value)


# Answers PoB builds by walking a text-keyed table, whose order LuaJIT picks anew in every process (PERF2, 12 Nov
# 2026: PoB's LuaJIT 2.1 seeds its string hash per state; scratch/perf2/order.py, three processes, three orders of the
# same 17 slot names). Only what is proven both ways is listed: bridge.sourceLines fills `lines` inside
# `pairs(build.itemsTab.slots)` (engine/bridge.lua 3107-3112), and two real-PoB runs of test_engine_items.py with
# the same calls gave 38 sourceLines answers that differed, every one the same lines in another order (POE2T2607).
# Any other difference, in this answer or another, is still a ReplayMismatch.
# bridge.unsupportedInBuild fills `lines` the same way (`pairs(build.spec.allocNodes)` then
# `pairs(build.itemsTab.slots)`, engine/bridge.lua 3437-3458): two processes gave the same lines in another order for 99
# of 120 builds (PERF6, POE2T2621) and for 11 of 13 (PERF7, POE2T2635 / 2636), and never another line or value.
ORDER_FREE = {"call:sourceLines": ("ok", "lines"), "call:unsupportedInBuild": ("ok", "lines")}

# auditCoverage's answer (PERF20 / PERF21) is compared with every list in it sorted, at any depth. bridge.auditCoverage
# fills "affixes" inside `pairs(build.data.itemMods)` / `pairs(mods)`, text-keyed tables (PERF20 read that loop), so
# two Lua states list the same entries in another order; "uniques", "skills" and lists inside a skill's entry move
# the same way (seen, below; their loops not read). Seen: the real suite under POE2_CALCS_PASS=check (POE2T2808 and POE2T2860,
# test_engine_item_lines: "affixes: the same 10938 items in another order") and two untouched PoBs in one process
# (POE2T2861: "affixes" and "uniques" the same items in another order, "skills" in another order with lists inside
# its entries too; POE2T2862: equal once every list is sorted). The call is the coverage audit's alone
# (builder/data/__init__.py coverage()); its readers loop over the lists (builder/ledger), so their order can move
# the order of the audit's own lists and no build's number. A changed, missing or added entry is still a mismatch.
ORDER_FREE_DEEP = {"call:auditCoverage"}


def _lists_sorted(value: Any) -> Any:
    """`value` with every list in it sorted (by its items' JSON), at any depth."""
    if isinstance(value, dict):
        return {key: _lists_sorted(item) for key, item in value.items()}
    if isinstance(value, list):
        return sorted((_lists_sorted(item) for item in value), key=lambda item: json.dumps(item, sort_keys=True))
    return value


# exportXml's answer is one text, the build's XML, and PoB writes some of its lines by walking a text-keyed table, so
# those lines come out in another order in another process, as above. Listed here: what was SEEN to move between two
# real processes and whose writer and reader were read in PoB's source; any other line that differs or moves is still
# a ReplayMismatch (the message names the line, so the next kind can be judged the same way).
# - "{base:" lines, an item's alternative bases: written in `pairs(self.baseLines)`, a table keyed by base name
#   (Classes/Item.lua 2034 and 2064; the prefix at 1993-1995). Seen: PERF6's order probe (POE2T2621: 120 builds'
#   exportXml from two processes, 38 differ, every differing line a "{base:" line; scratch/perf16/xmlrule.py) and
#   PERF16's POE2T2765 / 2766 (10 of 12 exports).
# - "<StatSetIndex " lines, the stat set chosen per granted effect of a gem: written in `pairs(gemInstance.statSet)`,
#   keyed by the effect's id (Classes/SkillsTab.lua 527-531), read back into the same keyed table (370-371). Seen:
#   POE2T2765 / 2766 (an Explosive Transmutation build: "TriggeredExplosiveTransmutationExplosionPlayer" and
#   "ExplosiveTransmutationPlayer" swapped), which is what MECHB23's suite hit (POE2T1096: 11 ReplayMismatches on
#   call:exportXml, two of them the Explosive Transmutation tests).
# - "<StatSetCalcsIndex " lines: the same loop over the twin table `gemInstance.statSetCalcs` (SkillsTab.lua 532-536,
#   read back at 372-373). Not yet seen to move on its own (UNVERIFIED): listed because it is the same code on the
#   same keys, two lines below.
# A base line that carries only a variant / version / group tag, and the "<MinionSkillIndexLookup" elements
# (SkillsTab.lua 537 on), are written by loops of the same kind; none has been seen to move, so none is let through.
TABLE_ORDER_LINES = ("{base:", "<StatSetIndex ", "<StatSetCalcsIndex ")


def table_order_free(xml: str) -> str:
    """The build's XML with each run of consecutive lines of one TABLE_ORDER_LINES kind sorted: equal for two exports
    that differ only in the order PoB walked those tables."""
    out: list[str] = []
    run: list[str] = []
    kind = None
    for line in xml.split("\n"):
        start = line.lstrip()
        now = next((prefix for prefix in TABLE_ORDER_LINES if start.startswith(prefix)), None)
        if now != kind:
            out.extend(sorted(run))
            run = []
            kind = now
        (out if now is None else run).append(line)
    out.extend(sorted(run))
    return "\n".join(out)


def _same_export(stored: Any, real: Any) -> bool:
    a, b = (side.get("ok") if isinstance(side, dict) else None for side in (stored, real))
    if not (isinstance(stored, dict) and isinstance(real, dict) and stored.keys() == real.keys() == {"ok"}
            and isinstance(a, dict) and isinstance(b, dict) and isinstance(a.get("xml"), str) and isinstance(b.get("xml"), str)):
        return False
    if {k: v for k, v in a.items() if k != "xml"} != {k: v for k, v in b.items() if k != "xml"}:
        return False
    return table_order_free(a["xml"]) == table_order_free(b["xml"])


def same_answer(kind: str, stored: Any, real: Any) -> bool:
    """Is the recorded answer one the real PoB could give now: equal, or (ORDER_FREE) equal but for one list's order."""
    if stored == real:
        return True
    if kind == "call:exportXml":
        return _same_export(stored, real)
    if kind in ORDER_FREE_DEEP:
        return _lists_sorted(stored) == _lists_sorted(real)
    path = ORDER_FREE.get(kind)
    if path is None:
        return False
    a, b = stored, real
    for key in path[:-1]:
        if not (isinstance(a, dict) and isinstance(b, dict) and key in a and key in b):
            return False
        if {k: v for k, v in a.items() if k != key} != {k: v for k, v in b.items() if k != key}:
            return False
        a, b = a[key], b[key]
    last = path[-1]
    if not (isinstance(a, dict) and isinstance(b, dict) and isinstance(a.get(last), list) and isinstance(b.get(last), list)):
        return False
    if {k: v for k, v in a.items() if k != last} != {k: v for k, v in b.items() if k != last}:
        return False
    return sorted(json.dumps(item, sort_keys=True) for item in a[last]) == sorted(json.dumps(item, sort_keys=True) for item in b[last])


def _key_order_free(arguments: str) -> str:
    """A call's arguments with every object's keys sorted, for the chain only (the real PoB still gets the caller's
    own bytes). Our Python sends the same setConfig vars in another key order from run to run (POE2T2607: call 533
    of test_engine_items.py, {"parryActive", "conditionEnemyIgnited"} one run and reversed the next), which made
    every later answer on that engine unreplayable. Key order can't change what the bridge reads from an object;
    it can change the order PoB walks the table made from it, which is the per-process variation above."""
    return json.dumps(json.loads(arguments), sort_keys=True)


trace: Callable[[str, str, str], None] | None = None  # tests/conftest.py's POE2_REPLAY_TRACE: every call, its arguments, its answer


def _strip_timings(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _strip_timings(item) for key, item in value.items() if key not in TIMING_KEYS}
    if isinstance(value, list):
        return [_strip_timings(item) for item in value]
    return value


class Store:
    """One file of recorded answers (chain hash -> answer), for one test module, under one fingerprint.

    Each distinct answer is held and written once (PERF25, 18 Nov 2026). test_engine_models' recording held 476,282
    histories but only 10,029 distinct answers: 963 MB of JSON text for 51 MB of answers (the 21.4 MB file in
    C:/PROJECTS/PoE2 Builder's ad928e5e folder). Read as one JSON object it took 2.94 GB at its peak and kept 0.99 GB,
    which left Lua too little in a 4 GB test place (MECHC38's POE2T3697 MemoryError, SEARCH28's POE2T4283 "not enough
    memory"). The file (format 2, zstd) is one line per history, read in pieces, never whole:
        <chain hash> TAB <the answer as a JSON string>   an answer not seen before in the file (it gets the next number)
        <chain hash> TAB <number>                        the same answer as that numbered line
    `load=False` (a real-PoB run, POE2_REAL_POB=1): no stored answer is read, so the file isn't opened; such a run
    writes a fresh file of exactly the answers it got, and only when every test of the module ran (save(only_used)):
    a part run can't add to a file it never read, so it leaves the file as it was."""

    def __init__(self, name: str, folder: Path | None = None, load: bool = True) -> None:
        self.root = folder or RECORDINGS
        self.folder = self.root / fingerprint()
        self.path = self.folder / f"{name}.answers.zst"
        self.entries: dict[str, str] = {}
        self._shared: dict[str, str] = {}  # answer text -> the one copy every history with that answer points to
        self.used: set[str] = set()
        self.dirty = False
        self.loaded = load
        self.hits = self.recorded = self.boots = 0
        if load and self.path.exists():
            try:
                self._read()
            except (OSError, ValueError, IndexError, UnicodeDecodeError, zstandard.ZstdError):
                self.entries, self._shared = {}, {}  # unreadable: as good as absent, the real PoB answers and it's written again

    def _read(self) -> None:
        answers: list[str] = []
        rest = b""
        with open(self.path, "rb") as raw, zstandard.ZstdDecompressor().stream_reader(raw) as reader:
            while True:
                piece = reader.read(1 << 22)
                lines = (rest + piece).split(b"\n")
                rest = lines.pop()
                for line in lines:
                    chain, tab, value = line.decode("ascii").partition("\t")
                    if not tab:
                        raise ValueError(f"{self.path}: a line without a tab")
                    if value.startswith('"'):
                        answer = json.loads(value)
                        answer = self._shared.setdefault(answer, answer)
                        answers.append(answer)
                    else:
                        answer = answers[int(value)]
                    self.entries[chain] = answer
                if not piece:
                    break
        if rest:
            raise ValueError(f"{self.path}: cut off in a line")

    def get(self, chain: str) -> str | None:
        answer = self.entries.get(chain)
        if memory_error(answer):  # (GEM38: as good as absent, so the real PoB answers and overwrites it)
            return None
        if answer is not None:
            self.used.add(chain)
        return answer

    def put(self, chain: str, answer: str) -> None:
        self.used.add(chain)
        if self.entries.get(chain) != answer:
            self.entries[chain] = self._shared.setdefault(answer, answer)
            self.dirty = True

    def drop(self) -> None:
        """Let every answer go (the module is over); a later engine under the same name reads the file again."""
        self.entries, self._shared, self.used = {}, {}, set()

    def save(self, only_used: bool = False) -> None:
        """Write the file if anything changed. only_used (every test of the module ran): drop answers no call asked
        for, so histories that can't recur (a timed search's) don't pile up. A store that never read its file
        (load=False) writes only a whole run's answers, or a file where there was none."""
        if not self.loaded and not only_used and self.path.exists():
            return
        if only_used and len(self.used) != len(self.entries):
            self.entries = {chain: answer for chain, answer in self.entries.items() if chain in self.used}
            self.dirty = True
        if not self.dirty:
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        for other in self.root.iterdir():
            # another DISK fingerprint's answers: stale for good (the other rules' folder of the same code is kept)
            if other.is_dir() and other != self.folder and other.name.partition("-")[0] != self.folder.name.partition("-")[0]:
                for file in other.glob("*.zst*"):
                    file.unlink(missing_ok=True)
                try:
                    other.rmdir()
                except OSError:
                    pass
        temporary = self.path.with_suffix(f".zst.{os.getpid()}.tmp")
        # Written line by line (PERF6: one json.dumps of everything held more copies of the answers while compressing)
        number: dict[str, int] = {}
        with open(temporary, "wb") as raw, zstandard.ZstdCompressor(level=6).stream_writer(raw) as out:
            for chain, answer in self.entries.items():
                seen = number.get(answer)
                if seen is None:
                    number[answer] = len(number)
                    value = json.dumps(answer)  # ASCII, its newlines escaped: one line
                else:
                    value = str(seen)
                out.write(chain.encode("ascii") + b"\t" + value.encode("ascii") + b"\n")
        os.replace(temporary, self.path)
        self.dirty = False


class _Lua:
    """engine.lua.run(...) for the few tests that reach into Lua directly: recorded like any call."""

    def __init__(self, owner: ReplayEngine) -> None:
        self._owner = owner

    def run(self, code: str, chunk_name: str, *args: str | bytes) -> list[bytes]:
        texts = [arg.decode("utf-8") if isinstance(arg, bytes) else arg for arg in args]
        return self._owner._do("lua.run", json.dumps([code, chunk_name, *texts]))


@contextmanager
def _rules_as(on: bool) -> Iterator[None]:
    """POE2_RULES set so rules10.on() == `on` for the block (left alone when it already is)."""
    if rules10.on() == on:
        yield
        return
    before = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = "1.0" if on else "0.5"
    try:
        yield
    finally:
        if before is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = before


class ReplayEngine:
    """Stands in for PobEngine: the same call / lua.run / log_tail, answered from the store where it holds the
    engine's exact history, by the real PoB otherwise (and always when `live_only`)."""

    def __init__(self, store: Store, boot: Callable[[], PobEngine] = PobEngine, live_only: bool = False) -> None:
        self._store, self._boot, self._live_only = store, boot, live_only
        self._chain = hashlib.sha256(b"PobEngine()").hexdigest()
        self._log: list[tuple[str, str, str, bool] | None] = []  # every call so far: (kind, argument JSON, its chain hash, rules10.on() then); None once the real engine ran it
        self._engine: PobEngine | None = None
        self._synced = 0  # how many of _log the real engine has run
        self._closed = False
        self._parked: list[tuple] = []  # fork(): the shared history set aside meanwhile
        self._tainted = False  # (GEM38) the real engine ran out of memory in a call: nothing it says after is recorded
        self.boot_seconds = 0.0
        self.lua = _Lua(self)
        os.chdir(POB_DIR.resolve() / "src")  # as PobEngine does: a test finds the same working directory either way
        if live_only:
            self._real()  # at once, as PobEngine() does: a boot that fails, fails where it always did

    # -- the PobEngine interface ------------------------------------------------------------
    def call(self, method: str, **args: Any) -> Any:
        return self._do("call:" + method, json.dumps(args))

    def log_tail(self, lines: int = 30) -> str:
        return self._engine.log_tail(lines) if self._engine else ""

    def close(self) -> None:
        self._closed = True
        while self._engine or self._parked:
            if self._engine:
                self._engine.close()
            self._engine = self._parked.pop()[2] if self._parked else None

    def fork(self, live: bool = False) -> None:
        """Until join(): behave as a newly booted engine (its own history, its own real PoB if it needs one). For a
        test whose calls differ run to run (a search cut off by the clock) on an engine other tests share: without
        this, no test after it on that engine could ever replay, their history never being the same twice.
        `live`: every answer until join() comes from the real PoB, booted here and now, as under POE2_REAL_POB=1
        (PERF8: such a test's calls can't replay anyway, and booting the real PoB at its first unrecorded call put
        the ~5 s boot and the catch-up inside the test's own timed step, PERF7's POE2T2643)."""
        self._parked.append((self._chain, self._log, self._engine, self._synced, self._live_only, self._tainted))
        self._chain, self._log, self._engine, self._synced = hashlib.sha256(b"PobEngine()").hexdigest(), [], None, 0
        self._tainted = False
        self._live_only = self._live_only or live
        if self._live_only:
            self._real()

    def join(self) -> None:
        """End fork(): close its real engine and go back to the history before it."""
        if self._engine:
            self._engine.close()
        self._chain, self._log, self._engine, self._synced, self._live_only, self._tainted = self._parked.pop()

    # -- record / replay --------------------------------------------------------------------
    def _do(self, kind: str, arguments: str) -> Any:
        if self._closed:
            raise PobError(f"{kind}: this engine was closed when its test or fixture ended")
        rules = rules10.on()  # (R10 REL1: the same calls under the other rules are another history)
        self._chain = hashlib.sha256(f"{self._chain}\0{kind}\0{rules_tag()}\0{_key_order_free(arguments)}".encode("utf-8")).hexdigest()
        self._log.append((kind, arguments, self._chain, rules))
        answer = None if self._live_only else self._store.get(self._chain)
        if answer is None:
            answer = self._catch_up()
        else:
            self._store.hits += 1
        if trace is not None:
            trace(kind, arguments, answer)
        return self._decode(answer)

    def _real(self) -> PobEngine:
        if self._engine is None:
            self._engine = self._boot()
            self.boot_seconds = self._engine.boot_seconds
            self._store.boots += 1
        return self._engine

    def _catch_up(self) -> str:
        """Run on the real PoB every call it hasn't seen, in order; returns the last one's answer. A call with a
        stored answer must get the same one again; the others are recorded."""
        engine = self._real()
        answer = ""
        while self._synced < len(self._log):
            kind, arguments, chain, rules = self._log[self._synced]
            # The real engine has this call now and nothing reads it again: let its arguments go (whole builds' XML,
            # tens of thousands of calls on a module's shared engine, were kept for the engine's life before; PERF6)
            self._log[self._synced] = None
            self._synced += 1
            try:
                with _rules_as(rules):  # (R10 REL1) each call runs under the rules it was made under
                    answer = self._ask(engine, kind, arguments)
            except MemoryError:
                self._tainted = True
                raise
            if memory_error(answer):  # (GEM38: to the test, never to the recording)
                self._tainted = True
                self._decode(answer)
            if self._tainted:  # (the call that failed may have left PoB part-way: its later answers can't be trusted)
                self._store.get(chain)  # (a good stored answer for this history stays in the file)
                continue
            stored = None if self._live_only else self._store.entries.get(chain)
            if memory_error(stored):
                stored = None
            self._store.put(chain, answer)
            if stored is None:
                self._store.recorded += 1
            elif not same_answer(kind, _strip_timings(json.loads(stored)), _strip_timings(json.loads(answer))):
                raise ReplayMismatch(
                    f"PoB's recorded answer to {kind} (call {self._synced} on this engine) differs from the real PoB's now, "
                    "with the same history and the same engine files: the recording was stale or PoB isn't deterministic "
                    "here. Tests that ran before this may have passed on old answers: rerun with POE2_REAL_POB=1. "
                    + difference(_strip_timings(json.loads(stored)), _strip_timings(json.loads(answer))))
        return answer

    @staticmethod
    def _ask(engine: PobEngine, kind: str, arguments: str) -> str:
        """The real answer, as the JSON text the store keeps (an error is an answer too: PoB keeps its state after one)."""
        try:
            if kind == "lua.run":
                code, chunk_name, *args = json.loads(arguments)
                results = engine.lua.run(code, chunk_name, *args)
                return json.dumps({"lua": [base64.b64encode(item).decode("ascii") for item in results]})
            return json.dumps({"ok": engine.call(kind.partition(":")[2], **json.loads(arguments))})
        except PobError as error:
            return json.dumps({"PobError": str(error)})
        except LuaError as error:
            return json.dumps({"LuaError": str(error)})

    @staticmethod
    def _decode(answer: str) -> Any:
        value = json.loads(answer)  # a fresh object each time: a test may change what it gets
        if "ok" in value:
            return value["ok"]
        if "lua" in value:
            return [base64.b64decode(item) for item in value["lua"]]
        if "PobError" in value:
            raise PobError(value["PobError"])
        raise LuaError(value["LuaError"])


def summary(stores: list[Store]) -> str:
    hits, recorded, boots = (sum(getattr(store, name) for store in stores) for name in ("hits", "recorded", "boots"))
    mode = "POE2_REAL_POB=1, every answer from the real PoB" if real_pob() else "replay"
    return f"PoB engines ({mode}): {hits} answers replayed, {recorded} recorded, {boots} real engine(s) booted in this process"
