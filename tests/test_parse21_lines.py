"""PARSE21 (19 Dec 2026): Coagulation's "N% more Area of Effect of Ground Surfaces you create" widens the Blood Grounds
Rivers of Blood reads (models.widen_blood_grounds; MECHR38 FOR parse-3). Pure: no PoB."""
from __future__ import annotations

import inspect
import math

import pytest

from builder.search import assumptions, models

COAG = "20% more Area of Effect of Ground Surfaces you create"


def test_coagulation_widens_each_blood_ground_by_the_root_of_its_area():
    uses = {"Blade Plunge (from Blood Stance)": (0.5, "stance", 4.0, 2.0),
            "Blood Nova": (0.25, "nova", 4.0, 1.6)}
    out = models.widen_blood_grounds(uses, [COAG])
    k = math.sqrt(1.2)
    assert out["Blade Plunge (from Blood Stance)"][3] == pytest.approx(2.0 * k)
    assert out["Blood Nova"][3] == pytest.approx(1.6 * k)
    assert out["Blood Nova"][:1] == (0.25,) and out["Blood Nova"][2] == 4.0
    assert "x1.095 radius" in out["Blood Nova"][1]
    # the wider ground covers more of the pack, so more kills land on it (capped at the pack)
    assert models.blood_ground_share(out)[0] > models.blood_ground_share(uses)[0]


def test_no_coagulation_leaves_the_grounds_and_vaal_fields_are_not_widened():
    uses = {"Blade Plunge (from Blood Stance)": (0.5, "stance", 4.0, 2.0),
            models.VAAL_FIELDS_KEY: (0.3, "fields", 1.0, models.VAAL_FIELD_RADIUS),
            "old 2-tuple": (0.1, "no radius")}
    assert models.widen_blood_grounds(uses, ["Some other line"]) is uses
    out = models.widen_blood_grounds(uses, [COAG, COAG])
    assert out[models.VAAL_FIELDS_KEY] == uses[models.VAAL_FIELDS_KEY]
    assert out["old 2-tuple"] == uses["old 2-tuple"]
    assert out["Blade Plunge (from Blood Stance)"][3] == pytest.approx(2.0 * math.sqrt(1.44))


def test_the_rivers_block_widens_its_grounds_before_scoring_them():
    src = inspect.getsource(assumptions)
    i = src.index("rb_uses = models.widen_blood_grounds(")
    assert i < src.index("models.blood_ground_share(rb_uses)")
    assert src.index("rb_uses[models.VAAL_FIELDS_KEY]") < i
