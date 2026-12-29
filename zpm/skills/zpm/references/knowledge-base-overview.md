# Knowledge Base Overview

Use `get_kb_overview` as the first read-only diagnostic or agent-bootstrap call. It combines default-memory predicate discovery, active TMS assumptions, snapshot metadata, persistence health and mounted segments in one response.

## CLI usage

Run from an initialized project:

```bash
zpm get-kb-overview
zpm get-kb-overview --sample-size 5
zpm get-kb-overview --sample-size 0
```

`sample_size` defaults to `2` and is clamped to `0..50`. Use `0` to return predicate counts and kinds without sample clauses. The command has no `--memory` option; the overview describes the active engine.

For MCP clients, send the same field in `tools/call`:

```yaml
method: tools/call
params:
  _meta:
    io.modelcontextprotocol/protocolVersion: "2026-07-28"
    io.modelcontextprotocol/clientInfo:
      name: example
      version: "1.0"
    io.modelcontextprotocol/clientCapabilities: {}
  name: get_kb_overview
  arguments:
    sample_size: 0
```

## Response shape

The tool returns JSON inside `result.content[0].text`:

```json
{
  "predicates": [{
    "functor": "task_status",
    "arity": 2,
    "kind": "fact",
    "count": 2,
    "samples": ["task_status(f017, done)", "task_status(f018, blocked)"]
  }],
  "assumptions": {"count": 1, "names": ["planned"]},
  "snapshots": {"count": 1, "latest": "before_deploy", "latest_at": "2026-05-17T10:42:11Z"},
  "persistence": {"wal_pending": 2, "healthy": true},
  "mounts": {"available": true, "count": 1, "items": [{"name": "default", "scope": "project", "mode": "rw"}]},
  "truncated": false
}
```

- `predicates` includes user-defined static clauses loaded from the default segment's `knowledge.pl` and runtime assertions in that same engine. It does not inspect other mounted segments.
- `predicates[].kind` is `fact`, `rule`, or `both`; `count` includes static and runtime clauses; `samples` contains rendered facts and `Head :- Body` rules.
- Built-in and internal predicates are omitted. Predicate names are escaped during introspection, so quoted or punctuation-containing names cannot execute embedded Prolog.
- `assumptions.names` is sorted and deduplicated. It reports names, not the facts supported by each assumption.
- `snapshots.latest_at` is the latest snapshot file's ISO-8601 UTC modification time.
- `persistence.healthy` is false when persistence is degraded, disabled or unavailable; `wal_pending` is a best-effort scan.
- `mounts.available` is false when the memory registry is not initialized; in that case `count` is `0` and `items` is empty.
- `truncated` is true when the 64 KiB output budget caused sample reduction.

The overview always reflects the active default engine. Use [schema discovery](schema-discovery.md) with `--memory <name>` or the MCP `memory` parameter for a named segment, including a read-only mount. If introspection fails, the tool returns an execution error; it does not report an empty `predicates` array.

## Diagnostic workflows

### Inventory a large knowledge base

```bash
zpm get-kb-overview --sample-size 0 | jq '{predicates: [.predicates[] | {functor, kind, count}], persistence: .persistence}'
```

Then request samples only when a predicate needs investigation:

```bash
zpm get-kb-overview --sample-size 5 | jq '.predicates[] | select(.functor == "task_status")'
```

### Check assumptions and durability

```bash
zpm get-kb-overview --sample-size 0 | jq '{assumptions, persistence, snapshots}'
```

If `persistence.healthy` is false, do not claim that writes will survive restart. Use `get-persistence-status` for the dedicated persistence diagnostic and inspect startup warnings.

### Bootstrap an agent session

Use the compact form as initial context, then query only the predicates relevant to the task:

```bash
zpm get-kb-overview --sample-size 0 |
  jq '{predicates: [.predicates[].functor], assumptions: .assumptions.names, persistence_healthy: .persistence.healthy}'
```

Use `query-logic` to inspect facts or evaluate rules. Use [schema discovery](schema-discovery.md) when you need a segment-specific schema rather than a whole active-engine snapshot.

## Output budget

The response is capped at 64 KiB. When it would exceed the budget, ZPM reduces sample depth across predicates and sets `truncated: true`; it preserves predicate and health metadata. Start with `--sample-size 0` when the overview is used as compact LLM context.
