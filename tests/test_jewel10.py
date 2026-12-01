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
