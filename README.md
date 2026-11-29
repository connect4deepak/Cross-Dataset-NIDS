# Cross-Dataset NIDS: live drift gate

Live replay demo and DevSecOps pipeline for the MSc AI dissertation
**"Cross-Dataset Generalisation, Explanation Stability and Drift Gating of Intrusion Detectors in DevSecOps Pipelines"**
(Deepak Kumar, Dublin Business School).

An XGBoost intrusion detector trained on **Network A** (corrected CIC-IDS2017) scores replayed traffic.
When the traffic switches to **Network B** (corrected CSE-CIC-IDS2018), the model quietly misses most attacks
(thesis RQ1), and the **two-signal drift gate** (thesis RQ4) raises an alarm without using any labels.
When only the share of attacks changes (harmless drift), the gate stays quiet.

![Dashboard: switching to Network B raises the drift gate alarm](docs/dashboard.png)

> **Honesty note.** Traffic is *replayed* from the test splits of the two benchmark datasets (flows the model never
> trained on). It simulates live traffic; it is not a live network capture.

---

## What is in this repository

| Path | Content |
|---|---|
| `src/nids/` | detector (scaler + XGBoost from JSON), drift gate, artefact download and SHA-256 check |
| `app/` | FastAPI service: live replay dashboard and JSON API |
| `tests/` | unit and API tests (23) |
| `scripts/` | `fetch_artifacts.py`, `offline_gate_check.py`, `promote_check.py` |
| `.github/workflows/` | `ci.yml`, `release.yml`, `monitor.yml` |
| `Dockerfile` | non-root image with the model and replay data inside (works offline) |
| `config.yaml` | pinned artefact versions, promotion limits, replay settings |
| `docs/HLD.md` | high-level design |
| `docs/SETUP.md` | one-time setup: GitHub, Hugging Face, Render |

The model and data are **not** stored in git. They live on Hugging Face and are pinned to the tag `v1.0.0`:

- Model registry: [connect4deepak/nids-model-registry](https://huggingface.co/connect4deepak/nids-model-registry)
- Replay data: [connect4deepak/nids-replay](https://huggingface.co/datasets/connect4deepak/nids-replay)

## The pipeline

```
push / pull request ──► CI: ruff · pytest · offline gate check · promotion check · Bandit · pip-audit · Gitleaks

tag v*.*.* ──► CI (all of the above)
           ──► build: fetch pinned artefacts (SHA-256) · docker build · Trivy (fail on HIGH/CRITICAL) · SBOM
                      · smoke test (health, version, gate on demo batches, memory ≤ 480 MB) · push to GHCR
           ──► deploy: manual approval (environment "production")
                      · Render deploys the exact image digest · wait for new version · gate check on live API

daily ──► monitor: live health + gate check · opens a GitHub issue on failure (no automatic retraining)
```

Every third-party GitHub Action is pinned to a full commit SHA (supply-chain protection; see the
March 2026 compromise of mutable `trivy-action` tags).

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | live dashboard |
| GET | `/health` | status, app version, git SHA, image, model, gate limits, metrics |
| POST | `/predict` | `{"flows": [{feature: value, ...}]}` → scores and alerts (max 10,000 flows) |
| POST | `/gate` | `{"demo": "normal" \| "attack50" \| "other"}` or `{"flows": [...]}` (≥ 1,000 flows) → verdict and signals |
| POST | `/api/sessions` | start a replay session |
| POST | `/api/sessions/{id}/step` | one second of replayed traffic: `{"network": "2017" \| "2018", "speed": 1-1000, "attack_mode": "natural" \| "low" \| "high"}` |

## Run it locally

### Option 1: the released image (backup for the viva, no internet needed once pulled)

```bash
docker pull --platform linux/amd64 ghcr.io/connect4deepak/cross-dataset-nids:v1.0.1
docker run --rm --platform linux/amd64 -p 7860:7860 ghcr.io/connect4deepak/cross-dataset-nids:v1.0.1
# open http://localhost:7860
```

On an Apple Silicon Mac, Docker Desktop runs the amd64 image through emulation; it is slower but works.

### Option 2: from source

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python scripts/fetch_artifacts.py          # downloads v1.0.0 and checks SHA-256
python -m pytest -q
PYTHONPATH=src:. uvicorn app.main:app --port 7860
```

### Option 3: build the image yourself

```bash
python scripts/fetch_artifacts.py
docker build -t cross-dataset-nids .
docker run --rm -p 7860:7860 cross-dataset-nids
```

## How to make a release

```bash
git tag v1.0.2          # the next version number
git push origin v1.0.2
```

Then open **Actions → Release**, check the build summary (scan, smoke test, memory, digest) and click
**Review deployments → Approve** to deploy to Render.

## Results this demo reproduces (seed 0 model)

| | Macro-F1 | Recall |
|---|---|---|
| Network A test (same network) | 0.9996 | 0.999 |
| Network B test (unseen network) | 0.535 | 0.095 |

| Demo batch (1,000 flows) | Benign-only domain AUC | Uncertain share | Gate |
|---|---|---|---|
| Network A, about 20 % attacks | 0.506 | 0.000 | Trusted |
| Network A, 50 % attacks (harmless drift) | 0.527 | 0.000 | Trusted |
| Network B (harmful drift) | 0.991 | 0.073 | Alarm |

Limits: benign-only domain AUC 0.509, uncertain share 0.002 (95th percentile on 30 normal batches).

## Data and citation

The flows come from public datasets of the Canadian Institute for Cybersecurity, in the corrected versions of
Engelen, Rimmer and Joosen (2021) and Liu et al. (2022). Any use or redistribution must cite:

- Sharafaldin, I., Lashkari, A.H. and Ghorbani, A.A. (2018) 'Toward generating a new intrusion detection dataset and intrusion traffic characterization', *ICISSP*, pp. 108-116.
- Engelen, G., Rimmer, V. and Joosen, W. (2021) 'Troubleshooting an intrusion detection dataset: the CICIDS2017 case study', *IEEE SPW*, pp. 7-12.
- Liu, L., Engelen, G., Lynar, T., Essam, D. and Joosen, W. (2022) 'Error prevalence in NIDS datasets: a case study on CIC-IDS-2017 and CSE-CIC-IDS-2018', *IEEE CNS*, pp. 254-262.

**Intended use:** research and teaching. Not for protecting a real network.
