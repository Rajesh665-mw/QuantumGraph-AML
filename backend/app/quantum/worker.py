"""Subprocess entry point:  python -m app.quantum.worker <job.joblib>
Runs the quantum experiment in isolation (avoids OpenMP clashes between Aer and scikit-learn, and keeps the API responsive)."""
from __future__ import annotations

import json
import sys
import time
import traceback

import joblib


def main(job_path: str) -> int:
    job = joblib.load(job_path)

    def progress(msg: str):
        with open(job["progress_path"], "a") as f:
            f.write(json.dumps(dict(t=round(time.time(), 1), message=msg)) + "\n")

    try:
        from app.quantum import qml
        res = qml.run_experiment(job["Xtr"], job["ytr"], job["Xte"], job["yte"], job["config"], progress)
        with open(job["result_path"], "w") as f:
            json.dump(res, f)
        return 0
    except Exception as e:  # noqa: BLE001
        with open(job["result_path"], "w") as f:
            json.dump(dict(status="error", error=f"{type(e).__name__}: {e}", trace=traceback.format_exc()[-1500:]), f)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
