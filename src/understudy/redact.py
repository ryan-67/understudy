"""Strip secret-like strings, emails, and private local paths."""

from __future__ import annotations

import re
from understudy.models import Event, RedactionReport, Session

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
UNIX_HOME_RE = re.compile(r"(?:/Users|/home)/[^\s/]+(?:/[^\s]*)?")
WIN_HOME_RE = re.compile(r"[A-Za-z]:\\Users\\[^\s\\]+(?:\\[^\s]*)?")
BEARER_RE = re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._\-+/=]{8,}")
JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_\-]+=*\.[A-Za-z0-9_\-]+=*\.[A-Za-z0-9_\-]+=*\b")
URL_CREDS_RE = re.compile(r"([a-z][a-z0-9+.\-]*://)([^/\s:@]+):([^/\s@]+)@")
# Env-style names only: DIGEST_TOKEN=..., smtp_password: ...
# Lowercase prose such as "tokens: 0" in the blackout report must not match.
ASSIGN_RE = re.compile(
    r"\b([A-Z][A-Z0-9_]*(?:API[_-]?KEY|ACCESS[_-]?KEY|SECRET|TOKEN|PASSWORD|PASSWD|PWD|AUTH)[A-Z0-9_]*|"
    r"[a-z][a-z0-9_]*(?:api[_-]?key|access[_-]?key|secret|token|password|passwd|pwd)[a-z0-9_]*)"
    r"(\s*[=:]\s*)"
    r"(\"[^\"]+\"|'[^']+'|[^\s'\"\\]+)"
)
# Provider-shaped tokens. Tests construct these at runtime so fixtures stay inert.
GITHUB_RE = re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")
GITHUB_PAT_RE = re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")
AWS_RE = re.compile(r"\bAKIA[0-9A-Z]{16}\b")
SLACK_RE = re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b")
SK_RE = re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b")
DEMO_TOKEN_RE = re.compile(r"\bud_(?:tok|live|key)_[A-Za-z0-9]{8,}\b")

TOKEN_PATTERNS = (
    JWT_RE,
    GITHUB_RE,
    GITHUB_PAT_RE,
    AWS_RE,
    SLACK_RE,
    SK_RE,
    DEMO_TOKEN_RE,
)


def _count_sub(pattern: re.Pattern[str], repl: str, text: str) -> tuple[str, int]:
    matches = pattern.findall(text)
    if not matches:
        return text, 0
    return pattern.sub(repl, text), len(matches)


def relativize_workspace(text: str, workspace: str) -> tuple[str, int]:
    if not workspace:
        return text, 0
    root = workspace.rstrip("/\\")
    if not root:
        return text, 0
    count = text.count(root)
    if not count:
        return text, 0
    rewritten = text.replace(root + "/", "").replace(root + "\\", "").replace(root, "workspace root")
    return rewritten, count


def redact_text(text: str, workspace: str = "") -> tuple[str, RedactionReport]:
    report = RedactionReport()
    if not text:
        return text, report

    text, n = relativize_workspace(text, workspace)
    report.paths += n

    text, n = _count_sub(EMAIL_RE, "[redacted-email]", text)
    report.emails += n

    text, n = _count_sub(BEARER_RE, r"\1[redacted-token]", text)
    report.tokens += n

    def _url(match: re.Match[str]) -> str:
        report.secrets += 1
        return f"{match.group(1)}[redacted-user]:[redacted-secret]@"

    text = URL_CREDS_RE.sub(_url, text)

    def _assign(match: re.Match[str]) -> str:
        report.secrets += 1
        return f"{match.group(1)}{match.group(2)}[redacted-secret]"

    text = ASSIGN_RE.sub(_assign, text)

    for pattern in TOKEN_PATTERNS:
        text, n = _count_sub(pattern, "[redacted-token]", text)
        report.tokens += n

    text, n = _count_sub(UNIX_HOME_RE, "[local-path]", text)
    report.paths += n
    text, n = _count_sub(WIN_HOME_RE, "[local-path]", text)
    report.paths += n

    return text, report


def redact_event(event: Event, workspace: str = "") -> tuple[Event, RedactionReport]:
    report = RedactionReport()
    fields = {}
    for name in ("text", "name", "target", "command", "output", "error"):
        value, part = redact_text(getattr(event, name), workspace)
        fields[name] = value
        report.add(part)
    redacted = Event(
        kind=event.kind,
        text=fields["text"],
        name=fields["name"],
        role=event.role,
        target=fields["target"],
        command=fields["command"],
        output=fields["output"],
        ok=event.ok,
        error=fields["error"],
        index=event.index,
    )
    return redacted, report


def redact_session(session: Session) -> tuple[Session, RedactionReport]:
    report = RedactionReport()
    title, part = redact_text(session.title, session.workspace)
    report.add(part)
    goal, part = redact_text(session.goal, session.workspace)
    report.add(part)
    events: list[Event] = []
    for event in session.events:
        redacted, part = redact_event(event, session.workspace)
        events.append(redacted)
        report.add(part)
    cleaned = Session(
        title=title,
        goal=goal,
        outcome=session.outcome,
        events=events,
        workspace="",
        source=session.source,
        raw={},
    )
    return cleaned, report


def leftover_secret_like(text: str) -> list[str]:
    """Return snippets that still look private after redaction. Used by tests and demo."""
    hits: list[str] = []
    for pattern in (
        EMAIL_RE,
        UNIX_HOME_RE,
        WIN_HOME_RE,
        JWT_RE,
        GITHUB_RE,
        GITHUB_PAT_RE,
        AWS_RE,
        SLACK_RE,
        SK_RE,
        DEMO_TOKEN_RE,
    ):
        hits.extend(pattern.findall(text))
    for match in URL_CREDS_RE.finditer(text):
        user, password = match.group(2), match.group(3)
        if user != "[redacted-user]" or password != "[redacted-secret]":
            hits.append(match.group(0))
    for match in BEARER_RE.finditer(text):
        token = match.group(0).split(None, 1)[-1]
        if token not in {"[redacted-token]", "[redacted-secret]"}:
            hits.append(match.group(0))
    for match in ASSIGN_RE.finditer(text):
        value = match.group(3).strip("\"'")
        if value not in {"[redacted-secret]", "[redacted-token]"}:
            hits.append(match.group(0))
    return hits
