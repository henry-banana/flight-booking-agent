from collections.abc import Hashable

from langgraph.graph import StateGraph

from flight_agent.domain.planning import PlanStep
from flight_agent.domain.tool_contracts import ToolResult
from flight_agent.llm.contracts import Message, ModelError

from ..hybrid_policy import MATERIAL_CODES, review
from .plan_execute import FrameworkPlanExecute, GraphState


class FrameworkHybrid(FrameworkPlanExecute):
    node_prefix = "hybrid"
    _last_review = 0
    _evidence = 0
    _observation: ToolResult
    _invalid = False

    def _extend_graph(
        self, graph: StateGraph, destinations: dict[Hashable, str]
    ) -> None:
        graph.add_node("review", self._review)
        graph.add_node("replan", self._replan)
        destinations.update({"review": "review", "replan": "replan"})
        graph.add_conditional_edges("review", self._route, destinations)
        graph.add_conditional_edges("replan", self._route, destinations)

    def _after_step(
        self, state: GraphState, step: PlanStep, outcome: ToolResult
    ) -> GraphState:
        update = super()._after_step(state, step, outcome)
        event = self.harness.trace.events()[-1]
        self._evidence = event.number
        self._observation = outcome
        self._invalid = update["stage"] == "finish" and outcome.code in MATERIAL_CODES
        update["history"] = [
            *state["history"],
            Message(
                role="user",
                content=f"Observed step {step.operation}, event {event.number}: {outcome.model_dump_json()}",
            ),
        ]
        if self._invalid or (
            update["stage"] == "execute"
            and self.harness.budget.counts["tool_dispatches"] - self._last_review >= 2
        ):
            update["stage"] = "review"
        return update

    def _review(self, state: GraphState) -> GraphState:
        self.harness.trace.emit("graph_node", node="hybrid.review")
        if terminal := self.harness.terminal():
            return {"result": terminal}
        self._last_review = self.harness.budget.counts["tool_dispatches"]
        try:
            proposed = self._invalid or review(
                self.harness,
                self.model,
                state["history"],
                self._evidence,
                self._observation,
            )
        except ModelError as exc:
            return {"result": self.harness.model_failure(exc)}
        if proposed and self.revision < self.harness.budget.limits.replans:
            return {"stage": "replan"}
        return {"stage": "finish" if self._invalid else "execute"}

    def _replan(self, state: GraphState) -> GraphState:
        self.harness.trace.emit("graph_node", node="hybrid.replan")
        if self.data is not None:
            self.preserved = self.data.preservable(self.harness)
        self.revision += 1
        self.harness.budget.counts["replans"] += 1
        self.harness.trace.emit(
            "replan_requested",
            evidence_event=self._evidence,
            revision=self.revision,
            reason=self._observation.code.value,
        )
        return {"stage": "planner"}
