"""Settings: read config.yaml once and give simple access to it."""

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = Path(os.environ.get("NIDS_CONFIG", ROOT / "config.yaml"))
ARTIFACT_DIR = Path(os.environ.get("NIDS_ARTIFACTS", ROOT / "artifacts"))


def load_config():
    with open(CONFIG_FILE) as f:
        return yaml.safe_load(f)


CONFIG = load_config()
