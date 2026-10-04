from src.utils.nodes import (
    create_analysts,
    human_feedback,
    write_conclusion,
    write_introduction,
    write_report,
    finalize_report,
    review_report,
    revise_report,
)
from src.utils.states import ResearchGraphState
from langgraph.graph import StateGraph, START, END
from src.utils.edges import initiate_all_interviews, route_report_review
from src.answering_questions import question_answer_graph

# Add nodes and edges
builder = StateGraph(ResearchGraphState)
builder.add_node("create_analysts", create_analysts)
builder.add_node("human_feedback", human_feedback)
builder.add_node("conduct_interview", question_answer_graph)
builder.add_node("write_report", write_report)
builder.add_node("write_introduction", write_introduction)
builder.add_node("write_conclusion", write_conclusion)
builder.add_node("finalize_report", finalize_report)
builder.add_node("review_report", review_report)
builder.add_node("revise_report", revise_report)

# Logic
builder.add_edge(START, "create_analysts")
builder.add_edge("create_analysts", "human_feedback")
builder.add_conditional_edges("human_feedback", initiate_all_interviews, ["create_analysts", "conduct_interview"])
builder.add_edge("conduct_interview", "write_report")
builder.add_edge("conduct_interview", "write_introduction")
builder.add_edge("conduct_interview", "write_conclusion")
builder.add_edge("write_report", "finalize_report")
builder.add_edge("write_introduction", "finalize_report")
builder.add_edge("write_conclusion", "finalize_report")
builder.add_edge("finalize_report", "review_report")
builder.add_conditional_edges(
    "review_report",
    route_report_review,
    {"revise_report": "revise_report", END: END},
)
builder.add_edge("revise_report", "review_report")

# Compile

graph = builder.compile()