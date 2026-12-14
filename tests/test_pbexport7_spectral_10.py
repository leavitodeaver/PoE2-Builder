"""PBEXPORT7 (F40 sweep): Spectral Volley's 1.0 stats (own projectiles 0, Spectral -20; 0.5: -60 / +20) are read as
they are: a 0 is not the 0.5 default (an OVERCOUNT x2.5 over the overlay)."""
from types import SimpleNamespace

import pytest

from builder.search import models


def _main(own, more):
    stats = {k: v for k, v in ((models.SPECTRAL_OWN_STAT, own), (models.SPECTRAL_MORE_STAT, more)) if v is not None}
    return SimpleNamespace(support_stats=stats)


def test_1_0_stats_read_as_they_are(monkeypatch):
    monkeypatch.setattr(models, "support_part_scale", lambda main, part: ({}, []))
    assert models.spectral_strength(_main(0, -20)) == pytest.approx(0.8)
    assert models.spectral_strength(_main(-60, 20)) == pytest.approx(3.0)
    assert models.spectral_strength(_main(None, None)) == pytest.approx(3.0)  # (missing: 0.5's defaults)
