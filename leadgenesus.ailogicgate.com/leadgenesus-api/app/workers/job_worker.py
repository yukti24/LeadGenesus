"""
Background thread worker for lead generation jobs.
Each job runs in its own daemon thread with its own DB session.
"""
import threading
from datetime import datetime, timezone
from app.database import SessionLocal
from app.models.job import Job, JobStatus
from app.models.lead import Lead, SeniorityLevel
from app.services.claude_agent import run_lead_generation
from app.services.credit_service import CreditService


def _update_job_status(db, job: Job, status: JobStatus) -> None:
    job.status = status
    if status == JobStatus.crawling and not job.started_at:
        job.started_at = datetime.now(timezone.utc)
    db.commit()


def _safe_seniority(value: str | None) -> SeniorityLevel:
    try:
        return SeniorityLevel(value) if value else SeniorityLevel.unknown
    except ValueError:
        return SeniorityLevel.unknown


def _run_job(job_id: int) -> None:
    """
    Core logic executed inside a background thread.
    Opens its own DB session — never shares the request session.
    """
    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            return

        # Deduct credits upfront
        try:
            CreditService(db).deduct(
                user_id=job.user_id,
                amount=job.credits_cost,
                job_id=job.id,
                description=f"Lead generation: {job.category} · {job.domain} · {job.geography}",
            )
            job.credits_deducted = True
            db.commit()
        except Exception as e:
            job.status = JobStatus.failed
            job.error_message = f"Insufficient credits: {str(e)}"
            db.commit()
            return

        # Progress callback — updates DB as Claude moves through stages
        def on_status(stage: str) -> None:
            stage_map = {
                "crawling": JobStatus.crawling,
                "cleansing": JobStatus.cleansing,
                "enriching": JobStatus.enriching,
            }
            if stage in stage_map:
                _update_job_status(db, job, stage_map[stage])

        _update_job_status(db, job, JobStatus.crawling)
        raw_leads = run_lead_generation(
            category=job.category,
            domain=job.domain,
            geography=job.geography,
            on_status=on_status,
        )

        _update_job_status(db, job, JobStatus.enriching)
        lead_objects = [
            Lead(
                job_id=job.id,
                first_name=raw.get("first_name"),
                last_name=raw.get("last_name"),
                full_name=raw.get("full_name"),
                job_title=raw.get("job_title"),
                seniority_level=_safe_seniority(raw.get("seniority_level")),
                company_name=raw.get("company_name"),
                company_domain=raw.get("company_domain"),
                company_industry=raw.get("company_industry"),
                company_size=raw.get("company_size"),
                email=raw.get("email"),
                phone=raw.get("phone"),
                linkedin_url=raw.get("linkedin_url"),
                source_url=raw.get("source_url"),
                geography=raw.get("geography"),
                enrichment_data=(
                    raw.get("enrichment_data")
                    if isinstance(raw.get("enrichment_data"), dict)
                    else None
                ),
                confidence_score=raw.get("confidence_score"),
            )
            for raw in raw_leads
        ]
        db.bulk_save_objects(lead_objects)

        job.status = JobStatus.completed
        job.total_leads = len(lead_objects)
        job.completed_at = datetime.now(timezone.utc)
        db.commit()

    except Exception as exc:
        try:
            db.query(Job).filter(Job.id == job_id).update({
                "status": JobStatus.failed,
                "error_message": str(exc)[:500],
            })
            db.commit()
        except Exception:
            pass
    finally:
        db.close()


def run_lead_generation_job(job_id: int) -> threading.Thread:
    """Spawn a daemon thread for the job and return it."""
    t = threading.Thread(target=_run_job, args=(job_id,), daemon=True)
    t.start()
    return t
