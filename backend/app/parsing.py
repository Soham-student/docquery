"""Turn an uploaded file into plain text, keeping page numbers where they exist."""

import codecs
import io
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import docx
import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw
from docx.table import Table
from pypdf import PdfReader
from rapidocr import RapidOCR

MAX_UNPACKED_BYTES = 200 * 1024 * 1024
# A page takes 5 to 20 seconds on a laptop, and other files wait their turn.
MAX_SCANNED_PAGES = 50


class ParseError(Exception):
    """The message is shown to the user."""


@dataclass
class Page:
    text: str
    page: int | None = None


OnScan = Callable[[int, int], None]


def parse(path: Path, on_scan: OnScan = lambda done, total: None) -> list[Page]:
    """`on_scan` hears about progress before each scanned page, and may raise ParseError to stop."""
    kind = path.suffix.lower()
    try:
        pages = _pdf(path, on_scan) if kind == ".pdf" else PARSERS[kind](path)
    except ParseError:
        raise
    except Exception as error:
        raise ParseError(
            f"This {kind[1:].upper()} could not be read. It may be damaged."
        ) from error
    pages = [page for page in pages if page.text.strip()]
    if not pages:
        raise ParseError("This file has no text in it.")
    return pages


def _pdf(path: Path, on_scan: OnScan) -> list[Page]:
    # Read into memory so the file can be deleted meanwhile, which Windows would otherwise block.
    data = path.read_bytes()
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted and not reader.decrypt(""):
        raise ParseError(
            "This PDF is password-protected. Remove the password and try again."
        )
    pages = [
        Page(page.extract_text(), number) for number, page in enumerate(reader.pages, 1)
    ]
    empty = [page for page in pages if not page.text.strip()]
    if not empty:
        return pages

    pdf = pdfium.PdfDocument(data)
    try:
        scans = [page for page in empty if _has_picture(pdf[page.page - 1])]
        if len(scans) > MAX_SCANNED_PAGES:
            raise ParseError(
                f"This PDF has {len(scans)} scanned pages. The limit is {MAX_SCANNED_PAGES}, "
                "so split it into smaller files."
            )
        for done, page in enumerate(scans):
            on_scan(done, len(scans))
            sheet = pdf[page.page - 1]
            # 150 dots per inch reads well, but an oversized page must not fill the memory.
            scale = min(150 / 72, 2500 / max(sheet.get_size()))
            page.text = read_picture(sheet.render(scale=scale).to_numpy())
    finally:
        pdf.close()
    return pages


def _has_picture(page: pdfium.PdfPage) -> bool:
    return any(True for _ in page.get_objects(filter=[pdfium_raw.FPDF_PAGEOBJ_IMAGE]))


@cache
def _ocr() -> RapidOCR:
    return RapidOCR(params={"EngineConfig.onnxruntime.intra_op_num_threads": 2})


def read_picture(image: np.ndarray) -> str:
    return "\n".join(_ocr()(image).txts or [])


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


PARSERS = {".docx": _docx, ".md": _text, ".txt": _text}
FILE_TYPES = {".pdf", *PARSERS}
