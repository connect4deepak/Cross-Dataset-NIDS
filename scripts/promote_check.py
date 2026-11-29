"""Promotion check: release the model only if it is accurate enough and fast enough on CPU.

1. Hashes of all artefacts match manifest.json
2. Macro-F1 on the same network, measured again here on the replay test flows
3. Scoring time per 1,000 flows on this machine's CPU (median of 20 runs)
"""

import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402
from sklearn.metrics import f1_score  # noqa: E402

from nids.artifacts import verify  # noqa: E402
from nids.model import Detector  # noqa: E402
from nids.settings import ARTIFACT_DIR, CONFIG  # noqa: E402


def main():
    limits = CONFIG["promotion"]
    rows, passed = [], True

    problems = verify(ARTIFACT_DIR)
    rows.append(("Artefact hashes", "all match" if not problems else "; ".join(problems), "all match", not problems))

    detector = Detector(ARTIFACT_DIR)
    replay = pd.read_parquet(ARTIFACT_DIR / "replay" / "replay_2017.parquet")
    _, alerts = detector.predict(replay)
    macro_f1 = f1_score(replay["y"], alerts, average="macro")
    card_f1 = detector.card["metrics"]["same network (2017 test)"]["macro_f1"]
    rows.append(("Macro-F1, same network (measured)", f"{macro_f1:.4f}", f">= {limits['min_macro_f1_same_network']}",
                 macro_f1 >= limits["min_macro_f1_same_network"]))
    rows.append(("Macro-F1 matches model card", f"{macro_f1:.4f} vs {card_f1:.4f}", "difference < 0.001",
                 abs(macro_f1 - card_f1) < 0.001))

    batch = replay.sample(1000, random_state=0)
    X = detector.scale(batch)
    detector.score_scaled(X)                       # warm-up
    times = []
    for _ in range(20):
        start = time.perf_counter()
        detector.score_scaled(detector.scale(batch))
        times.append((time.perf_counter() - start) * 1000)
    ms = statistics.median(times)
    rows.append(("Scaling + scoring, ms per 1,000 flows (CPU)", f"{ms:.2f}",
                 f"<= {limits['max_ms_per_1000_flows_cpu']}", ms <= limits["max_ms_per_1000_flows_cpu"]))

    lines = ["| Check | Value | Limit | Result |", "|---|---|---|---|"]
    for name, value, limit, ok in rows:
        lines.append(f"| {name} | {value} | {limit} | {'PASS' if ok else 'FAIL'} |")
        passed = passed and ok
    report = "## Promotion check\n\n" + "\n".join(lines) + "\n"
    print(report)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(report + "\n")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
