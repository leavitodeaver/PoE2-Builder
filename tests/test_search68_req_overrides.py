"""SEARCH68 (COV78's Jarngreipr via the manager 9 Dec 00:34): a model's lowered attribute requirement applies only while
PoB's own requirement still reads the number it was computed from, so a later what-if or commit that raises the
requirement is never read as met. Pure."""
from builder.search import state
from builder.search.objective import REQ_OVERRIDES_FIELD, Objective, with_req_overrides


def test_the_lowered_need_applies_while_pobs_number_is_the_one_it_came_from():
    stats = {"ReqStr": 155, "Str": 120, REQ_OVERRIDES_FIELD: {"ReqStr": (155, 98)}}
    assert with_req_overrides(stats)["ReqStr"] == 98
    assert with_req_overrides(stats)["ReqStr"] == 98  # (prepare twice: the same)


def test_a_change_that_raises_the_requirement_reads_pobs_own_number():
    stats = {"ReqStr": 210, "Str": 120, REQ_OVERRIDES_FIELD: {"ReqStr": (155, 98)}}  # (a new gem needs 210 Str)
    assert Objective.prepare(stats)["ReqStr"] == 210


def test_the_build_hands_its_overrides_to_every_reading():
    b = state.Build.__new__(state.Build)
    b.recovery_sources, b.extra_stats, b.boss_stats = {}, {}, {}
    assert REQ_OVERRIDES_FIELD not in b.added_stats()
    b.req_overrides = {"ReqInt": (90, 40)}
    assert b.added_stats()[REQ_OVERRIDES_FIELD] == {"ReqInt": (90, 40)}
    assert Objective.prepare({"ReqInt": 90, **b.added_stats()})["ReqInt"] == 40
