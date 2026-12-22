# History and Attempt Lineage

## Model

Treat a workflow lineage and an execution attempt as different identities:

| Field | Meaning |
|-------|---------|
| `id` | Unique ID for this execution attempt; use it to identify one history row. |
| `workflow_id` | Stable ID shared by the initial run and every resume. |
| `attempt` | Ordinal attempt within the workflow lineage. |
| `resumed_from_id` | The predecessor attempt ID; omitted for the initial attempt. |

Audit records, domain events, and OTLP spans expose the same resume parent as `parent_attempt_id`; see [Audit Trail - Attempt correlation](audit-trail.md#attempt-correlation). Use `resumed_from_id` for history JSON and `parent_attempt_id` when joining telemetry.

Every resume allocates a new attempt before execution. Never use an attempt ID as the workflow identity when you need the latest state or want to continue the lineage.

## Resume behavior

Keep the workflow definition unchanged; lineage is runtime metadata attached to persisted execution records.

```yaml
name: resumable-deploy
inputs:
  - name: environment
    type: string
    required: true
states:
  initial: deploy
  deploy:
    type: step
    command: test -n "{{.inputs.environment}}"
    on_success: done
    on_failure: failed
  done:
    type: terminal
    status: success
  failed:
    type: terminal
    status: failure
```

Use the stable workflow ID from history when listing or resuming:

```bash
awf history --workflow-id 7b2c0000-0000-0000-0000-000000000001 --limit 50
awf status 7b2c0000-0000-0000-0000-000000000001
awf resume 7b2c0000-0000-0000-0000-000000000001 --from current
```

`awf resume --list` groups records by `workflow_id` and selects the latest attempt. Status uses the live session when present; otherwise it selects the greatest persisted attempt for the stable workflow ID.

## Exit-code isolation between attempts

When `awf resume` allocates an attempt, clear the copied exit code before saving the new attempt. Normalize and persist the resumed result independently; never overwrite the predecessor's terminal code.

Use a failing command that can become successful after a resume:

```yaml
name: resumable-check
states:
  initial: work
  work:
    type: step
    command: test -f ready
    on_success: done
    on_failure: failed
  done:
    type: terminal
    status: success
  failed:
    type: terminal
    status: 7
```

After the first attempt fails with code `7`, create `ready` and run `awf resume <workflow-id> --from work`. The original history and audit records remain `failed`/`7`; the new attempt records `completed`/`0` in history and `success`/`0` in the audit trail. A retry that fails with another code records that new code only on the resumed attempt.

## History output

Text history shows the workflow ID, attempt ordinal, and predecessor ID. JSON history exposes the same values:

```json
{
  "id": "3f9a1c2d-0e4b-47f8-b123-9d8e7c6b5a4f",
  "workflow_id": "7b2c0000-0000-0000-0000-000000000001",
  "attempt": 2,
  "resumed_from_id": "550e8400-e29b-41d4-a716-446655440000",
  "workflow_name": "resumable-deploy",
  "status": "failed"
}
```

Filter by `--workflow-id` to inspect all attempts in one lineage. Filter by `--workflow` to match the workflow name across lineages.

## Persistence invariants

- Persist the attempt identity before executing steps.
- Enforce uniqueness on `(workflow_id, attempt)`.
- Treat replay of the same attempt and identical record as success; reject conflicting replay.
- Finalize completed, failed, cancelled, and resumed attempts exactly once.
- During `awf serve` shutdown, cancel active executions and wait up to 5 seconds for their own terminal records. Persist executions still running at the deadline as `failed` with reason `server shut down before the execution finished`, using tracked workflow metadata and `attempt: 1`.
- Migrate legacy SQLite history records without discarding readable history.
- Serialize concurrent resume lifecycle work per workflow so two resumes cannot allocate the same attempt.
- Attach telemetry, audit, transcript, and plugin-event resources to the newly allocated attempt only after durable allocation; preserve the child lineage for nested workflows.
