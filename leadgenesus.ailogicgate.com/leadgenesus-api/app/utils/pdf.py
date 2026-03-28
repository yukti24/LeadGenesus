from fpdf import FPDF
from datetime import datetime

# Map common Unicode characters to latin-1 safe equivalents
_UNICODE_MAP = str.maketrans({
    "\u20ac": "EUR",   # €
    "\u2018": "'",     # '
    "\u2019": "'",     # '
    "\u201c": '"',     # "
    "\u201d": '"',     # "
    "\u2013": "-",     # –
    "\u2014": "--",    # —
    "\u2026": "...",   # …
    "\u00a0": " ",     # non-breaking space
    "\u2022": "*",     # bullet •
})


def _safe(text: str) -> str:
    """Replace non-latin-1 characters so fpdf core fonts don't crash."""
    if not text:
        return ""
    text = text.translate(_UNICODE_MAP)
    return text.encode("latin-1", errors="replace").decode("latin-1")


class PdfGenerator:
    PRIMARY = (30, 64, 175)    # Blue
    DARK = (15, 23, 42)        # Near-black
    LIGHT = (248, 250, 252)    # Off-white
    ACCENT = (99, 102, 241)    # Indigo
    GRAY = (100, 116, 139)     # Slate gray

    def generate_pitch(self, content: dict, sender_company: str, sender_name: str, sender_email: str) -> bytes:
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=20)
        pdf.add_page()

        self._cover(pdf, content, sender_company, sender_name, sender_email)
        self._section_executive_summary(pdf, content)
        self._section_market_opportunity(pdf, content)
        self._section_value_proposition(pdf, content)
        self._section_target_profile(pdf, content)
        self._section_approach(pdf, content)
        self._section_cta(pdf, content)
        self._footer_contact(pdf, sender_name, sender_email, sender_company)

        return pdf.output()

    # ------------------------------------------------------------------ helpers
    def _cover(self, pdf: FPDF, content: dict, company: str, name: str, email: str):
        # Blue header band
        pdf.set_fill_color(*self.PRIMARY)
        pdf.rect(0, 0, 210, 50, "F")
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 22)
        pdf.set_xy(15, 12)
        pdf.cell(0, 10, _safe(company), ln=True)
        pdf.set_font("Helvetica", "", 11)
        pdf.set_xy(15, 26)
        pdf.cell(0, 8, _safe(content.get("title", "Business Pitch")), ln=True)

        # Date
        pdf.set_font("Helvetica", "", 9)
        pdf.set_xy(15, 38)
        pdf.set_text_color(200, 210, 255)
        pdf.cell(0, 6, datetime.now().strftime("%B %d, %Y"), ln=True)

        pdf.set_text_color(*self.DARK)
        pdf.ln(12)

    def _section_executive_summary(self, pdf: FPDF, content: dict):
        self._heading(pdf, "Executive Summary")
        self._body(pdf, content.get("executive_summary", ""))
        pdf.ln(4)

    def _section_market_opportunity(self, pdf: FPDF, content: dict):
        mo = content.get("market_opportunity", {})
        if not mo:
            return
        self._heading(pdf, "Market Opportunity")
        self._body(pdf, mo.get("overview", ""))
        if mo.get("size"):
            self._label_value(pdf, "Market Size", mo["size"])
        for trend in mo.get("trends", []):
            self._bullet(pdf, trend)
        pdf.ln(4)

    def _section_value_proposition(self, pdf: FPDF, content: dict):
        vp = content.get("value_proposition", {})
        if not vp:
            return
        self._heading(pdf, "Value Proposition")
        if vp.get("headline"):
            pdf.set_font("Helvetica", "B", 12)
            pdf.set_text_color(*self.ACCENT)
            pdf.set_x(15)
            pdf.multi_cell(180, 7, _safe(vp["headline"]))
            pdf.set_text_color(*self.DARK)
            pdf.ln(2)
        for point in vp.get("points", []):
            self._bullet(pdf, point)
        pdf.ln(4)

    def _section_target_profile(self, pdf: FPDF, content: dict):
        tp = content.get("target_profile", {})
        if not tp:
            return
        self._heading(pdf, "Target Profile")
        self._body(pdf, tp.get("description", ""))
        if tp.get("pain_points"):
            self._sub_heading(pdf, "Key Pain Points")
            for p in tp["pain_points"]:
                self._bullet(pdf, p)
        if tp.get("how_we_solve"):
            self._sub_heading(pdf, "How We Solve It")
            for s in tp["how_we_solve"]:
                self._bullet(pdf, s, color=self.PRIMARY)
        pdf.ln(4)

    def _section_approach(self, pdf: FPDF, content: dict):
        ap = content.get("approach", {})
        if not ap:
            return
        self._heading(pdf, "Our Approach")
        self._body(pdf, ap.get("description", ""))
        for i, step in enumerate(ap.get("steps", []), 1):
            self._numbered_item(pdf, i, step)
        pdf.ln(4)

    def _section_cta(self, pdf: FPDF, content: dict):
        cta = content.get("call_to_action", "")
        closing = content.get("closing", "")
        if not cta:
            return
        # CTA box
        pdf.set_fill_color(*self.LIGHT)
        pdf.set_x(15)
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(*self.PRIMARY)
        pdf.cell(180, 8, _safe("Next Step"), ln=True, fill=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(*self.DARK)
        pdf.set_x(15)
        pdf.multi_cell(180, 6, _safe(cta))
        if closing:
            pdf.ln(3)
            pdf.set_x(15)
            pdf.set_font("Helvetica", "I", 10)
            pdf.set_text_color(*self.GRAY)
            pdf.multi_cell(180, 6, _safe(closing))
        pdf.ln(4)

    def _footer_contact(self, pdf: FPDF, name: str, email: str, company: str):
        pdf.set_fill_color(*self.PRIMARY)
        pdf.set_y(-20)
        pdf.rect(0, pdf.get_y(), 210, 20, "F")
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_x(15)
        pdf.cell(0, 6, _safe(f"{name}  |  {email}  |  {company}"), ln=True)

    # ------------------------------------------------------------------ primitives
    def _heading(self, pdf: FPDF, text: str):
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_text_color(*self.PRIMARY)
        pdf.set_x(15)
        pdf.cell(0, 8, _safe(text), ln=True)
        # Underline
        x, y = pdf.get_x(), pdf.get_y()
        pdf.set_draw_color(*self.PRIMARY)
        pdf.line(15, y, 195, y)
        pdf.ln(4)
        pdf.set_text_color(*self.DARK)

    def _sub_heading(self, pdf: FPDF, text: str):
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(*self.DARK)
        pdf.set_x(15)
        pdf.cell(0, 6, _safe(text), ln=True)
        pdf.ln(1)

    def _body(self, pdf: FPDF, text: str):
        if not text:
            return
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(*self.DARK)
        pdf.set_x(15)
        pdf.multi_cell(180, 6, _safe(text))
        pdf.ln(2)

    def _bullet(self, pdf: FPDF, text: str, color: tuple = None):
        color = color or self.GRAY
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(*color)
        pdf.set_x(18)
        pdf.cell(5, 6, _safe("\u2022"))
        pdf.set_text_color(*self.DARK)
        pdf.multi_cell(172, 6, _safe(text))

    def _numbered_item(self, pdf: FPDF, n: int, text: str):
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(*self.PRIMARY)
        pdf.set_x(18)
        pdf.cell(8, 6, _safe(f"{n}."))
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(*self.DARK)
        pdf.multi_cell(169, 6, _safe(text))

    def _label_value(self, pdf: FPDF, label: str, value: str):
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(*self.DARK)
        pdf.set_x(15)
        pdf.cell(40, 6, _safe(f"{label}:"))
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(140, 6, _safe(value))

