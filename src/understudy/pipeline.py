"""End-to-end distill: load, redact, reconstruct, render."""

from __future__ import annotations

from pathlib import Path

from understudy.models import CallSheet, Session
from understudy.parse import load_session
from understudy.reconstruct import reconstruct
from understudy.redact import leftover_secret_like, redact_session
from understudy.render import render_explain, render_skill


def distill_session(session: Session) -> tuple[CallSheet, str]:
    cleaned, report = redact_session(session)
    sheet = reconstruct(cleaned, report)
    markdown = render_skill(sheet)
    leftovers = leftover_secret_like(markdown)
    if leftovers:
        raise RuntimeError("Redaction left secret-like strings in the skill: " + ", ".join(leftovers[:5]))
    return sheet, markdown


def distill_path(path: str | Path) -> tuple[CallSheet, str]:
    return distill_session(load_session(path))


def explain_path(path: str | Path) -> str:
    sheet, _ = distill_path(path)
    return render_explain(sheet)
