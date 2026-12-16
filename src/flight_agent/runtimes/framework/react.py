from typing import TypedDict, cast

from langgraph.graph import END, START, StateGraph

from flight_agent.domain.contracts import HumanResponse, RunResult, RunStatus
from flight_agent.domain.models import BookingRequest
from flight_agent.domain.tool_contracts import tool_schemas
from flight_agent.harness.core import Harness
from flight_agent.llm.contracts import Message, ModelError, ModelPort, ModelReply

from ..messages import initial_messages


class GraphState(TypedDict, total=False):
    message_history: list[Message]
    reply: ModelReply
    response: HumanResponse | None
    result: RunResult | None
    unverified: int


class FrameworkReAct:
    def __init__(self, harness: Harness, model: ModelPort):
        self.harness = harness
        self.model = model
        self.state: GraphState = {}
        graph = StateGraph(GraphState)
        graph.add_node("model", self._model)
        graph.add_node("tools", self._tools)
        graph.add_node("resume", self._resume)
        graph.add_conditional_edges(
            START, self._entry, {"model": "model", "resume": "resume"}
        )
        graph.add_conditional_edges(
            "model", self._after_model, {"tools": "tools", "model": "model", "end": END}
        )
        for node in ("tools", "resume"):
            graph.add_conditional_edges(
                node, self._continue, {"model": "model", "end": END}
            )
        self.graph = graph.compile()

    def start(self, request: BookingRequest) -> RunResult:
        self.harness.begin(request)
        self.state = {"message_history": initial_messages(request), "unverified": 0}
        return self._invoke()

    def resume(self, response: HumanResponse) -> RunResult:
        self.state = {**self.state, "response": response, "result": None}
        return self._invoke()

    def _invoke(self) -> RunResult:
        self.state = cast(
            GraphState, self.graph.invoke(self.state, config={"recursion_limit": 1000})
        )
        result = self.state["result"]
        assert result is not None
        return result

    @staticmethod
    def _entry(state: GraphState) -> str:
        return "resume" if state.get("response") is not None else "model"

    @staticmethod
    def _continue(state: GraphState) -> str:
        return "end" if state.get("result") else "model"

    @staticmethod
    def _after_model(state: GraphState) -> str:
        if state.get("result"):
            return "end"
        return "tools" if state["reply"].message.tool_calls else "model"

    def _model(self, state: GraphState) -> GraphState:
        self.harness.trace.emit("graph_node", node="react.model")
        if result := self.harness.terminal():
            return {"result": result}
        try:
            reply = self.harness.invoke(
                self.model, state["message_history"], tool_schemas()
            )
        except ModelError as exc:
            return {"result": self.harness.model_failure(exc)}
        history = [*state["message_history"], reply.message]
        count = 0
        if not reply.message.tool_calls:
            self.harness.trace.emit(
                "unverified_model_stop", claimed=bool(reply.message.content)
            )
            count = state.get("unverified", 0) + 1
            if count >= 2:
                return {
                    "result": self.harness.final(
                        RunStatus.UNRECOVERABLE_ERROR,
                        "Model stopped without a verified booking.",
                    )
                }
            history.append(
                Message(
                    role="user",
                    content="Completion is unverified. Continue with one safe tool call.",
                )
            )
        return {"message_history": history, "reply": reply, "unverified": count}

    def _tools(self, state: GraphState) -> GraphState:
        self.harness.trace.emit("graph_node", node="react.tools")
        response = state["reply"]
        calls = response.message.tool_calls
        if len(calls) != 1 or response.finish_reason == "length":
            return {
                "message_history": [
                    *state["message_history"],
                    *self.harness.reject_batch(calls),
                ]
            }
        reply = self.harness.dispatch(calls[0])
        if isinstance(reply, RunResult):
            return {"result": reply}
        return {
            "message_history": [
                *state["message_history"],
                self.harness.feedback(calls[0], reply),
            ]
        }

    def _resume(self, state: GraphState) -> GraphState:
        self.harness.trace.emit("graph_node", node="react.resume")
        response = state["response"]
        assert response is not None
        outcome = self.harness.resume(response)
        if isinstance(outcome, RunResult):
            return {"response": None, "result": outcome}
        call, reply = outcome
        return {
            "response": None,
            "message_history": [
                *state["message_history"],
                self.harness.feedback(call, reply),
            ],
        }
