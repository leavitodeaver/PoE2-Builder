"""(MECHD34; TRAIN176's bisect: first bad a7e6d5021) the side Orb of Storms "cast near it" row puts the build back
EXACTLY (Build.snapshot / restore), not by one more settle that drifted 44.0596 -> 44.0579."""
import pytest

from tests.test_engine_models import engine, spark_with  # noqa: F401


def test_the_orb_row_puts_the_build_back_exactly(engine):  # noqa: F811
    from builder.search import play_guide

    search = spark_with(engine, [])
    build = search.build
    build.call("setGroup", gems=[{"name": "Orb of Storms", "level": 20}], fullDPS=True)
    build.objective.base_full = True
    build.refresh()
    search.settle()
    search.settle()
    headline = build.objective.dps(build.stats)
    row = play_guide.orb_near_row(search, headline)
    after = build.objective.dps(build.stats)
    print("PROBE headline", headline, "after", after, "row", row and (row["dps_with"], row["dps_without"]),
          "drifts", build.drifts)
    assert row is not None and 0 < row["dps_without"] < headline
    assert after == pytest.approx(headline, rel=1e-9, abs=1e-9)


def test_the_old_put_back_settle_for_the_record(engine):  # noqa: F811
    """(the A/B: the same row put back by one more settle, the pre-fix path; printed, not asserted)"""
    from builder.search import play_guide

    search = spark_with(engine, [])
    build = search.build
    build.call("setGroup", gems=[{"name": "Orb of Storms", "level": 20}], fullDPS=True)
    build.objective.base_full = True
    build.refresh()
    search.settle()
    search.settle()
    headline = build.objective.dps(build.stats)
    build.snapshot = None  # (shadowed: orb_near_row falls back to the settle)
    play_guide.orb_near_row(search, headline)
    print("PROBE old path headline", headline, "after", build.objective.dps(build.stats))
