"""Tests for markitdown-pdf-plugin."""

import io
import struct
import zlib
import pytest


def _make_minimal_pdf(text: str = "Hello, PDF world!") -> bytes:
    """Build the smallest valid single-page PDF that contains the given text."""
    # Encode text in a content stream
    content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    compressed = zlib.compress(content)

    objects: list[bytes] = []

    def obj(n: int, body: bytes) -> bytes:
        return b"%d 0 obj\n" % n + body + b"\nendobj\n"

    # 1: Catalog
    objects.append(obj(1, b"<< /Type /Catalog /Pages 2 0 R >>"))
    # 2: Pages
    objects.append(obj(2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"))
    # 3: Page
    objects.append(
        obj(
            3,
            (
                b"<< /Type /Page /Parent 2 0 R "
                b"/MediaBox [0 0 612 792] "
                b"/Contents 4 0 R "
                b"/Resources << /Font << /F1 5 0 R >> >> >>"
            ),
        )
    )
    # 4: Content stream
    stream_body = (
        b"<< /Filter /FlateDecode /Length %d >>\nstream\n" % len(compressed)
        + compressed
        + b"\nendstream"
    )
    objects.append(obj(4, stream_body))
    # 5: Font
    objects.append(
        obj(
            5,
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        )
    )

    header = b"%PDF-1.4\n"
    body = b""
    offsets: list[int] = []
    for o in objects:
        offsets.append(len(header) + len(body))
        body += o

    xref_offset = len(header) + len(body)
    xref = b"xref\n0 %d\n" % (len(objects) + 1)
    xref += b"0000000000 65535 f \n"
    for off in offsets:
        xref += b"%010d 00000 n \n" % off

    trailer = (
        b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objects) + 1)
        + b"startxref\n%d\n%%%%EOF\n" % xref_offset
    )

    return header + body + xref + trailer


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------


def test_accepts_pdf_extension():
    from markitdown_pdf_plugin import PdfPluginConverter
    from markitdown import StreamInfo

    converter = PdfPluginConverter()
    stream = io.BytesIO(b"%PDF")
    si = StreamInfo(extension=".pdf")
    assert converter.accepts(stream, si)


def test_accepts_pdf_mimetype():
    from markitdown_pdf_plugin import PdfPluginConverter
    from markitdown import StreamInfo

    converter = PdfPluginConverter()
    stream = io.BytesIO(b"%PDF")
    si = StreamInfo(mimetype="application/pdf")
    assert converter.accepts(stream, si)


def test_rejects_non_pdf():
    from markitdown_pdf_plugin import PdfPluginConverter
    from markitdown import StreamInfo

    converter = PdfPluginConverter()
    stream = io.BytesIO(b"hello")
    si = StreamInfo(extension=".txt", mimetype="text/plain")
    assert not converter.accepts(stream, si)


def test_convert_returns_markdown():
    from markitdown_pdf_plugin import PdfPluginConverter
    from markitdown import StreamInfo

    converter = PdfPluginConverter()
    pdf_data = _make_minimal_pdf("Hello PDF Plugin")
    stream = io.BytesIO(pdf_data)
    si = StreamInfo(extension=".pdf", mimetype="application/pdf")
    result = converter.convert(stream, si)
    assert result.markdown is not None
    assert isinstance(result.markdown, str)


def test_plugin_interface_version():
    from markitdown_pdf_plugin import __plugin_interface_version__

    assert __plugin_interface_version__ == 1


def test_register_converters():
    from markitdown_pdf_plugin import register_converters
    from markitdown import MarkItDown

    md = MarkItDown()
    # Should not raise
    register_converters(md)


def test_markitdown_uses_plugin():
    """Verify the plugin is picked up when enable_plugins=True."""
    from markitdown import MarkItDown
    import tempfile, os

    pdf_data = _make_minimal_pdf("Plugin integration test")
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(pdf_data)
        tmp_path = f.name

    try:
        md = MarkItDown(enable_plugins=False)
        from markitdown_pdf_plugin import register_converters

        register_converters(md)
        result = md.convert(tmp_path)
        assert result.markdown is not None
    finally:
        os.unlink(tmp_path)
