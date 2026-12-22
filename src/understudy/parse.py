"""Load Understudy JSON sessions and plain rehearsal transcripts."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from understudy.models import Event, Session, ToolRole

INSPECT_NAMES = {
    "read",
    "read_file",
    "cat",
    "list",
    "ls",
    "glob",
    "grep",
    "search",
    "open",
    "inspect",
}
CHANGE_NAMES = {
    "write",
    "edit",
    "apply_patch",
    "patch",
    "create",
    "delete",
    "move",
    "rename",
}
SHELL_NAMES = {
    "shell",
    "bash",
    "run",
    "exec",
    "command",
    "terminal",
}
INSPECT_VERBS = {
    "ls",
    "cat",
    "head",
    "tail",
    "grep",
    "rg",
    "find",
    "wc",
    "stat",
    "file",
    "pwd",
    "tree",
    "less",
    "more",
    "diff",
}
GIT_INSPECT = {"status", "diff", "log", "show", "branch"}
VERIFY_MARKERS = (
    "pytest",
    "unittest",
    "dry-run",
    "dry_run",
    "--check",
)
MUTATING_VERBS = {
    "rm",
    "mv",
    "cp",
    "install",
    "chmod",
    "chown",
    "mkdir",
    "touch",
    "tee",
    "dd",
    "ln",
}
MUTATING_FLAGS = {"-delete", "-exec", "-execdir", "-ok"}
TEST_RUNNERS = {"npm", "yarn", "pnpm", "bun", "cargo", "go", "make", "pytest"}


def _command_tokens(command: str) -> list[str]:
    tokens = command.strip().split()
    while tokens and tokens[0] in {"sudo", "env", "command"}:
        tokens = tokens[1:]
        while tokens and "=" in tokens[0] and not tokens[0].startswith("-"):
            tokens = tokens[1:]
    return tokens


def _is_mutating_command(command: str, tokens: list[str]) -> bool:
    if ">" in command:
        return True
    if any(token in MUTATING_FLAGS or token.startswith("-delete") for token in tokens):
        return True
    verbs = {token for token in tokens if not token.startswith("-")}
    return bool(verbs & MUTATING_VERBS)


def _is_verify_command(tokens: list[str], lowered: str) -> bool:
    if any(marker in lowered for marker in VERIFY_MARKERS):
        return True
    bare = [token for token in tokens if not token.startswith("-")]
    if not bare:
        return False
    if bare[0] in TEST_RUNNERS and any(token in {"test", "tests"} for token in bare[1:] or bare[:1]):
        return True
    if bare[0] in {"pytest"}:
        return True
    # Treat send as verification only when it is the invoked action, not a path.
    if "send" in bare and bare[0] in {"python", "python3", "node", "digest"}:
        return True
    return False


def infer_role_from_command(command: str) -> ToolRole:
    lowered = command.lower()
    tokens = _command_tokens(lowered)
    if not tokens:
        return "other"
    if _is_mutating_command(lowered, tokens):
        return "change"
    verb = tokens[0]
    if verb in INSPECT_VERBS:
        return "inspect"
    if verb == "git" and len(tokens) > 1 and tokens[1] in GIT_INSPECT:
        return "inspect"
    if _is_verify_command(tokens, lowered):
        return "verify"
    return "change"


def infer_role(name: str, command: str, declared: str = "") -> ToolRole:
    if declared in {"inspect", "change", "verify", "other"}:
        return declared  # type: ignore[return-value]
    lowered_name = name.lower().strip()
    if command:
        command_role = infer_role_from_command(command)
        if command_role == "change" and _is_mutating_command(command.lower(), _command_tokens(command.lower())):
            return "change"
        if lowered_name in INSPECT_NAMES:
            return "inspect"
        if lowered_name in CHANGE_NAMES:
            return "change"
        return command_role
    if lowered_name in INSPECT_NAMES:
        return "inspect"
    if lowered_name in CHANGE_NAMES:
        return "change"
    if lowered_name in SHELL_NAMES:
        return "other"
    return "other"


def _as_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "ok", "success", "passed", "yes"}:
            return True
        if lowered in {"false", "fail", "failed", "error", "no"}:
            return False
    return bool(value)


def _event_from_mapping(raw: dict[str, Any], index: int) -> Event:
    kind = str(raw.get("type") or raw.get("kind") or "").lower()
    if not kind:
        if raw.get("name") or raw.get("tool") or raw.get("command") or raw.get("cmd"):
            kind = "tool"
        else:
            kind = "assistant"
    if kind in {"human", "prompt"}:
        kind = "user"
    if kind in {"ai", "model", "agent"}:
        kind = "assistant"
    if kind in {"tool_call", "tool_result", "function", "action"}:
        kind = "tool"
    if kind not in {"user", "assistant", "tool"}:
        kind = "assistant"

    command = str(raw.get("command") or raw.get("cmd") or "")
    target = str(raw.get("target") or raw.get("path") or raw.get("file") or "")
    name = str(raw.get("name") or raw.get("tool") or "")
    text = str(raw.get("text") or raw.get("content") or raw.get("message") or "")
    output = str(raw.get("output") or raw.get("result") or raw.get("stdout") or "")
    error = str(raw.get("error") or raw.get("stderr") or "")
    declared = str(raw.get("role") or raw.get("intent") or "")
    if kind == "tool":
        role = infer_role(name, command or text, declared if declared in {"inspect", "change", "verify", "other"} else "")
    else:
        role = "other"
    ok = _as_bool(raw.get("ok") if "ok" in raw else raw.get("success"))
    if kind == "tool" and ok is None:
        ok = not bool(error)
    return Event(
        kind=kind,  # type: ignore[arg-type]
        text=text,
        name=name,
        role=role,
        target=target,
        command=command,
        output=output,
        ok=ok,
        error=error,
        index=index,
    )


def session_from_mapping(data: dict[str, Any], source: str = "") -> Session:
    events_raw = data.get("events") or data.get("messages") or data.get("turns") or []
    if not isinstance(events_raw, list):
        raise ValueError("Session events must be a list.")
    events = [_event_from_mapping(item, i) for i, item in enumerate(events_raw) if isinstance(item, dict)]
    title = str(data.get("title") or data.get("name") or "Untitled session")
    goal = str(data.get("goal") or data.get("task") or "")
    if not goal:
        for event in events:
            if event.kind == "user" and event.text.strip():
                goal = event.text.strip()
                break
    outcome = str(data.get("outcome") or data.get("status") or "success")
    workspace = str(data.get("workspace") or data.get("cwd") or "")
    return Session(
        title=title,
        goal=goal,
        outcome=outcome,
        events=events,
        workspace=workspace,
        source=source,
        raw=data,
    )


HEADING_RE = re.compile(r"^##\s+(User|Assistant|Tool(?::\s*(.+))?)\s*$", re.I)
FIELD_RE = re.compile(r"^(name|role|target|command|ok|error|output)\s*:\s*(.*)$", re.I)
META_RE = re.compile(r"^(title|goal|outcome|workspace)\s*:\s*(.*)$", re.I)


def session_from_transcript(text: str, source: str = "") -> Session:
    title = "Untitled session"
    goal = ""
    outcome = "success"
    workspace = ""
    events: list[Event] = []
    current: dict[str, Any] | None = None
    body: list[str] = []

    def flush() -> None:
        nonlocal current, body
        if current is None:
            return
        blob = "\n".join(body).strip()
        if current.get("type") != "tool" and blob and "text" not in current:
            current["text"] = blob
        elif current.get("type") == "tool" and blob and not current.get("output"):
            current["output"] = blob
        events.append(_event_from_mapping(current, len(events)))
        current = None
        body = []

    for line in text.splitlines():
        meta = META_RE.match(line.strip())
        if meta and current is None and not events:
            key, value = meta.group(1).lower(), meta.group(2).strip()
            if key == "title":
                title = value
            elif key == "goal":
                goal = value
            elif key == "outcome":
                outcome = value
            elif key == "workspace":
                workspace = value
            continue
        heading = HEADING_RE.match(line.strip())
        if heading:
            flush()
            label = heading.group(1)
            if label.lower().startswith("tool"):
                current = {"type": "tool", "name": (heading.group(2) or "").strip()}
            elif label.lower() == "user":
                current = {"type": "user"}
            else:
                current = {"type": "assistant"}
            continue
        if current is not None:
            field = FIELD_RE.match(line.strip())
            if field and current.get("type") == "tool":
                current[field.group(1).lower()] = field.group(2).strip()
                continue
            body.append(line)
    flush()

    if not goal:
        for event in events:
            if event.kind == "user" and event.text.strip():
                goal = event.text.strip()
                break
    return Session(
        title=title,
        goal=goal,
        outcome=outcome,
        events=events,
        workspace=workspace,
        source=source,
    )


def _jsonl_header(row: dict[str, Any]) -> bool:
    event_keys = {"type", "kind", "name", "tool", "command", "cmd", "text", "content", "message"}
    header_keys = {"title", "goal", "task", "workspace", "cwd", "outcome", "status", "events"}
    return not event_keys.intersection(row) and bool(header_keys.intersection(row))


def load_session(path: str | Path) -> Session:
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8")
    suffix = file_path.suffix.lower()
    if suffix == ".json":
        data = json.loads(text)
        if isinstance(data, list):
            data = {"events": data, "title": file_path.stem}
        if not isinstance(data, dict):
            raise ValueError("JSON session must be an object or a list of events.")
        return session_from_mapping(data, source=str(file_path))
    if suffix == ".jsonl":
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
        if rows and isinstance(rows[0], dict) and _jsonl_header(rows[0]):
            header = dict(rows[0])
            rest = [row for row in rows[1:] if isinstance(row, dict)]
            if "events" not in header:
                header["events"] = rest
            header.setdefault("title", file_path.stem)
            return session_from_mapping(header, source=str(file_path))
        return session_from_mapping({"title": file_path.stem, "events": rows}, source=str(file_path))
    return session_from_transcript(text, source=str(file_path))
