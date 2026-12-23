"""The engine's read cache (builder/pob/engine.py, PERF13): a repeated read is answered from PoB's last answer only
while nothing else has been called. No PoB needed: a stand-in Lua state counts the questions it gets."""

import json

import pytest

from builder.pob import engine as engine_module
from builder.pob.engine import CACHED_READS, PASSING_READS, PobError
from builder.pob.lua import LuaState


# The real class: tests/conftest.py puts its replay stand-in under builder.pob.engine.PobEngine
REAL_ENGINE = next(c for c in object.__subclasses__() if c.__module__ == "builder.pob.engine" and c.__name__ == "PobEngine")


class FakeLua:
    """Answers bridge_dispatch with {"n": <how many questions so far>, "method": ...}: a real second answer would
    differ from the first, so a cached one shows."""

    def __init__(self) -> None:
        self.calls = 0
        self.asked: list[tuple[str, str]] = []
        self.same = False  # True: the same answer every time (PoB's behaviour for a read with nothing changed)

    def call(self, function: str, method: str, text: str) -> list[bytes]:
        self.calls += 1
        self.asked.append((method, text))
        n = 0 if self.same else len(self.asked)
        return [b"true", json.dumps({"n": n, "method": method, "list": [1, 2]}).encode()]

    def run(self, code: str, name: str) -> list[bytes]:
        self.calls += 1
        return []


def make(monkeypatch, mode: str | None = None, active: str = "0"):
    monkeypatch.setenv(engine_module.READ_CACHE_ACTIVE_VARIABLE, active)  # (FASTA3: activeSkills kept only when asked)
    if mode is None:
        monkeypatch.delenv("POE2_READ_CACHE", raising=False)
    else:
        monkeypatch.setenv("POE2_READ_CACHE", mode)
    # (one fake Lua, not POE2_CALCS_PASS=check's pair of states: these tests read the fake's own counters; PERF21)
    monkeypatch.delenv(engine_module.CALCS_PASS_VARIABLE, raising=False)
    # the real class, without booting PoB
    monkeypatch.setattr(LuaState, "__init__", lambda self, runtime_dir: FakeLua.__init__(self))
    monkeypatch.setattr(LuaState, "call", FakeLua.call)
    monkeypatch.setattr(LuaState, "run", FakeLua.run)
    monkeypatch.setattr(REAL_ENGINE, "_run_file", lambda self, path, *args: None)
    monkeypatch.setattr(engine_module.slots, "take", lambda: None)
    monkeypatch.setattr(engine_module.os, "chdir", lambda path: None)
    engine = REAL_ENGINE()
    engine.lua.calls, engine.lua.asked = 0, []  # (the boot's own gc_pause chunk doesn't count below)
    return engine


def test_a_repeated_read_is_asked_once_and_each_caller_gets_its_own_copy(monkeypatch):
    engine = make(monkeypatch)
    first = engine.call("sourceLines")
    second = engine.call("sourceLines")
    assert first == second == {"n": 1, "method": "sourceLines", "list": [1, 2]}
    assert first is not second and first["list"] is not second["list"]
    first["list"].append(3)  # a caller changing its copy never reaches the next caller
    assert engine.call("sourceLines")["list"] == [1, 2]
    assert len(engine.lua.asked) == 1 and engine.read_hits == 2


def test_the_arguments_are_part_of_the_question(monkeypatch):
    engine = make(monkeypatch)
    life = engine.call("stats", fields=["Life"])
    mana = engine.call("stats", fields=["Mana"])
    assert life["n"] == 1 and mana["n"] == 2
    assert engine.call("stats", fields=["Life"]) == life and engine.call("stats", fields=["Mana"]) == mana
    assert len(engine.lua.asked) == 2


@pytest.mark.parametrize("other", ["setConfig", "equip", "nodeDeltas", "itemDeltas", "gemDeltas", "loadXml", "setGroup",
                                   "exportXml", "minionSkillHit", "noFlaskDps", "syncMonsters", "treeCheck", "anythingNotListed"])
def test_any_other_call_drops_the_answers(monkeypatch, other):
    assert other not in CACHED_READS and other not in PASSING_READS
    engine = make(monkeypatch)
    before = engine.call("groups")
    engine.call(other)
    after = engine.call("groups")
    assert before["n"] == 1 and after["n"] == 3 and engine.read_hits == 0


@pytest.mark.parametrize("passing", sorted(PASSING_READS - CACHED_READS))
def test_a_passing_read_keeps_the_answers_and_is_itself_asked_every_time(monkeypatch, passing):
    assert passing not in CACHED_READS
    engine = make(monkeypatch)
    before = engine.call("groups")
    first = engine.call(passing)
    second = engine.call(passing)
    after = engine.call("groups")
    assert before == after and before["n"] == 1 and engine.read_hits == 1
    assert (first["n"], second["n"]) == (2, 3)  # its own answer is never kept
    engine.call("equip")
    assert engine.call("groups")["n"] == 5  # a commit still drops them


def test_lua_run_between_passing_reads_drops_the_answers(monkeypatch):
    engine = make(monkeypatch)
    assert engine.call("groups")["n"] == 1
    engine.call("activeSkills")
    engine.lua.run("build.mainSocketGroup = 2", "poke")
    engine.call("activeSkills")
    assert engine.call("groups")["n"] == 4 and engine.read_hits == 0


def test_a_failed_passing_read_drops_the_answers(monkeypatch):
    engine = make(monkeypatch)
    assert engine.call("groups")["n"] == 1
    real = engine.lua.call

    def failing(*a):
        engine.lua.calls += 1
        return [b"false", b"boom"]
    engine.lua.call = failing
    with pytest.raises(PobError, match="boom"):
        engine.call("useRates")
    engine.lua.call = real
    assert engine.call("groups")["n"] == 2 and engine.read_hits == 0


def test_lua_run_directly_drops_the_answers(monkeypatch):
    engine = make(monkeypatch)
    assert engine.call("groups")["n"] == 1
    engine.lua.run("build.spec.nodes[1].alloc = true", "poke")  # (tests reach into Lua like this)
    assert engine.call("groups")["n"] == 2 and engine.read_hits == 0


def test_off_asks_every_time(monkeypatch):
    engine = make(monkeypatch, "0")
    assert [engine.call("sourceLines")["n"] for _ in range(3)] == [1, 2, 3]
    assert engine.read_hits == 0


def test_check_asks_again_and_raises_on_a_difference(monkeypatch):
    engine = make(monkeypatch, "check")
    engine.lua.same = True
    assert engine.call("groups") == engine.call("groups")
    assert len(engine.lua.asked) == 2 and engine.read_hits == 1  # answered from the cache AND asked again
    engine.lua.same = False
    with pytest.raises(PobError, match="read cache"):
        engine.call("groups")


def test_a_failed_read_is_not_kept(monkeypatch):
    engine = make(monkeypatch)
    real = engine.lua.call
    engine.lua.call = lambda *a: [b"false", b"boom"]
    with pytest.raises(PobError, match="boom"):
        engine.call("groups")
    engine.lua.call = real
    assert engine.call("groups")["method"] == "groups"


def test_a_wrong_switch_value_is_an_error(monkeypatch):
    monkeypatch.setenv("POE2_READ_CACHE", "maybe")
    with pytest.raises(PobError, match="POE2_READ_CACHE"):
        engine_module.read_cache()


def test_the_boot_collector_switch(monkeypatch):
    """POE2_BOOT_GC (PERF15): on unless 0; the wrapper keeps the engine's own pause when PoB asks for another."""
    monkeypatch.delenv(engine_module.BOOT_GC_VARIABLE, raising=False)
    assert engine_module.boot_gc() is True
    monkeypatch.setenv(engine_module.BOOT_GC_VARIABLE, "0")
    assert engine_module.boot_gc() is False
    monkeypatch.setenv(engine_module.BOOT_GC_VARIABLE, "maybe")
    with pytest.raises(PobError, match="POE2_BOOT_GC"):
        engine_module.boot_gc()
    before = engine_module.BOOT_GC_BEFORE % (200, 200)
    assert 'real("setpause", 200)' in before and "400" not in before.replace("asks for 400", "")


def test_active_skills_kept_when_switched_on(monkeypatch):
    """POE2_READ_CACHE_ACTIVE=1 (FASTA3): activeSkills is answered from the kept bytes like the CACHED_READS, still
    passes (the other kept answers survive it), and is dropped by any other call."""
    engine = make(monkeypatch, active="1")
    groups = engine.call("groups")
    first = engine.call("activeSkills")
    second = engine.call("activeSkills")
    assert first == second and first is not second and first["n"] == 2
    assert engine.call("groups") == groups and engine.read_hits == 2
    assert engine.call("activeSkills", main=True)["n"] == 3  # the arguments are part of the question
    engine.call("useRates")  # a passing read keeps it
    assert engine.call("activeSkills")["n"] == 2 and engine.read_hits == 3
    engine.call("equip")
    assert engine.call("activeSkills")["n"] == 6  # a commit drops it
    engine.lua.run("build.mainSocketGroup = 2", "poke")
    assert engine.call("activeSkills")["n"] == 7  # so does Lua run directly


def test_active_skills_check_asks_again(monkeypatch):
    engine = make(monkeypatch, "check", active="1")
    engine.lua.same = True
    assert engine.call("activeSkills") == engine.call("activeSkills") and len(engine.lua.asked) == 2
    engine.lua.same = False
    with pytest.raises(PobError, match="read cache"):
        engine.call("activeSkills")


def test_the_active_skills_switch(monkeypatch):
    for text, want in (("", True), ("0", False), ("off", False), ("1", True), ("on", True)):  # (PERF186: on by default)
        monkeypatch.setenv(engine_module.READ_CACHE_ACTIVE_VARIABLE, text)
        assert engine_module.read_cache_active() is want
    monkeypatch.setenv(engine_module.READ_CACHE_ACTIVE_VARIABLE, "maybe")
    with pytest.raises(PobError, match="POE2_READ_CACHE_ACTIVE"):
        engine_module.read_cache_active()


# (PERF186) the reads the models make inside every Assumptions.apply that dropped the kept answers before
PERF186_PASSING = ("facts", "summary", "flaskData", "poba1AttackSpeedMods", "rageFloor", "multiplierLines",
                   "shockMagnitude", "flammabilityMagnitude", "cursesInflicted", "enemyResists", "radiusJewels",
                   "setRates", "minionTypes", "grantedAttackHit")


@pytest.mark.parametrize("passing", PERF186_PASSING)
def test_perf186_reads_keep_the_kept_answers(monkeypatch, passing):
    assert passing in PASSING_READS
    engine = make(monkeypatch)
    before = engine.call("groups")
    engine.call(passing, fields=["Life"])
    assert engine.call("groups") == before and engine.read_hits == 1
    engine.call("setAssumptions", mods=[])  # a write still drops them
    assert engine.call("groups")["n"] != before["n"]


@pytest.mark.parametrize("kept", sorted(engine_module.CACHED_READS_PERF186))
def test_perf186_kept_reads_are_answered_once_per_question(monkeypatch, kept):
    assert kept in CACHED_READS and kept in PASSING_READS
    engine = make(monkeypatch)
    first = engine.call(kept, fields=["Life"])
    groups = engine.call("groups")
    again = engine.call(kept, fields=["Life"])
    other = engine.call(kept, fields=["Mana"])  # other arguments: another question
    assert again == first and other["n"] != first["n"] and engine.call("groups") == groups
    assert len(engine.lua.asked) == 3
    engine.call("setConfig", vars={})
    assert engine.call(kept, fields=["Life"])["n"] == 5  # dropped by a write, asked again


def test_perf186_kept_reads_are_checked_in_check_mode(monkeypatch):
    engine = make(monkeypatch, "check")
    engine.lua.same = True
    assert engine.call("facts", fields=["Life"]) == engine.call("facts", fields=["Life"])
    engine.lua.same = False
    with pytest.raises(PobError, match="read cache"):
        engine.call("facts", fields=["Life"])


def test_perf186_active_switch_keeps_the_new_reads_too(monkeypatch):
    engine = make(monkeypatch, active="1")
    assert engine._cached_reads >= engine_module.CACHED_READS_PERF186 | {"activeSkills", "groups"}


def test_perf186_write_epoch_moves_only_when_pob_may_have_changed(monkeypatch):
    engine = make(monkeypatch)
    start = engine.write_epoch()
    engine.call("groups")
    engine.call("facts", fields=["Life"])
    engine.call("activeSkills")
    assert engine.write_epoch() == engine.write_epoch()
    reads = engine.write_epoch()
    engine.call("groups")  # (reads only: no move)
    assert engine.write_epoch() == reads
    engine.call("setConfig", vars={})
    after_write = engine.write_epoch()
    assert after_write > reads
    engine.call("groups")
    assert engine.write_epoch() >= after_write
    settled = engine.write_epoch()
    engine.call("stats", fields=["Life"])
    assert engine.write_epoch() == settled
    engine.lua.run("build.mainSocketGroup = 2", "poke")  # (Lua run directly: seen before any call)
    assert engine.write_epoch() > settled
    assert start is not None


@pytest.mark.parametrize("asks, applies", [("regenFlips", 1), ("setConfig", 2)])
def test_the_regeneration_question_leaves_the_rest_loop_its_skip(monkeypatch, asks, applies):
    """(TRAIN191, AUDIT110's A67-565) roles-17's cost cap asks bridge.regenFlips in every apply. It only reads, so a quiet
    apply that asks it still proves the next one a repeat: the rest loop ends after one apply. Taken for a write, as
    setConfig is, the skip never fired (POE2T37353: 17, 29, 13 passes where 13, 19, 11 do)."""
    from types import SimpleNamespace

    from builder.search import assumptions, inner, rest_skip

    monkeypatch.setattr(rest_skip, "ENABLED", True)
    monkeypatch.setattr(inner, "WITHOUT_REST", True)
    engine, ran = make(monkeypatch), []
    build = SimpleNamespace(engine=engine, call=engine.call, stats={"FullDPS": 100.0},
                            objective=SimpleNamespace(dps=lambda stats: stats["FullDPS"]))

    class Models:
        def __init__(self) -> None:
            self.build = build

        def apply(self) -> bool:
            ran.append(1)
            if asks == "regenFlips":
                assumptions.regen_flip_read(build, ["CritRecently"])  # (the cost cap's own question)
            else:
                build.call(asks, vars={})
            return False

    inner._apply_to_rest(SimpleNamespace(assumptions=Models(), build=build))
    assert [m for m, _ in engine.lua.asked] == [asks] * applies and len(ran) == applies


def test_perf186_write_epoch_is_none_with_the_cache_off(monkeypatch):
    engine = make(monkeypatch, "0")
    assert engine.write_epoch() is None


def _sync_answers(engine, changed: bool) -> None:
    """syncMonsters answers {"changed": <changed>}; every other method as the fake does."""
    real = engine._dispatch

    def dispatch(method, text):
        if method == "syncMonsters":
            engine.lua.calls += 1
            return json.dumps({"changed": changed})
        return real(method, text)

    engine._dispatch = dispatch


def test_perf186_unchanged_sync_monsters_is_a_read(monkeypatch):
    engine = make(monkeypatch)
    _sync_answers(engine, False)
    first = engine.call("facts", fields=["Life"])
    epoch = engine.write_epoch()
    assert engine.call("syncMonsters") == {"changed": False}
    assert engine.write_epoch() == epoch
    asked = len(engine.lua.asked)
    assert engine.call("facts", fields=["Life"]) == first  # (the kept answer survived)
    assert len(engine.lua.asked) == asked


def test_perf186_changed_sync_monsters_is_a_write(monkeypatch):
    engine = make(monkeypatch)
    _sync_answers(engine, True)
    first = engine.call("facts", fields=["Life"])
    epoch = engine.write_epoch()
    engine.call("syncMonsters")
    assert engine.write_epoch() > epoch
    assert engine.call("facts", fields=["Life"]) != first  # (asked again: the fake's answer counts up)


def test_perf186_sync_monsters_after_a_write_stays_a_write(monkeypatch):
    engine = make(monkeypatch)
    _sync_answers(engine, False)
    engine.call("facts", fields=["Life"])
    engine.lua.run("build.mainSocketGroup = 2", "poke")  # (PoB may have changed: the call can't restore anything)
    before = engine.write_epoch()
    engine.call("syncMonsters")
    assert engine.write_epoch() >= before
    asked = len(engine.lua.asked)
    engine.call("facts", fields=["Life"])
    assert len(engine.lua.asked) == asked + 1
