import unittest

from understudy.redact import leftover_secret_like, redact_text


class RedactTests(unittest.TestCase):
    def test_strips_email_token_and_home_path(self) -> None:
        raw = (
            "write mira@examplecorp.com about /Users/mira/nightly-digest "
            "using DIGEST_TOKEN=ud_tok_7c1e9b4a2d88f013"
        )
        cleaned, report = redact_text(raw, workspace="/Users/mira/nightly-digest")
        self.assertNotIn("mira@examplecorp.com", cleaned)
        self.assertNotIn("/Users/mira/nightly-digest", cleaned)
        self.assertNotIn("ud_tok_7c1e9b4a2d88f013", cleaned)
        self.assertIn("DIGEST_TOKEN=[redacted-secret]", cleaned)
        self.assertGreaterEqual(report.emails, 1)
        self.assertGreaterEqual(report.secrets, 1)
        self.assertEqual(leftover_secret_like(cleaned), [])

    def test_strips_provider_shaped_tokens_built_at_runtime(self) -> None:
        github = "ghp_" + ("A" * 36)
        aws = "AKIA" + ("B" * 16)
        slack = "xoxb-" + ("1" * 12)
        raw = f"tokens {github} {aws} {slack}"
        cleaned, report = redact_text(raw)
        self.assertNotIn(github, cleaned)
        self.assertNotIn(aws, cleaned)
        self.assertNotIn(slack, cleaned)
        self.assertGreaterEqual(report.tokens, 3)

    def test_strips_url_credentials_and_bearer(self) -> None:
        raw = "Authorization: Bearer abcdefghijk and postgres://digest:s3cretPass@localhost/digest"
        cleaned, report = redact_text(raw)
        self.assertNotIn("abcdefghijk", cleaned)
        self.assertNotIn("s3cretPass", cleaned)
        self.assertGreaterEqual(report.tokens + report.secrets, 2)

    def test_windows_home_path(self) -> None:
        cleaned, report = redact_text(r"open C:\Users\mira\nightly-digest\config.yml")
        self.assertNotIn(r"C:\Users\mira", cleaned)
        self.assertGreaterEqual(report.paths, 1)


if __name__ == "__main__":
    unittest.main()
