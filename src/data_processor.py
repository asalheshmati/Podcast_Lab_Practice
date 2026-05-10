from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import re

try:
    import requests
except ImportError:
    requests = None

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None


@dataclass
class SourcePayload:
    source_type: str
    title: str
    content: str
    metadata: Dict[str, str]


def _clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text


def _extract_pdf_text(pdf_path: Path) -> str:
    if PdfReader is None:
        raise ImportError("pypdf is not installed.")
    reader = PdfReader(str(pdf_path))
    pages: List[str] = []
    for page in reader.pages:
        extracted = page.extract_text() or ""
        if extracted.strip():
            pages.append(extracted)
    return _clean_text("\n".join(pages))


def _extract_article_text(url: str, timeout: int = 15) -> Tuple[str, str]:
    if requests is None:
        raise ImportError("requests is not installed.")
    headers = {
        "User-Agent": "Mozilla/5.0 (PodcastStudio/1.0)",
    }
    response = requests.get(url, headers=headers, timeout=timeout)
    response.raise_for_status()
    html = response.text

    title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    title = title_match.group(1) if title_match else url

    text_blocks = re.findall(r">([^<>]{40,})<", html)
    filtered = [
        _clean_text(block)
        for block in text_blocks
        if len(_clean_text(block)) >= 40
    ]
    if filtered:
        return _clean_text(title), _clean_text(" ".join(filtered))
    return _clean_text(title), _clean_text(response.text)


def process_input(
    *,
    text_input: str = "",
    pdf_file: Optional[str] = None,
    article_url: str = "",
) -> SourcePayload:
    provided = [bool(text_input.strip()), bool(pdf_file), bool(article_url.strip())]
    if sum(provided) != 1:
        raise ValueError("Provide exactly one source: text, PDF, or URL.")

    if text_input.strip():
        content = _clean_text(text_input)
        if not content:
            raise ValueError("Text input was empty after cleaning.")
        return SourcePayload(
            source_type="text",
            title="Pasted Text",
            content=content,
            metadata={"source": "text"},
        )

    if pdf_file:
        pdf_path = Path(pdf_file)
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF file not found: {pdf_file}")
        content = _extract_pdf_text(pdf_path)
        if not content:
            raise ValueError("No readable text found in the PDF.")
        return SourcePayload(
            source_type="pdf",
            title=pdf_path.stem,
            content=content,
            metadata={"source": "pdf", "filename": pdf_path.name},
        )

    if article_url.strip():
        title, content = _extract_article_text(article_url.strip())
        if not content:
            raise ValueError("Could not extract content from the URL.")
        return SourcePayload(
            source_type="article",
            title=title,
            content=content,
            metadata={"source": "url", "url": article_url.strip()},
        )

    raise ValueError("No input source provided.")
