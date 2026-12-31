# High-level design: Cross-Dataset NIDS live drift gate (v1)

Author: Deepak Kumar · MSc AI dissertation artefact, Dublin Business School · Updated: 31 December 2026

## 1. Purpose

Turn the dissertation's results into a working, checked and deployable service. Benchmark test flows are replayed as live traffic,
scored by the thesis XGBoost model, and checked every 1,000 flows by the two-signal drift gate (RQ4). Every release
goes through a DevSecOps pipeline with code checks, security scans, an offline gate check, a promotion check, a
container scan, a smoke test and a human approval.

To run it, see the [README](../README.md). For the one-time GitHub and Render setup, see [SETUP.md](SETUP.md).

## 2. Scope

| In v1 | Future work |
|---|---|
| Replay of corrected CIC-IDS2017 / CSE-CIC-IDS2018 **test** flows | Live packet capture with CICFlowMeter on a real network |
| XGBoost model (seed 0, trained on 2017), threshold 0.717 | Other models; multi-model comparison |
| Two-signal drift gate on every 1,000 flows | Automatic retraining (deliberately left to a human) |
| Dashboard and JSON API, packaged for Render (free) | High availability, autoscaling |
| Local Docker run as the offline backup | Multi-architecture image |

## 3. Architecture

```
Colab notebook (export step)
  └─► Hugging Face (public, tag v1.0.0)
        ├─ model registry: xgb_model.json, preprocessor.json, model_card.json, gate_limits.json, manifest.json
        └─ dataset: replay_2017/2018.parquet, gate_reference.parquet, demo batches, manifest.json

GitHub repository ─► GitHub Actions
  ci.yml       lint · offline gate check · promotion check · Bandit · pip-audit · Gitleaks
  release.yml  fetch + SHA-256 · build · Trivy · SBOM · smoke test (512 MB limit) · push GHCR
               └─► approval (production) ─► Render deploy hook with the image digest ─► live checks
  monitor.yml  daily health + gate check ─► GitHub issue on failure

GHCR image (non-root, model + data inside)
  ├─► Render free web service (public URL)
  └─► docker run on the laptop (offline backup)
```

## 4. Components

| Component | Responsibility | Technology |
|---|---|---|
| Export step (Colab notebook) | Saves model, scaler, limits, replay and demo data, model card, SHA-256 manifest | Python |
| Model registry | Versioned model files with a card that cites the data sources | Hugging Face model repo |
| Replay data | Test-split flows, gate reference, demo batches | Hugging Face dataset repo |
| `nids.model.Detector` | Signed log + scaler + clip, XGBoost scores, threshold | numpy, xgboost (JSON) |
| `nids.gate.DriftGate` | Benign-only domain AUC (XGBoost, 50 trees, 3 folds) and uncertain share; alarm only if both exceed limits | xgboost, scikit-learn |
| `app.replay` | Per-viewer sessions, sampling by network and attack share, gate every 1,000 flows | Python |
| `app.main` | Dashboard, `/health`, `/predict`, `/gate`, session API, security headers | FastAPI, uvicorn |
| Image registry | Stores the exact scanned image | GHCR |
| Runtime | Pulls and runs the approved image digest | Render (free) |

## 5. Data flow at run time

1. At start-up the service loads the JSON model and scaler, scales and scores all replay flows once (about
   250 MB of memory once running), and builds the gate reference from 1,000 normal Network A flows.
2. Each second the browser asks for one step: the server samples flows from the chosen network and attack share.
3. Alerts are flows with score ≥ threshold. Live recall and false-alarm rate use the labels for display only.
4. Every 1,000 flows the gate computes its two signals without labels and stores Trusted or Alarm.

## 6. Security design

| Threat | Control |
|---|---|
| Leaked secrets | Only `RENDER_DEPLOY_HOOK` is needed, stored as a `production` environment secret; Gitleaks on full history |
| Compromised Actions | All Actions pinned to commit SHAs (lesson from the March 2026 `trivy-action` tag hijack) |
| Vulnerable packages or image | pip-audit, Trivy (blocks fixable HIGH/CRITICAL), Dependabot, SBOM per release |
| Tampered model or data | Pinned tag + SHA-256 check in CI and again before the image is built |
| Unsafe deserialisation | No pickle: XGBoost native JSON and a plain-JSON scaler |
| Untested change reaching users | Tag-only deployments, required reviewer, smoke test, post-deploy gate check |
| API abuse | Body size limit, schema validation, 10,000 flows max, 1,000 flows/s max, 50 sessions max |
| Container escape impact | Non-root user, no shell tools needed, slim base |
| Misleading claims | Dashboard and README state that traffic is replayed benchmark data |

## 7. Design decisions

| Decision | Reason |
|---|---|
| Render plus local Docker, not Hugging Face Spaces | Docker and Gradio Spaces on free CPU need a paid plan; Render runs the exact scanned image; local Docker works without internet |
| Model and data inside the image | Same artefact everywhere, works offline, no runtime download or token |
| Scores computed once at start-up | The model is deterministic; each step only samples and counts, so the free instance keeps up |
| Per-viewer sessions | Several examiners can watch at once without interfering |
| Human approval and no automatic retraining | A security tool should not change itself without a person's decision |

## 8. Known limits

- Replayed data is shuffled, so it has no real time order.
- The seed 0 model falls further on Network B (macro-F1 0.535) than the thesis three-seed average (0.620).
- The uncertain-share limit is tight (0.002), so an occasional false alarm on normal traffic is expected (thesis: about 1 %).
- Free Render instances sleep when idle and have limited memory.
- There is no unit test suite. CI relies on linting, the offline gate check, the promotion check and security scans, and
  the release adds a smoke test of the running container.
- The image is built for amd64 only, so it runs through emulation on Apple Silicon Macs.
- When this document was updated, the live checks after a Render deployment had not yet passed. The verified way to run
  the demo is the Docker image, `v1.0.2`.
