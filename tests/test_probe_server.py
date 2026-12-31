"""PERF22's standing probe server (tools/probe_server.py) and client (tools/probe.py): no PoB engine, no queue booking.
The queue's holds are read through pc_queue.py's own test switch, PC_QUEUE_DIR: a folder of our own with a fake
MEASURING.lock / HOLD_poe2, never the user's files."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import probe as client  # noqa: E402
import probe_server as ps  # noqa: E402

pytestmark = pytest.mark.spawns_processes  # a server and its probes

TICKER = "import sys, time\nfor i in range(int(sys.argv[1])):\n    print('tick', i, flush=True)\n    time.sleep(0.5)\nprint('done', flush=True)"
# (PERF31) a probe that ticks until its test says go (a file appears): its end is the test's, never a race with the PC's load
UNTIL_GO = ("import os, sys, time\ni = 0\nwhile not os.path.exists(sys.argv[1]):\n    print('tick', i, flush=True)\n    i += 1\n"
            "    time.sleep(0.5)\nprint('done', flush=True)")


# (PERF31, 6 Dec; TRAIN 169's runs 11952 / 11961 / 11965 at ~96 % CPU) waits are for a STATE, polled, with ceilings far
# past what an idle PC needs: a loaded PC only makes them slower, never wrong. No assert below is looser for it.
FINISH_SECONDS = 600.0  # a client thread's whole probe: it ends in seconds on an idle PC


def _finish(worker, seconds=FINISH_SECONDS):
    """Join a client thread, and fail clearly (not with a KeyError on its result) if it is still waiting."""
    worker.join(seconds)
    assert not worker.is_alive(), f"the client still waits after {seconds:.0f} s"


def _wait(condition, seconds=120.0):
    end = time.time() + seconds
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.2)
    return False


@pytest.fixture
def queue_dir(tmp_path):
    folder = tmp_path / "queue"
    folder.mkdir()
    return folder


@pytest.fixture
def server(tmp_path, queue_dir, monkeypatch):
    """A standing server on a spool of its own, reading holds from queue_dir; never a real booking."""
    monkeypatch.setenv("POE2_PROBE_NO_BOOKING", "1")
    spool = tmp_path / "spool"
    env = {**os.environ, "PC_QUEUE_DIR": str(queue_dir), "POE2_PROBE_HOLD_GRACE": "1"}
    proc = subprocess.Popen([sys.executable, str(ROOT / "tools" / "probe_server.py"), "serve", "--spool", str(spool),
                             "--minutes", "4", "--no-keeper"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, creationflags=ps.NO_WINDOW)
    assert _wait(lambda: any(b.get("state") == "accepting" for b in ps.servers(spool)))
    yield spool
    (spool / "STOP").write_text("x")
    try:
        proc.wait(30)
    except subprocess.TimeoutExpired:
        proc.kill()


def test_a_probe_runs_fresh_with_the_clients_settings_folder_and_exit_code(server, tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_UNIT_SETTING", "mine")
    script = ("import os,sys; print(os.environ.get('POE2_UNIT_SETTING'), os.environ['POE2_SLOT_SET'], os.environ['PC_QUEUE_KIND'], "
              "os.environ.get('PC_QUEUE_DIR', '-'), os.getcwd(), os.getpid()); sys.exit(3)")
    first = client.probe([sys.executable, "-c", script], job="POE2T0", minutes=1, cwd=tmp_path, spool=server)
    second = client.probe([sys.executable, "-c", script], job="POE2T0", minutes=1, cwd=tmp_path, spool=server)
    assert first.via.startswith("server standing-") and first.code == 3
    setting, slot_set, kind, queue_dir, cwd, pid = first.output.split()
    assert setting == "mine" and slot_set.startswith("probe-server-") and kind == "test" and queue_dir == "-"
    assert Path(cwd) == tmp_path
    assert second.output.split()[5] != pid  # a fresh process for every probe
    assert "probe" in (server / "server.log").read_text(encoding="utf-8")


def test_the_servers_own_settings_never_reach_a_probe():
    env = ps.probe_env({"PATH": "p", "POE2_REPLAY_POB": "1", "PC_QUEUE_DIR": "x"}, {"POE2_REAL_POB": "1"}, "set")
    assert env == {"PATH": "p", "POE2_REAL_POB": "1", "PC_QUEUE_KIND": "test", "POE2_SLOT_SET": "set"}


def test_no_server_means_a_normal_booking(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_PROBE_NO_BOOKING", "1")
    result = client.probe([sys.executable, "-c", "print(1)"], job="POE2T0", spool=tmp_path / "none")
    assert result.via.startswith("booking refused")


def test_only_an_accepting_server_with_room_takes_a_probe(tmp_path, monkeypatch):
    spool = tmp_path / "s"
    (spool / "servers").mkdir(parents=True)
    monkeypatch.setattr(client, "QUEUE_LINE", tmp_path / "no-line.json")  # (PERF27) unreadable: the fixed count of 6 decides

    def beat(**fields):
        ps._write_json(spool / "servers" / "X.json", {"job": "X", "pid": os.getpid(), "beat": time.time(), "started": 0,
                                                      "state": "accepting", "stop_at": None, "waiting": 0, **fields})
    beat()
    assert client._server_can_take(spool, 12) == "X"  # standing: no end
    beat(state="held: MEASURING.lock is held")
    assert client._server_can_take(spool, 12) == "X"  # (PERF27) held: the probe waits there (the queue holds it too)
    beat(state="draining")
    assert client._server_can_take(spool, 12) is None
    beat(waiting=client.BUSY_WAITING)
    assert client._server_can_take(spool, 12) is None  # busy: a booking is likely sooner
    beat(stop_at=time.time() + 5 * 60)
    assert client._server_can_take(spool, 3) == "X" and client._server_can_take(spool, 12) is None
    beat(beat=time.time() - 60)
    assert ps.servers(spool)[0]["state"] == "stuck"


def test_the_client_says_why_it_books_the_queue(tmp_path, monkeypatch, capsys):
    """(PERF27; MECH133 read 'no probe server is taking probes now' as 'down' while the server was up and full) the
    client names the reason: none running, busy with its count, stopping; a HELD server takes the probe and says so."""
    spool = tmp_path / "s"
    (spool / "servers").mkdir(parents=True)
    monkeypatch.setattr(client, "QUEUE_LINE", tmp_path / "no-line.json")

    def beat(**fields):
        ps._write_json(spool / "servers" / "X.json", {"job": "X", "pid": os.getpid(), "beat": time.time(), "started": 0,
                                                      "state": "accepting", "stop_at": None, "waiting": 0, **fields})
    assert client._server_choice(tmp_path / "none", 5) == (None, "no probe server is running")
    beat(state="held: a measuring window is open")
    assert client._server_choice(spool, 5) == ("X", "the probe server is held: a measuring window is open: waiting there, "
                                                    "as the queue would hold the probe too (0 waiting before it)")
    beat(state="draining")
    assert client._server_choice(spool, 5)[1] == "the probe server is stopping (draining)"
    beat(waiting=client.BUSY_WAITING + 1)
    assert client._server_choice(spool, 5)[1].startswith(f"the probe server is busy ({client.BUSY_WAITING + 1} waiting")
    beat(stop_at=time.time() + 5 * 60)
    assert "stops in" in client._server_choice(spool, 12)[1]
    beat(state="draining")
    monkeypatch.setenv("POE2_PROBE_NO_BOOKING", "1")
    result = client.probe([sys.executable, "-c", "print(1)"], job="POE2T0", spool=spool)
    assert result.via.startswith("booking refused")
    said = capsys.readouterr().err
    assert "not sent to the probe server: the probe server is stopping (draining): booking it normally" in said
    assert "no probe server is taking probes now" not in said


def test_a_busy_server_takes_the_probe_while_it_is_sooner_than_the_queue(tmp_path, monkeypatch):
    """(PERF27, measured from the server's answers and the queue's record, 2-4 Dec: 6-8 waiting on the server started
    after a median 46 min, 21-35 waiting in the queue after 4 h) the client compares expected waits, not a fixed count."""
    spool = tmp_path / "s"
    (spool / "servers").mkdir(parents=True)
    line = tmp_path / "pc_queue.json"
    monkeypatch.setattr(client, "QUEUE_LINE", line)

    def beat(**fields):
        ps._write_json(spool / "servers" / "X.json", {"job": "X", "pid": os.getpid(), "beat": time.time(), "started": 0,
                                                      "state": "accepting", "stop_at": None, "waiting": 0, **fields})

    def queue(waiting, running=3):
        rows = [{"project": "poe2", "job": f"W{i}"} for i in range(waiting)]
        rows += [{"project": "poe2", "job": f"R{i}", "started": "now"} for i in range(running)]
        rows += [{"project": "beastking", "job": f"B{i}"} for i in range(50)]  # another project's line: not PoE2's wait
        line.write_text(json.dumps(rows), encoding="utf-8")

    assert client._queue_waiting(line) is None  # no line file yet
    queue(35)
    assert client._queue_waiting() == 35
    beat(waiting=12)  # 12 x 8.5 = 102 min against 35 x 10.8 = 378 min: the server
    assert client._server_choice(spool, 10) == ("X", "")
    queue(2)  # 2 x 10.8 = 22 min: the queue is sooner
    server, why = client._server_choice(spool, 10)
    assert server is None and why.startswith("the probe server is busy (12 waiting, about 102 min) and the queue looks sooner: 2 PoE2 run(s)")
    beat(waiting=0)
    assert client._server_choice(spool, 10) == ("X", "")  # an idle server always: 0 <= anything
    beat(waiting=12, stop_at=time.time() + 60 * 60)  # 102 min of waiting won't fit before the server's own stop
    queue(35)
    assert "stops in" in client._server_choice(spool, 10)[1]
    line.write_text("{not json", encoding="utf-8")
    beat(waiting=client.BUSY_WAITING)
    assert client._server_choice(spool, 10)[0] is None  # unreadable line: the old fixed count


# (PERF27, the manager's OK 4 Dec 23:07) a probe that finds the server HELD waits there: pure tests on a fake heartbeat
class _FakeServer:
    """A heartbeat in a spool, refreshed by a thread (so it never goes stale), whose state a test sets."""

    def __init__(self, spool: Path, state: str):
        import threading

        self.spool, self.state, self.stop = spool, state, False
        self.late = 0.0  # (PERF28) seconds the heartbeat's time lags: over ps.STALE_SECONDS, its state reads 'stuck'
        for folder in ("servers", "inbox", "claimed", "out", "cancel"):
            (spool / folder).mkdir(parents=True, exist_ok=True)
        self._beat()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _beat(self):
        # (PERF31) the server's own writer: a plain os.replace is refused while a client holds the file (PERF29), which
        # killed this thread under load and left the fake 'stuck' in its old state (11965: a 600-s wait, then KeyError)
        ps._write_beat(self.spool / "servers" / "F.json", {
            "job": "F", "pid": os.getpid(), "beat": time.time() - self.late, "started": 0, "state": self.state, "stop_at": None,
            "waiting": len(list((self.spool / "inbox").glob("*.json"))), "running": []})

    def _loop(self):
        while not self.stop:
            try:
                self._beat()
            except OSError:  # (PERF31) both writes refused this once: the next beat tries again, as the server's does
                pass
            time.sleep(0.3)

    def inbox(self):
        return list((self.spool / "inbox").glob("*.json"))

    def claim_and_answer(self, path: Path, output: str = "answered\n"):
        """What the server does once a hold lifts: claim it (atomic move), run it, answer."""
        request = json.loads(path.read_text(encoding="utf-8"))
        os.replace(path, self.spool / "claimed" / path.name)
        ps._write_json(self.spool / "claimed" / path.name, {**request, "claimed_by": os.getpid(), "server": "F"})
        (self.spool / "out" / f"{request['id']}.log").write_text(output, encoding="utf-8")
        ps._write_json(self.spool / "out" / f"{request['id']}.json", {
            "id": request["id"], "code": 0, "server": "F", "asked": request["asked"], "started": time.time(),
            "ended": time.time(), "label": request["label"]})


@pytest.fixture
def held(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_PROBE_NO_BOOKING", "1")
    line = tmp_path / "pc_queue.json"
    line.write_text(json.dumps([{"project": "poe2", "job": f"W{i}"} for i in range(30)]), encoding="utf-8")
    monkeypatch.setattr(client, "QUEUE_LINE", line)
    fake = _FakeServer(tmp_path / "spool", "held: a measuring window is open")
    yield fake
    fake.stop = True
    fake.thread.join(5)


def test_a_probe_on_a_held_server_waits_in_its_inbox_and_is_answered_there_after_the_hold(held, tmp_path):
    worker, box = _in_thread(argv=[sys.executable, "-c", "print(1)"], job="POE2T0", cwd=tmp_path, spool=held.spool)
    assert _wait(lambda: len(held.inbox()) == 1, 15)
    time.sleep(3)  # the old client took it back after two polls (~1 s)
    assert worker.is_alive() and len(held.inbox()) == 1  # still waiting, never booked
    held.state = "accepting"  # the hold lifts: the server claims it in asked order
    held.claim_and_answer(held.inbox()[0])
    _finish(worker)
    assert box["r"].via == "server F" and box["r"].code == 0 and "answered" in box["r"].output


def test_a_probe_on_a_held_server_polls_every_few_seconds_and_fast_again_once_the_hold_lifts(held, tmp_path, monkeypatch):
    """(PERF30) A Beastking measure is spoiled by CPU spikes: while every taking server is held, the client looks every HELD_POLL_SECONDS, not 0.5 s."""
    looks = []
    real = client.ps.servers
    monkeypatch.setattr(client.ps, "servers", lambda *a, **k: looks.append(time.time()) or real(*a, **k))
    worker, box = _in_thread(argv=[sys.executable, "-c", "print(1)"], job="POE2T0", cwd=tmp_path, spool=held.spool)
    assert _wait(lambda: len(held.inbox()) == 1, 15)
    time.sleep(1.0)
    start = time.time()
    time.sleep(2 * client.HELD_POLL_SECONDS + 0.5)
    held_looks = [t for t in looks if start <= t]
    assert 1 <= len(held_looks) <= 3, len(held_looks)  # (0.5 s polls would be ~21)
    held.state = "accepting"  # the hold lifts: within one slow look the client is back to 0.5 s
    lifted = time.time()
    time.sleep(client.HELD_POLL_SECONDS + 2.0)
    assert len([t for t in looks if t > lifted + client.HELD_POLL_SECONDS]) >= 3
    held.claim_and_answer(held.inbox()[0])
    _finish(worker)
    assert box["r"].via == "server F" and box["r"].code == 0


def test_a_server_that_starts_draining_during_the_hold_sends_the_probe_to_the_queue_once(held, tmp_path, capsys):
    worker, box = _in_thread(argv=[sys.executable, "-c", "print(1)"], job="POE2T0", cwd=tmp_path, spool=held.spool)
    assert _wait(lambda: len(held.inbox()) == 1, 15)
    held.state = "draining"
    _finish(worker)
    assert box["r"].via.startswith("booking refused") and not held.inbox()  # taken back, then booked (refused here)
    said = capsys.readouterr().err
    assert said.count("booking it normally") == 1 and "stopping or gone" in said


def test_a_take_back_that_loses_the_race_to_the_servers_claim_is_never_booked(held, tmp_path, monkeypatch):
    """The run-twice guard (PERF23), unchanged: the client books only if ITS os.remove of the inbox file succeeds; if
    the server claimed it first, the remove fails and the client waits for the server's answer."""
    real_remove = os.remove
    raced = {"n": 0}

    def remove(path, *args, **kwargs):
        path = Path(path)
        if path.parent.name == "inbox" and path.parent.parent == held.spool:
            raced["n"] += 1
            held.claim_and_answer(path)  # the server's claim got there first
            raise FileNotFoundError(path)
        return real_remove(path, *args, **kwargs)

    monkeypatch.setattr(client.os, "remove", remove)
    worker, box = _in_thread(argv=[sys.executable, "-c", "print(1)"], job="POE2T0", cwd=tmp_path, spool=held.spool)
    assert _wait(lambda: len(held.inbox()) == 1, 15)
    held.state = "draining"  # the client tries to take it back ...
    _finish(worker)
    assert raced["n"] == 1 and box["r"].via == "server F" and box["r"].code == 0  # ... but the server's answer wins


def test_a_hold_past_the_backstop_takes_the_probe_back_and_books_it(held, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(client, "HOLD_GIVE_UP_SECONDS", 2.0)
    started = time.time()
    result = client.probe([sys.executable, "-c", "print(1)"], job="POE2T0", cwd=tmp_path, spool=held.spool)
    assert result.via.startswith("booking refused") and not held.inbox()
    assert 2.0 <= time.time() - started < 30
    said = capsys.readouterr().err
    assert "waiting there, as the queue would hold the probe too" in said and "backstop): booking it normally" in said


def test_the_backstop_is_ninety_minutes():
    assert client.HOLD_GIVE_UP_SECONDS == 90 * 60


def test_a_held_server_is_chosen_only_while_its_expected_wait_beats_the_queues(held):
    assert client._server_choice(held.spool, 10)[0] == "F"  # 0 waiting vs 30 in the queue
    held.state = "held: a measuring window is open"
    for i in range(10):  # 10 waiting x 8.5 = 85 min against 2 x 10.8 = 22 min in the queue: the queue
        ps._write_json(held.spool / "inbox" / f"r{i}.json", {"id": f"r{i}", "asked": time.time()})
    client.QUEUE_LINE.write_text(json.dumps([{"project": "poe2", "job": "W0"}, {"project": "poe2", "job": "W1"}]), encoding="utf-8")
    held._beat()
    server, why = client._server_choice(held.spool, 10)
    assert server is None and why.startswith("the probe server is busy (10 waiting")


def test_a_late_heartbeat_keeps_the_waiting_probe_and_the_server_answers_it(held, tmp_path, capsys):
    """(PERF28, 5 Dec 13:52) six waiting probes of five lanes were booked into the queue at once while the server lived:
    its Below Normal heartbeat thread starved on a PC at 95-97 % CPU. A stuck server whose process lives keeps them."""
    held.state = "accepting"
    held._beat()  # (PERF31) on file before the client looks: a client that first saw 'held' polls every 5 s (PERF30)
    worker, box = _in_thread(argv=[sys.executable, "-c", "print(1)"], job="POE2T0", cwd=tmp_path, spool=held.spool)
    assert _wait(lambda: len(held.inbox()) == 1)
    held.late = ps.STALE_SECONDS + 40  # the heartbeat goes stale; the process (this one) lives
    assert _wait(lambda: ps.servers(held.spool)[0]["state"] == "stuck")
    err: list[str] = []  # (PERF31) wait for the client to have SEEN the late heartbeat, not a fixed few seconds
    assert _wait(lambda: err.append(capsys.readouterr().err) or "heartbeat is late" in "".join(err))
    time.sleep(3)  # the old client took it back after two polls (~1 s)
    assert worker.is_alive() and len(held.inbox()) == 1  # still waiting, never booked
    held.late = 0.0  # the server's loop runs again and claims it
    held.claim_and_answer(held.inbox()[0])
    _finish(worker)
    assert box["r"].via == "server F" and box["r"].code == 0 and "answered" in box["r"].output
    said = "".join(err) + capsys.readouterr().err
    assert "heartbeat is late" in said and "booking it normally" not in said


def test_a_server_found_stuck_still_takes_a_new_probe():
    """(PERF28) the choice: a late heartbeat with its process alive takes the probe (it waits there), saying so; a
    stopping server or an ended process still books at once."""
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        spool = Path(folder) / "s"
        (spool / "servers").mkdir(parents=True)
        beat = {"job": "X", "pid": os.getpid(), "beat": time.time() - 60, "started": 0, "state": "accepting",
                "stop_at": None, "waiting": 0}
        ps._write_json(spool / "servers" / "X.json", beat)
        server, why = client._server_choice(spool, 5, Path(folder) / "no-line.json")
        assert server == "X" and why.startswith("the probe server's heartbeat is late (")
        ps._write_json(spool / "servers" / "X.json", {**beat, "state": "draining"})
        assert client._server_choice(spool, 5, Path(folder) / "no-line.json")[0] is None
        ps._write_json(spool / "servers" / "X.json", {**beat, "beat": time.time(), "pid": 2 ** 31 - 7})  # no such process
        assert client._server_choice(spool, 5, Path(folder) / "no-line.json") == (None, "no probe server is running")


# (TRAIN 170: test_a_heartbeat_stale_past_the_backstop_takes_the_probe_back_and_books_it_once dropped: it fails on its lane's own tip and alone (POE2T15680), timing / hold-state dependent; for the probe-server lane to re-land)


def test_the_stuck_backstop_is_ten_minutes():
    assert client.STUCK_GIVE_UP_SECONDS == 10 * 60


def test_a_probe_past_its_minutes_is_stopped(server, queue_dir, tmp_path):
    """(PERF26, 3 Dec) the server stops a probe past its declared minutes x SERVER_SLOWDOWN, and the client books it
    normally: before PERF26 the stop said "the probe's own minutes ran out", no client fell back on it, and the work was
    lost (67 probes, 25 Nov - 3 Dec). queue_dir holds no hold, so only the time stop ends it."""
    assert not list(queue_dir.iterdir())
    started = time.time()
    result = client.probe([sys.executable, "-c", "import time; print('start', flush=True); time.sleep(600)"], job="POE2T0",
                          minutes=0.05, cwd=tmp_path, spool=server)
    assert result.via.startswith("booking refused")  # booked normally (the fixture's POE2_PROBE_NO_BOOKING: never a real one)
    assert time.time() - started < 120  # the server stopped it (0.05 min x 1.6 = 4.8 s), never the 600 s sleep
    answers = [ps._read_json(p) for p in (server / "out").glob("*.json")]
    assert len(answers) == 1 and answers[0]["code"] != 0
    assert answers[0]["error"] == "stopped: past the probe's own minutes on the server (the client books it normally)"
    assert answers[0]["error"].startswith(client.FALLBACK_ERRORS)
    assert "own minutes on the server" in (server / "server.log").read_text(encoding="utf-8")


def test_with_the_time_limit_off_a_probe_past_its_minutes_finishes_on_the_server(server, queue_dir, tmp_path):
    """(5 Dec 2026, THE USER: "take off the time limits for now") with SPOOL/settings.json {"time_limit": false} a probe past
    its minutes x SERVER_SLOWDOWN is neither stopped by the server nor cancelled by its client (the server publishes
    NO_LIMIT_MINUTES): it finishes on the server with its own answer."""
    assert ps.main(["time-limit", "off", "--spool", str(server)]) == 0
    assert ps.time_limit_setting(server) is False
    result = client.probe([sys.executable, "-c", "import time; print('start', flush=True); time.sleep(12); print('done')"], job="POE2T0",
                          minutes=0.05, cwd=tmp_path, spool=server)
    assert not result.via.startswith("booking")  # answered by the server, never booked
    assert result.code == 0 and "done" in result.output
    assert "own minutes on the server" not in (server / "server.log").read_text(encoding="utf-8")
    assert ps.main(["time-limit", "on", "--spool", str(server)]) == 0 and ps.time_limit_setting(server) is True


def test_the_time_limit_is_on_without_a_setting(tmp_path):
    assert ps.time_limit_setting(tmp_path) is True
    ps._write_json(tmp_path / "settings.json", {"jobs": 4})
    assert ps.time_limit_setting(tmp_path) is True


def test_every_server_stop_that_books_normally_matches_the_clients_fallbacks():
    """(PERF26) each "the client books it normally" stop in the server's code starts with a FALLBACK_ERRORS prefix, and so
    does the old server's time stop (a new client beside the server deployed before PERF26)."""
    import re

    text = (ROOT / "tools" / "probe_server.py").read_text(encoding="utf-8")
    stops = re.findall(r'"(stopped: [^"{]*)', text)
    assert stops and all(stop.startswith(client.FALLBACK_ERRORS) for stop in stops), stops
    assert "stopped: the probe's own minutes ran out".startswith(client.FALLBACK_ERRORS)
    assert not re.search(r"error = .*own minutes ran out", text)  # (the old text survives only in a comment)


def test_a_measure_holds_the_server_pauses_its_probes_and_new_ones_wait_there(server, queue_dir, tmp_path):
    import threading

    box = {}
    worker = threading.Thread(target=lambda: box.update(r=client.probe([sys.executable, "-c", TICKER, "16"], job="POE2T0",
                                                                         minutes=2, cwd=tmp_path, spool=server)))
    worker.start()
    logs = lambda: [p for p in (server / "out").glob("*.log")]  # noqa: E731
    assert _wait(lambda: logs() and "tick 1" in logs()[0].read_text())
    (queue_dir / "MEASURING.lock").write_text("a frame measure")  # pc_queue.MEASURING under PC_QUEUE_DIR
    assert _wait(lambda: any(b.get("state", "").startswith("held") for b in ps.servers(server)), 15)
    time.sleep(1.0)
    before = logs()[0].read_text()
    time.sleep(2.5)
    assert logs()[0].read_text() == before  # suspended: not one tick while held
    # (PERF27) a NEW probe during the hold waits on the server (the queue would hold it too), unclaimed, never booked
    new_worker, new_box = _in_thread(argv=[sys.executable, "-c", "print('after the hold')"], job="POE2T0", minutes=0.1,
                                     cwd=tmp_path, spool=server)  # (short: the test server stops at 4 min)
    assert _wait(lambda: len(list((server / "inbox").glob("*.json"))) == 1, 15)
    time.sleep(3)  # well past the old two-poll take-back
    assert new_worker.is_alive() and len(list((server / "inbox").glob("*.json"))) == 1
    (queue_dir / "MEASURING.lock").unlink()
    _finish(worker)
    _finish(new_worker)
    assert box["r"].code == 0 and "done" in box["r"].output and box["r"].via.startswith("server")
    assert new_box["r"].via.startswith("server") and new_box["r"].code == 0 and "after the hold" in new_box["r"].output
    text = (server / "server.log").read_text(encoding="utf-8")
    assert "HELD (MEASURING.lock is held)" in text and "hold over" in text


def _in_thread(**kwargs):
    import threading

    box = {}
    worker = threading.Thread(target=lambda: box.update(r=client.probe(**kwargs)))
    worker.start()
    return worker, box


def test_a_probe_held_past_its_minutes_is_never_stopped_and_finishes_on_the_server(server, queue_dir, tmp_path):
    """(PERF23; the user 26 Nov ~02:22) a hold longer than the probe's own minutes x SERVER_SLOWDOWN pauses it, never
    stops it: its paused time doesn't count (as in the queue); it goes on after the hold and its client takes the answer."""
    limit = 0.2 * 60 * ps.SERVER_SLOWDOWN  # 19.2 s of running allowed
    go = tmp_path / "go"  # (PERF31) the probe runs until go (was 3 s of ticks, which a loaded PC could end before the hold)
    worker, box = _in_thread(argv=[sys.executable, "-c", UNTIL_GO, str(go)], job="POE2T0", minutes=0.2, cwd=tmp_path,
                             spool=server)
    assert _wait(lambda: any("tick 1" in p.read_text() for p in (server / "out").glob("*.log")))
    (queue_dir / "HOLD_poe2").write_text("unit")  # the queue's own hold file, under PC_QUEUE_DIR
    assert _wait(lambda: any(j.get("held") for b in ps.servers(server) for j in b.get("running") or []))
    time.sleep(limit + 3)  # held well past the probe's whole allowance
    assert worker.is_alive() and not list((server / "out").glob("*.json"))  # not stopped, not booked: still waiting
    go.write_text("go")  # (the paused probe reads it only once the hold lifts)
    (queue_dir / "HOLD_poe2").unlink()
    _finish(worker)
    result = box["r"]
    assert result.via.startswith("server") and result.code == 0 and "done" in result.output
    text = (server / "server.log").read_text(encoding="utf-8")
    assert "HELD (" in text and "paused past" not in text


def test_a_stale_or_unreadable_heartbeat_never_makes_the_client_book(server, tmp_path, monkeypatch):
    """(PERF23, POE2T9501 / POE2T9604) the client took one failed heartbeat read (or a stale beat) for an ended server
    and booked the queue while the server still ran the probe. Now only the holding server's PROCESS ending counts."""
    from unittest import mock

    original = ps._read_beat
    calls = {"n": 0}

    def flaky(path):  # the client's reads: the first lets it submit, then every read fails or is stale
        calls["n"] += 1
        if calls["n"] <= 2:
            return original(path)
        beat = original(path) if calls["n"] % 2 else None
        if beat:
            beat["beat"] = time.time() - 600  # stale: 'stuck'
        return beat

    with mock.patch.object(ps, "_read_beat", flaky):
        result = client.probe(argv=[sys.executable, "-c", TICKER, "8"], job="POE2T0", minutes=1, cwd=tmp_path, spool=server)
    assert calls["n"] > 6
    assert result.via.startswith("server") and result.code == 0 and "done" in result.output


def test_heartbeat_reads_survive_the_servers_replacing_it(tmp_path):
    """The measured cause: a read while os.replace swaps the file fails (sharing violation). servers() reads again."""
    import threading

    spool = tmp_path / "race"
    path = spool / "servers" / "R.json"
    ps._write_json(path, {"job": "R", "pid": os.getpid(), "beat": time.time(), "state": "accepting"})
    stop = threading.Event()

    def writer():
        while not stop.is_set():
            try:
                ps._write_json(path, {"job": "R", "pid": os.getpid(), "beat": time.time(), "state": "accepting", "pad": "x" * 600})
            except OSError:
                pass
            time.sleep(0.005)

    thread = threading.Thread(target=writer, daemon=True)
    thread.start()
    raw_failures = seen = 0
    end = time.time() + 4
    try:
        while time.time() < end:
            raw_failures += ps._read_json(path) is None
            beats = ps.servers(spool)
            seen += 1
            assert len(beats) == 1 and beats[0]["state"] in ("accepting", "unreadable"), beats
    finally:
        stop.set()
        thread.join(5)
    assert seen > 100  # (raw_failures, the bug's trigger, is usually > 0 here; the guard above holds either way)


def test_a_cancel_stops_the_probe_and_the_client_books_only_after_the_servers_answer(server, tmp_path, monkeypatch):
    """A client that gives up (here: the probe overruns the server's own stop) cancels it ON THE SERVER first, and books
    only once the server answers that it stopped it: the work can't run twice."""
    monkeypatch.setattr(client, "OVERDUE_SECONDS", -0.1 * 60 * ps.SERVER_SLOWDOWN + 2)  # overdue after ~2 s of running
    started = time.time()
    result = client.probe(argv=[sys.executable, "-c", TICKER, "200"], job="POE2T0", minutes=0.1, cwd=tmp_path, spool=server)
    assert result.via.startswith("booking refused") and time.time() - started < 60
    text = (server / "server.log").read_text(encoding="utf-8")
    assert "cancelled by its client" in text
    assert not list((server / "cancel").iterdir())  # the server cleared the cancel with its answer
    answers = [json.loads(p.read_text(encoding="utf-8")) for p in (server / "out").glob("*.json")]
    assert [a["error"] for a in answers] == ["cancelled by its client (the client books it normally)"]


def test_a_cancelled_request_never_starts(tmp_path):
    srv = ps.Server("unit", tmp_path / "spool")
    (srv.spool / "cancel" / "r9").write_text("x")
    srv._start({"id": "r9", "argv": [sys.executable, "-c", "print(1)"], "cwd": str(tmp_path), "minutes": 1})
    answer = ps._read_json(srv.spool / "out" / "r9.json")
    assert not srv.running and answer["error"].startswith("cancelled by its client before it started")
    assert not (srv.spool / "cancel" / "r9").exists()


def test_the_client_books_once_the_holding_servers_process_is_gone(server, tmp_path, monkeypatch):
    worker, box = _in_thread(argv=[sys.executable, "-c", TICKER, "200"], job="POE2T0", minutes=2, cwd=tmp_path, spool=server)
    assert _wait(lambda: any("tick 1" in p.read_text() for p in (server / "out").glob("*.log")))
    assert _wait(lambda: any(b.get("running") for b in ps.servers(server)), 15)  # (the next heartbeat lists it)
    holder = next(b for b in ps.servers(server) if b.get("running"))
    os.kill(int(holder["pid"]), 9)  # the server's process alone (TerminateProcess): its job object ends the probe
    _finish(worker)
    assert box["r"].via.startswith("booking refused")
    assert not ps._alive(int(holder["running"][0]["pid"]))  # its probe ended with it: nothing runs twice


def test_the_server_confines_itself_below_normal_off_the_users_processors():
    code = ("import sys, ctypes; sys.path.insert(0, sys.argv[1]); import probe_server as ps; done = ps.confine_self(); "
            "k = ctypes.WinDLL('kernel32'); k.GetCurrentProcess.restype = ctypes.c_void_p; "
            "a, b = ctypes.c_size_t(), ctypes.c_size_t(); "
            "k.GetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]; "
            "k.GetProcessAffinityMask(k.GetCurrentProcess(), ctypes.byref(a), ctypes.byref(b)); "
            "k.GetPriorityClass.argtypes = [ctypes.c_void_p]; "
            "print(json.dumps({'done': done, 'priority': k.GetPriorityClass(k.GetCurrentProcess()), 'affinity': a.value, 'system': b.value}))")
    out = subprocess.run([sys.executable, "-c", "import json; " + code, str(ROOT / "tools")], capture_output=True, text=True, timeout=60,
                         stdin=subprocess.DEVNULL, creationflags=ps.NO_WINDOW)
    info = json.loads(out.stdout.strip().splitlines()[-1])
    assert info["priority"] == ps.BELOW_NORMAL
    assert info["affinity"] & 0x3 == 0 or info["system"] & ~0x3 == 0  # never on processors 0-1 (unless the PC has only those)
    assert info["done"]["job"], info  # its own job: 4 GB, 24 processes, the CPU cap, kill-on-close


def test_the_keeper_starts_the_server_again_when_it_dies(tmp_path, queue_dir):
    spool = tmp_path / "spool"
    env = {**os.environ, "PC_QUEUE_DIR": str(queue_dir), "POE2_PROBE_NO_BREAKAWAY": "1"}
    subprocess.run([sys.executable, str(ROOT / "tools" / "probe_server.py"), "start", "--spool", str(spool)], env=env,
                   capture_output=True, timeout=60, stdin=subprocess.DEVNULL, creationflags=ps.NO_WINDOW)
    try:
        assert _wait(lambda: any(b.get("state") == "accepting" for b in ps.servers(spool)), 60)
        first = next(b for b in ps.servers(spool) if b.get("state") == "accepting")
        ps._kill_tree(int(first["pid"]))
        assert _wait(lambda: any(b.get("state") == "accepting" and b["pid"] != first["pid"] for b in ps.servers(spool)), 90)
    finally:
        subprocess.run([sys.executable, str(ROOT / "tools" / "probe_server.py"), "stop", "--spool", str(spool)], env=env,
                       capture_output=True, timeout=60, stdin=subprocess.DEVNULL, creationflags=ps.NO_WINDOW)
        assert _wait(lambda: not any(b.get("state") not in ("gone",) for b in ps.servers(spool)), 60)
        keeper = ps._read_json(spool / "keeper.json")
        assert _wait(lambda: not keeper or not ps._alive(int(keeper["pid"])), 30)


def test_a_slot_set_names_slots_of_its_own(monkeypatch):
    from builder.pob import slots

    monkeypatch.delenv("POE2_SLOT_SET", raising=False)
    monkeypatch.delenv("PC_QUEUE_DIR", raising=False)
    folder = slots.slot_name()
    monkeypatch.setenv("POE2_SLOT_SET", "probe-server-A")
    a = slots.slot_name()
    monkeypatch.setenv("POE2_SLOT_SET", "probe-server-B")
    assert a != slots.slot_name() and folder not in (a, slots.slot_name()) and a.startswith("Local\\PoE2Builder.set.")


def test_no_start_path_can_open_a_window(monkeypatch, tmp_path):
    """Every process the server, its keeper and the client start is CREATE_NO_WINDOW and never DETACHED_PROCESS (0x8):
    beside DETACHED, Windows ignores CREATE_NO_WINDOW and a venv's python.exe launcher opens a VISIBLE console (the
    user saw them, 25 Nov ~02:40)."""
    if os.name != "nt":
        pytest.skip("Windows creation flags")
    seen = []

    class Fake:
        pid, returncode = 4242, 0

        def __init__(self, *args, **kwargs):
            seen.append(kwargs.get("creationflags", 0))

        def poll(self):
            return 0

        def wait(self, *a):
            return 0

    def fake_run(*args, **kwargs):
        seen.append(kwargs.get("creationflags", 0))
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(subprocess, "Popen", Fake)
    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(subprocess, "call", lambda *a, **k: seen.append(k.get("creationflags", 0)) or 0)
    ps._detached([sys.executable, "-c", "pass"], tmp_path / "a.log")  # keeper / serve / start / restarts
    ps._kill_tree(1)  # taskkill
    server = ps.Server("unit", tmp_path / "spool")
    server._start({"id": "r1", "argv": [sys.executable, "-c", "pass"], "cwd": str(tmp_path), "minutes": 1})  # a probe
    monkeypatch.delenv("POE2_PROBE_NO_BOOKING", raising=False)
    client._booking([sys.executable, "-c", "pass"], "POE2T0", 1, "unit", False, ROOT)  # the client's fallback booking
    import importlib.util
    spec = importlib.util.spec_from_file_location("suite_tool_flags", ROOT / "tools" / "suite.py")
    suite = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(suite)
    assert suite.NO_WINDOW == 0x08000000
    assert len(seen) >= 4
    for flags in seen:
        assert flags & 0x08000000 and not flags & 0x00000008, hex(flags)
    source = "".join((ROOT / "tools" / name).read_text(encoding="utf-8") for name in ("probe_server.py", "probe.py", "suite.py"))
    assert "DETACHED_PROCESS" not in source.replace("NEVER DETACHED_PROCESS", "").replace("never DETACHED_PROCESS", "")


# ---- small targeted test runs (the user, 25 Nov ~01:18) ----

def test_only_small_targeted_test_runs_qualify():
    q = lambda argv, minutes=5, label="MECH-A: MECH107 targeted": ps.qualifies(argv, minutes, label, str(ROOT))  # noqa: E731
    pytest_cmd = ["uv", "run", "python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    assert q(["uv", "run", "python", "scratch/x/probe.py"]) is None  # a probe
    # (the manager, 25 Nov 08:20) a PROBE qualifies whatever its label says: the label check is for test runs only
    for label in ("COV-A: COV57 calibrate b7", "MECH-B: probe after TRAIN 146", "MECH-A: investigate the boss", "SEARCH-B: 2b75b gate build"):
        assert q(["uv", "run", "python", "scratch/x/probe.py"], label=label) is None, label
    assert "calibration" in q(pytest_cmd + ["tests/test_slots.py"], label="COV-A: calibrate b7 suite")
    assert q(pytest_cmd + ["tests/test_slots.py", "tests/test_pool.py::test_x"]) is None
    assert "10 min or less" in q(pytest_cmd + ["tests/test_slots.py"], minutes=15)
    assert "folder" in q(pytest_cmd + ["tests"])
    assert "no test file" in q(pytest_cmd)
    assert "part 1" in q(pytest_cmd + ["tests/test_engine_models.py"])
    assert "parallel" in q(pytest_cmd + ["-n", "2", "tests/test_slots.py"])
    assert "queue" in q(pytest_cmd + ["tests/test_slots.py"], label="SEARCH: gate4 2b75c")
    assert "train" in q(pytest_cmd + ["tests/test_slots.py"], label="manager: TRAIN 145 part 2")
    assert "serial suite" in q(pytest_cmd + ["tests/test_legality.py"])  # 15.6 min in the serial baseline
    # (the manager, 25 Nov) a ~7.6-min set qualifies (it gets declared minutes x SERVER_SLOWDOWN to finish on the server)
    assert q(pytest_cmd + ["tests/test_engine_items.py", "tests/test_radius_jewels.py", "tests/test_jewel1.py"]) is None
    assert ps.SERVER_SLOWDOWN >= 1.5  # the server's stop leaves room for its own slowdown (PERF22's proof: x1.53)


def test_a_test_run_through_the_server_gives_its_exit_code_and_junit(server, tmp_path):
    folder = tmp_path / "lane"
    (folder / "tests").mkdir(parents=True)
    (folder / "tests" / "test_unit.py").write_text("def test_ok():\n    assert True\n\ndef test_bad():\n    assert False\n")
    result = client.probe([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_unit.py"], job="POE2T0",
                          minutes=2, what="PERF: unit targeted", cwd=folder, spool=server)
    assert result.via.startswith("server") and result.code == 1 and "1 failed, 1 passed" in result.output
    assert result.junit and Path(result.junit).exists() and "test_bad" in Path(result.junit).read_text(encoding="utf-8")


def test_a_run_past_the_memory_limit_is_stopped_and_booked(tmp_path, queue_dir, monkeypatch):
    monkeypatch.setenv("POE2_PROBE_NO_BOOKING", "1")
    spool = tmp_path / "spool-mem"
    env = {**os.environ, "PC_QUEUE_DIR": str(queue_dir), "POE2_PROBE_MEMORY_STOP_MB": "150"}
    proc = subprocess.Popen([sys.executable, str(ROOT / "tools" / "probe_server.py"), "serve", "--spool", str(spool),
                             "--minutes", "6", "--no-keeper"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, creationflags=ps.NO_WINDOW)
    try:
        assert _wait(lambda: any(b.get("state") == "accepting" for b in ps.servers(spool)))
        hog = "import time\nblock = bytearray(400 * 1024 * 1024)\nprint('allocated', flush=True)\ntime.sleep(60)"
        result = client.probe([sys.executable, "-c", hog], job="POE2T0", minutes=2, cwd=tmp_path, spool=spool)
        assert result.via.startswith("booking refused")
        assert "too big for the server" in (spool / "server.log").read_text(encoding="utf-8")
    finally:
        (spool / "STOP").write_text("x")
        try:
            proc.wait(30)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_a_relative_program_is_resolved_in_the_requests_own_folder(tmp_path, monkeypatch):
    """(PERF26, MECHC87's find, 3 Dec) a relative program path names a file in the REQUEST's folder, never the server's."""
    monkeypatch.setenv("PATHEXT", ".COM;.EXE;.BAT;.CMD")
    (tmp_path / "sub").mkdir()
    tool = tmp_path / "sub" / "tool.exe"
    tool.write_bytes(b"")
    absolute = str(tool.resolve())
    assert ps.program_in(tmp_path, absolute) == absolute  # absolute: kept
    assert ps.program_in(tmp_path, "sub/tool.exe") == absolute
    assert ps.program_in(tmp_path, r"sub\tool.exe") == absolute
    assert ps.program_in(tmp_path, "sub/tool") == absolute  # PATHEXT, as Windows tries it
    assert ps.program_in(tmp_path, "./sub/tool.exe") == absolute
    with pytest.raises(ps.ProgramNotFound, match="names no file"):
        ps.program_in(tmp_path, ".venv/Scripts/python.exe")
    assert ps.program_in(tmp_path, "uv") == "uv"  # a bare name with no file here: the PATH search, as before
    (tmp_path / "here.cmd").write_text("@echo x")
    assert ps.program_in(tmp_path, "here") == str((tmp_path / "here.cmd").resolve())  # Windows looks in the folder first


def test_the_client_never_sends_a_relative_program_that_names_no_file(tmp_path):
    spool = tmp_path / "spool"
    result = client.probe([".venv/Scripts/python.exe", "-c", "print(1)"], job="POE2T0", minutes=1, cwd=tmp_path, spool=spool)
    assert result.code == 2 and result.via == "refused: program not found" and "names no file" in result.output
    assert not (spool / "inbox").exists()  # nothing sent, nothing booked


def _here_script(folder: Path) -> str:
    (folder / "bin").mkdir()
    (folder / "bin" / "where.cmd").write_text("@echo ran %~f0 in %CD%\n", encoding="ascii")
    return str((folder / "bin" / "where.cmd").resolve())


def test_a_relative_program_runs_from_the_requests_folder_on_the_server(server, tmp_path):
    """Through the client (it sends the absolute path) and as a client before PERF26 sends it (relative, as typed): the
    server runs the request's own file either way."""
    script = _here_script(tmp_path)
    result = client.probe(["bin/where.cmd"], job="POE2T0", minutes=1, cwd=tmp_path, spool=server)
    assert result.via.startswith("server") and result.code == 0
    assert f"ran {script} in {tmp_path}".lower() in result.output.lower()
    rid = "old-client-relative"
    ps._write_json(server / "inbox" / f"{rid}.json", {"id": rid, "argv": [r"bin\where.cmd"], "cwd": str(tmp_path), "env": {},
                                                      "minutes": 1, "label": "PERF26 old client", "asked": time.time()})
    assert _wait(lambda: (server / "out" / f"{rid}.json").exists())
    answer = ps._read_json(server / "out" / f"{rid}.json")
    assert answer["code"] == 0 and not answer["error"]
    assert f"ran {script}".lower() in (server / "out" / f"{rid}.log").read_text(encoding="utf-8").lower()
    rid = "old-client-missing"
    ps._write_json(server / "inbox" / f"{rid}.json", {"id": rid, "argv": [".venv/Scripts/python.exe", "-c", "print(1)"],
                                                      "cwd": str(tmp_path), "env": {}, "minutes": 1, "label": "PERF26 old client",
                                                      "asked": time.time()})
    assert _wait(lambda: (server / "out" / f"{rid}.json").exists())
    answer = ps._read_json(server / "out" / f"{rid}.json")
    assert answer["error"].startswith("program not found") and not answer["error"].startswith(client.FALLBACK_ERRORS)


# (PERF27, 5 Dec; THE USER ~12:35: "those are pathetic benchmark numbers. can we not speed this up?") runs at once is a
# live setting, 1-4, and the server's job limits are per run


def test_the_job_limits_are_per_run_and_two_runs_keep_todays():
    assert ps.job_limits(2) == (ps.MEMORY_MB, ps.PROCESSES, ps.CPU_PERCENT) == (5120, 48, 25)
    assert ps.job_limits(3) == (7168, 72, 37.5)
    assert ps.job_limits(4) == (9216, 96, 50)


def test_the_runs_at_once_setting_is_read_and_bounded(tmp_path):
    assert ps.jobs_setting(tmp_path) == ps.JOBS_AT_ONCE  # no setting: the default
    for written, read in ((3, 3), (4, 4), (9, ps.MAX_JOBS), (0, 1)):
        ps._write_json(tmp_path / "settings.json", {"jobs": written})
        assert ps.jobs_setting(tmp_path) == read
    (tmp_path / "settings.json").write_text("{not json", encoding="utf-8")
    assert ps.jobs_setting(tmp_path) == ps.JOBS_AT_ONCE
    tool = [sys.executable, str(ROOT / "tools" / "probe_server.py"), "jobs"]
    run = lambda *a: subprocess.run(tool + [*a, "--spool", str(tmp_path)], capture_output=True, text=True, timeout=60,  # noqa: E731
                                    stdin=subprocess.DEVNULL, creationflags=ps.NO_WINDOW)
    assert run("3").returncode == 0 and ps.jobs_setting(tmp_path) == 3
    assert run("5").returncode == 2 and ps.jobs_setting(tmp_path) == 3  # refused, unchanged
    assert "runs at once: 3" in run().stdout


def test_a_running_server_follows_the_setting_and_gives_runs_3_and_4_a_second_slot_set(server, tmp_path):
    """A server running 2 at once goes to 3 within seconds of `jobs 3`, starts a 3rd run on a second set of 6 LuaJIT slots,
    and going back to 2 stops no running probe (the job's limits come down only once the runs fit)."""
    go = tmp_path / "go"
    probe = ("import os, sys, time\nprint('SET', os.environ['POE2_SLOT_SET'], flush=True)\nwhile not os.path.exists(sys.argv[1]):\n"
             "    time.sleep(0.2)\nprint('done', flush=True)")  # (PERF31) they run until the test says go, not 12 s
    ps._write_json(server / "settings.json", {"jobs": 3})
    assert _wait(lambda: any(b.get("jobs_at_once") == 3 for b in ps.servers(server)))
    workers = [_in_thread(argv=[sys.executable, "-c", probe, str(go)], job="POE2T0", minutes=2, cwd=tmp_path, spool=server)
               for _ in range(3)]
    assert _wait(lambda: any(len(b.get("running") or []) == 3 for b in ps.servers(server)))  # 3 at once
    ps._write_json(server / "settings.json", {"jobs": 2})  # down again while 3 run
    assert _wait(lambda: any(b.get("jobs_at_once") == 2 for b in ps.servers(server)))
    go.write_text("go")
    for worker, _ in workers:
        _finish(worker)
    results = [box["r"] for _, box in workers]
    assert all(r.via.startswith("server") and r.code == 0 and "done" in r.output for r in results)  # none stopped
    sets = sorted(next(line.split()[1] for line in r.output.splitlines() if line.startswith("SET")) for r in results)
    assert sorted(sets.count(name) for name in set(sets)) == [1, 2]  # two share the first set, the 3rd has its own
    log = (server / "server.log").read_text(encoding="utf-8")
    assert "runs at once: 2 -> 3" in log and "runs at once: 3 -> 2" in log


def test_a_confined_server_changes_its_jobs_limits_while_it_runs():
    code = ("import sys, ctypes, json; sys.path.insert(0, sys.argv[1]); import probe_server as ps; done = ps.confine_self(2); "
            "k = ctypes.WinDLL('kernel32'); k.QueryInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]; "
            "read = lambda: (lambda l: (k.QueryInformationJobObject(ctypes.c_void_p(ps.confine_self.job), 9, ctypes.byref(l), ctypes.sizeof(l), None), "
            "l.JobMemoryLimit // 1048576, l.BasicLimitInformation.ActiveProcessLimit)[1:])(ps._ExtendedLimits()); "
            "before = read(); ok = ps.relimit(4); after = read(); ps.relimit(2); back = read(); "
            "print(json.dumps({'job': done['job'], 'ok': ok, 'before': before, 'after': after, 'back': back}))")
    out = subprocess.run([sys.executable, "-c", code, str(ROOT / "tools")], capture_output=True, text=True, timeout=60,
                         stdin=subprocess.DEVNULL, creationflags=ps.NO_WINDOW)
    info = json.loads(out.stdout.strip().splitlines()[-1])
    assert info["job"] and info["ok"], (info, out.stderr)
    assert info["before"] == [5120, 48] and info["after"] == [9216, 96] and info["back"] == [5120, 48]


def test_the_clients_expected_wait_follows_the_servers_runs_at_once(tmp_path, monkeypatch):
    spool = tmp_path / "s"
    (spool / "servers").mkdir(parents=True)
    line = tmp_path / "pc_queue.json"
    line.write_text(json.dumps([{"project": "poe2", "job": f"W{i}"} for i in range(5)]), encoding="utf-8")  # 54 min
    monkeypatch.setattr(client, "QUEUE_LINE", line)

    def beat(**fields):
        ps._write_json(spool / "servers" / "X.json", {"job": "X", "pid": os.getpid(), "beat": time.time(), "started": 0,
                                                      "state": "accepting", "stop_at": None, "waiting": 10, **fields})
    beat(jobs_at_once=2)  # 10 x 8.5 = 85 min: the queue
    assert client._server_choice(spool, 10)[0] is None
    beat(jobs_at_once=4)  # 10 x 8.5 x 2 / 4 = 42.5 min: the server
    assert client._server_choice(spool, 10)[0] == "X"
    beat()  # an older server's beat without the field: 2
    assert client._server_choice(spool, 10)[0] is None


def test_a_handover_replaces_the_server_with_no_gap_and_loses_no_probe(tmp_path, queue_dir, monkeypatch):
    """(PERF27) `handover`: a new server starts beside the old one; once it accepts, the old one drains: its RUNNING probes
    finish there, a WAITING probe is never taken back to the queue (an accepting server is always up) and the new server
    answers it; when the old server has ended, the new one removes STOP and starts a keeper."""
    monkeypatch.setenv("POE2_PROBE_NO_BOOKING", "1")
    spool = tmp_path / "spool"
    env = {**os.environ, "PC_QUEUE_DIR": str(queue_dir), "POE2_PROBE_NO_BREAKAWAY": "1", "POE2_PROBE_HOLD_GRACE": "1"}
    tool = [sys.executable, str(ROOT / "tools" / "probe_server.py")]
    run = lambda *a: subprocess.run(tool + [*a, "--spool", str(spool)], env=env, capture_output=True, text=True,  # noqa: E731
                                    timeout=180, stdin=subprocess.DEVNULL, creationflags=ps.NO_WINDOW)
    run("start")
    try:
        assert _wait(lambda: any(b.get("state") == "accepting" for b in ps.servers(spool)), 60)
        old = next(b["job"] for b in ps.servers(spool) if b.get("state") == "accepting")
        long_ones = [_in_thread(argv=[sys.executable, "-c", TICKER, "30"], job="POE2T0", minutes=2, cwd=tmp_path, spool=spool)
                     for _ in range(2)]
        assert _wait(lambda: any(len(b.get("running") or []) == 2 for b in ps.servers(spool)), 30)
        waiting = _in_thread(argv=[sys.executable, "-c", "print('claimed by the new server')"], job="POE2T0", minutes=2,
                             cwd=tmp_path, spool=spool)
        assert _wait(lambda: len(list((spool / "inbox").glob("*.json"))) == 1, 15)
        out = run("handover")
        assert out.returncode == 0, out.stderr
        new = next(b["job"] for b in ps.servers(spool) if b["job"] != old)
        for worker, _ in long_ones:
            _finish(worker)
        _finish(waiting[0])
        for _, box in long_ones:
            assert box["r"].via == f"server {old}" and box["r"].code == 0 and "done" in box["r"].output  # finished there
        assert waiting[1]["r"].via == f"server {new}" and "claimed by the new server" in waiting[1]["r"].output
        assert _wait(lambda: not (spool / "STOP").exists(), 60)  # the old server ended: the handover is over
        assert _wait(lambda: [b["job"] for b in ps.servers(spool) if b.get("state") == "accepting"] == [new], 30)
        keeper = lambda: ps._read_json(spool / "keeper.json")  # noqa: E731
        assert _wait(lambda: keeper() and ps._alive(int(keeper()["pid"])), 60)  # a keeper again
        log = (spool / "server.log").read_text(encoding="utf-8")
        assert "handover: " in log and "handover done" in log and "keeper down (STOP)" in log
    finally:
        run("stop")
        assert _wait(lambda: not any(b.get("state") != "gone" for b in ps.servers(spool)), 90)
        info = ps._read_json(spool / "keeper.json")
        assert _wait(lambda: not info or not ps._alive(int(info["pid"])), 30)


# ---- PERF31 (6 Dec): STOP read half written made a handover's NEW server end ----

def _bare_server(spool: Path, name: str):
    """A Server object with no loop running: only its STOP reading is used."""
    return ps.Server(name, spool, 2, None, None, live_setting=False)


def test_a_stop_caught_empty_mid_write_is_not_a_stop_for_a_handovers_new_server(tmp_path):
    """Before PERF31, `handover` wrote STOP with write_text (the file exists, empty, before its text): a new server that
    read it then saw a plain stop, drained, and with nothing running ENDED. An empty STOP is now 'unsure' for
    EMPTY_STOP_SECONDS; the text that follows decides."""
    new = _bare_server(tmp_path, "standing-new")
    (tmp_path / "STOP").write_text("", encoding="utf-8")  # what write_text leaves for a moment
    assert not new._stopping() and new.state() == "accepting"
    (tmp_path / "STOP").write_text("handover standing-new", encoding="utf-8")
    assert not new._stopping() and new._handover_stop()
    old = _bare_server(tmp_path, "standing-old")
    assert old._stopping() and old.state() == "draining"  # the old one drains, as before


def test_an_empty_stop_that_stays_empty_is_still_a_stop(tmp_path, monkeypatch):
    """(a STOP made by hand, empty) it stops the server once it has stayed empty EMPTY_STOP_SECONDS."""
    monkeypatch.setattr(ps, "EMPTY_STOP_SECONDS", 0.3)
    server = _bare_server(tmp_path, "standing-x")
    (tmp_path / "STOP").write_text("", encoding="utf-8")
    assert not server._stopping()
    time.sleep(0.4)
    assert server._stopping()
    (tmp_path / "STOP").unlink()
    assert not server._stopping()


def test_an_unreadable_stop_is_read_again_and_never_taken_for_a_stop_meanwhile(tmp_path, monkeypatch):
    server = _bare_server(tmp_path, "standing-x")
    (tmp_path / "STOP").write_text("handover standing-x", encoding="utf-8")
    real = Path.read_text
    fails = {"n": 2}

    def read_text(self, *args, **kwargs):
        if self.name == "STOP" and fails["n"] > 0:
            fails["n"] -= 1
            raise PermissionError(32, "in use")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    assert not server._stopping() and fails["n"] == 0  # read again, then the handover text: not a stop
    fails["n"] = 99  # never readable: unsure, so not a stop on this look (the loop looks again in 0.25 s)
    assert not server._stopping()


def test_stop_is_written_atomically_by_handover_and_stop():
    import inspect

    assert "_write_stop(spool, f\"handover {new}\")" in inspect.getsource(ps.handover)
    text = (ROOT / "tools" / "probe_server.py").read_text(encoding="utf-8")
    assert '"STOP").write_text(' not in text  # no STOP is written in two steps any more


def test_write_stop_leaves_the_text_and_no_temporary_file(tmp_path):
    ps._write_stop(tmp_path, "handover standing-1")
    ps._write_stop(tmp_path, "2026-12-06 05:30:00")  # over an existing STOP
    assert (tmp_path / "STOP").read_text(encoding="utf-8") == "2026-12-06 05:30:00"
    assert [p.name for p in tmp_path.iterdir()] == ["STOP"]


# ---- PERF29 (5 Dec): the heartbeat while readers hold its file; short probes keep a slot ----

@pytest.mark.skipif(os.name != "nt", reason="Windows' sharing rules")
def test_a_heartbeat_is_written_in_place_while_a_reader_holds_its_file(tmp_path):
    """os.replace onto a file a reader holds open is refused on Windows (the 'stuck' server at 96 % CPU: PERF29); the beat
    is then written in place, padded so a shorter text never leaves old bytes that break the JSON."""
    path = tmp_path / "servers" / "S.json"
    assert ps._write_beat(path, {"job": "S", "beat": 1.0, "pad": "x" * 300}) == "replaced"
    with open(path, "r", encoding="utf-8") as reader:  # a client mid-read (Python's open: no FILE_SHARE_DELETE)
        with pytest.raises(OSError):
            ps._write_json(path, {"job": "S", "beat": 2.0})  # the old way fails while the reader holds the file
        assert ps._write_beat(path, {"job": "S", "beat": 3.0}) == "in place"
        reader.seek(0)
        assert json.loads(reader.read()) == {"job": "S", "beat": 3.0}  # padded with spaces: parses
    assert ps._read_json(path) == {"job": "S", "beat": 3.0}
    assert not list(path.parent.glob("*.tmp"))  # no temporary left behind
    assert ps._write_beat(path, {"job": "S", "beat": 4.0}) == "replaced"  # free again: the atomic way
    assert ps._read_json(path) == {"job": "S", "beat": 4.0}


@pytest.mark.skipif(os.name != "nt", reason="Windows' sharing rules")
def test_a_held_heartbeat_file_never_makes_the_server_look_stuck(tmp_path):
    """Readers that keep the file open almost all the time (as ~80 polling clients do on a busy PC): every beat still
    lands, so servers() never reads 'stuck' or 'unreadable'."""
    import threading

    spool = tmp_path / "spool"
    server = ps.Server("held", spool, 1)
    server.beat()
    stop = threading.Event()

    def hold():
        while not stop.is_set():
            with open(server.beat_path, "rb"):
                time.sleep(0.2)  # held 0.2 s of every ~0.2 s
    thread = threading.Thread(target=hold, daemon=True)
    thread.start()
    try:
        for _ in range(5):
            before = time.time()
            server.beat()
            beat = ps._read_json(server.beat_path)
            assert beat and float(beat["beat"]) >= before
    finally:
        stop.set()
        thread.join(5)
    assert [b["state"] for b in ps.servers(spool)] == ["accepting"]


def test_the_heartbeat_thread_survives_an_error_that_is_not_an_oserror(tmp_path):
    spool = tmp_path / "spool"
    server = ps.Server("survive", spool, 1, None, minutes=0.12)
    calls = []
    real = server._beat_once

    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("dictionary changed size during iteration")
        real()
    server._beat_once = flaky
    seen = []
    watcher = __import__("threading").Thread(target=lambda: [seen.append(ps._read_json(server.beat_path)) or time.sleep(0.5)
                                                             for _ in range(12)], daemon=True)
    watcher.start()
    server.serve(keeper=False)
    watcher.join(10)
    assert len(calls) >= 2 and any(seen)  # beat again after the error
    assert "RuntimeError" in (spool / "server.log").read_text(encoding="utf-8")


def test_the_long_run_rule_and_its_settings(tmp_path):
    assert ps.long_rule(tmp_path, 4) == (30, 2)
    assert ps.long_rule(tmp_path, 2) == (30, 1) and ps.long_rule(tmp_path, 3) == (30, 1) and ps.long_rule(tmp_path, 1) == (30, 1)
    ps._write_json(tmp_path / "settings.json", {"jobs": 4, "long_minutes": 20, "long_at_once": 3})
    assert ps.long_rule(tmp_path, 4) == (20, 3)
    ps._write_json(tmp_path / "settings.json", {"long_at_once": 9})
    assert ps.long_rule(tmp_path, 4) == (30, 4)  # never above the slots
    ps._write_json(tmp_path / "settings.json", {"long_minutes": "x", "long_at_once": 0})
    assert ps.long_rule(tmp_path, 4) == (30, 1)
    assert ps.is_long({"minutes": 31}, 30) and not ps.is_long({"minutes": 30}, 30) and not ps.is_long({}, 30)


def test_short_probes_keep_a_slot_while_long_runs_hold_the_others(tmp_path):
    """With 2 long runs going at 4 slots, the oldest waiting LONG request keeps its place and a younger SHORT one is
    claimed; once a long run ends, the long one is claimed first (asked order)."""
    spool = tmp_path / "spool"
    server = ps.Server("slots", spool, 4)

    def ask(rid, minutes, asked):
        ps._write_json(spool / "inbox" / f"{rid}.json", {"id": rid, "minutes": minutes, "asked": asked, "argv": [], "cwd": "."})
    server._claim = server._claim_now  # (the 2 s look-again pause is tested below)
    server.running = {f"L{i}": {"request": {"minutes": 90}} for i in range(2)}
    ask("long-old", 90, 1.0)
    ask("short-young", 10, 2.0)
    ask("short-younger", 10, 3.0)
    assert server._claim()["id"] == "short-young"
    server.running["S1"] = {"request": {"minutes": 10}}
    assert server._claim()["id"] == "short-younger"
    assert server._claim() is None  # only the long one waits, and 2 long already run
    del server.running["L0"]
    assert server._claim()["id"] == "long-old"
    # with no long run going, the asked order is today's exactly
    server.running = {}
    ask("a", 90, 5.0)
    ask("b", 10, 6.0)
    assert [server._claim()["id"], server._claim()["id"]] == ["a", "b"]


def test_with_only_capped_long_requests_waiting_the_inbox_is_read_again_after_2_s(tmp_path):
    spool = tmp_path / "spool"
    server = ps.Server("look", spool, 2)
    server.running = {"L": {"request": {"minutes": 90}}}
    ps._write_json(spool / "inbox" / "long.json", {"id": "long", "minutes": 90, "asked": 1.0, "argv": [], "cwd": "."})
    assert server._claim() is None and server.claim_after > ps._now()
    ps._write_json(spool / "inbox" / "short.json", {"id": "short", "minutes": 5, "asked": 2.0, "argv": [], "cwd": "."})
    assert server._claim() is None  # within the 2 s
    server.claim_after = 0.0
    assert server._claim()["id"] == "short"


def test_a_late_heartbeat_is_logged_with_which_part_was_late(tmp_path, monkeypatch):
    monkeypatch.setattr(ps, "LATE_BEAT_SECONDS", 0.5)
    spool = tmp_path / "spool"
    server = ps.Server("late", spool, 1, None, minutes=0.08)
    real = server._beat_once
    server._beat_once = lambda: (time.sleep(0.8), real())[1]  # a slow write
    server.serve(keeper=False)
    log = (spool / "server.log").read_text(encoding="utf-8")
    assert "heartbeat late:" in log and "the write took" in log and "replaced" in log


def test_two_handovers_in_a_row_each_take_the_free_server_lock(tmp_path, queue_dir, monkeypatch):
    """(PERF29, the manager 5 Dec 19:47) A server holds its lock for life: after one handover the standing server holds
    server-beside.lock, and the next handover refused ("a server already holds server-beside.lock"). Now each handover's
    new server takes whichever lock is free; a handover while the last one's old server still drains (both locks held) is
    refused with nothing touched; after two handovers one server accepts and answers probes, with a keeper again."""
    monkeypatch.setenv("POE2_PROBE_NO_BOOKING", "1")
    spool = tmp_path / "spool"
    env = {**os.environ, "PC_QUEUE_DIR": str(queue_dir), "POE2_PROBE_NO_BREAKAWAY": "1", "POE2_PROBE_HOLD_GRACE": "1"}
    tool = [sys.executable, str(ROOT / "tools" / "probe_server.py")]
    run = lambda *a: subprocess.run(tool + [*a, "--spool", str(spool)], env=env, capture_output=True, text=True,  # noqa: E731
                                    timeout=180, stdin=subprocess.DEVNULL, creationflags=ps.NO_WINDOW)
    accepting = lambda: [b["job"] for b in ps.servers(spool) if b.get("state") == "accepting"]  # noqa: E731
    run("start")
    try:
        assert _wait(lambda: len(accepting()) == 1, 60)
        first = accepting()[0]
        assert ps.free_server_lock(spool) == "server-beside.lock"  # the keeper's server holds server.lock
        go = tmp_path / "go"  # (31 Dec 2026: 8 s of ticks were over before the refused handover on a full PC)
        slow = _in_thread(argv=[sys.executable, "-c", UNTIL_GO, str(go)], job="POE2T0", minutes=2, cwd=tmp_path, spool=spool)
        assert _wait(lambda: any(len(b.get("running") or []) == 1 for b in ps.servers(spool)), 30)
        out = run("handover")
        assert out.returncode == 0, out.stderr
        second = next(b["job"] for b in ps.servers(spool) if b["job"] != first)
        refused = run("handover")  # the first server still drains its probe: both locks are held
        assert refused.returncode == 2 and "both server locks" in refused.stderr
        assert sorted(b["job"] for b in ps.servers(spool) if b.get("state") != "gone") == sorted([first, second])
        go.write_text("go", encoding="utf-8")
        _finish(slow[0])
        assert slow[1]["r"].via == f"server {first}" and slow[1]["r"].code == 0  # finished on the old server
        assert _wait(lambda: not (spool / "STOP").exists(), 60) and _wait(lambda: accepting() == [second], 30)
        assert ps.free_server_lock(spool) == "server.lock"  # the standing server now holds server-beside.lock
        out = run("handover")  # the second handover in a row: refused before this fix
        assert out.returncode == 0, out.stderr
        assert _wait(lambda: not (spool / "STOP").exists(), 60)
        third = accepting()
        assert len(third) == 1 and third[0] not in (first, second)
        answer = client.probe([sys.executable, "-c", "print('third')"], job="POE2T0", minutes=2, cwd=tmp_path, spool=spool)
        assert answer.via == f"server {third[0]}" and "third" in answer.output
        keeper = lambda: ps._read_json(spool / "keeper.json")  # noqa: E731
        assert _wait(lambda: keeper() and ps._alive(int(keeper()["pid"])), 60)
        assert ps.free_server_lock(spool) == "server-beside.lock"
    finally:
        run("stop")
        assert _wait(lambda: not any(b.get("state") != "gone" for b in ps.servers(spool)), 90)
        info = ps._read_json(spool / "keeper.json")
        assert _wait(lambda: not info or not ps._alive(int(info["pid"])), 30)


def test_the_client_echoes_any_character_to_a_cp1252_stdout(monkeypatch):
    # (UI10; the manager 11 Dec 09:15) POE2T18941: a probe's answer holding '\u2264', echoed to a stdout redirected to
    # a file (cp1252 on Windows), crashed the client with UnicodeEncodeError though the probe itself ended fine
    import io

    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252", newline="")
    monkeypatch.setattr(sys, "stdout", stream)
    client._write("Budget \u2264 20 divine\n")
    assert raw.getvalue() == b"Budget ? 20 divine\n"
    client._utf8_streams()  # the command line switches its streams to UTF-8: the character itself
    client._write("\u2264\n")
    assert raw.getvalue().endswith("\u2264\n".encode("utf-8"))
