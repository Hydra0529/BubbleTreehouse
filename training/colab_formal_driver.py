"""Run the authorized 550-row / 76-row Colab reconstruction experiment.

Execute from the extracted job directory. Never reads the held-out test set.
Downloads are handled separately after the training process exits.
"""
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile


def run():
    root = Path(__file__).resolve().parent.parent
    os.chdir(root)
    data = root / "data"
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    for split, count in (("train", 550), ("validation", 76)):
        path = data / f"{split}.jsonl"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == manifest["files"][split]["sha256"]
        assert len(path.read_text(encoding="utf-8").splitlines()) == count
    assert not (data / "test.jsonl").exists(), "Do not upload the held-out test set for training"
    output = root / "results"
    output.mkdir(exist_ok=True)
    status_path = output / "job_status.json"
    status = {"status": "starting", "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "local_backup_destination": "H:/BubbleTreehouse/training-results/formal-550-20261212",
              "train_rows": 550, "validation_rows": 76, "test_rows_used": 0, "epochs_requested": 8}
    status["source_sha256"] = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (root / "training").glob("*.py")}
    status_path.write_text(json.dumps(status, indent=2), encoding="utf-8")
    command = [sys.executable, "-u", "-m", "training.train_lora",
        "--model", "Qwen/Qwen2.5-VL-7B-Instruct",
        "--revision", "cc594898137f460bfe9f0759e9844b3ce807cfb5",
        "--data", "data/train.jsonl", "--validation-data", "data/validation.jsonl",
        "--load-in-4bit", "--rank", "8", "--learning-rate", "1e-4",
        "--epochs", "8", "--max-length", "512", "--disable-tqdm", "--output", "results"]
    (output / "command.json").write_text(json.dumps(command, indent=2), encoding="utf-8")
    print("FORMAL_JOB_START", json.dumps(status), flush=True)
    environment = dict(os.environ, PYTHONUNBUFFERED="1", TOKENIZERS_PARALLELISM="false",
                       HF_HUB_DISABLE_PROGRESS_BARS="1")
    with (output / "console.log").open("w", encoding="utf-8") as log:
        child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, bufsize=1, env=environment)
        for line in child.stdout:
            log.write(line)
            log.flush()
            print(line, end="", flush=True)
        code = child.wait()
    status.update(status="complete" if code == 0 else "failed", exit_code=code,
                  ended_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    status_path.write_text(json.dumps(status, indent=2), encoding="utf-8")
    # Small adapter/log archive for immediate local backup, without optimizer pickles.
    export = Path("/content/BubbleTreehouse-formal-550-results.zip")
    with zipfile.ZipFile(export, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in output.iterdir():
            if path.is_file():
                archive.write(path, path.relative_to(output))
        archive.write(data / "manifest.json", "dataset_manifest.json")
    with zipfile.ZipFile(export) as archive:
        assert archive.testzip() is None
    print("FORMAL_JOB_EXIT", json.dumps(status), flush=True)
    print("RESULT_ARCHIVE", str(export), export.stat().st_size,
          hashlib.sha256(export.read_bytes()).hexdigest(), flush=True)
    if code:
        raise RuntimeError("Training failed; diagnostic files were exported. Inspect console.log before retrying.")


if __name__ == "__main__":
    run()
