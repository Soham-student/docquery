import hashlib
import json
import logging
import sqlite3
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from langchain_core.documents import Document
from langchain_core.runnables import Runnable
from pydantic import BaseModel, StringConstraints
from qdrant_client import QdrantClient

from app.answering import (
    NOT_FOUND,
    DailyLimit,
    build_messages,
    check_citations,
    explain_error,
    make_model,
    parse_suggestions,
    stream_text,
    suggestion_messages,
)
from app.config import Settings
from app.db import Database
from app.indexing import index_document
from app.parsing import FILE_TYPES
from app.retrieval import Models, SearchIndex

log = logging.getLogger(__name__)


def _text(max_length: int):
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length),
    ]


class NewCollection(BaseModel):
    name: _text(80)


class Question(BaseModel):
    question: _text(1000)


def event(name: str, data) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


def as_sources(passages: list[Document]) -> list[dict]:
    return [
        {
            "number": number,
            "document_id": p.metadata["document_id"],
            "filename": p.metadata["filename"],
            "page": p.metadata["page"],
            "text": p.page_content,
        }
        for number, p in enumerate(passages, 1)
    ]


def create_app(
    settings: Settings | None = None,
    index: SearchIndex | None = None,
    model_factory: Callable[[], Runnable] | None = None,
) -> FastAPI:
    settings = settings or Settings()
    model_factory = model_factory or (lambda: make_model(settings))
    uploads = settings.data_dir / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    db = Database(settings.data_dir / "docquery.db")
    index = index or SearchIndex(
        QdrantClient(url=settings.qdrant_url, timeout=30),
        Models(settings.data_dir / "models"),
    )

    # Load models now, so the first question doesn't wait for a download.
    index.models.late.model  # noqa: B018
    if settings.search_mode == "hybrid_rerank":
        index.models.reranker  # noqa: B018

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        app.state.indexer.shutdown(cancel_futures=True)

    app = FastAPI(title="DocQuery", lifespan=lifespan)
    # One file at a time: embedding is heavy, and searches need the CPU too.
    app.state.indexer = ThreadPoolExecutor(max_workers=1)

    def stored_file(document: dict) -> Path:
        return uploads / (document["id"] + Path(document["filename"]).suffix.lower())

    def ask_model() -> Runnable:
        model = model_factory()
        # The limit guards against cloud costs, and a local model has none.
        if not settings.private and not db.use_request(settings.daily_requests):
            raise DailyLimit(
                f"DocQuery's own daily limit of {settings.daily_requests} requests is used up. "
                "It resets at midnight UTC. Change it with DAILY_REQUESTS in the .env file."
            )
        return model

    def require_collection(collection_id: str) -> dict:
        if not (collection := db.collection(collection_id)):
            raise HTTPException(404, "That collection no longer exists.")
        return collection

    if index.is_new:
        for document in db.reopen_documents():
            app.state.indexer.submit(
                index_document, db, index, document, stored_file(document)
            )

    @app.get("/api/health")
    def health():
        try:
            index.client.get_collections()
        except Exception as error:
            raise HTTPException(503, "Qdrant is not reachable.") from error
        return {
            "status": "ok",
            "model": settings.llm_model,
            "private": settings.private,
            "search_mode": settings.search_mode,
        }

    @app.get("/api/collections")
    def list_collections():
        return db.collections()

    @app.post("/api/collections", status_code=201)
    def create_collection(body: NewCollection):
        return db.add_collection(body.name)

    @app.delete("/api/collections/{collection_id}", status_code=204)
    def delete_collection(collection_id: str):
        require_collection(collection_id)
        documents = db.documents(collection_id)
        db.delete_collection(collection_id)
        index.delete_collection(collection_id)
        for document in documents:
            stored_file(document).unlink(missing_ok=True)

    @app.get("/api/collections/{collection_id}/documents")
    def list_documents(collection_id: str):
        require_collection(collection_id)
        return db.documents(collection_id)

    @app.post("/api/collections/{collection_id}/documents", status_code=202)
    def upload_document(collection_id: str, file: UploadFile):
        require_collection(collection_id)
        filename = Path((file.filename or "").replace("\\", "/")).name[-200:]
        if Path(filename).suffix.lower() not in FILE_TYPES:
            raise HTTPException(
                415, "Only PDF, DOCX, Markdown and TXT files are supported."
            )
        limit = settings.max_upload_mb * 1024 * 1024
        data = file.file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, f"Files can be up to {settings.max_upload_mb} MB.")
        document_id = str(uuid.uuid4())
        path = stored_file({"id": document_id, "filename": filename})
        path.write_bytes(data)
        try:
            document = db.add_document(
                document_id, collection_id, filename, hashlib.sha256(data).hexdigest()
            )
        except sqlite3.IntegrityError as error:
            path.unlink(missing_ok=True)
            raise HTTPException(
                409, "This file is already in the collection."
            ) from error
        app.state.indexer.submit(index_document, db, index, document, path)
        return document

    @app.delete("/api/documents/{document_id}", status_code=204)
    def delete_document(document_id: str):
        if not (document := db.document(document_id)):
            raise HTTPException(404, "That file no longer exists.")
        # Record first: an indexing job still running sees it gone and cleans up after itself.
        db.delete_document(document_id)
        index.delete_document(document_id)
        stored_file(document).unlink(missing_ok=True)

    @app.get("/api/documents")
    def list_all_documents():
        return db.all_documents()

    @app.get("/api/documents/{document_id}/file")
    def original_file(document_id: str):
        document = db.document(document_id)
        if not document or not (path := stored_file(document)).exists():
            raise HTTPException(404, "That file no longer exists.")
        # Browsers can show PDFs and plain text. Text is never served as anything they would run.
        shown = {".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/plain"}
        media_type = shown.get(path.suffix)
        return FileResponse(
            path,
            filename=document["filename"],
            media_type=media_type or "application/octet-stream",
            content_disposition_type="inline" if media_type else "attachment",
            headers={"X-Content-Type-Options": "nosniff"},
        )

    @app.get("/api/collections/{collection_id}/exchanges")
    def list_exchanges(collection_id: str):
        require_collection(collection_id)
        return db.exchanges(collection_id)

    @app.delete("/api/collections/{collection_id}/exchanges", status_code=204)
    def clear_exchanges(collection_id: str):
        require_collection(collection_id)
        db.clear_exchanges(collection_id)

    @app.get("/api/collections/{collection_id}/search")
    def search(collection_id: str, q: _text(1000)):
        """The passages alone, without asking the answer model."""
        require_collection(collection_id)
        return as_sources(index.search(collection_id, q, settings.search_mode))

    @app.post("/api/collections/{collection_id}/suggestions")
    def suggest(collection_id: str) -> list[str]:
        require_collection(collection_id)
        if not (passages := index.sample(collection_id, 8)):
            raise HTTPException(409, "Add a file first.")
        try:
            return parse_suggestions(
                "".join(stream_text(ask_model(), suggestion_messages(passages)))
            )
        except Exception as error:
            raise HTTPException(502, explain_error(error, settings)) from error

    def answer(collection_id: str, question: str) -> Iterator[str]:
        earlier = [
            (e["question"], e["answer"]) for e in db.exchanges(collection_id)[-3:]
        ]
        try:
            passages = index.search(
                collection_id,
                question,
                settings.search_mode,
                previous=earlier[-1][0] if earlier else "",
            )
        except Exception:
            log.exception("Search failed")
            yield event(
                "error", {"message": "Search failed. Check that Qdrant is running."}
            )
            return
        sources = as_sources(passages)
        yield event("sources", sources)
        if not passages:
            yield event("token", NOT_FOUND)
            yield event("done", {"cited": []})
            return
        cited: set[int] = set()
        written = ""
        try:
            stream = stream_text(
                ask_model(), build_messages(question, passages, earlier)
            )
            for text in check_citations(stream, len(passages), cited):
                written += text
                yield event("token", text)
        except Exception as error:  # noqa: BLE001 - any provider error becomes a message
            log.warning("Answering failed: %s: %.300s", type(error).__name__, error)
            yield event("error", {"message": explain_error(error, settings)})
            return
        used = [s for s in sources if s["number"] in cited]
        db.add_exchange(collection_id, question, written, used)
        yield event("done", {"cited": sorted(cited)})

    @app.post("/api/collections/{collection_id}/ask")
    def ask(collection_id: str, body: Question):
        require_collection(collection_id)
        return StreamingResponse(
            answer(collection_id, body.question),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return app
