from __future__ import annotations
from sqlalchemy.orm import Session

from ..models import PipelineJob
from . import job_queue, media_worker

SUPPORTED = {"MEDIA_SELECT_OR_GENERATE"}

def run_job(db: Session, job: PipelineJob) -> dict:
    if job.job_type not in SUPPORTED:
        raise RuntimeError(f"Brak wykonawcy dla job_type={job.job_type}")
    try:
        if job.status != "RUNNING":
            job.status = "RUNNING"
            job.attempts += 1
            db.commit()
        if job.job_type == "MEDIA_SELECT_OR_GENERATE":
            result = media_worker.execute_media_job(db, job)
        else:
            raise RuntimeError(f"Nieobsługiwany job_type={job.job_type}")
        job_queue.finish(db, job, result)
        return result
    except Exception as exc:
        job_queue.fail(db, job, str(exc))
        raise
