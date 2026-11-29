"""Replay engine: streams the saved TEST flows as if they were live traffic.

The flows are scaled and scored once at start-up (the model is deterministic), so each step
only picks rows and updates counters. Every GATE_BATCH flows, the drift gate checks the batch.
Labels are used only to show live recall and false alarms, never by the model or the gate.
"""

import ctypes
import gc
import threading
import time
import uuid
from collections import Counter, deque

import numpy as np
import pandas as pd

from nids.settings import ARTIFACT_DIR, CONFIG


def release_free_memory():
    """Give memory freed by pandas/numpy back to the operating system (Linux only)."""
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except OSError:
        pass


ATTACK_MODES = {"natural": None, "low": 0.01, "high": 0.50}   # share of attacks in the replayed traffic


class ReplayData:
    """Scaled features, scores, labels and families of every replay flow, per network.

    Rows are scaled in chunks and families are stored as small integer codes, to keep memory low
    (the free Render instance has little RAM).
    """

    def __init__(self, detector, artifact_dir=ARTIFACT_DIR, chunk=20000):
        self.networks = {}
        for network in CONFIG["replay"]["networks"]:
            df = pd.read_parquet(artifact_dir / "replay" / f"replay_{network}.parquet")
            X = np.empty((len(df), len(detector.features)), dtype="float32")
            scores = np.empty(len(df), dtype="float32")
            for start in range(0, len(df), chunk):
                X[start:start + chunk] = detector.scale(df.iloc[start:start + chunk])
                scores[start:start + chunk] = detector.score_scaled(X[start:start + chunk])
            y = df["y"].to_numpy().astype("int8")
            family = pd.Categorical(df["family"].astype(str))
            self.networks[network] = {
                "X": X, "scores": scores, "y": y,
                "family_codes": family.codes.astype("int8"), "family_names": np.array(family.categories),
                "attack_index": np.flatnonzero(y == 1), "benign_index": np.flatnonzero(y == 0),
            }
            del df
        release_free_memory()

    def sample(self, network, n, attack_mode, rng):
        """Row numbers of n flows from one network, with the natural or a chosen attack share."""
        data = self.networks[network]
        share = ATTACK_MODES[attack_mode]
        if share is None:
            return rng.integers(0, len(data["y"]), size=n)
        n_attack = rng.binomial(n, share)
        attacks = rng.choice(data["attack_index"], size=n_attack)
        benign = rng.choice(data["benign_index"], size=n - n_attack)
        rows = np.concatenate([attacks, benign])
        rng.shuffle(rows)
        return rows


class Session:
    """One viewer's replay: their own traffic, counters and gate history."""

    def __init__(self):
        self.id = uuid.uuid4().hex
        self.lock = threading.Lock()
        self.last_seen = time.time()
        self.rng = np.random.default_rng()
        self.reset()

    def reset(self):
        self.started = time.time()
        self.flows = self.alerts = 0
        self.tp = self.fp = self.fn = self.tn = 0
        self.next_flow_id = 1
        self.pending = []                     # [(network, rows)] waiting for the next gate batch
        self.pending_count = 0
        self.batch_number = 0
        self.history = deque(maxlen=60)       # one point per step: flows and alerts
        self.feed = deque(maxlen=40)          # latest alerts
        self.gate_results = deque(maxlen=12)  # latest gate batches
        self.seen_by_family = Counter()
        self.detected_by_family = Counter()
        self.score_ms = 0.0


class ReplayEngine:
    def __init__(self, detector, gate, data):
        self.detector = detector
        self.gate = gate
        self.data = data
        self.sessions = {}
        self.sessions_lock = threading.Lock()
        settings = CONFIG["replay"]
        self.max_speed = int(settings["max_speed"])
        self.max_sessions = int(settings["max_sessions"])
        self.ttl = int(settings["session_ttl_seconds"])

    # ---------- sessions ----------
    def new_session(self):
        with self.sessions_lock:
            now = time.time()
            for sid in [s for s, v in self.sessions.items() if now - v.last_seen > self.ttl]:
                del self.sessions[sid]
            if len(self.sessions) >= self.max_sessions:
                oldest = min(self.sessions.values(), key=lambda s: s.last_seen)
                del self.sessions[oldest.id]
            session = Session()
            self.sessions[session.id] = session
            return session

    def get(self, session_id):
        with self.sessions_lock:
            return self.sessions.get(session_id)

    # ---------- one step of traffic ----------
    def step(self, session, network, speed, attack_mode):
        if network not in self.data.networks:
            raise ValueError(f"Unknown network: {network}")
        if attack_mode not in ATTACK_MODES:
            raise ValueError(f"Unknown attack mode: {attack_mode}")
        speed = int(max(1, min(int(speed), self.max_speed)))

        with session.lock:
            session.last_seen = time.time()
            data = self.data.networks[network]
            rows = self.data.sample(network, speed, attack_mode, session.rng)

            # score: the scores were computed at start-up, so here we time a real model call on the same rows
            start = time.perf_counter()
            scores = self.detector.score_scaled(data["X"][rows])
            session.score_ms = (time.perf_counter() - start) * 1000 * 1000 / max(len(rows), 1)

            alerts = scores >= self.detector.threshold
            y = data["y"][rows]
            families = data["family_names"][data["family_codes"][rows]]
            session.flows += len(rows)
            session.alerts += int(alerts.sum())
            session.tp += int((alerts & (y == 1)).sum())
            session.fp += int((alerts & (y == 0)).sum())
            session.fn += int((~alerts & (y == 1)).sum())
            session.tn += int((~alerts & (y == 0)).sum())
            for family, detected in zip(families[y == 1], alerts[y == 1], strict=True):
                session.seen_by_family[family] += 1
                session.detected_by_family[family] += int(detected)

            now = time.strftime("%H:%M:%S")
            for position in np.flatnonzero(alerts)[-6:]:          # newest alerts of this step
                session.feed.appendleft({
                    "time": now, "flow": session.next_flow_id + int(position), "network": network,
                    "score": round(float(scores[position]), 3), "true_label": str(families[position]),
                    "correct": bool(y[position] == 1),
                })
            session.next_flow_id += len(rows)
            session.history.append({"flows": int(len(rows)), "alerts": int(alerts.sum()),
                                    "missed": int((~alerts & (y == 1)).sum())})

            session.pending.append((network, rows))
            session.pending_count += len(rows)
            while session.pending_count >= self.gate.batch_size:
                self._run_gate(session)

            return self.snapshot(session)

    def _run_gate(self, session):
        """Take the oldest GATE_BATCH pending flows and run the drift gate on them."""
        needed, parts = self.gate.batch_size, []
        while needed > 0:
            network, rows = session.pending[0]
            take = rows[:needed]
            parts.append((network, take))
            if len(take) == len(rows):
                session.pending.pop(0)
            else:
                session.pending[0] = (network, rows[needed:])
            needed -= len(take)
        session.pending_count -= self.gate.batch_size

        X = np.vstack([self.data.networks[n]["X"][r] for n, r in parts])
        scores = np.concatenate([self.data.networks[n]["scores"][r] for n, r in parts])
        y = np.concatenate([self.data.networks[n]["y"][r] for n, r in parts])
        share_b = sum(len(r) for n, r in parts if n == "2018") / self.gate.batch_size

        session.batch_number += 1
        start = time.perf_counter()
        result = self.gate.check_scaled(X, scores, y, seed=session.batch_number)
        result.update({"batch": session.batch_number, "time": time.strftime("%H:%M:%S"),
                       "share_network_b": round(share_b, 2),
                       "gate_ms": round((time.perf_counter() - start) * 1000)})
        session.gate_results.appendleft(result)

    # ---------- what the dashboard shows ----------
    def snapshot(self, session):
        attacks = session.tp + session.fn
        benign = session.fp + session.tn
        families = sorted(session.seen_by_family)
        return {
            "session": session.id,
            "flows": session.flows,
            "alerts": session.alerts,
            "recall": session.tp / attacks if attacks else None,
            "false_alarm_rate": session.fp / benign if benign else None,
            "precision": session.tp / session.alerts if session.alerts else None,
            "score_ms_per_1000": round(session.score_ms, 2),
            "pending_for_gate": session.pending_count,
            "history": list(session.history),
            "feed": list(session.feed)[:15],
            "gate": list(session.gate_results),
            "families": [{"family": f, "seen": session.seen_by_family[f],
                          "detected": session.detected_by_family[f]} for f in families],
        }
