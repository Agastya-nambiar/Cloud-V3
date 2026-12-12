from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from datetime import datetime, timezone
from uuid import uuid4
from pathlib import Path
import sys

# Find the shared Phase 2 package in both the repository and API container.
for _parent in Path(__file__).resolve().parents:
    _candidate = _parent / "phase2"
    if (_candidate / "greenops_scheduler").is_dir():
        sys.path.insert(0, str(_candidate))
        break
else:
    _container_package = Path("/app/phase2")
    if (_container_package / "greenops_scheduler").is_dir():
        sys.path.insert(0, str(_container_package))

from greenops_scheduler.engine import Workload, Slot, schedule, summarize
from app.sci_endpoints import router as sci_router
from app.store import save_deployment, get_deployments, get_deployment
from greenops_scheduler.real_execution import ExecutionRequest, submit_job, list_jobs, sync_job

app = FastAPI(
    title="GreenOps Platform API",
    description="Cloud-native platform for energy-efficient workload scheduling",
    version="2.0.0"
)

app.include_router(sci_router)

class DeploymentRequest(BaseModel):
    application_name: str = Field(min_length=2, max_length=50)
    image: str = Field(min_length=3, max_length=200)
    cpu_cores: float = Field(gt=0, le=4)
    memory_mb: int = Field(gt=0, le=8192)

class WorkloadInput(BaseModel):
    workload_id: str = Field(min_length=1)
    release_slot: int = Field(ge=0)
    duration_slots: int = Field(ge=1)
    deadline_slot: int = Field(ge=1)
    average_power_w: float = Field(gt=0)
    flexible: bool = True

class CarbonSlotInput(BaseModel):
    index: int = Field(ge=0)
    carbon_intensity: float = Field(ge=0)

class ScheduleRequest(BaseModel):
    workloads: list[WorkloadInput] = Field(min_length=1)
    slots: list[CarbonSlotInput] = Field(min_length=1)
    slot_hours: float = Field(default=1.0, gt=0, le=24)
    strategy: str = Field(default="greenops", pattern="^(baseline|greenops)$")

class JobRequest(BaseModel):
    job_id: str = Field(pattern=r"^[a-z0-9]([-a-z0-9]*[a-z0-9])?$", min_length=1, max_length=63)
    workload_id: str = Field(min_length=1, max_length=63)
    image: str = Field(min_length=3, max_length=200)
    command: list[str] = Field(min_length=1, max_length=16)
    estimated_energy_kwh: float = Field(ge=0)
    estimated_carbon_g: float = Field(ge=0)
    deadline_at: str | None = None

@app.get("/")
def home():
    return {
        "project": "GreenOps",
        "message": "GreenOps Platform API is running",
        "version": "2.0.0"
    }

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

@app.get("/api/v1/info")
def platform_info():
    return {
        "platform": "GreenOps",
        "architecture": "Cloud-Native",
        "backend": "FastAPI",
        "scheduling": "Energy and SLA Aware",
        "phase": 2
    }

@app.post("/api/v1/schedule")
def schedule_workloads(request: ScheduleRequest):
    """Run the shared Phase 2 carbon-aware scheduler through the API."""
    try:
        workloads = [Workload(**item.model_dump()) for item in request.workloads]
        slots = [Slot(**item.model_dump()) for item in request.slots]
        rows = schedule(workloads, slots, slot_hours=request.slot_hours,
                        strategy=request.strategy)
        return {
            "strategy": request.strategy,
            "slot_hours": request.slot_hours,
            "summary": summarize(rows),
            "schedule": rows
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.post("/api/v1/deployments", status_code=201)
def create_deployment(request: DeploymentRequest):
    deployment_id = str(uuid4())
    deployment = {
        "deployment_id": deployment_id,
        "application_name": request.application_name,
        "image": request.image,
        "cpu_cores": request.cpu_cores,
        "memory_mb": request.memory_mb,
        "status": "PENDING",
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    save_deployment(deployment)
    return deployment

@app.get("/api/v1/deployments")
def list_deployments():
    deployments = get_deployments()
    return {"total": len(deployments), "deployments": deployments}

@app.get("/api/v1/deployments/{deployment_id}")
def get_deployment(deployment_id: str):
    deployment = get_deployment(deployment_id)
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return deployment

@app.post("/api/v1/jobs", status_code=202)
def create_real_job(request: JobRequest):
    """Submit a real Kubernetes Job and persist its execution metadata."""
    try:
        return submit_job(ExecutionRequest(**request.model_dump()))
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.get("/api/v1/jobs")
def get_real_jobs():
    return {"jobs": list_jobs()}

@app.get("/api/v1/jobs/{job_id}")
def get_real_job(job_id: str):
    job = sync_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job
