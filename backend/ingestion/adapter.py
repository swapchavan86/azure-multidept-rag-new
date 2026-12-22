from backend.ingestion.schemas import ExtractedDocument

def to_legacy_pages(document: ExtractedDocument) -> list[dict]:
    """Preserve the page_number/text contract expected by backend.chunking."""
    pages = []
    for page in document.pages:
        text = page.text.strip()
        for table in page.tables:
            lines = []
            if table.headers:
                lines.append(" | ".join(table.headers))
            lines.extend(" | ".join(row) for row in table.rows)
            if lines:
                text = (text + "\n\n[TABLE]\n" + "\n".join(lines)).strip()
        if text:
            pages.append({"page_number": page.page_number, "text": text})
    return pages
