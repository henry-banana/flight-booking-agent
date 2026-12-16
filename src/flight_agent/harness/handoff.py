from flight_agent.domain.contracts import Handoff, HumanResponse


def matches_handoff(handoff: Handoff, response: HumanResponse) -> bool:
    return (
        handoff.handoff_id == response.handoff_id
        and handoff.request_id == response.request_id
        and handoff.kind == response.kind
    )
