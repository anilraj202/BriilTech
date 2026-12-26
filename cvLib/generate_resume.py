#!/usr/bin/env python3
"""Make a resume PDF from a details.md file and a JSON layout.

    python cvLib/generate_resume.py
    python cvLib/generate_resume.py --details me.md --layout layouts/modern_two_column.json --output me.pdf

Requires: pip install -r cvLib/requirements.txt
"""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # so "import cvbuilder" works wherever this is started from

from cvbuilder import (CVBuilderError, DEFAULT_LAYOUT_PATH, load_layout, parse_details_file,  # noqa: E402
                       render_pdf_file)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Make a resume PDF from a details.md file.")
    parser.add_argument("--details", default=HERE / "details.md", help="details.md to read (default: %(default)s)")
    parser.add_argument("--layout", default=DEFAULT_LAYOUT_PATH, help="layout JSON (default: %(default)s)")
    parser.add_argument("--output", default=HERE / "resume.pdf", help="PDF to write (default: %(default)s)")
    args = parser.parse_args(argv)
    try:
        layout = load_layout(args.layout)
        resume = parse_details_file(args.details)
        render_pdf_file(resume, layout, args.output)
    except CVBuilderError as e:
        sys.exit(f"Error: {e}")
    except ImportError:
        sys.exit("Error: reportlab is missing. Install it with: pip install -r cvLib/requirements.txt")
    print(f"Resume created: {args.output}")


if __name__ == "__main__":
    main()
