"""JEWEL10: the jewel-round log (POE2_JEWEL_ROUND_LOG, a diagnostic, OFF): one JSON line per jewel round with each part's
[seconds, evaluations, gain, calls, calls kept]. It measures where the timed search's full jewel rounds land; no search decision
reads it, and with it off the round runs exactly as before."""

from __future__ import annotations

import json

import pytest

from builder.search import jewels as module


class FakeBuild:
    def __init__(self) -> None:
        self.score, self.evals, self.phase = 10.0, 0, "jewels"


def fake_jewels(calls: list) -> module.Jewels:
    jewels = module.Jewels.__new__(module.Jewels)
    jewels.build = FakeBuild()
    jewels.full_rounds = 0
    jewels.checkpoint = None
    jewels.sync = lambda: [101, 102]
    jewels.item_sockets = lambda: [("Gloves", ("Ruby",))]

    def fill(socket, deadline, rebuild):
        calls.append(("fill", socket, rebuild))
        jewels.build.evals += 5
        if socket == 101:
            jewels.build.score += 0.5
            return True
        return False

    jewels.fill = fill
    jewels.fill_item_socket = lambda slot, bases, deadline: calls.append(("item", slot)) or False
    for name in ("item_socket_trial", "cadigan_trial", "try_new_socket", "unlock_round", "radius_trial", "zarokh_trial",
                 "granting_trial"):
        def trial(deadline, name=name):
            calls.append((name,))
            jewels.build.evals += 2
            if name == "zarokh_trial":
                jewels.build.score += 0.25
                return True
            return False
        setattr(jewels, name, trial)
    return jewels


def test_off_the_round_writes_nothing_and_runs_as_before(monkeypatch, tmp_path):
    monkeypatch.setattr(module, "ROUND_LOG", "")
    calls: list = []
    jewels = fake_jewels(calls)
    assert jewels.jewel_round(1e12, True) is True
    assert calls[:3] == [("fill", 101, True), ("fill", 102, False), ("item", "Gloves")]
    assert ("zarokh_trial",) in calls and jewels.full_rounds == 1
    assert jewels.build.score == 10.75
    assert not list(tmp_path.iterdir())


def test_on_each_round_is_one_line_with_its_parts(monkeypatch, tmp_path):
    log = tmp_path / "rounds.jsonl"
    monkeypatch.setattr(module, "ROUND_LOG", str(log))
    calls: list = []
    jewels = fake_jewels(calls)
    assert jewels.jewel_round(1e12, True) is True
    off_calls = list(calls)
    calls.clear()
    assert jewels.jewel_round(1e12, False) is True  # (a light round: the fills only)
    assert calls == [("fill", 101, False), ("fill", 102, False), ("item", "Gloves")]
    lines = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert [line["full"] for line in lines] == [True, False]
    full = lines[0]
    assert full["phase"] == "jewels" and full["round"] == 1 and full["evals"] == 10 + 7 * 2
    assert full["before"] == 10.0 and full["after"] == 10.75
    assert full["parts"]["fill tree socket"][1:] == [10, 0.5, 2, 1]
    assert full["parts"]["zarokh_trial"][1:] == [2, 0.25, 1, 1]
    assert full["parts"]["cadigan_trial"][3:] == [1, 0]
    assert set(lines[1]["parts"]) == {"fill tree socket", "fill item socket"}
    assert off_calls[0] == ("fill", 101, True)  # (the log changes no call: the first socket still rebuilds on a full round)


class FakeBuild2:
    def __init__(self) -> None:
        self.score, self.restored = 10.0, []

    def snapshot(self) -> dict:
        return {"score": self.score}

    def restore(self, snap: dict) -> None:
        self.restored.append(snap)
        self.score = snap["score"]


class FakeSearch:
    def __init__(self, delta: float = 0.5) -> None:
        self.steps: list = []
        self.build = FakeBuild2()
        search = self

        def jewel_round(deadline, full=True):
            search.build.score += delta
            return delta > 0

        self.jewels = type("J", (), {})()
        self.jewels.jewel_round = jewel_round
        self.short = 0.0
        self.build.stats = {}

    def shortfall(self, stats) -> float:
        return self.short

    def step(self, phase, fn, *args):
        self.steps.append((phase, fn, args))
        return fn(*args)


def test_the_last_task_round_is_off_by_default_and_only_in_a_lines_last_task(monkeypatch):
    from builder import clock

    search = FakeSearch()
    monkeypatch.setattr(module, "LAST_TASK_ROUND", False)
    module.last_task_round(search, True, 400.0, clock.now() + 400.0)
    assert search.steps == []  # (off: the task runs as before)
    monkeypatch.setattr(module, "LAST_TASK_ROUND", True)
    module.last_task_round(search, False, 400.0, clock.now() + 400.0)
    assert search.steps == []  # (not the line's last task)
    now = clock.now()
    module.last_task_round(search, True, 400.0, now + 400.0)
    (phase, _, (deadline, full)), = search.steps
    assert phase == "jewels (last task)" and full is True
    assert deadline <= clock.now() + module.LAST_TASK_SHARE * 400.0 and deadline < now + 400.0  # (held to its share)
    search.steps.clear()
    module.last_task_round(search, True, 400.0, now + 10.0)
    assert search.steps[0][2][0] == now + 10.0  # (never past the task's own deadline)
    assert search.build.restored == []  # (a round that gained is kept)


def test_the_last_task_round_never_ends_below_where_it_started(monkeypatch):
    from builder import clock

    monkeypatch.setattr(module, "LAST_TASK_ROUND", True)
    search = FakeSearch(delta=-2.0)  # (POE2T8782: a fill's settle read one line 10.20 -> 8.14)
    module.last_task_round(search, True, 400.0, clock.now() + 400.0)
    assert search.build.score == 10.0 and search.build.restored == [{"score": 10.0}]


def test_optimize_task_calls_the_hook_before_its_passes():
    import inspect

    from builder.search import inner

    source = inspect.getsource(inner.optimize_task)
    assert source.index("jewels_module.last_task_round(search, last, seconds, deadline)") < source.index("search.run(deadline")


def test_the_near_floors_switch_runs_the_round_only_near_the_floors(monkeypatch):
    from builder import clock

    monkeypatch.setattr(module, "LAST_TASK_ROUND", False)
    monkeypatch.setattr(module, "LAST_TASK_NEAR", False)
    search = FakeSearch()
    module.last_task_round(search, True, 400.0, clock.now() + 400.0)
    assert search.steps == []  # (both off: nothing)
    monkeypatch.setattr(module, "LAST_TASK_NEAR", True)
    search.short = 1.6  # (2b75b's lines after their first task: 1.6-2.0)
    module.last_task_round(search, True, 400.0, clock.now() + 400.0)
    assert search.steps == []
    search.short = module.LAST_TASK_NEAR_SHORTFALL  # (at the threshold: near)
    module.last_task_round(search, True, 400.0, clock.now() + 400.0)
    assert [step[0] for step in search.steps] == ["jewels (last task)"]
    search.steps.clear()
    search.short = 0.0
    module.last_task_round(search, False, 400.0, clock.now() + 400.0)
    assert search.steps == []  # (not the line's last task)
    monkeypatch.setattr(module, "LAST_TASK_ROUND", True)
    search.short = 5.0
    module.last_task_round(search, True, 400.0, clock.now() + 400.0)
    assert len(search.steps) == 1  # (LAST_TASK on: every last task, as gated)


# (AUDIT49 A49-5) plain rare Diamonds behind POE2_SEARCH_PLAIN_DIAMOND (OFF until gated)

def test_the_plain_diamond_is_off_by_default_and_joins_the_plain_bases_when_on(monkeypatch):
    monkeypatch.setattr(module, "PLAIN_DIAMOND", False)
    assert module.plain_bases() == module.JEWEL_BASES == ("Ruby", "Emerald", "Sapphire")
    monkeypatch.setattr(module, "PLAIN_DIAMOND", True)
    assert module.plain_bases() == ("Ruby", "Emerald", "Sapphire", "Diamond")


@pytest.fixture(scope="module")
def diamond_search():
    import faulthandler

    from builder.pob.engine import PobEngine
    from builder.request.schema import BuildRequest, Choices
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    engine = PobEngine()
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"], require=Choices()))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    found = Search(engine, None, payload, skeleton.as_dict(), 0)
    found.setup(quests=False)
    found.gear.lam = 0.0
    jewels = found.jewels
    if not jewels.sockets():
        near = engine.call("frontier", maxDistance=12, sockets="only")["nodes"]
        if near:
            found.build.allocate(add=[min(near, key=lambda n: n["distance"])["id"]])
        jewels.sync()
    if not jewels.sockets():
        pytest.skip("no allocated jewel socket on this skeleton")
    yield found
    engine.close() if hasattr(engine, "close") else None
    if enabled:
        faulthandler.enable()


def test_a_diamond_rolls_from_all_three_colours_and_is_built_whole(diamond_search, monkeypatch):
    from builder import clock

    jewels = diamond_search.jewels
    pool = {a.group for a in jewels.pools.pool("Diamond")}
    colours = {name: {a.group for a in jewels.pools.pool(name)} for name in module.JEWEL_BASES}
    assert pool and all(groups <= pool for groups in colours.values())  # (strjewel + dexjewel + intjewel)
    assert pool > colours["Ruby"] and pool > colours["Sapphire"]
    monkeypatch.setattr(module, "PLAIN_DIAMOND", True)
    slot = jewels.slot(jewels.sockets()[0])
    rare = jewels.build_rare(slot, clock.now() + 300, bases=("Diamond",))
    assert rare is not None and rare.base == "Diamond"
    print("PROBE diamond", rare.affixes, rare.price, rare.craft_route)
    effect = sum(1 for line in rare.affixes if "increased Effect of" in line)
    assert len(rare.affixes) - effect >= 4  # (whole: 4 standard mods, plus the effect line when the craft won)
    assert rare.craft_route and "R43-6" in rare.craft_route[0]


# (JEWEL12; the manager 1 Dec 17:16) union-first: the plain bases share PoB's plain what-ifs inside one build_rare call

class FakeSharedBuild:
    def __init__(self) -> None:
        self.commits = self.rescored = self.ticks = 0
        self.mods: list = []
        self.asked: list = []
        self.objective = type("O", (), {"fields": ["FullDPS"], "factor": 1.0})()
        self.reassume = type("A", (), {"apply": lambda models: None})().apply
        self.reassume.__self__.mods = self.mods

    def call(self, method, **kwargs):
        return {"FullDPS": 5.0}

    def added_stats(self) -> dict:
        return {}

    def tick(self) -> None:
        self.ticks += 1

    def _deltas(self, method, cases, *args, **kwargs):
        self.asked.append([c["raw"].split("\n")[2] for c in cases])
        return [(float(len(c["raw"].split("\n")[3:])), {"n": i}) for i, c in enumerate(cases)]


def raw(base: str, *lines: str, rarity: str = "Rare") -> str:
    return "\n".join([f"Rarity: {rarity}", "Optimizer Jewel", base, "Item Level: 82", "Implicits: 0", *lines])


def case(base: str, *lines: str, slot: str = "Jewel 1", **extra) -> dict:
    return {"slot": slot, "raw": raw(base, *lines), **extra}


def test_the_plain_bases_share_a_text_and_nothing_else_is_shared():
    build = FakeSharedBuild()
    with module.SharedScores(build) as memo:
        first = build._deltas("itemDeltas", [case("Ruby", "a"), case("Sapphire", "a", "b")])
        again = build._deltas("itemDeltas", [case("Diamond", "a"), case("Diamond", "a", "b"), case("Diamond", "c")])
        assert [s for s, _ in again[:2]] == [s for s, _ in first] and memo.shared == 2
        assert build.asked == [["Ruby", "Sapphire"], ["Diamond"]]
        again[0][1]["n"] = 99  # (a copy: the next reader sees PoB's answer)
        assert build._deltas("itemDeltas", [case("Emerald", "a")])[0][1] == {"n": 0}
        assert build.ticks == 1  # (a batch answered whole still checks the clock)
        asked = len(build.asked)
        for other in (case("Diamond", "a", slot="Jewel 2"), case("Diamond", "a", extra={"x": 1}), case("Time-Lost Diamond", "a"),
                      {"slot": "Jewel 1", "raw": raw("Diamond", "a", rarity="Magic")}):
            build._deltas("itemDeltas", [other])
        assert len(build.asked) == asked + 4
        build._deltas("nodeDeltas", [case("Diamond", "a")])
        build._deltas("itemDeltas", [case("Diamond", "a")], fill_from_base=True)
        assert len(build.asked) == asked + 6  # (another what-if, or another way of asking: never shared)
    assert "_deltas" not in vars(build)


def test_a_moved_model_state_is_never_answered_from_another_and_a_state_found_again_is():
    build = FakeSharedBuild()
    with module.SharedScores(build) as memo:
        build._deltas("itemDeltas", [case("Ruby", "a")])
        build.rescored += 3  # (a re-trial that left the models where they were)
        build._deltas("itemDeltas", [case("Diamond", "a")])
        assert memo.shared == 1
        build.mods.append("moved")
        build.commits += 1
        build._deltas("itemDeltas", [case("Diamond", "a")])
        assert memo.shared == 1 and len(memo.kept) == 2
        build.mods.pop()
        build.commits += 1
        build._deltas("itemDeltas", [case("Emerald", "a")])
        assert memo.shared == 2
        build.objective.factor = 0.5  # (the objective's own numbers are part of the state)
        build.commits += 1
        build._deltas("itemDeltas", [case("Emerald", "a")])
        assert memo.shared == 2


def test_sharing_acts_with_the_plain_diamond_alone(monkeypatch):
    jewels = module.Jewels.__new__(module.Jewels)
    jewels.build = FakeSharedBuild()
    seen: list = []
    jewels._build_rare = lambda slot, deadline, required, bases: seen.append("_deltas" in vars(jewels.build))
    for diamond, union, bases in ((False, True, None), (True, True, ("Ruby",)), (True, False, None), (True, True, None)):
        monkeypatch.setattr(module, "PLAIN_DIAMOND", diamond)
        monkeypatch.setattr(module, "DIAMOND_UNION", union)
        jewels.build_rare("Jewel 1", 0.0, bases=bases)
    assert seen == [False, False, False, True]


def test_the_shared_scores_make_the_same_jewel_with_the_same_numbers(diamond_search, monkeypatch):
    from builder import clock

    jewels, build = diamond_search.jewels, diamond_search.build
    monkeypatch.setattr(module, "PLAIN_DIAMOND", True)
    slot = jewels.slot(jewels.sockets()[0])
    whole = type(build).item_deltas
    made = {}
    for union in (False, True):
        monkeypatch.setattr(module, "DIAMOND_UNION", union)
        for _ in range(4):
            build.reassume()
        jewels._ranked = {}
        trace: list = []

        def item_deltas(cases):
            found = whole(build, cases)
            trace.extend((c["raw"], s) for c, (s, _) in zip(cases, found))
            return found

        monkeypatch.setattr(build, "item_deltas", item_deltas, raising=False)
        before = build.evals
        option = jewels.build_rare(slot, clock.now() + 600)
        made[union] = (option, trace, build.evals - before)
    assert made[True][:2] == made[False][:2]  # (the jewel, its price and route, and every what-if's score)
    print("PROBE union", made[False][2], made[True][2])
    assert made[True][2] < 0.8 * made[False][2]
