# Cross-Dataset NIDS: live drift gate

Live replay demo and DevSecOps pipeline for the MSc AI dissertation
**"Cross-Dataset Generalisation, Explanation Stability and Drift Gating of Intrusion Detectors in DevSecOps Pipelines"**
(Deepak Kumar, Dublin Business School).

**In one minute:** intrusion detectors score almost perfectly on the network they were trained on, but miss most
attacks on a new one. This project measures that drop, and adds a **drift gate** that warns when the model should no
longer be trusted, **without needing any labels**.

![Dashboard: switching to Network B raises the drift gate alarm](docs/dashboard.png)

> **Honesty note.** Traffic is *replayed* from the test splits of the two benchmark datasets (flows the model never
> trained on). It simulates live traffic; it is not a live network capture.

## Contents

- [Quick start](#quick-start)
- [Key ideas](#key-ideas)
- [Main findings](#main-findings)
- [Run it with Docker](#run-it-with-docker) (recommended)
- [Run it without Docker: GitHub Actions and Render](#run-it-without-docker-github-actions-and-render)
- [Run it from source with Python](#run-it-from-source-with-python)
- [Demo walkthrough](#demo-walkthrough)
- [Documentation](#documentation)
- [What is in this repository](#what-is-in-this-repository)
- [The pipeline](#the-pipeline)
- [API](#api)

## Quick start

If Docker is already installed:

```bash
docker run --rm --platform linux/amd64 -p 7860:7860 ghcr.io/connect4deepak/cross-dataset-nids:v1.0.2
```

Then open <http://localhost:7860>.

## Key ideas

| Term | Simple meaning |
|---|---|
| **NIDS** | Network intrusion detection system: decides whether a network flow is benign or an attack |
| **Network A** | Corrected CIC-IDS2017, the network the demo model was trained on |
| **Network B** | Corrected CSE-CIC-IDS2018, a network the model has never seen |
| **Zero-shot** | Using the model on the new network with no changes |
| **Macro-F1** | Average F1 of the benign and attack classes, so attacks count as much as benign traffic |
| **Harmful drift** | The traffic changed and the model now fails: it needs retraining |
| **Harmless drift** | The traffic changed (for example, more attacks) but the model still works |

**How the drift gate decides.** Every 1,000 flows it computes two signals, and raises an **Alarm** only if **both** are
above their limits:

1. **Benign-only domain AUC:** can a small classifier tell the flows the model calls benign from normal reference
   traffic? About 0.5 means they look the same.
2. **Uncertain share:** how many flows get a score between 0.1 and 0.9, where the model is unsure?

The limits are the 95th percentile of each signal on 30 batches of normal traffic. When the gate fires, a person
decides what to do; nothing is retrained automatically.

## Main findings

Four models (XGBoost, Random Forest, ANN and FT-Transformer) were trained with 81 shared features, equal tuning and
three seeds.

| Question | Finding |
|---|---|
| **RQ1:** How much does performance fall on a new network? | Macro-F1 falls from above 0.99 to between 0.55 and 0.80, mainly because attacks are missed |
| **RQ2:** What restores it? | 500 labelled flows from the new network bring it back to between 0.88 and 0.98 |
| **RQ3:** Can SHAP explanations be trusted? | Faithful in 23 of 24 runs; stable across seeds for the tree models, less so for the neural networks |
| **RQ4:** Can a label-free gate spot harmful drift? | The two-signal gate caught 96.7 % of harmful batches, with false alarms on under 5 % of harmless ones |

These are averages over models and seeds. The demo runs one of those models, XGBoost with seed 0; see
[its own results](#results-this-demo-reproduces-seed-0-model).

## Run it with Docker

The image contains the model and the data, so it needs no internet once it has been pulled.

### Step 1: install Docker

**macOS**, with [Homebrew](https://brew.sh), or download
[Docker Desktop for Mac](https://docs.docker.com/desktop/setup/install/mac-install/):

```bash
brew install --cask docker-desktop
```

**Windows 10 or 11**, in PowerShell as administrator, or download
[Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/).
Restart the computer after the first command:

```powershell
wsl --install
```

```powershell
winget install -e --id Docker.DockerDesktop
```

**Linux** (Ubuntu, Debian, Fedora and others), with Docker's
[install script](https://docs.docker.com/engine/install/):

```bash
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER
```

Log out and in again on Linux, so that `docker` works without `sudo`. On macOS and Windows, open Docker Desktop and
wait until it says it is running. Then check the installation:

```bash
docker run --rm hello-world
```

### Step 2: pull the image

```bash
docker pull --platform linux/amd64 ghcr.io/connect4deepak/cross-dataset-nids:v1.0.2
```

### Step 3: run the application

```bash
docker run --rm --name nids --platform linux/amd64 -p 7860:7860 ghcr.io/connect4deepak/cross-dataset-nids:v1.0.2
```

### Step 4: open it

- Dashboard: <http://localhost:7860>
- Health and version: <http://localhost:7860/health>

Press `Ctrl+C` to stop it, or run `docker stop nids` in another terminal.

| Problem | Fix |
|---|---|
| `Cannot connect to the Docker daemon` | Start Docker Desktop, or on Linux run `sudo systemctl start docker` |
| `port is already allocated` | Use another port: `-p 8080:7860`, then open <http://localhost:8080> |
| Slow on an Apple Silicon Mac | Expected: the image is built for amd64 and runs through emulation |

### Build the image yourself (optional)

This needs the Python setup from [Run it from source](#run-it-from-source-with-python), because the model files are
downloaded first:

```bash
python scripts/fetch_artifacts.py
docker build -t cross-dataset-nids .
docker run --rm -p 7860:7860 cross-dataset-nids
```

## Run it without Docker: GitHub Actions and Render

Here GitHub builds and tests the image, and Render hosts it, so nothing is installed on your computer. The full
one-time setup is in [docs/SETUP.md](docs/SETUP.md). In short:

1. **Create the web service.** On [render.com](https://render.com): **New → Web Service → Existing image**, image URL
   `ghcr.io/connect4deepak/cross-dataset-nids:v1.0.2`, instance type **Free**, health check path `/health`.
2. **Connect GitHub to Render.** In the GitHub repository settings:
   - Actions variable `RENDER_URL`: the address Render gives the service
   - Secret `RENDER_DEPLOY_HOOK` in the `production` environment: the deploy hook from the Render service settings
   - Required reviewer on the `production` environment, so that a person approves every deployment
3. **Release a version.** Use the next free version number:

   ```bash
   git tag v1.0.3
   git push origin v1.0.3
   ```

4. **Watch the pipeline** in **Actions → Release**: checks, build, Trivy scan, smoke test, push to the registry.
5. **Approve it:** **Review deployments → production → Approve and deploy**. The pipeline then waits until the live
   service reports the new version and runs the gate check against it.
6. **Open** your `RENDER_URL`. A free instance sleeps when idle, so the first request can take a minute or more.

Working from a fork? Change `IMAGE` in `.github/workflows/release.yml` to your own GitHub name first.

For a presentation, use the Docker option: it does not depend on the internet or on a sleeping server.

## Run it from source with Python

Needs Git and Python 3.13. Get the code first:

```bash
git clone https://github.com/connect4deepak/Cross-Dataset-NIDS.git
cd Cross-Dataset-NIDS
```

**Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python scripts/fetch_artifacts.py
PYTHONPATH=src:. uvicorn app.main:app --port 7860
```

**macOS** (`xgboost-cpu` has no macOS version, so the standard `xgboost` package of the same version is used)

```bash
brew install libomp
python3 -m venv .venv
source .venv/bin/activate
sed 's/^xgboost-cpu/xgboost/' requirements.txt > .venv/requirements-mac.txt
pip install -r .venv/requirements-mac.txt huggingface_hub==2.5.0
python scripts/fetch_artifacts.py
PYTHONPATH=src:. uvicorn app.main:app --port 7860
```

**Windows (PowerShell)**

```powershell
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python scripts/fetch_artifacts.py
$env:PYTHONPATH = "src;."
uvicorn app.main:app --port 7860
```

Then open <http://localhost:7860>. `fetch_artifacts.py` downloads the model and data from Hugging Face and checks every
file against its SHA-256 hash.

## Demo walkthrough

1. Open the dashboard, keep **Network A** selected and press **Start**. Almost every attack is detected and the gate
   says **Trusted**.
2. Set **Attack share** to **Busy day (50 % attacks)**. The traffic has changed, but the model still works, so the gate should
   stay **Trusted**: this is harmless drift. (An occasional false alarm on a single batch is expected, because the limits are tight.)
3. Set **Attack share** back to **Normal mix** and switch to **Network B**. Missed attacks rise sharply, and the gate turns to
   **Alarm** after the next check: this is harmful drift.
4. Point out that the gate never sees the labels. Recall and batch macro-F1 use them for display only.

The same three cases can be checked from the command line while the application is running:

```bash
python scripts/offline_gate_check.py --url http://localhost:7860
```

## Documentation

| Document | Read it for |
|---|---|
| [docs/HLD.md](docs/HLD.md) | **High-level design:** [architecture](docs/HLD.md#3-architecture), [components](docs/HLD.md#4-components), [data flow](docs/HLD.md#5-data-flow-at-run-time), [security design](docs/HLD.md#6-security-design), [design decisions](docs/HLD.md#7-design-decisions) and [known limits](docs/HLD.md#8-known-limits) |
| [docs/SETUP.md](docs/SETUP.md) | **One-time setup:** GitHub settings, Hugging Face, Render, the first release and the daily monitor |
| [SECURITY.md](SECURITY.md) | **Security controls** for code, dependencies, secrets, image, release and API |

## What is in this repository

| Path | Content |
|---|---|
| `src/nids/` | detector (scaler + XGBoost from JSON), drift gate, artefact download and SHA-256 check |
| `app/` | FastAPI service: live replay dashboard and JSON API |
| `scripts/` | `fetch_artifacts.py`, `offline_gate_check.py`, `promote_check.py` |
| `.github/workflows/` | `ci.yml`, `release.yml`, `monitor.yml` |
| `Dockerfile` | non-root image with the model and replay data inside (works offline) |
| `config.yaml` | pinned artefact versions, promotion limits, replay settings |
| `docs/` | design document, setup guide and screenshot |

The model and data are **not** stored in git. They live on Hugging Face and are pinned to the tag `v1.0.0`:

- Model registry: [connect4deepak/nids-model-registry](https://huggingface.co/connect4deepak/nids-model-registry)
- Replay data: [connect4deepak/nids-replay](https://huggingface.co/datasets/connect4deepak/nids-replay)

## The pipeline

```
push / pull request ──► CI: ruff · offline gate check · promotion check · Bandit · pip-audit · Gitleaks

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
