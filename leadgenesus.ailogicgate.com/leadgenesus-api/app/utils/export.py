import io
import csv
import pandas as pd
from app.models.lead import Lead
from app.models.job import Job
from app.models.download import FileFormat

LEAD_COLUMNS = [
    "full_name", "first_name", "last_name", "job_title", "seniority_level",
    "company_name", "company_domain", "company_industry", "company_size",
    "email", "phone", "linkedin_url", "geography", "source_url",
    "buying_signals", "inferred_needs", "confidence_score",
]


class ExportService:
    def generate(self, leads: list[Lead], job: Job, fmt: FileFormat) -> tuple:
        rows = [self._lead_to_row(lead) for lead in leads]
        df = pd.DataFrame(rows, columns=LEAD_COLUMNS)
        filename_base = f"leads_{job.id}_{job.category}_{job.geography}".replace(" ", "_").lower()

        if fmt == FileFormat.csv:
            return self._to_csv(df), "text/csv", f"{filename_base}.csv"
        else:
            return self._to_xlsx(df), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"{filename_base}.xlsx"

    def _lead_to_row(self, lead: Lead) -> dict:
        enrichment = lead.enrichment_data or {}
        return {
            "full_name": lead.full_name,
            "first_name": lead.first_name,
            "last_name": lead.last_name,
            "job_title": lead.job_title,
            "seniority_level": lead.seniority_level.value if lead.seniority_level else "",
            "company_name": lead.company_name,
            "company_domain": lead.company_domain,
            "company_industry": lead.company_industry,
            "company_size": lead.company_size,
            "email": lead.email,
            "phone": lead.phone,
            "linkedin_url": lead.linkedin_url,
            "geography": lead.geography,
            "source_url": lead.source_url,
            "buying_signals": "; ".join(enrichment.get("buying_signals", [])),
            "inferred_needs": "; ".join(enrichment.get("inferred_needs", [])),
            "confidence_score": lead.confidence_score,
        }

    def _to_csv(self, df: pd.DataFrame) -> io.StringIO:
        output = io.StringIO()
        df.to_csv(output, index=False)
        output.seek(0)
        return output

    def _to_xlsx(self, df: pd.DataFrame) -> io.BytesIO:
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name="Leads")
            # Auto-fit column widths
            ws = writer.sheets["Leads"]
            for col in ws.columns:
                max_len = max(len(str(cell.value or "")) for cell in col)
                ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 50)
        output.seek(0)
        return output
