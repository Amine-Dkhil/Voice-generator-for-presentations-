"""Rasterize each PDF page to slide_images/slide_NNN.png."""

from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF


def pdf_page_count(pdf_path: Path) -> int:
    doc = fitz.open(pdf_path)
    try:
        return doc.page_count
    finally:
        doc.close()


def extract_pdf_text(pdf_path: Path, *, max_chars: int = 100_000) -> str:
    """Plain text from all pages (e.g. background reading for agents, not for on-screen use)."""
    doc = fitz.open(pdf_path)
    try:
        parts: list[str] = []
        for i in range(doc.page_count):
            parts.append(doc.load_page(i).get_text())
        t = "\n\n".join(parts)
        t = t.strip()
        if len(t) > max_chars:
            return t[: max_chars - 20].rstrip() + "\n[…truncated…]"
        return t
    finally:
        doc.close()


def rasterize_pdf(
    pdf_path: Path,
    slide_images_dir: Path,
    zoom: float = 2.0,
    *,
    max_pages: int | None = None,
) -> list[Path]:
    """
    Render every page to PNG. Returns ordered paths slide_001.png, ...
    If max_pages is set, only the first that many pages are rendered.
    """
    slide_images_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(pdf_path)
    try:
        if doc.page_count < 1:
            raise ValueError(f"No pages in PDF: {pdf_path}")
        n = doc.page_count
        if max_pages is not None:
            n = min(n, max_pages)
        matrix = fitz.Matrix(zoom, zoom)
        out_paths: list[Path] = []
        for i in range(n):
            page = doc.load_page(i)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            name = f"slide_{i + 1:03d}.png"
            out = slide_images_dir / name
            pix.save(out.as_posix())
            out_paths.append(out)
        return out_paths
    finally:
        doc.close()
