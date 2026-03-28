import json
import time
from fastapi import HTTPException
from fastapi.responses import StreamingResponse, FileResponse
from sqlalchemy.orm import Session
from app.models.job import Job, JobStatus
from app.models.lead import Lead
from app.models.user import User
from app.models.download import Download, FileFormat
from app.schemas.job import CreateJobRequest, JobResponse, JobListResponse
from app.schemas.lead import LeadPreviewResponse
from app.services.credit_service import CreditService
from app.utils.export import ExportService

CREDITS_PER_JOB = 50
PREVIEW_LIMIT = 5


class JobService:
    def __init__(self, db: Session):
        self.db = db

    def create_job(self, user: User, payload: CreateJobRequest) -> Job:
        # Check credits
        CreditService(self.db).get_balance(user.id)  # raises if not found

        job = Job(
            user_id=user.id,
            title=payload.title or f"{payload.category} · {payload.domain} · {payload.geography}",
            category=payload.category,
            domain=payload.domain,
            geography=payload.geography,
            status=JobStatus.queued,
            credits_cost=CREDITS_PER_JOB,
        )
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)

        # Dispatch background thread
        from app.workers.job_worker import run_lead_generation_job
        run_lead_generation_job(job.id)

        return job

    def retry_job(self, user_id: int, job_id: int) -> Job:
        job = self.get_job(user_id, job_id)
        if job.status not in (JobStatus.failed,):
            raise HTTPException(
                status_code=400,
                detail=f"Only failed jobs can be retried (current status: {job.status})"
            )

        # Reset state for re-run (don't re-deduct credits if already deducted)
        job.status = JobStatus.queued
        job.error_message = None
        job.total_leads = None
        job.started_at = None
        job.completed_at = None
        self.db.commit()
        self.db.refresh(job)

        from app.workers.job_worker import run_lead_generation_job
        run_lead_generation_job(job.id)

        return job

    def list_jobs(self, user_id: int, page: int, page_size: int) -> JobListResponse:
        query = (
            self.db.query(Job)
            .filter(Job.user_id == user_id)
            .order_by(Job.created_at.desc())
        )
        total = query.count()
        items = query.offset((page - 1) * page_size).limit(page_size).all()
        return JobListResponse(items=items, total=total, page=page, page_size=page_size)

    def get_job(self, user_id: int, job_id: int) -> Job:
        job = self.db.query(Job).filter(Job.id == job_id, Job.user_id == user_id).first()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        return job

    def preview_leads(self, user_id: int, job_id: int, page: int = 1, page_size: int = 20) -> LeadPreviewResponse:
        job = self.get_job(user_id, job_id)
        if job.status != JobStatus.completed:
            raise HTTPException(status_code=400, detail="Job is not completed yet")

        total = self.db.query(Lead).filter(Lead.job_id == job_id).count()
        items = (
            self.db.query(Lead)
            .filter(Lead.job_id == job_id)
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return LeadPreviewResponse(items=items, total=total, preview_count=len(items))

    def download_leads(self, user: User, job_id: int, file_format: str) -> StreamingResponse:
        job = self.get_job(user.id, job_id)
        if job.status != JobStatus.completed:
            raise HTTPException(status_code=400, detail="Job is not completed yet")

        leads = self.db.query(Lead).filter(Lead.job_id == job_id).all()
        export = ExportService()
        fmt = FileFormat.csv if file_format == "csv" else FileFormat.xlsx

        stream, media_type, filename = export.generate(leads, job, fmt)

        # Log download
        self.db.add(Download(job_id=job_id, user_id=user.id, file_format=fmt))
        self.db.commit()

        return StreamingResponse(
            stream,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    def stream_status(self, user_id: int, job_id: int) -> StreamingResponse:
        def event_generator():
            while True:
                db_job = self.db.query(Job).filter(Job.id == job_id, Job.user_id == user_id).first()
                if not db_job:
                    yield f"data: {json.dumps({'error': 'Job not found'})}\n\n"
                    break
                data = {"status": db_job.status, "total_leads": db_job.total_leads}
                yield f"data: {json.dumps(data)}\n\n"
                if db_job.status in (JobStatus.completed, JobStatus.failed):
                    break
                self.db.expire(db_job)
                time.sleep(2)

        return StreamingResponse(event_generator(), media_type="text/event-stream")
