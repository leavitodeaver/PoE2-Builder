"""POE2_STATE_MEMO (PERF192 row 3): PoB's answers kept per state. No PoB: a stand-in whose answers depend on its whole state."""
import json
import random

import pytest

from builder.pob import engine as engine_module
from builder.pob.engine import PobError
from builder.pob.lua import LuaState
from tests.test_read_cache import REAL_ENGINE


class FakePob:
    """A Lua state with an item, inputs, an assumption list and the output of its last recalculation."""

    def __init__(self) -> None:
        self.calls = self.recalcs = 0
        self.item, self.mods, self.input = "none", [], {"boss": "Pinnacle"}
        self.log: list[str] = []
        self.lie = None  # (a method that answers something new every time)
        self._recalc()
        self.recalcs = 0

    def _recalc(self) -> None:
        self.recalcs += 1
        self.output = json.dumps([self.item, self.mods, self.input], sort_keys=True)

    def call(self, function: str, method: str, text: str) -> list[bytes]:
        self.calls += 1
        self.log.append(method)
        args = json.loads(text)
        if method == "boom":
            return [b"false", b"PoB's recalculation failed"]
        if method in ("setAssumptions", "setConfig"):
            if method == "setAssumptions":
                self.mods = args["mods"]
            else:
                for k, v in args["vars"].items():
                    if v is False:
                        self.input.pop(k, None)
                    else:
                        self.input[k] = v
            if args.get("later"):
                return [b"true", b"{}"]
            self._recalc()
            answer = {"stats": {f: self.output for f in args.get("fields") or []}}
        elif method == "equip":
            self.item = args["raw"]
            self._recalc()
            answer = {"stats": self.output}
        elif method == "getConfig":
            answer = {"input": self.input}
        elif method == "useRates":
            answer = {"rates": [{"index": i, "rate": json.dumps([self.item, self.mods, self.input, i], sort_keys=True)}
                                for i in args["indices"]]}
        else:  # (stats, facts, noFlaskDps ...: the last recalculation's)
            answer = {"method": method, "args": args, "output": self.output}
        if method == self.lie:
            answer["n"] = self.calls
        return [b"true", json.dumps(answer).encode()]

    def run(self, code: str, name: str, *args) -> list[bytes]:
        self.calls += 1
        self.log.append("run:" + name)
        return [self.output.encode()]


def make(monkeypatch, memo: str):
    monkeypatch.setenv(engine_module.STATE_MEMO_VARIABLE, memo)
    for name in (engine_module.CALCS_PASS_VARIABLE, engine_module.MISC_PASS_VARIABLE, "POE2_READ_CACHE",
                 engine_module.READ_CACHE_ACTIVE_VARIABLE, engine_module.READ_CACHE_RATES_VARIABLE):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(LuaState, "__init__", lambda self, runtime_dir: FakePob.__init__(self))
    for name in ("call", "run", "_recalc"):
        monkeypatch.setattr(LuaState, name, getattr(FakePob, name), raising=False)
    monkeypatch.setattr(REAL_ENGINE, "_run_file", lambda self, path, *args: None)
    monkeypatch.setattr(engine_module.slots, "take", lambda: None)
    monkeypatch.setattr(engine_module.os, "chdir", lambda path: None)
    monkeypatch.setattr(REAL_ENGINE, "sync_rules", lambda self: None)
    return REAL_ENGINE()


A, B = [{"kind": "Line", "line": "a"}], [{"kind": "Line", "line": "b"}]


def test_a_trial_and_its_put_back_cost_one_recalculation(monkeypatch):
    engine = make(monkeypatch, "1")
    engine.call("setAssumptions", mods=A, fields=["Life"])
    held = engine.call("stats", fields=["Life"])
    before = engine.lua.recalcs
    for _ in range(3):
        engine.call("setAssumptions", mods=B, fields=["Life"])
        engine.call("setAssumptions", mods=A, fields=[])
        assert engine.call("stats", fields=["Life"]) == held  # (kept for this state: PoB isn't asked)
    assert engine.lua.recalcs == before + 1
    # a question the state never answered: the put-back is sent first, and PoB answers for the right state
    assert json.loads(engine.call("facts")["output"])[1] == A
    assert engine.lua.recalcs == before + 2


def test_an_effect_off_and_on_again_asks_nothing_twice(monkeypatch):
    engine = make(monkeypatch, "1")
    engine.call("setConfig", vars={"Shocked": True}, fields=["DPS"])
    engine.call("setAssumptions", mods=A, fields=["DPS"])
    on = [engine.call("useRates", indices=[1, 2]), engine.call("noFlaskDps"), engine.call("stats", fields=["DPS"])]
    engine.call("setConfig", vars={"Shocked": False}, fields=["DPS"])
    engine.call("setAssumptions", mods=B, fields=["DPS"])
    off = engine.call("useRates", indices=[1, 2])
    sent = engine.lua.calls
    engine.call("setAssumptions", mods=A, fields=[])
    engine.call("setConfig", vars={"Shocked": True}, fields=["DPS"])
    assert [engine.call("useRates", indices=[1, 2]), engine.call("noFlaskDps"), engine.call("stats", fields=["DPS"])] == on != off
    assert engine.lua.calls == sent
    # the next effect: both owed writes go with it, one recalculation
    recalcs = engine.lua.recalcs
    got = engine.call("setConfig", vars={"Chilled": True}, fields=["DPS"])["stats"]["DPS"]
    assert json.loads(got) == ["none", A, {"boss": "Pinnacle", "Shocked": True, "Chilled": True}]
    assert engine.lua.recalcs == recalcs + 1


def test_another_write_or_lua_run_directly_forgets_every_state(monkeypatch):
    engine = make(monkeypatch, "1")
    engine.call("setAssumptions", mods=A, fields=["Life"])
    engine.call("setAssumptions", mods=B, fields=["Life"])
    engine.call("setAssumptions", mods=A, fields=[])  # (owed)
    assert json.loads(engine.lua.run("return 1", "poke")[0])[1] == A  # (sent before anything else runs in Lua)
    assert json.loads(engine.call("equip", raw="Boots", fields=[])["stats"]) == ["Boots", A, {"boss": "Pinnacle"}]
    assert json.loads(engine.call("setAssumptions", mods=B, fields=["Life"])["stats"]["Life"])[0] == "Boots"
    engine.call("setAssumptions", mods=A, fields=[])
    with pytest.raises(PobError):
        engine.call("boom")
    assert json.loads(engine.call("stats", fields=["Life"])["output"])[1] == A


def test_check_asks_again_and_raises_on_a_difference(monkeypatch):
    engine = make(monkeypatch, "check")
    engine.call("setAssumptions", mods=A, fields=["Life"])
    engine.call("facts")
    engine.call("setAssumptions", mods=B, fields=["Life"])
    engine.call("setAssumptions", mods=A, fields=["Life"])
    assert engine.lua.recalcs == 3
    engine.call("facts")
    engine.lua._lua.lie = "facts"
    with pytest.raises(PobError, match="facts: the answer kept for this state differs"):
        engine.call("facts")


def test_check_leaves_out_the_count_of_recalculations_alone(monkeypatch):
    """(POE2T37078 / 37082) bridge.summary's outputRevision, which facts answers with too, counts PoB's recalculations; any other
    difference still raises."""
    engine = make(monkeypatch, "check")
    a, b = (json.dumps({"mainSkill": "Spark", "level": 90, "outputRevision": n}).encode() for n in (14, 16))
    for method in ("summary", "facts"):
        engine._memo_same(method, a, b)
        with pytest.raises(PobError, match=method):
            engine._memo_same(method, a, b.replace(b"90", b"91"))
    with pytest.raises(PobError, match="groups"):
        engine._memo_same("groups", a, b)


@pytest.mark.parametrize("seed", range(12))
def test_any_order_of_calls_answers_as_pob_without_the_memo(monkeypatch, seed):
    rng = random.Random(seed)
    memo, plain = make(monkeypatch, "1"), make(monkeypatch, "0")
    lists = [A, B, A + B, []]
    for _ in range(400):
        kind = rng.randrange(9)
        if kind < 3:
            method, args = "setAssumptions", {"mods": rng.choice(lists), "fields": rng.choice([[], ["Life"], ["Life", "DPS"]])}
        elif kind < 5:
            method, args = "setConfig", {"vars": {rng.choice("xyz"): rng.choice([True, False, 3])}, "fields": rng.choice([[], ["DPS"]])}
        elif kind == 5 and rng.random() < 0.2:
            method, args = "equip", {"raw": rng.choice(["Boots", "Ring"]), "fields": []}
        elif kind == 6:
            method, args = "useRates", {"indices": rng.sample([1, 2, 3], 2)}
        else:
            method, args = rng.choice(["stats", "facts", "noFlaskDps", "getConfig", "exportXml"]), {}
        a, b = memo.call(method, **args), plain.call(method, **args)
        if not (method in engine_module.MEMO_WRITES and args["fields"] == []):  # (a put-back's answer is empty either way)
            assert a == b, (method, args)
    assert memo.lua.recalcs < plain.lua.recalcs
