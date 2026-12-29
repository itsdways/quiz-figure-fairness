import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from examples.make_demo import build, example_item
from quiz_figure_fairness import audit_package


CLI = Path(__file__).resolve().parents[1] / "quiz_figure_fairness.py"


class QuizFigureFairnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fixture = Path(self.tmp.name) / "sample.zip"

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(CLI), str(self.fixture), *args],
                              capture_output=True, text=True)

    def test_namespaced_demo_reports_exact_expected_fields(self):
        build(self.fixture)
        report = audit_package(self.fixture)
        self.assertEqual((report["items"], report["figures"], report["answer_checked_items"]),
                         (4, 4, 4))
        self.assertEqual([(row["item_id"], row["field"]) for row in report["findings"]],
                         [("figure-leak", "alt"), ("figure-leak", "caption"),
                          ("figure-leak", "filename"), ("missing-alt", "alt")])

    def test_cli_modes_preserve_input(self):
        build(self.fixture)
        original = self.fixture.read_bytes()
        out = self.run_cli("--json", "--strict")
        self.assertEqual(out.returncode, 1)
        self.assertEqual(len(json.loads(out.stdout)["findings"]), 4)
        out = self.run_cli()
        self.assertEqual(out.returncode, 0)
        self.assertIn("Not an accessibility certification.", out.stdout)
        self.assertEqual(self.fixture.read_bytes(), original)

    def test_unsupported_choice_scoring_still_checks_alt(self):
        root = ET.Element("questestinterop")
        example_item(root, "multi", '<img src="prime_number.svg">', "Multiple")
        with ZipFile(self.fixture, "w") as archive:
            archive.writestr("quiz.xml", ET.tostring(root, encoding="utf-8"))
        report = audit_package(self.fixture)
        self.assertEqual(report["answer_checked_items"], 0)
        self.assertEqual([f["code"] for f in report["findings"]], ["review-alt"])

    def test_attribute_checks_and_small_answer_is_not_a_substring(self):
        root = ET.Element("questestinterop")
        example_item(root, "attrs", '<img src="not-prime-numbered.svg" '
                     'title="Prime number" aria-label="PRIME NUMBER" alt="Seven">')
        with ZipFile(self.fixture, "w") as archive:
            archive.writestr("quiz.xml", ET.tostring(root, encoding="utf-8"))
        rows = audit_package(self.fixture)["findings"]
        self.assertEqual([f["field"] for f in rows], ["title", "aria-label"])

    def test_not_qti_is_not_false_pass(self):
        with ZipFile(self.fixture, "w") as archive:
            archive.writestr("manifest.xml", "<manifest/>")
        self.assertEqual(self.run_cli().returncode, 2)

    def test_malformed_export_is_clear(self):
        self.fixture.write_text("not a zip")
        out = self.run_cli()
        self.assertEqual(out.returncode, 2)
        self.assertIn("Cannot read quiz package", out.stderr)


if __name__ == "__main__":
    unittest.main()
