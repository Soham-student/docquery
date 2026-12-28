"""Turn an uploaded file into plain text, keeping page numbers where they exist."""

import codecs
import zipfile
from dataclasses import dataclass
from pathlib import Path

import docx
from docx.table import Table
from pypdf import PdfReader

MAX_UNPACKED_BYTES = 200 * 1024 * 1024


class ParseError(Exception):
    """The message is shown to the user."""


@dataclass
class Page:
    text: str
    page: int | None = None


def parse(path: Path) -> list[Page]:
    kind = path.suffix.lower()
    try:
        pages = PARSERS[kind](path)
    except ParseError:
        raise
    except Exception as error:
        raise ParseError(
            f"This {kind[1:].upper()} could not be read. It may be damaged."
        ) from error
    pages = [page for page in pages if page.text.strip()]
    if not pages:
        if kind == ".pdf":
            raise ParseError(
                "No text found. This looks like a scanned PDF, which isn't supported."
            )
        raise ParseError("This file has no text in it.")
    return pages


def _pdf(path: Path) -> list[Page]:
    reader = PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        raise ParseError(
            "This PDF is password-protected. Remove the password and try again."
        )
    return [
        Page(page.extract_text(), number) for number, page in enumerate(reader.pages, 1)
    ]


def _docx(path: Path) -> list[Page]:
    # A DOCX is a zip, so a tiny upload can unpack into gigabytes.
    with zipfile.ZipFile(path) as archive:
        if sum(item.file_size for item in archive.infolist()) > MAX_UNPACKED_BYTES:
            raise ParseError("This DOCX is too large once unpacked.")
    blocks = []
    for block in docx.Document(str(path)).iter_inner_content():
        if isinstance(block, Table):
            blocks.append(
                "\n".join(" | ".join(c.text for c in row.cells) for row in block.rows)
            )
        else:
            blocks.append(block.text)
    return [Page("\n\n".join(blocks))]


def _text(path: Path) -> list[Page]:
    data = path.read_bytes()
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return [Page(data.decode("utf-16"))]
    if b"\x00" in data:
        raise ParseError("This is not a text file.")
    try:
        return [Page(data.decode("utf-8-sig"))]
    except UnicodeDecodeError:
        return [Page(data.decode("cp1252", errors="replace"))]


PARSERS = {".pdf": _pdf, ".docx": _docx, ".md": _text, ".txt": _text}
