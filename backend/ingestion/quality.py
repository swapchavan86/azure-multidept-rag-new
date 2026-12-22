from __future__ import annotations

from backend.ingestion.schemas import ExtractedPage, ExtractedTable


def score_extraction(text: str, tables: list[ExtractedTable] | None = None) -> float:
    """Return a deterministic completeness/structure heuristic, not a probability."""
    clean_text = (text or "").strip()
    tables = tables or []
    if not clean_text and not tables:
        return 0.0

    score = 0.55
    if clean_text:
        printable = sum(1 for char in clean_text if char.isprintable() or char.isspace())
        printable_ratio = printable / max(len(clean_text), 1)
        score += min(len(clean_text) / 400.0, 1.0) * 0.20
        score += printable_ratio * 0.10
        if any(mark in clean_text for mark in (".", ":", ";", "\n")):
            score += 0.05
        if "\ufffd" in clean_text:
            score -= min(clean_text.count("\ufffd") * 0.03, 0.15)

    if tables:
        structurally_valid = 0
        for table in tables:
            width = len(table.headers)
            if width and all(len(row) == width for row in table.rows):
                structurally_valid += 1
        score += 0.15 * (structurally_valid / len(tables))

    return round(max(0.0, min(score, 0.98)), 3)


def refresh_page_confidence(page: ExtractedPage) -> ExtractedPage:
    page.confidence = score_extraction(page.text, page.tables)
    return page


def document_confidence(pages: list[ExtractedPage]) -> float:
    if not pages:
        return 0.0
    return round(sum(page.confidence for page in pages) / len(pages), 3)
