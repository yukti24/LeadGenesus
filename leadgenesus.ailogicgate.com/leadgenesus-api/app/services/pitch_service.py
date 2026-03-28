import json
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.config import get_settings
from app.models.pitch_document import PitchDocument
from app.models.job import Job, JobStatus
from app.utils.pdf import PdfGenerator
import anthropic

settings = get_settings()
client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

PITCH_SYSTEM_PROMPT = """You are an expert B2B business development consultant who crafts
compelling, professional pitch documents. Your pitches are concise, data-driven, and
tailored to the specific industry and geography.

Return ONLY a valid JSON object with this exact structure (no markdown, no extra text):
{
  "title": "Pitch document title",
  "executive_summary": "2-3 sentence overview of the opportunity",
  "market_opportunity": {
    "overview": "Market landscape description",
    "size": "Estimated market size or growth stats",
    "trends": ["trend 1", "trend 2", "trend 3"]
  },
  "value_proposition": {
    "headline": "Core value statement",
    "points": ["point 1", "point 2", "point 3", "point 4"]
  },
  "target_profile": {
    "description": "Who this pitch is for",
    "pain_points": ["pain 1", "pain 2", "pain 3"],
    "how_we_solve": ["solution 1", "solution 2", "solution 3"]
  },
  "approach": {
    "description": "How you will engage",
    "steps": ["step 1", "step 2", "step 3"]
  },
  "call_to_action": "What you want them to do next",
  "closing": "Professional closing statement"
}"""


class PitchService:
    def __init__(self, db: Session):
        self.db = db

    def generate(
        self,
        user_id: int,
        category: str,
        domain: str,
        geography: str,
        sender_company: str,
        sender_name: str,
        sender_email: str,
        job_id: int | None = None,
    ) -> PitchDocument:
        # Validate job belongs to user if provided
        if job_id:
            job = self.db.query(Job).filter(Job.id == job_id, Job.user_id == user_id).first()
            if not job:
                raise HTTPException(status_code=404, detail="Job not found")

        # Generate pitch content with Claude
        content = self._generate_with_claude(
            category, domain, geography, sender_company, sender_name
        )

        # Generate PDF
        pdf_bytes = PdfGenerator().generate_pitch(content, sender_company, sender_name, sender_email)

        # Save PDF to storage
        import os, hashlib
        storage_path = settings.local_storage_path
        os.makedirs(storage_path, exist_ok=True)
        filename = f"pitch_{user_id}_{hashlib.sha1(f'{category}{domain}{geography}'.encode()).hexdigest()[:8]}.pdf"
        file_path = os.path.join(storage_path, filename)
        with open(file_path, "wb") as f:
            f.write(pdf_bytes)

        doc = PitchDocument(
            user_id=user_id,
            job_id=job_id,
            title=content.get("title", f"{sender_company} — {category} Pitch"),
            category=category,
            domain=domain,
            geography=geography,
            sender_company=sender_company,
            sender_name=sender_name,
            sender_email=sender_email,
            content_json=content,
            file_path=file_path,
            file_size_bytes=len(pdf_bytes),
        )
        self.db.add(doc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def _generate_with_claude(
        self,
        category: str,
        domain: str,
        geography: str,
        sender_company: str,
        sender_name: str,
    ) -> dict:
        response = client.messages.create(
            model="claude-sonnet-4-5-20250929",
            max_tokens=4096,
            system=PITCH_SYSTEM_PROMPT,
            messages=[{
                "role": "user",
                "content": (
                    f"Create a professional B2B pitch document for:\n"
                    f"- Sender Company: {sender_company}\n"
                    f"- Sender Name: {sender_name}\n"
                    f"- Target Category: {category}\n"
                    f"- Target Domain: {domain}\n"
                    f"- Target Geography: {geography}\n\n"
                    "Make it specific, compelling, and data-informed for this market."
                )
            }],
        )
        raw = next((b.text for b in response.content if hasattr(b, "text")), "{}")
        raw = raw.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            start, end = raw.find("{"), raw.rfind("}") + 1
            return json.loads(raw[start:end]) if start != -1 else {}
