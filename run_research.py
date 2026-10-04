import json
import os
import sys
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command


PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")
sys.path.insert(0, str(PROJECT_ROOT / ".venv"))

from src.deep_agent import builder


def main():
    if not any(os.getenv(name) for name in ("GOOGLE_API_KEY", "GEMINI_API_KEY")):
        raise SystemExit(
            "Add GOOGLE_API_KEY or GEMINI_API_KEY to the project-root .env file."
        )
    if not os.getenv("TAVILY_API_KEY"):
        raise SystemExit("Add TAVILY_API_KEY to the project-root .env file.")

    topic = input("Research topic: ").strip()
    if not topic:
        raise SystemExit("A research topic is required.")

    try:
        max_analysts = int(input("Number of analysts [2]: ").strip() or "2")
    except ValueError:
        raise SystemExit("The number of analysts must be an integer.")

    graph = builder.compile(checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": str(uuid4())}}
    result = graph.invoke(
        {"topic": topic, "max_analysts": max_analysts},
        config=config,
    )

    while True:
        snapshot = graph.get_state(config)
        pending = [
            interrupt
            for task in snapshot.tasks
            for interrupt in getattr(task, "interrupts", ())
        ]
        if not pending:
            break

        for interrupt in pending:
            print("\nAnalyst review:")
            print(json.dumps(interrupt.value, indent=2, default=str))

        decision = input(
            "Press Enter to approve, or type feedback to regenerate analysts: "
        ).strip()
        result = graph.invoke(
            Command(resume=decision or "continue"),
            config=config,
        )

    final_report = result.get("final_report")
    if not final_report:
        raise SystemExit("The graph finished without producing a final report.")

    output_path = PROJECT_ROOT / "final_report.md"
    output_path.write_text(final_report, encoding="utf-8")
    print(f"\nFinal report saved to {output_path}")
    print(final_report)


if __name__ == "__main__":
    main()
