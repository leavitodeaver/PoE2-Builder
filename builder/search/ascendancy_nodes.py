"""(UI7; BUILDTEST4, the manager 10 Dec 16:08) The ascendancy passives a finished build took, for the result view.

PoB's ascendancies: the allocated nodes of the build's facts (bridge 'facts': spec.allocNodes, each with its
ascendancyName and type), the start node left out. The 1.0 ascendancies the preview modules apply (virtual: no tree
nodes in PoB 0.5): read, never changed, from each module's own allocation (master_at_arms / knight lines_of, the
Shadow's nodes_of). Pure on the build's state: no PoB call beyond the facts already read.
"""
from __future__ import annotations

from typing import Any


def names(build: Any, facts: dict) -> list[dict]:
    """[{name, type, virtual}] in the tree's order (PoB) or the module's (virtual); [] when the build has none."""
    asc = getattr(build, "virtual_ascendancy", None)
    if asc:
        return [{"name": n, "type": "Notable", "virtual": True} for n in _virtual(build, asc)]
    from builder.data import quest_nodes

    out = []
    for p in facts.get("passives") or []:
        if p.get("ascendancy") and p.get("type") != "AscendClassStart" and p.get("name"):
            entry = {"name": p["name"], "type": p.get("type") or "Normal", "virtual": False}
            # (QUEST1; THE USER 14 Dec, "Offer them, labelled") a node the game hides until a quest is done says so
            if (lock := quest_nodes.lock_for(p.get("id"), p["name"], p["ascendancy"])) is not None:
                entry.update(ascendancy=p["ascendancy"], quest=quest_nodes.label(lock))
            out.append(entry)
    return out


def _virtual(build: Any, asc: str) -> list[str]:
    from builder.preview import knight, master_at_arms

    try:
        if asc == master_at_arms.ASCENDANCY:
            return list(dict.fromkeys(node for node, _t, _p in master_at_arms.lines_of(master_at_arms.allocation(build))))
        if asc == knight.ASCENDANCY:
            return list(dict.fromkeys(node for node, _t, _p in knight.lines_of(knight.allocation(build))))
        module = master_at_arms.virtual_module(ascendancy=asc)
        if module is not None and hasattr(module, "nodes_of"):
            return sorted(module.nodes_of(build, asc) or [])
    except Exception:  # a listing only: a module's change never breaks the result
        return []
    return []
