from src.utils.states import GenerateAnalystsState, InterviewState, ResearchGraphState
from langgraph.graph import END
from dotenv import load_dotenv
from typing import Literal
from langchain.messages import AIMessage, HumanMessage
from langgraph.types import Send

load_dotenv()

# edges 
def should_continue(state: GenerateAnalystsState) -> Literal["create_analysts", "dummy"]:
    """ Return the next node to execute """

    # Check if human feedback
    human_analyst_feedback = state.get('human_analyst_feedback', None)

    if human_analyst_feedback:
        decision = str(human_analyst_feedback).strip().lower()
        if decision in {"continue", "approved", "approve", "yes", "ok", "perfect", "true"}:
            return "dummy"
        return "create_analysts"

    return "dummy"

def route_messages(state: InterviewState, name: str = "expert"):

    """Route between follow-up question and interview completion."""

    messages = state.get("messages", [])
    max_num_turns = state.get('max_num_turns', 1)

    num_responses = len([
        m for m in messages
        if isinstance(m, AIMessage) and getattr(m, "name", None) == name
    ])

    if num_responses >= max_num_turns:
        return 'save_interview'

    return "ask_question"

def initiate_all_interviews(state: ResearchGraphState):
    """ This is the "map" step where we run each interview sub-graph using Send API """    

    # Continue with the analyst interviews only after explicit approval
    human_analyst_feedback = state.get('human_analyst_feedback')
    if human_analyst_feedback is not None:
        decision = str(human_analyst_feedback).strip().lower()
        if decision in {"continue", "approved", "approve", "yes", "ok", "perfect", "true"}:
            topic = state["topic"]
            max_num_turns = state.get("max_num_turns", 1)
            return [Send("conduct_interview", {
                "analyst": analyst,
                "max_num_turns": max_num_turns,
                "messages": [HumanMessage(
                    content=f"So you said you were writing an article on {topic}?"
                )]
            }) for analyst in state["analysts"]]
        return "create_analysts"

    return "create_analysts"


def route_report_review(state: ResearchGraphState):
    """Accept a reviewed report or revise it while the configured budget remains."""
    if state.get("report_review_approved", False):
        return END
    max_revisions = state.get("max_report_revisions", 2)
    if state.get("report_review_count", 0) > max_revisions:
        return END
    return "revise_report"


