"""Typed data for a resume (its content) and for a layout (how it looks)."""

from dataclasses import dataclass, field


# ---------- errors ----------

class CVBuilderError(ValueError):
    """Base class. The message is safe to show to a person."""


class LayoutConfigError(CVBuilderError):
    """The layout JSON is missing, unreadable or has a bad value."""


class ResumeDataError(CVBuilderError):
    """The resume details are not usable."""


class ResumeOverflowError(CVBuilderError):
    """The resume does not fit on one page."""


# ---------- resume content ----------

@dataclass
class Personal:
    name: str = ""
    full_name: str = ""
    mobile: str = ""
    email: str = ""
    title: str = ""
    linkedin: str = ""
    leetcode: str = ""


@dataclass
class Certification:
    name: str
    url: str = ""  # only http(s) addresses are kept


@dataclass
class Education:
    degree: str = ""
    school: str = ""
    year: str = ""


@dataclass
class Experience:
    position: str = ""
    company: str = ""
    dates: str = ""
    achievements: list = field(default_factory=list)


@dataclass
class Resume:
    personal: Personal = field(default_factory=Personal)
    summary: str = ""
    core_skills: list = field(default_factory=list)
    libraries: list = field(default_factory=list)
    tools_skills: list = field(default_factory=list)
    secondary_skills: list = field(default_factory=list)
    certifications: list = field(default_factory=list)   # of Certification
    education: list = field(default_factory=list)        # of Education
    experience: list = field(default_factory=list)       # of Experience


# ---------- layout ----------

@dataclass
class Padding:
    left: float
    right: float
    top: float
    bottom: float


@dataclass
class PageConfig:
    size: str
    margin_left_in: float
    margin_right_in: float
    margin_top_in: float
    margin_bottom_in: float


@dataclass
class ColumnsConfig:
    sidebar_width_in: float
    main_width_in: float
    sidebar_background: str
    sidebar_padding_pt: Padding
    main_padding_pt: Padding
    grid_width_pt: float
    grid_color: str


@dataclass
class SpacingConfig:
    between_main_sections_in: float
    between_jobs_in: float
    after_main_content_in: float


@dataclass
class TextConfig:
    bullet: str
    heading_marker: str
    underline_sidebar_headings: bool
    titles: dict
    labels: dict


@dataclass
class StyleConfig:
    font: str
    size_pt: float
    leading_pt: float
    color: str                    # a hex color; palette names are resolved when the layout is loaded
    space_after_pt: float = 0
    space_before_pt: float = 0
    left_indent_pt: float = 0
    align: str = "left"


@dataclass
class LayoutConfig:
    name: str
    page: PageConfig
    columns: ColumnsConfig
    colors: dict
    sidebar_sections: list
    main_sections: list
    spacing: SpacingConfig
    text: TextConfig
    styles: dict                  # style name -> StyleConfig
