"""Bounded local text/Markdown/HTML/PDF extraction; no URL fetching or OCR."""

import io
from pathlib import Path
from uuid import uuid4
from bs4 import BeautifulSoup
from .models import Chunk, Chunking, Page


def extract(path: Path) -> tuple[Page, ...]:
    return extract_with_metadata(path)[0]


def extract_with_metadata(path: Path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > 5_000_000:
        raise ValueError("Expected a local document of at most 5 MB")
    with path.open("rb") as source:
        data = source.read(5_000_001)
    if len(data) > 5_000_000:
        raise ValueError("Document exceeds size limit")
    suffix = path.suffix.lower()
    details = {"filename": path.name, "format": suffix.lstrip(".")}
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted or len(reader.pages) > 100:
            raise ValueError("Encrypted PDFs and more than 100 pages are unsupported")
        if reader.metadata:
            for field in ("title", "author"):
                value = getattr(reader.metadata, field, None)
                if value:
                    details[field] = str(value)[:500]
        pages = []
        total = 0
        for i, page in enumerate(reader.pages, 1):
            # Limit decompressed content before invoking text extraction.
            content = page.get_contents()
            if content and len(content.get_data()) > 2_000_000:
                raise ValueError("PDF page content exceeds limit")
            text = page.extract_text() or ""
            total += len(text)
            if total > 1_000_000:
                raise ValueError("Extracted text exceeds limit")
            pages.append(Page(number=i, text=text))
    elif suffix in (".txt", ".md", ".html", ".htm"):
        text = data.decode("utf-8-sig")
        if suffix in (".html", ".htm"):
            soup = BeautifulSoup(text, "html.parser")
            if soup.title:
                details["title"] = soup.title.get_text(" ", strip=True)[:500]
            for element in soup(["script", "style", "noscript", "iframe"]):
                element.decompose()
            text = soup.get_text("\n", strip=True)
        elif suffix == ".md":
            headings = [
                line.lstrip("# ") for line in text.splitlines() if line.startswith("# ")
            ]
            if headings:
                details["title"] = headings[0][:500]
        pages = [Page(number=1, text=text)]
    else:
        raise ValueError("Supported files: UTF-8 txt/md/html or text PDF")
    if not any(p.text.strip() for p in pages):
        raise ValueError("No extractable text; scanned PDFs need external OCR")
    details.update(
        page_count=str(len(pages)), character_count=str(sum(len(p.text) for p in pages))
    )
    return tuple(pages), details


def chunk_pages(pages, document_id, version_id, config: Chunking):
    config = Chunking.model_validate(config)
    chunks = []
    for page in pages:
        page = Page.model_validate(page)
        for start in range(0, len(page.text), config.size - config.overlap):
            end = min(len(page.text), start + config.size)
            if page.text[start:end].strip():
                chunks.append(
                    Chunk(
                        id=str(uuid4()),
                        document_id=document_id,
                        version_id=version_id,
                        page=page.number,
                        start=start,
                        end=end,
                        text=page.text[start:end],
                    )
                )
            if end == len(page.text):
                break
    if not chunks or len(chunks) > 1000:
        raise ValueError("Require 1 to 1000 chunks per document")
    return chunks
