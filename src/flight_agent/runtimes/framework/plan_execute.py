from collections.abc import Hashable
from typing import Any, TypedDict, cast

from langgraph.graph import END, START, StateGraph

from flight_agent.domain.contracts import HumanResponse, RunResult, RunStatus
from flight_agent.domain.models import BookingRequest
from flight_agent.domain.planning import PlanStep
from flight_agent.domain.tool_contracts import ToolCode, ToolResult
from flight_agent.harness.core import Harness
from flight_agent.llm.contracts import Message, ModelError, ModelPort

from ..messages import get_plan, initial_messages
from ..plan_data import PlanData


class GraphState(TypedDict, total=False):
    history: list[Message]
    response: HumanResponse | None
    result: RunResult | None
    stage: str


class FrameworkPlanExecute:
    node_prefix = "plan"

    def __init__(self, harness: Harness, model: ModelPort):
        self.harness = harness
        self.model = model
        self.state: GraphState = {}
        self.data: PlanData | None = None
        self.pending: PlanStep | None = None
        self.revision = 0
        self.preserved: dict[str, tuple[str, dict[str, Any]]] = {}
        graph = StateGraph(GraphState)
        graph.add_node("planner", self._planner)
        graph.add_node("execute", self._execute)
        graph.add_node("resume", self._resume)
        graph.add_node("finish", self._finish)
        destinations: dict[Hashable, str] = {
            "execute": "execute",
            "finish": "finish",
            "end": END,
            "planner": "planner",
        }
        self._extend_graph(graph, destinations)
        graph.add_conditional_edges(
            START, self._entry, {"planner": "planner", "resume": "resume"}
        )
        for node in ("planner", "execute", "resume"):
            graph.add_conditional_edges(node, self._route, destinations)
        graph.add_edge("finish", END)
        self.graph = graph.compile()

    def _extend_graph(
        self, graph: StateGraph, destinations: dict[Hashable, str]
    ) -> None:
        pass

    def start(self, request: BookingRequest) -> RunResult:
        self.harness.begin(request)
        self.state = {"history": initial_messages(request)}
        return self._invoke()

    def resume(self, response: HumanResponse) -> RunResult:
        self.state = {**self.state, "response": response, "result": None}
        return self._invoke()

    def _invoke(self) -> RunResult:
        self.state = cast(
            GraphState, self.graph.invoke(self.state, config={"recursion_limit": 1000})
        )
        outcome = self.state["result"]
        assert outcome is not None
        return outcome

    @staticmethod
    def _entry(state: GraphState) -> str:
        return "resume" if state.get("response") is not None else "planner"

    @staticmethod
    def _route(state: GraphState) -> str:
        return "end" if state.get("result") else state.get("stage", "finish")

    def _planner(self, state: GraphState) -> GraphState:
        self.harness.trace.emit("graph_node", node=f"{self.node_prefix}.planner")
        if terminal := self.harness.terminal():
            return {"result": terminal}
        try:
            plan = get_plan(
                self.harness,
                self.model,
                state["history"],
                revision=self.revision,
                preserved=self.preserved,
            )
        except ModelError as exc:
            return {"result": self.harness.model_failure(exc)}
        self.data = (
            PlanData(
                plan,
                revision=self.revision,
                outputs={
                    step: self.preserved[step][1] for step in plan.preserved_steps
                },
            )
            if plan
            else None
        )
        return {"stage": "execute" if self.data else "finish"}

    def _execute(self, state: GraphState) -> GraphState:
        self.harness.trace.emit("graph_node", node=f"{self.node_prefix}.execute")
        if terminal := self.harness.terminal():
            return {"result": terminal}
        assert self.data is not None
        step = self.data.eligible()
        if step is None:
            return {"stage": "finish"}
        try:
            action = self.data.call(step, self.harness)
        except ValueError:
            action = ToolResult(code=ToolCode.INVALID)
        outcome = (
            action if isinstance(action, ToolResult) else self.harness.dispatch(action)
        )
        if isinstance(outcome, RunResult):
            self.pending = step
            return {"result": outcome}
        return self._after_step(state, step, outcome)

    def _resume(self, state: GraphState) -> GraphState:
        self.harness.trace.emit("graph_node", node=f"{self.node_prefix}.resume")
        response = state["response"]
        assert response is not None
        outcome = self.harness.resume(response)
        if isinstance(outcome, RunResult):
            return {"result": outcome, "response": None}
        _, reply = outcome
        assert self.pending is not None
        step, self.pending = self.pending, None
        return {**self._after_step(state, step, reply), "response": None}

    def _after_step(
        self, state: GraphState, step: PlanStep, outcome: ToolResult
    ) -> GraphState:
        assert self.data is not None
        self.harness.trace.emit(
            "plan_step",
            step_id=step.step_id,
            planned_operation=step.operation,
            revision=self.revision,
            code=outcome.code.value,
        )
        if self.data.apply(step, outcome) == "failed":
            return {"stage": "finish"}
        return {"stage": "execute"}

    def _finish(self, state: GraphState) -> GraphState:
        return {
            "result": self.harness.terminal()
            or self.harness.final(
                RunStatus.PLAN_FAILED, "No valid runnable plan remains."
            )
        }
