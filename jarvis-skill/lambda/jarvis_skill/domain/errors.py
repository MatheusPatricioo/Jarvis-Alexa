from __future__ import annotations


class PublishError(RuntimeError):
    """The command could not reach the broker."""
