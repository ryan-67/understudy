"""Command-line interface for Understudy."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from understudy import __version__
from understudy.demo import SAMPLE_PRIVATE_STRINGS, run_demo, sample_path
from understudy.parse import load_session
from understudy.pipeline import DistillError, distill_path, explain_path
from understudy.redact import leftover_secret_like, redact_session, redact_text


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="understudy",
        description="Watch a successful agent session and write the call sheet another agent can follow.",
    )
    parser.add_argument("--version", action="version", version=f"understudy {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    distill = sub.add_parser("distill", help="Write a SKILL.md from a finished session.")
    distill.add_argument("session", help="Path to a .json, .jsonl, or rehearsal .md transcript.")
    distill.add_argument("-o", "--output", help="Write the skill to this path. Defaults to stdout.")
    distill.add_argument("--explain", action="store_true", help="Also print why each event was kept or dropped.")

    demo = sub.add_parser("demo", help="Run the bundled sample with no API key.")
    demo.add_argument("-o", "--output", help="Directory to write SKILL.md into.")

    redact = sub.add_parser("redact", help="Show a redacted copy of a file and the blackout counts.")
    redact.add_argument("path", help="File to redact.")

    explain = sub.add_parser("explain", help="Show keep/drop decisions for a session.")
    explain.add_argument("session", help="Path to a session transcript.")
    return parser


def _write_or_print(text: str, output: str | None) -> None:
    if output:
        Path(output).write_text(text, encoding="utf-8")
        print(f"wrote {output}", file=sys.stderr)
    else:
        sys.stdout.write(text)
        if not text.endswith("\n"):
            sys.stdout.write("\n")


def _fail(message: str) -> int:
    print(f"understudy: {message}", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        return _dispatch(args)
    except FileNotFoundError as exc:
        return _fail(f"file not found: {exc.filename or exc}")
    except json.JSONDecodeError as exc:
        return _fail(f"invalid JSON: {exc.msg} (line {exc.lineno})")
    except DistillError as exc:
        return _fail(str(exc))
    except (OSError, ValueError, RuntimeError) as exc:
        return _fail(str(exc))


def _dispatch(args: argparse.Namespace) -> int:
    if args.command == "distill":
        sheet, markdown = distill_path(args.session)
        _write_or_print(markdown, args.output)
        if args.explain:
            from understudy.render import render_explain

            sys.stderr.write(render_explain(sheet))
        leftovers = leftover_secret_like(markdown)
        if leftovers:
            print("redaction check failed", file=sys.stderr)
            return 2
        return 0

    if args.command == "demo":
        result = run_demo(args.output)
        print("Understudy demo — offline sample, no API key")
        print(f"sample: {sample_path()}")
        print(f"blackout: {result['redactions']}")
        print(f"working cues: {result['cues']}")
        print(f"missed cues: {result['pitfalls']}")
        print("private strings removed:")
        for item in SAMPLE_PRIVATE_STRINGS:
            print(f"  - {item}")
        print()
        sys.stdout.write(result["skill"])
        if result.get("skill_path"):
            print(f"\nwrote {result['skill_path']}", file=sys.stderr)
        return 0

    if args.command == "redact":
        path = Path(args.path)
        raw = path.read_text(encoding="utf-8")
        if path.suffix.lower() in {".json", ".jsonl", ".md"}:
            try:
                session = load_session(path)
                cleaned, report = redact_session(session)
                print(
                    f"emails={report.emails} tokens={report.tokens} "
                    f"secrets={report.secrets} paths={report.paths}"
                )
                for event in cleaned.events:
                    blob = " ".join(
                        part for part in (event.text, event.command, event.output, event.error, event.target) if part
                    )
                    if blob:
                        print(blob)
                return 0
            except (ValueError, OSError):
                pass
        redacted, report = redact_text(raw)
        print(
            f"emails={report.emails} tokens={report.tokens} "
            f"secrets={report.secrets} paths={report.paths}"
        )
        sys.stdout.write(redacted)
        if not redacted.endswith("\n"):
            sys.stdout.write("\n")
        return 0

    if args.command == "explain":
        sys.stdout.write(explain_path(args.session))
        return 0

    return _fail("unknown command")
