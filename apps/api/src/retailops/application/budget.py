"""Per-run budget (AGENT-CONTRACT provisional limits, measured in M5).

Budget is consumed on failed attempts too and checked *before* dispatch.
Unknown provider usage consumes a conservative estimate recorded by caller.
"""

from dataclasses import dataclass


class BudgetExceeded(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


@dataclass
class RunBudget:
    max_steps: int = 12
    max_tool_attempts: int = 20
    max_generation_calls: int = 8
    max_total_tokens: int = 24_000
    max_wall_seconds: float = 120.0

    generation_calls_used: int = 0
    tool_attempts_used: int = 0
    steps_used: int = 0
    input_tokens_used: int = 0
    output_tokens_used: int = 0
    estimated_tokens_used: int = 0

    @property
    def total_tokens_used(self) -> int:
        return (
            self.input_tokens_used
            + self.output_tokens_used
            + self.estimated_tokens_used
        )

    def reserve_generation(self) -> None:
        if self.generation_calls_used >= self.max_generation_calls:
            raise BudgetExceeded("generation call budget exhausted")
        if self.total_tokens_used >= self.max_total_tokens:
            raise BudgetExceeded("token budget exhausted")
        self.generation_calls_used += 1

    def record_generation(
        self,
        input_tokens: int | None,
        output_tokens: int | None,
        *,
        estimated_total: int = 0,
    ) -> None:
        if input_tokens is None or output_tokens is None:
            self.estimated_tokens_used += estimated_total
            return
        self.input_tokens_used += input_tokens
        self.output_tokens_used += output_tokens

    def record_tool_attempt(self) -> None:
        if self.tool_attempts_used >= self.max_tool_attempts:
            raise BudgetExceeded("tool attempt budget exhausted")
        self.tool_attempts_used += 1

    def record_step(self) -> None:
        if self.steps_used >= self.max_steps:
            raise BudgetExceeded("graph step budget exhausted")
        self.steps_used += 1

    def assert_within_wall(self, elapsed_seconds: float) -> None:
        if elapsed_seconds > self.max_wall_seconds:
            raise BudgetExceeded("wall-clock budget exhausted")
