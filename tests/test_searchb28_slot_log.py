"""SEARCHB28: the gear round's diagnostic slot log (POE2_SEARCH_SLOT_LOG, never read by the search): every gear round
writes one JSON line with the time it was given and each slot's visit or skip. Off: no file and no extra clock read.
Pure: no PoB."""
import json
from types import SimpleNamespace

from builder.search import gear


def fake_gear():
    build = SimpleNamespace(locked_slots=set(), equipped={}, score=1.0, phase="gear")
    return SimpleNamespace(
        build=build, slots=["Helmet", "Gloves"], resume=None, rare_tried=set(), _anoint_screen=None, fill_granted=None,
        sync_flasks=lambda: None, assumption_trials=lambda d: False, character_rune_round=lambda d: False, squire_gear_round=lambda d, first=False: False,
        update_lambda=lambda: None, charges=SimpleNamespace(charm_limit=0))


def clean(monkeypatch):
    for switch in (gear.SWITCH_RESIST_SWAP, gear.SWITCH_QUICK_FILL, gear.SWITCH_PURITY, gear.SWITCH_ROUND_SHARE,
                   gear.SWITCH_ROUND_LOG, gear.SWITCH_SLOT_ORDER, gear.SWITCH_FLASK_RESERVE):
        monkeypatch.delenv(switch, raising=False)


def test_off_no_file_and_the_same_clock_reads(monkeypatch, tmp_path):
    clean(monkeypatch)
    monkeypatch.delenv(gear.SWITCH_SLOT_LOG, raising=False)
    reads = []
    monkeypatch.setattr(gear.clock, "now", lambda: reads.append(1) or 200.0)
    g = fake_gear()
    gear.Gear.gear_round(g, 100.0)
    assert g.resume == "Helmet" and not list(tmp_path.iterdir())
    off_reads = len(reads)
    monkeypatch.setenv(gear.SWITCH_SLOT_LOG, str(tmp_path / "slots.jsonl"))
    reads.clear()
    gear.Gear.gear_round(fake_gear(), 100.0)
    assert len(reads) > off_reads  # (on: the log's own reads come on top; off: none of them)


def test_on_a_cut_round_logs_its_skipped_slots(monkeypatch, tmp_path):
    clean(monkeypatch)
    log = tmp_path / "slots.jsonl"
    monkeypatch.setenv(gear.SWITCH_SLOT_LOG, str(log))
    monkeypatch.setattr(gear.clock, "now", lambda: 200.0)
    g = fake_gear()
    gear.Gear.gear_round(g, 100.0)
    row = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
    assert row["full"] and row["whole"] and row["given"] == -100.0 and row["phase"] == "gear"
    assert row["slots"] == [["Helmet", "skipped"], ["Gloves", "skipped"]] and row["resume_next"] == "Helmet"


def test_late_fill_logs_its_window_and_order(monkeypatch, tmp_path):
    clean(monkeypatch)
    log = tmp_path / "slots.jsonl"
    monkeypatch.setenv(gear.SWITCH_SLOT_LOG, str(log))
    # (TRAIN179, with finalize-1: FINALIZE3's in_time reading is the second clock read; FINALIZE5's late_fill is the
    # hard-stopped wrapper of _late_fill, whose log this checks)
    times = iter([0.0, 0.5, 1.0, 1.0, 5.0, 50.0, 50.0, 50.0, 50.0])
    monkeypatch.setattr(gear.clock, "now", lambda: next(times))
    monkeypatch.setattr(gear.unfinished, "note", lambda *a, **k: None)
    g = SimpleNamespace(build=SimpleNamespace(score=1.0, equipped={}, snapshot=lambda: {}),
                        late_slots=lambda flasks=False: ["Amulet", "Belt"], late_order=lambda slots, until=None: list(slots))
    fill = getattr(gear.Gear, "_late_fill", gear.Gear.late_fill)  # (FINALIZE: late_fill wraps _late_fill in its hard stop)
    assert fill(g, 30.0) == []
    row = json.loads(log.read_text(encoding="utf-8").splitlines()[0])
    assert row["late_fill"] and row["given"] == 30.0 and row["weigh"] == 1.0 and row["order"] >= 4.0  # (t179 reads the clock more)
    assert row["slots"] == ["Amulet", "Belt"]
