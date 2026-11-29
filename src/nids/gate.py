"""The two-signal drift gate (thesis RQ4), the same method as Section 25 of the notebook.

Signals, computed WITHOUT labels on a batch of flows:
- benign_domain_auc: can a small classifier tell the batch's benign-predicted flows
  from the benign-predicted reference flows? (0.5 = no difference)
- uncertain_share: share of flows with a score between 0.1 and 0.9.

Alarm only if BOTH signals are above their limits.
"""

import json

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold

from nids.settings import ARTIFACT_DIR


def domain_auc(X_reference, X_batch, seed=0):
    """How well a small classifier can tell the batch from the reference (3-fold ROC-AUC)."""
    if len(X_reference) < 30 or len(X_batch) < 30:
        return float("nan")
    X = np.vstack([X_reference, X_batch])
    y = np.concatenate([np.zeros(len(X_reference)), np.ones(len(X_batch))])
    scores = []
    folds = StratifiedKFold(n_splits=3, shuffle=True, random_state=seed)
    for train_index, test_index in folds.split(X, y):
        classifier = xgb.XGBClassifier(n_estimators=50, max_depth=3, device="cpu", n_jobs=1, random_state=seed)
        classifier.fit(X[train_index], y[train_index])
        probability = classifier.predict_proba(X[test_index])[:, 1]
        scores.append(roc_auc_score(y[test_index], probability))
    return float(np.mean(scores))


class DriftGate:
    def __init__(self, detector, artifact_dir=ARTIFACT_DIR):
        self.detector = detector
        with open(artifact_dir / "gate" / "gate_limits.json") as f:
            config = json.load(f)
        self.signals = config["signals"]
        self.limits = {s: float(config["limits"][s]) for s in self.signals}
        self.batch_size = int(config["batch_size"])
        self.uncertain_low, self.uncertain_high = config["uncertain_range"]

        reference = pd.read_parquet(artifact_dir / "gate" / "gate_reference.parquet")
        X_reference = detector.scale(reference)
        reference_scores = detector.score_scaled(X_reference)
        self.X_reference_benign = X_reference[reference_scores < detector.threshold]

    def check_scaled(self, X_batch, scores, y_true=None, seed=7):
        """Gate signals and verdict for one batch of already scaled flows and their scores."""
        predicted = (scores >= self.detector.threshold).astype(int)
        signals = {
            "benign_domain_auc": domain_auc(self.X_reference_benign, X_batch[predicted == 0], seed),
            "uncertain_share": float(((scores > self.uncertain_low) & (scores < self.uncertain_high)).mean()),
        }
        alarm = all(signals[s] == signals[s] and signals[s] > self.limits[s] for s in self.signals)   # NaN never alarms
        signals = {k: (None if v != v else v) for k, v in signals.items()}                           # NaN -> null in JSON
        result = {"verdict": "Alarm" if alarm else "Trusted", "signals": signals, "limits": self.limits,
                  "n_flows": int(len(scores))}
        if y_true is not None:        # labels are used only to SHOW how good the model was, never by the gate
            result["batch_macro_f1"] = float(f1_score(y_true, predicted, average="macro", zero_division=0))
        return result

    def check(self, df, seed=7):
        X = self.detector.scale(df)
        scores = self.detector.score_scaled(X)
        y_true = df["y"].to_numpy() if "y" in df.columns else None
        return self.check_scaled(X, scores, y_true, seed)
