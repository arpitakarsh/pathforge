"""Deterministic logic error types."""

from __future__ import annotations


class DeterministicLogicError(Exception):
    """Base error for the deterministic logic component."""


class InvalidInputError(DeterministicLogicError):
    """Raised when input validation fails."""


class InvalidGraphError(DeterministicLogicError):
    """Raised when the prerequisite graph is structurally invalid."""


class CycleDetectedError(DeterministicLogicError):
    """Raised when a cycle is detected during topological sort."""

    def __init__(self, cycles: list[list[str]]):
        self.cycles = cycles
        super().__init__(f"Graph contains {len(cycles)} cycle(s): {cycles}")


class InfeasibleScheduleError(DeterministicLogicError):
    """Raised when a schedule cannot fit within the time budget."""

    def __init__(self, unscheduled: list[str], reason: str):
        self.unscheduled = unscheduled
        self.reason = reason
        super().__init__(f"Infeasible schedule: {reason}. Unscheduled: {unscheduled}")


class MasteryError(DeterministicLogicError):
    """Raised when mastery update input is invalid."""
