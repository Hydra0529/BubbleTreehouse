"""Reconstructed text-only SFT; the 550-row QLoRA run completed on Colab T4, 2026-12-12."""
import argparse
import datetime
import hashlib
import importlib.metadata as package_metadata
import json
import math
import random
from pathlib import Path

from app.service import SYSTEM_PROMPT
from training.prepare_data import load_records


def split_records(records, seed=42):
    shuffled = list(records)
    random.Random(seed).shuffle(shuffled)
    count = max(1, round(len(shuffled) * 0.2))
    return shuffled[count:], shuffled[:count]


def encode_example(tokenizer, row, max_length=1024):
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *row.get("history", []),
        {"role": "user", "content": row["instruction"]},
    ]
    prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    complete = tokenizer.apply_chat_template(
        [*messages, {"role": "assistant", "content": row["response"]}], tokenize=False, add_generation_prompt=False)
    if not complete.startswith(prompt):
        raise ValueError("Chat template prefix mismatch; verify the checkpoint template")
    prefix = tokenizer.encode(prompt, add_special_tokens=False)
    response = tokenizer.encode(complete[len(prompt):], add_special_tokens=False)
    if not response or len(prefix) + len(response) > max_length:
        raise ValueError("Example has empty answer or exceeds max_length; shorten explicitly")
    ids = prefix + response
    return {"input_ids": ids, "attention_mask": [1] * len(ids), "labels": [-100] * len(prefix) + response}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--validation-data", help="Explicit held-out validation JSONL; never pass the test set")
    p.add_argument("--revision", help="Pin the base checkpoint revision")
    p.add_argument("--load-in-4bit", action="store_true", help="New QLoRA variant for a smaller GPU")
    p.add_argument("--disable-tqdm", action="store_true")
    p.add_argument("--resume-from-checkpoint", help="Resume a complete Trainer checkpoint, including optimizer state")
    p.add_argument("--output", default="checkpoints/lora")
    p.add_argument("--rank", type=int, choices=(8, 16), default=8)
    p.add_argument("--learning-rate", type=float, default=1e-4)
    p.add_argument("--epochs", type=int, default=8)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--max-length", type=int, default=1024)
    args = p.parse_args()
    records = load_records(args.data)
    if len(records) < 10:
        p.error("At least 10 unique, licensed examples required; two demo rows are not training data")
    import torch
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration, Trainer, TrainerCallback, TrainingArguments, set_seed
    if args.disable_tqdm:
        from transformers.utils.logging import disable_progress_bar
        disable_progress_bar()
    if not torch.cuda.is_available():
        p.error("This recipe expects a CUDA GPU. First-version demo does not need GPU training.")
    set_seed(args.seed)
    processor = AutoProcessor.from_pretrained(args.model, revision=args.revision)
    tokenizer = processor.tokenizer
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    if args.validation_data:
        train, valid = records, load_records(args.validation_data)
        train_keys = {"".join(row["instruction"].split()) for row in train}
        if any("".join(row["instruction"].split()) in train_keys for row in valid):
            p.error("Training and validation instructions overlap")
    else:
        train, valid = split_records(records, args.seed)
    train = [encode_example(tokenizer, row, args.max_length) for row in train]
    valid = [encode_example(tokenizer, row, args.max_length) for row in valid]

    def collate(rows):
        length = max(len(r["input_ids"]) for r in rows)
        return {
            key: torch.tensor([row[key] + [padding] * (length - len(row[key])) for row in rows])
            for key, padding in (("input_ids", tokenizer.pad_token_id), ("attention_mask", 0), ("labels", -100))
        }

    model_options = {"revision": args.revision, "torch_dtype": torch.float16,
                     "attn_implementation": "sdpa", "use_safetensors": True}
    if args.load_in_4bit:
        from transformers import BitsAndBytesConfig
        from peft import prepare_model_for_kbit_training
        model_options.update(quantization_config=BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.float16), device_map={"": 0})
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(args.model, **model_options)
    model.config.use_cache = False
    if args.load_in_4bit:
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True,
            gradient_checkpointing_kwargs={"use_reentrant": False})
    # These targets are a reconstruction choice; historical target modules were lost.
    model = get_peft_model(model, LoraConfig(
        task_type=TaskType.CAUSAL_LM, r=args.rank, lora_alpha=args.rank, lora_dropout=0.05,
        target_modules=["q_proj", "v_proj"]))
    model.print_trainable_parameters()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    metadata = vars(args) | {
        "reconstructed": True, "original_results_recovered": False,
        "data_sha256": hashlib.sha256(Path(args.data).read_bytes()).hexdigest(),
        "validation_sha256": hashlib.sha256(Path(args.validation_data).read_bytes()).hexdigest() if args.validation_data else None,
        "train_samples": len(train), "validation_samples": len(valid),
        "environment": {name: package_metadata.version(name) for name in
                        ("torch", "transformers", "peft", "accelerate")},
        "gpu": torch.cuda.get_device_name(0),
        "vram_gib": round(torch.cuda.get_device_properties(0).total_memory / 2**30, 2),
        "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "note": "New reconstruction run. Text-only, assistant-only loss including optional history. Test set not used for fitting.",
    }
    if args.load_in_4bit:
        metadata["environment"]["bitsandbytes"] = package_metadata.version("bitsandbytes")
    (output / "run_config.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

    class RunEvents(TrainerCallback):
        def progress(self, state, status):
            (output / "progress.json").write_text(json.dumps({
                "status": status, "global_step": state.global_step, "max_steps": state.max_steps,
                "epoch": state.epoch,
                "updated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }, ensure_ascii=False, indent=2), encoding="utf-8")

        def on_train_begin(self, args, state, control, **kwargs):
            self.progress(state, "training")

        def on_step_end(self, args, state, control, **kwargs):
            self.progress(state, "training")

        def on_log(self, args, state, control, logs=None, **kwargs):
            row = {"step": state.global_step, "epoch": state.epoch, **(logs or {})}
            for key in ("loss", "eval_loss", "grad_norm"):
                if key in row and not math.isfinite(float(row[key])):
                    self.progress(state, "failed_nonfinite_" + key)
                    raise FloatingPointError(f"Non-finite {key}; stopping instead of concealing it")
            with (output / "events.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")

        def on_save(self, args, state, control, **kwargs):
            self.progress(state, "checkpoint_saved")

    trainer = Trainer(
        model=model,
        args=TrainingArguments(
            output_dir=args.output, learning_rate=args.learning_rate, num_train_epochs=args.epochs,
            per_device_train_batch_size=1, per_device_eval_batch_size=1, gradient_accumulation_steps=8,
            gradient_checkpointing=True, gradient_checkpointing_kwargs={"use_reentrant": False},
            fp16=True, eval_strategy="epoch", save_strategy="epoch",
            optim="adamw_torch", label_names=["labels"], remove_unused_columns=False,
            load_best_model_at_end=True, save_total_limit=2, logging_steps=5,
            logging_nan_inf_filter=False, disable_tqdm=args.disable_tqdm,
            report_to="none", seed=args.seed),
        train_dataset=train, eval_dataset=valid, data_collator=collate,
        callbacks=[RunEvents()])
    baseline = None if args.resume_from_checkpoint else trainer.evaluate(metric_key_prefix="baseline")
    result = trainer.train(resume_from_checkpoint=args.resume_from_checkpoint)
    trainer.save_model(args.output)
    trainer.save_state()
    processor.save_pretrained(args.output)
    validation = trainer.evaluate(metric_key_prefix="validation")
    summary = {
        "status": "complete", "completed_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "global_step": trainer.state.global_step, "epoch": trainer.state.epoch,
        "best_checkpoint": trainer.state.best_model_checkpoint,
        "best_validation_loss": trainer.state.best_metric,
        "baseline_validation": baseline, "training": result.metrics,
        "final_validation_of_best_adapter": validation,
        "peak_allocated_gib": round(torch.cuda.max_memory_allocated() / 2**30, 2),
        "original_results_recovered": False,
        "note": "New reconstruction experiment. No held-out test or clinical evaluation implied.",
    }
    (output / "result_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("FORMAL_TRAINING_COMPLETE", json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
