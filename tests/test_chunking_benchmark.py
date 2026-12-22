"""Deterministic comparison of the existing chunking strategies on sample PDFs.

This is a structural benchmark, not a retrieval-quality benchmark: it records
chunk counts and size distributions without declaring one strategy superior.
"""
import json
from pathlib import Path

from backend.chunking import process_document_chunks
from backend.ingestion.providers.native import NativeDocumentParser


ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = Path(__file__).with_name("golden_dataset.json")
STRATEGIES = ("fixed", "recursive", "heading")


def _benchmark_document(filename: str) -> dict:
    path = ROOT / "sample_docs" / filename
    extracted = NativeDocumentParser().parse(path.read_bytes(), filename)
    pages = [
        {"page_number": page.page_number, "text": page.text}
        for page in extracted.pages
    ]

    results = {}
    for strategy in STRATEGIES:
        chunks = process_document_chunks(
            pages, dept="benchmark", filename=filename, strategy=strategy
        )
        lengths = [len(item["content"]) for item in chunks]
        assert chunks, f"{strategy} produced no chunks for {filename}"
        assert all(item["chunk_strategy"] == strategy for item in chunks)
        assert all(item["source_file"] == filename for item in chunks)
        results[strategy] = {
            "chunk_count": len(chunks),
            "average_chunk_chars": round(sum(lengths) / len(lengths), 2),
            "max_chunk_chars": max(lengths),
        }
    return results


def test_sample_documents_have_structural_chunking_benchmark():
    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    benchmark = dataset["chunking_benchmark"]
    filenames = benchmark["sample_documents"]

    assert len(filenames) >= 3
    for filename in filenames:
        metrics = _benchmark_document(filename)
        assert set(metrics) == set(STRATEGIES)
        for values in metrics.values():
            assert values["chunk_count"] > 0
            assert values["average_chunk_chars"] > 0
            assert values["max_chunk_chars"] > 0
