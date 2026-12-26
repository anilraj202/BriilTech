"""cvbuilder: make a resume PDF from details (details.md or a dict) and a JSON layout.

    from cvbuilder import load_layout, parse_details_file, render_pdf
    pdf_bytes = render_pdf(parse_details_file("details.md"), load_layout())

Everything except rendering uses only the standard library. ReportLab (pip install reportlab)
is loaded only when a PDF is made.
"""

from .layout_loader import DEFAULT_LAYOUT_PATH, load_layout
from .models import (CVBuilderError, LayoutConfig, LayoutConfigError, Resume, ResumeDataError,
                     ResumeOverflowError)
from .parser import (parse_details_file, parse_details_text, resume_from_dict, resume_to_dict)

__all__ = ["CVBuilderError", "DEFAULT_LAYOUT_PATH", "LayoutConfig", "LayoutConfigError", "Resume",
           "ResumeDataError", "ResumeOverflowError", "load_layout", "parse_details_file",
           "parse_details_text", "render_pdf", "render_pdf_file", "resume_from_dict", "resume_to_dict"]


def render_pdf(resume, layout):
    """Return the PDF as bytes. Raises ImportError if ReportLab is not installed."""
    from .renderer import render_pdf as render
    return render(resume, layout)


def render_pdf_file(resume, layout, path):
    """Write the PDF to `path`. Raises ImportError if ReportLab is not installed."""
    from .renderer import render_pdf_file as render
    render(resume, layout, path)
