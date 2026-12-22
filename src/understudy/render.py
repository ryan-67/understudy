"""Render a call sheet as SKILL.md."""

from __future__ import annotations

from understudy.models import CallSheet


def _slug(title: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "-" for ch in title)
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned.strip("-") or "understudy-skill"


def render_skill(sheet: CallSheet) -> str:
    lines = [
        "---",
        f"name: {_slug(sheet.title)}",
        f"description: {sheet.when_to_use.replace(':', ' —')}",
        "source: understudy",
        "---",
        "",
        f"# {sheet.title}",
        "",
        "Call sheet written by Understudy from a finished session. Follow the cues in order.",
        "",
        "## When the understudy is called",
        "",
        sheet.when_to_use or sheet.goal or sheet.title,
        "",
        "## Working cues",
        "",
    ]
    if sheet.cues:
        for cue in sheet.cues:
            lines.append(f"{cue.number}. {cue.instruction}")
            if cue.evidence:
                lines.append(f"   - Evidence from the successful run: {cue.evidence}")
        lines.append("")
    else:
        lines.extend(["No working cues survived reconstruction. Re-read the transcript.", ""])

    lines.extend(["## Missed cues", ""])
    if sheet.pitfalls:
        for pitfall in sheet.pitfalls:
            lines.append(f"- {pitfall.instruction} {pitfall.reason}")
        lines.append("")
    else:
        lines.extend(["- None recorded. The source session had no failed steps.", ""])

    lines.extend(["## Proof the run succeeded", ""])
    for item in sheet.proof:
        lines.append(f"- {item}")
    lines.append("")

    red = sheet.redactions
    lines.extend(
        [
            "## Blackout",
            "",
            "Private values from the source session were removed before this call sheet was written.",
            f"- emails: {red.emails}",
            f"- tokens: {red.tokens}",
            f"- secrets: {red.secrets}",
            f"- local paths: {red.paths}",
            "",
            "## How to reuse this",
            "",
            "Give this file to the next agent with the new task. Ask it to follow the working cues,",
            "skip the missed cues, and stop if a verification step fails.",
            "",
        ]
    )
    return "\n".join(lines)


def render_explain(sheet: CallSheet) -> str:
    lines = ["# Cue reconstruction", ""]
    for item in sheet.judged:
        event = item.event
        label = event.command or event.target or event.name or event.kind
        lines.append(f"- [{item.decision}] {event.kind} `{_short_label(label)}` — {item.reason}")
    lines.append("")
    return "\n".join(lines)


def _short_label(text: str) -> str:
    compact = " ".join(text.split())
    return compact if len(compact) <= 80 else compact[:79] + "…"
