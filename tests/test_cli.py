import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from understudy.cli import main
from understudy.demo import SAMPLE_PRIVATE_STRINGS, sample_path


class CliTests(unittest.TestCase):
    def test_demo_runs_offline_and_hides_private_strings(self) -> None:
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = main(["demo"])
        self.assertEqual(code, 0)
        output = stdout.getvalue()
        self.assertIn("offline sample, no API key", output)
        self.assertIn("Working cues", output)
        skill = output.split("private strings removed:", 1)[1]
        # The demo lists the private strings it removed, then prints the skill.
        skill_body = skill.split("# Restore the morning digest mailer", 1)[1]
        for private in SAMPLE_PRIVATE_STRINGS:
            self.assertNotIn(private, skill_body)

    def test_distill_writes_skill_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "SKILL.md"
            stderr = io.StringIO()
            with redirect_stderr(stderr):
                code = main(["distill", str(sample_path()), "-o", str(dest)])
            self.assertEqual(code, 0)
            text = dest.read_text(encoding="utf-8")
            self.assertIn("working cues", text.lower())
            self.assertNotIn("ud_tok_7c1e9b4a2d88f013", text)

    def test_redact_command_reports_counts(self) -> None:
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = main(["redact", str(sample_path())])
        self.assertEqual(code, 0)
        output = stdout.getvalue()
        self.assertIn("emails=", output)
        self.assertNotIn("ud_tok_7c1e9b4a2d88f013", output)
        self.assertNotIn("mira@examplecorp.com", output)


if __name__ == "__main__":
    unittest.main()
