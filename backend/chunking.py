import re
import hashlib
from typing import List, Dict, Any


def apply_metadata_header(text: str, dept: str, filename: str, page: int) -> str:
    header = f"[Department: {dept} | File: {filename} | Page: {page}]\n"
    return header + text.strip()


def chunk_fixed(text: str, size: int = 500, overlap: int = 50) -> List[str]:
    if size <= 0 or overlap < 0 or overlap >= size:
        raise ValueError("size must be positive and overlap must be between 0 and size - 1.")
    chunks = []
    start = 0
    while start < len(text):
        end = start + size
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = end - overlap
    return [c for c in chunks if c.strip()]


def chunk_recursive(text: str, max_chars: int = 600, overlap: int = 80) -> List[str]:
    """Split near natural boundaries, enforce a maximum size, and retain overlap.

    Paragraph and sentence boundaries are preferred. A hard character boundary
    handles long unbroken text so that no content is silently dropped.
    """
    if max_chars <= 0:
        raise ValueError("max_chars must be greater than zero.")
    if overlap < 0 or overlap >= max_chars:
        raise ValueError("overlap must be between zero and max_chars - 1.")
    if not text or not text.strip():
        return []

    chunks = []
    start = 0
    text_length = len(text)
    while start < text_length:
        hard_end = min(start + max_chars, text_length)
        end = hard_end
        if hard_end < text_length:
            minimum_end = start + max(1, int(max_chars * 0.6))
            candidates = [
                text.rfind(separator, minimum_end, hard_end)
                for separator in ("\n\n", "\n", ". ", "! ", "? ", " ")
            ]
            boundary = max(candidates)
            if boundary >= minimum_end:
                separator = text[boundary:boundary + 2]
                end = boundary + (2 if separator in (". ", "! ", "? ", "\n\n") else 1)

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= text_length:
            break

        next_start = max(start + 1, end - overlap)
        if next_start < end:
            # Keep token boundaries intact when the overlap target lands inside a word.
            previous_whitespace = max(
                text.rfind(" ", start + 1, next_start + 1),
                text.rfind("\\n", start + 1, next_start + 1),
                text.rfind("\\t", start + 1, next_start + 1),
            )
            if previous_whitespace > start:
                next_start = previous_whitespace + 1
            else:
                while next_start < end and text[next_start].isspace():
                    next_start += 1
        start = next_start

    return chunks


def chunk_heading(text: str) -> List[str]:
    pattern = r'(?=(?:^[A-Z0-9\.\s]{3,50}$|^#{1,4}\s+.*))'
    sections = re.split(pattern, text, flags=re.MULTILINE)
    chunks = []
    current_heading = "General"

    for section in sections:
        section = section.strip()
        if not section:
            continue
        lines = section.split("\n", 1)
        if len(lines[0]) < 60 and not lines[0].endswith("."):
            current_heading = lines[0].replace("#", "").strip()
            content = lines[1] if len(lines) > 1 else ""
        else:
            content = section

        sub_splits = chunk_recursive(content, max_chars=500, overlap=50)
        for sub in sub_splits:
            chunks.append(f"## {current_heading}\n{sub}")
    return chunks


def process_document_chunks(
    pages: List[Dict[str, Any]],
    dept: str,
    filename: str,
    strategy: str,
    content_hash: str = "",
) -> List[Dict[str, Any]]:
    processed_records = []
    document_key = hashlib.sha256(
        f"{dept.casefold()}::{filename.casefold()}".encode("utf-8")
    ).hexdigest()[:16]
    version_key = (content_hash or "legacy")[:16]

    for page in pages:
        p_num = page["page_number"]
        raw = page["text"]

        if strategy == "fixed":
            raw_chunks = chunk_fixed(raw)
        elif strategy == "heading":
            raw_chunks = chunk_heading(raw)
        else:
            raw_chunks = chunk_recursive(raw)

        for idx, chunk_text in enumerate(raw_chunks):
            anchored_text = apply_metadata_header(chunk_text, dept, filename, p_num)
            processed_records.append({
                "id": f"{document_key}-{version_key}-p{p_num}-c{idx}",
                "content": anchored_text,
                "department": dept,
                "source_file": filename,
                "page_number": p_num,
                "chunk_strategy": strategy,
                "content_hash": content_hash,
                "document_version": version_key,
                "is_active": False,
            })
    return processed_records
