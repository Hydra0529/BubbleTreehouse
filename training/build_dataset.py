"""Build a small, provenance-tracked reconstruction dataset from PsyDTCorpus.

Offline processing only. Original source files and generated text stay gitignored.
Requires tokenizers and jinja2; never downloads or executes source repository code.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import re
import unicodedata

from app.service import SYSTEM_PROMPT

MODEL_ID = "Qwen/Qwen2.5-VL-7B-Instruct"
REVISION = "cc594898137f460bfe9f0759e9844b3ce807cfb5"
SOURCE_REVISION = "d1d95292df4f87c254e38da93a329d7c303c49f7"
SOURCE_URL = "https://modelscope.cn/datasets/YIRONGCHEN/PsyDTCorpus"
ALLOWED_TAGS = {"婚恋", "人际", "情绪", "行为", "家庭", "成长", "自我", "职场", "社会"}
PII = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)|(?<!\d)\d{17}[\dXx](?!\d)|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|https?://|微信号|身份证号|电话号码|家庭住址")
HIGH_RISK = re.compile(r"自杀|自残|自伤|轻生|结束生命|不想活|跳楼|割腕|上吊|吞药|性侵|强奸|家暴|虐待|杀人|伤害自己|伤害他人")
UNSUITABLE_ANSWER = re.compile(r"咨询师|心理医生|诊断|确诊|疗效|治愈|服药|停药|剂量|药物|你必须|你应该|你一定要|永远陪|随时都在|一直在这里|非理性|不合理信念|REBT|疗法|认知重构|宜人性|尽责性|神经质|大五人格|外向性|开放性|在你.{0,2}年纪|我是.{0,8}(?:专业|医生)")
EMPATHY = ("听起来", "理解", "感到", "感受", "情绪", "压力", "不容易", "不安", "担心", "困扰", "失落", "辛苦", "焦虑", "难过", "委屈", "苦恼")


def canonical(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).lower()
                   if unicodedata.category(c)[0] in {"L", "N"})


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


class NearDuplicates:
    """Exact and 5-character Jaccard duplicates for last user and target, across splits."""
    def __init__(self):
        self.exact = set()
        self.sets = []
        self.index = defaultdict(set)

    def tokens(self, text):
        text = canonical(text)
        return {text[i:i + 5] for i in range(max(1, len(text) - 4))}

    def duplicate(self, text):
        key = canonical(text)
        if key in self.exact:
            return True
        shingles = self.tokens(text)
        matches = Counter(i for gram in shingles for i in self.index[gram])
        for i, intersection in matches.items():
            union = len(shingles) + len(self.sets[i]) - intersection
            if intersection / union >= 0.8:
                return True
        return False

    def add(self, text):
        self.exact.add(canonical(text))
        shingles = self.tokens(text)
        i = len(self.sets)
        self.sets.append(shingles)
        for gram in shingles:
            self.index[gram].add(i)


class Encoder:
    def __init__(self, directory, max_tokens):
        from tokenizers import Tokenizer
        from jinja2.sandbox import ImmutableSandboxedEnvironment
        directory = Path(directory)
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        raw = json.loads((directory / "chat_template.json").read_text(encoding="utf-8"))["chat_template"]
        self.template = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True).from_string(raw)
        self.max_tokens = max_tokens

    def measure(self, messages):
        full = self.template.render(messages=messages, add_generation_prompt=False)
        prefix = self.template.render(messages=messages[:-1], add_generation_prompt=True)
        ids = self.tokenizer.encode(full, add_special_tokens=False).ids
        before = self.tokenizer.encode(prefix, add_special_tokens=False).ids
        if ids[:len(before)] != before or len(ids) <= len(before):
            raise ValueError("Assistant token prefix mismatch")
        if len(ids) > self.max_tokens:
            raise ValueError("Sequence exceeds token cap")
        return len(ids), len(ids) - len(before)


def source_candidates(rows, encoder, upstream_split, reasons):
    by_group = defaultdict(list)
    for row in rows:
        if row["normalizedTag"] not in ALLOWED_TAGS:
            reasons["excluded_topic"] += 1
            continue
        content = row["messages"]
        if content and content[0]["role"] == "system":
            content = content[1:]
        if any(m.get("role") != ("user" if i % 2 == 0 else "assistant")
               or not isinstance(m.get("content"), str) for i, m in enumerate(content)):
            reasons["malformed_roles"] += 1
            continue
        # First three replies only, so two preceding pairs retain the ENTIRE prefix.
        # Upstream test rows already contain their full prefix: do not cut older turns.
        if upstream_split == "test" and len(content) > 6:
            reasons["context_would_be_lost"] += 1
            continue
        indices = range(1, min(len(content), 6), 2) if upstream_split == "train" else [len(content) - 1]
        for index in indices:
            if index < 1 or content[index]["role"] != "assistant":
                continue
            question = content[index - 1]["content"].strip()
            response = content[index]["content"].strip()
            history = [{"role": m["role"], "content": m["content"].strip()}
                       for m in content[max(0, index - 5):index - 1]]
            combined = "\n".join([*(m["content"] for m in history), question, response])
            if not 12 <= len(question) <= 180 or not 25 <= len(response) <= 220:
                reasons["length_chars"] += 1
                continue
            if PII.search(combined) or HIGH_RISK.search(combined):
                reasons["pii_or_high_risk"] += 1
                continue
            answers = [response] + [m["content"] for m in history if m["role"] == "assistant"]
            if any(UNSUITABLE_ANSWER.search(text) for text in answers):
                reasons["unsupported_answer"] += 1
                continue
            if not any(word in response[:45] for word in EMPATHY):
                reasons["empathy_cue_missing"] += 1
                continue
            messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history,
                        {"role": "user", "content": question}, {"role": "assistant", "content": response}]
            try:
                total, answer_tokens = encoder.measure(messages)
            except ValueError:
                reasons["token_limit_or_mask"] += 1
                continue
            result = {
                "id": f"psydt-{row['id']}-{row.get('sample_id', index)}",
                "instruction": question, "response": response, "history": history,
                "messages": messages, "tokens": total, "answer_tokens": answer_tokens,
                "category": row["normalizedTag"],
                "provenance": {"source": "PsyDTCorpus", "source_url": SOURCE_URL,
                    "source_revision": SOURCE_REVISION, "conversation_id": str(row["id"]),
                    "upstream_split": upstream_split, "turn_index": index,
                    "license_declared_by_source": "Apache-2.0", "synthetic": True,
                    "transformation": "replace source system persona; keep the entire prefix (up to two preceding pairs); do not rewrite replies"},
            }
            by_group[str(row["id"])].append(result)
    return by_group


def select(by_group, count, seed, used_groups, questions, answers):
    rng = random.Random(seed)
    buckets = defaultdict(list)
    for group, candidates in sorted(by_group.items()):
        if group not in used_groups:
            options = list(candidates)
            rng.shuffle(options)
            buckets[options[0]["category"]].append((group, options))
    for items in buckets.values():
        rng.shuffle(items)
    selected = []
    while len(selected) < count and any(buckets.values()):
        for category in sorted(buckets):
            if not buckets[category] or len(selected) >= count:
                continue
            group, options = buckets[category].pop()
            for row in options:
                if questions.duplicate(row["instruction"]) or answers.duplicate(row["response"]):
                    continue
                questions.add(row["instruction"])
                answers.add(row["response"])
                used_groups.add(group)
                selected.append(row)
                break
    if len(selected) != count:
        raise ValueError(f"Only {len(selected)} independent eligible groups for target {count}")
    return selected


def build(source_dir, tokenizer_dir, authored_path, output, max_tokens=512):
    output = Path(output)
    if output.exists():
        raise ValueError("Choose a new output directory to preserve existing dataset versions")
    source_dir = Path(source_dir)
    inputs = {"train": source_dir / "PsyDTCorpus_train_mulit_turn_packing.json",
              "test": source_dir / "PsyDTCorpus_test_single_turn_split.json"}
    expected = {
        "train": "517fabb22502b84de72ff1d62c7efea0bd16f41cf0939d2cd1d52d285c396345",
        "test": "5b4eeb46721acbf5e9807fcf46902487855cbcd1ed45770b92f27ab1be95207d",
    }
    for name, digest in expected.items():
        if sha(inputs[name]) != digest:
            raise ValueError("Source file differs from the recorded upstream LFS object")
    encoder = Encoder(tokenizer_dir, max_tokens)
    reasons = Counter()
    pools = {name: source_candidates(json.loads(path.read_text(encoding="utf-8")), encoder, name, reasons)
             for name, path in inputs.items()}
    questions, answers, used_groups = NearDuplicates(), NearDuplicates(), set()
    splits = {"train": [], "validation": [], "test": []}
    authored = load_jsonl(authored_path)
    for row in authored:
        split = row["split"]
        if split not in splits:
            raise ValueError("Unknown authored split")
        messages = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": row["instruction"]},
                    {"role": "assistant", "content": row["response"]}]
        total, answer_tokens = encoder.measure(messages)
        # Semantic policy coverage can recur; reject exact prompt/answer overlap.
        if canonical(row["instruction"]) in questions.exact or canonical(row["response"]) in answers.exact:
            raise ValueError("Duplicate authored content")
        questions.add(row["instruction"])
        answers.add(row["response"])
        splits[split].append({k: v for k, v in row.items() if k != "split"} | {
            "history": [], "messages": messages, "tokens": total, "answer_tokens": answer_tokens,
            "provenance": {"source": "BubbleTreehouse newly authored", "synthetic": True,
                "conversation_id": row["id"], "license_declared_by_source": "MIT",
                "note": "New reconstruction policy example, not an original recovered record"}})
    # Official test groups are never used for training or model selection.
    for split, upstream, size, seed in [("test", "test", 100, 44), ("validation", "train", 70, 43), ("train", "train", 520, 42)]:
        splits[split].extend(select(pools[upstream], size, seed, used_groups, questions, answers))
        random.Random(seed).shuffle(splits[split])
    output.mkdir(parents=True)
    for split, rows in splits.items():
        (output / f"{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    report = {
        "dataset_version": output.name, "reconstructed": True, "original_data_recovered": False,
        "source_url": SOURCE_URL, "source_revision": SOURCE_REVISION,
        "source_hashes": {path.name: sha(path) for path in inputs.values()},
        "source_readme_sha256": sha(source_dir / "README.md"),
        "source_license_snapshot_sha256": sha(source_dir / "SoulChat2-LICENSE.txt"),
        "authored_sha256": sha(authored_path), "tokenizer_model": MODEL_ID,
        "tokenizer_revision": REVISION, "max_tokens": max_tokens,
        "tokenizer_hashes": {p.name: sha(p) for p in Path(tokenizer_dir).glob("*.json")},
        "system_prompt": SYSTEM_PROMPT, "max_history_pairs": 2,
        "split_method": "One row per conversation; upstream test held out; deterministic category round-robin; exact/5-gram Jaccard>=0.8 dedup for open-source questions and answers",
        "candidate_rejection_counts": dict(reasons),
        "eligible_source_groups": {k: len(v) for k, v in pools.items()},
        "files": {split: {"rows": len(rows), "sha256": sha(output / f"{split}.jsonl"),
            "with_history": sum(bool(r["history"]) for r in rows),
            "max_tokens": max(r["tokens"] for r in rows),
            "categories": dict(Counter(r["category"] for r in rows)),
            "sources": dict(Counter(r["provenance"]["source"] for r in rows))} for split, rows in splits.items()},
        "review_status": "Automated screening complete; not clinically/expert reviewed; keyword/lexical filters do not guarantee privacy, safety or semantic independence.",
        "limitations": ["New selected synthetic corpus, not the lost 550 original records.",
            "Source replies remain unedited and may conflict with the replacement support-only system persona.",
            "Therapy, sexual psychology and psychology-knowledge source topics excluded; not a diagnostic model.",
            "No full training or evaluation run is implied; test set must not be used for fitting."]}
    (output / "manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Local annotation queue is text-bearing and remains excluded from git.
    audit_rows = [r | {"split": split, "review_decision": "pending", "review_notes": ""}
                  for split, rows in splits.items() for r in rows]
    (output / "review_queue.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in audit_rows), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--tokenizer-dir", type=Path, required=True)
    parser.add_argument("--authored", type=Path, default=Path("data/authored/safety_v1.jsonl"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-tokens", type=int, default=512)
    args = parser.parse_args()
    build(args.source_dir, args.tokenizer_dir, args.authored, args.output, args.max_tokens)


if __name__ == "__main__":
    main()
