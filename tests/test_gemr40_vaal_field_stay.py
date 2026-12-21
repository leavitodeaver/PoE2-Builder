"""(GEMR40, GEMR39's open item: a possible OVERCOUNT, UNVERIFIED) Vaal Standard's Blood Fields are 2 m (game 27491293);
where they form isn't in the game data, so the headline keeps the boss in a field while the Banner stands and the
reading where each field forms at the boss and the boss walks out of its 2 m is a ROW (conditions.ground_stay)."""
from __future__ import annotations

from builder.preview import knight
from builder.search import conditions


def test_the_row_reads_the_boss_walking_out_of_a_2_m_field(monkeypatch):
    seen = {}

    def stay(stats, radius, seconds, per_second, still=0.0):
        seen.update(radius=radius, seconds=seconds, per_second=per_second)
        return 0.5, 0.4, "how"

    monkeypatch.setattr(conditions, "ground_stay", stay)
    row = knight.vaal_stay_row({"Speed": 1.0}, [{"stands": 6.0}, {"stands": 10.0}], 0.125, 100.0)
    assert seen == {"radius": 2.0, "seconds": 10.0, "per_second": 0.125}
    assert "x0.50 = 50.0 DPS" in row and "x0.40 = 40.0" in row and "UNVERIFIED" in row


def test_no_row_without_stats_damage_or_a_change(monkeypatch):
    monkeypatch.setattr(conditions, "ground_stay", lambda *a, **k: (1.0, 1.0, ""))
    assert knight.vaal_stay_row({"Speed": 1.0}, [{"stands": 6.0}], 0.125, 100.0) == ""
    assert knight.vaal_stay_row(None, [{"stands": 6.0}], 0.125, 100.0) == ""
    assert knight.vaal_stay_row({"Speed": 1.0}, [{"stands": 6.0}], 0.125, 0.0) == ""
    monkeypatch.setattr(conditions, "ground_stay", lambda *a, **k: 1 / 0)
    assert knight.vaal_stay_row({"Speed": 1.0}, [{"stands": 6.0}], 0.125, 100.0) == ""
    assert knight.VAAL_FIELD_RADIUS == 2.0
