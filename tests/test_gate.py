import json

import numpy as np
import pandas as pd
import pytest

from nids.gate import domain_auc
from nids.settings import ARTIFACT_DIR

EXPECTED = json.loads((ARTIFACT_DIR / "demo" / "expected.json").read_text())


@pytest.mark.parametrize("name", ["normal", "attack50", "other"])
def test_gate_verdict_as_in_thesis(gate, name):
    df = pd.read_parquet(ARTIFACT_DIR / "demo" / f"demo_{name}.parquet")
    assert gate.check(df)["verdict"] == EXPECTED[name]["expected"]


def test_gate_does_not_use_labels(gate):
    """Same flows with and without labels must give the same verdict and signals."""
    df = pd.read_parquet(ARTIFACT_DIR / "demo" / "demo_other.parquet")
    with_labels = gate.check(df)
    without_labels = gate.check(df.drop(columns=["y", "family"]))
    assert with_labels["verdict"] == without_labels["verdict"]
    assert with_labels["signals"] == without_labels["signals"]
    assert "batch_macro_f1" not in without_labels


def test_domain_auc_is_half_for_identical_data():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(600, 5)).astype("float32")
    assert abs(domain_auc(X[:300], X[300:]) - 0.5) < 0.1


def test_domain_auc_is_high_for_different_data():
    rng = np.random.default_rng(0)
    a = rng.normal(size=(300, 5))
    b = rng.normal(loc=3.0, size=(300, 5))
    assert domain_auc(a, b) > 0.95


def test_too_few_rows_gives_no_alarm(gate):
    df = pd.read_parquet(ARTIFACT_DIR / "demo" / "demo_other.parquet").head(20)
    result = gate.check(df)
    assert result["signals"]["benign_domain_auc"] is None
    assert result["verdict"] == "Trusted"
