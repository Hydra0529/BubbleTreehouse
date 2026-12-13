"""Prepare a reviewable source ZIP, without git history or ignored private files.

No repository creation, authentication, push or publication is performed.
"""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_DIRS = {".github", "android", "app", "data", "docs", "evaluation", "scripts", "showcase", "tests", "training"}
ROOT_FILES = {"README.md", "LICENSE", ".gitignore", ".dockerignore", ".gitattributes", ".env.example",
              "Dockerfile", "compose.yaml", "打开Android工程.cmd", "打开模拟器.cmd", "启动后端.cmd", "打开项目导览.cmd"}
SECRETS = [re.compile(rb"(?:hf_|ghp_|github_pat_)[A-Za-z0-9_]{20,}"),
           re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")]


def main():
    raw = subprocess.check_output(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT)
    selected = []
    for name in raw.decode("utf-8").split("\0"):
        if not name:
            continue
        path = Path(name)
        if path.parts[0] not in ALLOWED_DIRS and name not in ROOT_FILES and not re.fullmatch(r"requirements(?:-[a-z-]+)?\.txt", name):
            continue
        if path.parts[0] == "data" and path.parts[1] not in ("authored", "samples"):
            continue
        source = ROOT / path
        if source.is_symlink() or not source.resolve().is_relative_to(ROOT):
            raise ValueError(f"Unexpected source link: {name}")
        if not source.is_file():
            continue
        if any(p in path.parts for p in ("build", ".gradle", "__pycache__", "private", "processed")) or source.suffix in (".sqlite3", ".safetensors", ".bin", ".log", ".pptx", ".docx", ".pdf"):
            continue
        data = source.read_bytes()
        if any(pattern.search(data) for pattern in SECRETS):
            raise ValueError(f"Possible credential in {name}; review before packaging")
        selected.append((name, data))
    destination = ROOT / "outputs" / "github-review"
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / "BubbleTreehouse-source-review.zip"
    manifest = {name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()} for name, data in selected}
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as stream:
        for name, data in selected:
            stream.writestr("BubbleTreehouse/" + name, data)
    with zipfile.ZipFile(archive) as stream:
        assert stream.testzip() is None
    (destination / "manifest.json").write_text(json.dumps({"status": "prepared_not_published",
        "credential_pattern_scan": "no known token/private-key patterns detected; not a complete secrets audit",
        "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "files": manifest}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Prepared {len(selected)} files, {archive.stat().st_size} bytes: {archive}")
    print("No GitHub repository created or pushed.")


if __name__ == "__main__":
    main()
