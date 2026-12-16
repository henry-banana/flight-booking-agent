from flight_agent.domain.contracts import HumanResponse, RunResult, RunStatus
from flight_agent.domain.models import BookingRequest
from flight_agent.domain.tool_contracts import tool_schemas
from flight_agent.harness.core import Harness
from flight_agent.llm.contracts import Message, ModelError, ModelPort

from ..messages import initial_messages


class ScratchReAct:
    def __init__(self, harness: Harness, model: ModelPort):
        self.harness = harness
        self.model = model
        self.messages: list[Message] = []
        self._unverified = 0

    def start(self, request: BookingRequest) -> RunResult:
        self.harness.begin(request)
        self.messages = initial_messages(request)
        return self._run()

    def resume(self, response: HumanResponse) -> RunResult:
        outcome = self.harness.resume(response)
        if isinstance(outcome, RunResult):
            return outcome
        call, result = outcome
        self.messages.append(self.harness.feedback(call, result))
        return self._run()

    def _run(self) -> RunResult:
        while True:
            terminal = self.harness.terminal()
            if terminal:
                return terminal
            try:
                reply = self.harness.invoke(self.model, self.messages, tool_schemas())
            except ModelError as exc:
                return self.harness.model_failure(exc)
            message = reply.message
            self.messages.append(message)
            calls = message.tool_calls
            if not calls:
                self.harness.trace.emit(
                    "unverified_model_stop", claimed=bool(message.content)
                )
                self._unverified += 1
                if self._unverified >= 2:
                    return self.harness.final(
                        RunStatus.UNRECOVERABLE_ERROR,
                        "Model stopped without a verified booking.",
                    )
                self.messages.append(
                    Message(
                        role="user",
                        content="Completion is unverified. Continue with one safe tool call.",
                    )
                )
                continue
            self._unverified = 0
            if len(calls) != 1 or reply.finish_reason == "length":
                self.messages.extend(self.harness.reject_batch(calls))
                continue
            dispatched = self.harness.dispatch(calls[0])
            if isinstance(dispatched, RunResult):
                return dispatched
            self.messages.append(self.harness.feedback(calls[0], dispatched))
