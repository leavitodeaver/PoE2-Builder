"""SEARCHB30 (SYNERGY8's route via the manager 12 Dec 09:00): Sources.worth values a charge kind the build holds none of
yet, so a gear / passive / persistent source of it gets a real trial; the config is put back after. Pure."""
from types import SimpleNamespace

from builder.search import sources
from builder.search.sources import Sources


class FakeBuild:
    def __init__(self):
        self.config = {}
        self.score = -10.0

    def call(self, method, **kw):
        if method == "stats":
            return {f: 3 for f in kw["fields"]}
        return {"input": dict(self.config)}

    def set_config(self, changes):
        self.config.update(changes)
        on = self.config.get("usePowerCharges") and self.config.get("overridePowerCharges")
        self.score = -10.0 + (0.5 if on else 0.0)


def _sources(build):
    return SimpleNamespace(build=build, conditions=SimpleNamespace(active={}),
                           possible=lambda c: c.var == "overridePowerCharges",
                           charges_used=lambda: {"Power"},  # (SEARCHB31's A67-203 gate: a build that uses Power Charges)
                           # (TRAIN179d, with model10 8d28fb4ff: MODEL21's starved-charge what-if answers None = not
                           # starved, so SEARCHB30's no-source path is the one checked)
                           starved_charge_gain=lambda *a: None)


def test_a_charge_kind_with_no_source_yet_is_worth_a_source():
    build = FakeBuild()
    found = Sources.worth(_sources(build))
    assert [c.var for _, c in found] == ["overridePowerCharges"]
    assert found[0][0] == 0.5
    assert build.config == {"usePowerCharges": False, "overridePowerCharges": False} and build.score == -10.0


def test_the_switch_turns_it_off(monkeypatch):
    monkeypatch.setattr(sources, "NEW_CHARGE_WORTH", False)
    assert Sources.worth(_sources(FakeBuild())) == []
