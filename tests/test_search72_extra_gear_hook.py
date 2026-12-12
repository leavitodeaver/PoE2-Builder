"""(SEARCH72; the manager 9 Dec 21:53: SEARCHB24's close-the-gap step runs only through SEARCH-B's hook a350b98f9) The
hook landed guarded as 5c1ea00cb: Search.blocks passes its steps through gear.with_extra_gear_pass when gear.py has it,
so SEARCHB24's f79c227e9 (which appends "close gap") runs at each pass's end the moment its gear.py lands; without it the
steps are as before. Pure (test_search71_empty_gear_first's stub)."""
from tests.test_search71_empty_gear_first import _run


def test_the_hook_appends_what_gear_returns(monkeypatch):
    from builder.search import gear

    seen = {}

    def hook(steps, g, deadline, full):
        seen.update(deadline=deadline, full=full, names=[s[0] for s in steps])
        return [*steps, ("close gap", lambda *a: False, (deadline,))]

    monkeypatch.setattr(gear, "with_extra_gear_pass", hook, raising=False)
    phases, _, _ = _run(monkeypatch, [], resume=None)
    assert phases[-1] == "close gap" and seen["deadline"] == 100.0 and "gear" in seen["names"]


def test_without_the_hook_the_steps_are_as_before(monkeypatch):
    from builder.search import gear

    monkeypatch.delattr(gear, "with_extra_gear_pass", raising=False)
    phases, _, _ = _run(monkeypatch, [], resume=None)
    assert "close gap" not in phases and phases[0] == "gear"
