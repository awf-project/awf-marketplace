# Agent memory

Use the precedence-selected `agent_memory` sidecar for project-scoped durable context. Public
tools are namespaced as `tower_memory_*`; the sidecar is not a general database or filesystem
interface. The host owns a capability-gated, opaque namespace with bounded scans and conditional
transactions.

## Discovery and authorization

Select the `agent_memory` manifest using normal extension precedence: global, then workspace-local
with same-name local overrides, or an explicit directory that replaces the normal search path.
Grant storage only when that selected manifest declares `agent_memory_storage`:

```toml
name = "agent_memory"
command = ["agent_memory_extension"]

[capabilities]
required = ["agent_memory_storage"]
```

Do not authorize storage from an executable name, path, installation scope, or colocated binary.
Reject storage declarations from unrelated extension names. Derive the namespace from the
canonical workspace identity and selected extension name. A local `agent_memory` override thus
shares the project's existing memory with its global predecessor; changing the installation
scope alone does not create a new project namespace.

The selection policy can be summarized as:

```yaml
selected_manifest:
  name: agent_memory
  required_capabilities: [agent_memory_storage]
namespace:
  workspace_identity: canonical
  extension_name: agent_memory
local_override: shares_project_namespace
```

See [extensions](extensions.md) for discovery paths and installation matching.

## Storage unavailable

The host skips spawning an extension when it cannot provide agent-memory storage. It logs one
warning naming the extension and the reason, then returns an application error to its tool calls.
Do not treat this as a protocol fault or a quarantine strike; the capability-selection rule above
is unchanged.

```yaml
error:
  code: -32008
  reason: not_declared # not_declared | not_permitted | workspace_identity_unavailable
application_error: true
counts_toward_quarantine: false
```

Interpret reasons as follows:

- `not_declared`: the selected `agent_memory` manifest does not declare `agent_memory_storage`.
- `not_permitted`: storage was declared by another extension, not by the selected `agent_memory`
  manifest.
- `workspace_identity_unavailable`: Tower cannot resolve the canonical workspace root needed for
  the memory namespace.

Use the reason to repair discovery, manifest capabilities, or workspace resolution. Do not retry
tool calls as a way to recover from a protocol failure, and do not infer authorization from a
successful extension process start.

## Choose a workflow

| Need | Tool | Follow-up |
|---|---|---|
| Store one finding or decision | `tower_memory_remember` | Check `durable: true` before reporting success |
| Find relevant records | `tower_memory_search` or `tower_memory_context_for_task` | Call `tower_memory_get` for selected IDs |
| Inspect events in a bounded interval | `tower_memory_timeline` | Use returned cursor for the next page |
| Read known records | `tower_memory_get` | Batch IDs in one request |
| Revise a record | `tower_memory_update` | Supply each record's `expected_revision` |
| Logically delete records | `tower_memory_forget` | Supply each record's `expected_revision` |

Search and task-context results are compact and omit bodies. Treat `next_cursor` as opaque and
page with a small `limit` or `response_bytes`; retrieve only the IDs needed for the task.

## Remember

Use a stable idempotency key and classify the outcome with one record type. Put evidence in the
body and repository locations in `provenance.paths`:

```yaml
name: tower_memory_remember
arguments:
  idempotency_key: turn-example-observation
  record:
    title: Agent-memory storage is host-owned
    body: The sidecar receives namespaced transactional storage through authorized host calls.
    record_type: observation
    provenance:
      paths: [crates/core_engine/src/ports/agent_memory_storage.rs]
      pull_request: awf-project/tower#46
      source_client: codex
```

The response includes `id`, `revision`, `persistence_mode`, `durable_data_unavailable`, and
`durable`. Report a write as durable only when `durable` is true. Retry the identical request
with the same idempotency key after an uncertain result; do not generate a new record first.

Allowed `record_type` values are `observation`, `decision`, `bugfix`, `review_rule`, `task_note`,
and `session_summary`. Keep records concise and omit secrets. Privacy-rule changes are not
retroactive; external providers and backups may retain earlier data.

## Search, context, and retrieval

```yaml
name: tower_memory_search
arguments:
  query: host-owned storage authorization
  filters:
    paths: [crates/core_engine]
    record_types: [observation, decision]
  page:
    limit: 5
```

```yaml
name: tower_memory_context_for_task
arguments:
  query: how should this extension persist project context?
  filters:
    branches: [main]
  page:
    limit: 6
```

```yaml
name: tower_memory_get
arguments:
  ids: [memory-record-id-1, memory-record-id-2]
```

Use `tower_memory_get` only after selecting IDs from compact search/context hits, or when IDs
are already known. Batch retrieval preserves the request order and returns per-item outcomes.

## Timeline

Use one bounded anchor. A window is half-open (`from` included, `to` excluded); a record anchor
uses bounded `before`/`after` counts; a query anchor starts from matching records:

```yaml
name: tower_memory_timeline
arguments:
  anchor:
    kind: window
    from: "2026-01-01T00:00:00Z"
    to: "2026-02-01T00:00:00Z"
  page:
    limit: 20
```

Apply `filters` to bound the event set. Follow `next_cursor`; never assume a first page is the
complete timeline.

## Update and forget

Updates and logical deletion are optimistic-concurrency operations. Read the current `revision`
first and send it as `expected_revision`; refresh the record and retry if the revision changed.

```yaml
name: tower_memory_update
arguments:
  items:
    - id: memory-record-id-1
      expected_revision: "3"
      record:
        title: Updated storage boundary
        body: Host authorization remains required for every storage operation.
        record_type: decision
        provenance:
          paths: [crates/core_engine/src/adapters/extension/sidecar.rs]
```

```yaml
name: tower_memory_forget
arguments:
  items:
    - id: memory-record-id-1
      expected_revision: "4"
```

`forget` is logical deletion, not forensic erasure. Backups and configured providers can retain
data. Update responses expose `durable`; require it to be true for every successful item before
claiming a durable update.

## Configuration and failure handling

Enable and configure the host-owned `[agent_memory]` section in the effective configuration;
use the workspace `.tower/config.toml` to override user defaults. Use the installed schema for
exact storage, limit, privacy, and provider field names. Durable and
in-memory startup policies are explicit choices. Provider enrichment is optional and should be
disabled unless its data-sharing boundary is approved.

Restart the daemon after changes. Wait for capability readiness before calling the tools, and inspect `persistence_mode` and
`durable_data_unavailable` in every response. Transport success can still contain a typed
storage or provider failure.
