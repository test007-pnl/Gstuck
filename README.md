# markitdown-pdf-plugin

A [markitdown](https://github.com/microsoft/markitdown) plugin for enhanced PDF to Markdown conversion.

## Features

- Extracts PDF document metadata (title, author, subject, keywords) and renders it as a Markdown header block
- Per-page text extraction with `## Page N` headings for multi-page documents
- Detects and renders tables as GFM pipe tables using [pdfplumber](https://github.com/jsvine/pdfplumber)
- Falls back to [pdfminer.six](https://github.com/pdfminer/pdfminer.six) when pdfplumber is unavailable
- Registers at **priority 1**, taking precedence over the built-in `PdfConverter` (priority 0)

## Installation

```bash
pip install markitdown-pdf-plugin
```

Or in development mode from this repository:

```bash
pip install -e .
```

## Usage

### CLI

```bash
markitdown --use-plugins path-to-file.pdf
```

### Python API

```python
from markitdown import MarkItDown

md = MarkItDown(enable_plugins=True)
result = md.convert("path-to-file.pdf")
print(result.markdown)
```

Or register the plugin manually without relying on entry-point discovery:

```python
from markitdown import MarkItDown
from markitdown_pdf_plugin import register_converters

md = MarkItDown()
register_converters(md)
result = md.convert("path-to-file.pdf")
print(result.markdown)
```

## Requirements

- Python ≥ 3.10
- markitdown ≥ 0.1.0
- pdfminer.six ≥ 20221105
- pdfplumber ≥ 0.10.0

## License

MIT
