"""ITEMS28 (the manager 18 Dec, an OVERCOUNT): under the 1.0 rules a cultivated outcome takes the data in use's numbers
where its mod keeps the same wording (cultivated.json is 0.5's); The Flesh Poppet's added Physical is (41-47) to (53-61)."""
from __future__ import annotations

import json

import pytest

from builder.search import cultivated
from builder.search.cultivated import _data_lines_10, _data_numbers_10

POPPET = ("The Flesh Poppet", "UniqueMutatedVaalLocalPhysicalDamage")


def _outcome(rules: str, monkeypatch) -> dict:
    monkeypatch.setenv("POE2_RULES", rules)
    found = [o for o in cultivated.uniques().get(POPPET[0], {}).get("outcomes", []) if o["mod"] == POPPET[1]]
    if not found:
        pytest.skip("no Flesh Poppet outcome")
    return found[0]


def test_the_flesh_poppet_reads_1_0s_numbers(monkeypatch):
    from builder.data import data_dir

    monkeypatch.setenv("POE2_RULES", "1.0")
    if POPPET[1] not in _data_lines_10(str(data_dir())):
        pytest.skip("no 1.0 data dump")
    o = _outcome("1.0", monkeypatch)
    assert o["lines"] == ["Adds (41-47) to (53-61) Physical Damage"]
    assert o["stats"] == [["local_minimum_added_physical_damage", 41, 47], ["local_maximum_added_physical_damage", 53, 61]]
    o = _outcome("0.5", monkeypatch)
    assert o["lines"] == ["Adds (65-73) to (83-91) Physical Damage"]


def test_the_adorned_stays_at_3_29(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    found = [o for o in cultivated.uniques()["The Adorned"]["outcomes"]
             if o["mod"] == "UniqueMutatedVaalCorruptedRareJewelModEffect"]
    assert found and found[0]["lines"][0].startswith("(3-29)%")


def test_only_same_wording_takes_the_datas_numbers():
    o = {"mod": "M", "lines": ["Adds (65-73) to (83-91) Physical Damage"], "pob_reads": True,
         "stats": [["a", 65, 73], ["b", 83, 91]], "pob_unread_lines": ["Adds (65-73) to (83-91) Physical Damage"]}
    out = _data_numbers_10(o, {"M": ["Adds (41-47) to (53-61) Physical Damage"]})
    assert out["lines"] == ["Adds (41-47) to (53-61) Physical Damage"]
    assert out["stats"] == [["a", 41, 47], ["b", 53, 61]]
    assert out["pob_unread_lines"] == ["Adds (41-47) to (53-61) Physical Damage"]
    # reworded, absent or equal: as it is
    assert _data_numbers_10(o, {"M": ["Adds (41-47) to (53-61) Fire Damage"]}) is o
    assert _data_numbers_10(o, {}) is o
    assert _data_numbers_10(o, {"M": list(o["lines"])}) is o
    # a negative low end and a plain number
    r = {"mod": "R", "lines": ["+(-60-60)% to Lightning Resistance", "5% more X"], "stats": [["r", -60, 60], ["x", 5, 5]]}
    out = _data_numbers_10(r, {"R": ["+(-40-40)% to Lightning Resistance", "4% more X"]})
    assert out["stats"] == [["r", -40, 40], ["x", 4, 4]]


def test_no_dump_reads_nothing(tmp_path):
    assert _data_lines_10(str(tmp_path / "none")) == {}
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "mods.json").write_text(json.dumps({"pools": {"Exclusive": [{"id": "M", "1": "a"}]}}), encoding="utf-8")
    assert _data_lines_10(str(tmp_path)) == {"M": ["a"]}
