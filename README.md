# Deep Research Agent with LangGraph

A human-supervised research workflow that turns a topic into a sourced Markdown report. It creates focused analyst personas, lets a person review those personas, runs interview and web-research turns for each analyst, combines the findings, and performs a structured quality review before returning the report.

The graph is registered as `deep_agent` in `langgraph.json`. Its top-level workflow uses parallel analyst workers and parallel report-writing branches, with explicit conditional loops for analyst regeneration and report revision.

## What It Does

- Uses Google Gemini through LangChain to plan analysts, generate interview questions and answers, write report sections, and review or revise the final report.
- Uses Tavily Search to retrieve web sources for each interview turn.
- Pauses for human approval after proposing analysts. Feedback can be provided to regenerate the analyst set.
- Fans out analyst interviews using LangGraph's `Send` API and accumulates their memo sections.
- Produces a final report with an introduction, synthesized findings, conclusion, and consolidated sources.
- Runs a structured evaluator that can request revisions before the report is returned.

## Tracing and Output

### LangGraph trace

The screenshot below shows the top-level graph flow: the workflow starts at `create_analysts`, pauses for human feedback, and resumes once the analysts are approved.

```mermaid
flowchart TD
    A([__start__]) --> B[create_analysts]
    B --> C[human_feedback_node]
    C --> D([__end__])
```

After the human-feedback interrupt is resumed, the trace records state updates such as `human_feedback`, `research_topic`, and `list_of_analysts`. The `max_analysts` value controls how many analyst personas are created.

### Analyst planning output

The created analyst state is structured as a list of objects. Each analyst includes a description, name, and role:

```text
human_feedback: "give 2 analyst"
research_topic: langgraph

list_of_analysts:
  - description: "Focuses on LangGraph's core architecture, state management, and orchestration."
    name: "Dr. Elena Vance"
    role: "State Management & Persistence Specialist"
  - description: "Focuses on deployment, persistence, monitoring, scaling, and enterprise operations."
    name: "Marcus Chen"
    role: "Enterprise Architecture & Scalability Lead"

max_analysts: 2
```

LangGraph traces this state transition in the `creating_analyst` node. Providing feedback during the interrupt can regenerate the analyst list, with the new feedback and updated personas recorded in the trace.

## Step-By-Step Workflow

### 1. Plan and approve analysts

1. **`create_analysts`** asks Gemini for up to `max_analysts` distinct research personas based on the topic and any human feedback. Each persona has a name, affiliation, role, and area of focus.
2. **`human_feedback`** pauses the graph with a LangGraph interrupt and presents the proposed analysts. Approving continues the research. Other text is treated as editorial feedback; the graph regenerates the analyst set and interrupts again for review.

### 2. Run analyst interviews in parallel

After approval, **`initiate_all_interviews`** creates one `conduct_interview` worker for each analyst using `Send`. Each worker has its own analyst, message history, turn limit, and retrieved context.

In Studio, `conduct_interview` can appear once per analyst because these workers run in parallel. That is fan-out, not a top-level cycle back to the interview stage.

Each `conduct_interview` worker runs this subgraph:

1. **`ask_question`** uses the analyst persona and conversation history to generate the next focused question.
2. **`search_web`** creates a structured search query from the interview and retrieves up to three Tavily results.
3. **`search_web2`** performs a second retrieval pass. Its results are accumulated with the first search's context.
4. **`answer_question`** asks Gemini to answer the analyst's question using the retrieved context and preserves the source citations.
5. **`route_messages`** counts expert answers. If the interview turn limit has been reached, it proceeds to saving; otherwise it loops back to `ask_question` for another turn.
6. **`save_interview`** converts the worker's complete message history into a transcript.
7. **`write_section`** writes the analyst's memo from both the interview transcript and retrieved web context, including the analyst's area of focus.

The default `max_num_turns` is `1`, so each analyst gets one expert answer unless a larger value is supplied. The interview state uses append reducers so conversation messages and search results survive parallel execution.

### 3. Generate and combine report components

When all analyst workers finish, three independent nodes run in parallel:

- **`write_report`** synthesizes analyst memos into the main findings and consolidated sources.
- **`write_introduction`** writes an introduction based on the analyst sections.
- **`write_conclusion`** writes a conclusion based on the analyst sections.

**`finalize_report`** is the fan-in node. It waits for all three branches, combines the introduction, findings, conclusion, and source list, and writes the result to `final_report`.

### 4. Evaluate and revise the report

1. **`review_report`** uses structured output to decide whether the assembled report is complete, coherent, supported by the research, and clearly cited. It also returns actionable feedback when improvement is needed.
2. **`route_report_review`** ends the graph if the report is approved or the revision budget has been used. Otherwise, it routes to `revise_report`.
3. **`revise_report`** asks Gemini to revise the complete Markdown report using the evaluator's feedback, then loops back to `review_report`.

The default `max_report_revisions` is `2`. If that limit is reached while the evaluator still rejects the report, the latest report is returned with `report_review_approved` set to `false` and the latest feedback retained in state.

## Inputs And Outputs

| Field | Required | Default | Purpose |
| --- | --- | --- | --- |
| `topic` | Yes | None | Research topic for the analyst team and final report. |
| `max_analysts` | Yes | `2` in the local runner | Number of analyst personas and parallel interview workers. |
| `max_num_turns` | No | `1` | Expert answers allowed per analyst interview. |
| `max_report_revisions` | No | `2` | Maximum evaluator-requested report revisions. |

The graph's final output includes `final_report`. It also retains intermediate state such as analyst personas, memo sections, the report components, and review status/feedback.

## Models And Environment

- **LLM:** `gemini-3.5-flash-lite`, configured in `.venv/src/utils/models.py`.
- **Web search:** Tavily Search, configured in `.venv/src/utils/nodes.py`.
- **Required environment variables:** `GOOGLE_API_KEY` or `GEMINI_API_KEY`, and `TAVILY_API_KEY`.
- Put real credentials in the project-root `.env` file. `.env.example` is a template; do not put real keys there. `.env` is Git-ignored.
- The project declares Python `3.14+` and its dependencies in `pyproject.toml` and `uv.lock`.

## Run It

Activate the project's configured environment from the repository root, then run the interactive local runner:

```powershell
.\.venv\Scripts\Activate.ps1
python run_research.py
```

The runner asks for a topic and analyst count, displays the analyst-review interrupt, accepts approval or feedback, and writes the completed report to `final_report.md`.

To use LangGraph Studio, start the development server from the repository root with the project's environment active:

```powershell
langgraph dev
```

The server reads `langgraph.json`, which registers `deep_agent` and loads environment variables from `.env`. In Studio, provide at least `topic` and `max_analysts`; optionally provide `max_num_turns` and `max_report_revisions`.

## Project Layout

- `langgraph.json` registers the graph and root `.env` file for LangGraph CLI.
- `run_research.py` provides an interactive local runner with an in-memory checkpointer.
- `.venv/src/deep_agent.py` builds the top-level research graph.
- `.venv/src/answering_questions.py` builds the per-analyst interview worker subgraph.
- `.venv/src/utils/nodes.py` contains the LLM, web search, interview, writing, and review node implementations.
- `.venv/src/utils/edges.py` contains conditional routing and dynamic analyst-worker dispatch.
- `.venv/src/utils/states.py` defines graph state and reducers for accumulating parallel worker outputs.
- `.venv/src/utils/objects.py` defines the Pydantic schemas for analysts and report review.
- `.venv/src/utils/prompts.py` contains the prompts for analyst creation, interviews, research, and report writing.
