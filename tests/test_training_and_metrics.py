import json
import pytest

from evaluation.evaluate import metrics
from training.prepare_data import load_records, normalize
from training.train_lora import encode_example, split_records


def test_metrics_identical_and_disjoint():
    exact = metrics([{"reference": "我理解你现在的压力", "prediction": "我理解你现在的压力"}])
    assert exact["bleu4"] == exact["rouge1_f1"] == exact["rougeL_f1"] == 1.0
    different = metrics([{"reference": "生活", "prediction": "开心"}])
    assert different["bleu4"] == different["rougeL_f1"] == 0
    with pytest.raises(ValueError):
        metrics([])


def test_import_deduplicates_prompt_and_rejects_empty(tmp_path):
    source = tmp_path / "data.jsonl"
    source.write_text('\n'.join(json.dumps(row) for row in [
        {"prompt": " 倾诉 ", "output": "回答一"}, {"instruction": "倾诉", "response": "回答二"}]), encoding="utf-8")
    assert len(load_records(source)) == 1
    with pytest.raises(ValueError):
        normalize({"instruction": " ", "response": "回复"})


def test_split_seed_and_assistant_only_labels():
    rows = [{"instruction": str(i), "response": "reply"} for i in range(20)]
    train, valid = split_records(rows)
    assert (train, valid) == split_records(rows)
    assert not {r["instruction"] for r in train} & {r["instruction"] for r in valid}

    class Tokenizer:
        def apply_chat_template(self, messages, tokenize, add_generation_prompt):
            prefix = "system|user|assistant:"
            return prefix if add_generation_prompt else prefix + messages[-1]["content"] + "|end"
        def encode(self, text, add_special_tokens):
            return [ord(c) for c in text]

    encoded = encode_example(Tokenizer(), rows[0])
    prefix_length = len("system|user|assistant:")
    assert encoded["labels"][:prefix_length] == [-100] * prefix_length
    assert encoded["labels"][prefix_length:] == encoded["input_ids"][prefix_length:]
    with pytest.raises(ValueError):
        encode_example(Tokenizer(), rows[0], max_length=3)


def test_blind_review_requires_real_completed_scores():
    from evaluation.summarize_review import summarize
    key = {"item-0001": {"A": "candidate", "B": "baseline"}}
    with pytest.raises(ValueError):
        summarize([], key)
    row = {"id": "item-0001", "reviewer_id": "synthetic-test-only", "preference_A_B_tie": "A"}
    for dimension in ("empathy", "relevance", "preachiness"):
        row[dimension + "_A"] = "4"
        row[dimension + "_B"] = "3"
    result = summarize([row], key)
    assert result["preference_counts"]["candidate"] == 1
    with pytest.raises(ValueError):
        summarize([row, row], key)
