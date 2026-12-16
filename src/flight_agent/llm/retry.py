import random
import time
from collections.abc import Callable
from typing import Any

from .contracts import ModelError


def classify_provider_error(error: Exception) -> ModelError:
    if isinstance(error, ModelError):
        return error
    status = getattr(error, "status_code", None)
    code = getattr(error, "code", None)
    if code in {"insufficient_quota", "billing_hard_limit_reached"} or status == 402:
        return ModelError("quota")
    if status in {401, 403}:
        return ModelError("auth")
    if status == 429:
        headers = getattr(getattr(error, "response", None), "headers", {})
        try:
            wait = max(0.0, float(headers.get("Retry-After", "0")))
        except (TypeError, ValueError):
            wait = 0.0
        return ModelError("rate_limit", wait)
    if status in {408, 500, 502, 503, 504} or type(error).__name__ in {
        "APITimeoutError",
        "APIConnectionError",
        "TimeoutError",
    }:
        return ModelError("transient")
    return ModelError("provider_error")


def invoke_with_retry[T](
    operation: Callable[[float], T],
    timeout: float,
    max_retries: int,
    on_attempt: Callable[[], Any],
    on_retry: Callable[[int, int, float, str], Any] | None = None,
) -> T:
    deadline = time.monotonic() + timeout
    for attempt in range(max_retries + 1):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ModelError("deadline")
        on_attempt()
        try:
            return operation(remaining)
        except Exception as exc:  # noqa: BLE001 - SDK-specific errors normalized at the transport boundary
            error = classify_provider_error(exc)
            if (
                error.category not in {"rate_limit", "transient"}
                or attempt == max_retries
            ):
                raise error from None
            delay = max(
                error.retry_after or 0,
                min(4.0, 0.25 * 2**attempt) + random.uniform(0, 0.1),
            )
            if time.monotonic() + delay >= deadline:
                raise error from None
            if on_retry is not None:
                on_retry(attempt + 1, max_retries, delay, error.category)
            time.sleep(delay)
    raise AssertionError("Retry loop requires nonnegative retries")
