import os

from dotenv import load_dotenv
from langchain.messages import SystemMessage, HumanMessage
from langchain_core.messages import get_buffer_string
from langchain_tavily import TavilySearch
from langgraph.types import interrupt

from src.utils.models import llm
from src.utils.objects import Analyst, Perspectives, ReportReview
from src.utils.prompts import (
    analyst_instructions,
    answer_instructions,
    intro_conclusion_instructions,
    question_instructions,
    report_writer_instructions,
    search_instructions,
    section_writer_instructions,
)
from src.utils.states import GenerateAnalystsState, InterviewState, ResearchGraphState, SearchQuery


load_dotenv()


def _ensure_last_message_is_user(messages):
    """Gemini rejects prompt histories whose final turn is AI-generated. Force a user turn at the end."""
    safe_messages = list(messages or [])
    if not safe_messages:
        return safe_messages
    if isinstance(safe_messages[-1], HumanMessage):
        return safe_messages
    return safe_messages + [HumanMessage(content="Please continue the research based on the current context.")]


def _content_to_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        text_blocks = [
            item if isinstance(item, str) else item.get("text", "")
            for item in content
            if isinstance(item, str) or isinstance(item, dict)
        ]
        return "\n".join(text for text in text_blocks if text)
    return str(content) if content is not None else ""


def _get_analyst_from_state(state):
    """Return the active analyst from either the per-node payload or the list of analysts."""
    analyst = state.get("analyst")
    if analyst is not None:
        return analyst

    analysts = state.get("analysts") or []
    if analysts:
        return analysts[0]

    raise KeyError("analyst")


def get_tavily_search():
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Missing TAVILY_API_KEY. Set it in your environment or .env file before calling web search."
        )
    return TavilySearch(max_results=3, tavily_api_key=api_key)

# nodes
def create_analysts(state: GenerateAnalystsState):
    
    """ Create analysts """
    
    topic=state['topic']
    max_analysts=state['max_analysts']
    human_analyst_feedback=state.get('human_analyst_feedback', '')
        
    # Enforce structured output
    structured_llm = llm.with_structured_output(Perspectives)

    # System message
    system_message = analyst_instructions.format(topic=topic,
                                                            human_analyst_feedback=human_analyst_feedback, 
                                                            max_analysts=max_analysts)

    # Generate question 
    analysts = structured_llm.invoke([SystemMessage(content=system_message)]+[HumanMessage(content="Generate the set of analysts.")])
    
    # Write the list of analysis to state
    return {"analysts": analysts.analysts}

def human_feedback(state: GenerateAnalystsState):
    """Pause for human approval before starting analyst interviews."""

    analysts = state.get("analysts", [])
    payload = {
        "message": "Review the generated analysts and approve to continue.",
        "analysts": [
            analyst.model_dump() if hasattr(analyst, "model_dump") else analyst
            for analyst in analysts
        ],
    }

    decision = interrupt(payload)
    if isinstance(decision, dict):
        decision = (
            decision.get("decision")
            or decision.get("approve")
            or decision.get("resume")
            or decision.get("value")
            or "continue"
        )

    decision = str(decision).strip().lower() if decision is not None else "continue"
    if decision in {"", "continue", "approved", "approve", "yes", "ok", "perfect", "true"}:
        decision = "continue"

    return {"human_analyst_feedback": decision}

def human_feedback_update(state: GenerateAnalystsState):
    """this will update the human feedback state"""
    human_feedback = GenerateAnalystsState["human_analyst_feedback"]
    return {"human_analyst_feedback" : human_feedback}

def dummy(state: GenerateAnalystsState):
    """ No-op node that should be interrupted on """
    pass

def generate_question(state: InterviewState):
    """ Node to generate a question """

    # Get state
    analyst = _get_analyst_from_state(state)
    if isinstance(analyst, dict):
        analyst = Analyst.model_validate(analyst)
    messages = state["messages"]

    # Generate question 
    system_message = question_instructions.format(goals=analyst.persona)
    prompt_messages = [SystemMessage(content=system_message)] + _ensure_last_message_is_user(messages)
    question = llm.invoke(prompt_messages)

    # Write messages to state
    return {"messages": [question]}

def save_interview(state: InterviewState):
    """ Save interviews """

    # Get messages
    messages = state["messages"]
    
    # Convert interview to a string
    interview = get_buffer_string(messages)
    
    # Save to interviews key
    return {"interview": interview}

def write_section(state: InterviewState):
    """ Node to answer a question """
    # Get state
    interview = state["interview"]
    context = state["context"]
    analyst = _get_analyst_from_state(state)

    if isinstance(analyst, dict):
            analyst = Analyst.model_validate(analyst)
    
    # Ground each memo in both the expert exchange and its supporting web sources.
    system_message = section_writer_instructions.format(focus=analyst.description)
    section = llm.invoke([
        SystemMessage(content=system_message),
        HumanMessage(content=(
            f"Expert interview:\n{interview}\n\n"
            f"Retrieved source context:\n{context}"
        )),
    ])
                
    # Append it to state
    return {"sections": [_content_to_text(section.content)]}

def generate_answer(state: InterviewState):
    
    """ Node to answer a question """

    # Get state
    analyst = _get_analyst_from_state(state)
    messages = state["messages"]
    context = state["context"]

    if isinstance(analyst, dict):
            analyst = Analyst.model_validate(analyst)

    # Answer question
    system_message = answer_instructions.format(goals=analyst.persona, context=context)
    prompt_messages = [SystemMessage(content=system_message)] + _ensure_last_message_is_user(messages)
    answer = llm.invoke(prompt_messages)

    # Name the message as coming from the expert
    answer.name = "expert"
    
    # Append it to state
    return {"messages": [answer]}

def save_interview(state: InterviewState):
    """ Save interviews """

    # Get messages
    messages = state["messages"]
    
    # Convert interview to a string
    interview = get_buffer_string(messages)
    
    # Save to interviews key
    return {"interview": interview}

search_instructions_system_message = SystemMessage(content=search_instructions)

# node
def search_web(state: InterviewState):
    """ Retrieve docs from web search """

    # Search query
    structured_llm = llm.with_structured_output(SearchQuery)
    prompt_messages = [search_instructions] + _ensure_last_message_is_user(state['messages'])
    search_query = structured_llm.invoke(prompt_messages)
    if isinstance(search_query, dict):
        query_text = search_query.get("search_query")
    else:
        query_text = getattr(search_query, "search_query", None)

    if not query_text:
        raise ValueError("Search query generation returned no search_query field.")

    # Search
    tavily_search = get_tavily_search()
    data = tavily_search.invoke({"query": query_text})
    search_docs = data.get("results", data)

    # Format
    formatted_search_docs = "\n\n---\n\n".join(
        [
            f'<Document href="{doc["url"]}"/>\n{doc["content"]}\n</Document>'
            for doc in search_docs
        ]
    )

    return {"context": [formatted_search_docs]}

def search_web2(state: InterviewState):

    """ Retrieve docs from web search """

    # Search query
    structured_llm = llm.with_structured_output(SearchQuery)
    prompt_messages = [search_instructions] + _ensure_last_message_is_user(state['messages'])
    search_query = structured_llm.invoke(prompt_messages)
    if isinstance(search_query, dict):
        query_text = search_query.get("search_query")
    else:
        query_text = getattr(search_query, "search_query", None)

    if not query_text:
        raise ValueError("Search query generation returned no search_query field.")

    # Search
    tavily_search = get_tavily_search()
    data = tavily_search.invoke({"query": query_text})
    search_docs = data.get("results", data)

    # Format
    formatted_search_docs = "\n\n---\n\n".join(
        [
            f'<Document href="{doc["url"]}"/>\n{doc["content"]}\n</Document>'
            for doc in search_docs
        ]
    )

    return {"context": [formatted_search_docs]}

def write_report(state: ResearchGraphState):
    # Full set of sections
    sections = state["sections"]
    topic = state["topic"]

    # Concat all sections together
    formatted_str_sections = "\n\n".join([f"{section}" for section in sections])
    
    # Summarize the sections into a final report
    system_message = report_writer_instructions.format(topic=topic, context=formatted_str_sections)    
    report = llm.invoke([SystemMessage(content=system_message)]+[HumanMessage(content=f"Write a report based upon these memos.")]) 
    return {"content": _content_to_text(report.content)}

def write_introduction(state: ResearchGraphState):
    # Full set of sections
    sections = state["sections"]
    topic = state["topic"]

    # Concat all sections together
    formatted_str_sections = "\n\n".join([f"{section}" for section in sections])
    
    # Summarize the sections into a final report
    
    instructions = intro_conclusion_instructions.format(topic=topic, formatted_str_sections=formatted_str_sections)    
    intro = llm.invoke([instructions]+[HumanMessage(content=f"Write the report introduction")]) 
    return {"introduction": _content_to_text(intro.content)}

def write_conclusion(state: ResearchGraphState):

    # Full set of sections
    sections = state["sections"]
    topic = state["topic"]

    # Concat all sections together
    formatted_str_sections = "\n\n".join([f"{section}" for section in sections])
    
    # Summarize the sections into a final report
    
    instructions = intro_conclusion_instructions.format(topic=topic, formatted_str_sections=formatted_str_sections)    
    conclusion = llm.invoke([instructions]+[HumanMessage(content=f"Write the report conclusion")]) 
    return {"conclusion": _content_to_text(conclusion.content)}

def finalize_report(state: ResearchGraphState):
    """Combine parallel report components and preserve their consolidated sources."""
    content = _content_to_text(state.get("content"))
    introduction = _content_to_text(state.get("introduction"))
    conclusion = _content_to_text(state.get("conclusion"))
    if content.startswith("## Insights"):
        content = content.removeprefix("## Insights").strip()
    source_heading = "\n## Sources\n"
    if source_heading in content:
        content, sources = content.split(source_heading, 1)
    else:
        sources = None

    final_report = introduction + "\n\n---\n\n" + content + "\n\n---\n\n" + conclusion
    if sources is not None:
        final_report += "\n\n## Sources\n" + sources
    return {"final_report": final_report}


def review_report(state: ResearchGraphState):
    """Evaluate the assembled report and return actionable revision feedback."""
    reviewer = llm.with_structured_output(ReportReview)
    review = reviewer.invoke([
        SystemMessage(content=(
            "Review this research report for completeness, coherence, factual support from its included research, "
            "and clear citations. Approve only if it is ready to deliver. If not, give concise, actionable feedback."
        )),
        HumanMessage(content=state["final_report"]),
    ])
    if isinstance(review, dict):
        approved = bool(review.get("approved", False))
        feedback = review.get("feedback", "")
    else:
        approved = review.approved
        feedback = review.feedback
    return {
        "report_review_approved": approved,
        "report_review_feedback": feedback,
        "report_review_count": state.get("report_review_count", 0) + 1,
    }


def revise_report(state: ResearchGraphState):
    """Revise the complete report using evaluator feedback."""
    revised = llm.invoke([
        SystemMessage(content=(
            "Revise the complete research report according to the review feedback. Preserve supported facts and citations, "
            "keep the introduction, insights, conclusion, and sources, and return only the revised report in Markdown."
        )),
        HumanMessage(content=(
            f"Review feedback:\n{state['report_review_feedback']}\n\n"
            f"Current report:\n{state['final_report']}"
        )),
    ])
    return {"final_report": _content_to_text(revised.content)}

        
 

    