"""Lightweight real Kubernetes execution adapter for the t3.small deployment.

Uses the kubectl CLI already present in K3s; no Kubernetes Python client is
required. Energy remains a calibrated estimate, not direct power telemetry.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
import sqlite3
import subprocess
import ssl
import urllib.error
import urllib.request
from pathlib import Path


DB_PATH = Path(os.getenv("GREENOPS_EXECUTION_DB", "/tmp/greenops-executions.db"))


def _db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS jobs (
        job_id TEXT PRIMARY KEY, namespace TEXT NOT NULL, workload_id TEXT NOT NULL,
        status TEXT NOT NULL, created_at TEXT NOT NULL, started_at TEXT,
        finished_at TEXT, deadline_at TEXT, estimated_energy_kwh REAL NOT NULL,
        estimated_carbon_g REAL NOT NULL, reason TEXT NOT NULL)""")
    db.commit()
    return db


def _now():
    return datetime.now(timezone.utc)


def _in_cluster_request(method: str, path: str, payload=None):
    host = os.getenv("KUBERNETES_SERVICE_HOST")
    if not host:
        return None
    token = Path("/var/run/secrets/kubernetes.io/serviceaccount/token").read_text().strip()
    context = ssl.create_default_context(
        cafile="/var/run/secrets/kubernetes.io/serviceaccount/ca.crt"
    )
    request = urllib.request.Request(
        f"https://{host}:443{path}",
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(request, context=context, timeout=15) as response:
            raw = response.read()
            return json.loads(raw.decode()) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        raise RuntimeError(f"Kubernetes API error {exc.code}: {detail}") from exc


@dataclass(frozen=True)
class ExecutionRequest:
    job_id: str
    workload_id: str
    image: str
    command: list[str]
    estimated_energy_kwh: float
    estimated_carbon_g: float
    deadline_at: str | None = None
    namespace: str = "greenops"


def submit_job(request: ExecutionRequest) -> dict:
    """Submit one actual Kubernetes Job and persist its admission decision."""
    now = _now().isoformat()
    with _db() as db:
        if db.execute("SELECT 1 FROM jobs WHERE job_id = ?", (request.job_id,)).fetchone():
            raise ValueError(f"job already exists: {request.job_id}")
        job = {
            "apiVersion": "batch/v1", "kind": "Job",
            "metadata": {"name": request.job_id, "namespace": request.namespace,
                         "labels": {"app": "greenops-job", "workload-id": request.workload_id}},
            "spec": {"backoffLimit": 1, "ttlSecondsAfterFinished": 86400,
                     "template": {"metadata": {"labels": {"app": "greenops-job"}},
                                  "spec": {"restartPolicy": "Never", "containers": [{
                                      "name": "workload", "image": request.image,
                                      "command": request.command,
                                      "resources": {"requests": {"cpu": "50m", "memory": "64Mi"},
                                                     "limits": {"cpu": "250m", "memory": "256Mi"}}
                                  }]}}}}
        try:
            if os.getenv("KUBERNETES_SERVICE_HOST"):
                _in_cluster_request("POST", f"/apis/batch/v1/namespaces/{request.namespace}/jobs", job)
            else:
                subprocess.run(["kubectl", "apply", "-f", "-"], input=json.dumps(job),
                               text=True, capture_output=True, check=True)
        except FileNotFoundError as exc:
            raise RuntimeError("kubectl is unavailable; real execution requires K3s") from exc
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(exc.stderr.strip() or "kubectl rejected the Job") from exc
        db.execute("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (request.job_id, request.namespace, request.workload_id, "SUBMITTED", now,
                    None, None, request.deadline_at, request.estimated_energy_kwh,
                    request.estimated_carbon_g, "admitted by carbon budget"))
        db.commit()
    return get_job(request.job_id)


def get_job(job_id: str):
    with _db() as db:
        row = db.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        return dict(row) if row else None


def list_jobs():
    with _db() as db:
        return [dict(row) for row in db.execute("SELECT * FROM jobs ORDER BY created_at DESC")]


def sync_job(job_id: str):
    record = get_job(job_id)
    if not record:
        return None
    try:
        if os.getenv("KUBERNETES_SERVICE_HOST"):
            body = _in_cluster_request("GET", f"/apis/batch/v1/namespaces/{record['namespace']}/jobs/{job_id}")
        else:
            result = subprocess.run(["kubectl", "get", "job", job_id, "-n", record["namespace"],
                                    "-o", "json"], text=True, capture_output=True, check=True)
            body = json.loads(result.stdout)
        spec = body.get("status", {})
        if spec.get("completionTime"):
            status, finished = "SUCCEEDED", spec["completionTime"]
        elif spec.get("failed", 0) > 0:
            status, finished = "FAILED", _now().isoformat()
        elif spec.get("startTime"):
            status, finished = "RUNNING", None
        else:
            status, finished = "SUBMITTED", None
        with _db() as db:
            db.execute("UPDATE jobs SET status=?, started_at=?, finished_at=? WHERE job_id=?",
                       (status, spec.get("startTime"), finished, job_id))
            db.commit()
    except (FileNotFoundError, subprocess.CalledProcessError, json.JSONDecodeError):
        pass
    return get_job(job_id)
