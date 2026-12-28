"""Compare the three search modes on questions with known supporting quotes.

    uv run python -m eval.run_retrieval

A result counts as correct when a returned passage contains the quote. No answer
model is called. The index is kept in data/eval-index and rebuilt when the
corpus or the splitting settings change.
"""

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
from app.config import ROOT
from app.parsing import parse

HERE = Path(__file__).parent
CORPUS = sorted((HERE / "corpus").glob("*.pdf"))
QUESTIONS = [
    json.loads(line)
    for line in (HERE / "questions.jsonl").read_text("utf-8").splitlines()
]
MODES = ["dense", "hybrid", "hybrid_rerank"]
K = 5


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
        [retrieval.DENSE_MODEL, [p.model_dump(mode="json") for p in passages]]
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
    models = retrieval.Models(ROOT / "data" / "models")
    index, passages = open_index(models)
    missing = [
        q["question"] for q in QUESTIONS if not any(contains(p, q) for p in passages)
    ]
    if missing:
        raise SystemExit(
            "No single passage contains the quote for:\n  " + "\n  ".join(missing)
        )

    kinds = ["exact", "meaning"]
    counts = {kind: sum(q["kind"] == kind for q in QUESTIONS) for kind in kinds}
    print(f"{len(passages)} passages, {len(QUESTIONS)} questions {counts}\n")
    print(
        f"| Search | Hit@{K} | Hit@{K} exact | Hit@{K} meaning | MRR@{K} | Median time |"
    )
    print("|---|---|---|---|---|---|")
    misses = {}
    for mode in MODES:
        index.search("eval", "warm up", mode)
        ranks, times = [], []
        for item in QUESTIONS:
            start = time.perf_counter()
            found = index.search("eval", item["question"], mode, K)
            times.append(time.perf_counter() - start)
            ranks.append(
                next((i for i, p in enumerate(found, 1) if contains(p, item)), 0)
            )
        misses[mode] = [q["question"] for q, rank in zip(QUESTIONS, ranks) if not rank]

        def hits(kind=None, ranks=ranks):
            chosen = [
                r > 0 for q, r in zip(QUESTIONS, ranks) if kind in (None, q["kind"])
            ]
            return f"{sum(chosen)}/{len(chosen)}"

        mrr = sum(1 / r for r in ranks if r) / len(ranks)
        print(
            f"| {mode} | {hits()} | {hits('exact')} | {hits('meaning')} | {mrr:.2f} "
            f"| {statistics.median(times) * 1000:.0f} ms |",
            flush=True,
        )
    for mode, questions in misses.items():
        print(f"\nMissed by {mode}:", *questions, sep="\n  ")


if __name__ == "__main__":
    main()
