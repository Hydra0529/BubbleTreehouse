"""Import user-supplied, licensed JSONL. Included examples are newly written format demos."""
import argparse
import json
from pathlib import Path


def normalize(record):
    instruction = record.get("instruction") or record.get("prompt")
    response = record.get("response") or record.get("output")
    if not isinstance(instruction, str) or not isinstance(response, str) or not instruction.strip() or not response.strip():
        raise ValueError("Each row needs non-empty instruction and response strings.")
    result = {"instruction": instruction.strip(), "response": response.strip()}
    history = record.get("history", [])
    if not isinstance(history, list) or len(history) % 2:
        raise ValueError("history must contain complete user/assistant pairs")
    normalized_history = []
    for index, message in enumerate(history):
        role = "user" if index % 2 == 0 else "assistant"
        if not isinstance(message, dict) or message.get("role") != role:
            raise ValueError("history must alternate user and assistant; no system messages")
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("history messages need non-empty text")
        normalized_history.append({"role": role, "content": content.strip()})
    if normalized_history:
        result["history"] = normalized_history
    return result


def load_records(path):
    records, seen = [], set()
    for line_number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = normalize(json.loads(line))
        except (ValueError, AttributeError) as exc:
            raise ValueError(f"Line {line_number}: {exc}") from exc
        # One instruction stays in only one split, even if alternate responses were supplied.
        key = "".join(row["instruction"].split())
        if key not in seen:
            records.append(row)
            seen.add(key)
    if not records:
        raise ValueError("No valid samples")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("Input and output must differ")
    records = load_records(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records), encoding="utf-8")
    print(f"Validated {len(records)} unique samples. Check privacy and source licenses before training.")


if __name__ == "__main__":
    main()
