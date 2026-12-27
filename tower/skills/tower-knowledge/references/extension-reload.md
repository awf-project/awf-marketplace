# Live extension reload

Use live reload only for a running sidecar whose manifest declares `reload = "stateless"`.
Configure all four reload bounds; a partial section leaves reload unavailable. Reload is
zero-downtime: the active generation continues serving until a compatible replacement is
initialized, alive, caught up, and ready to commit.

## Configure

```toml
[extensions]
disabled = []

[extensions.reload]
operation_timeout_secs = 30
initialize_timeout_secs = 10
drain_timeout_secs = 10
event_buffer_capacity = 256
```

Each timeout must be a positive integer. `event_buffer_capacity` must be positive. Unknown
keys fail configuration validation. Do not expect `[extensions].request_timeout_secs` to fill
missing reload fields. Restart the daemon after changing configuration.

The protocol-level intent is:

```yaml
extension_reload:
  enabled: true
  policy: stateless
  active_generation: keep_until_candidate_ready
  failure_isolation: preserve_active_generation
```

## Call the MCP tool

```json
{
  "name": "tower_extension_reload",
  "arguments": {"extension": "ast"}
}
```

The `extension` value is the manifest name, not a path or executable name. The tool rejects
an empty value. Treat transport success as insufficient: inspect the structured response.

```yaml
reload_response:
  outcome: activated
  extension: ast
  active_build: <digest>
  previous_build: <digest>
  active_generation: <generation>
  previous_generation: <generation>
  reason: null
  restart_required: false
```

Outcomes are `activated`, `rejected`, `aborted`, or `reload_not_configured`. Rejected results
include a stable `reason.code`; contract mismatches also identify `reason.field`. Responses
may include active and previous build/generation identifiers. Operational telemetry omits
request contents, workspace contents, paths, argv, and other private candidate data.

## Lifecycle and safety

The coordinator performs these phases in order:

1. Inspect the active target and reject unknown, disabled, quarantined, unsupported, stopped,
   state-owned, or concurrently reloading extensions.
2. Fence admission and pin an immutable candidate executable/source snapshot.
3. Initialize the candidate within `initialize_timeout_secs`; check liveness.
4. Validate the candidate contract against identity, protocol, reload policy, permissions,
   capabilities, events, tool set, tool descriptions, and schemas.
5. Catch up buffered events within the operation budget, then drain old-generation work within
   `drain_timeout_secs`.
6. Commit the new generation and resume admission; retire and clean up the previous generation
   within the remaining bounded cleanup budget.

Cancellation aborts the transition and reaps candidate processes. Daemon shutdown cancels
reload coordination. Candidate crashes, initialization failures/timeouts, contract mismatch,
buffer overflow, drain deadline, generation races, and cleanup failures are explicit reasons;
they do not silently become successful activations. If preparation, validation, catch-up, or
drain fails, keep routing to the active generation whenever it is still valid.

Concurrent clients share one daemon and one reload admission gate. Do not issue a second reload
for the same extension while one is in progress. After `activated`, refresh any client-side
tool registry from the returned generation; after `rejected` or `aborted`, continue using the
active generation and act on `reason` before retrying.
