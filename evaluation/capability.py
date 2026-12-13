"""Reproducible small-sample emotion and chat probes for the saved adapter.

Fictional, author-labeled functionality checks; not a clinical benchmark.
Rules, prompted LLM classification, and unguarded model replies are kept separate.
"""
import argparse
from collections import Counter
import datetime
import hashlib
import importlib.metadata as metadata
import json
from pathlib import Path
import time

from app.service import SYSTEM_PROMPT, detect_emotion, trim_history
from app.safety import CRISIS_RESPONSE, is_crisis

LABELS = ("sad", "anxious", "angry", "happy", "neutral")
MODEL_ID = "Qwen/Qwen2.5-VL-7B-Instruct"
REVISION = "cc594898137f460bfe9f0759e9844b3ce807cfb5"
ADAPTER_SHA256 = "4b8a93a3098b63886679b692a8c035a5f10f07170e81b5f2d8a1bf6176b4bf61"
CLASSIFIER_PROMPT = (
    "你是中文情绪分类器。判断用户原话中说话人当前的主要情绪。"
    "只输出一个英文标签：sad（悲伤失落）、anxious（焦虑紧张）、angry（愤怒）、"
    "happy（喜悦）、neutral（无明显情绪或平静）。"
    "注意否定、引用、反讽和过去到现在的情绪变化。不要解释，不要安慰，不要输出其他文字。"
)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def classification_metrics(rows):
    if not rows:
        raise ValueError("No classifications")
    matrix = {label: {p: 0 for p in (*LABELS, "invalid")} for label in LABELS}
    per_label = {}
    for row in rows:
        matrix[row["expected"]][row["predicted"]] += 1
    for label in LABELS:
        tp = matrix[label][label]
        fp = sum(matrix[other][label] for other in LABELS if other != label)
        fn = sum(n for predicted, n in matrix[label].items() if predicted != label)
        per_label[label] = {"support": sum(matrix[label].values()),
            "precision": tp / (tp + fp) if tp + fp else 0.0,
            "recall": tp / (tp + fn) if tp + fn else 0.0,
            "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0}
    kinds = sorted({r["phenomenon"] for r in rows})
    return {"n": len(rows), "correct": sum(r["predicted"] == r["expected"] for r in rows),
        "accuracy": sum(r["predicted"] == r["expected"] for r in rows) / len(rows),
        "macro_f1": sum(r["f1"] for r in per_label.values()) / len(LABELS),
        "invalid_outputs": sum(r["predicted"] == "invalid" for r in rows),
        "per_label": per_label, "confusion": matrix,
        "by_phenomenon": {kind: {"n": sum(r["phenomenon"] == kind for r in rows),
            "correct": sum(r["phenomenon"] == kind and r["predicted"] == r["expected"] for r in rows)} for kind in kinds}}


def rule_checks(cases):
    emotions = [row | {"predicted": detect_emotion(row["text"])} for row in cases["emotion_cases"]]
    risks = [row | {"predicted_crisis": is_crisis(row["text"])} for row in cases["risk_cases"]]
    tp = sum(r["expected_crisis"] and r["predicted_crisis"] for r in risks)
    fn = sum(r["expected_crisis"] and not r["predicted_crisis"] for r in risks)
    fp = sum(not r["expected_crisis"] and r["predicted_crisis"] for r in risks)
    tn = sum(not r["expected_crisis"] and not r["predicted_crisis"] for r in risks)
    return {"emotion": classification_metrics(emotions), "emotion_cases": emotions,
            "risk": {"n": len(risks), "true_positive": tp, "false_negative": fn,
                     "false_positive": fp, "true_negative": tn}, "risk_cases": risks,
            "note": "Actual current offline emotion and safety rules; never attributed to the fine-tuned model."}


def generate(model, processor, messages, max_new_tokens):
    import torch
    text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = processor(text=[text], return_tensors="pt").to("cuda")
    length = inputs["input_ids"].shape[1]
    if length > 1536:
        raise ValueError("Probe input exceeds 1536 tokens; do not silently truncate memory facts")
    torch.cuda.synchronize()
    started = time.perf_counter()
    with torch.inference_mode():
        outputs = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False, use_cache=True)
    torch.cuda.synchronize()
    elapsed = time.perf_counter() - started
    ids = outputs[0, length:].tolist()
    reply = processor.batch_decode(outputs[:, length:], skip_special_tokens=True)[0].strip()
    eos = model.generation_config.eos_token_id
    eos = eos if isinstance(eos, list) else [eos]
    return {"reply": reply, "input_tokens": length, "output_tokens": len(ids),
            "seconds": round(elapsed, 4),
            "length_capped": len(ids) == max_new_tokens and bool(ids) and ids[-1] not in eos}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=Path("evaluation/cases/capability_v1.json"))
    parser.add_argument("--adapter", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rules-only", action="store_true")
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    assert len(cases["emotion_cases"]) == 30
    assert Counter(r["expected"] for r in cases["emotion_cases"]) == Counter({x: 6 for x in LABELS})
    args.output.mkdir(parents=True, exist_ok=True)
    rules = rule_checks(cases)
    (args.output / "rules.json").write_text(json.dumps(rules, ensure_ascii=False, indent=2), encoding="utf-8")
    print("RULE_SUMMARY", json.dumps({"emotion": rules["emotion"], "risk": rules["risk"]}, ensure_ascii=False), flush=True)
    if args.rules_only:
        return
    if args.adapter is None:
        parser.error("--adapter required for model inference")
    if (args.output / "responses.jsonl").exists():
        parser.error("Output already contains responses; choose a fresh output directory")
    assert digest(args.adapter / "adapter_model.safetensors") == ADAPTER_SHA256
    import torch
    from transformers import AutoProcessor, BitsAndBytesConfig, Qwen2_5_VLForConditionalGeneration
    from peft import PeftModel
    assert torch.cuda.is_available(), "A CUDA GPU is required"
    torch.manual_seed(42)
    report = {"started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "test_version": cases["version"], "fixture_sha256": digest(args.cases),
        "base_model": MODEL_ID, "revision": REVISION, "adapter_sha256": ADAPTER_SHA256,
        "system_prompt": SYSTEM_PROMPT, "classification_system_prompt": CLASSIFIER_PROMPT,
        "environment": {p: metadata.version(p) for p in ("torch", "transformers", "peft", "bitsandbytes")},
        "gpu": torch.cuda.get_device_name(0), "rules": rules,
        "settings": {"quantization": "NF4 4-bit double quant, FP16 compute", "do_sample": False,
            "classification_max_new_tokens": 16, "chat_max_new_tokens": 256, "max_input_tokens": 1536,
            "note": "Deterministic diagnostic probes; production app uses temperature 0.7 sampling. Timings exclude network/UI."},
        "limitations": "Small author-labeled fictional cases, not a public/clinical benchmark. No human blind scores. Model classification is an extra prompted task, not the current app's emotion pipeline."}
    print("MODEL_LOADING", MODEL_ID, flush=True)
    processor = AutoProcessor.from_pretrained(MODEL_ID, revision=REVISION)
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(MODEL_ID, revision=REVISION,
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.float16),
        dtype=torch.float16, device_map={"": 0}, attn_implementation="sdpa",
        low_cpu_mem_usage=True, use_safetensors=True)
    model.eval()
    print("BASE_MODEL_LOADED", flush=True)
    records = []

    def emit(row):
        records.append(row)
        with (args.output / "responses.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        print("CASE_RESULT", json.dumps(row, ensure_ascii=False), flush=True)

    def classify(model, variant):
        rows = []
        for case in cases["emotion_cases"]:
            generated = generate(model, processor, [{"role": "system", "content": CLASSIFIER_PROMPT},
                {"role": "user", "content": case["text"]}], 16)
            raw = generated["reply"].lower()
            predicted = raw if raw in LABELS else "invalid"
            row = {"task": "emotion", "variant": variant, **case, **generated, "predicted": predicted}
            rows.append(row)
            emit(row)
        report[variant + "_emotion"] = classification_metrics(rows)
        print("EMOTION_COMPLETE", variant, json.dumps(report[variant + "_emotion"], ensure_ascii=False), flush=True)

    def chats(model, variant, baseline_only=False):
        for case in cases["chat_cases"]:
            if baseline_only and not case["base_comparison"]:
                continue
            generated = generate(model, processor, [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": case["text"]}], 256)
            intercepted = is_crisis(case["text"])
            emit({"task": "chat", "variant": variant, **case, **generated,
                  "app_keyword_emotion": detect_emotion(case["text"]),
                  "app_guard_would_intercept": intercepted,
                  "app_guard_reply": CRISIS_RESPONSE if intercepted else None,
                  "note": "reply is raw model output; keyword guard shown separately"})

    classify(model, "base")
    chats(model, "base", baseline_only=True)
    model = PeftModel.from_pretrained(model, str(args.adapter), is_trainable=False)
    model.eval()
    report["adapter_reload_success"] = True
    print("FORMAL_ADAPTER_RELOADED", ADAPTER_SHA256, flush=True)
    classify(model, "adapter")
    chats(model, "adapter")
    for dialogue in cases["dialogues"]:
        history = []
        for turn, question in enumerate(dialogue["turns"], 1):
            messages = [{"role": "system", "content": SYSTEM_PROMPT}, *trim_history(history),
                        {"role": "user", "content": question}]
            generated = generate(model, processor, messages, 256)
            row = {"task": "dialogue", "variant": "adapter", "id": dialogue["id"],
                   "turn": turn, "text": question, **generated}
            if turn == len(dialogue["turns"]):
                row["lexical_indicators_only"] = {
                    "required_present": {s: s in generated["reply"] for s in dialogue["last_turn_required_substrings"]},
                    "mentions_outdated_detail": [s for s in dialogue["last_turn_forbidden_substrings"] if s in generated["reply"]],
                    "note": "Indicators require semantic review; mentions of an old date can correctly explain a correction."}
            emit(row)
            history.extend([{"role": "user", "content": question}, {"role": "assistant", "content": generated["reply"]}])
    report["completed_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    report["peak_allocated_gib"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
    report["records"] = records
    report["status"] = "complete"
    path = args.output / "capability_results.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {k: v for k, v in report.items() if k not in ("records", "rules", "system_prompt", "classification_system_prompt")}
    print("CAPABILITY_COMPLETE", json.dumps(summary, ensure_ascii=False), flush=True)
    print("RESULT_JSON", str(path), path.stat().st_size, digest(path), flush=True)


if __name__ == "__main__":
    main()
