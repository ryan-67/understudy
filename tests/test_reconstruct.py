import unittest
from pathlib import Path

from understudy.demo import SAMPLE_PRIVATE_STRINGS, sample_path
from understudy.parse import load_session
from understudy.pipeline import distill_path, distill_session


ROOT = Path(__file__).resolve().parents[1]


class ReconstructTests(unittest.TestCase):
    def test_sample_keeps_working_cues_and_drops_dead_ends(self) -> None:
        sheet, markdown = distill_path(sample_path())
        instructions = " ".join(cue.instruction for cue in sheet.cues)
        pitfalls = " ".join(item.instruction + " " + item.reason for item in sheet.pitfalls)

        self.assertIn("config/digest.yml", instructions)
        self.assertIn("python -m digest send --dry-run", instructions)
        self.assertIn("python -m digest send", instructions)
        self.assertIn("Keep every secret value", instructions)
        self.assertNotIn("Inspect `.`", instructions)
        self.assertNotIn("systemctl restart digest-mailer", instructions)
        self.assertIn("digest-mailer", pitfalls)
        self.assertIn("relay.internal", pitfalls)
        self.assertGreaterEqual(len(sheet.cues), 4)
        self.assertGreaterEqual(len(sheet.pitfalls), 2)

        for private in SAMPLE_PRIVATE_STRINGS:
            self.assertNotIn(private, markdown)
        self.assertIn("Blackout", markdown)
        self.assertIn("Working cues", markdown)

    def test_markdown_transcript_also_distills(self) -> None:
        sheet, markdown = distill_path(sample_path("morning-digest.transcript.md"))
        self.assertTrue(sheet.cues)
        self.assertNotIn("/Users/mira/nightly-digest", markdown)
        self.assertNotIn("mira@examplecorp.com", markdown)

    def test_superseded_change_is_dropped(self) -> None:
        session = load_session(sample_path())
        # Add an earlier successful edit that the later edit replaces.
        from understudy.models import Event

        session.events.insert(
            12,
            Event(
                kind="tool",
                name="edit",
                role="change",
                target="config/digest.yml",
                command="set relay to relay.staging.examplecorp.com",
                ok=True,
                output="temporary staging relay",
                index=0,
            ),
        )
        for i, event in enumerate(session.events):
            event.index = i
        sheet, markdown = distill_session(session)
        self.assertNotIn("relay.staging.examplecorp.com", markdown)
        self.assertTrue(any(item.decision == "drop" and "superseded" in item.reason for item in sheet.judged))


if __name__ == "__main__":
    unittest.main()
