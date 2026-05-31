import io
import sys
from typing import Any, BinaryIO, Optional

from markitdown import DocumentConverter, DocumentConverterResult, StreamInfo

__plugin_interface_version__ = 1

_pdfminer_exc: Optional[BaseException] = None
_pdfplumber_exc: Optional[BaseException] = None

try:
    import pdfminer.high_level
    import pdfminer.pdfparser
    import pdfminer.pdfdocument
except ImportError as e:
    _pdfminer_exc = e

try:
    import pdfplumber
except ImportError as e:
    _pdfplumber_exc = e

ACCEPTED_MIME_TYPE_PREFIXES = ["application/pdf", "application/x-pdf"]
ACCEPTED_FILE_EXTENSIONS = [".pdf"]


class PdfPluginConverter(DocumentConverter):
    """
    PDF to Markdown converter that extracts document metadata and per-page text.

    Registers with priority=1, taking precedence over the built-in PdfConverter
    (priority=0). Falls back gracefully when optional dependencies are absent.
    """

    def accepts(
        self,
        file_stream: BinaryIO,
        stream_info: StreamInfo,
        **kwargs: Any,
    ) -> bool:
        mimetype = (stream_info.mimetype or "").lower()
        extension = (stream_info.extension or "").lower()
        if extension in ACCEPTED_FILE_EXTENSIONS:
            return True
        return any(mimetype.startswith(p) for p in ACCEPTED_MIME_TYPE_PREFIXES)

    def convert(
        self,
        file_stream: BinaryIO,
        stream_info: StreamInfo,
        **kwargs: Any,
    ) -> DocumentConverterResult:
        if _pdfminer_exc is not None and _pdfplumber_exc is not None:
            raise ImportError(
                "markitdown-pdf-plugin requires pdfminer.six or pdfplumber. "
                "Install with: pip install 'markitdown-pdf-plugin'"
            ) from _pdfminer_exc

        pdf_bytes = io.BytesIO(file_stream.read())

        metadata: dict[str, str] = {}
        if _pdfminer_exc is None:
            try:
                metadata = _extract_metadata(pdf_bytes)
            except Exception:
                pass

        pdf_bytes.seek(0)
        pages: list[str] = []
        try:
            if _pdfplumber_exc is None:
                pages = _extract_pages_pdfplumber(pdf_bytes)
            elif _pdfminer_exc is None:
                pages = _extract_pages_pdfminer(pdf_bytes)
        except Exception:
            if _pdfminer_exc is None:
                try:
                    pdf_bytes.seek(0)
                    pages = _extract_pages_pdfminer(pdf_bytes)
                except Exception:
                    pass

        parts: list[str] = []

        meta_block = _format_metadata(metadata)
        if meta_block:
            parts.append(meta_block)

        multi_page = len([p for p in pages if p.strip()]) > 1
        for i, page_text in enumerate(pages, 1):
            text = page_text.strip()
            if not text:
                continue
            if multi_page:
                parts.append(f"## Page {i}\n\n{text}")
            else:
                parts.append(text)

        markdown = "\n\n---\n\n".join(parts)
        return DocumentConverterResult(
            markdown=markdown,
            title=metadata.get("title"),
        )


def _extract_metadata(pdf_bytes: io.BytesIO) -> dict[str, str]:
    """Return a dict of human-readable PDF info fields."""
    pdf_bytes.seek(0)
    parser = pdfminer.pdfparser.PDFParser(pdf_bytes)
    doc = pdfminer.pdfdocument.PDFDocument(parser)

    if not doc.info:
        return {}

    info = doc.info[0]
    field_map = {
        "Title": "title",
        "Author": "author",
        "Subject": "subject",
        "Keywords": "keywords",
        "Creator": "creator",
    }
    result: dict[str, str] = {}
    for pdf_key, md_key in field_map.items():
        raw = info.get(pdf_key)
        if not raw:
            continue
        if isinstance(raw, bytes):
            # PDF strings may be UTF-16-BE (BOM \xfe\xff) or latin-1
            if raw.startswith(b"\xfe\xff"):
                raw = raw[2:].decode("utf-16-be", errors="replace")
            else:
                raw = raw.decode("latin-1", errors="replace")
        value = str(raw).strip()
        if value:
            result[md_key] = value

    return result


def _extract_pages_pdfplumber(pdf_bytes: io.BytesIO) -> list[str]:
    """Extract one text string per page using pdfplumber with inline table rendering."""
    pages: list[str] = []
    with pdfplumber.open(pdf_bytes) as pdf:
        for page in pdf.pages:
            try:
                tables = page.extract_tables() or []
                if tables:
                    body_text = page.extract_text() or ""
                    chunks: list[str] = []
                    if body_text.strip():
                        chunks.append(body_text.strip())
                    for table in tables:
                        md_table = _table_to_markdown(table)
                        if md_table:
                            chunks.append(md_table)
                    pages.append("\n\n".join(chunks))
                else:
                    pages.append(page.extract_text() or "")
            finally:
                page.close()
    return pages


def _extract_pages_pdfminer(pdf_bytes: io.BytesIO) -> list[str]:
    """Extract text from the whole document as a single page using pdfminer."""
    pdf_bytes.seek(0)
    text = pdfminer.high_level.extract_text(pdf_bytes) or ""
    return [text]


def _table_to_markdown(table: list[list]) -> str:
    """Convert a 2-D cell list to a GFM pipe table."""
    if not table:
        return ""

    rows = [[str(c) if c is not None else "" for c in row] for row in table]
    rows = [row for row in rows if any(c.strip() for c in row)]
    if not rows:
        return ""

    col_count = max(len(row) for row in rows)
    rows = [row + [""] * (col_count - len(row)) for row in rows]
    widths = [max(max(len(row[i]) for row in rows), 3) for i in range(col_count)]

    def fmt(row: list[str]) -> str:
        return "| " + " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)) + " |"

    header, *body = rows
    lines = [fmt(header), "| " + " | ".join("-" * w for w in widths) + " |"]
    lines += [fmt(row) for row in body]
    return "\n".join(lines)


def _format_metadata(metadata: dict[str, str]) -> str:
    """Render PDF metadata as a Markdown header block."""
    if not metadata:
        return ""

    lines: list[str] = []
    if title := metadata.get("title"):
        lines.append(f"# {title}")

    detail_fields = [
        ("author", "Author"),
        ("subject", "Subject"),
        ("keywords", "Keywords"),
        ("creator", "Creator"),
    ]
    details = [
        f"**{label}:** {metadata[key]}"
        for key, label in detail_fields
        if key in metadata
    ]
    if details:
        lines.append("  \n".join(details))

    return "\n\n".join(lines)


def register_converters(markitdown: Any, **kwargs: Any) -> None:
    """Register PdfPluginConverter with priority 1 (above the built-in at 0)."""
    markitdown.register_converter(PdfPluginConverter(), priority=1)
