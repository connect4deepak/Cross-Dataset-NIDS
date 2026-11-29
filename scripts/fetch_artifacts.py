"""Download the pinned model and replay data from Hugging Face and verify their SHA-256 hashes.

Usage:  python scripts/fetch_artifacts.py [--dest artifacts]
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nids.artifacts import fetch  # noqa: E402
from nids.settings import CONFIG  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dest", default="artifacts")
    args = parser.parse_args()

    settings = CONFIG["artifacts"]
    print(f"Fetching {settings['model_repo']} and {settings['dataset_repo']} at {settings['revision']} ...")
    problems = fetch(args.dest, settings["model_repo"], settings["dataset_repo"], settings["revision"])
    if problems:
        print("FAILED:", *problems, sep="\n  ")
        sys.exit(1)
    print("All files present and SHA-256 hashes match manifest.json")


if __name__ == "__main__":
    main()
