"""Compare the three search modes on questions with known supporting quotes.

    uv run python -m eval.run_retrieval

A result counts as correct when a returned passage contains the quote. No answer
model is called. The index is kept in data/eval-index and rebuilt when the
corpus or the splitting settings change.
"""

import argparse
import hashlib
import json
import re
import shutil
import statistics
import time
from pathlib import Path

from langchain_core.documents import Document
from qdrant_client import QdrantClient

from app import indexing, retrieval
from app.config import ROOT, Settings
from app.parsing import parse

HERE = Path(__file__).parent
CORPUS = sorted((HERE / "corpus").glob("*.pdf"))


def load(name: str) -> list[dict]:
    return [json.loads(line) for line in (HERE / name).read_text("utf-8").splitlines()]


QUESTIONS = load("questions.jsonl")
# Written after the first settings were chosen. It has since been used to pick PASSAGES = 8.
NEW_QUESTIONS = load("questions_holdout.jsonl")
MODES = ["dense", "hybrid", "hybrid_rerank", "hybrid_colbert"]
K = retrieval.PASSAGES


def squash(text: str) -> str:
    """Ignore spacing, punctuation and line-break hyphens, which PDFs scatter freely."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def contains(passage: Document, item: dict) -> bool:
    same_file = passage.metadata["filename"] == item["file"]
    return same_file and squash(item["quote"]) in squash(passage.page_content)


def open_index(
    models: retrieval.Models,
) -> tuple[retrieval.SearchIndex, list[Document]]:
    passages = [
        passage
        for path in CORPUS
        for passage in indexing.split_pages(
            parse(path), "eval", path.name, path.name, models.count_tokens
        )
    ]
    state = json.dumps(
        [
            retrieval.DENSE_MODEL,
            retrieval.LATE_MODEL,
            [p.model_dump(mode="json") for p in passages],
        ]
    )
    key = hashlib.sha256(state.encode()).hexdigest()[:16]
    folder = ROOT / "data" / "eval-index"
    marker = folder / f"{key}.ready"
    if not marker.exists():
        shutil.rmtree(folder, ignore_errors=True)
    index = retrieval.SearchIndex(QdrantClient(path=str(folder / "qdrant")), models)
    if not marker.exists():
        print(f"Indexing {len(passages)} passages...", flush=True)
        index.add(passages)
        marker.touch()
    return index, passages


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--at-least", type=int, metavar="N", help="check only the default search"
    )
    minimum = parser.parse_args().at_least
    models = retrieval.Models(ROOT / "data" / "models")
    index, passages = open_index(models)
    everything = QUESTIONS + NEW_QUESTIONS
    missing = [
        q["question"] for q in everything if not any(contains(p, q) for p in passages)
    ]
    if missing:
        raise SystemExit(
            "No single passage contains the quote for:\n  " + "\n  ".join(missing)
        )
    if minimum:
        found = measure(index, Settings(_env_file=None).search_mode, everything)
        if found < minimum:
            raise SystemExit(
                f"Search got worse: {found}/{len(everything)}, expected {minimum}."
            )
        return
    print(f"{len(passages)} passages")
    for title, questions in {"Original": QUESTIONS, "New": NEW_QUESTIONS}.items():
        exact = sum(q["kind"] == "exact" for q in questions)
        print(f"\n{title} questions: {len(questions)} ({exact} exact)\n")
        print(
            f"| Search | Top 5 | Top {K} | Top {K} exact | Top {K} meaning | MRR@{K} | Time |"
        )
        print("|---|---|---|---|---|---|---|")
        for mode in MODES:
            measure(index, mode, questions)


def measure(index: retrieval.SearchIndex, mode: str, questions: list[dict]) -> int:
    index.search("eval", "warm up", mode)
    ranks, times = [], []
    for item in questions:
        start = time.perf_counter()
        found = index.search("eval", item["question"], mode, K)
        times.append(time.perf_counter() - start)
        ranks.append(next((i for i, p in enumerate(found, 1) if contains(p, item)), 0))
    kinds = [q["kind"] for q in questions]
    top5 = sum(0 < r <= 5 for r in ranks)
    exact, meaning = (
        sum(r > 0 for r, kind in zip(ranks, kinds) if kind == wanted)
        for wanted in ("exact", "meaning")
    )
    mrr = sum(1 / r for r in ranks if r) / len(ranks)
    print(
        f"| {mode} | {top5} | {exact + meaning} | {exact} | {meaning} | {mrr:.2f} "
        f"| {statistics.median(times) * 1000:.0f} ms |",
        flush=True,
    )
    return exact + meaning


if __name__ == "__main__":
    main()
