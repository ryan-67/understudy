"""Normalized session and call-sheet records."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

EventKind = Literal["user", "assistant", "tool"]
ToolRole = Literal["inspect", "change", "verify", "other"]
Decision = Literal["keep", "drop", "pitfall"]


@dataclass
class Event:
    kind: EventKind
    text: str = ""
    name: str = ""
    role: ToolRole = "other"
    target: str = ""
    command: str = ""
    output: str = ""
    ok: bool | None = None
    error: str = ""
    index: int = 0

    @property
    def failed(self) -> bool:
        return self.kind == "tool" and self.ok is False

    @property
    def succeeded(self) -> bool:
        return self.kind == "tool" and self.ok is not False


@dataclass
class Session:
    title: str
    goal: str
    outcome: str
    events: list[Event]
    workspace: str = ""
    source: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class JudgedEvent:
    event: Event
    decision: Decision
    reason: str


@dataclass
class Cue:
    number: int
    role: ToolRole
    instruction: str
    evidence: str = ""


@dataclass
class Pitfall:
    instruction: str
    reason: str


@dataclass
class RedactionReport:
    emails: int = 0
    tokens: int = 0
    paths: int = 0
    secrets: int = 0

    @property
    def total(self) -> int:
        return self.emails + self.tokens + self.paths + self.secrets

    def add(self, other: RedactionReport) -> None:
        self.emails += other.emails
        self.tokens += other.tokens
        self.paths += other.paths
        self.secrets += other.secrets


@dataclass
class CallSheet:
    title: str
    goal: str
    when_to_use: str
    cues: list[Cue]
    pitfalls: list[Pitfall]
    proof: list[str]
    judged: list[JudgedEvent]
    redactions: RedactionReport
    source: str = ""
