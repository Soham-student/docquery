import io
import time

import pytest
from docx import Document as Docx
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from qdrant_client import QdrantClient
from reportlab.pdfgen import canvas

from app.config import ROOT, Settings
from app.main import create_app
from app.retrieval import Models, SearchIndex


def make_pdf(*pages: str) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for text in pages:
        if text:
            pdf.drawString(72, 720, text)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def make_docx() -> bytes:
    doc = Docx()
    doc.add_paragraph("Before the table.")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Warranty"
    table.cell(0, 1).text = "24 months"
    doc.add_paragraph("After the table.")
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


@pytest.fixture(scope="session")
def models():
    return Models(ROOT / "data" / "models")


@pytest.fixture
def index(models):
    return SearchIndex(QdrantClient(":memory:"), models)


@pytest.fixture
def replies():
    """Put the fake model's next replies (text or an exception) here."""
    return []


@pytest.fixture
def client(tmp_path, index, replies):
    def model_factory():
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return GenericFakeChatModel(messages=iter([AIMessage(reply)]))

    settings = Settings(_env_file=None, data_dir=tmp_path, max_upload_mb=1)
    with TestClient(create_app(settings, index, model_factory)) as test_client:
        yield test_client


@pytest.fixture
def collection(client):
    return client.post("/api/collections", json={"name": "Manuals"}).json()["id"]


@pytest.fixture
def upload(client):
    """Upload a file and wait until indexing finishes."""

    def _upload(collection_id, name, data):
        response = client.post(
            f"/api/collections/{collection_id}/documents", files={"file": (name, data)}
        )
        assert response.status_code == 202, response.text
        for _ in range(200):
            documents = client.get(f"/api/collections/{collection_id}/documents").json()
            document = next(d for d in documents if d["id"] == response.json()["id"])
            if document["status"] != "indexing":
                return document
            time.sleep(0.05)
        raise AssertionError("indexing did not finish")

    return _upload
