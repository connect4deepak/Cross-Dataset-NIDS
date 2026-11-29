"""Offline gate check: the drift gate must still behave as in the thesis on three fixed batches.

  normal   (Network A, about 20 % attacks)  -> Trusted
  attack50 (Network A, 50 % attacks)        -> Trusted   (harmless drift)
  other    (Network B, unseen network)      -> Alarm     (harmful drift)

Works on the local artefacts (default) or on a running service (--url).
"""

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

EXPECTED = {"normal": "Trusted", "attack50": "Trusted", "other": "Alarm"}


def check_local():
    import pandas as pd

    from nids.gate import DriftGate
    from nids.model import Detector
    from nids.settings import ARTIFACT_DIR

    detector = Detector(ARTIFACT_DIR)
    gate = DriftGate(detector, ARTIFACT_DIR)
    return {name: gate.check(pd.read_parquet(ARTIFACT_DIR / "demo" / f"demo_{name}.parquet")) for name in EXPECTED}


def check_url(url):
    if not url.startswith(("https://", "http://")):
        raise SystemExit("--url must start with http:// or https://")
    results = {}
    for name in EXPECTED:
        request = urllib.request.Request(url.rstrip("/") + "/gate", data=json.dumps({"demo": name}).encode(),  # noqa: S310
                                         headers={"Content-Type": "application/json"}, method="POST")
        # the scheme is checked above (http/https only)
        with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310  # nosec B310
            results[name] = json.load(response)
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="check a running service instead of the local files")
    args = parser.parse_args()
    results = check_url(args.url) if args.url else check_local()

    lines = ["| Batch | Benign AUC | Uncertain share | Verdict | Expected | Result |", "|---|---|---|---|---|---|"]
    passed = True
    for name, expected in EXPECTED.items():
        r = results[name]
        ok = r["verdict"] == expected
        passed = passed and ok
        auc = r["signals"]["benign_domain_auc"]
        lines.append(f"| {name} | {'-' if auc is None else f'{auc:.3f}'} | {r['signals']['uncertain_share']:.3f} | "
                     f"{r['verdict']} | {expected} | {'PASS' if ok else 'FAIL'} |")
    where = args.url or "local artefacts"
    report = f"## Offline gate check ({where})\n\n" + "\n".join(lines) + "\n"
    print(report)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(report + "\n")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
