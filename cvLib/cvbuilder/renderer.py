"""Build the resume PDF with ReportLab. Every color, size, width and font comes from the LayoutConfig."""

import io
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.platypus.doctemplate import LayoutError as _PageOverflow
from xml.sax.saxutils import escape, quoteattr

from .models import ResumeOverflowError

PAGE_SIZES = {"A4": A4, "LETTER": LETTER}
ALIGN = {"left": TA_LEFT, "center": TA_CENTER, "right": TA_RIGHT, "justify": TA_JUSTIFY}


class _Builder:
    def __init__(self, resume, layout):
        self.resume, self.layout, self.text = resume, layout, layout.text
        self.styles = {name: ParagraphStyle(
            name, fontName=s.font, fontSize=s.size_pt, leading=s.leading_pt, textColor=colors.HexColor(s.color),
            spaceAfter=s.space_after_pt, spaceBefore=s.space_before_pt, leftIndent=s.left_indent_pt,
            alignment=ALIGN[s.align]) for name, s in layout.styles.items()}
        self.sections = {
            "header": self.header, "contact": self.contact, "certifications": self.certifications,
            "core_skills": lambda: self.skill_list("core_skills"), "libraries": lambda: self.skill_list("libraries"),
            "tools_skills": lambda: self.skill_list("tools_skills"),
            "secondary_skills": lambda: self.skill_list("secondary_skills"),
            "profile": self.profile, "education": self.education, "experience": self.experience}

    # -- small helpers --
    def para(self, markup, style):
        return Paragraph(markup, self.styles[style])

    def title(self, key):
        return escape(self.text.titles.get(key, key.replace("_", " ").upper()))

    def label(self, key):
        return escape(self.text.labels.get(key, key))

    def link(self, url, label):
        return f"<a href={quoteattr(url)} color=\"{self.layout.colors['sidebar_link']}\">{self.label(label)}</a>"

    def bullet(self, text):
        return f"{escape(self.text.bullet)} {text}"

    def sidebar_heading(self, key):
        title = self.title(key)
        return self.para(f"<u>{title}</u>" if self.text.underline_sidebar_headings else title, "sidebar_heading")

    def main_heading(self, key):
        marker = escape(self.text.heading_marker)
        accent = self.layout.colors["accent"]
        return self.para(f"<font color='{accent}'>{marker}</font> {self.title(key)}", "main_heading")

    # -- sidebar sections (the text inside the resume is already escaped by the parser) --
    def header(self):
        p, out = self.resume.personal, []
        out.append(self.para(p.name, "sidebar_name"))
        if p.full_name:
            out.append(self.para(f"({p.full_name})", "sidebar_full_name"))
        if p.title:
            out.append(self.para(p.title, "sidebar_title"))
        return out

    def contact(self):
        p, out = self.resume.personal, []
        if p.mobile:
            out.append(self.para(f"<b>{self.label('mobile')}</b><br/>{p.mobile}", "sidebar_item"))
        if p.email:
            out.append(self.para(f"<b>{self.label('email')}</b><br/>{p.email}", "sidebar_item"))
        if p.linkedin:
            out.append(self.para(f"<b>{self.label('linkedin')}</b> {self.link(p.linkedin, 'profile_link')}", "sidebar_item"))
        if p.leetcode:
            out.append(self.para(f"<b>{self.label('leetcode')}</b> {self.link(p.leetcode, 'profile_link')}", "sidebar_item"))
        return [self.sidebar_heading("contact")] + out if out else []

    def skill_list(self, key):
        items = getattr(self.resume, key)
        if not items:
            return []
        return [self.sidebar_heading(key)] + [self.para(self.bullet(i), "sidebar_item") for i in items]

    def certifications(self):
        items = self.resume.certifications
        if not items:
            return []
        out = [self.sidebar_heading("certifications")]
        for cert in items:
            link = f" {self.link(cert.url, 'certificate_link')}" if cert.url else ""
            out.append(self.para(self.bullet(cert.name + link), "sidebar_item"))
        return out

    # -- main sections --
    def profile(self):
        if not self.resume.summary:
            return []
        return [self.main_heading("profile"), self.para(self.resume.summary, "summary")]

    def education(self):
        if not self.resume.education:
            return []
        out = [self.main_heading("education")]
        for e in self.resume.education:
            line = f"<b>{e.degree}</b>" if e.degree else ""
            if e.school:
                line += (" — " if line else "") + e.school
            if e.year:
                line += f" ({e.year})"
            out.append(self.para(line, "education"))
        return out

    def experience(self):
        jobs = self.resume.experience
        if not jobs:
            return []
        out = [self.main_heading("experience")]
        for i, job in enumerate(jobs):
            out.append(self.para(job.position, "job_position"))
            out.append(self.para(" | ".join(x for x in (job.company, job.dates) if x), "job_company"))
            out += [self.para(self.bullet(a), "job_bullet") for a in job.achievements]
            if i < len(jobs) - 1:
                out.append(Spacer(1, self.layout.spacing.between_jobs_in * inch))
        return out

    # -- the page --
    def column(self, names):
        out = []
        for name in names:
            out += self.sections[name]()
        return out

    def main_column(self):
        out = []
        for name in self.layout.main_sections:
            part = self.sections[name]()
            if part and out:
                out.append(Spacer(1, self.layout.spacing.between_main_sections_in * inch))
            out += part
        out.append(Spacer(1, self.layout.spacing.after_main_content_in * inch))
        return out

    def build(self, output):
        L = self.layout
        name = self.resume.personal.name or "Resume"
        plain_name = name.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
        doc = SimpleDocTemplate(
            output, pagesize=PAGE_SIZES[L.page.size],
            leftMargin=L.page.margin_left_in * inch, rightMargin=L.page.margin_right_in * inch,
            topMargin=L.page.margin_top_in * inch, bottomMargin=L.page.margin_bottom_in * inch,
            title=f"{plain_name} - CV", author=plain_name)
        c = L.columns
        table = Table([[self.column(L.sidebar_sections), self.main_column()]],
                      colWidths=[c.sidebar_width_in * inch, c.main_width_in * inch], rowHeights=None)
        sp, mp = c.sidebar_padding_pt, c.main_padding_pt
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor(c.sidebar_background)),
            ("VALIGN", (0, 0), (0, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (0, -1), sp.left), ("RIGHTPADDING", (0, 0), (0, -1), sp.right),
            ("TOPPADDING", (0, 0), (0, -1), sp.top), ("BOTTOMPADDING", (0, 0), (0, -1), sp.bottom),
            ("VALIGN", (1, 0), (1, -1), "TOP"),
            ("LEFTPADDING", (1, 0), (1, -1), mp.left), ("RIGHTPADDING", (1, 0), (1, -1), mp.right),
            ("TOPPADDING", (1, 0), (1, -1), mp.top), ("BOTTOMPADDING", (1, 0), (1, -1), mp.bottom),
            ("GRID", (0, 0), (-1, -1), c.grid_width_pt, colors.HexColor(c.grid_color)),
        ]))
        try:
            doc.build([table])
        except _PageOverflow:
            raise ResumeOverflowError("The resume does not fit on one page. Please shorten it.") from None


def render_pdf(resume, layout):
    """Return the PDF as bytes."""
    buffer = io.BytesIO()
    _Builder(resume, layout).build(buffer)
    return buffer.getvalue()


def render_pdf_file(resume, layout, path):
    """Write the PDF to `path` (only after it was made without error)."""
    Path(path).write_bytes(render_pdf(resume, layout))
