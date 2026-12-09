"""Typed tool failure codes (TOOL-CONTRACT error set, plus gateway-local codes
for unknown/disabled/oversized outcomes that the contract requires rejecting)."""

UNKNOWN_TOOL = "UNKNOWN_TOOL"
INVALID_ARGUMENT = "INVALID_ARGUMENT"
UNAUTHORIZED = "UNAUTHORIZED"
NOT_FOUND = "NOT_FOUND"
DATA_INCOMPLETE = "DATA_INCOMPLETE"
CONFLICT = "CONFLICT"
TIMEOUT = "TIMEOUT"
UPSTREAM_UNAVAILABLE = "UPSTREAM_UNAVAILABLE"
TOOL_DISABLED = "TOOL_DISABLED"
RESULT_TOO_LARGE = "RESULT_TOO_LARGE"


class ToolFailure(Exception):
    def __init__(self, code: str, detail: str, *, retryable: bool = False) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.retryable = retryable
