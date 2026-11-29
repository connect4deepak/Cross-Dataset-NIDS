import pytest

from nids.settings import ARTIFACT_DIR

if not (ARTIFACT_DIR / "model" / "xgb_model.json").exists():
    pytest.exit("Artefacts not found. Run: python scripts/fetch_artifacts.py", returncode=2)


@pytest.fixture(scope="session")
def detector():
    from nids.model import Detector
    return Detector(ARTIFACT_DIR)


@pytest.fixture(scope="session")
def gate(detector):
    from nids.gate import DriftGate
    return DriftGate(detector, ARTIFACT_DIR)


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app
    return TestClient(app)
