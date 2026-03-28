import smtplib
import re
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.models.email_campaign import EmailCampaign, CampaignStatus
from app.models.job import Job, JobStatus
from app.models.lead import Lead

# Supported placeholders
PLACEHOLDER_PATTERN = re.compile(r"\{(first_name|last_name|full_name|company_name|job_title)\}")


class EmailService:
    def __init__(self, db: Session):
        self.db = db

    def create_campaign(
        self,
        user_id: int,
        job_id: int,
        name: str,
        subject: str,
        body_template: str,
        from_name: str,
        from_email: str,
    ) -> EmailCampaign:
        job = self.db.query(Job).filter(Job.id == job_id, Job.user_id == user_id).first()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if job.status != JobStatus.completed:
            raise HTTPException(status_code=400, detail="Job must be completed to create a campaign")

        total = self.db.query(Lead).filter(Lead.job_id == job_id, Lead.email.isnot(None)).count()

        campaign = EmailCampaign(
            user_id=user_id,
            job_id=job_id,
            name=name,
            subject=subject,
            body_template=body_template,
            from_name=from_name,
            from_email=from_email,
            total_recipients=total,
        )
        self.db.add(campaign)
        self.db.commit()
        self.db.refresh(campaign)
        return campaign

    def send_campaign(self, user_id: int, campaign_id: int) -> EmailCampaign:
        campaign = self.db.query(EmailCampaign).filter(
            EmailCampaign.id == campaign_id,
            EmailCampaign.user_id == user_id,
        ).first()
        if not campaign:
            raise HTTPException(status_code=404, detail="Campaign not found")
        if campaign.status not in (CampaignStatus.draft, CampaignStatus.failed):
            raise HTTPException(
                status_code=400,
                detail=f"Campaign cannot be sent in '{campaign.status}' status"
            )

        leads = (
            self.db.query(Lead)
            .filter(Lead.job_id == campaign.job_id, Lead.email.isnot(None))
            .all()
        )
        if not leads:
            raise HTTPException(status_code=400, detail="No leads with email addresses found for this job")

        campaign.status = CampaignStatus.sending
        campaign.started_at = datetime.now(timezone.utc)
        campaign.total_recipients = len(leads)
        self.db.commit()

        # Dispatch background thread
        from app.workers.email_worker import send_campaign_task
        send_campaign_task(campaign_id)

        self.db.refresh(campaign)
        return campaign

    def get_campaign(self, user_id: int, campaign_id: int) -> EmailCampaign:
        campaign = self.db.query(EmailCampaign).filter(
            EmailCampaign.id == campaign_id,
            EmailCampaign.user_id == user_id,
        ).first()
        if not campaign:
            raise HTTPException(status_code=404, detail="Campaign not found")
        return campaign

    def list_campaigns(self, user_id: int, page: int, page_size: int) -> dict:
        query = (
            self.db.query(EmailCampaign)
            .filter(EmailCampaign.user_id == user_id)
            .order_by(EmailCampaign.created_at.desc())
        )
        total = query.count()
        items = query.offset((page - 1) * page_size).limit(page_size).all()
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    @staticmethod
    def merge(template: str, lead: Lead) -> str:
        replacements = {
            "first_name": lead.first_name or lead.full_name or "there",
            "last_name": lead.last_name or "",
            "full_name": lead.full_name or lead.first_name or "there",
            "company_name": lead.company_name or "your company",
            "job_title": lead.job_title or "your role",
        }
        return PLACEHOLDER_PATTERN.sub(lambda m: replacements.get(m.group(1), m.group(0)), template)

    @staticmethod
    def send_smtp(
        to_email: str,
        to_name: str,
        subject: str,
        body: str,
        from_name: str,
        from_email: str,
        smtp_cfg=None,  # UserSmtpConfig | None
    ) -> None:
        """
        Send via per-user SMTP config if available, else fall back to global .env settings.
        """
        if smtp_cfg:
            host = smtp_cfg.smtp_host
            port = smtp_cfg.smtp_port
            user = smtp_cfg.smtp_user
            password = smtp_cfg.smtp_password
            use_tls = smtp_cfg.smtp_tls
        else:
            from app.config import get_settings
            s = get_settings()
            host = s.smtp_host
            port = s.smtp_port
            user = s.smtp_user
            password = s.smtp_password
            use_tls = s.smtp_use_tls

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{from_name} <{from_email}>"
        msg["To"] = f"{to_name} <{to_email}>"
        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP(host, port) as server:
            if use_tls:
                server.starttls()
            if user:
                server.login(user, password)
            server.sendmail(from_email, to_email, msg.as_string())
