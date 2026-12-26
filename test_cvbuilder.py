"""python -m unittest test_cvbuilder   (the resume maker in cvLib/cvbuilder)"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "cvLib"))
import cvbuilder  # noqa: E402
from cvbuilder import LayoutConfigError, load_layout, parse_details_text, resume_from_dict  # noqa: E402


class ParserTest(unittest.TestCase):
    def test_sample_file(self):
        resume = cvbuilder.parse_details_file(HERE / "cvLib" / "details.md")
        self.assertEqual(resume.personal.name, "Chandra Bhaskara")
        self.assertEqual(len(resume.experience), 7)
        self.assertEqual(len(resume.experience[0].achievements), 7)  # one line is tab-indented
        self.assertEqual(resume.certifications[0].name, "Microservices Architecture & Development".replace("&", "&amp;"))
        self.assertTrue(resume.certifications[0].url.startswith("https://www.edureka.co/"))
        self.assertEqual(resume.certifications[1], cvbuilder.models.Certification("Trained ISO Auditor", ""))

    def test_markup_is_escaped_unless_asked(self):
        data = {"personal": {"name": "A <b>&", "linkedin": "javascript:alert(1)", "leetcode": "https://x.io/?a=1&b=2"},
                "core_skills": ["C & <C++>"], "certifications": ["N: javascript:x http", "http://bare.example"]}
        safe = resume_from_dict(data)
        self.assertEqual(safe.personal.name, "A &lt;b&gt;&amp;")
        self.assertEqual((safe.personal.linkedin, safe.personal.leetcode), ("", "https://x.io/?a=1&amp;b=2"))
        self.assertEqual(safe.core_skills, ["C &amp; &lt;C++&gt;"])
        self.assertEqual([c.url for c in safe.certifications], ["", "http://bare.example"])
        self.assertEqual(resume_from_dict(data, escape_markup=False).core_skills, ["C & <C++>"])

    def test_forgiving_markdown(self):
        resume = parse_details_text("\ufeff# Me\r\n## Work Experience\r\n* position: Dev\r\n  company: X\r\n"
                                    "  achievements:\r\n\t- built *it*\r\n\t- position: not a new job\r\n"
                                    "## skills\r\n+ Python\r\n## Unknown\r\n- ignored\r\n")
        self.assertEqual(resume.experience[0].achievements, ["built *it*", "position: not a new job"])
        self.assertEqual((len(resume.experience), resume.core_skills), (1, ["Python"]))

    def test_round_trip_for_forms(self):
        data = cvbuilder.resume_to_dict(parse_details_text("## Certifications\n- A: https://a.example\n- B\n",
                                                           escape_markup=False))
        self.assertEqual(data["certifications"], ["A: https://a.example", "B"])

    def test_bad_data(self):
        for bad in ("x", {"personal": 5}, {"core_skills": 5}, {"education": [5]}, {"personal": {"name": 5}}):
            with self.subTest(bad), self.assertRaises(cvbuilder.ResumeDataError):
                resume_from_dict(bad)
        with self.assertRaises(cvbuilder.ResumeDataError):
            cvbuilder.parse_details_file(HERE / "missing.md")


class LayoutTest(unittest.TestCase):
    def load(self, changes):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "layout.json"
            path.write_text(json.dumps(changes) if not isinstance(changes, str) else changes, encoding="utf-8")
            return load_layout(path)

    def test_default_and_partial_layouts(self):
        default = load_layout()
        self.assertEqual((default.page.size, default.styles["main_heading"].color), ("A4", "#667eea"))
        partial = self.load({"colors": {"accent": "#ff0000"}, "styles": {"summary": {"size_pt": 12}}})
        self.assertEqual(partial.styles["main_heading"].color, "#ff0000")  # a palette name follows the palette
        self.assertEqual((partial.styles["summary"].size_pt, partial.styles["summary"].font), (12, "Helvetica"))
        self.assertEqual(self.load({"sections": {"main": ["experience"]}}).main_sections, ["experience"])

    def test_bad_layouts_are_explained(self):
        for changes, expected in (
                ("{", "Could not read"), ({"colors": {"accent": "red"}}, "hex color"),
                ({"styles": {"summary": {"font": "Comic"}}}, "must be one of"),
                ({"page": {"size": "A0"}}, "page.size"), ({"columns": {"main_width_in": 99}}, "main_width_in"),
                ({"columns": {"main_width_in": 6.5}}, "wide"), ({"sections": {"main": ["nope"]}}, "unknown sections"),
                ({"sections": {"main": ["profile", "profile"]}}, "twice"), ({"spacing": 5}, "must be an object"),
                ({"styles": {"summary": {"size_pt": "big"}}}, "must be a number")):
            with self.subTest(expected), self.assertRaisesRegex(LayoutConfigError, expected):
                self.load(changes)
        with self.assertRaisesRegex(LayoutConfigError, "not found"):
            load_layout(HERE / "nope.json")


class RenderTest(unittest.TestCase):
    def test_pdf_and_overflow(self):
        resume = cvbuilder.parse_details_file(HERE / "cvLib" / "details.md")
        self.assertTrue(cvbuilder.render_pdf(resume, load_layout()).startswith(b"%PDF"))
        small = self.layout_with({"page": {"size": "LETTER"}, "sections": {"sidebar": ["header"], "main": ["profile"]}})
        self.assertTrue(cvbuilder.render_pdf(resume, small).startswith(b"%PDF"))
        long = resume_from_dict({"personal": {"name": "A"},
                                 "experience": [{"position": "p", "achievements": ["word " * 80] * 5}] * 20})
        with self.assertRaises(cvbuilder.ResumeOverflowError):
            cvbuilder.render_pdf(long, load_layout())

    def layout_with(self, changes):
        return LayoutTest().load(changes)


if __name__ == "__main__":
    unittest.main()
