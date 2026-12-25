"""Dispatch persisted jobs to Celery and run the existing prediction pipelines."""

import logging
import os
import time
from argparse import Namespace
from uuid import UUID

from celery import Celery
from sqlalchemy import func, select, text, update

from backend.app.db.models import ml, network
from backend.app.db.session import SessionLocal

logger = logging.getLogger(__name__)
app = Celery("prediction_worker", broker=os.getenv("REDIS_URL", "redis://redis:6379/0"))
app.conf.update(
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_time_limit=7200,
    worker_prefetch_multiplier=1,
    broker_transport_options={"visibility_timeout": 10800, "socket_connect_timeout": 5,
                              "socket_timeout": 5},
)
TASK_NAME = "prediction.execute"


def try_job_lock(db, job_id):
    return db.scalar(
        text("SELECT pg_try_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"prediction-job:{job_id}"},
    )


def run_pipeline(job_id, job):
    args = Namespace(database_url=None, from_mlflow=False, retry_run=None, limit=None,
                     chunk_size=1000, force=job["force"], triggered_by="api")
    if job["domain"] == "customers":
        from ml.customers import batch_predict

        args.customer_id = job["target_id"]
    else:
        from ml.network import batch_predict

        args.fragment_id = job["target_id"]
        args.input = batch_predict.DEFAULT_INPUT
        args.artifact_dir = batch_predict.ARTIFACT_DIR
    batch_predict.run(args, job_id=job_id, model_version_id=job["model_version_id"])


@app.task(name=TASK_NAME)
def execute_prediction(job_id: str):
    job_id = UUID(job_id)
    with SessionLocal.begin() as lock_db:
        if not try_job_lock(lock_db, job_id):
            return
        with SessionLocal.begin() as db:
            job = db.execute(
                text("""
                    UPDATE ml.prediction_jobs SET status = 'running'
                    WHERE job_id = :id AND status IN ('queued', 'running')
                    RETURNING domain, target_id, force, model_version_id
                """),
                {"id": job_id},
            ).mappings().one_or_none()
            if job is None:
                return
            models = ml if job["domain"] == "customers" else network
            existing_status = db.scalar(
                select(models.PredictionRun.status)
                .where(models.PredictionRun.run_id == job_id)
            )

        error = None
        if existing_status is None:
            try:
                run_pipeline(job_id, job)
            except Exception:
                logger.exception("Prediction job %s failed", job_id)
                error = "Prediction failed. See worker logs."
        elif existing_status == "running":
            error = "Prediction was interrupted. Start a new job to continue."

        with SessionLocal.begin() as db:
            run = db.get(models.PredictionRun, job_id)
            if run is not None and run.status == "running":
                counts = dict(db.execute(
                    select(models.PredictionRunItem.status, func.count())
                    .where(models.PredictionRunItem.run_id == job_id)
                    .group_by(models.PredictionRunItem.status)
                ).all())
                db.execute(
                    update(models.PredictionRun)
                    .where(models.PredictionRun.run_id == job_id)
                    .values(status="failed", finished_at=func.now(), notes=error,
                            processed=counts.get("success", 0), skipped=counts.get("skipped", 0),
                            failed=counts.get("failed", 0))
                )
                status = "failed"
            elif run is not None:
                status = run.status
            else:
                status = "failed"
                error = error or "No prediction inputs were available."
            db.execute(
                text("UPDATE ml.prediction_jobs SET status = :status, error = :error WHERE job_id = :id"),
                {"id": job_id, "status": status, "error": error},
            )


def dispatch_jobs():
    """Reserve due messages before publishing so failures can be retried."""

    with SessionLocal.begin() as db:
        job_ids = db.scalars(text("""
            SELECT job_id FROM ml.prediction_jobs
            WHERE status IN ('queued', 'running') AND dispatch_after <= now()
            ORDER BY dispatch_after LIMIT 20 FOR UPDATE SKIP LOCKED
        """)).all()
        ready = []
        for job_id in job_ids:
            if try_job_lock(db, job_id):
                ready.append(job_id)
            db.execute(
                text("""
                    UPDATE ml.prediction_jobs SET dispatch_after = now() + interval '5 minutes'
                    WHERE job_id = :id
                """),
                {"id": job_id},
            )
    for job_id in ready:
        try:
            app.send_task(TASK_NAME, args=[str(job_id)], task_id=str(job_id),
                          retry=False, expires=300)
        except Exception:
            logger.exception("Unable to publish prediction job %s", job_id)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            dispatch_jobs()
        except Exception:
            logger.exception("Prediction dispatch failed")
        time.sleep(2)
