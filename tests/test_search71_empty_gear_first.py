"""SEARCH71 (SEARCHT1's bt9 diagnosis via the manager 9 Dec 16:49 / 21:10): a task resuming its pass past 'gear' while
gear slots are empty builds those slots first (Gear.gear_round's `only`), once per line, carried in the line's state;
POE2_SEARCH_EMPTY_GEAR_FIRST=0 is the old pass. Pure (the stub of test_search37)."""
from types import SimpleNamespace


def _run(monkeypatch, empty, done=False, resume="supports", on=True, gear_first=False):
    from builder import clock
    from builder.search import inner

    monkeypatch.setattr(clock, "now", lambda: 0.0)
    monkeypatch.setattr(inner, "PERSIST_LINES", True)
    monkeypatch.setattr(inner, "EMPTY_GEAR_FIRST", on)
    monkeypatch.setattr(inner, "GEAR_FIRST", gear_first)
    monkeypatch.setattr(inner, "GEAR_FIRST_EMPTY", gear_first)
    ran = []

    def step(phase, fn, *args):
        ran.append((phase, args))
        return False

    fake = lambda *a, **k: None
    blocks = SimpleNamespace(**{n: fake for n in (
        "gear_round", "ascendancy_round", "optimize_supports", "grow", "attributes_round", "jewel_round", "round",
        "optimize_persistent", "granted_meta_round", "meta_round", "meta_spell_round", "totem_round", "mark_round",
        "mirage_round", "roar_round", "swap_round", "weaver_round")}, resume=None)  # (no cut full round: the rule doesn't need one)
    search = SimpleNamespace(passes=0, passes_done=0, line_passes=1, resume_step=resume, resume_sweep=True,
                             current_step=None, kicked=set(), build=SimpleNamespace(equipped={}),
                             gear=blocks, tree=blocks, gems=blocks, jewels=blocks, sources=blocks,
                             conditions_round=fake, weapon_set_round=fake, tree_rebuild=fake, press_round=fake,
                             skeleton=SimpleNamespace(swap=False), step=step, empty_gear_done=done,
                             gear_census=lambda: {"empty": empty, "resume": None})
    inner.Search.blocks(search, deadline=100.0)
    return [p for p, _ in ran], ran, search


def test_a_resumed_pass_builds_the_empty_slots_first_once(monkeypatch):
    phases, ran, search = _run(monkeypatch, ["Gloves", "Ring 1", "Belt"])
    assert phases[:2] == ["gear", "supports"]
    deadline, full, only = ran[0][1]
    assert full is True and only == ["Gloves", "Ring 1", "Belt"] and 0 < deadline < 100.0  # (GEAR_SHARE of the task)
    assert search.empty_gear_done is True
    # the line's next task: done, so the pass resumes as before
    assert _run(monkeypatch, ["Gloves"], done=True)[0][0] == "supports"


def test_nothing_changes_without_empty_slots_a_resume_off_or_another_mode(monkeypatch):
    assert _run(monkeypatch, [])[0][0] == "supports"
    _, _, fresh = _run(monkeypatch, ["Gloves"], resume=None)  # (a new pass starts at its own gear step: not this rule)
    assert fresh.empty_gear_done is False
    assert _run(monkeypatch, ["Gloves"], on=False)[0][0] == "supports"
    # a POE2_SEARCH_GEAR_FIRST mode keeps its own rule (it needs a cut round: none here, so no gear first)
    assert _run(monkeypatch, ["Gloves"], gear_first=True)[0][0] == "supports"


def test_the_flag_rides_in_the_lines_state():
    import inspect
    from builder.search import inner

    src = inspect.getsource(inner.Search)
    assert '"empty_gear": self.empty_gear_done' in src and 'line.get("empty_gear")' in src
