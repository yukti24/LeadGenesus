"""
Background thread worker for email campaign delivery.
Each campaign send runs in its own daemon thread with its own DB session.
"""
import threading
from datetime import datetime, timezone
from app.database import SessionLocal
from app.models.email_campaign import EmailCampaign, EmailLog, CampaignStatus, EmailLogStatus
from app.models.lead import Lead
from app.models.user_smtp import UserSmtpConfig
from app.services.email_service import EmailService


def _run_campaign(campaign_id: int) -> None:
    """
    Core delivery logic executed inside a background thread.
    Opens its own DB session — never shares the request session.
    """
    db = SessionLocal()
    try:
        campaign = db.query(EmailCampaign).filter(EmailCampaign.id == campaign_id).first()
        if not campaign:
            return

        # Load per-user SMTP config
        smtp_cfg = db.query(UserSmtpConfig).filter(
            UserSmtpConfig.user_id == campaign.user_id
        ).first()

        leads = (
            db.query(Lead)
            .filter(Lead.job_id == campaign.job_id, Lead.email.isnot(None))
            .all()
        )

        sent = 0
        failed = 0

        for lead in leads:
            log = EmailLog(
                campaign_id=campaign.id,
                lead_id=lead.id,
                email_address=lead.email,
            )
            db.add(log)
            db.flush()

            try:
                body = EmailService.merge(campaign.body_template, lead)
                subject = EmailService.merge(campaign.subject, lead)
                log.personalized_subject = subject

                EmailService.send_smtp(
                    to_email=lead.email,
                    to_name=lead.full_name or lead.first_name or "",
                    subject=subject,
                    body=body,
                    from_name=campaign.from_name,
                    from_email=campaign.from_email,
                    smtp_cfg=smtp_cfg,
                )
                log.status = EmailLogStatus.sent
                log.sent_at = datetime.now(timezone.utc)
                sent += 1
            except Exception as e:
                log.status = EmailLogStatus.failed
                log.error_message = str(e)[:500]
                failed += 1

            db.commit()

        campaign.status = CampaignStatus.completed
        campaign.sent_count = sent
        campaign.failed_count = failed
        campaign.completed_at = datetime.now(timezone.utc)
        db.commit()

    except Exception as exc:
        try:
            db.query(EmailCampaign).filter(EmailCampaign.id == campaign_id).update({
                "status": CampaignStatus.failed,
            })
            db.commit()
        except Exception:
            pass
    finally:
        db.close()


def send_campaign_task(campaign_id: int) -> threading.Thread:
    """Spawn a daemon thread to deliver the campaign and return it."""
    t = threading.Thread(target=_run_campaign, args=(campaign_id,), daemon=True)
    t.start()
    return t
