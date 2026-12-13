"""Compare frozen v1 keyword matching with v2 offline rules on regression cases.

These fictional cases were used during debugging, not a held-out benchmark.
No model inference or clinical inference is performed by this command.
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path

from app.emotions import detect_emotion
from evaluation.capability import classification_metrics

# Frozen implementation of the original app, retained only for an honest comparison.
_LEGACY = {
    "sad": ("难过", "伤心", "失落", "哭", "孤独", "低落"),
    "anxious": ("焦虑", "紧张", "害怕", "担心", "压力", "失眠"),
    "angry": ("生气", "愤怒", "烦", "讨厌", "委屈"),
    "happy": ("开心", "高兴", "快乐"),
}


def legacy_emotion(text):
    scores = {name: sum(word in text for word in words) for name, words in _LEGACY.items()}
    label = max(scores, key=scores.get)
    return label if scores[label] else "neutral"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {"recorded_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "scope": "offline rules only; cases used during development, not an independent accuracy estimate",
              "implementation_sha256": hashlib.sha256(Path("app/emotions.py").read_bytes()).hexdigest(),
              "suites": []}
    for filename, key in [("evaluation/cases/capability_v1.json", "emotion_cases"),
                          ("evaluation/cases/emotion_regression_v2.json", "cases")]:
        path = Path(filename)
        rows = json.loads(path.read_text(encoding="utf-8"))[key]
        results = {variant: [r | {"predicted": fn(r["text"])} for r in rows]
                   for variant, fn in (("legacy", legacy_emotion), ("rules_v2", detect_emotion))}
        suite = {"fixture": filename, "fixture_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                 "metrics": {name: classification_metrics(data) for name, data in results.items()},
                 "cases": [r | {"legacy": legacy_emotion(r["text"]), "rules_v2": detect_emotion(r["text"])} for r in rows]}
        report["suites"].append(suite)
        print(filename, {k: (v["correct"], v["n"]) for k, v in suite["metrics"].items()})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
