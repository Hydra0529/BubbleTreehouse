"""Create anonymous paired review packets and keep the answer key separate."""
import argparse
import csv
import json
import random
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("input", help="JSONL: id, prompt, baseline, candidate")
    p.add_argument("--output", default="outputs/blind-review")
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    rng = random.Random(args.seed)
    directory = Path(args.output)
    directory.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(line) for line in Path(args.input).read_text(encoding="utf-8").splitlines() if line.strip()]
    if (directory / "review.csv").exists() or (directory / "answer_key.json").exists():
        p.error("Use a new output directory; existing review files will not be overwritten")
    rng.shuffle(rows)
    fields = ["id", "prompt", "A", "B", "empathy_A", "empathy_B", "relevance_A", "relevance_B",
              "preachiness_A", "preachiness_B", "preference_A_B_tie", "note"]
    key = {}
    with (directory / "review.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for index, row in enumerate(rows, 1):
            order = ["baseline", "candidate"]
            rng.shuffle(order)
            sample_id = f"item-{index:04d}"
            key[sample_id] = {"source_id": row["id"], "A": order[0], "B": order[1]}
            writer.writerow({"id": sample_id, "prompt": row["prompt"], "A": row[order[0]], "B": row[order[1]]})
    (directory / "answer_key.json").write_text(json.dumps(key, indent=2), encoding="utf-8")
    print("Give reviewers review.csv only. Keep answer_key.json private. No scores have been fabricated.")


if __name__ == "__main__":
    main()
