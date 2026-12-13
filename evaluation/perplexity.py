"""Assistant-token perplexity; compare identical data/template/tokenization. GPU path unverified."""
import argparse
import json
import math

from training.prepare_data import load_records
from training.train_lora import encode_example


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", required=True)
    p.add_argument("--data", required=True)
    args = p.parse_args()
    import torch
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
    processor = AutoProcessor.from_pretrained(args.model)
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(args.model, torch_dtype="auto", device_map="auto")
    model.eval()
    nll, count = 0.0, 0
    with torch.inference_mode():
        for row in load_records(args.data):
            encoded = encode_example(processor.tokenizer, row, 2048)
            batch = {key: torch.tensor([value], device=model.device) for key, value in encoded.items()}
            tokens = (batch["labels"][:, 1:] != -100).sum().item()
            nll += model(**batch).loss.item() * tokens
            count += tokens
    if not count:
        raise ValueError("No assistant tokens")
    print(json.dumps({"assistant_tokens": count, "mean_nll": nll/count, "perplexity": math.exp(nll/count),
                      "historical_result": False}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
