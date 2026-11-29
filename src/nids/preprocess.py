"""Scaling, exactly as in the notebook: signed log -> StandardScaler -> clip to [-10, 10].

The numbers come from model/preprocessor.json (plain JSON, no pickle).
"""

import json

import numpy as np


class Preprocessor:
    def __init__(self, features, mean, scale, use_log=True, clip=10.0):
        self.features = list(features)
        self.mean = np.asarray(mean, dtype="float64")
        self.scale = np.asarray(scale, dtype="float64")
        self.use_log = use_log
        self.clip = float(clip)

    @classmethod
    def from_file(cls, path):
        with open(path) as f:
            p = json.load(f)
        return cls(p["features"], p["mean"], p["scale"], p["use_log"], p["clip"])

    def transform(self, df):
        """DataFrame with the 81 feature columns -> scaled float32 array."""
        missing = [c for c in self.features if c not in df.columns]
        if missing:
            raise ValueError(f"Missing feature columns: {missing[:5]}{' ...' if len(missing) > 5 else ''}")
        X = df[self.features].to_numpy(dtype="float64")
        if not np.isfinite(X).all():
            raise ValueError("Features must be finite numbers (no NaN or infinity)")
        if self.use_log:
            X = np.sign(X) * np.log1p(np.abs(X))
        X = (X - self.mean) / self.scale
        return np.clip(X, -self.clip, self.clip).astype("float32")
