# Workspace event replay

Tower persists workspace change metadata in a workspace event journal. Use it when a consumer
must resume after a daemon restart or recover after missed delivery. The journal is workspace-
isolated, ordered, and durable; it contains no file contents, diffs, or secrets.

## Configure retention

Set the policy in `.tower/config.toml`:

```toml
[workspace_events]
max_retained_events = 10000
max_subscribers = 256
subscriber_inactivity_secs = 2592000
```

Defaults are 10,000 events, 256 subscriber checkpoints, and 2,592,000 seconds (30 days) of
subscriber inactivity. All values must be positive and representable; unknown keys, zero, and
overflow values fail configuration loading. Omit the table to use the defaults.

Event history and subscriber checkpoints are bounded independently. Pruning old events does not
wait for every subscriber to acknowledge them, and inactive checkpoints are eligible for removal.
Do not treat an empty replay page as proof that no change occurred; handle a history gap explicitly.

## Subscriber protocol

Register a stable subscriber ID for the canonical workspace, then replay from its acknowledged
cursor (or an explicit cursor). Advance acknowledgement only after processing returned events:

```yaml
subscriber:
  id: semantic-index
  register:
    cursor: null
  replay:
    after: null
    limit: 100
  acknowledge:
    cursor: 42
```

The checkpoint tracks `delivered_cursor` and `acknowledged_cursor` separately. Acknowledgements are
monotonic and cannot exceed the delivered cursor. Use `next_cursor` and `has_more` to page in order;
do not manufacture cursors or acknowledge before the durable append succeeds.

Each event contains a stable ID, workspace-local cursor, normalized workspace-relative path,
`created`/`updated`/`deleted` kind, optional content version, timestamp, and origin:
`tower_mutation`, `external_watcher`, or `startup_reconciliation`.

## Recover gaps

Replay returns either a page or a typed history gap. A gap means the requested position is no
longer usable because event history was pruned or subscriber state expired/missing:

```yaml
history_gap:
  kind: history_pruned # or subscriber_state_missing
  requested_after: 12
  oldest_available: 37
  recovery_cursor: 36
```

Replay from the supplied `recovery_cursor`, then reconcile the consumer's materialized state with
the current workspace before accepting the new checkpoint. Never silently restart at the head,
reuse a cursor from another workspace, or convert a gap into a successful empty page.

## Publication and durability rules

- Record committed Tower mutations and watcher/reconciliation changes in commit order before live
  fan-out.
- Flush the durable store before reporting an append as successful or advancing a cursor.
- Keep event IDs and cursors scoped to the canonical workspace; callers do not choose workspace
  identity.
- Suppress only duplicate create/update/delete echoes whose committed version is known to match;
  preserve unversioned changes and lifecycle transitions.
- Keep the in-memory and Sled stores behaviorally identical; verify ordering, replay, retention,
  isolation, concurrency, and invalid-request contracts against both.

The journal supports recovery across daemon restarts. It does not change extension activation:
live event subscribers still require eager activation, and a lazy extension cannot subscribe
merely because the journal exists. See [watcher and LSP events](watcher-events.md) for live
delivery and [extensions](extensions.md) for activation readiness.
