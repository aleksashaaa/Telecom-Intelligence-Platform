"""Accept prediction requests and report durable job state."""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Body, Depends, Path, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.app.api.errors import AppError
from backend.app.db.models import core, ml, network
from backend.app.db.session import get_db
from backend.app.schemas.common import JobStatus, PREDICTION_MODEL_IDS, PredictionDomain

router = APIRouter(tags=["prediction jobs"])


class PredictionRequest(BaseModel):
    """Require an explicit batch opt-in or one target."""

    model_config = ConfigDict(extra="forbid")

    batch: bool = Field(default=False, description="Run for all inputs in this domain. Omit the target ID.")
    force: bool = Field(default=False, description="Recompute even if an existing prediction is up to date.")
    model_version_id: Annotated[str, StringConstraints(min_length=1, max_length=50)] | None = Field(
        default=None,
        description="Exact version for this job. Omit to use the Champion.",
    )


class CustomerPredictionRequest(PredictionRequest):
    """Select one customer or request a customer batch."""

    customer_id: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)
        ]
        | None
    ) = Field(default=None, description="Existing customer ID for a single prediction.")


class NetworkPredictionRequest(PredictionRequest):
    """Select one fragment or request a network batch."""

    fragment_id: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
        ]
        | None
    ) = Field(default=None, description="Existing network fragment ID for a single prediction.")


class PredictionJob(BaseModel):
    """Current state of a prediction job."""

    job_id: UUID = Field(description="ID used to retrieve job status.")
    model_version_id: str | None = Field(default=None, description="Requested or resolved model version.")
    status: JobStatus = Field(
        description="Polling can stop on success, partial, or failed."
    )
    run_id: UUID | None = Field(default=None, description="Run ID once the pipeline creates a run.")
    processed: int | None = Field(default=None, description="Completed items, including skipped and failed items.")
    total: int | None = Field(default=None, description="Input count once the run is available.")
    error: str | None = Field(default=None, description="Job-level error message when available.")


SUBMISSION_RESPONSES = {
    202: {
        "description": "The job was saved with status queued.",
        "headers": {
            "Location": {
                "description": "Relative URL of the shared job status endpoint.",
                "schema": {"type": "string"},
            },
        },
    },
    404: {"description": "The target or the requested model version for this domain does not exist."},
}


def enqueue(
    db: Session,
    response: Response,
    domain: PredictionDomain,
    request: PredictionRequest,
    target_id: str | None,
    target_model: type[core.Customer] | type[network.Fragment],
) -> PredictionJob:
    if request.batch == (target_id is not None):
        raise AppError("Specify one target or set batch=true", "invalid_scope", 422)
    if target_id is not None and db.get(target_model, target_id) is None:
        raise AppError("Prediction target not found", "not_found", 404)
    if request.model_version_id is not None:
        version = db.get(ml.ModelVersion, request.model_version_id)
        if version is None or version.model_id != PREDICTION_MODEL_IDS[domain]:
            raise AppError("Model version not found for this domain", "model_version_not_found", 404)
    job_id = uuid4()
    db.execute(
        text("""
            INSERT INTO ml.prediction_jobs (job_id, domain, target_id, force, model_version_id)
            VALUES (:job_id, :domain, :target_id, :force, :model_version_id)
        """),
        {
            "job_id": job_id,
            "domain": domain.value,
            "target_id": target_id,
            "force": request.force,
            "model_version_id": request.model_version_id,
        },
    )
    db.commit()
    response.headers["Location"] = f"/api/v1/prediction-jobs/{job_id}"
    return PredictionJob(job_id=job_id, status=JobStatus.QUEUED, model_version_id=request.model_version_id)


@router.post(
    "/customers/prediction-jobs",
    status_code=202,
    summary="Queue a customer churn prediction",
    responses=SUBMISSION_RESPONSES,
)
def start_customer_job(
    request: Annotated[
        CustomerPredictionRequest,
        Body(openapi_examples={
            "single": {"summary": "One customer", "value": {"customer_id": "0002-ORFBO"}},
            "batch": {"summary": "All customers", "value": {"batch": True}},
        }),
    ],
    response: Response,
    db: Session = Depends(get_db),
) -> PredictionJob:
    """Queue a churn prediction for one customer or all customers.

    Send an existing `customer_id` for a single prediction or `batch: true`
    for all customers. Combining both or omitting both returns 422.
    The response contains the queued job and a `Location` header for polling.
    """
    return enqueue(
        db, response, PredictionDomain.CUSTOMERS, request, request.customer_id, core.Customer
    )


@router.post(
    "/network/prediction-jobs",
    status_code=202,
    summary="Queue a network anomaly prediction",
    responses=SUBMISSION_RESPONSES,
)
def start_network_job(
    request: Annotated[
        NetworkPredictionRequest,
        Body(openapi_examples={
            "single": {
                "summary": "One fragment (replace with an existing ID)",
                "value": {"fragment_id": "existing-fragment-id"},
            },
            "batch": {"summary": "All fragments", "value": {"batch": True}},
        }),
    ],
    response: Response,
    db: Session = Depends(get_db),
) -> PredictionJob:
    """Queue an anomaly prediction for one network fragment or all fragments.

    Send an existing `fragment_id` for a single prediction or `batch: true`
    for all fragments. Combining both or omitting both returns 422.
    The response contains the queued job and a `Location` header for polling.
    """
    return enqueue(
        db, response, PredictionDomain.NETWORK, request, request.fragment_id, network.Fragment
    )


@router.get(
    "/prediction-jobs/{job_id}",
    summary="Read prediction job status",
    response_description="Current job status, run ID, progress, and any job-level error.",
    responses={404: {"description": "The job ID does not exist."}},
)
def get_prediction_job(
    job_id: Annotated[UUID, Path(description="Job UUID returned by either submission endpoint.")],
    db: Session = Depends(get_db),
) -> PredictionJob:
    """Read the status and progress of a customer or network job.

    The run ID and progress counts are null until the pipeline creates a run.
    """
    job = (
        db.execute(
            text("""
            SELECT domain, status, error, model_version_id FROM ml.prediction_jobs
            WHERE job_id = :id
        """),
            {"id": job_id},
        )
        .mappings()
        .one_or_none()
    )
    if job is None:
        raise AppError("Prediction job not found", "not_found", 404)
    models = ml if job["domain"] == PredictionDomain.CUSTOMERS.value else network
    run = db.get(models.PredictionRun, job_id)
    processed = total = None
    if run is not None:
        total = run.total_customers if models is ml else run.total_fragments
        processed = db.scalar(
            select(func.count())
            .select_from(models.PredictionRunItem)
            .where(models.PredictionRunItem.run_id == job_id)
        )
    return PredictionJob(
        job_id=job_id,
        model_version_id=run.model_version_id if run is not None else job["model_version_id"],
        status=job["status"],
        error=job["error"],
        run_id=job_id if run is not None else None,
        processed=processed,
        total=total,
    )
