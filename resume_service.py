"""Resume builder for the web page: checks form details and makes the PDF.

It uses cvLib/generate_resume.py exactly as it is (nothing in cvLib is changed).
The PDF part needs reportlab (pip install -r cvLib/requirements.txt); it is loaded only when used.
"""

import importlib
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

CVLIB = Path(__file__).resolve().parent / "cvLib"


# ---------- details that come from a web form ----------

MAX_TEXT = 2000        # characters in one line of text
MAX_SUMMARY = 4000
MAX_LIST = 40          # items in one list
MAX_JOBS = 20
MAX_SCHOOLS = 10

PERSONAL_FIELDS = ('name', 'full_name', 'mobile', 'email', 'title', 'linkedin', 'leetcode')
LIST_FIELDS = ('core_skills', 'libraries', 'tools_skills', 'secondary_skills', 'certifications')


class DetailsError(ValueError):
    """The details are not usable. The message is safe to show to the person."""


def _text(value, limit=MAX_TEXT):
    if value is None:
        return ''
    if not isinstance(value, str):
        raise DetailsError("Every field must be text.")
    value = ' '.join(value.split())  # one line, no stray spaces
    if len(value) > limit:
        raise DetailsError(f"A field is longer than {limit} characters.")
    return value


def _lines(value, limit=MAX_LIST):
    if value is None:
        return []
    if isinstance(value, str):
        value = value.split('\n')
    if not isinstance(value, list):
        raise DetailsError("Lists must be a list of text lines.")
    items = [_text(v) for v in value]
    items = [v for v in items if v]
    if len(items) > limit:
        raise DetailsError(f"A list has more than {limit} items.")
    return items


def _records(value, keys, limit):
    if value is None:
        return []
    if not isinstance(value, list):
        raise DetailsError("Education and experience must be lists.")
    out = []
    for row in value:
        if not isinstance(row, dict):
            raise DetailsError("Education and experience rows must be objects.")
        rec = {k: (_lines(row.get(k)) if k == 'achievements' else _text(row.get(k))) for k in keys}
        if any(rec.values()):  # skip rows left empty in the form
            out.append(rec)
    if len(out) > limit:
        raise DetailsError(f"There are more than {limit} entries in a section.")
    return out


def clean_details(data):
    """Check details from a form and return them in the shape generate_resume.py expects."""
    if not isinstance(data, dict):
        raise DetailsError("The details must be an object.")
    personal = data.get('personal') or {}
    if not isinstance(personal, dict):
        raise DetailsError("Personal information must be an object.")
    details = {
        'personal': {k: _text(personal.get(k)) for k in PERSONAL_FIELDS},
        'summary': _text(data.get('summary'), MAX_SUMMARY),
        'education': _records(data.get('education'), ('degree', 'school', 'year'), MAX_SCHOOLS),
        'experience': _records(data.get('experience'), ('position', 'company', 'dates', 'achievements'), MAX_JOBS),
    }
    for key in LIST_FIELDS:
        details[key] = _lines(data.get(key))
    if not details['personal']['name']:
        raise DetailsError("Please enter your name.")
    return details


def _safe(value):
    """generate_resume.py puts text into markup, so escape what a person typed."""
    if isinstance(value, str):
        return escape(value, {'"': "&quot;"})
    if isinstance(value, list):
        return [_safe(v) for v in value]
    if isinstance(value, dict):
        return {k: _safe(v) for k, v in value.items()}
    return value


def _web_address(url):
    return url if urlsplit(url).scheme in ("http", "https") else ""  # no javascript: or file: links


def _certificate(text):
    """generate_resume.py reads "Name: https://link"; anything else that looks like it is made plain text."""
    if ":" in text and "http" in text:
        name, _, url = text.partition(": ")
        if url and _web_address(url.replace("&amp;", "&")) and ":" not in name:
            return text
        return text.replace(":", " -")  # no colon, so it is shown as plain text
    return text


def _generator():
    """Load cvLib/generate_resume.py as it is. Raises ImportError if reportlab is missing."""
    if str(CVLIB) not in sys.path:
        sys.path.append(str(CVLIB))
    return importlib.import_module("generate_resume")


def parse_markdown_text(text):
    """Turn the text of a details.md file into form values."""
    generator = _generator()
    handle, name = tempfile.mkstemp(suffix=".md")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            f.write(text.replace("\r\n", "\n"))
        return generator.parse_markdown_details(name)
    finally:
        os.remove(name)


def generate_resume_pdf(details):
    """Return the resume as PDF bytes. `details` must come from clean_details()."""
    generator = _generator()
    from reportlab.platypus.doctemplate import LayoutError
    details = _safe(details)
    for key in ("linkedin", "leetcode"):
        details["personal"][key] = _web_address(details["personal"][key].replace("&amp;", "&")).replace("&", "&amp;")
    details["certifications"] = [_certificate(c) for c in details["certifications"]]
    handle, name = tempfile.mkstemp(suffix=".pdf")
    os.close(handle)
    try:
        generator.generate_modern_pdf(details, name)
        return Path(name).read_bytes()
    except LayoutError:
        raise DetailsError("The resume does not fit on one page. Please shorten it.") from None
    finally:
        os.remove(name)
