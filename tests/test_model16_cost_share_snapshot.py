"""R10 MODEL16 (the manager 17:58): the cost shares mana_cap leaves on the Build (cost_cap_paid, main_cost_share,
totem_placing_spend: objective.cost_paid's inputs, published by added_stats) go with the search's saved state, so a
restore after a rejected trial never scores with the trial's shares. Pure."""
from types import SimpleNamespace

from builder.search.inner import Search


def _state_search():
    objective = SimpleNamespace(**{k: None for k in Search.SCORING_FIELDS})
    build = SimpleNamespace(objective=objective, cost_cap_paid=0.4, main_cost_share=0.5, totem_placing_spend=12.0)
    return SimpleNamespace(build=build, assumptions=SimpleNamespace(**{k: None for k in Search.ASSUMPTION_FIELDS}),
                           conditions=SimpleNamespace(uptimes={}, found_uptimes=None), uptime_cache={},
                           uptime_floor={}, uptime_rows=[], play_notes={}, press_rows={}, upkeep_rows={},
                           upkeep_dropped={}, SCORING_FIELDS=Search.SCORING_FIELDS,
                           ASSUMPTION_FIELDS=Search.ASSUMPTION_FIELDS, BUILD_FIELDS=Search.BUILD_FIELDS)


def test_a_restore_puts_back_the_cost_shares_of_the_state_it_restores():
    search = _state_search()
    saved = Search._scoring_state(search)
    search.build.cost_cap_paid, search.build.main_cost_share, search.build.totem_placing_spend = 0.9, 1.0, 0.0  # (trial)
    Search._put_scoring_state(search, saved)
    assert (search.build.cost_cap_paid, search.build.main_cost_share, search.build.totem_placing_spend) == (0.4, 0.5, 12.0)


def test_a_state_saved_before_any_cap_pass_restores_to_the_defaults():
    search = _state_search()
    for k in ("cost_cap_paid", "main_cost_share", "totem_placing_spend"):
        delattr(search.build, k)
    saved = Search._scoring_state(search)
    search.build.cost_cap_paid = 0.2  # (a trial's cap pass)
    Search._put_scoring_state(search, saved)
    assert getattr(search.build, "cost_cap_paid", 1.0) == 1.0  # (dropped: state.added_stats reads its default 1)
