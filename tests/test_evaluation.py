import pytest

from backend.evaluation import (
    evaluate_retrieval,
    mean_reciprocal_rank,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)


def test_retrieval_metrics_for_known_ranking():
    retrieved = ["a", "x", "b", "y"]
    relevant = {"a", "b"}

    assert recall_at_k(retrieved, relevant, 3) == 1.0
    assert precision_at_k(retrieved, relevant, 3) == pytest.approx(2 / 3)
    assert mean_reciprocal_rank(retrieved, relevant, 3) == 1.0
    assert ndcg_at_k(retrieved, relevant, 3) == pytest.approx(
        (1 + 1 / 2) / (1 + 1 / 1.584962500721156)
    )


def test_retrieval_metrics_return_zero_when_no_relevant_result_is_found():
    assert recall_at_k(["x"], {"a"}, 3) == 0
    assert mean_reciprocal_rank(["x"], {"a"}, 3) == 0
    assert ndcg_at_k(["x"], {"a"}, 3) == 0


def test_evaluate_retrieval_aggregates_cases():
    result = evaluate_retrieval([
        {"retrieved_ids": ["a", "x"], "relevant_ids": ["a"]},
        {"retrieved_ids": ["x", "b"], "relevant_ids": ["b"]},
    ], k=2)

    assert result["case_count"] == 2
    assert result["recall_at_k"] == 1
    assert result["precision_at_k"] == 0.5
    assert result["mrr"] == 0.75
    assert result["ndcg_at_k"] > 0.8


@pytest.mark.parametrize("k", [0, -1, True, 1.5])
def test_metrics_reject_invalid_k(k):
    with pytest.raises(ValueError):
        recall_at_k(["a"], ["a"], k)


def test_metrics_require_relevant_ids_and_non_empty_cases():
    with pytest.raises(ValueError):
        recall_at_k(["a"], [], 5)
    with pytest.raises(ValueError):
        evaluate_retrieval([], 5)

def test_retrieval_golden_dataset_produces_aggregate_metrics():
    import json
    from pathlib import Path

    dataset_path = Path(__file__).with_name("rag_retrieval_dataset.json")
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    result = evaluate_retrieval(dataset["cases"], k=dataset["k"])

    assert result["case_count"] == len(dataset["cases"])
    assert 0 <= result["recall_at_k"] <= 1
    assert 0 <= result["precision_at_k"] <= 1
    assert 0 <= result["mrr"] <= 1
    assert 0 <= result["ndcg_at_k"] <= 1
