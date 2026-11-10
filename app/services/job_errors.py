"""Explicit structural failure contract for the existing pipeline worker."""


class TerminalJobError(RuntimeError):
    """Retrying unchanged persisted inputs cannot repair this job."""
