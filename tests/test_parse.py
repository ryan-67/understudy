import json
import tempfile
import unittest
from pathlib import Path

from understudy.parse import infer_role, load_session
from understudy.pipeline import DistillError, distill_path, distill_session
from understudy.demo import sample_path


class ParseTests(unittest.TestCase):
    def test_shell_commands_infer_inspect_and_verify(self) -> None:
        self.assertEqual(infer_role("shell", "tail -n 40 logs/digest.log"), "inspect")
        self.assertEqual(infer_role("bash", "ls /tmp"), "inspect")
        self.assertEqual(infer_role("shell", "git status"), "inspect")
        self.assertEqual(infer_role("shell", "python -m digest send --dry-run"), "verify")
        self.assertEqual(infer_role("shell", "pytest"), "verify")
        self.assertEqual(infer_role("shell", "python -m digest send"), "verify")
        self.assertEqual(infer_role("shell", "npm test"), "verify")
        self.assertEqual(infer_role("shell", "python -m unittest"), "verify")

    def test_mutating_commands_are_never_inspect_or_verify(self) -> None:
        self.assertEqual(infer_role("shell", "rm -rf tests"), "change")
        self.assertEqual(infer_role("shell", "cat a > b"), "change")
        self.assertEqual(infer_role("cat", "cat a > b"), "change")
        self.assertEqual(infer_role("shell", "find . -delete"), "change")
        self.assertEqual(infer_role("shell", "mv tests dest"), "change")
        self.assertEqual(infer_role("shell", "cp config.yml backup.yml"), "change")
        self.assertEqual(infer_role("shell", "echo ok >> logs/digest.log"), "change")

    def test_role_field_is_not_treated_as_event_type(self) -> None:
        session = load_session_from_payload(
            {
                "title": "Role only",
                "goal": "Read config",
                "outcome": "success",
                "events": [
                    {
                        "role": "inspect",
                        "name": "read",
                        "target": "config.yml",
                        "ok": True,
                        "output": "relay: backup",
                    },
                    {
                        "role": "verify",
                        "name": "shell",
                        "command": "pytest",
                        "ok": True,
                        "output": "passed",
                    },
                ],
            }
        )
        self.assertEqual(session.events[0].kind, "tool")
        sheet, markdown = distill_session(session)
        self.assertTrue(sheet.cues)
        self.assertIn("config.yml", markdown)

    def test_sample_without_declared_roles_keeps_tail_as_inspect(self) -> None:
        payload = json.loads(sample_path().read_text(encoding="utf-8"))
        for event in payload["events"]:
            event.pop("role", None)
        session = load_session_from_payload(payload)
        sheet, markdown = distill_session(session)
        instructions = " ".join(cue.instruction for cue in sheet.cues)
        self.assertIn("logs/digest.log", instructions)
        self.assertNotIn("Update `logs/digest.log`", markdown)
        self.assertIn("Verify the fix with `python -m digest send`", instructions)
        self.assertIn("sent 18 digest messages through relay.backup.examplecorp.com", sheet.proof)
        self.assertIn("sent 18 digest messages through relay.backup.examplecorp.com", markdown)

    def test_jsonl_header_keeps_workspace(self) -> None:
        payload = json.loads(sample_path().read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "session.jsonl"
            lines = [
                json.dumps(
                    {
                        "title": payload["title"],
                        "goal": payload["goal"],
                        "outcome": payload["outcome"],
                        "workspace": payload["workspace"],
                    }
                )
            ]
            lines.extend(json.dumps(event) for event in payload["events"])
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            _, markdown = distill_path(path)
        self.assertIn("config/digest.yml", markdown)
        self.assertNotIn("[local-path]", markdown)
        self.assertNotIn("/Users/mira/nightly-digest", markdown)

    def test_failed_final_verify_is_not_treated_as_proof(self) -> None:
        session = load_session_from_payload(
            {
                "title": "Half done",
                "goal": "Ship it",
                "outcome": "success",
                "events": [
                    {
                        "type": "tool",
                        "name": "edit",
                        "role": "change",
                        "target": "app.py",
                        "command": "patch app.py",
                        "ok": True,
                        "output": "patched",
                    },
                    {
                        "type": "tool",
                        "name": "shell",
                        "role": "verify",
                        "command": "pytest",
                        "ok": False,
                        "error": "1 failed",
                    },
                ],
            }
        )
        _, markdown = distill_session(session)
        self.assertIn("A verification step failed", markdown)
        self.assertNotIn("The source session was marked successful", markdown)

    def test_empty_session_is_refused(self) -> None:
        session = load_session_from_payload(
            {"title": "Empty", "goal": "Do a thing", "outcome": "success", "events": []}
        )
        with self.assertRaises(DistillError):
            distill_session(session)


def load_session_from_payload(payload: dict) -> object:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "session.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return load_session(path)


if __name__ == "__main__":
    unittest.main()
