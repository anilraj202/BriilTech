"""Read resume details (a details.md file, or a dict from a web form) into a Resume.

Text is tidied (one line, no stray spaces or bullet marks). By default it is also escaped
(& < > "), because ReportLab Paragraphs read their text as markup. Pass escape_markup=False
when you want the plain text back, for example to fill in a form.
"""

import re
from dataclasses import fields
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

from .models import Certification, Education, Experience, Personal, Resume, ResumeDataError

BULLET = re.compile(r"^\s*(?:[-*•+]\s+)")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")
KEY_VALUE = re.compile(r"^\s*(?:[-*•+]\s+)?([A-Za-z][A-Za-z ]*?)\s*:\s*(.*)$")
CERT_WITH_LINK = re.compile(r"^(.*?)\s*[:\-–—]\s*(https?://\S+)$", re.IGNORECASE)

# Section headings people may write -> the section they mean.
SECTION_NAMES = {
    "personal information": "personal", "personal": "personal", "contact": "personal",
    "professional summary": "summary", "summary": "summary", "profile": "summary",
    "core skills": "core_skills", "skills": "core_skills",
    "libraries and frameworks": "libraries", "libraries & frameworks": "libraries", "libraries": "libraries",
    "tools & ci/cd": "tools_skills", "tools and ci/cd": "tools_skills", "tools": "tools_skills",
    "secondary skills": "secondary_skills",
    "certifications": "certifications", "certificates": "certifications",
    "education": "education",
    "experience": "experience", "work experience": "experience", "professional experience": "experience",
}
PERSONAL_KEYS = {"name": "name", "full name": "full_name", "mobile": "mobile", "phone": "mobile",
                 "email": "email", "professional title": "title", "title": "title",
                 "linkedin": "linkedin", "leetcode": "leetcode"}
LIST_SECTIONS = ("core_skills", "libraries", "tools_skills", "secondary_skills", "certifications")
RECORD_KEYS = {"education": ("degree", "school", "year"),
               "experience": ("position", "company", "dates", "achievements")}


def tidy(value):
    """One line of text: stray spaces and a leading bullet mark removed."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ResumeDataError("Every field must be text.")
    return " ".join(BULLET.sub("", value, count=1).split())


def web_address(url):
    """Return the address if it is http(s), else an empty text (no javascript: or file: links)."""
    url = tidy(url)
    return url if urlsplit(url).scheme in ("http", "https") and urlsplit(url).netloc else ""


def split_certification(text):
    """"Name: https://link" -> (Name, link). Text without a web link stays as the name."""
    text = tidy(text)
    found = CERT_WITH_LINK.match(text)
    if found and web_address(found.group(2)):
        return found.group(1).strip() or found.group(2), found.group(2)
    if web_address(text):
        return text, text  # just an address
    return text, ""


# ---------- reading details.md ----------

def _sections(text):
    """Split the text into {section: [lines]}; unknown headings are ignored."""
    sections, current = {}, None
    for line in text.replace("\r\n", "\n").replace("\r", "\n").replace("\ufeff", "").expandtabs(4).split("\n"):
        heading = HEADING.match(line)
        if heading:
            current = SECTION_NAMES.get(heading.group(1).strip().lower())
            if current:
                sections.setdefault(current, [])
        elif current:
            sections[current].append(line)
    return sections


def _bullets(lines):
    items = [tidy(line) for line in lines if BULLET.match(line)]
    return [i for i in items if i]


def _records(lines, kind):
    """Read `- degree: ...` / `- position: ...` entries. A new entry starts at the first key."""
    keys = RECORD_KEYS[kind]
    first, records, record, in_achievements, start_indent = keys[0], [], None, False, 0
    for line in lines:
        found = KEY_VALUE.match(line)
        key = found.group(1).strip().lower() if found else ""
        indent = len(line) - len(line.lstrip())
        # An entry starts at its first key, unless that line is indented deeper than the entry (then it is text).
        starts = key == first and (record is None or indent <= start_indent)
        is_field = starts or (key in keys and key != first and record is not None
                              and not (in_achievements and BULLET.match(line)))
        if is_field:
            if starts:
                record = {k: [] if k == "achievements" else "" for k in keys}
                records.append(record)
                start_indent = indent
            in_achievements = key == "achievements"
            value = tidy(found.group(2))
            if in_achievements and value:
                record["achievements"].append(value)
            elif not in_achievements:
                record[key] = value
        elif record is not None and in_achievements and BULLET.match(line) and tidy(line):
            record["achievements"].append(tidy(line))
    return records


def parse_dict_from_text(text):
    """Turn details.md text into a plain dict (the same shape resume_from_dict() takes)."""
    sections = _sections(text)
    personal = {}
    for line in sections.get("personal", []):
        found = KEY_VALUE.match(line)
        if found and found.group(1).strip().lower() in PERSONAL_KEYS:
            personal[PERSONAL_KEYS[found.group(1).strip().lower()]] = tidy(found.group(2))
    return {
        "personal": personal,
        "summary": " ".join(tidy(line) for line in sections.get("summary", []) if line.strip()),
        **{key: _bullets(sections.get(key, [])) for key in LIST_SECTIONS},
        "education": _records(sections.get("education", []), "education"),
        "experience": _records(sections.get("experience", []), "experience"),
    }


# ---------- building a Resume ----------

def _list(value):
    if value is None:
        return []
    if isinstance(value, str):
        value = value.split("\n")
    if not isinstance(value, list):
        raise ResumeDataError("Lists must be a list of text lines.")
    return [t for t in (tidy(v) for v in value) if t]


def _rows(value, kind):
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(r, dict) for r in value):
        raise ResumeDataError("Education and experience must be lists of entries.")
    rows = []
    for row in value:
        fields = {k: (_list(row.get(k)) if k == "achievements" else tidy(row.get(k))) for k in RECORD_KEYS[kind]}
        if any(fields.values()):
            rows.append(fields)
    return rows


def resume_from_dict(data, escape_markup=True):
    """Build a Resume from a dict shaped like details.md (see parse_dict_from_text)."""
    if not isinstance(data, dict):
        raise ResumeDataError("The resume details must be an object.")
    personal = data.get("personal") or {}
    if not isinstance(personal, dict):
        raise ResumeDataError("Personal information must be an object.")
    esc = (lambda s: escape(s, {'"': "&quot;"})) if escape_markup else (lambda s: s)

    certs = []
    for text in _list(data.get("certifications")):
        name, url = split_certification(text)
        certs.append(Certification(esc(name), esc(url)))
    resume = Resume(
        personal=Personal(**{f.name: tidy(personal.get(f.name)) for f in fields(Personal)}),
        summary=tidy(data.get("summary")),
        certifications=certs,
        education=[Education(**{k: esc(v) for k, v in row.items()}) for row in _rows(data.get("education"), "education")],
        experience=[Experience(position=esc(r["position"]), company=esc(r["company"]), dates=esc(r["dates"]),
                               achievements=[esc(a) for a in r["achievements"]])
                    for r in _rows(data.get("experience"), "experience")],
        **{key: [esc(v) for v in _list(data.get(key))] for key in LIST_SECTIONS if key != "certifications"})
    # Personal links must be web addresses; everything else is plain text.
    p = resume.personal
    p.linkedin, p.leetcode = web_address(p.linkedin), web_address(p.leetcode)
    for key in vars(p):
        setattr(p, key, esc(getattr(p, key)))
    resume.summary = esc(resume.summary)
    return resume


def resume_to_dict(resume):
    """The opposite of resume_from_dict (for filling in a form). Use it on an unescaped Resume."""
    return {
        "personal": dict(vars(resume.personal)),
        "summary": resume.summary,
        "core_skills": list(resume.core_skills), "libraries": list(resume.libraries),
        "tools_skills": list(resume.tools_skills), "secondary_skills": list(resume.secondary_skills),
        "certifications": [f"{c.name}: {c.url}" if c.url else c.name for c in resume.certifications],
        "education": [dict(vars(e)) for e in resume.education],
        "experience": [{**vars(x), "achievements": list(x.achievements)} for x in resume.experience],
    }


def parse_details_text(text, escape_markup=True):
    """Read the text of a details.md file."""
    return resume_from_dict(parse_dict_from_text(text), escape_markup)


def parse_details_file(path, escape_markup=True):
    """Read a details.md file."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise ResumeDataError(f"Details file not found: {path}") from None
    except (OSError, ValueError) as e:
        raise ResumeDataError(f"Could not read {path}: {e}") from None
    return parse_details_text(text, escape_markup)
