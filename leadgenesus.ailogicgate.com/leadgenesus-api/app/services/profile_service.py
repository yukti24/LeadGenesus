import json
from sqlalchemy.orm import Session
from app.config import get_settings
from app.models.job import Job, JobStatus
from app.models.job_profile import JobProfile
from app.models.lead import Lead
from fastapi import HTTPException
import anthropic

settings = get_settings()
client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

PROFILE_SYSTEM_PROMPT = """You are a senior market intelligence analyst. Given a list of
extracted leads and companies, produce a comprehensive market/company profile report.

Return ONLY a valid JSON object (no markdown, no extra text):
{
  "market_overview": "3-4 paragraph overview of this market segment",
  "key_players": [
    {"company": "Company Name", "domain": "domain.com", "role": "Market role/position", "size": "size estimate"}
  ],
  "industry_trends": [
    {"trend": "Trend name", "description": "Brief description", "impact": "high|medium|low"}
  ],
  "decision_maker_insights": {
    "common_titles": ["Title 1", "Title 2"],
    "seniority_breakdown": {"c_suite": 0, "vp": 0, "director": 0, "manager": 0},
    "key_concerns": ["concern 1", "concern 2", "concern 3"]
  },
  "engagement_recommendations": [
    {"recommendation": "Recommendation text", "rationale": "Why this works for this market"}
  ],
  "summary": "One paragraph executive summary"
}"""


class ProfileService:
    def __init__(self, db: Session):
        self.db = db

    def get_or_generate(self, user_id: int, job_id: int) -> JobProfile:
        job = self.db.query(Job).filter(Job.id == job_id, Job.user_id == user_id).first()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if job.status != JobStatus.completed:
            raise HTTPException(status_code=400, detail="Job must be completed to generate profile")

        # Return existing profile if already generated
        existing = self.db.query(JobProfile).filter(JobProfile.job_id == job_id).first()
        if existing:
            return existing

        return self._generate(job)

    def _generate(self, job: Job) -> JobProfile:
        leads = self.db.query(Lead).filter(Lead.job_id == job.id).all()

        leads_summary = [
            {
                "full_name": l.full_name,
                "job_title": l.job_title,
                "seniority_level": l.seniority_level.value if l.seniority_level else None,
                "company_name": l.company_name,
                "company_domain": l.company_domain,
                "company_industry": l.company_industry,
                "company_size": l.company_size,
                "geography": l.geography,
                "enrichment_data": l.enrichment_data,
            }
            for l in leads
        ]

        response = client.messages.create(
            model="claude-sonnet-4-5-20250929",
            max_tokens=8096,
            system=PROFILE_SYSTEM_PROMPT,
            messages=[{
                "role": "user",
                "content": (
                    f"Generate a market profile for:\n"
                    f"Category: {job.category}\n"
                    f"Domain: {job.domain}\n"
                    f"Geography: {job.geography}\n\n"
                    f"Extracted leads data ({len(leads_summary)} leads):\n"
                    f"{json.dumps(leads_summary, indent=2)}"
                )
            }],
        )

        raw = next((b.text for b in response.content if hasattr(b, "text")), "{}")
        raw = raw.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
        try:
            content = json.loads(raw)
        except json.JSONDecodeError:
            start, end = raw.find("{"), raw.rfind("}") + 1
            content = json.loads(raw[start:end]) if start != -1 else {}

        seniority = content.get("decision_maker_insights", {}).get("seniority_breakdown", {})

        profile = JobProfile(
            job_id=job.id,
            market_overview=content.get("market_overview"),
            key_players=content.get("key_players"),
            industry_trends=content.get("industry_trends"),
            decision_maker_insights=content.get("decision_maker_insights"),
            engagement_recommendations=content.get("engagement_recommendations"),
            content_json=content,
        )
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(profile)
        return profile
