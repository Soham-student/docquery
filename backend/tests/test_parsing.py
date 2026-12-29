import pytest
from conftest import make_docx, make_pdf

from app.parsing import ParseError, parse


def write(tmp_path, name, data):
    path = tmp_path / name
    path.write_bytes(data)
    return path


def test_pdf_keeps_page_numbers_and_skips_blank_pages(tmp_path):
    pages = parse(write(tmp_path, "a.pdf", make_pdf("First page", "", "Third page")))
    assert [(p.page, p.text.strip()) for p in pages] == [
        (1, "First page"),
        (3, "Third page"),
    ]


def test_docx_keeps_tables_in_reading_order(tmp_path):
    [page] = parse(write(tmp_path, "a.docx", make_docx()))
    assert page.page is None
    assert (
        page.text.index("Before")
        < page.text.index("Warranty | 24 months")
        < page.text.index("After")
    )


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_text_encodings(tmp_path, encoding):
    [page] = parse(write(tmp_path, "a.txt", "café menu".encode(encoding)))
    assert page.text == "café menu"


@pytest.mark.parametrize(
    "name, data, message",
    [
        ("blank.pdf", make_pdf("", ""), "no text"),
        ("bad.pdf", b"not a pdf", "could not be read"),
        ("bad.docx", b"not a docx", "could not be read"),
        ("empty.txt", b"  \n ", "no text"),
        ("binary.txt", b"abc\x00\x01\x02", "not a text file"),
    ],
)
def test_unreadable_files_explain_why(tmp_path, name, data, message):
    with pytest.raises(ParseError, match=message):
        parse(write(tmp_path, name, data))
