"""ENGINE3 (PLAN area H): the comparison harness, pure (no PoB): the golden recording's file, the Player, the offline
comparer (tolerances, PoB's proven run-to-run orders, the expected-differences register, the per-area summary) and the
shadow plumbing (PoB's answer always returned; a broken second engine caught). The PoB-vs-PoB proof on REAL recordings
is test_real_recordings_* (tests/fixtures/engine2/golden/, recorded on the probe server by tools/engine2/record_golden.py)."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from builder.engine2 import golden, shadow
from builder.engine2.builds import load_builds
from builder.engine2.compare import Comparer, Expected, load_areas, load_expected, load_nondeterminism, summary
from builder.pob.engine import PobError

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "engine2" / "golden"


class FakeEngine:
    """A stand-in bridge: a little state (the loaded build's name, the main group) and answers derived from it."""

    def __init__(self, bump: float = 0.0) -> None:
        self.build = None
        self.main = 1
        self.bump = bump
        self.lua = self

    def run(self, code: str, chunk_name: str, *args):
        return [f"ran {chunk_name}".encode()]

    def call(self, method: str, **args):
        if method == "loadXml":
            self.build = args["xml"]
            return {"ok": True}
        if method == "setGroup":
            self.main = args["index"]
            return {"stats": {"TotalDPS": 1000.0 * self.main}}
        if method == "stats":
            return {"TotalDPS": 1000.0 * self.main + self.bump, "Life": 2500, "FireResist": 75,
                    "PowerChargesMax": 3, "IgniteDPS": 12.5, "Minion.TotalDPS": 40.0}
        if method == "sourceLines":
            return {"lines": [{"slot": "Helmet", "line": "+10 to Life"}, {"slot": "Ring 1", "line": "+5% Fire"}]}
        if method == "groups":
            return {"mainSocketGroup": self.main, "groups": [{"index": 1, "gems": [{"name": "Spark", "level": 20}]}]}
        if method == "boom":
            raise PobError("boom: no such thing")
        return None


def script(engine) -> None:
    """The calls a search might make."""
    engine.call("loadXml", xml="<Build/>")
    engine.call("stats", fields=["TotalDPS"])
    engine.call("setGroup", index=2, main=True)
    engine.call("stats", fields=["TotalDPS", "Life"])
    engine.call("sourceLines")
    engine.call("groups")
    engine.lua.run("return 1", "preview_1_0")
    with pytest.raises(PobError):
        engine.call("boom")


def record(engine=None, name="fake") -> golden.Recording:
    recorder = golden.Recorder(engine or FakeEngine(), "fair")
    script(recorder)
    return golden.Recording({"name": name}, {"pob_pin": "test"}, recorder.sessions)


def test_recording_round_trip(tmp_path):
    rec = record()
    assert [c.method for c in rec.session("fair").calls] == [
        "loadXml", "stats", "setGroup", "stats", "sourceLines", "groups", golden.LUA_RUN, "boom"]
    assert rec.session("fair").calls[-1].error.startswith("PobError: boom")
    path = golden.save(rec, tmp_path / "x.golden.json.zst")
    back = golden.load(path)
    assert back.build == rec.build and back.meta == rec.meta
    assert [(c.method, c.args, c.answer, c.error) for c in back.session("fair").calls] == \
           [(c.method, c.args, c.answer, c.error) for c in rec.session("fair").calls]


def test_recorder_returns_the_engines_own_answer_and_keeps_its_own_copy():
    engine = FakeEngine()
    recorder = golden.Recorder(engine, "s")
    got = recorder.call("stats")
    got["TotalDPS"] = -1  # the caller edits what it got
    assert recorder.sessions[0].calls[0].answer["TotalDPS"] == 1000.0


def test_player_answers_in_order_and_refuses_another_call():
    rec = record()
    player = golden.Player(rec.session("fair"))
    script(player)  # the same calls: every answer from the recording, the error raised again
    player = golden.Player(rec.session("fair"))
    player.call("loadXml", xml="<Build/>")
    with pytest.raises(golden.Diverged):
        player.call("stats", fields=["Life"])  # recorded: fields ["TotalDPS"]


def test_pob_against_pob_gives_no_difference():
    rec = record()
    candidate = golden.answer_with(golden.Player(rec.session("fair")), rec)
    result = Comparer().compare(rec, candidate)
    assert result.diffs == []
    assert result.calls == len(rec.session("fair").calls)
    assert sum(result.compared.values()) > 0


def test_a_broken_copy_is_caught_with_its_area():
    rec = record()
    broken = copy.deepcopy(rec)
    calls = broken.session("fair").calls
    calls[3].answer["TotalDPS"] *= 1.01           # a DPS 1% off: A6
    calls[3].answer["PowerChargesMax"] = 4        # a count: exact, A9
    del calls[3].answer["IgniteDPS"]              # a missing output: A7
    calls[5].answer["groups"][0]["gems"][0]["name"] = "Arc"  # text: exact, A2
    result = Comparer().compare(rec, broken)
    found = {(d.path, d.area, d.kind) for d in result.diffs}
    assert ("TotalDPS", "A6", "value") in found
    assert ("PowerChargesMax", "A9", "value") in found
    assert ("IgniteDPS", "A7", "missing") in found
    assert ("groups[0].gems[0].name", "A2", "value") in found
    assert not result.matches("A6") and not result.matches("A2")
    assert result.matches("A5")  # Life and FireResist still agree
    table = summary([result])
    assert table["A6"]["unexplained"] >= 1 and table["A5"]["builds_matching"] == ["fake"]


def test_tolerances():
    comparer = Comparer()
    assert comparer.within("rel:1e-6", 1000.0, 1000.0005)       # 5e-7 relative
    assert not comparer.within("rel:1e-6", 1000.0, 1000.01)
    assert not comparer.within("exact", 3, 3.0000001)
    assert comparer.within("rel:1e-6", 0.0, 1e-13)             # both ~0
    assert not comparer.within("rel:1e-6", True, 1)             # a flag is never a number
    assert comparer.rule("stats", "PowerChargesMax")[1] == "exact"
    assert comparer.rule("stats", "TotalDPS") == ("A6", "rel:1e-6")
    assert comparer.rule("stats", "Minion.TotalDPS")[0] == "A11"
    assert comparer.rule("stats", "LifeRegenRecovery")[0] == "A10"
    assert comparer.rule("stats", "FireResist")[0] == "A5"
    assert comparer.rule("useRates", "rates[].uses")[0] == "A8"
    assert comparer.rule("stats", "seconds")[1] == "ignore"
    assert Comparer(strict=True).within("rel:1e-6", 1000.0, 1000.0005) is False


def test_tiny_numeric_drift_passes_but_not_under_strict():
    rec = record()
    drift = copy.deepcopy(rec)
    drift.session("fair").calls[3].answer["TotalDPS"] += 1e-7
    assert Comparer().compare(rec, drift).diffs == []
    assert len(Comparer(strict=True).compare(rec, drift).diffs) == 1


def test_pob_list_order_is_normalised_only_where_proven():
    rec = record()
    shuffled = copy.deepcopy(rec)
    lines = shuffled.session("fair").calls[4].answer["lines"]
    lines.reverse()  # sourceLines: proven to come in another order (replay.ORDER_FREE)
    assert Comparer().compare(rec, shuffled).diffs == []
    assert Comparer(order=[], strict=True).compare(rec, shuffled).diffs  # raw: it differs
    other = copy.deepcopy(rec)
    other.session("fair").calls[5].answer["groups"].append({"index": 2, "gems": []})
    assert Comparer().compare(rec, other).diffs  # groups: no rule, an added group counts


def test_a_different_call_stops_the_session():
    rec = record()
    other = copy.deepcopy(rec)
    other.session("fair").calls[2].args["index"] = 3
    result = Comparer().compare(rec, other)
    assert [d.kind for d in result.diffs] == ["call"]


def test_expected_register_needs_an_audit_row_and_explains_only_its_paths(tmp_path):
    bad = tmp_path / "bad.tsv"
    bad.write_text("id\tbuild\tmethod\tpath\taudit\tpob_reading\tour_reading\tevidence\n"
                   "X1\t\tstats\tLife\t\t1\t2\tnone\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no audit row"):
        load_expected(bad)
    row = Expected("E1", re.compile(".*"), re.compile("stats"), re.compile(r"^TotalDPS$"),
                   "POBA2 template T0 WRONG (test)", "", "", "")
    rec = record()
    broken = copy.deepcopy(rec)
    broken.session("fair").calls[3].answer["TotalDPS"] *= 2
    broken.session("fair").calls[3].answer["Life"] = 1
    result = Comparer(expected=[row]).compare(rec, broken)
    assert {d.path: d.expected for d in result.diffs} == {"TotalDPS": "E1", "Life": None}
    assert result.matches("A6") is True  # its one difference is expected
    assert result.matches("A5") is False
    assert [d.path for d in result.unexplained()] == ["Life"]


def test_errors_compare_as_errors():
    rec = record()
    other = copy.deepcopy(rec)
    last = other.session("fair").calls[-1]
    last.error, last.answer = None, {"fine": True}
    result = Comparer().compare(rec, other)
    assert [d.kind for d in result.diffs] == ["error"]


def test_tables_load():
    assert load_areas() and load_nondeterminism()
    assert load_expected() == []  # empty until a native engine gives answers (rows are added with their difference)
    builds = load_builds()
    assert {"2b75b", "2b75d"} <= {b.name for b in builds}
    for entry in builds:
        kind, _, where = entry.source.partition(":")
        if kind == "reference":
            assert (ROOT / "benchmarks" / "reference" / f"{where}.txt").exists(), entry.name
        elif kind in ("xml", "code"):
            assert (ROOT / where).exists(), entry.name
        elif kind == "result":
            doc = entry.result()
            assert doc["code"] and doc["request"] and doc["skeleton"]["main_skill"], entry.name
    families = {f for b in builds for f in b.family.split("+")}
    assert {"attack", "spell", "minion", "dot", "totem", "ailment"} <= families


# -- the shadow --------------------------------------------------------------------------------------------------------

def test_engine_mode_is_pob_by_default_and_wrap_changes_nothing(monkeypatch):
    monkeypatch.delenv("POE2_ENGINE", raising=False)
    monkeypatch.delenv("POE2_SHADOW", raising=False)
    assert shadow.engine_mode() == "pob"
    engine = FakeEngine()
    assert shadow.wrap(engine) is engine
    monkeypatch.setenv("POE2_ENGINE", "native")
    with pytest.raises(ValueError):
        shadow.engine_mode()


def test_shadow_pob_against_pob_and_a_broken_copy(tmp_path):
    rec = record()
    log = tmp_path / "shadow.jsonl"
    same = shadow.ShadowEngine(golden.Player(rec.session("fair")), golden.Player(rec.session("fair")), log=log, build="fake")
    script(same)
    same.close()
    assert same.result.diffs == [] and same.index == len(rec.session("fair").calls) - 1  # (lua.run isn't a .call)
    assert not log.exists() or log.read_text() == ""
    broken = copy.deepcopy(rec)
    broken.session("fair").calls[3].answer["Life"] = 1
    caught = shadow.ShadowEngine(golden.Player(rec.session("fair")), golden.Player(broken.session("fair")), log=log,
                                 build="fake")
    script(caught)
    caught.close()
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert [(r["method"], r["path"], r["area"]) for r in rows] == [("stats", "Life", "A5")]


def test_shadow_returns_pobs_answer_whatever_the_native_does():
    class Crashing:
        def call(self, method, **args):
            raise RuntimeError("native fell over")

    engine = shadow.ShadowEngine(FakeEngine(), Crashing(), log=None)
    assert engine.call("stats")["TotalDPS"] == 1000.0
    assert engine.native_errors == 1
    stub = shadow.ShadowEngine(FakeEngine(), shadow.NativeEngine(), log=None)
    assert stub.call("groups")["mainSocketGroup"] == 1
    assert stub.not_covered == 1 and stub.result.diffs == []
    with pytest.raises(PobError):
        stub.call("boom")  # PoB's own error still reaches the caller


def test_the_search_never_imports_the_harness():
    for folder in ("builder/search", "builder/pob", "builder/web", "builder/request"):
        for path in (ROOT / folder).rglob("*.py"):
            text = path.read_text(encoding="utf-8", errors="replace")
            assert "engine2.shadow" not in text and "engine2.golden" not in text and "engine2 import shadow" not in text, path


# -- real recordings (PoB, recorded on the probe server) ------------------------------------------------------------------

REAL = sorted(FIXTURES.glob("*.golden.json.zst")) if FIXTURES.is_dir() else []


@pytest.mark.skipif(not REAL, reason="no real golden recordings in tests/fixtures/engine2/golden")
@pytest.mark.parametrize("path", REAL, ids=[p.name.split(".")[0] for p in REAL])
def test_real_recordings_pob_against_pob(path):
    rec = golden.load(path)
    assert rec.meta["pob_pin"] and rec.meta["fingerprint"] and rec.meta["game_data"]
    assert [s.name for s in rec.sessions] in (["request", "fair"], ["fresh"])
    candidate = golden.answer_with(golden.Player(rec.sessions[0]), rec,
                                   fresh=iter([golden.Player(s) for s in rec.sessions[1:]]).__next__)
    result = Comparer().compare(rec, candidate)
    assert result.diffs == [], result.diffs[:5]
    assert result.calls == rec.call_count()


@pytest.mark.skipif(not REAL, reason="no real golden recordings in tests/fixtures/engine2/golden")
@pytest.mark.parametrize("path", REAL, ids=[p.name.split(".")[0] for p in REAL])
def test_real_recordings_broken_copy_is_caught(path):
    rec = golden.load(path)
    broken = copy.deepcopy(rec)
    hit = None
    for session in broken.sessions:
        for index, call in enumerate(session.calls):
            if call.method == "stats" and isinstance(call.answer, dict):
                key = next((k for k, v in call.answer.items() if isinstance(v, (int, float)) and not isinstance(v, bool)
                            and abs(v) > 1), None)
                if key:
                    call.answer[key] = call.answer[key] * 1.001
                    hit = (session.name, index, key)
                    break
        if hit:
            break
    assert hit, "no stats answer with a number to break"
    result = Comparer().compare(rec, broken)
    assert [(d.session, d.index, d.path) for d in result.unexplained()] == [hit]


SECOND = sorted((FIXTURES / "second").glob("*.golden.json.zst")) if (FIXTURES / "second").is_dir() else []


@pytest.mark.skipif(not SECOND, reason="no second-run recordings in tests/fixtures/engine2/golden/second")
@pytest.mark.parametrize("path", SECOND, ids=[p.name.split(".")[0] for p in SECOND])
def test_real_recordings_two_pob_runs_agree_after_the_proven_order_rules(path):
    """Two PoB runs of one build in two processes (POE2T19601: their own Lua and Python hash seeds) made the same calls,
    and every difference between their answers is one pob_nondeterminism.tsv explains (sourceLines' line order)."""
    first, second = golden.load(FIXTURES / path.name), golden.load(path)
    assert [c.key() for s in first.sessions for c in s.calls] == [c.key() for s in second.sessions for c in s.calls]
    raw = Comparer(order=[], strict=True).compare(first, second)
    assert {d.method for d in raw.diffs} <= {"sourceLines"}  # what differs raw: only the proven list order
    assert Comparer(strict=True).compare(first, second).diffs == []


# -- lazy loading and the modifier level (ENGINE3 part 2) -------------------------------------------------------------

def _dump(life=100, order=1, combust=False):
    mods = [{"name": "Life", "type": "BASE", "value": life, "flags": 0, "keywordFlags": 0, "source": "Item:3:Helmet",
             "tags": []},
            {"name": "Damage", "type": "INC", "value": 20, "flags": 0, "keywordFlags": 0, "source": "Tree:1234",
             "tags": [{"type": "Condition", "var": "Combusting"}] if combust else []}]
    return {"actors": {"player": {"mods": mods[::order], "conditions": {"FullLife": True}, "multipliers": {}}},
            "skills": [{"index": 1, "name": "Spark", "mods": [{"name": "Speed", "type": "MORE", "value": 10, "flags": 0,
                                                                "keywordFlags": 0, "source": "Skill:Spark", "tags": []}]}]}


def test_mod_dumps_round_trip_and_compare(tmp_path):
    rec = record()
    rec.mods = [golden.ModDump("fair", 0, "after loadXml", _dump()), golden.ModDump("fair", 7, "end", _dump(order=-1))]
    back = golden.load(golden.save(rec, tmp_path / "m.golden.json.zst"))
    assert [(m.session, m.at, m.label) for m in back.mods] == [("fair", 0, "after loadXml"), ("fair", 7, "end")]
    from builder.engine2.compare import compare_mods, source_area

    diffs, counts = compare_mods(back.mods[0].dump, back.mods[1].dump)
    assert diffs == [] and counts["A4"] == 1 and counts["A3"] == 1 and counts["A2"] == 1  # PoB's order doesn't count
    diffs, _ = compare_mods(_dump(), _dump(life=101))
    assert [(d.store, d.source, d.area) for d in diffs] == [("player", "Item:3:Helmet", "A4")]
    diffs, _ = compare_mods(_dump(), _dump(combust=True))  # a tag changed: caught
    assert [(d.source, d.area) for d in diffs] == [("Tree:1234", "A3")]
    other = _dump()
    other["actors"]["player"]["conditions"]["FullLife"] = False
    diffs, _ = compare_mods(_dump(), other)
    assert [(d.store, d.source, d.area) for d in diffs] == [("player conditions", "FullLife", "A9")]
    assert source_area("Ledger:x") == "A1" and source_area("") == "A0"


def test_a_loaded_recording_decodes_only_what_is_asked(tmp_path):
    rec = golden.load(golden.save(record(), tmp_path / "l.golden.json.zst"))
    calls = rec.session("fair").calls
    assert all(c._answer is golden._UNSET for c in calls if c.error is None)
    player = golden.Player(rec.session("fair"))
    script(player)
    assert all(c._answer is golden._UNSET for c in calls if c.error is None)  # the Player kept nothing decoded
    Comparer().compare(rec, golden.load(tmp_path / "l.golden.json.zst"))
    assert all(c._answer is golden._UNSET for c in calls if c.error is None)  # nor the comparer
    broken = copy.deepcopy(rec)
    broken.session("fair").calls[3].answer["Life"] = 1  # editing a copy decodes that copy's call only
    assert calls[3]._answer is golden._UNSET
    assert [d.path for d in Comparer().compare(rec, broken).diffs] == ["Life"]


def test_recorder_after_hook_sees_each_call():
    seen = []
    recorder = golden.Recorder(FakeEngine(), "s")
    recorder.after = lambda rec, index, method: seen.append((index, method))
    recorder.call("loadXml", xml="<x/>")
    recorder.call("stats")
    assert seen == [(0, "loadXml"), (1, "stats")]


MODS_B = sorted((FIXTURES / "mods_b").glob("*.golden.json.zst")) if (FIXTURES / "mods_b").is_dir() else []


@pytest.mark.skipif(not MODS_B, reason="no second dumped run in tests/fixtures/engine2/golden/mods_b")
@pytest.mark.parametrize("path", MODS_B, ids=[p.name.split(".")[0] for p in MODS_B])
def test_real_modifier_dumps_agree_between_two_pob_runs(path):
    """PLAN §3.3's modifier level on real PoB (POE2T19609 = second/, POE2T19610 = mods_b/, two processes): the same 8
    dumps (after each loadXml, each session's end), every source's modifiers equal as multisets, conditions and
    multipliers equal; the player's store holds Tree, Item and Base modifiers."""
    from builder.engine2.compare import compare_mods, mod_rows, source_area

    first, second = golden.load(FIXTURES / "second" / path.name), golden.load(path)
    assert [(m.session, m.at, m.label) for m in first.mods] == [(m.session, m.at, m.label) for m in second.mods]
    assert len(first.mods) == 8 and first.mods[-1].label == "end"
    for a, b in zip(first.mods, second.mods):
        diffs, counts = compare_mods(a.dump, b.dump)
        assert diffs == [], [d.row() for d in diffs[:3]]
    player = mod_rows(first.mods[-1].dump)["player"]
    assert {source_area(m["source"]) for m in player} >= {"A3", "A4", "A5"}
    broken = copy.deepcopy(first.mods[-1].dump)
    tree = next(m for m in broken["actors"]["player"]["mods"] if m["source"].startswith("Tree"))
    tree["value"] = (tree["value"] + 1) if isinstance(tree["value"], (int, float)) else "changed"
    diffs, _ = compare_mods(first.mods[-1].dump, broken)
    assert [(d.store, d.source, d.area) for d in diffs] == [("player", tree["source"], "A3")]


def test_moddump_lua_on_a_fake_env():
    """tools/engine2/moddump.lua in a bare LuaJIT state (PoB's runtime, no PoB loaded): on a mainEnv shaped like PoB's
    (an actor ModDB keyed by name; a skill's skillModList whose parent is its baseSkillModList, whose parent is the
    actor's modDB), it dumps the actor's mods with their sources and tags, and each skill's own list plus the base chain
    up to (not including) the actor's store."""
    from builder import POB_DIR
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime" / "lua51.dll").exists():
        pytest.skip("no PoB runtime")
    lua = LuaState(POB_DIR / "runtime")
    try:
        code = (ROOT / "tools" / "engine2" / "moddump.lua").read_text(encoding="utf-8")
        lua.run("bridge = {}", "init")
        lua.run(code, "moddump")
        out = lua.run('''
            local function m(name, source, value, tag) local t = {name = name, type = "BASE", value = value,
                flags = 0, keywordFlags = 0, source = source}; if tag then t[1] = tag end; return t end
            local db = {mods = {Life = {m("Life", "Item:3:Helmet", 50)}, Damage = {m("Damage", "Tree:12", 10,
                {type = "Condition", var = "FullLife"})}}, conditions = {FullLife = true}, multipliers = {Rage = 3}}
            local base = {m("Speed", "Skill:SupportX", 5), parent = db}
            local skillList = {m("CritChance", "Skill:Spark", 2), parent = base}
            local player = {modDB = db}
            local skill = {skillModList = skillList, actor = player, activeEffect = {grantedEffect = {name = "Spark"}},
                slotName = "Weapon 1"}
            player.activeSkillList = {skill}; player.mainSkill = skill
            build = {calcsTab = {mainEnv = {player = player, enemy = {modDB = {mods = {}}}}}}
            local d = bridge.engine3ModDump({})
            local p = d.actors.player
            local tags = 0
            for _, x in ipairs(p.mods) do if x.source == "Tree:12" then tags = #x.tags end end
            return tostring(#p.mods), tostring(#d.skills[1].mods), tostring(#d.skills[1].base),
                d.skills[1].base[1].source, tostring(d.skills[1].main), tostring(tags), tostring(p.multipliers.Rage),
                tostring(d.actors.minion == nil)
        ''', "fake")
    finally:
        lua.close()
    assert [x.decode() for x in out] == ["2", "1", "1", "Skill:SupportX", "true", "1", "3", "true"]
