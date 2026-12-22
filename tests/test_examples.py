import unittest
from pathlib import Path

from understudy.pipeline import distill_path

ROOT = Path(__file__).resolve().parents[1]


class ExampleTests(unittest.TestCase):
    def test_committed_skill_matches_fresh_distill(self) -> None:
        session = ROOT / "examples" / "morning-digest.session.json"
        committed = (ROOT / "examples" / "morning-digest.SKILL.md").read_text(encoding="utf-8")
        _, fresh = distill_path(session)
        self.assertEqual(committed, fresh)


if __name__ == "__main__":
    unittest.main()
