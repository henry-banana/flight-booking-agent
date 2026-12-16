from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from flight_agent.configuration.models import FakeConfig, LLMConfig
from flight_agent.domain.contracts import AgentRuntime
from flight_agent.environment.scenarios import ScenarioInputs
from flight_agent.environment.store import MockEnvironment
from flight_agent.harness.core import Harness
from flight_agent.harness.limits import ExecutionLimits, RunBudget
from flight_agent.harness.trace import TraceEvent, TraceRecorder
from flight_agent.llm.contracts import Message, ModelPort
from flight_agent.llm.offline import OfflineBrain, OfflineModel

from .session import RunSession


@dataclass(frozen=True, order=True)
class Variant:
    runtime: Literal["scratch", "framework"]
    pattern: Literal["react", "plan-execute", "hybrid"]

    def __str__(self) -> str:
        return f"{self.runtime}/{self.pattern}"


VARIANTS = (
    Variant("scratch", "react"),
    Variant("framework", "react"),
    Variant("scratch", "plan-execute"),
    Variant("framework", "plan-execute"),
    Variant("scratch", "hybrid"),
    Variant("framework", "hybrid"),
)


def open_run(
    variant: Variant,
    scenario_inputs: ScenarioInputs,
    model_settings: LLMConfig | FakeConfig,
    limits: ExecutionLimits | None = None,
    *,
    model: ModelPort | None = None,
    on_event: Callable[[TraceEvent], None] | None = None,
) -> RunSession:
    environment = MockEnvironment.from_scenario(scenario_inputs)
    effective_limits = limits or (
        ExecutionLimits(request_timeout=model_settings.profile.timeout_seconds)
        if isinstance(model_settings, LLMConfig)
        else ExecutionLimits()
    )
    budget = RunBudget(effective_limits)
    secrets = (
        (model_settings.key.get_secret_value(),)
        if isinstance(model_settings, LLMConfig)
        else ()
    )
    trace = TraceRecorder(secrets, on_event)
    trace.emit("variant", name=str(variant))
    harness = Harness(environment, budget, trace)

    def emit_retry(attempt: int, max_retries: int, delay: float, category: str) -> None:
        trace.emit(
            "model_retry",
            attempt=attempt,
            max_retries=max_retries,
            delay=round(delay, 2),
            category=category,
        )

    if variant.runtime == "scratch":
        configured = model or _scratch_model(model_settings, budget, emit_retry)
        runtime = _scratch(variant.pattern, harness, configured)
    else:
        configured = model or _framework_model(model_settings, budget, emit_retry)
        runtime = _framework(variant.pattern, harness, configured)
    return RunSession(
        runtime, environment, trace, budget, getattr(configured, "close", None)
    )


def _scratch_model(
    settings: LLMConfig | FakeConfig,
    budget: RunBudget,
    on_retry: Callable[[int, int, float, str], Any] | None = None,
) -> ModelPort:
    if isinstance(settings, FakeConfig):
        return OfflineModel(OfflineBrain(), budget.model_attempt)
    from flight_agent.llm.native import OpenAICompatibleModel

    return OpenAICompatibleModel(settings, budget.model_attempt, on_retry=on_retry)


def _framework_model(
    settings: LLMConfig | FakeConfig,
    budget: RunBudget,
    on_retry: Callable[[int, int, float, str], Any] | None = None,
) -> ModelPort:
    from flight_agent.llm.contracts import ToolCall
    from flight_agent.llm.framework import FrameworkModel, ScriptedChatModel

    if isinstance(settings, LLMConfig):
        return FrameworkModel.from_config(
            settings, budget.model_attempt, on_retry=on_retry
        )
    brain = OfflineBrain()

    def respond(messages: Any):
        translated = []
        for message in messages:
            roles: dict[str, Literal["user", "system", "assistant", "tool"]] = {
                "human": "user",
                "system": "system",
                "ai": "assistant",
                "tool": "tool",
            }
            role = roles[message.type]
            translated.append(
                Message(
                    role=role,
                    content=message.content,
                    tool_call_id=getattr(message, "tool_call_id", None),
                    tool_calls=tuple(
                        ToolCall(
                            call_id=call["id"],
                            name=call["name"],
                            arguments=call["args"],
                        )
                        for call in getattr(message, "tool_calls", ())
                    ),
                )
            )
        return brain.reply(translated)

    return FrameworkModel(ScriptedChatModel(respond=respond), budget.model_attempt)


def _scratch(pattern: str, harness: Harness, model: ModelPort) -> AgentRuntime:
    if pattern == "react":
        from flight_agent.runtimes.scratch.react import ScratchReAct

        return ScratchReAct(harness, model)
    if pattern == "plan-execute":
        from flight_agent.runtimes.scratch.plan_execute import ScratchPlanExecute

        return ScratchPlanExecute(harness, model)
    from flight_agent.runtimes.scratch.hybrid import ScratchHybrid

    return ScratchHybrid(harness, model)


def _framework(pattern: str, harness: Harness, model: ModelPort) -> AgentRuntime:
    if pattern == "react":
        from flight_agent.runtimes.framework.react import FrameworkReAct

        return FrameworkReAct(harness, model)
    if pattern == "plan-execute":
        from flight_agent.runtimes.framework.plan_execute import FrameworkPlanExecute

        return FrameworkPlanExecute(harness, model)
    from flight_agent.runtimes.framework.hybrid import FrameworkHybrid

    return FrameworkHybrid(harness, model)
