"""The 1.0 rules switch (THE USER, 8 Dec 2026: "start building 1.0 changes in now").

Path of Exile 2 1.0 (11 Dec 2026) changes many mechanics (scratch/manager/research/patchnotes/1.0.0.md). Every 1.0 change in
the tool asks on(): True, the default, means the 1.0 rules; POE2_RULES=0.5 in the environment means 0.5's rules (imported
0.5 builds, regression tests). This file is byte-identical on every R10 branch (the manager's PLAN_R10.md), so merges never
conflict on it: never edit it; ask the manager.
"""
import os


def on() -> bool:
    """True (the 1.0 rules) unless the environment sets POE2_RULES=0.5."""
    return os.environ.get("POE2_RULES", "1.0").strip() != "0.5"
