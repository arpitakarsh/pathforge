"""Deterministic logic package for PATHFORGE stage_00_shared_foundation.

Pure Python 3 (standard library + NetworkX). Zero LLM calls, zero persistence.
Exposes the deterministic algorithm submodules:

    deterministic_logic.errors
    deterministic_logic.models
    deterministic_logic.graph
    deterministic_logic.mastery
    deterministic_logic.scheduling
    deterministic_logic.spaced_repetition
"""

from . import errors, models  # noqa: F401  (submodule access)

__all__ = ["errors", "models"]
