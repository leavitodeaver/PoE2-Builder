"""TRAIN185 (the manager's 16 Dec 21:19 merge note, READY 02:45's condition): gem-10 5be9b4323 (r10_gemr1.support_consumers,
GEMR16) and mech-r1 0468f9d49 (conditions.runtime_charge_consumers, MECHR11) both add run-time charge consumers to
Conditions.evidence's consumer scan. On the merged tree a skill both name (a Ferocity-supported Sword Slash: GEMR16 from
the support's data, MECHR11 from PoB's run-time chargeConsumes) is ONE consumer with ONE rate, and a consume-all skill
named twice is split once. Pure."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest

from builder.search import conditions
from builder.search import r10_gemr1


def _scan_source() -> str:
    src = inspect.getsource(conditions.Conditions.evidence)
    start = src.index("gemr16_sc.support_consumers")
    return src[start:src.index("_ngamahu_skills", start)]


def test_both_scans_name_the_same_ferocity_skill():
    groups = [{"enabled": True, "gems": [{"name": "Sword Slash"}, {"name": "Ferocity"}]}]
    gem10 = r10_gemr1.support_consumers(groups, {"Sword Slash": ["Attack", "Damage", "Melee"]})
    rows = [{"name": "Sword Slash", "chargeConsumes": {"Frenzy": True}}]
    mech = conditions.runtime_charge_consumers(SimpleNamespace(call=lambda name, **kw: {"skills": rows}))
    assert gem10 == {"Frenzy": ["Sword Slash"]} and mech == [("Sword Slash", ["Frenzy"], [])]


def test_the_merged_scan_adds_a_name_only_once():
    part = _scan_source()
    assert "runtime_charge_consumers(self.build)" in part  # (both blocks are in the merged scan, gem-10's first)
    # every add in both blocks is guarded by the name not being a consumer of that kind yet: the first block's
    # rate stands, the second adds nothing for it
    adds = part.count("consumers.setdefault(kind, {})[name] =")
    guards = part.count("if name not in (consumers.get(kind) or {}):")
    assert adds == 2 and guards == 2


def test_replayed_scan_counts_one_rate_per_consumer():
    """The two blocks' add rule replayed on their real outputs: one Frenzy consumer, its uses once."""
    consumers: dict[str, dict[str, float]] = {}
    groups = [{"enabled": True, "gems": [{"name": "Sword Slash"}, {"name": "Ferocity"}]}]
    rows = [{"name": "Sword Slash", "chargeConsumes": {"Frenzy": True}}]
    for kind, names in r10_gemr1.support_consumers(groups, {"Sword Slash": ["Attack"]}).items():
        for name in names:
            if name not in (consumers.get(kind) or {}):
                consumers.setdefault(kind, {})[name] = 1.5
    for name, kinds, _every in conditions.runtime_charge_consumers(SimpleNamespace(call=lambda n, **k: {"skills": rows})):
        for kind in kinds:
            if name not in (consumers.get(kind) or {}):
                consumers.setdefault(kind, {})[name] = 9.9
    assert consumers == {"Frenzy": {"Sword Slash": 1.5}}


def test_a_consume_all_named_by_both_lists_is_split_once():
    kind = next(k for k, v in conditions.CONSUMES_ALL.items() if v)
    name = next(iter(conditions.CONSUMES_ALL[kind]))
    once = conditions.consume_all_split({name: 0.5, "Other": 0.1}, kind, 1.0, 3)
    twice = conditions.consume_all_split({name: 0.5, "Other": 0.1}, kind, 1.0, 3, extra=[name, name])
    assert list(twice) == [name] and twice[name][0] == pytest.approx(once[name][0])
