# Understudy

Understudy watches a finished agent session and writes the call sheet another agent can follow.

A successful run is a performance. Some cues landed. Some were missed. The transcript still holds both, plus emails, tokens, and home-directory paths that belong off the reusable skill. Understudy reconstructs the path that actually worked, records the dead ends as warnings, and blacks out private strings before it writes `SKILL.md`.

```mermaid
flowchart LR
  In["Finished session\n(JSON / JSONL / transcript)"] --> P["Parse events"]
  P --> R["Redact secrets, emails,\nhome paths"]
  R --> J["Judge cues\n(keep · drop · pitfall)"]
  J --> Out["Reusable SKILL.md\n+ blackout report"]
```

No API key. No network. The demo is a bundled session.

## Why this exists

Agents already leave a trail: the command that failed, the log line that mattered, the edit that finally stuck. Understudy turns that trail into a skill the next agent can reuse, with the secrets that happened to be on screen stripped out.

Understudy is the understudy in the theater sense. It learns the role from the run that succeeded.

## How cue reconstruction works

Understudy stages the session:

1. **Parse** a JSON session, JSONL events, or a rehearsal transcript.
2. **Blackout** emails, tokens, credential assignments, URL passwords, and private home paths. Workspace paths become project-relative.
3. **Judge** every event:
   - a failed tool call is a missed cue
   - a later successful edit to the same file supersedes the earlier one
   - an inspection stays only if a later working cue still needs it
   - a recovery note stays only when it follows a miss and leads into a kept cue
4. **Write** a `SKILL.md` with working cues, missed cues, proof, and a blackout report.

`understudy explain` prints the keep / drop / pitfall decision for every event.

## Install

Python 3.10 or newer. No third-party runtime dependencies.

```bash
git clone https://github.com/ryan-67/understudy.git
cd understudy
python3 -m pip install -e .
```

Confirm the command is on your `PATH`, or run `python3 -m understudy`.

## Demo

The sample session restores a morning digest mailer. The transcript includes fake credentials, an on-call email, and a home-directory workspace. The demo runs offline and fails if any of those strings survive into the skill.

```bash
understudy demo
```

You should see the blackout counts, the private strings that were removed, and the call sheet. To write the skill to disk:

```bash
understudy demo -o /tmp/understudy-demo
```

The same files live in [`examples/`](examples/):

- [`examples/morning-digest.session.json`](examples/morning-digest.session.json) — the successful session
- [`examples/morning-digest.transcript.md`](examples/morning-digest.transcript.md) — the same story as a rehearsal transcript
- [`examples/morning-digest.SKILL.md`](examples/morning-digest.SKILL.md) — the skill Understudy writes

## Distill your own session

```bash
understudy distill path/to/session.json -o SKILL.md
understudy distill path/to/session.json --explain
understudy explain path/to/session.json
understudy redact path/to/session.json
```

The session outcome must be successful. Understudy exits with an error if the run failed or if no working cues survive. Shell commands are classified from the command text, so `tail` stays an inspection even when the tool name is `shell`.

### JSON session

```json
{
  "title": "Restore the morning digest mailer",
  "goal": "Get a clean send working again.",
  "outcome": "success",
  "workspace": "/Users/mira/nightly-digest",
  "events": [
    {"type": "user", "text": "The morning digest failed."},
    {
      "type": "tool",
      "name": "shell",
      "role": "change",
      "command": "sudo systemctl restart digest-mailer",
      "ok": false,
      "error": "Unit digest-mailer.service not found."
    },
    {
      "type": "tool",
      "name": "edit",
      "role": "change",
      "target": "config/digest.yml",
      "command": "set relay to relay.backup.examplecorp.com",
      "ok": true,
      "output": "config/digest.yml now uses relay.backup.examplecorp.com"
    }
  ]
}
```

`role` is `inspect`, `change`, or `verify`. If you omit it, Understudy infers a role from the tool name and command.

### Rehearsal transcript

```markdown
title: Restore the morning digest mailer
goal: Get a clean send working again.
outcome: success
workspace: /Users/mira/nightly-digest

## User
The morning digest failed.

## Tool: shell
role: change
command: sudo systemctl restart digest-mailer
ok: false
error: Unit digest-mailer.service not found.
```

## Example output

This is the skill produced from the sample session. The failed systemd restart and the retry against the dead relay are missed cues. The working path reads the log, switches the backup relay, and verifies the send. Fake secrets from the transcript are gone.

```markdown
# Restore the morning digest mailer

## Working cues

1. List the workspace root and note the files that belong to the job.
2. Read `.env` only to learn which settings exist. Keep every secret value on the local machine.
3. The systemd unit does not exist. Read the job logs and the digest config instead of guessing a service name.
4. Read `logs/digest.log` and name the failure in one sentence.
5. Read `config/digest.yml` and keep only the facts the next cue needs.
6. The primary relay is down. Point the job at backup_relay and keep credentials in the local env file.
7. Update `config/digest.yml` by running `set relay to relay.backup.examplecorp.com`.
8. Verify the fix with `python -m digest send --dry-run`.
9. Verify the fix with `python -m digest send`.

## Missed cues

- Do not rely on `sudo systemctl restart digest-mailer`. Unit digest-mailer.service not found.
- Do not rely on `python -m digest send --relay relay.internal`. SMTP timeout talking to relay.internal:587
```

The committed file in `examples/morning-digest.SKILL.md` is the full renderer output, including evidence and the blackout report.

## What gets blacked out

Understudy removes:

- email addresses
- bearer tokens, JWTs, and common provider-shaped tokens
- assignments such as `DIGEST_TOKEN=...`, `SMTP_PASSWORD=...`, and quoted values like `KEY="secret"`
- passwords inside URLs
- Unix and Windows home-directory paths

The sample session uses obviously fake values so the demo can show the removal. After `understudy demo`, none of those values remain in the skill.

Redaction is pattern-based. Review a skill before you publish it.

## Limitations

- Understudy reconstructs the recorded path. It does not re-run the task or invent missing steps.
- It needs a structured session or a rehearsal transcript. A raw chat dump with no tool results is refused because no working cues survive.
- Role inference is heuristic. Declare `inspect`, `change`, or `verify` when the command is ambiguous.
- A session marked successful is trusted. If a verification step failed, the skill says so and does not treat that check as proof.
- Pattern redaction can miss a secret that does not look like a secret, and it can over-redact a harmless string that does.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

CI installs the package, runs the tests on Python 3.10–3.12, and checks that the offline demo skill contains none of the sample's private strings.

## License

MIT. See [LICENSE](LICENSE).
