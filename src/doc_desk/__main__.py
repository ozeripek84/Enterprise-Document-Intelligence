"""Give the desk some PDF files. You are the person who signs, and afterwards you can ask questions.

uv run python -m doc_desk data/archive/CG-1187* data/archive/invoice_00*.pdf
"""

import sys
from datetime import date
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from doc_desk.ask import ask
from doc_desk.desk import build
from doc_desk.ledger import Ledger
from doc_desk.llm import model


def main() -> None:
    files = [Path(name).resolve() for name in sys.argv[1:]]
    if not files:
        sys.exit(__doc__)
    llm, ledger = model(), Ledger()
    graph = build(llm, ledger, ask_person=True, saver=InMemorySaver())
    for file in files:
        here = {"configurable": {"thread_id": str(file)}}
        state = graph.invoke({"file": str(file)}, here)
        while stop := state.get("__interrupt__"):
            asked = stop[0].value
            print(f"\n{file.name}")
            for v in asked.get("new values", []):
                print(f"  {v['what']} {v['item']} = {v['value']} from {v['valid_from']}")
            for why in asked.get("because", []):
                print(f"  ! {why}")
            what = "File these values" if "new values" in asked else "Pay it anyway"
            yes = input(f"{what}? Type yes: ").strip().lower() == "yes"
            state = graph.invoke(Command(resume=yes), here)
        print(f"{file.name}: {state['kind']}, {state['status']} {'; '.join(state['problems'])}")
    while question := input("\nYour question, or Enter to stop: ").strip():
        print(ask(question, ledger, llm, date.today().isoformat())["answer"])


if __name__ == "__main__":
    main()
