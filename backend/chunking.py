import re
import hashlib
from typing import List, Dict, Any


def apply_metadata_header(text: str, dept: str, filename: str, page: int) -> str:
    header = f"[Department: {dept} | File: {filename} | Page: {page}]\n"
    return header + text.strip()


def chunk_fixed(text: str, size: int = 500, overlap: int = 50) -> List[str]:
    chunks = []
    start = 0
    while start < len(text):
        end = start + size
        chunks.append(text[start:end])
        start += size - overlap
    return [c for c in chunks if c.strip()]


def chunk_recursive(text: str, max_chars: int = 600, overlap: int = 80) -> List[str]:
    paragraphs = text.split("\n\n")
    chunks = []
    current_chunk = ""

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        if len(current_chunk) + len(para) <= max_chars:
            current_chunk = f"{current_chunk}\n\n{para}".strip()
        else:
            if current_chunk:
                chunks.append(current_chunk)
            if len(para) > max_chars:
                sentences = re.split(r'(?<=[.!?])\s+', para)
                sub_chunk = ""
                for sent in sentences:
                    if len(sub_chunk) + len(sent) <= max_chars:
                        sub_chunk = f"{sub_chunk} {sent}".strip()
                    else:
                        if sub_chunk:
                            chunks.append(sub_chunk)
                        sub_chunk = sent
                if sub_chunk:
                    current_chunk = sub_chunk
            else:
                current_chunk = para
    if current_chunk:
        chunks.append(current_chunk)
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
