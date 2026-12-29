from conftest import make_docx, make_pdf


def test_all_files_are_listed_across_collections(client, upload):
    first = client.post("/api/collections", json={"name": "First"}).json()["id"]
    second = client.post("/api/collections", json={"name": "Second"}).json()["id"]
    upload(first, "a.txt", b"one")
    upload(second, "b.txt", b"two")
    files = client.get("/api/documents").json()
    assert [(f["filename"], f["collection_id"]) for f in files] == [
        ("a.txt", first),
        ("b.txt", second),
    ]
    assert all(f["created_at"] for f in files)


def test_originals_can_be_opened(client, collection, upload):
    def fetch(name, data):
        return client.get(f"/api/documents/{upload(collection, name, data)['id']}/file")

    pdf = fetch("a.pdf", make_pdf("Hello"))
    assert pdf.content.startswith(b"%PDF")
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"].startswith("inline")

    # Shown as plain text, so a page hidden in a text file can't run in the browser.
    page = b"<script>alert(1)</script>"
    text = fetch("notes.md", page)
    assert text.content == page
    assert text.headers["content-type"] == "text/plain; charset=utf-8"
    assert text.headers["x-content-type-options"] == "nosniff"

    word = fetch("r\u00e9sum\u00e9.docx", make_docx())
    assert word.headers["content-disposition"].startswith("attachment")

    assert client.get("/api/documents/missing/file").status_code == 404
