import sqlite3

from conftest import make_pdf
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient, models

from app.config import Settings
from app.db import Database
from app.main import create_app
from app.retrieval import STORE, SearchIndex


def start(tmp_path, index):
    return create_app(Settings(_env_file=None, data_dir=tmp_path), index, lambda: None)


def test_files_are_indexed_again_when_the_index_is_old_or_lost(
    tmp_path, models_, upload_to
):
    with TestClient(
        start(tmp_path, SearchIndex(QdrantClient(":memory:"), models_))
    ) as client:
        collection = client.post("/api/collections", json={"name": "Mine"}).json()["id"]
        upload_to(
            client, collection, "a.pdf", make_pdf("The warranty lasts two years.")
        )
        upload_to(client, collection, "blank.pdf", make_pdf(""))

    old = QdrantClient(":memory:")
    old.create_collection(
        STORE, {"dense": models.VectorParams(size=384, distance=models.Distance.COSINE)}
    )
    app = start(tmp_path, SearchIndex(old, models_))
    with TestClient(app) as client:
        app.state.indexer.submit(int).result()  # wait for the queue
        files = client.get(f"/api/collections/{collection}/documents").json()
        assert [(f["filename"], f["status"]) for f in files] == [
            ("a.pdf", "ready"),
            ("blank.pdf", "failed"),
        ]
        found = client.get(
            f"/api/collections/{collection}/search", params={"q": "warranty"}
        )
        assert "two years" in found.json()[0]["text"]


def test_an_index_that_is_up_to_date_is_left_alone(models_):
    client = QdrantClient(":memory:")
    assert SearchIndex(client, models_).is_new
    assert not SearchIndex(client, models_).is_new


def test_a_database_from_before_progress_still_opens(tmp_path):
    path = tmp_path / "old.db"
    Database(path)
    with sqlite3.connect(path) as db:
        db.execute("ALTER TABLE documents DROP COLUMN progress")
    db.close()
    database = Database(path)
    collection = database.add_collection("x")["id"]
    assert database.add_document("d", collection, "a.txt", "h")["progress"] is None
