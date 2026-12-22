from agents.nodes.reviewer_agent import reviewer_route
from utils import settings


def test_last_requested_revision_is_not_a_finished_answer():
    state = {"revision_count": settings.agent_reviewer_max_retries, "final_answer": ""}
    assert reviewer_route(state) == "revise"
    assert reviewer_route({**state, "final_answer": "Complete"}) == "done"
