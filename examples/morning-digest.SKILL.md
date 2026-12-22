---
name: restore-the-morning-digest-mailer
description: The 6am digest did not go out. Get a clean send working again without copying credentials into notes.
source: understudy
---

# Restore the morning digest mailer

Call sheet written by Understudy from a finished session. Follow the cues in order.

## When the understudy is called

The 6am digest did not go out. Get a clean send working again without copying credentials into notes.

## Working cues

1. List the workspace root and note the files that belong to the job.
   - Evidence from the successful run: config/ logs/ digest.py .env
2. Read `.env` only to learn which settings exist. Keep every secret value on the local machine.
   - Evidence from the successful run: Credential file present. Values withheld.
3. The systemd unit does not exist. Read the job logs and the digest config instead of guessing a service name.
   - Evidence from the successful run: Recovery note from the successful run.
4. Read `logs/digest.log` and name the failure in one sentence.
   - Evidence from the successful run: 06:00:11 timeout talking to relay.internal:587 06:00:12 digest send aborted
5. Read `config/digest.yml` and keep only the facts the next cue needs.
   - Evidence from the successful run: schedule: 06:00 relay: relay.internal backup_relay: relay.backup.examplecorp.com from: [redacted-email]
6. The primary relay is down. Point the job at backup_relay and keep credentials in the local env file.
   - Evidence from the successful run: Recovery note from the successful run.
7. Update `config/digest.yml` by running `set relay to relay.backup.examplecorp.com`.
   - Evidence from the successful run: config/digest.yml now uses relay.backup.examplecorp.com
8. Verify the fix with `python -m digest send --dry-run`.
   - Evidence from the successful run: dry-run ok: 18 messages rendered, relay.backup.examplecorp.com accepted the handshake
9. Verify the fix with `python -m digest send`.
   - Evidence from the successful run: sent 18 digest messages through relay.backup.examplecorp.com

## Missed cues

- Do not rely on `sudo systemctl restart digest-mailer`. Failed to restart digest-mailer.service: Unit digest-mailer.service not found.
- Do not rely on `python -m digest send --relay relay.internal`. SMTP timeout talking to relay.internal:587

## Proof the run succeeded

- dry-run ok: 18 messages rendered, relay.backup.examplecorp.com accepted the handshake
- sent 18 digest messages through relay.backup.examplecorp.com

## Blackout

Private values from the source session were removed before this call sheet was written.
- emails: 3
- tokens: 0
- secrets: 3
- local paths: 4

## How to reuse this

Give this file to the next agent with the new task. Ask it to follow the working cues,
skip the missed cues, and stop if a verification step fails.
