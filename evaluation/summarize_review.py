"""Aggregate actual completed blind-review sheets. Never supply or infer missing scores."""
import argparse
import csv
import json
from pathlib import Path


def summarize(rows, answer_key):
    dimensions = ("empathy", "relevance", "preachiness")
    scores = {model: {name: [] for name in dimensions} for model in ("baseline", "candidate")}
    preferences = {"baseline": 0, "candidate": 0, "tie": 0}
    count = 0
    seen = set()
    for row in rows:
        if not row.get("preference_A_B_tie", "").strip():
            continue
        sample = row["id"]
        reviewer = row.get("reviewer_id", "reviewer-1").strip() or "reviewer-1"
        if (sample, reviewer) in seen:
            raise ValueError("Duplicate sample/reviewer pair")
        seen.add((sample, reviewer))
        mapping = answer_key[sample]
        for side in ("A", "B"):
            model = mapping[side]
            for dimension in dimensions:
                value = int(row[dimension + "_" + side])
                if value not in range(1, 6):
                    raise ValueError("Ratings must be integers from 1 to 5")
                scores[model][dimension].append(value)
        preference = row["preference_A_B_tie"].strip()
        if preference not in ("A", "B", "tie"):
            raise ValueError("Preference must be A, B or tie")
        preferences["tie" if preference == "tie" else mapping[preference]] += 1
        count += 1
    if not count:
        raise ValueError("No completed reviews; no results can be reported")
    return {
        "completed_reviews": count,
        "mean_scores": {model: {d: sum(v)/len(v) for d, v in fields.items()} for model, fields in scores.items()},
        "preference_counts": preferences,
        "preference_share_including_ties": {k: v/count for k, v in preferences.items()},
        "note": "Higher empathy/relevance is better; lower preachiness is better. Not historical results.",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--key", required=True)
    p.add_argument("reviews", nargs="+")
    args = p.parse_args()
    key = json.loads(Path(args.key).read_text(encoding="utf-8"))
    rows = []
    for path in args.reviews:
        with open(path, encoding="utf-8-sig", newline="") as stream:
            rows.extend(csv.DictReader(stream))
    print(json.dumps(summarize(rows, key), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
