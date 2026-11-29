"""The detector: scaler + XGBoost model + threshold, loaded from the exported JSON files."""

import json

import numpy as np
import xgboost as xgb

from nids.preprocess import Preprocessor
from nids.settings import ARTIFACT_DIR


class Detector:
    def __init__(self, artifact_dir=ARTIFACT_DIR):
        self.artifact_dir = artifact_dir
        self.prep = Preprocessor.from_file(artifact_dir / "model" / "preprocessor.json")
        self.model = xgb.XGBClassifier()
        self.model.load_model(artifact_dir / "model" / "xgb_model.json")     # native JSON, no pickle
        self.model.set_params(device="cpu", n_jobs=1)
        with open(artifact_dir / "model" / "model_card.json") as f:
            self.card = json.load(f)
        self.threshold = float(self.card["threshold"])
        self.features = self.prep.features

    def scale(self, df):
        return self.prep.transform(df)

    def score_scaled(self, X):
        """P(attack) for already scaled rows."""
        if len(X) == 0:
            return np.zeros(0, dtype="float32")
        return self.model.predict_proba(X)[:, 1].astype("float32")

    def score(self, df):
        return self.score_scaled(self.scale(df))

    def predict(self, df):
        """Returns (scores, alerts): alert = 1 when the score is at or above the threshold."""
        scores = self.score(df)
        return scores, (scores >= self.threshold).astype(int)
