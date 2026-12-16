from collections import Counter
from dataclasses import dataclass
from time import monotonic

from flight_agent.llm.contracts import ModelError


@dataclass(frozen=True)
class ExecutionLimits:
    model_calls: int = 20
    tool_attempts: int = 30
    replans: int = 3
    wall_seconds: float = 300
    request_timeout: float = 30
    transient_retries: int = 2
    same_action: int = 3
    stalled_cycles: int = 5
    token_limit: int | None = None


class RunBudget:
    def __init__(self, limits: ExecutionLimits):
        self.limits = limits
        self.counts: Counter[str] = Counter()
        self._start = monotonic()
        self._paused: float | None = None
        self._wait = 0.0
        self.tokens = 0
        self.usage_unknown = False

    def pause(self) -> None:
        if self._paused is None:
            self._paused = monotonic()

    def resume(self) -> None:
        if self._paused is not None:
            self._wait += monotonic() - self._paused
            self._paused = None

    @property
    def active(self) -> float:
        end = monotonic() if self._paused is None else self._paused
        return end - self._start - self._wait

    def can_act(self) -> bool:
        return self.active < self.limits.wall_seconds

    def start_model(self) -> float:
        if (
            not self.can_act()
            or self.counts["model_calls"] >= self.limits.model_calls
            or self.limits.token_limit is not None
            and (self.usage_unknown or self.tokens >= self.limits.token_limit)
        ):
            raise ModelError("budget")
        self.counts["model_calls"] += 1
        return min(self.limits.request_timeout, self.limits.wall_seconds - self.active)

    def model_attempt(self) -> None:
        if not self.can_act() or self.counts[
            "provider_attempts"
        ] >= self.limits.model_calls * (1 + self.limits.transient_retries):
            raise ModelError("budget")
        self.counts["provider_attempts"] += 1

    def record_usage(self, total: int | None) -> None:
        if total is None:
            self.usage_unknown = True
        else:
            self.tokens += total
