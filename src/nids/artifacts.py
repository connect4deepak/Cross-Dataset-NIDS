"""Download the pinned model and data from Hugging Face and check their SHA-256 hashes."""

import hashlib
import json
from pathlib import Path

MODEL_FILES = ["model/xgb_model.json", "model/preprocessor.json", "model/model_card.json",
               "gate/gate_limits.json", "manifest.json"]
DATA_FILES = ["replay/replay_2017.parquet", "replay/replay_2018.parquet", "gate/gate_reference.parquet",
              "demo/demo_normal.parquet", "demo/demo_attack50.parquet", "demo/demo_other.parquet",
              "demo/expected.json"]


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def verify(artifact_dir):
    """Compare every file listed in manifest.json with its SHA-256. Returns a list of problems."""
    artifact_dir = Path(artifact_dir)
    manifest = json.loads((artifact_dir / "manifest.json").read_text())
    problems = []
    for name in MODEL_FILES[:-1] + DATA_FILES:
        path = artifact_dir / name
        if not path.exists():
            problems.append(f"missing: {name}")
        elif name not in manifest["files"]:
            problems.append(f"not in manifest: {name}")
        elif sha256(path) != manifest["files"][name]["sha256"]:
            problems.append(f"hash mismatch: {name}")
    return problems


def fetch(artifact_dir, model_repo, dataset_repo, revision):
    """Download the pinned revision of both Hugging Face repositories into artifact_dir."""
    from huggingface_hub import hf_hub_download  # only needed in CI, not inside the image

    artifact_dir = Path(artifact_dir)
    for repo, repo_type, files in [(model_repo, "model", MODEL_FILES), (dataset_repo, "dataset", DATA_FILES)]:
        for name in files:
            hf_hub_download(repo_id=repo, repo_type=repo_type, filename=name, revision=revision,
                            local_dir=artifact_dir)
    return verify(artifact_dir)
