"""PERF193: our own Python made cheaper with the same answers (no PoB): each shortcut held against the way it was done before."""
import random
import re

import pytest
import yaml

from builder import ledger
from builder.pob import data10, replay
from builder.search import boss_hits, fight_ramp


def walked(times, t):
    """fight_ramp._landed as it was: the walk along the whole list."""
    if t <= 0 or not times:
        return 0.0
    prev_t, prev_k = 0.0, 0.0
    for k, when in enumerate(times, start=1):
        if t <= when:
            span = when - prev_t
            line = prev_k + (t - prev_t) / span if span > 0 else float(k)
            return max(0.0, line - 0.5)
        prev_t, prev_k = when, float(k)
    if len(times) >= 2:
        last = times[-1] - times[-2]
        return max(0.0, len(times) + (t - times[-1]) / last - 0.5) if last > 0 else float(len(times))
    return float(len(times))


def test_a_use_is_found_by_halving_as_the_walk_found_it():
    rng = random.Random(193)
    seen = 0
    for _ in range(300):
        times, at = [], rng.choice([-0.6, 0.0, 0.3])
        for _ in range(rng.choice([1, 2, 3, 40])):
            at += rng.choice([0.0, 0.0, rng.random(), 2.0 * rng.random()])
            times.append(at)
        for t in [-1.0, 0.0, *times, *(x + 1e-9 for x in times), *(rng.uniform(-1.0, at + 2.0) for _ in range(20))]:
            assert fight_ramp._landed(times, t, True) == walked(times, t) == fight_ramp._landed(times, t), (times, t)
            seen += 1
    assert seen > 5000


def test_a_kill_time_is_the_same_over_a_list_in_order_and_out_of_order(monkeypatch):
    rng = random.Random(7)
    cases = []
    for _ in range(60):
        times = [k / rng.uniform(0.5, 9.0) for k in range(1, rng.choice([2, 30, 400]))]
        if rng.random() < 0.3:
            rng.shuffle(times)  # (never made by use_times: the walk then stops at the first use at or after t, in list order)
        cases.append((rng.uniform(50, 5000), rng.uniform(1, 90), times, rng.uniform(0, 5), rng.uniform(0, 5), rng.choice([0.0, 2.0]),
                      rng.uniform(0, 9)))
    now = [fight_ramp.uses_kill_time(*case) for case in cases]
    monkeypatch.setattr(fight_ramp, "_landed", lambda times, t, rising=False: walked(times, t))
    assert now == [fight_ramp.uses_kill_time(*case) for case in cases]


def test_the_fast_yaml_reader_reads_every_ledger_entry_the_same():
    if ledger.YAML_LOADER is yaml.SafeLoader:
        pytest.skip("PyYAML without libyaml: one reader")
    files = sorted(ledger.ENTRY_DIR.glob("*.yaml"))
    assert len(files) > 200
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert list(yaml.load_all(text, Loader=ledger.YAML_LOADER)) == list(yaml.safe_load_all(text)), path.name


def test_a_rolled_line_is_taken_at_both_ends():
    line = "(10-18)% increased Damage, -(3-5) to Life, (1.5-2.25) seconds"
    assert ledger.rolled_ends(line) == ("10% increased Damage, -3 to Life, 1.5 seconds", "18% increased Damage, -5 to Life, 2.25 seconds")
    assert ledger.rolled_ends("10% increased Damage") is None
    for text in (line, "Gain (4-6) Life per Enemy Hit with (-3--1) Attacks"):
        assert ledger.rolled_ends(text) == tuple(ledger.ROLLED.sub(lambda m: m.group(end), text) for end in (1, 2))


def test_a_damage_shift_is_seen_by_its_25_names():
    plain = {f"Stat{n}": n for n in range(400)}
    assert boss_hits.shift_table(plain) is None
    for source in boss_hits.TYPES:
        for dest in boss_hits.TYPES:
            name = f"DamageShift{source}To{dest}"
            table = boss_hits.shift_table({**plain, name: 30.0})
            assert table[source][dest] == 30.0
            assert all(table[s][d] == (100.0 if s == d else 0.0) for s in table for d in table[s] if (s, d) != (source, dest))
    # (the bridge writes these names and no others: bridge.setDamageShift over bridge.SHIFT_TYPES)
    lua = (ledger.ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    kinds = re.search(r"^bridge\.SHIFT_TYPES = \{([^}]*)\}", lua, re.M).group(1)
    assert set(re.findall(r'"(\w+)"', kinds)) == set(boss_hits.TYPES)


def test_the_overlay_files_are_stamped_twice_a_second_over_the_real_folder_and_every_time_over_another(monkeypatch, tmp_path):
    reads = []
    real = data10._read_stamps
    monkeypatch.setattr(data10, "_read_stamps", lambda: reads.append(1) or real())
    monkeypatch.setattr(replay, "TAG_RECHECK_SECONDS", 1e9)
    monkeypatch.setattr(data10, "_STAMPS", {})
    first = data10._file_stamps()
    assert [data10._file_stamps() for _ in range(50)] == [first] * 50 and len(reads) == 1
    monkeypatch.setenv(data10.DIR_VARIABLE, "off")  # (a changed setting is seen at once)
    assert data10._file_stamps()[2:] == (-1, "None") and len(reads) == 2
    monkeypatch.delenv(data10.DIR_VARIABLE)
    monkeypatch.setattr(replay, "TAG_RECHECK_SECONDS", 0.0)
    data10._file_stamps(), data10._file_stamps()
    assert len(reads) == 4
    monkeypatch.setattr(replay, "TAG_RECHECK_SECONDS", 1e9)
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path)  # (a stand-in folder: checked on every call)
    data10._file_stamps()
    (tmp_path / "current.txt").write_text("made", encoding="utf-8")
    assert data10._file_stamps()[3] == str(tmp_path / "made")
