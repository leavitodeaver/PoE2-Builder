"""(SEARCHB31; AUDIT89 A67-203) Sources.worth's what-if for a charge kind the build holds none of (SEARCHB30's
NEW_CHARGE_WORTH) runs only where the build uses that kind: charges have no inherent benefit (the game's KeywordPopups
"Charges"), so a build whose gems and lines name none gains nothing from them. Pure."""
from types import SimpleNamespace

import pytest

from builder.search import sources
from builder.search.sources import Sources, charge_kinds_used


def test_charge_kinds_used_reads_texts_and_skill_types():
    assert charge_kinds_used(["Supported Skills will consume a Frenzy Charge on use if possible"]) == {"Frenzy"}
    assert charge_kinds_used([], ["SkillConsumesPowerChargesOnUse"]) == {"Power"}
    assert charge_kinds_used(["+1 to Maximum Endurance, Frenzy and Power Charges"]) == {"Power", "Frenzy", "Endurance"}
    assert charge_kinds_used(["Consume all your Charges to deal more damage"]) == {"Power", "Frenzy", "Endurance"}
    assert charge_kinds_used([], ["ConsumesCharges"]) == {"Power", "Frenzy", "Endurance"}
    # flask / charm / infusion charges are not Power / Frenzy / Endurance Charges
    assert charge_kinds_used(["Flasks gain 2 charges per second", "25% increased Charm Charges gained",
                              "Gain an Elemental Infusion", "+10 to maximum Infusion charges"]) == set()
    assert charge_kinds_used(["Deals 30% more damage", ""]) == set()


class _Build:
    def __init__(self, gems, lines, config_log):
        self._gems, self._lines, self.log = gems, lines, config_log
        self.score = 1.0

    def groups(self):
        return [{"gems": [{"name": n} for n in self._gems]}]

    def call(self, name, **kw):
        if name == "sourceLines":
            return {"lines": [{"text": t} for t in self._lines]}
        if name == "stats":
            return {f: 3 for f in kw.get("fields", [])}
        if name == "getConfig":
            return {"input": {}}
        raise AssertionError(name)

    def set_config(self, cfg):
        self.log.append(cfg)
        on = any(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in cfg.values())
        self.score = 2.0 if on else 1.0


def _sources(gem_names, lines, monkeypatch):
    log = []
    gems = {"Ferocity": {"description": "Supported Skills will consume a Frenzy Charge on use if possible"},
            "Arc": {"description": "An arc of Lightning", "skillTypes": ["Spell", "Lightning"]}}
    me = SimpleNamespace(build=_Build(gem_names, lines, log), ctx=SimpleNamespace(all_gems=gems, gems=gems),
                         conditions=SimpleNamespace(active={}), possible=lambda c: True)
    me.charges_used = lambda: Sources.charges_used(me)
    # (TRAIN179e, with model10 8d28fb4ff: MODEL21's starved-charge what-if answers None = not starved, so the use gate
    # in front of SEARCHB30's no-source what-if is the one checked)
    me.starved_charge_gain = lambda *a: None
    # (only the charge conditions)
    monkeypatch.setattr(sources, "CONDITIONS", [c for c in sources.CONDITIONS if c.var in sources.CHARGE_OVERRIDES])
    return me, log


def test_a_build_naming_no_charge_runs_no_charge_whatif(monkeypatch):
    me, log = _sources(["Arc"], ["10% increased Spell Damage"], monkeypatch)
    assert Sources.worth(me) == []
    assert log == []  # (no what-if at all)


def test_a_frenzy_user_values_frenzy_only(monkeypatch):
    me, log = _sources(["Arc", "Ferocity"], [], monkeypatch)
    got = Sources.worth(me)
    assert [c.var for _, c in got] == ["overrideFrenzyCharges"]
    assert got[0][0] == pytest.approx(1.0)


def test_the_gate_switch(monkeypatch):
    me, log = _sources(["Arc"], [], monkeypatch)
    monkeypatch.setattr(sources, "CHARGE_USE_GATE", False)
    assert {c.var for _, c in Sources.worth(me)} == set(sources.CHARGE_OVERRIDES)
