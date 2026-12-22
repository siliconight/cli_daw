from __future__ import annotations

# Exit codes are part of the CLI contract.
USAGE, INVALID, BLOCKED, PLUGIN, IO = 2, 3, 4, 5, 6


class DawError(Exception):
    """A failure the user can act on."""

    def __init__(self, code: str, message: str, hint: str = "", exit_code: int = INVALID):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.exit_code = exit_code
