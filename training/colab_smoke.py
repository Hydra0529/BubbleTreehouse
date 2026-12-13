"""Two NEW synthetic examples, two QLoRA steps; not the lost experiment.

Portable copy of the recipe executed on a free Colab T4 on 2026-12-11.
Run in a GPU Colab runtime after installing bitsandbytes if missing.
No private dataset, HF token, Drive mount or paid service is required.
"""


def main():
    import datetime
    import hashlib
    import importlib.metadata as metadata
    import json
    from pathlib import Path
    import random
    import shutil
    import sys
    import time
    import zipfile

    import torch
    from transformers import AutoProcessor, BitsAndBytesConfig, Qwen2_5_VLForConditionalGeneration
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

    assert torch.cuda.is_available(), "Select a free GPU runtime first"
    model_id = "Qwen/Qwen2.5-VL-7B-Instruct"
    revision = "cc594898137f460bfe9f0759e9844b3ce807cfb5"
    random.seed(42)
    torch.manual_seed(42)
    started = time.time()
    props = torch.cuda.get_device_properties(0)
    environment = {
        "python": sys.version.split()[0], "torch": torch.__version__,
        "cuda_available": True, "gpu": props.name,
        "vram_gib": round(props.total_memory / 2**30, 2),
        "disk_free_gib": round(shutil.disk_usage('/content').free / 2**30, 2),
    }
    for package in ("transformers", "peft", "accelerate", "bitsandbytes", "huggingface_hub", "safetensors"):
        environment[package] = metadata.version(package)
    print(json.dumps(environment, indent=2), flush=True)
    print("Public checkpoint:", model_id, revision, flush=True)
    processor = AutoProcessor.from_pretrained(model_id, revision=revision)
    quant = BitsAndBytesConfig(
        load_in_4bit=True, bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.float16)
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        model_id, revision=revision, quantization_config=quant,
        dtype=torch.float16, device_map={"": 0}, attn_implementation="sdpa",
        low_cpu_mem_usage=True, use_safetensors=True)
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(
        model, use_gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False})
    model = get_peft_model(model, LoraConfig(
        r=8, lora_alpha=8, lora_dropout=0.05,
        target_modules=["q_proj", "v_proj"], task_type="CAUSAL_LM"))
    model.print_trainable_parameters()
    system = "你叫泡泡，提供一般情绪支持。先共情再温和引导，不做诊断或开药，不替代紧急服务。"
    samples = [
        ("最近考试压力很大。", "备考让你感到压力很大，这确实不轻松。愿意说说最担心的是哪一部分吗？"),
        ("朋友没有回复消息，我有些难过。", "等待回复时感到失落是可以理解的。我们可以先看看发生了什么，再区分事实和担心。"),
    ]
    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad], lr=1e-4)
    losses = []
    model.train()
    for step, (question, answer) in enumerate(samples, 1):
        messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
        prefix = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        complete = processor.apply_chat_template(
            messages + [{"role": "assistant", "content": answer}],
            tokenize=False, add_generation_prompt=False)
        batch = processor(text=[complete], return_tensors="pt").to("cuda")
        prefix_count = processor(text=[prefix], return_tensors="pt")["input_ids"].shape[1]
        assert batch["input_ids"].shape[1] <= 256, "Smoke-test sequence too long"
        labels = batch["input_ids"].clone()
        labels[:, :prefix_count] = -100
        assert (labels != -100).any(), "No assistant labels"
        optimizer.zero_grad(set_to_none=True)
        loss = model(**batch, labels=labels).loss
        assert torch.isfinite(loss), "Non-finite training loss"
        loss.backward()
        grad_norm = torch.nn.utils.clip_grad_norm_(
            [p for p in model.parameters() if p.requires_grad], 1.0)
        assert torch.isfinite(grad_norm), "Non-finite gradients"
        optimizer.step()
        losses.append(float(loss.detach().cpu()))
        print("Synthetic smoke step", step, "loss", losses[-1], flush=True)
        del batch, labels, loss
    model.eval()
    messages = [{"role": "system", "content": system}, {"role": "user", "content": "你好，泡泡。"}]
    prompt = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = processor(text=[prompt], return_tensors="pt").to("cuda")
    with torch.inference_mode():
        generated = model.generate(**inputs, max_new_tokens=32, do_sample=False, use_cache=False)
    reply = processor.batch_decode(
        generated[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)[0]
    output = Path("/content/bubbletreehouse_smoke")
    output.mkdir(exist_ok=True)
    model.save_pretrained(output / "adapter", safe_serialization=True)
    processor.save_pretrained(output / "adapter")
    result = {
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "base_model": model_id, "revision": revision, "environment": environment,
        "method": "4-bit NF4 QLoRA, NEW reconstruction smoke test",
        "original_results_recovered": False, "synthetic_examples": 2, "optimizer_steps": 2,
        "rank": 8, "alpha": 8, "learning_rate": 1e-4, "seed": 42,
        "lora_targets": ["q_proj", "v_proj"], "lora_dropout": 0.05,
        "max_sequence_tokens": 256, "generation_max_new_tokens": 32,
        "training_precision": "FP16 compute with FP32 trainable adapters; no GradScaler in this two-step test",
        "smoke_losses_not_quality_metrics": losses, "sample_generation": reply,
        "peak_allocated_gib": round(torch.cuda.max_memory_allocated() / 2**30, 2),
        "elapsed_seconds": round(time.time() - started, 1),
        "limitations": "Two new synthetic examples. Not 550 original samples, not 8 epochs, not clinical validation.",
        "adapter_files": {p.name: {"bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                          for p in (output / "adapter").glob("adapter*") if p.is_file()},
    }
    (output / "report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    archive = Path("/content/BubbleTreehouse_Colab_smoke.zip")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for item in output.rglob("*"):
            if item.is_file():
                z.write(item, item.relative_to(output))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("ARCHIVE_VERIFIED", archive, archive.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
