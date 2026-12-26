"""Deterministic offline retrieval metrics for RAG evaluation."""

import argparse
from collections.abc import Iterable, Sequence
import json
import math
from pathlib import Path


def _relevant_set(relevant_ids: Iterable[str]) -> set[str]:
    relevant = set(relevant_ids)
    if not relevant:
        raise ValueError("relevant_ids must contain at least one document ID.")
    return relevant


def recall_at_k(retrieved_ids: Sequence[str], relevant_ids: Iterable[str], k: int = 5) -> float:
    """Fraction of known relevant documents present in the first k results."""
    _validate_k(k)
    relevant = _relevant_set(relevant_ids)
    return len(set(retrieved_ids[:k]) & relevant) / len(relevant)


def precision_at_k(retrieved_ids: Sequence[str], relevant_ids: Iterable[str], k: int = 5) -> float:
    """Fraction of the first k result slots that are relevant."""
    _validate_k(k)
    relevant = _relevant_set(relevant_ids)
    return sum(item in relevant for item in retrieved_ids[:k]) / k


def mean_reciprocal_rank(retrieved_ids: Sequence[str], relevant_ids: Iterable[str], k: int = 5) -> float:
    """Reciprocal rank of the first relevant result, or zero when absent."""
    _validate_k(k)
    relevant = _relevant_set(relevant_ids)
    for rank, item in enumerate(retrieved_ids[:k], start=1):
        if item in relevant:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved_ids: Sequence[str], relevant_ids: Iterable[str], k: int = 5) -> float:
    """Binary-relevance normalized discounted cumulative gain."""
    _validate_k(k)
    relevant = _relevant_set(relevant_ids)
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, item in enumerate(retrieved_ids[:k], start=1)
        if item in relevant
    )
    ideal_hits = min(len(relevant), k)
    ideal_dcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return dcg / ideal_dcg if ideal_dcg else 0.0


def evaluate_retrieval(cases: Sequence[dict], k: int = 5) -> dict:
    """Aggregate retrieval metrics over cases with retrieved_ids and relevant_ids."""
    _validate_k(k)
    if not cases:
        raise ValueError("At least one evaluation case is required.")
    metrics = {
        "recall_at_k": [],
        "precision_at_k": [],
        "mrr": [],
        "ndcg_at_k": [],
    }
    for case in cases:
        retrieved = case["retrieved_ids"]
        relevant = case["relevant_ids"]
        metrics["recall_at_k"].append(recall_at_k(retrieved, relevant, k))
        metrics["precision_at_k"].append(precision_at_k(retrieved, relevant, k))
        metrics["mrr"].append(mean_reciprocal_rank(retrieved, relevant, k))
        metrics["ndcg_at_k"].append(ndcg_at_k(retrieved, relevant, k))
    return {
        "k": k,
        "case_count": len(cases),
        **{name: sum(values) / len(values) for name, values in metrics.items()},
    }


def _validate_k(k: int) -> None:
    if not isinstance(k, int) or isinstance(k, bool) or k < 1:
        raise ValueError("k must be a positive integer.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate labeled RAG retrieval rankings.")
    parser.add_argument("dataset", type=Path, help="JSON file containing retrieval cases.")
    parser.add_argument("--k", type=int, default=None, help="Override dataset k value.")
    args = parser.parse_args()
    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    result = evaluate_retrieval(dataset["cases"], k=args.k or dataset.get("k", 5))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
