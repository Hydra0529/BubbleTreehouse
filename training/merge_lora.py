"""Merge a reconstructed Qwen2.5-VL adapter. Requires substantial RAM."""
import argparse
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", required=True)
    p.add_argument("--adapter", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    if Path(a.output).resolve() in (Path(a.base).resolve(), Path(a.adapter).resolve()):
        p.error("Output must not overwrite input weights")
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
    from peft import PeftModel
    import torch
    base = Qwen2_5_VLForConditionalGeneration.from_pretrained(a.base, torch_dtype=torch.float16, device_map="cpu")
    merged = PeftModel.from_pretrained(base, a.adapter).merge_and_unload()
    merged.save_pretrained(a.output, safe_serialization=True)
    AutoProcessor.from_pretrained(a.base).save_pretrained(a.output)


if __name__ == "__main__":
    main()
