"""Load a layout JSON file, fill gaps from the bundled default, and check every value."""

import json
import re
from pathlib import Path

from .models import (ColumnsConfig, LayoutConfig, LayoutConfigError, PageConfig, Padding,
                     SpacingConfig, StyleConfig, TextConfig)

LAYOUTS_DIR = Path(__file__).resolve().parent.parent / "layouts"
DEFAULT_LAYOUT_PATH = LAYOUTS_DIR / "modern_two_column.json"

HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
PAGE_SIZES = ("A4", "LETTER")
ALIGNMENTS = ("left", "center", "right", "justify")
# The fonts every PDF reader has, so nothing needs to be embedded.
FONTS = tuple(f"{family}{style}" for family, styles in (
    ("Helvetica", ("", "-Bold", "-Oblique", "-BoldOblique")),
    ("Times", ("-Roman", "-Bold", "-Italic", "-BoldItalic")),
    ("Courier", ("", "-Bold", "-Oblique", "-BoldOblique"))) for style in styles)
SIDEBAR_SECTIONS = ("header", "contact", "core_skills", "libraries", "tools_skills",
                    "secondary_skills", "certifications")
MAIN_SECTIONS = ("profile", "education", "experience")
STYLE_NAMES = ("sidebar_name", "sidebar_full_name", "sidebar_title", "sidebar_heading", "sidebar_item",
               "main_heading", "summary", "job_position", "job_company", "job_bullet", "education")
PALETTE_NAMES = ("accent", "text", "sidebar_text", "sidebar_muted", "sidebar_link")


def _merge(base, over, where=""):
    """Put the values of `over` on top of `base`. Dicts merge key by key; anything else is replaced."""
    if not isinstance(over, dict):
        raise LayoutConfigError(f"'{where or 'layout'}' must be an object.")
    out = dict(base)
    for key, value in over.items():
        if isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value, f"{where}.{key}" if where else key)
        else:
            out[key] = value
    return out


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise LayoutConfigError(f"Layout file not found: {path}") from None
    except (OSError, ValueError) as e:  # ValueError covers bad JSON and bad encoding
        raise LayoutConfigError(f"Could not read layout file {path}: {e}") from None


def _number(value, where, minimum=0, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise LayoutConfigError(f"'{where}' must be a number.")
    if value < minimum or (maximum is not None and value > maximum):
        raise LayoutConfigError(f"'{where}' must be at least {minimum}" +
                                (f" and at most {maximum}." if maximum is not None else "."))
    return value


def _color(value, where):
    if not isinstance(value, str) or not HEX_COLOR.match(value):
        raise LayoutConfigError(f"'{where}' must be a hex color such as #667eea (got {value!r}).")
    return value


def _choice(value, where, options):
    if value not in options:
        raise LayoutConfigError(f"'{where}' must be one of: {', '.join(options)} (got {value!r}).")
    return value


def _text(value, where):
    if not isinstance(value, str):
        raise LayoutConfigError(f"'{where}' must be text.")
    return value


def _section(data, key):
    value = data.get(key)
    if not isinstance(value, dict):
        raise LayoutConfigError(f"'{key}' must be an object.")
    return value


def _padding(data, where):
    if not isinstance(data, dict):
        raise LayoutConfigError(f"'{where}' must be an object.")
    return Padding(*(_number(data.get(side), f"{where}.{side}") for side in ("left", "right", "top", "bottom")))


def _section_list(value, where, allowed):
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise LayoutConfigError(f"'{where}' must be a list of section names.")
    unknown = [v for v in value if v not in allowed]
    if unknown:
        raise LayoutConfigError(f"'{where}' has unknown sections {unknown}. Known: {', '.join(allowed)}.")
    if len(set(value)) != len(value):
        raise LayoutConfigError(f"'{where}' lists a section twice.")
    return list(value)


def _style(data, where, palette):
    if not isinstance(data, dict):
        raise LayoutConfigError(f"'{where}' must be an object.")
    color = data.get("color")
    color = palette.get(color, color) if isinstance(color, str) else color  # a palette name or a hex color
    return StyleConfig(
        font=_choice(data.get("font"), f"{where}.font", FONTS),
        size_pt=_number(data.get("size_pt"), f"{where}.size_pt", 1, 200),
        leading_pt=_number(data.get("leading_pt"), f"{where}.leading_pt", 1, 400),
        color=_color(color, f"{where}.color"),
        space_after_pt=_number(data.get("space_after_pt", 0), f"{where}.space_after_pt"),
        space_before_pt=_number(data.get("space_before_pt", 0), f"{where}.space_before_pt"),
        left_indent_pt=_number(data.get("left_indent_pt", 0), f"{where}.left_indent_pt"),
        align=_choice(data.get("align", "left"), f"{where}.align", ALIGNMENTS))


def load_layout(path=None):
    """Return a checked LayoutConfig. Values missing from `path` come from the bundled default."""
    data = _read_json(DEFAULT_LAYOUT_PATH)
    if path is not None and Path(path).resolve() != DEFAULT_LAYOUT_PATH:
        data = _merge(data, _read_json(path))
    return _build(data)


def _build(data):
    page, cols, spacing, text = (_section(data, k) for k in ("page", "columns", "spacing", "text"))
    colors = _section(data, "colors")
    palette = {name: _color(colors.get(name), f"colors.{name}") for name in PALETTE_NAMES}
    sections = _section(data, "sections")
    styles = _section(data, "styles")
    titles, labels = _section(text, "titles"), _section(text, "labels")
    for group, values in (("titles", titles), ("labels", labels)):
        for key, value in values.items():
            _text(value, f"text.{group}.{key}")
    if not isinstance(text.get("underline_sidebar_headings"), bool):
        raise LayoutConfigError("'text.underline_sidebar_headings' must be true or false.")
    page_cfg = PageConfig(
        size=_choice(str(page.get("size", "")).upper(), "page.size", PAGE_SIZES),
        **{k: _number(page.get(k), f"page.{k}", 0, 3)
           for k in ("margin_left_in", "margin_right_in", "margin_top_in", "margin_bottom_in")})
    columns = ColumnsConfig(
        sidebar_width_in=_number(cols.get("sidebar_width_in"), "columns.sidebar_width_in", 0.5, 20),
        main_width_in=_number(cols.get("main_width_in"), "columns.main_width_in", 0.5, 20),
        sidebar_background=_color(cols.get("sidebar_background"), "columns.sidebar_background"),
        sidebar_padding_pt=_padding(cols.get("sidebar_padding_pt"), "columns.sidebar_padding_pt"),
        main_padding_pt=_padding(cols.get("main_padding_pt"), "columns.main_padding_pt"),
        grid_width_pt=_number(cols.get("grid_width_pt"), "columns.grid_width_pt"),
        grid_color=_color(cols.get("grid_color"), "columns.grid_color"))
    layout = LayoutConfig(
        name=_text(data.get("name", ""), "name"),
        page=page_cfg,
        columns=columns,
        colors=palette,
        sidebar_sections=_section_list(sections.get("sidebar"), "sections.sidebar", SIDEBAR_SECTIONS),
        main_sections=_section_list(sections.get("main"), "sections.main", MAIN_SECTIONS),
        spacing=SpacingConfig(**{k: _number(spacing.get(k), f"spacing.{k}", 0, 5) for k in (
            "between_main_sections_in", "between_jobs_in", "after_main_content_in")}),
        text=TextConfig(bullet=_text(text.get("bullet"), "text.bullet"),
                        heading_marker=_text(text.get("heading_marker"), "text.heading_marker"),
                        underline_sidebar_headings=text["underline_sidebar_headings"],
                        titles=dict(titles), labels=dict(labels)),
        styles={name: _style(styles.get(name), f"styles.{name}", palette) for name in STYLE_NAMES})
    page_width_in = {"A4": 8.2677, "LETTER": 8.5}[layout.page.size]
    used = columns.sidebar_width_in + columns.main_width_in + page_cfg.margin_left_in + page_cfg.margin_right_in
    if used > page_width_in + 0.01:
        raise LayoutConfigError(f"The columns and margins are {used:.2f} in wide; "
                                f"the {layout.page.size} page is {page_width_in:.2f} in.")
    return layout
