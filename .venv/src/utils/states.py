import operator
from typing import Annotated
from typing_extensions import TypedDict


def _max_state_value(current: int, update: int) -> int:
    return max(current, update)


class SearchQuery(TypedDict):
    search_query: str


class GenerateAnalystsState(TypedDict, total=False):
    topic: str
    max_analysts: int
    analysts: list
    human_analyst_feedback: str | None


class InterviewState(TypedDict, total=False):
    analyst: object
    messages: Annotated[list, operator.add]
    context: Annotated[list[str], operator.add]
    interview: str
    sections: list[str]
    max_num_turns: int


class ResearchGraphState(TypedDict, total=False):
    topic: str
    max_analysts: int
    max_num_turns: Annotated[int, _max_state_value]
    analysts: list
    human_analyst_feedback: str | None
    sections: Annotated[list[str], operator.add]
    content: str
    introduction: str
    conclusion: str
    final_report: str
    max_report_revisions: int
    report_review_count: int
    report_review_approved: bool
    report_review_feedback: str

