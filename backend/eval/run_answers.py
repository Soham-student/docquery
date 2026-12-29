"""Ask the real answer model 10 questions and save the replies for reading by hand.

    uv run python -m eval.run_answers

Uses about 10 requests of your API quota, or none with LLM_MODEL=ollama:... Finished answers are kept in
data/answers.json and not asked again; delete that file to start over.
"""

import json
import time

from app.answering import (
    NOT_FOUND,
    MissingKey,
    build_messages,
    check_citations,
    explain_error,
    make_model,
)
from app.config import ROOT, Settings
from app.retrieval import Models
from eval.run_retrieval import QUESTIONS, open_index

ANSWERABLE = [q["question"] for q in QUESTIONS[::6]]
UNANSWERABLE = [
    "How much does a zero trust product cost per user?",
    "What is the capital of Australia?",
    "Which company had the largest data breach in 2025?",
]
OUTPUT = ROOT / "data" / "answers.json"
PAUSE_SECONDS = 6  # stay under 10 requests a minute


def main() -> None:
    settings = Settings()
    try:
        model = make_model(settings)
    except MissingKey as error:
        raise SystemExit(str(error)) from error
    index, _ = open_index(Models(ROOT / "data" / "models"))
    saved = json.loads(OUTPUT.read_text("utf-8")) if OUTPUT.exists() else {}
    for question in ANSWERABLE + UNANSWERABLE:
        key = f"{settings.llm_model} | {question}"
        if key not in saved:
            passages = index.search("eval", question, settings.search_mode)
            cited: set[int] = set()
            start = time.perf_counter()
            try:
                stream = (
                    chunk.text
                    for chunk in model.stream(build_messages(question, passages))
                )
                answer = "".join(check_citations(stream, len(passages), cited))
            except Exception as error:
                raise SystemExit(
                    f"{explain_error(error, settings)}\n{type(error).__name__}"
                ) from error
            saved[key] = {
                "answer": answer,
                "seconds": round(time.perf_counter() - start, 1),
                "sources": {
                    n: f"{p.metadata['filename']} p.{p.metadata['page']}: {p.page_content}"
                    for n, p in enumerate(passages, 1)
                    if n in cited
                },
            }
            OUTPUT.write_text(json.dumps(saved, indent=2, ensure_ascii=False), "utf-8")
            if not settings.private:
                time.sleep(PAUSE_SECONDS)
        refused = NOT_FOUND in saved[key]["answer"]
        verdict = "ok" if refused == (question in UNANSWERABLE) else "CHECK"
        print(
            f"\n[{verdict}, {saved[key].get('seconds')} s] {question}\n{saved[key]['answer']}"
        )


if __name__ == "__main__":
    main()
