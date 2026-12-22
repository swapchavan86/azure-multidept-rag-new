import json
from pathlib import Path

def test_golden_dataset_has_required_contract_fields():
    path = Path(__file__).with_name("golden_dataset.json")
    dataset = json.loads(path.read_text(encoding="utf-8"))
    assert dataset["version"] == 1
    assert len(dataset["cases"]) >= 2
    for case in dataset["cases"]:
        assert case["id"]
        assert case["filename"]
        assert case["provider"] in {"native", "gemini", "anthropic"}
        assert case["expected_page_count"] >= 1
