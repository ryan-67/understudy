"""Bundled offline demo. No API key required."""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

from understudy.pipeline import distill_session
from understudy.parse import load_session
from understudy.redact import leftover_secret_like

SAMPLE_JSON = "morning-digest.session.json"
SAMPLE_MD = "morning-digest.transcript.md"

# Strings that appear in the sample transcript and must not survive into the skill.
SAMPLE_PRIVATE_STRINGS = (
    "mira@examplecorp.com",
    "digest@examplecorp.com",
    "/Users/mira/nightly-digest",
    "ud_tok_7c1e9b4a2d88f013",
    "correct-horse-battery-staple-demo",
    "s3cretPass",
)


def sample_path(name: str = SAMPLE_JSON) -> Path:
    return Path(str(files("understudy.samples").joinpath(name)))


def run_demo(out_dir: str | Path | None = None) -> dict[str, str]:
    session_file = sample_path()
    session = load_session(session_file)
    sheet, markdown = distill_session(session)
    leaked = [item for item in SAMPLE_PRIVATE_STRINGS if item in markdown]
    leftovers = leftover_secret_like(markdown)
    if leaked or leftovers:
        raise RuntimeError("Demo skill still contains private strings: " + ", ".join(leaked + leftovers))

    written = {"skill": markdown, "session": str(session_file)}
    if out_dir is not None:
        dest = Path(out_dir)
        dest.mkdir(parents=True, exist_ok=True)
        skill_path = dest / "SKILL.md"
        skill_path.write_text(markdown, encoding="utf-8")
        written["skill_path"] = str(skill_path)
    written["redactions"] = (
        f"emails={sheet.redactions.emails} tokens={sheet.redactions.tokens} "
        f"secrets={sheet.redactions.secrets} paths={sheet.redactions.paths}"
    )
    written["cues"] = str(len(sheet.cues))
    written["pitfalls"] = str(len(sheet.pitfalls))
    return written
