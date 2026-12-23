"""(ITEMS30's tests) Search contexts with prices written by hand. A context makes its game data anew each time (3 s of ledger
text); these tests only read it, so they share one copy, and a context asked for twice is the same one."""

from __future__ import annotations

import json
from functools import lru_cache
from unittest import mock

from builder.request.schema import BuildRequest
from builder.search import context as context_module


@lru_cache(maxsize=None)
def game_data():
    return context_module.preview_data(BuildRequest.model_validate({"name": "t", "level": 92}))


def context(divines: float | None, prices: dict[str, float] | None = None, **request) -> context_module.Context:
    """`prices`: {unique: divines}, each with 100 listings. `request`: the form's other fields (level 92 unless given)."""
    budget = {} if divines is None else {"divines": divines}
    return _context(json.dumps([{"name": "t", "level": 92, "budget": budget, **request}, prices or {}], sort_keys=True))


@lru_cache(maxsize=None)
def _context(key: str) -> context_module.Context:
    request, prices = json.loads(key)
    payload = context_module.make_payload(BuildRequest.model_validate(request))
    payload["unique_prices"] = {name: [price, 100] for name, price in prices.items()}
    data = game_data()
    with mock.patch.object(context_module, "preview_data", lambda _: data):
        return context_module.Context(payload)
