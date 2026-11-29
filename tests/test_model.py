import json

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import f1_score

from nids.artifacts import verify
from nids.settings import ARTIFACT_DIR


def test_artefacts_match_manifest():
    assert verify(ARTIFACT_DIR) == []


def test_feature_list_matches_model(detector):
    assert len(detector.features) == 81
    assert detector.model.n_features_in_ == len(detector.features)


def test_scaling_is_clipped_and_float32(detector):
    df = pd.read_parquet(ARTIFACT_DIR / "demo" / "demo_normal.parquet")
    X = detector.scale(df)
    assert X.dtype == np.float32
    assert X.shape == (len(df), 81)
    assert X.min() >= -10 and X.max() <= 10


def test_missing_feature_is_rejected(detector):
    df = pd.read_parquet(ARTIFACT_DIR / "demo" / "demo_normal.parquet").drop(columns=[detector.features[0]])
    with pytest.raises(ValueError, match="Missing feature"):
        detector.scale(df)


def test_infinite_value_is_rejected(detector):
    df = pd.read_parquet(ARTIFACT_DIR / "demo" / "demo_normal.parquet").head(5).copy()
    df.loc[df.index[0], detector.features[0]] = np.inf
    with pytest.raises(ValueError, match="finite"):
        detector.scale(df)


def test_same_scores_as_thesis_model(detector):
    """The model card was written in Colab; the same files must give the same macro-F1 here."""
    card = json.loads((ARTIFACT_DIR / "model" / "model_card.json").read_text())
    df = pd.read_parquet(ARTIFACT_DIR / "replay" / "replay_2017.parquet")
    _, alerts = detector.predict(df)
    macro_f1 = f1_score(df["y"], alerts, average="macro")
    assert abs(macro_f1 - card["metrics"]["same network (2017 test)"]["macro_f1"]) < 0.001
