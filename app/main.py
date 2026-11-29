"""Web service: live replay dashboard + JSON API for the pipeline.

Endpoints
  GET  /                         live dashboard
  GET  /health                   status and versions (used by the pipeline and the monitor)
  POST /predict                  score flows        {"flows": [{feature: value, ...}, ...]}
  POST /gate                     run the drift gate {"demo": "normal" | "attack50" | "other"} or {"flows": [...]}
  POST /api/sessions             start a replay session
  POST /api/sessions/{id}/step   one second of replayed traffic
  POST /api/sessions/{id}/reset  clear a session
"""

import json
import os
import time
from typing import Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.replay import ATTACK_MODES, ReplayData, ReplayEngine
from nids import __version__
from nids.gate import DriftGate
from nids.model import Detector
from nids.settings import ARTIFACT_DIR, CONFIG

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
MAX_FLOWS = int(CONFIG["api"]["max_flows_per_request"])
MAX_BODY = int(CONFIG["api"]["max_body_bytes"])

# ---------- load everything once at start-up ----------
started = time.perf_counter()
detector = Detector(ARTIFACT_DIR)
gate = DriftGate(detector, ARTIFACT_DIR)
engine = ReplayEngine(detector, gate, ReplayData(detector, ARTIFACT_DIR))
with open(ARTIFACT_DIR / "manifest.json") as f:
    MANIFEST_VERSION = json.load(f)["version"]
STARTUP_SECONDS = round(time.perf_counter() - started, 1)

app = FastAPI(title="Cross-Dataset NIDS live drift gate", version=__version__,
              docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.middleware("http")
async def security(request: Request, call_next):
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_BODY:
        return JSONResponse({"detail": "Request body too large"}, status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
    return response


# ---------- request bodies ----------
class FlowsRequest(BaseModel):
    flows: list[dict[str, float]] = Field(min_length=1, max_length=MAX_FLOWS)


class GateRequest(BaseModel):
    demo: Literal["normal", "attack50", "other"] | None = None
    flows: list[dict[str, float]] | None = Field(default=None, max_length=MAX_FLOWS)


class StepRequest(BaseModel):
    network: Literal["2017", "2018"] = "2017"
    speed: int = Field(default=CONFIG["replay"]["default_speed"], ge=1, le=CONFIG["replay"]["max_speed"])
    attack_mode: Literal["natural", "low", "high"] = "natural"    # see ATTACK_MODES in app/replay.py


def to_frame(flows):
    try:
        df = pd.DataFrame(flows)
        detector.scale(df)                 # checks columns and values
        return df
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


# ---------- pages ----------
@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/health")
def health():
    card = detector.card
    return {
        "status": "ok",
        "app_version": os.environ.get("APP_VERSION", __version__),
        "git_sha": os.environ.get("GIT_SHA", "local"),
        "image": os.environ.get("IMAGE_REF", "local"),
        "model": {"name": card["name"], "version": card["version"], "trained_on": card["trained_on"],
                  "seed": card["seed"], "threshold": detector.threshold},
        "artifacts": {"revision": CONFIG["artifacts"]["revision"], "manifest_version": MANIFEST_VERSION},
        "gate": {"rule": "alarm only if both signals are above their limits", "limits": gate.limits,
                 "batch_size": gate.batch_size},
        "metrics": card["metrics"],
        "startup_seconds": STARTUP_SECONDS,
    }


@app.get("/api/info")
def info():
    return {"networks": CONFIG["replay"]["networks"], "default_speed": CONFIG["replay"]["default_speed"],
            "max_speed": CONFIG["replay"]["max_speed"], "attack_modes": list(ATTACK_MODES),
            "gate_batch": gate.batch_size, "limits": gate.limits, "threshold": detector.threshold,
            "model": detector.card["name"], "model_version": detector.card["version"],
            "app_version": os.environ.get("APP_VERSION", __version__)}


# ---------- API for the pipeline ----------
@app.post("/predict")
def predict(request: FlowsRequest):
    df = to_frame(request.flows)
    start = time.perf_counter()
    scores, alerts = detector.predict(df)
    return {"scores": [round(float(s), 6) for s in scores], "alerts": alerts.tolist(),
            "threshold": detector.threshold, "ms": round((time.perf_counter() - start) * 1000, 2)}


@app.post("/gate")
def run_gate(request: GateRequest):
    if (request.demo is None) == (request.flows is None):
        raise HTTPException(status_code=422, detail="Give either 'demo' or 'flows'")
    if request.demo:
        df = pd.read_parquet(ARTIFACT_DIR / "demo" / f"demo_{request.demo}.parquet")
    else:
        if len(request.flows) < gate.batch_size:
            raise HTTPException(status_code=422, detail=f"The gate needs at least {gate.batch_size} flows")
        df = to_frame(request.flows)
    return gate.check(df)


# ---------- live replay ----------
@app.post("/api/sessions")
def new_session():
    return {"session": engine.new_session().id}


def find_session(session_id):
    session = engine.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session expired - reload the page")
    return session


@app.post("/api/sessions/{session_id}/step")
def step(session_id: str, request: StepRequest):
    return engine.step(find_session(session_id), request.network, request.speed, request.attack_mode)


@app.post("/api/sessions/{session_id}/reset")
def reset(session_id: str):
    session = find_session(session_id)
    with session.lock:
        session.reset()
        return engine.snapshot(session)
