"""Split a parsed file into passages and store them."""

import logging
from collections.abc import Callable
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.db import Database
from app.parsing import Page, ParseError, parse
from app.retrieval import SearchIndex

log = logging.getLogger(__name__)

CHUNK_TOKENS = 200
OVERLAP_TOKENS = 30


def split_pages(
    pages: list[Page],
    collection_id: str,
    document_id: str,
    filename: str,
    count_tokens: Callable[[str], int],
) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(
        separators=["\n\n", "\n", ". ", " ", ""],
        keep_separator="end",
        chunk_size=CHUNK_TOKENS,
        chunk_overlap=OVERLAP_TOKENS,
        length_function=count_tokens,
    )
    pieces = [
        (text, page.page) for page in pages for text in splitter.split_text(page.text)
    ]
    return [
        Document(
            text,
            metadata={
                "collection_id": collection_id,
                "document_id": document_id,
                "filename": filename,
                "page": page,
                "chunk_index": number,
            },
        )
        for number, (text, page) in enumerate(pieces)
    ]


def index_document(
    db: Database, index: SearchIndex, document: dict, path: Path
) -> None:
    document_id = document["id"]

    def on_scan(done: int, total: int) -> None:
        if not db.set_progress(
            document_id, f"Reading scanned page {done + 1} of {total}"
        ):
            raise ParseError("This file was deleted.")

    try:
        passages = split_pages(
            parse(path, on_scan), document["collection_id"], document_id, document["filename"],
            index.models.count_tokens,
        )  # fmt: skip
        index.add(passages)
        kept = db.finish_document(document_id, passages=len(passages))
    except ParseError as error:
        kept = db.finish_document(document_id, error=str(error))
    except Exception:
        log.exception("Indexing failed for document %s", document_id)
        kept = db.finish_document(
            document_id,
            error="Indexing failed. Check that Qdrant is running, then try again.",
        )
    if not kept:
        # Deleted while we were working: remove anything written after the delete.
        index.delete_document(document_id)
        path.unlink(missing_ok=True)
