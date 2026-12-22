# Schema Discovery

Use schema discovery to inventory user-defined predicates in one mounted memory before querying, updating, or delegating work. It includes clauses loaded from `knowledge.pl` and runtime assertions. Discovery is read-only and works for both `rw` and `ro` mounts.

## Choose the tool

- Use `get_kb_overview` for a compact bootstrap of the `default` memory plus assumptions, snapshots, mounts, and persistence health. It has no memory selector.
- Use `get_knowledge_schema` for the complete predicate inventory of a selected segment. Pass `memory` explicitly for a named mount.

Both tools filter built-in and internal predicates. Counts include static and runtime fact/rule clauses. A predicate's kind is `fact`, `rule`, or `both`; samples render facts as `Head` and rules as `Head :- Body`.

## MCP discovery

Discover the tool schema before calling it, then select the segment:

```yaml
method: tools/call
params:
  _meta:
    io.modelcontextprotocol/protocolVersion: "2026-07-28"
    io.modelcontextprotocol/clientInfo:
      name: example
      version: "1.0"
    io.modelcontextprotocol/clientCapabilities: {}
  name: get_knowledge_schema
  arguments:
    memory: reference_corpus
```

Omit `memory` to inspect `default`:

```yaml
method: tools/call
params:
  _meta:
    io.modelcontextprotocol/protocolVersion: "2026-07-28"
    io.modelcontextprotocol/clientInfo:
      name: example
      version: "1.0"
    io.modelcontextprotocol/clientCapabilities: {}
  name: get_knowledge_schema
  arguments: {}
```

The response is JSON in `result.content[0].text`:

```yaml
predicates:
  - name: auth_owner
    arity: 2
    type: fact
    count: 2
total: 1
```

The same predicate can combine a static clause and a runtime assertion; `count` includes both. Discovery does not mutate the segment or cross its isolation boundary.

## CLI discovery

Run the command from an initialized project. Use `--memory` for a mounted segment and inspect JSON with `jq`:

```yaml
steps:
  - name: Discover the default segment
    shell: bash
    run: zpm get-knowledge-schema --format json
  - name: Discover a read-only segment
    shell: bash
    run: |
      set -euo pipefail
      zpm get-knowledge-schema --memory reference_corpus --format json |
        jq '.[0] | fromjson | {predicates, total}'
```

A read-only mount is a valid discovery target. Do not switch to a writable segment merely to inspect its schema.

## Safety and failures

Predicate names are escaped before introspection. Quoted names and names containing punctuation are treated as atom data; never build a discovery goal by interpolating an untrusted name into Prolog source.

If the selected segment is unmounted, its engine is unavailable, or predicate introspection fails, the tool returns an execution error with `isError: true`. Do not treat an error as an empty schema:

```yaml
result:
  isError: true
  content:
    - type: text
      text: "ExecutionFailed: Prolog engine is not initialized"
```

After an error, inspect mount state and engine/persistence health before making claims about missing predicates. See [memory segments](memory-segments.md) for mount lifecycle and [knowledge-base overview](knowledge-base-overview.md) for default-memory diagnostics.
