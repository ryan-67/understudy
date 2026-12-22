"""Cue reconstruction: keep the path that worked, mark the rest as missed cues."""

from __future__ import annotations

from understudy.models import CallSheet, Cue, Event, JudgedEvent, Pitfall, RedactionReport, Session

CONFIRM_WORDS = ("worked", "fixed", "success", "sending", "passed", "done", "restored")


def _target_key(event: Event) -> str:
    return (event.target or event.command or event.name or f"event-{event.index}").strip()


def _short(text: str, limit: int = 180) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1].rstrip() + "…"


def _is_secret_file(event: Event) -> bool:
    target = (event.target or "").lower()
    return target.endswith(".env") or target.endswith(".env.local") or "[redacted-secret]" in (event.output or "")


def _recovery_voice(text: str) -> str:
    cleaned = " ".join(text.split())
    cleaned = cleaned.replace(" I will ", " ").replace(" I'll ", " ")
    cleaned = cleaned.replace("I will ", "").replace("I'll ", "")
    parts = [part.strip() for part in cleaned.split(". ")]
    parts = [part[:1].upper() + part[1:] if part else part for part in parts]
    return ". ".join(parts)


def _instruction(event: Event) -> str:
    target = event.target
    command = event.command
    if event.role == "inspect":
        if _is_secret_file(event):
            shown = target or ".env"
            return (
                f"Read `{shown}` only to learn which settings exist. "
                "Keep every secret value on the local machine."
            )
        if target in {"workspace root", "."}:
            return "List the workspace root and note the files that belong to the job."
        if target.endswith(".log") or "log" in (command or "").lower():
            shown = target or command
            return f"Read `{shown}` and name the failure in one sentence."
        if target:
            return f"Read `{target}` and keep only the facts the next cue needs."
        if command:
            return f"Run `{command}` to inspect the current state."
        return f"Inspect with `{event.name or 'the same tool'}`."
    if event.role == "verify":
        if command:
            return f"Verify the fix with `{command}`."
        if target:
            return f"Verify `{target}`."
        return "Verify that the original failure is gone."
    if event.role == "change":
        if target and command:
            return f"Update `{target}` by running `{command}`."
        if target:
            return f"Apply the working change to `{target}`."
        if command:
            return f"Run `{command}`."
        return f"Apply the working change with `{event.name or 'the same tool'}`."
    if command:
        return f"Run `{command}`."
    if event.text:
        return _short(event.text)
    return f"Repeat the successful `{event.name or 'tool'}` step."


def _later_success_same_target(events: list[Event], index: int) -> bool:
    current = events[index]
    key = _target_key(current)
    for later in events[index + 1 :]:
        if later.kind == "tool" and later.succeeded and _target_key(later) == key:
            return True
    return False


def _later_change_or_verify(events: list[Event], index: int) -> bool:
    return any(
        later.kind == "tool" and later.succeeded and later.role in {"change", "verify"}
        for later in events[index + 1 :]
    )


def _informed_later_keep(events: list[Event], index: int, keep_flags: list[bool]) -> bool:
    current = events[index]
    needle = (current.target or "").strip()
    for later_index, later in enumerate(events[index + 1 :], start=index + 1):
        if not keep_flags[later_index]:
            continue
        haystack = " ".join([later.target, later.command, later.text, later.output])
        if needle and needle in haystack:
            return True
        if later.role in {"change", "verify"}:
            return True
    return False


def reconstruct(session: Session, redactions: RedactionReport | None = None) -> CallSheet:
    events = session.events
    judged: list[JudgedEvent | None] = [None] * len(events)
    keep_flags = [False] * len(events)

    last_success_change: dict[str, int] = {}
    for event in events:
        if event.kind == "tool" and event.succeeded and event.role == "change":
            last_success_change[_target_key(event)] = event.index

    # First pass: tool events.
    for event in events:
        i = event.index
        if event.kind != "tool":
            continue
        if event.failed:
            if _later_success_same_target(events, i):
                judged[i] = JudgedEvent(event, "pitfall", "failed, then a later retry on the same target succeeded")
            else:
                judged[i] = JudgedEvent(event, "pitfall", "dead end: the call failed and the run changed approach")
            continue
        if event.role == "change":
            if last_success_change.get(_target_key(event)) != i:
                judged[i] = JudgedEvent(event, "drop", "superseded by a later successful change to the same target")
                continue
            keep_flags[i] = True
            judged[i] = JudgedEvent(event, "keep", "successful change that survived to the end of the run")
            continue
        if event.role == "verify":
            keep_flags[i] = True
            judged[i] = JudgedEvent(event, "keep", "successful verification of the finished work")
            continue
        # inspect / other: decide after we know which later steps survive.
        judged[i] = JudgedEvent(event, "drop", "pending inspect")

    for event in events:
        i = event.index
        if event.kind != "tool" or event.failed or event.role in {"change", "verify"}:
            continue
        if _informed_later_keep(events, i, keep_flags) or _later_change_or_verify(events, i):
            # Drop inspects that only fed a dead end: if the next tool failed and a
            # different approach followed, keep the inspect only when a kept cue still needs it.
            next_tools = [later for later in events[i + 1 :] if later.kind == "tool"]
            if next_tools and next_tools[0].failed and not _informed_later_keep(events, i, keep_flags):
                judged[i] = JudgedEvent(event, "drop", "inspection that led into a dead end")
                continue
            keep_flags[i] = True
            judged[i] = JudgedEvent(event, "keep", "inspection that informed a later working cue")
        else:
            judged[i] = JudgedEvent(event, "drop", "inspection that did not feed a kept cue")

    # Assistant / user narration.
    for event in events:
        i = event.index
        if event.kind == "user":
            judged[i] = JudgedEvent(event, "drop", "the user prompt becomes the goal, not a cue")
            continue
        if event.kind != "assistant":
            continue
        prev_failed = i > 0 and events[i - 1].failed
        next_kept = any(keep_flags[j] for j in range(i + 1, min(i + 3, len(events))))
        if prev_failed and next_kept and event.text.strip():
            keep_flags[i] = True
            judged[i] = JudgedEvent(event, "keep", "recovery note after a missed cue")
        elif event.text.strip() and any(word in event.text.lower() for word in CONFIRM_WORDS) and i == len(events) - 1:
            judged[i] = JudgedEvent(event, "drop", "closing confirmation is rewritten as proof")
        else:
            judged[i] = JudgedEvent(event, "drop", "narration that is not required to replay the work")

    cues: list[Cue] = []
    pitfalls: list[Pitfall] = []
    proof: list[str] = []
    for item in judged:
        assert item is not None
        event = item.event
        if item.decision == "keep" and event.kind == "tool":
            if _is_secret_file(event):
                evidence = "Credential file present. Values withheld."
            else:
                evidence = _short(event.output or event.text)
            cues.append(Cue(number=len(cues) + 1, role=event.role, instruction=_instruction(event), evidence=evidence))
            if event.role == "verify" and evidence:
                proof.append(evidence)
        elif item.decision == "keep" and event.kind == "assistant":
            cues.append(
                Cue(
                    number=len(cues) + 1,
                    role="other",
                    instruction=_recovery_voice(_short(event.text, 220)),
                    evidence="Recovery note from the successful run.",
                )
            )
        elif item.decision == "pitfall":
            command = event.command or event.target or event.name or "the failed step"
            reason = _short(event.error or event.output or item.reason)
            pitfalls.append(Pitfall(instruction=f"Do not rely on `{command}`.", reason=reason))

    verify_events = [event for event in events if event.kind == "tool" and event.role == "verify"]
    if verify_events and verify_events[-1].failed:
        proof = ["A verification step failed. Re-run that check before trusting this skill."]
    elif not proof:
        proof.append("The source session was marked successful. Re-run the verification cue before trusting the skill.")

    when = session.goal.strip() or session.title
    return CallSheet(
        title=session.title,
        goal=session.goal,
        when_to_use=when,
        cues=cues,
        pitfalls=pitfalls,
        proof=proof,
        judged=[item for item in judged if item is not None],
        redactions=redactions or RedactionReport(),
        source=session.source,
    )
