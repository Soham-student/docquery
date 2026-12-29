import io

import pypdfium2 as pdfium
import pytest
from conftest import make_pdf
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from test_api import ask

import app.parsing
from app.parsing import ParseError, parse


def make_scan(*texts: str, typed: str = "") -> bytes:
    """A PDF whose pages are pictures of text, plus an optional page of real text."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for text in texts:
        picture = pdfium.PdfDocument(make_pdf(text))[0].render(scale=2).to_pil()
        pdf.drawImage(ImageReader(picture), 0, 0, *pdf._pagesize)
        pdf.showPage()
    if typed:
        pdf.drawString(72, 720, typed)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def test_only_scanned_pages_are_read_as_pictures(tmp_path):
    path = tmp_path / "scan.pdf"
    path.write_bytes(
        make_scan("The kettle warranty lasts two years.", typed="Typed page")
    )
    progress = []
    pages = parse(path, lambda done, total: progress.append((done, total)))
    assert [p.page for p in pages] == [1, 2]
    assert "warranty lasts two years" in pages[0].text
    assert pages[1].text.strip() == "Typed page"
    assert progress == [(0, 1)]


def test_too_many_scanned_pages_are_refused_before_any_work(tmp_path, monkeypatch):
    monkeypatch.setattr(app.parsing, "MAX_SCANNED_PAGES", 1)
    path = tmp_path / "scan.pdf"
    path.write_bytes(make_scan("One", "Two"))
    with pytest.raises(ParseError, match="2 scanned pages"):
        parse(path)


def test_a_scan_can_be_uploaded_and_searched(client, collection, upload, replies):
    document = upload(
        collection, "scan.pdf", make_scan("The kettle warranty lasts two years.")
    )
    assert (document["status"], document["progress"]) == ("ready", None)
    replies.append("Two years [1].")
    source = ask(client, collection)[0][1][0]
    assert "two years" in source["text"] and source["page"] == 1


def test_deleting_a_scan_stops_the_reading(client, collection, monkeypatch):
    read = []

    def slow_read(image):
        read.append(1)
        document = client.get(f"/api/collections/{collection}/documents").json()[0]
        assert document["progress"] == "Reading scanned page 1 of 3"
        client.delete(f"/api/documents/{document['id']}")
        return "text"

    monkeypatch.setattr(app.parsing, "read_picture", slow_read)
    client.post(
        f"/api/collections/{collection}/documents",
        files={"file": ("scan.pdf", make_scan("One", "Two", "Three"))},
    )
    client.app.state.indexer.shutdown(wait=True)
    assert len(read) == 1
