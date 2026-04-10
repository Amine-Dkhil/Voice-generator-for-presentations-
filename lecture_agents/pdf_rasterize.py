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


def rasterize_pdf(pdf_path: Path, slide_images_dir: Path, zoom: float = 2.0) -> list[Path]:
    """
    Render every page to PNG. Returns ordered paths slide_001.png, ...
    """
    slide_images_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(pdf_path)
    try:
        if doc.page_count < 1:
            raise ValueError(f"No pages in PDF: {pdf_path}")
        matrix = fitz.Matrix(zoom, zoom)
        out_paths: list[Path] = []
        for i in range(doc.page_count):
            page = doc.load_page(i)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            name = f"slide_{i + 1:03d}.png"
            out = slide_images_dir / name
            pix.save(out.as_posix())
            out_paths.append(out)
        return out_paths
    finally:
        doc.close()
