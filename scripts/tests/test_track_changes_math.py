"""Regression: a separate DOCX reader must accept/reject native OMML correctly.

Run with Python + lxml and Quarto/Pandoc available:
  python -m unittest discover -s scripts/tests -p 'test_track_changes_math.py'
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class OfficeMathRevisionTest(unittest.TestCase):
    def test_inline_and_display_math_round_trip_through_pandoc(self):
        script = Path(__file__).resolve().parents[1] / "track_changes.py"
        old = "Stable opening.\n\nOld inline $x + 1$.\n\n$$a^2 + b^2 = c^2$$\n\nStable ending.\n"
        new = "Stable opening.\n\nNew inline $y + 2$.\n\n$$E = mc^2$$\n\nStable ending.\n"
        with tempfile.TemporaryDirectory(prefix="docx-math-revisions-") as directory:
            folder = Path(directory)
            def run(*args):
                return subprocess.run(args, check=True, text=True, capture_output=True).stdout
            for label, source in [("old", old), ("new", new)]:
                (folder / (label + ".md")).write_text(source)
                run("quarto", "pandoc", str(folder / (label + ".md")), "-o", str(folder / (label + ".docx")))
            output = folder / "redline.docx"
            report = json.loads(run(sys.executable, str(script), str(folder / "old.docx"),
                                    str(folder / "new.docx"), str(output)))
            self.assertTrue(all(report["checks"].values()))
            for action, reference in [("accept", "new"), ("reject", "old")]:
                actual = run("quarto", "pandoc", str(output), "--from=docx", "--to=markdown",
                             "--track-changes=" + action)
                expected = run("quarto", "pandoc", str(folder / (reference + ".docx")),
                               "--from=docx", "--to=markdown")
                self.assertEqual(actual, expected, action)


if __name__ == "__main__":
    unittest.main()
