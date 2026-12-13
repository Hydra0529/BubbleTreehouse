"""Dependency-free corpus BLEU-4, ROUGE-1 and ROUGE-L with documented Chinese tokenization."""
import argparse
import json
import math
import re
from collections import Counter


def tokenize(text):
    return re.findall(r"[\u4e00-\u9fff]|[a-z0-9]+", text.lower())


def f1(overlap, reference_length, prediction_length):
    return 2 * overlap / (reference_length + prediction_length) if reference_length + prediction_length else 0.0


def lcs(a, b):
    previous = [0] * (len(b) + 1)
    for left in a:
        current = [0]
        for i, right in enumerate(b):
            current.append(previous[i] + 1 if left == right else max(previous[i + 1], current[-1]))
        previous = current
    return previous[-1]


def metrics(rows):
    if not rows:
        raise ValueError("Evaluation file must not be empty")
    matches, totals, ref_total, pred_total = [0] * 4, [0] * 4, 0, 0
    r1, rl = [], []
    for row in rows:
        reference, prediction = tokenize(row["reference"]), tokenize(row["prediction"])
        if max(len(reference), len(prediction)) > 3000:
            raise ValueError("Evaluation example too long")
        ref_total += len(reference)
        pred_total += len(prediction)
        r1.append(f1(sum((Counter(reference) & Counter(prediction)).values()), len(reference), len(prediction)))
        rl.append(f1(lcs(reference, prediction), len(reference), len(prediction)))
        for n in range(1, 5):
            r = Counter(tuple(reference[i:i+n]) for i in range(max(0, len(reference)-n+1)))
            h = Counter(tuple(prediction[i:i+n]) for i in range(max(0, len(prediction)-n+1)))
            matches[n-1] += sum((r & h).values())
            totals[n-1] += sum(h.values())
    # Standard unsmoothed 4-gram corpus BLEU. Short corpora can score zero.
    bleu = 0.0
    if pred_total and all(matches) and all(totals):
        bp = min(1.0, math.exp(1 - ref_total / pred_total))
        bleu = bp * math.exp(sum(math.log(m/t) for m, t in zip(matches, totals)) / 4)
    return {
        "n": len(rows), "bleu4": bleu, "rouge1_f1": sum(r1)/len(rows), "rougeL_f1": sum(rl)/len(rows),
        "tokenization": "Chinese characters and lowercase alphanumeric words; punctuation removed",
        "provenance": "Metrics for the supplied predictions only, not recovered historical results",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file")
    a = p.parse_args()
    with open(a.file, encoding="utf-8") as source:
        rows = [json.loads(line) for line in source if line.strip()]
    print(json.dumps(metrics(rows), ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
