import json
import anthropic
from typing import Callable
from app.config import get_settings

settings = get_settings()

client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

SYSTEM_PROMPT = """You are an expert B2B lead generation specialist. Your job is to generate realistic,
high-quality business contacts for sales teams based on your knowledge.

Given a target Category, Domain, and Geography, you will:
1. Identify relevant companies in that space
2. Generate realistic key decision-makers for those companies
3. Classify each contact's seniority level
4. Enrich each lead with inferred business needs and buying signals

CRITICAL RULES:
- Generate realistic, plausible contacts based on industry knowledge
- Focus on senior decision-makers (C-Suite, VP, Director, Manager level)
- Include buying signals based on typical company needs in the sector
- Return ONLY the JSON array — no markdown, no explanation text

OUTPUT FORMAT — return a valid JSON array of lead objects:
[
  {
    "first_name": "string or null",
    "last_name": "string or null",
    "full_name": "string",
    "job_title": "string",
    "seniority_level": "c_suite|vp|director|manager|individual_contributor|unknown",
    "company_name": "string",
    "company_domain": "string or null",
    "company_industry": "string",
    "company_size": "1-10|11-50|51-200|201-500|500+ or null",
    "email": "string or null",
    "phone": "string or null",
    "linkedin_url": "string or null",
    "source_url": "string or null",
    "geography": "string",
    "enrichment_data": {
      "buying_signals": ["signal 1", "signal 2"],
      "inferred_needs": ["need 1", "need 2"],
      "company_initiatives": ["initiative 1"],
      "pain_points": ["pain point 1"]
    },
    "confidence_score": 0.0
  }
]"""

BATCH_SIZE = 30  # leads per API call
NUM_BATCHES = 3  # total calls = ~90 leads


def _generate_batch(
    category: str,
    domain: str,
    geography: str,
    batch_num: int,
    existing_companies: list[str],
) -> list[dict]:
    """Generate a single batch of leads, avoiding duplicate companies."""
    exclude_text = ""
    if existing_companies:
        exclude_text = f"\n\nIMPORTANT: Do NOT include these companies (already generated): {', '.join(existing_companies)}"

    user_prompt = f"""Generate B2B leads matching these criteria:
- Category: {category}
- Domain: {domain}
- Geography: {geography}

Generate exactly {BATCH_SIZE} leads from {BATCH_SIZE // 2}-{BATCH_SIZE // 3 * 2} different companies with 1-3 key decision-makers each.
Prioritize C-Suite, VP, and Director level contacts. Include buying signals and business needs.
{exclude_text}
Return the complete list as a JSON array following the exact format specified."""

    response = client.messages.create(
        model="claude-sonnet-4-5-20250929",
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )

    final_text = ""
    for block in response.content:
        if hasattr(block, "text"):
            final_text = block.text
            break

    return _parse_leads(final_text)


def run_lead_generation(
    category: str,
    domain: str,
    geography: str,
    on_status: Callable[[str], None] | None = None,
) -> list[dict]:
    all_leads: list[dict] = []
    known_companies: list[str] = []

    if on_status:
        on_status("crawling")

    # Batch 1
    batch = _generate_batch(category, domain, geography, 1, known_companies)
    all_leads.extend(batch)
    known_companies.extend(set(l.get("company_name", "") for l in batch if l.get("company_name")))

    if on_status:
        on_status("cleansing")

    # Batch 2
    batch = _generate_batch(category, domain, geography, 2, known_companies)
    all_leads.extend(batch)
    known_companies.extend(set(l.get("company_name", "") for l in batch if l.get("company_name")))

    if on_status:
        on_status("enriching")

    # Batch 3
    batch = _generate_batch(category, domain, geography, 3, known_companies)
    all_leads.extend(batch)

    return all_leads


def _parse_leads(raw: str) -> list[dict]:
    """Extract and validate the JSON leads array from Claude's response."""
    raw = raw.strip()

    # Strip markdown code fences (```json or ```)
    if raw.startswith("```"):
        lines = raw.split("\n")
        start = 1
        end = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        raw = "\n".join(lines[start:end]).strip()

    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "leads" in data:
            return data["leads"]
    except json.JSONDecodeError:
        # Try to find JSON array within the text
        start = raw.find("[")
        end = raw.rfind("]") + 1
        if start != -1 and end > start:
            try:
                return json.loads(raw[start:end])
            except json.JSONDecodeError:
                pass

    return []
