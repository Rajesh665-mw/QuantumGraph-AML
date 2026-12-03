"""Runs the quantum experiment as a subprocess job and exposes status/progress/results/history to the API."""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime

import joblib

from app.core.config import BACKEND, settings
from app.quantum import qml
from app.services.ml_service import ml_service

TIMEOUT_S = 600


class QuantumService:
    def __init__(self):
        self.lock = threading.RLock()
        self.state = self._blank()
        self._proc: subprocess.Popen | None = None
        self._cancelled = False

    @staticmethod
    def _blank():
        return dict(status="idle", progress=[], result=None, error=None, started_at=None, finished_at=None)

    @property
    def _path(self):
        return settings.artifacts_path / "quantum_results.json"

    @property
    def _history_path(self):
        return settings.artifacts_path / "quantum_history.json"

    def _load_history(self, ctx=None) -> list[dict]:
        if not self._history_path.exists():
            return []
        try:
            items = json.loads(self._history_path.read_text())
            if ctx is not None:
                items = [x for x in items if x.get("dataset_fingerprint") == ctx.fingerprint]
            return items
        except Exception:  # noqa: BLE001
            return []

    def _append_history(self, res: dict):
        entry = dict(
            run_id=res.get("experiment_id") or f"QEXP-{uuid.uuid4().hex[:8].upper()}",
            experiment_id=res.get("experiment_id"),
            started_at=res.get("started_at"),
            finished_at=res.get("finished_at"),
            runtime_seconds=res.get("runtime_seconds"),
            status=res.get("status"),
            dataset_fingerprint=res.get("dataset_fingerprint"),
            dataset_label=res.get("dataset_label"),
            dataset_size=res.get("dataset_size"),
            is_synthetic=res.get("is_synthetic"),
            simulator=res.get("simulator"),
            config=res.get("config"),
            best_model=res.get("best_model"),
            models=res.get("models", []),
            selected_features=res.get("selected_features", []),
            dimensionality_reduction_note=res.get("dimensionality_reduction_note"),
            data=res.get("data"),
            circuit=res.get("circuit"),
            warnings=res.get("warnings", []),
            failed_models=res.get("failed_models", []),
            disclaimer=res.get("disclaimer"),
        )
        items = [x for x in self._load_history() if x.get("dataset_fingerprint") == res.get("dataset_fingerprint")]
        items.insert(0, entry)
        self._history_path.write_text(json.dumps(items[:15]))

    def get_history_item(self, run_id: str, ctx=None) -> dict | None:
        for item in self._load_history(ctx):
            if item.get("run_id") == run_id or item.get("experiment_id") == run_id:
                return item
        return None

    def reset(self):
        with self.lock:
            self._cancelled = True
            if self._proc and self._proc.poll() is None:
                self._proc.kill()
            self.state = self._blank()
            self._path.unlink(missing_ok=True)
            self._history_path.unlink(missing_ok=True)

    def cancel(self, ctx=None) -> dict:
        with self.lock:
            if self.state["status"] == "running":
                self._cancelled = True
                if self._proc and self._proc.poll() is None:
                    self._proc.kill()
                self.state.update(
                    status="cancelled",
                    error="Experiment cancelled by user before completion. No metrics were recorded.",
                    finished_at=datetime.now().isoformat(timespec="seconds"),
                )
        return self.snapshot(ctx)

    def snapshot(self, ctx=None) -> dict:
        with self.lock:
            if self.state["status"] == "idle" and ctx is not None and self._path.exists():
                try:
                    saved = json.loads(self._path.read_text())
                    if saved.get("dataset_fingerprint") == ctx.fingerprint:
                        self.state.update(
                            status="finished",
                            result=saved,
                            started_at=saved.get("started_at"),
                            finished_at=saved.get("finished_at"),
                        )
                except Exception:  # noqa: BLE001
                    pass
            return dict(**self.state, history=self._load_history(ctx), availability=qml.availability(), defaults=qml.DEFAULTS, limits=qml.LIMITS)

    def start(self, ctx, config: dict | None) -> dict:
        av = qml.availability()
        if not av["available"]:
            with self.lock:
                self.state.update(status="unavailable", error=av["reason"], result=None)
            return self.snapshot(ctx)
        with self.lock:
            if self.state["status"] == "running":
                return self.snapshot(ctx)
            self._cancelled = False
            started_at = datetime.now().isoformat(timespec="seconds")
            exp_id = f"QEXP-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4].upper()}"
            self.state.update(status="running", progress=[], result=None, error=None, started_at=started_at, finished_at=None)
        fs = ml_service.feature_sets(ctx)
        tmp = settings.artifacts_path / "tmp"
        tmp.mkdir(exist_ok=True)
        jid = uuid.uuid4().hex[:8]
        job_path, prog, res_path, err = tmp / f"{jid}.job", tmp / f"{jid}.progress", tmp / f"{jid}.result", tmp / f"{jid}.err"
        joblib.dump(dict(Xtr=fs.Xtr, ytr=fs.ytr, Xte=fs.Xte, yte=fs.yte, config=config, progress_path=str(prog), result_path=str(res_path)), job_path)
        fingerprint, label, synth, ds_size = ctx.fingerprint, ctx.stats["label"], ctx.stats["is_synthetic"], int(ctx.stats["n_transactions"])

        def monitor():
            t0 = time.perf_counter()
            try:
                with open(err, "w") as ef:
                    proc = subprocess.Popen([sys.executable, "-W", "ignore", "-m", "app.quantum.worker", str(job_path)], cwd=str(BACKEND), stderr=ef, stdout=subprocess.DEVNULL)
                self._proc = proc
                waited = 0.0
                while proc.poll() is None and waited < TIMEOUT_S:
                    try:
                        proc.wait(timeout=0.7)
                    except subprocess.TimeoutExpired:
                        waited += 0.7
                    if prog.exists():
                        lines = [json.loads(x) for x in prog.read_text().splitlines() if x.strip()]
                        with self.lock:
                            if not self._cancelled:
                                self.state["progress"] = lines
                if self._cancelled:
                    return
                if proc.poll() is None:
                    proc.kill()
                    raise TimeoutError(f"Quantum experiment exceeded {TIMEOUT_S}s and was stopped. Lower qubits, samples or VQC iterations.")
                if not res_path.exists():
                    raise RuntimeError(f"Worker exited with code {proc.returncode} without a result: {err.read_text()[-400:]}")
                res = json.loads(res_path.read_text())
                if res.get("status") == "error":
                    raise RuntimeError(res["error"])
                res.update(
                    experiment_id=exp_id,
                    dataset_fingerprint=fingerprint,
                    started_at=started_at,
                    finished_at=datetime.now().isoformat(timespec="seconds"),
                    runtime_seconds=round(time.perf_counter() - t0, 2),
                    dataset_label=label,
                    dataset_size=ds_size,
                    is_synthetic=synth,
                )
                if prog.exists():
                    res["progress"] = [json.loads(x) for x in prog.read_text().splitlines() if x.strip()]
                with self.lock:
                    self.state.update(status=res["status"], result=res, finished_at=res["finished_at"], progress=res.get("progress", self.state["progress"]))
                if res["status"] == "finished":
                    self._path.write_text(json.dumps(res))
                    self._append_history(res)
            except Exception as e:  # noqa: BLE001 - surfaced to the UI, never crashes the API
                if not self._cancelled:
                    with self.lock:
                        self.state.update(status="error", error=f"{type(e).__name__}: {e}", result=None, finished_at=datetime.now().isoformat(timespec="seconds"))
            finally:
                for p in (job_path, prog, res_path, err):
                    p.unlink(missing_ok=True)

        threading.Thread(target=monitor, daemon=True).start()
        return self.snapshot(ctx)


quantum_service = QuantumService()
