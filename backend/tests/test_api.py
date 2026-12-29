import json

from conftest import make_docx, make_pdf


def ask(client, collection_id, question="How long is the warranty?"):
    response = client.post(
        f"/api/collections/{collection_id}/ask", json={"question": question}
    )
    assert response.status_code == 200, response.text
    events = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        events.append(
            (name.removeprefix("event: "), json.loads(data.removeprefix("data: ")))
        )
    return events


def test_every_file_type_is_indexed(client, collection, upload):
    files = [
        ("a.pdf", make_pdf("The warranty lasts two years.")),
        ("b.docx", make_docx()),
        ("c.md", b"# Notes\n\nCleaning"),
        ("d.TXT", b"Plain text"),
    ]
    for name, data in files:
        document = upload(collection, name, data)
        assert (document["status"], document["error"]) == ("ready", None)
        assert document["passages"] >= 1


def test_answer_streams_with_sources(client, collection, upload, replies):
    upload(collection, "a.pdf", make_pdf("Cover", "The warranty lasts two years."))
    replies.append("It lasts two years [1]. Also this [9].")
    events = ask(client, collection)
    assert events[0][0] == "sources"
    source = events[0][1][0]
    assert (source["number"], source["filename"], source["page"]) == (1, "a.pdf", 2)
    assert "two years" in source["text"]
    assert (
        "".join(d for n, d in events if n == "token")
        == "It lasts two years [1]. Also this."
    )
    assert events[-1] == ("done", {"cited": [1]})


def test_empty_collection_answers_without_calling_the_model(client, collection):
    events = ask(client, collection)
    assert "couldn't find" in events[1][1]
    assert events[-1][0] == "done"


def test_model_failure_is_reported(client, collection, upload, replies):
    upload(collection, "a.txt", b"The warranty lasts two years.")
    replies.append(Exception("429 RESOURCE_EXHAUSTED"))
    name, data = ask(client, collection)[-1]
    assert name == "error" and "limit" in data["message"]


def test_blank_pdf_reports_why(client, collection, upload):
    document = upload(collection, "blank.pdf", make_pdf(""))
    assert document["status"] == "failed" and "no text" in document["error"]


def test_search_without_an_answer(client, collection, upload):
    upload(collection, "a.pdf", make_pdf("The warranty lasts two years."))
    url = f"/api/collections/{collection}/search"
    [found] = client.get(url, params={"q": "warranty"}).json()
    assert (found["number"], found["filename"], found["page"]) == (1, "a.pdf", 1)
    assert client.get(url, params={"q": " "}).status_code == 422
    assert (
        client.get("/api/collections/missing/search", params={"q": "x"}).status_code
        == 404
    )


def test_rejected_uploads(client, collection, upload):
    def post(name, data, target=collection):
        return client.post(
            f"/api/collections/{target}/documents", files={"file": (name, data)}
        )

    upload(collection, "a.txt", b"hello")
    assert post("copy.txt", b"hello").status_code == 409
    assert post("a.exe", b"hello").status_code == 415
    assert post("big.txt", b"x" * (1024 * 1024 + 1)).status_code == 413
    assert post("a.txt", b"hello", "missing").status_code == 404


def test_deleting_a_document_removes_everything(client, collection, upload, tmp_path):
    document = upload(collection, "a.txt", b"The warranty lasts two years.")
    assert len(list((tmp_path / "uploads").iterdir())) == 1
    assert client.delete(f"/api/documents/{document['id']}").status_code == 204
    assert list((tmp_path / "uploads").iterdir()) == []
    assert client.get(f"/api/collections/{collection}/documents").json() == []
    assert ask(client, collection)[0] == ("sources", [])
    assert client.delete(f"/api/documents/{document['id']}").status_code == 404


def test_deleting_a_collection_removes_its_files(client, collection, upload, tmp_path):
    upload(collection, "a.txt", b"The warranty lasts two years.")
    assert client.delete(f"/api/collections/{collection}").status_code == 204
    assert client.get("/api/collections").json() == []
    assert list((tmp_path / "uploads").iterdir()) == []


def test_document_deleted_while_indexing_leaves_nothing(
    client, collection, index, monkeypatch
):
    real_add = index.add

    def add_then_delete(passages):
        real_add(passages)
        client.delete(f"/api/documents/{passages[0].metadata['document_id']}")
        real_add(passages)  # the write lands after the delete

    monkeypatch.setattr(index, "add", add_then_delete)
    client.post(
        f"/api/collections/{collection}/documents",
        files={"file": ("a.txt", b"warranty")},
    )
    client.app.state.indexer.shutdown(wait=True)
    assert index.search(collection, "warranty", "hybrid") == []


def test_blank_input_is_rejected(client, collection):
    assert client.post("/api/collections", json={"name": "  "}).status_code == 422
    assert (
        client.post(
            f"/api/collections/{collection}/ask", json={"question": " "}
        ).status_code
        == 422
    )
    assert (
        client.post("/api/collections/missing/ask", json={"question": "x"}).status_code
        == 404
    )


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"
