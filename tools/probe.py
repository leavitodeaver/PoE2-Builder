r"""Run a read-only probe through the standing probe server, or through a normal queue booking when the server can't
take it (PERF22, 24-25 Nov 2026). The answer is the same either way: the server runs the very command, in a fresh
process, from the same folder, with your POE2_* / PYTHON* / UV_* settings (tools/probe_server.py).

Command line (from your own folder; the same words as a normal probe booking):
    python tools/probe.py POE2T<n> <minutes> "<lane>: <what>" -- uv run python -X utf8 scratch/<job>/probe.py <args>
prints the probe's output and exits with its exit code. POE2T<n> is used only if the probe falls back to a booking.

From Python:
    sys.path.insert(0, "tools"); from probe import probe
    result = probe(["uv", "run", "python", "-X", "utf8", "scratch/x/probe.py", "18"], job="POE2T6599", minutes=12,
                   what="MECH-A: Maim probe")
    result.code, result.output, result.via   ("server standing-1234" or "booking POE2T6599")

Falls back to a normal booking (`tools/pc_queue.py run <job> test <minutes> ...`) when: no server is up; the server is
stopping; it is busy: its waiting probes are expected to take longer than PoE2's waiting queue runs (PERF27;
BUSY_WAITING = 6 only when the queue's line can't be read) (the client says which of these it was); `gate=True` /
--gate (a probe that needs 8 GB or 6 engines); the server stopped the probe (it ended, or the probe passed 2 GB or its
own running minutes); or the probe ran short of the server's engines or memory (PoolFull / MemoryError, the server's 4 GB and 6 slots being shared by 2 probes). A probe already
running when a hold starts is paused with the server and goes on after it, as a booked run would: the client waits
however long the hold lasts and never books it meanwhile (PERF23; a paused probe's minutes don't run). A probe that
finds the server HELD (a measuring window, MEASURING.lock, HOLD_poe2, the user in VR) waits there too, since the queue
would hold it as well (PERF27): it is booked normally only if the server stops or ends, or the hold passes
HOLD_GIVE_UP_SECONDS (90 min) while the probe is still unclaimed.

NEVER TWICE (PERF23): once the server has taken the probe, this client books the queue only after the server's answer
says it ended the probe, or once the server's PROCESS that took it is gone (checked GONE_SECONDS apart; its job object
ends the probe with it). A heartbeat file it can't read, a stale heartbeat or a hold is never taken for an ended server
(before PERF23 one failed read did that: POE2T9501, POE2T9604 were booked while the server still ran them). If a server
lives but overruns its own stop, the client CANCELS the probe there (SPOOL\cancel\<id>) and books only after the
server confirms.

SMALL TARGETED TEST RUNS go the same way (the user, 25 Nov ~01:18):
    python tools/probe.py POE2T<n> <minutes> "<LANE>: <JOB> targeted" -- uv run python -m pytest -q -p no:cacheprovider <files>
    python tools/probe.py POE2T<n> <minutes> "<LANE>: <JOB> targeted" --tests <files> [--replay]    (the same, real PoB by default)
A test run qualifies when it names test files (not a folder), says 10 minutes or less, isn't run with -n, its files
took 10 minutes or less in the last serial suite (tests/suite_durations.json), test_engine_models.py isn't among them,
and its label doesn't say gate / train / calibration / suite part: otherwise it is booked normally, with the reason.
On the server it is stopped and booked normally if it passes 2 GB or its own minutes. Its junit XML is written next
to its log (the client prints the path); its exit code is the client's.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

sys.dont_write_bytecode = True
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import probe_server as ps  # noqa: E402


@dataclass
class Result:
    code: int | None
    output: str
    via: str
    waited: float = 0.0
    ran: float = 0.0
    junit: str | None = None  # a test run's junit XML (on the server: SPOOL\out\<id>.xml)
    peak_mb: float = 0.0


def _say(text: str) -> None:
    print(f"probe: {text}", file=sys.stderr, flush=True)


def _write(text: str) -> None:
    """(UI10; the manager 11 Dec 09:15) Echo a probe's output. A stdout redirected to a file on Windows is cp1252: a
    probe printing '\u2264' crashed the CLIENT here (UnicodeEncodeError) while its probe ran on and ended fine. A
    character the stream can't hold is replaced, never fatal."""
    try:
        sys.stdout.write(text)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        sys.stdout.write(text.encode(encoding, errors="replace").decode(encoding, errors="replace"))
    sys.stdout.flush()


def _utf8_streams() -> None:
    """(UI10) The command line writes UTF-8 (a probe's answer as it is), unknown characters replaced."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):  # not a text stream that can switch: _write still copes
            pass


def _forwarded() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k.upper().startswith(ps.FORWARDED)}


# (PERF27, 4 Dec 2026) WHEN A BUSY SERVER IS STILL SOONER THAN THE QUEUE. Until PERF27 the client booked the queue once
# BUSY_WAITING (6) probes waited on the server, and said "no probe server is taking probes now" for a busy, a held and an
# absent server alike (MECH133, 4 Dec 05:42 / 06:30, read it as "down"; its four probes then waited ~3.5 h in a ~35-deep
# queue). Measured (scratch\perf27\waits.py over the server's out\*.json answers and the queue's run_record.jsonl,
# 2-4 Dec): a probe that found 6-8 waiting started after a median 46 min (p90 60); a PoE2 queue run that found 21-35
# waiting started after a median 4.0 h, 36-60 waiting 8.8 h. So the client now compares EXPECTED waits: the server's
# waiting probes x SERVER_MINUTES_PER_WAITING against PoE2's waiting queue runs x QUEUE_MINUTES_PER_WAITING, and goes
# where it is sooner. Both are medians of (wait / runs ahead) over the 2 days to 4 Dec 21:30 (server 8.5, p75 13.5;
# queue 10.8, p75 16.0; over 7 days 3.9 and 7.8): MEASURED, MEDIUM (load changes them; rerun waits.py to refresh).
SERVER_MINUTES_PER_WAITING = 8.5
QUEUE_MINUTES_PER_WAITING = 10.8
BUSY_WAITING = 6  # only when the queue's line can't be read: at this many waiting, a booking was taken to be sooner
QUEUE_LINE = Path(r"C:\PROJECTS\PCQueue\pc_queue.json")


def _queue_waiting(line: Path | None = None) -> int | None:
    """PoE2 runs waiting in the shared queue now (booked, not started), or None if its line can't be read."""
    import json

    try:
        entries = json.loads(Path(line or QUEUE_LINE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(entries, list):
        return None
    return sum(1 for e in entries if isinstance(e, dict) and e.get("project") == "poe2" and not e.get("started"))


# (PERF27, the manager's OK 4 Dec 23:07) A HELD SERVER STILL TAKES THE PROBE. A hold (measuring window, MEASURING.lock,
# HOLD_poe2, the user's game / SteamVR) holds PoE2's queue runs too, so a probe booked during one waits for the same hold
# AND then the queue's line. Measured (scratch\perf27\holds.py / holds.txt, the server's server.log, 28 Nov - 4 Dec):
# 102 holds in 7 days, median 13.4 min, p90 29.1, longest 67.6; of 15 queue bookings made during a hold whose label also
# ran on the server, 13 would have started sooner waiting on the server (median 106 min saved, 33.4 h in all; the other
# two lost 0.2 h). So a held server counts as taking probes in the expected-wait comparison (the hold is common to
# both sides), and a waiting probe is not taken back for a hold; only a server that is stopping, gone or whose heartbeat
# stays stale / unreadable sends it to the queue. HOLD_GIVE_UP_SECONDS is the backstop for a hold that never lifts.
HOLD_GIVE_UP_SECONDS = 90 * 60  # above the longest hold seen in 7 days (67.6 min)

# (PERF28, 5 Dec) A LATE HEARTBEAT IS NOT A STOPPED SERVER. ps.servers() calls a server 'stuck' when its heartbeat is over
# STALE_SECONDS (20 s) old while its PROCESS lives (a dead process is 'gone'). The server runs Below Normal, and with the
# PC at 95-97 % CPU (measured 5 Dec 14:03, GetSystemTimes every 2 s) its heartbeat thread starves: a heartbeat 7.4 s late
# at 14:01:51 (scratch/perf28/beatwatch.py in the main folder), and at 13:52:10-15 six waiting probes of five lanes
# (MECHD15, COVU1 x2, MECHC93, PERF28 x2) were all taken back at once and booked the queue (a ~5 h line) while the
# server lived and went on accepting (a stale heartbeat is the likely cause: not caught in the act, the watch began
# after it); caught at 14:04:06 (24.1 s late: MECHC93 x2, PERF28 x2 booked) and 14:20:22 (21.3 s: MECHB108 x2,
# MECHC93 x2, GEM66 booked, while two clients with this change kept theirs). Before this, two 0.5 s polls of 'stuck' took
# a probe back. Now a stuck server whose process lives keeps its waiting probes (it claims them once its loop runs again)
# and still takes new ones; STUCK_GIVE_UP_SECONDS is the backstop for a server that hangs for good. 'draining' and
# 'gone' book at once as before (a late heartbeat whose server last wrote 'draining' stays draining: written_state);
# the run-twice guard is unchanged.
STUCK_GIVE_UP_SECONDS = 10 * 60

# (PERF30, 6 Dec) A HELD SERVER IS POLLED SLOWLY. While every server that would take this probe is held (a measuring window,
# MEASURING.lock: the manager measured 6 Dec 01:43 that the probe clients used 0.44 CPU s in 10 s all through a Beastking
# measure, polling the spool every 0.5 s), the client looks every HELD_POLL_SECONDS instead: nothing it could do changes
# while the hold lasts (a held server claims nothing; a claimed probe is paused). It goes back to 0.5 s at the first poll
# that finds the hold lifted, so a claim, an answer or a take-back is at most HELD_POLL_SECONDS later than before, and
# only right at the end of a hold. GONE_SECONDS, the hold backstop and the run-twice guard are unchanged (all are times
# since a first sighting, not poll counts; `not_taking` counts polls only while no server takes probes, never while held).
HELD_POLL_SECONDS = 5.0


def _taking(state: str) -> bool:
    """A server state in which a request left in its inbox will be claimed: accepting now, held (claimed in asked
    order once the hold lifts: tools/probe_server.py _claim / serve), or stuck (a late heartbeat, its process alive:
    claimed once its loop runs again; PERF28)."""
    return state == "accepting" or state.startswith("held") or state == "stuck"


def _state(beat: dict) -> str:
    """A heartbeat's state for taking probes: ps.servers()'s, except that a late heartbeat ('stuck') whose server last
    wrote a state that takes no probes ('draining') stays that state (PERF28)."""
    state = str(beat.get("state", ""))
    written = str(beat.get("written_state") or "")
    if state == "stuck" and written and not _taking(written):
        return written
    return state


def _server_choice(spool: Path, minutes: float, line: Path | None = None) -> tuple[str | None, str]:
    """(the server's job, note) when a server takes probes (accepting, or held: see HOLD_GIVE_UP_SECONDS) and is expected
    to start this one no later than a booking would; the note is "" or says the server is held and the probe waits
    there. Else (None, why, in words: busy with its counts, stopping, stopping too soon, or none running)."""
    beats = ps.servers(spool)
    if not beats or all(b.get("state") == "gone" for b in beats):
        return None, "no probe server is running"
    queue = _queue_waiting(line)
    why = []
    for beat in beats:
        state = _state(beat)
        if not _taking(state):
            why.append({"draining": "the probe server is stopping (draining)",
                        "gone": "a probe server has ended",
                        "stuck": "the probe server's heartbeat is stale",
                        "unreadable": "the probe server's heartbeat can't be read"}.get(state, f"the probe server is {state}"))
            continue
        waiting = int(beat.get("waiting", 0))
        # (PERF27, 5 Dec) the 8.5 was measured with 2 runs at once; a server running more drains its line faster
        at_once = max(1, int(beat.get("jobs_at_once") or 2))
        expected = waiting * SERVER_MINUTES_PER_WAITING * 2 / at_once
        if queue is None:
            sooner = waiting < BUSY_WAITING
            versus = f"the queue's line can't be read; {BUSY_WAITING} waiting is the limit then"
        else:
            sooner = expected <= queue * QUEUE_MINUTES_PER_WAITING
            versus = f"the queue looks sooner: {queue} PoE2 run(s) waiting there, about {queue * QUEUE_MINUTES_PER_WAITING:.0f} min"
        if not sooner:
            why.append(f"the probe server is busy ({waiting} waiting, about {expected:.0f} min) and {versus}")
            continue
        stop_at = beat.get("stop_at")
        if stop_at is not None and float(stop_at) - ps._now() <= (expected + minutes) * 60 + 60:
            why.append(f"the probe server stops in {(float(stop_at) - ps._now()) / 60:.0f} min: too soon for "
                       f"{waiting} waiting and this probe's {minutes:g} min")
            continue
        if state.startswith("held"):
            return beat["job"], (f"the probe server is {state}: waiting there, as the queue would hold the probe too "
                                  f"({waiting} waiting before it)")
        if state == "stuck":  # (PERF28) a late heartbeat, its process alive (STUCK_GIVE_UP_SECONDS)
            return beat["job"], (f"the probe server's heartbeat is late ({ps._now() - float(beat.get('beat', 0)):.0f} s; "
                                  f"its process lives): waiting there ({waiting} waiting before it)")
        return beat["job"], ""
    return None, "; ".join(why) or "no probe server is accepting probes"


def _server_can_take(spool: Path, minutes: float, line: Path | None = None) -> str | None:
    """A server taking probes (accepting or held; not stopping, not slower than the queue), with time left for the probe, else None."""
    return _server_choice(spool, minutes, line)[0]


# (PERF26) "stopped: past" covers the server's memory stop and its time stop for a probe or a test run ("stopped: past
# the probe's own minutes on the server ..."); before PERF26 a probe's time stop said "the probe's own minutes ran out",
# which no prefix here matched, so that probe's work was lost. "stopped: the probe's own" keeps an older server's text
# booked normally too.
FALLBACK_ERRORS = ("stopped: the server", "stopped: paused", "stopped: past", "stopped: the probe's own", "could not start",
                   "refused", "cancelled by its client")
GONE_SECONDS = 4.0  # (PERF23) the server's process found ended, and still ended this long after: it is gone
OVERDUE_SECONDS = 300.0  # running (not paused) past the server's own stop by this much with no answer: cancel it there
FALLBACK_OUTPUT = ("PoolFull", "MemoryError", "not enough memory")  # the server's 4 GB / 6 slots, shared by 2 probes


def _cancel(spool: Path, rid: str) -> None:
    """Ask the server to stop (or never start) this probe; it answers "cancelled by its client" (PERF23)."""
    try:
        (spool / "cancel").mkdir(parents=True, exist_ok=True)
        (spool / "cancel" / rid).write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
    except OSError:
        pass


QUEUE_FALLBACK_MINUTES = 35   # (the queue's POE2_PLAIN_RUN_MAX: a plain PoE2 test may book 35 minutes since 28 Nov 12:34)


def _booking(argv: list[str], job: str, minutes: int, what: str, gate: bool, cwd: Path) -> Result:
    if os.environ.get("POE2_PROBE_NO_BOOKING"):  # (the server's own tests: never a real booking)
        return Result(None, "", "booking refused (POE2_PROBE_NO_BOOKING)")
    # (QSOLVE1, 29 Nov: a probe's minutes are sized for the probe server, an idle engine. In the queue the run shares the PC and
    # is stopped at twice its booked minutes plus 3 of running time, so the same small booking stopped working runs: POE2T6111 at
    # 82 % of its tests, POE2T6121 twice. A booking is only a ceiling (the run frees its place when it ends), so the fall-back
    # books the queue's plain-test ceiling.)
    booked = max(int(minutes), QUEUE_FALLBACK_MINUTES)
    command = [sys.executable, str(cwd / "tools" / "pc_queue.py"), "run", job, "test", str(booked), f"PoE2 {what}"]
    if gate:
        command.append("--gate")
    command += ["--no-gpu", "--", *argv]
    started = time.time()
    out = subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                         stdin=subprocess.DEVNULL, creationflags=ps.NO_WINDOW)
    return Result(out.returncode, out.stdout + out.stderr, f"booking {job}", ran=time.time() - started)


def probe(argv: list[str], job: str, minutes: int = 12, what: str = "probe", gate: bool = False,
          cwd: str | Path | None = None, spool: Path | None = None, echo: bool = False) -> Result:
    cwd = Path(cwd or os.getcwd()).resolve()
    spool = Path(spool or ps.SPOOL)
    try:  # (PERF26, MECHC87's find) a relative program would run from the SERVER's folder (main's .venv): make it absolute
        argv = [ps.program_in(cwd, argv[0]), *argv[1:]] if argv else list(argv)
    except ps.ProgramNotFound as error:
        _say(f"not sent: {error}")
        return Result(2, f"probe: not sent: {error}\n", "refused: program not found")
    if gate:
        return _booking(argv, job, minutes, what, gate, cwd)
    refused = ps.qualifies(list(argv), float(minutes), what, str(cwd))
    if refused:
        _say(f"not for the probe server: {refused}: booking it normally")
        return _booking(argv, job, minutes, what, gate, cwd)
    server, why = _server_choice(spool, minutes)
    if server is None:
        _say(f"not sent to the probe server: {why}: booking it normally")
        return _booking(argv, job, minutes, what, gate, cwd)
    if why:
        _say(why)
    rid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
    asked = time.time()
    request = {"id": rid, "argv": list(argv), "cwd": str(cwd), "env": _forwarded(), "minutes": minutes,
               "label": what, "asked": asked, "fallback_job": job}
    ps._write_json(spool / "inbox" / f"{rid}.json", request)
    answer_path, log_path = spool / "out" / f"{rid}.json", spool / "out" / f"{rid}.log"
    watched = {int(b["pid"]) for b in ps.servers(spool) if b.get("state") not in ("gone", "unreadable") and b.get("pid")}
    said: set[str] = set()
    not_taking = 0  # polls in a row on which no readable server was accepting or held (an unclaimed probe)
    held_since: float | None = None  # (PERF27) when this unclaimed probe first found every taking server held
    stuck_since: float | None = None  # (PERF28) when it first found no server accepting or held, only stuck ones
    gone_since: float | None = None
    holder: int | None = None
    cancelled = False
    shown = 0

    def say_once(key: str, text: str) -> None:
        if key not in said:
            said.add(key)
            _say(text)

    while True:
        answer = ps._read_json(answer_path)
        if echo and log_path.exists():
            text = log_path.read_text(encoding="utf-8", errors="replace")
            _write(text[shown:])
            shown = len(text)
        if answer:
            break
        beats = ps.servers(spool)
        mine = None
        for beat in beats:
            for job_info in beat.get("running") or []:
                if job_info.get("id") == rid:
                    holder, mine = int(beat["pid"]), {**job_info, "state": beat.get("state", "")}
        if (spool / "inbox" / f"{rid}.json").exists():  # not claimed yet
            readable = [b for b in beats if b.get("state") != "unreadable"]
            taking = any(_taking(_state(b)) for b in readable)  # (PERF27) a hold is not "not taking"
            not_taking = 0 if taking or len(readable) < len(beats) else not_taking + 1
            accepting = any(b.get("state") == "accepting" for b in readable)
            held = any(_state(b).startswith("held") for b in readable) and not accepting
            stuck = taking and not accepting and not held  # (PERF28) only late heartbeats, their processes alive
            held_since = (held_since or time.time()) if held else None
            stuck_since = (stuck_since or time.time()) if stuck else None
            give_up = held_since is not None and time.time() - held_since >= HOLD_GIVE_UP_SECONDS
            stuck_out = stuck_since is not None and time.time() - stuck_since >= STUCK_GIVE_UP_SECONDS
            if stuck:
                say_once("stuck", "the probe server's heartbeat is late (its process lives; the PC is busy): "
                                  "the probe waits there")
            if not_taking >= 2 or give_up or stuck_out:  # (PERF23) two polls in a row, every heartbeat read
                if give_up:
                    why = (f"held for {(time.time() - held_since) / 60:.0f} min, past this client's "
                           f"{HOLD_GIVE_UP_SECONDS / 60:.0f}-minute backstop")
                elif stuck_out:
                    why = (f"its heartbeat stale for {(time.time() - stuck_since) / 60:.0f} min, past this client's "
                           f"{STUCK_GIVE_UP_SECONDS / 60:.0f}-minute backstop")
                else:
                    why = "stopping or gone"
                try:  # the run-twice guard (PERF23, unchanged): booked only if THIS client removes the request
                    os.remove(spool / "inbox" / f"{rid}.json")  # take it back (a server may just have claimed it)
                except OSError:
                    time.sleep(0.5)
                    continue
                _say(f"the probe server can't start it now ({why}): booking it normally")
                return _booking(argv, job, minutes, what, gate, cwd)
            time.sleep(HELD_POLL_SECONDS if held else 0.5)  # (PERF30) a held server: a look every few seconds
            continue
        claimed = ps._read_json(spool / "claimed" / f"{rid}.json") or {}
        if claimed.get("claimed_by"):
            holder = int(claimed["claimed_by"])
        pids = {holder} if holder else watched
        if pids and not any(ps._alive(pid) for pid in pids):  # the holding server's PROCESS, never its heartbeat file
            gone_since = gone_since or time.time()
            if time.time() - gone_since >= GONE_SECONDS and not answer_path.exists():
                _cancel(spool, rid)  # (its job ended the probe with it; the cancel keeps any later server off it)
                _say("the probe server ended while running this probe (its process is gone): booking it normally")
                return _booking(argv, job, minutes, what, gate, cwd)
        else:
            gone_since = None
        if mine and mine["state"].startswith("held"):
            say_once("held", f"the probe server is {mine['state']}: this probe is paused, as a booking would be; "
                             "waiting for it (never booked meanwhile)")
        elif any(b.get("state") == "stuck" and int(b.get("pid", 0)) in pids for b in beats):
            say_once("stuck", "the probe server's heartbeat is stale but its process lives: still waiting for this probe")
        if mine and not mine.get("held") and not cancelled and mine.get("minutes") is not None:
            ran = time.time() - float(mine["since"]) - float(mine.get("paused_s") or 0)
            if ran > float(mine["minutes"]) * 60 * ps.SERVER_SLOWDOWN + OVERDUE_SECONDS:
                _cancel(spool, rid)
                cancelled = True
                _say("the probe is past the server's own stop and still running: cancelled it there; booking it normally "
                     "once the server confirms")
        time.sleep(HELD_POLL_SECONDS if mine and mine["state"].startswith("held") else 0.5)  # (PERF30) paused by a hold: slowly
    output = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    if echo:
        _write(output[shown:])
    if answer.get("error", "").startswith(FALLBACK_ERRORS):
        _say(f"{answer['error']}: booking it normally")
        return _booking(argv, job, minutes, what, gate, cwd)
    if answer.get("code") not in (0, None) and any(word in output for word in FALLBACK_OUTPUT):
        _say("the probe ran short of the server's engines or memory: booking it normally")
        return _booking(argv, job, minutes, what, gate, cwd)
    if answer.get("error"):
        output += f"\nprobe: {answer['error']}\n"
    return Result(answer.get("code"), output, f"server {answer.get('server')}",
                  waited=float(answer.get("started", asked)) - asked, ran=float(answer.get("ended", 0)) - float(answer.get("started", 0)),
                  junit=answer.get("junit"), peak_mb=float(answer.get("peak_mb") or 0))


def main(argv: list[str]) -> int:
    _utf8_streams()
    if ("--" not in argv and "--tests" not in argv) or len(argv) < 4:
        print(__doc__)
        return 2
    at = argv.index("--") if "--" in argv else len(argv)
    head, command = argv[:at], argv[at + 1:]
    if "--tests" in head:  # the shortcut: python tools/probe.py POE2T<n> <minutes> "<what>" --tests <files> [--replay]
        at = head.index("--tests")
        files = [a for a in head[at + 1:] if a != "--replay"]
        os.environ.pop("POE2_REPLAY_POB" if "--replay" not in head else "POE2_REAL_POB", None)
        os.environ["POE2_REPLAY_POB" if "--replay" in head else "POE2_REAL_POB"] = "1"
        command = ["uv", "run", "python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=line", "-rfE", *files]
        head = head[:at]
    gate = "--gate" in head
    head = [a for a in head if a not in ("--gate", "--no-gpu")]
    job, minutes, what = head[0], int(head[1]), head[2]
    result = probe(command, job=job, minutes=minutes, what=what, gate=gate, echo=True)
    if result.via.startswith("booking"):
        _write(result.output)
    _say(f"answered by {result.via}" + (f" (waited {result.waited:.0f} s, ran {result.ran:.0f} s, peak {result.peak_mb:.0f} MB)"
                                         if result.via.startswith("server") else ""))
    if result.junit:
        _say(f"junit: {result.junit}")
    return result.code if isinstance(result.code, int) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
