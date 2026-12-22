# MCP Tools Reference

## Protocol

- **Transport**: STDIO (stdin/stdout)
- **Protocol version**: `2026-07-28`
- **Server name**: `zpm`
- **Server version**: reported by `server/discover`

## Server Capabilities

The discovery response advertises the following capabilities.

| Capability | Supported | Details |
|------------|-----------|---------|
| Tools | yes | `listChanged: true` |
| Resources | no | — |
| Prompts | no | — |

## Lifecycle

Start the server with the `serve` subcommand — running the binary without arguments does not start the MCP server:

```sh
zpm serve
```

Send a discovery request before calling tools. Do not send an `initialize` request or an initialization notification. The server accepts empty `params` for discovery.

```json
{"jsonrpc":"2.0","id":1,"method":"server/discover","params":{}}
```

Check `result.supportedVersions` and `result.capabilities`. Read the server name and version from `result._meta["io.modelcontextprotocol/serverInfo"]`. Include the selected protocol version and client metadata in `params._meta` on each subsequent tool request. Close stdin to end the server process.

Use this metadata on every independent `tools/list` and `tools/call` request. Do not rely on state from a previous request:

```yaml
params:
  _meta:
    io.modelcontextprotocol/protocolVersion: "2026-07-28"
    io.modelcontextprotocol/clientInfo:
      name: example
      version: "1.0"
    io.modelcontextprotocol/clientCapabilities: {}
```

Tool calls are complete when the JSON-RPC response contains `result.content`. Treat `result.isError: true` as a completed tool call whose content describes the failure; do not retry it as an unacknowledged request. Successful calls omit `isError` or set it to `false`.

## Tool Discovery

Send `tools/list` to retrieve the tool schemas. Each stdio request occupies one line.

```json
{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientInfo":{"name":"example","version":"1.0"},"io.modelcontextprotocol/clientCapabilities":{}}}}
```

The response lists all registered tools with their input schemas. To refresh the project instruction table, follow [MCP guidance synchronization](cli.md#synchronize-project-mcp-guidance).

## Registered Tools

| Tool | Write | Description |
|------|-------|-------------|
| `echo` | no | Connectivity test; echoes a message |
| `remember_fact` | yes | Assert a Prolog fact into the knowledge base |
| `define_rule` | yes | Assert a Prolog rule (`Head :- Body`) into the knowledge base |
| `query_logic` | no | Execute a Prolog goal; returns all variable bindings as a JSON array |
| `trace_dependency` | no | Traverse transitive dependencies via `path/2` rules; returns reachable node names |
| `verify_consistency` | no | Query all `integrity_violation/N` predicates; returns constraint breaches as JSON |
| `explain_why` | no | Reconstruct the proof chain for a fact via `clause/2`; returns a nested proof tree |
| `get_knowledge_schema` | no | Introspect the selected memory; returns all user-defined predicates with arity and clause type |
| `find_predicate_references` | no | Locate rule-body, direct-fact, TMS-assumption, and optional cross-memory references to a predicate |
| `rename_predicate` | yes | Atomically rename a functor across facts, rules, TMS justifications, and optionally cross-memory references |
| `forget_fact` | yes | Retract the first matching fact from the knowledge base; single-retract semantics |
| `clear_context` | yes | Retract matching facts in one memory |
| `update_fact` | yes | Atomic retract+assert; replaces `old_fact` with `new_fact`; returns `ExecutionFailed` if old fact absent |
| `upsert_fact` | yes | Match by functor+first argument, retract all matches, assert new fact; always succeeds |
| `assume_fact` | yes | Assert a fact under a named assumption; stores justification metadata for TMS tracking |
| `get_belief_status` | no | Query whether a belief is currently supported and which assumptions justify it |
| `get_justification` | no | List all facts currently supported by a given named assumption |
| `list_assumptions` | no | Enumerate all active assumptions and the facts each one supports |
| `retract_assumption` | yes | [Retract one named assumption](#retract_assumption) |
| `retract_assumptions` | yes | [Retract assumptions matching a glob](#retract_assumptions) |
| `save_snapshot` | yes | Create a named point-in-time snapshot of the knowledge base |
| `restore_snapshot` | yes | Replace the selected memory with a named snapshot |
| `list_snapshots` | no | List all available snapshots with metadata |
| `get_kb_overview` | no | Summarize predicates, assumptions, snapshots, mounts and persistence |
| [`check_kb_initialized`](initialization-diagnostic.md) | no | Diagnose whether a project's knowledge base needs initialization |
| `get_persistence_status` | no | Query journal size, last snapshot name, and operational mode (durable / degraded) |
| `create_memory` | yes | Provision a new on-disk memory segment (`.zpm/kb/<name>/`); does not mount |
| `mount_memory` | yes | Mount a segment (`rw` or `ro`) with its own engine |
| `unmount_memory` | yes | Flush WAL, unload segment, remove from manifest; cannot unmount `default` |
| `list_memories` | no | List all mounted segments with scope and mode |

Clause mutations are journaled to the target memory's WAL when persistence is active. Use `get_persistence_status` to check durability. See [persistence architecture](architecture.md#adr-0003-knowledge-base-persistence-via-wal-and-snapshots).

## Memory parameter

Pass `memory` to select the target for memory-aware tools.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `memory` | string | no | Name of a mounted segment to target. Default: `default`. |

In [`tools/list`](#tool-discovery), check `inputSchema.properties.memory.type == "string"` and verify that `inputSchema.required` omits `memory`. The following tools advertise the description `Target memory segment (optional, defaults to default memory)`.

| Tools | Required fields apart from the selector |
|-------|-----------------------------------------|
| `query_logic` | `goal` |
| `explain_why`, `get_belief_status` | `fact` |
| `trace_dependency` | `start_node` |
| `get_justification` | `assumption` |
| `save_snapshot`, `restore_snapshot` | `name` |
| `verify_consistency`, `list_assumptions`, `get_knowledge_schema`, `find_predicate_references`, `list_snapshots` | None |
| `rename_predicate` | `old_functor`, `new_functor` |

Clause and assumption mutations also advertise optional `memory`, with tool-specific descriptions. `get_kb_overview`, `echo`, and `get_persistence_status` have no selector.

- Confirm names with `list_memories`. Most tools error on an unmounted selector. See [query errors](#query_logic), [schema discovery](#get_knowledge_schema), and the [snapshot listing fallback](#list_snapshots).
- Writes to a `ro`-mounted segment return `ExecutionFailed` with stderr text `memory '<name>' is read-only`.
- For top-level query selectors, see [cross-memory queries](memory-segments.md#cross-memory-queries).

```json
{
  "jsonrpc": "2.0",
  "id": 100,
  "method": "tools/call",
  "params": {
    "_meta": {
      "io.modelcontextprotocol/protocolVersion": "2026-07-28",
      "io.modelcontextprotocol/clientInfo": {"name": "example", "version": "1.0"},
      "io.modelcontextprotocol/clientCapabilities": {}
    },
    "name": "remember_fact",
    "arguments": {
      "fact": "rationale(api_v2, security)",
      "memory": "design_decisions"
    }
  }
}
```

See [mount lifecycle](memory-segments.md#lifecycle) and [CLI arguments](cli.md#argument-convention).

## Echo

Assert-free connectivity probe. Useful for verifying the server is reachable before issuing write operations.

**Annotations**: read-only, idempotent, non-destructive.

### Input Schema

```json
{
  "type": "object",
  "properties": {
    "message": {
      "type": "string",
      "description": "The message to echo"
    }
  },
  "required": ["message"]
}
```

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "echo",
    "arguments": {
      "message": "Hello, world!"
    }
  }
}
```

### Response (Success)

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Hello, world!"
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## remember_fact

Assert a Prolog fact into the in-memory knowledge base via `assertz/1`. Facts persist for the duration of the engine session (process lifetime). Calling `remember_fact` multiple times with the same fact appends duplicate clauses; use with care.

**Annotations**: not read-only, not idempotent, not non-destructive.

### Input Schema

```json
{
  "type": "object",
  "properties": {
    "fact": {
      "type": "string",
      "description": "A Prolog fact to assert, without trailing period (e.g. \"human(socrates)\")"
    }
  },
  "required": ["fact"]
}
```

- `fact` must be non-null and non-empty.
- Do not include a trailing `.` — the tool appends it before calling `assertz`.
- The fact must be a valid Prolog term. Invalid syntax causes an engine error returned as `isError: true`.

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "method": "tools/call",
  "params": {
    "name": "remember_fact",
    "arguments": {
      "fact": "human(socrates)"
    }
  }
}
```

### Response (Success)

```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Asserted: human(socrates)"
      }
    ]
  }
}
```

### Response (Error — missing or empty argument)

```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

### Response (Error — engine failure)

If the Prolog engine rejects the term (syntax error, etc.):

```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "ExecutionFailed",
        "isError": true
      }
    ]
  }
}
```

## define_rule

Assert a Prolog rule (`Head :- Body`) into the knowledge base via `assertz/1`. The tool constructs the rule from the two arguments and wraps it as `assertz((Head :- Body)).` before passing it to the engine.

**Annotations**: not read-only, not idempotent, not non-destructive.

### Input Schema

```json
{
  "type": "object",
  "properties": {
    "head": {
      "type": "string",
      "description": "The rule head (e.g. \"mortal(X)\")"
    },
    "body": {
      "type": "string",
      "description": "The rule body (e.g. \"human(X)\")"
    }
  },
  "required": ["head", "body"]
}
```

- Both `head` and `body` must be non-null and non-empty.
- The tool validates that parentheses in `head` and `body` are balanced before calling the engine.
- `head` must not contain `:-`; the tool constructs `Head :- Body` itself.

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 4,
  "method": "tools/call",
  "params": {
    "name": "define_rule",
    "arguments": {
      "head": "mortal(X)",
      "body": "human(X)"
    }
  }
}
```

### Response (Success)

```json
{
  "jsonrpc": "2.0",
  "id": 4,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Asserted rule: mortal(X) :- human(X)"
      }
    ]
  }
}
```

### Response (Error — missing or empty argument)

```json
{
  "jsonrpc": "2.0",
  "id": 4,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

### Response (Error — invalid Prolog syntax)

```json
{
  "jsonrpc": "2.0",
  "id": 4,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Invalid Prolog syntax in rule: unbalanced parentheses",
        "isError": true
      }
    ]
  }
}
```

## query_logic

Execute a Prolog goal in one memory engine. Returns all solutions as a JSON array of variable-binding objects. Read-only and idempotent; does not modify the knowledge base.

**Annotations**: read-only, idempotent, non-destructive.

### Input Schema

```json
{
  "type": "object",
  "properties": {
    "goal": {
      "type": "string",
      "description": "A Prolog goal to execute, without trailing period (e.g. \"mortal(X)\")"
    },
    "memory": {
      "type": "string",
      "description": "Target memory segment (optional, defaults to default memory)"
    }
  },
  "required": ["goal"]
}
```

- `goal` must be non-null and non-empty.
- Do not include a trailing `.`.
- Select the engine with `memory` or a [top-level segment selector](memory-segments.md#cross-memory-queries).

Route a query to the mounted `design_decisions` segment after running the [segment setup](memory-segments.md#cli-usage). Send the YAML request as JSON over MCP.

```yaml
jsonrpc: "2.0"
id: 101
method: tools/call
params:
  name: query_logic
  arguments:
    goal: "design_decisions:rationale(X,Y)"
```

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 5,
  "method": "tools/call",
  "params": {
    "name": "query_logic",
    "arguments": {
      "goal": "mortal(X)"
    }
  }
}
```

### Response (Success — solutions found)

Each object in the array maps variable names to their bound values.

```json
{
  "jsonrpc": "2.0",
  "id": 5,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "[{\"X\":\"socrates\"}]"
      }
    ]
  }
}
```

### Response (Success — no solutions)

```json
{
  "jsonrpc": "2.0",
  "id": 5,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "[]"
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 5,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

### Response (Error — unmounted memory or engine unavailable)

An explicit unmounted selector reports `Memory not mounted: <name>`. An unavailable default engine can return `ExecutionFailed`.

```json
{
  "jsonrpc": "2.0",
  "id": 5,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "ExecutionFailed",
        "isError": true
      }
    ]
  }
}
```

## trace_dependency

Find transitive dependents of a reference node using `path/2` in the selected memory. Returns a JSON array of dependency names (strings). Read-only and idempotent.

**Annotations**: read-only, idempotent, non-destructive.

`path/2` rules must be present in the knowledge base before calling this tool. Put the reference node in the second argument. For example, `path(b,a)` and `path(c,a)` make `b` and `c` available when the tool queries `path(X,a)`.

### Input Schema

```json
{
  "type": "object",
  "properties": {
    "start_node": {
      "type": "string",
      "description": "Reference atom to trace via path(X, StartNode)."
    },
    "memory": {
      "type": "string",
      "description": "Target memory segment (optional, defaults to default memory)"
    }
  },
  "required": ["start_node"]
}
```

- `start_node` must be non-null and non-empty.
- `path/2` rules must be loaded before calling; an empty graph returns `[]`, not an error.

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 6,
  "method": "tools/call",
  "params": {
    "name": "trace_dependency",
    "arguments": {
      "start_node": "a"
    }
  }
}
```

### Response (Success — dependencies found)

```json
{
  "jsonrpc": "2.0",
  "id": 6,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "[\"b\",\"c\"]"
      }
    ]
  }
}
```

### Response (Success — no dependencies / empty graph)

```json
{
  "jsonrpc": "2.0",
  "id": 6,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "[]"
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 6,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## verify_consistency

Queries all `integrity_violation/N` predicates loaded in the knowledge base and returns every constraint breach as a structured JSON object. An empty violations array means no constraints are violated; this is not an error.

Accepts an optional `scope` argument to scope the check. If omitted, all integrity violations in the knowledge base are checked. Handles null args and engine-unavailable paths explicitly.

### Input Schema

```json
{
  "type": "object",
  "properties": {
    "scope": {
      "type": "string",
      "description": "Optional scope pattern for filtering violation predicates"
    },
    "memory": {
      "type": "string",
      "description": "Target memory segment (optional, defaults to default memory)"
    }
  },
  "required": []
}
```

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 7,
  "method": "tools/call",
  "params": {
    "name": "verify_consistency",
    "arguments": {}
  }
}
```

### Response (Success — no violations)

```json
{
  "jsonrpc": "2.0",
  "id": 7,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\"violations\":[]}"
      }
    ]
  }
}
```

### Response (Success — violations found)

```json
{
  "jsonrpc": "2.0",
  "id": 8,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\"violations\":[{\"predicate\":\"integrity_violation\",\"args\":[\"duplicate_id\"]}]}"
      }
    ]
  }
}
```

### Response (Error — engine unavailable)

```json
{
  "jsonrpc": "2.0",
  "id": 9,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "EngineUnavailable",
        "isError": true
      }
    ]
  }
}
```

## explain_why

Reconstructs the deduction chain for any Prolog fact by recursively querying `clause/2`. Returns a structured proof tree as nested JSON. Accepts an optional `max_depth` argument to truncate deeply recursive proofs.

Returns an empty `proof` array when the fact cannot be proven (no matching clauses). Returns `isError: true` when the required `fact` argument is missing.

### Input Schema

```json
{
  "type": "object",
  "properties": {
    "fact": {
      "type": "string",
      "description": "The Prolog fact or goal to explain (no trailing period)."
    },
    "max_depth": {
      "type": "integer",
      "description": "Optional maximum recursion depth for proof tree traversal."
    },
    "memory": {
      "type": "string",
      "description": "Target memory segment (optional, defaults to default memory)"
    }
  },
  "required": ["fact"]
}
```

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 10,
  "method": "tools/call",
  "params": {
    "name": "explain_why",
    "arguments": { "fact": "mortal(socrates)" }
  }
}
```

### Response (Success — proven)

```json
{
  "jsonrpc": "2.0",
  "id": 10,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\"fact\":\"mortal(socrates)\",\"proof\":[{\"via\":\"mortal(X) :- human(X)\",\"premises\":[{\"fact\":\"human(socrates)\",\"proof\":[]}]}]}"
      }
    ]
  }
}
```

### Response (Success — not provable)

```json
{
  "jsonrpc": "2.0",
  "id": 11,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\"fact\":\"mortal(plato)\",\"proof\":[]}"
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 12,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## get_knowledge_schema

Introspects the selected memory. Discover all user-defined predicates from static clauses loaded from that segment's `knowledge.pl` and runtime assertions, then count fact and rule clauses to determine whether each predicate is defined by facts only, rules only, or both. Built-ins and internal predicates are filtered. Predicate names are escaped before introspection so quoted or punctuation-containing atoms are inspected as data, never executed as embedded Prolog.

### Input Schema

```json
{
  "type": "object",
  "properties": {
    "memory": {
      "type": "string",
      "description": "Target memory segment (optional, defaults to default memory)"
    }
  },
  "required": []
}
```

### Request

Find `get_knowledge_schema` in [tool discovery](#tool-discovery) before sending this request as JSON over MCP. Mount and populate `feature_auth` in the server’s project. Use the setup commands from the [schema discovery guide](schema-discovery.md). Pass `{}` as arguments to inspect `default`; pass `memory` to inspect another mounted segment, including a `ro` mount. An unmounted selector or failed introspection returns an execution error.

```yaml
jsonrpc: "2.0"
id: 13
method: tools/call
params:
  name: get_knowledge_schema
  arguments:
    memory: feature_auth
```

### Response (Success — predicates found)

```json
{
  "jsonrpc": "2.0",
  "id": 13,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\"predicates\":[{\"name\":\"auth_owner\",\"arity\":2,\"type\":\"fact\",\"count\":2}],\"total\":1}"
      }
    ]
  }
}
```

### Response (Success — empty knowledge base)

```json
{
  "jsonrpc": "2.0",
  "id": 13,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\"predicates\":[],\"total\":0}"
      }
    ]
  }
}
```

### Response (Error — introspection failed)

```json
{
  "jsonrpc": "2.0",
  "id": 13,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "ExecutionFailed: Prolog engine is not initialized",
        "isError": true
      }
    ]
  }
}
```

## find_predicate_references

Locate every usage of a predicate in the selected memory: direct facts, rule heads and bodies, nested callable terms, TMS assumption justifications, and (by default) module-qualified cross-memory calls. Set `memory` to `__all__` to aggregate all mounted segments. Cross-memory references are included by default; set `include_cross_memory_refs` to `false` to omit module-qualified calls. Rename planning and this tool use the same deterministic occurrence inventory.

### Input schema

```json
{
  "type": "object",
  "properties": {
    "functor": {"type": "string", "description": "Predicate functor name"},
    "arity": {"type": "integer", "description": "Exact arity; omit to match every arity"},
    "memory": {"type": "string", "description": "Target segment, defaulting to default; use __all__ for every mounted segment"},
    "include_cross_memory_refs": {"type": "boolean", "description": "Include module-qualified references; defaults to true"}
  },
  "required": ["functor"]
}
```

### Request

```yaml
jsonrpc: "2.0"
id: 15
method: tools/call
params:
  name: find_predicate_references
  arguments:
    functor: task_status
    arity: 2
    memory: __all__
    include_cross_memory_refs: true
```

### Response (found or not found)

The embedded `result.content[0].text` value is JSON. A missing predicate is a successful empty result, not an error.

```json
{
  "target": "task_status/2",
  "memory": "__all__",
  "rules": [
    {"head": "active_work(_,_)", "body": "task_status(X, in_progress)", "memory": "default"}
  ],
  "direct_facts_count": 2,
  "facts_referenced_in_assumptions": [
    {"assumption": "sprint_planning", "fact": "task_status(f024, in_progress)", "memory": "default"}
  ],
  "cross_memory_refs": [
    {"head": "verify_critical(_)", "body": "default:task_status(X, critical)", "memory": "audit", "qualifier": "default"}
  ]
}
```

| Field | Type | Meaning |
|-------|------|---------|
| `target` | string | Requested functor, or `functor/arity` when `arity` is provided |
| `memory` | string | Selected segment or `__all__` |
| `rules` | array | Rules containing the target in a head or body, including nested callable terms; each item has `head`, `body`, and owning `memory` |
| `direct_facts_count` | integer | Number of matching fact clauses; aggregates segments for `__all__` |
| `facts_referenced_in_assumptions` | array | Matching TMS facts with `assumption`, `fact`, and owning `memory` |
| `cross_memory_refs` | array | Module-qualified references with rule fields plus owning `memory` and target `qualifier` |

Use the result before refactoring: update every returned rule and direct fact, inspect assumption-backed facts, and review cross-memory qualifiers. Re-run the search after the change and expect no stale references. The tool returns `InvalidArguments` for a missing or invalid `functor`/`arity`, `Memory not mounted: <name>` for an unavailable segment, and `Prolog engine is not initialized` when the selected engine is unavailable.

## get_kb_overview

Return one read-only JSON snapshot of the default memory. It combines predicate discovery, active assumptions, snapshot metadata, persistence health and mounted segments, replacing several bootstrap calls with one round-trip. Predicate discovery includes static clauses loaded from `knowledge.pl` and runtime assertions in `default`; it does not inspect other mounted segments. The tool has no `memory` selector.

**Annotations**: read-only, idempotent, non-destructive.

### Input Schema

```json
{
  "type": "object",
  "properties": {
    "sample_size": {
      "type": "integer",
      "description": "Number of sample clauses per predicate (default: 2, max: 50)"
    }
  },
  "required": []
}
```

`sample_size` defaults to `2`. Clamp values below `0` to `0` and values above `50` to `50`. Set it to `0` to omit clause samples.

### Request

```yaml
jsonrpc: "2.0"
id: 14
method: tools/call
params:
  name: get_kb_overview
  arguments:
    sample_size: 2
```

### Response (Success)

The embedded `text` value is JSON:

```json
{
  "predicates": [
    {
      "functor": "parent",
      "arity": 2,
      "kind": "fact",
      "count": 2,
      "samples": ["parent(tom, bob)", "parent(bob, sue)"]
    },
    {
      "functor": "ancestor",
      "arity": 2,
      "kind": "rule",
      "count": 1,
      "samples": ["ancestor(X, Y) :- parent(X, Y)"]
    }
  ],
  "assumptions": {"count": 1, "names": ["infra_healthy"]},
  "snapshots": {"count": 1, "latest": "before_refactor", "latest_at": "2026-05-17T10:42:11Z"},
  "persistence": {"wal_pending": 2, "healthy": true},
  "mounts": {"available": true, "count": 1, "items": [{"name": "default", "scope": "project", "mode": "rw"}]},
  "truncated": false
}
```

The JSON-RPC envelope contains the snapshot as `result.content[0].text`:

```yaml
jsonrpc: "2.0"
id: 14
result:
  content:
    - type: text
      text: '{"predicates":[],"assumptions":{"count":0,"names":[]},"snapshots":{"count":0,"latest":null,"latest_at":null},"persistence":{"wal_pending":0,"healthy":false},"mounts":{"available":false,"count":0,"items":[]},"truncated":false}'
```

### Response Fields

| Field | Type | Meaning |
|-------|------|---------|
| `predicates` | array | User-defined predicates from the default memory's static clauses and runtime assertions; built-ins and system predicates are excluded. |
| `predicates[].functor` | string | Predicate name. |
| `predicates[].arity` | integer | Number of arguments. |
| `predicates[].kind` | string | `fact`, `rule`, or `both`. |
| `predicates[].count` | integer | Total static and runtime fact/rule clauses. |
| `predicates[].samples` | array of string | Up to `sample_size` rendered clauses; facts are `Head`, rules are `Head :- Body`. |
| `assumptions.count` | integer | Number of active TMS assumptions. |
| `assumptions.names` | array of string | Sorted, deduplicated assumption names. |
| `snapshots.count` | integer | Number of persisted snapshots. |
| `snapshots.latest` | string or null | Latest snapshot name, or `null` if none. |
| `snapshots.latest_at` | string or null | Latest snapshot mtime as an ISO-8601 UTC timestamp, or `null`. |
| `persistence.wal_pending` | integer | Best-effort count of unflushed WAL entries. |
| `persistence.healthy` | boolean | `true` only when the persistence manager is active. |
| `mounts.available` | boolean | Whether the memory registry is initialized. |
| `mounts.count` | integer | Number of mounted segments. |
| `mounts.items` | array | Mounted segments with `name`, `scope`, and `mode` (`rw` or `ro`). |
| `truncated` | boolean | `true` when the 64 KiB output budget reduced samples. The tool reduces samples across predicates before dropping breadth. |

### Errors and limits

- If engine or predicate introspection fails, return an execution error with the failure detail. Do not return an empty predicate list for a failed inspection.
- Keep `sample_size` at `0` for large knowledge bases or agent bootstrapping. The total output budget is 64 KiB; the handler reduces sample depth until the response fits.
- Treat `persistence.healthy: false` as degraded, disabled or unavailable persistence. Use `get_persistence_status` when the standalone persistence contract is needed.

See the [knowledge-base overview guide](knowledge-base-overview.md) for diagnostic workflows and CLI examples. Use [`get_knowledge_schema`](#get_knowledge_schema) when you need only a segment-specific predicate inventory, and `query_logic` when you need matching facts or rule results.

## rename_predicate

Atomically rename a Prolog functor across matching facts, rule heads and bodies, nested callable terms, and TMS justifications. Set `dry_run` to preview the same deterministic impact report without mutation. Qualified cross-memory references are always inspected; set `propagate_cross_memory_refs` to rewrite them in writable mounted segments.

**Annotations**: write, not idempotent, destructive.

### Input schema

```json
{
  "type": "object",
  "properties": {
    "old_functor": {"type": "string", "description": "Current valid Prolog atom"},
    "new_functor": {"type": "string", "description": "New valid Prolog atom; must not already exist with the same arity"},
    "arity": {"type": "integer", "description": "Exact arity; required when the old functor has multiple arities"},
    "memory": {"type": "string", "description": "Writable target segment; defaults to default"},
    "dry_run": {"type": "boolean", "description": "Report impact without mutation; defaults to false"},
    "propagate_cross_memory_refs": {"type": "boolean", "description": "Rewrite qualified refs in writable mounted segments; defaults to false"}
  },
  "required": ["old_functor", "new_functor"]
}
```

### Request

```yaml
jsonrpc: "2.0"
id: 20
method: tools/call
params:
  name: rename_predicate
  arguments:
    old_functor: task_status
    new_functor: feature_status
    arity: 2
    memory: default
    dry_run: true
    propagate_cross_memory_refs: false
```

### Success response

The JSON in `result.content[0].text` has this shape for both dry runs and committed renames:

```json
{
  "renamed_facts": 2,
  "rewritten_rule_bodies": 1,
  "affected_rule_ids": ["active_work(X)"],
  "cross_memory_impact": {
    "rewritten": [],
    "warnings": [],
    "skipped_readonly": []
  },
  "is_error": false
}
```

| Field | Type | Meaning |
|-------|------|---------|
| `renamed_facts` | integer | Matching facts renamed in the target memory |
| `rewritten_rule_bodies` | integer | Rules whose bodies referenced the old functor |
| `affected_rule_ids` | array | Rewritten rule heads as strings; textual body diffs are not returned |
| `cross_memory_impact.rewritten` | array | Segments changed when propagation is enabled; entries contain `memory` and `rules_updated` |
| `cross_memory_impact.warnings` | array | Writable segments left unchanged when propagation is disabled; entries contain `memory`, `refs`, and reason `propagate_cross_memory_refs=false` |
| `cross_memory_impact.skipped_readonly` | array | Read-only segments left unchanged; entries contain `memory`, `refs`, and reason `read-only` |
| `is_error` | boolean | `false` on success |

### Cross-memory example

```json
{
  "renamed_facts": 5,
  "rewritten_rule_bodies": 3,
  "affected_rule_ids": ["process_work(X)"],
  "cross_memory_impact": {
    "rewritten": [{"memory": "audit", "rules_updated": 1}],
    "warnings": [],
    "skipped_readonly": [{"memory": "archive", "refs": 3, "reason": "read-only"}]
  },
  "is_error": false
}
```

### Errors

The tool returns an error result with `isError: true` before mutation for invalid arguments, self-renames, protected ISO operators, name collisions, ambiguous arity, an unmounted segment, or a read-only target. Typical messages identify the relevant functor, arity, or memory, for example:

```text
Ambiguous arity for task_status; detected arities: 1, 2. Specify arity parameter.
Cannot rename: feature_status/2 already exists in memory 'default'
Cannot rename in read-only memory: archive
Cannot rename ISO operator: is/2
InvalidArguments
```

An old functor with no matching clauses is a successful zero-count no-op. A committed rename is all-or-nothing across affected writable memories; failed writes, WAL flushes, or process crashes are recovered through the durable transaction coordinator, leaving either the complete rename or the prior state. Other server processes refresh stale mounted state before subsequent tool work. See [rename predicate guide](rename-predicate.md) for CLI workflows and guardrail examples.

## forget_fact

Retract the first fact in the knowledge base that unifies with the given pattern, using `retract/1` wrapped in `once/1` for deterministic single-retract semantics. Returns `ExecutionFailed` when no matching fact exists. Does not remove rules (clauses with a body).

**Annotations**: not read-only, not idempotent, destructive.

### Input Schema

```json
{
  "type": "object",
  "properties": {
    "fact": {
      "type": "string",
      "description": "A Prolog fact to retract, without trailing period (e.g. \"human(socrates)\")"
    }
  },
  "required": ["fact"]
}
```

- `fact` must be non-null and non-empty.
- Do not include a trailing `.`.
- Only the first matching clause is removed. Call multiple times to remove duplicates.
- Use `clear_context` for bulk removal of all facts matching a predicate pattern.

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 14,
  "method": "tools/call",
  "params": {
    "name": "forget_fact",
    "arguments": {
      "fact": "human(socrates)"
    }
  }
}
```

### Response (Success)

```json
{
  "jsonrpc": "2.0",
  "id": 14,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Retracted: human(socrates)"
      }
    ]
  }
}
```

### Response (Error — fact not found)

```json
{
  "jsonrpc": "2.0",
  "id": 14,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "ExecutionFailed",
        "isError": true
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 14,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## clear_context

Retract all facts in the selected writable memory that unify with the category pattern. Identical predicates in other memories are unaffected.

**Annotations**: not read-only, not idempotent, destructive.

### Input Schema

```json
{
  "type": "object",
  "properties": {
    "category": {
      "type": "string",
      "description": "A Prolog term pattern for bulk retraction (e.g. \"human(_)\" removes all human/1 facts)"
    },
    "memory": {
      "type": "string",
      "description": "Target mounted memory segment (default: default)"
    }
  },
  "required": ["category"]
}
```

- `category` must be non-null and non-empty.
- Use wildcard arguments (`_`) to match any term: `human(_)` retracts all `human/1` facts.
- A valid request succeeds even with zero matches. An unmounted or read-only target returns a tool error.
- Use `forget_fact` when single-retract (first-match, deterministic) semantics are required.

### Request

Send as JSON over MCP after mounting `clear_demo` read-write. See the [CLI setup and isolation check](memory-segments.md#clear-one-segment).

```yaml
jsonrpc: "2.0"
id: 15
method: tools/call
params:
  name: clear_context
  arguments:
    category: "clear_demo_fact(_)"
    memory: clear_demo
```

### Response (Success — facts cleared)

```json
{
  "jsonrpc": "2.0",
  "id": 15,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Cleared: clear_demo_fact(_)"
      }
    ]
  }
}
```

### Response (Success — no matching facts)

Always returns success per ISO `retractall/1` semantics:

```json
{
  "jsonrpc": "2.0",
  "id": 15,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Cleared: unknown_predicate(_)"
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 15,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## update_fact

Atomically retracts `old_fact` and asserts `new_fact`. Returns `ExecutionFailed` without modifying the knowledge base when `old_fact` is not found.

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `old_fact` | string | yes | Prolog fact to retract (no trailing `.`) |
| `new_fact` | string | yes | Prolog fact to assert in its place (no trailing `.`) |

- Both arguments must be non-null and non-empty.
- Functor and arity of `old_fact` and `new_fact` may differ.
- The operation is atomic: either both retract and assert succeed, or neither takes effect.

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 16,
  "method": "tools/call",
  "params": {
    "name": "update_fact",
    "arguments": {
      "old_fact": "human(socrates)",
      "new_fact": "human(plato)"
    }
  }
}
```

### Response (Success)

```json
{
  "jsonrpc": "2.0",
  "id": 16,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Updated: human(socrates) -> human(plato)"
      }
    ]
  }
}
```

### Response (Error — old fact not found)

```json
{
  "jsonrpc": "2.0",
  "id": 16,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "ExecutionFailed",
        "isError": true
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 16,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## upsert_fact

Matches by functor and first argument via `retractall/1`, then asserts the new fact via `assertz/1`. Always succeeds — inserts if no match exists, replaces if one or more matches exist.

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `fact` | string | yes | Prolog fact to upsert (no trailing `.`) |

- Argument must be non-null and non-empty.
- The match key is functor + first argument; all facts sharing that key are removed before assertion.
- Calling twice with the same functor+first-arg leaves exactly one fact in the knowledge base.

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 17,
  "method": "tools/call",
  "params": {
    "name": "upsert_fact",
    "arguments": {
      "fact": "age(socrates, 70)"
    }
  }
}
```

### Response (Success — replaced)

```json
{
  "jsonrpc": "2.0",
  "id": 17,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Upserted: age(socrates, 70)"
      }
    ]
  }
}
```

### Response (Success — inserted, no prior match)

Same shape as the replace response; the tool does not distinguish insert from replace in the success text:

```json
{
  "jsonrpc": "2.0",
  "id": 17,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Upserted: age(socrates, 70)"
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 17,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## assume_fact

Assert a fact under a named assumption with justification tracking. The assumption name and the asserted fact are stored as Prolog metadata, enabling belief propagation and grouped retraction.

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `assumption` | string | yes | Name of the assumption group (e.g. `"hypothesis_1"`) |
| `fact` | string | yes | Prolog fact to assert (no trailing `.`) |

- Both arguments must be non-null and non-empty.
- Use an unquoted Prolog atom matching `^[a-z][A-Za-z0-9_]*$`, such as `hypothesis_1` or `sensorA_2`. Invalid names return `InvalidArguments`.
- Asserting the same fact under two different assumptions creates two justification records.

### Request

Send as JSON over MCP.

```yaml
jsonrpc: "2.0"
id: 18
method: tools/call
params:
  name: assume_fact
  arguments:
    assumption: hypothesis_1
    fact: flies(tweety)
```

### Response (Success)

```json
{
  "jsonrpc": "2.0",
  "id": 18,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Assumed: flies(tweety) under assumption 'hypothesis_1'"
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 18,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## get_belief_status

Query whether a belief is currently supported and which assumptions justify it.

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `fact` | string | yes | Prolog fact to query (no trailing `.`) |
| `memory` | string | no | [Mounted segment](#memory-parameter) |

- `fact` must be non-null and non-empty.
- Returns supported state based on current justification records; retracting an assumption may change the result.

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 19,
  "method": "tools/call",
  "params": {
    "name": "get_belief_status",
    "arguments": { "fact": "flies(tweety)" }
  }
}
```

### Response (Success — belief supported)

```json
{
  "jsonrpc": "2.0",
  "id": 19,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\"supported\":true,\"assumptions\":[\"hypothesis_1\"]}"
      }
    ]
  }
}
```

### Response (Success — belief not supported)

```json
{
  "jsonrpc": "2.0",
  "id": 19,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\"supported\":false,\"assumptions\":[]}"
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 19,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## get_justification

List all facts currently supported by a given named assumption.

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `assumption` | string | yes | Name of the assumption to query |
| `memory` | string | no | [Mounted segment](#memory-parameter) |

- Apply the [assumption atom rules](#assume_fact). Invalid names return `InvalidArguments`.
- Returns an empty array when no facts are currently under the named assumption.

### Request

Send as JSON over MCP after the [assume_fact example](#assume_fact).

```yaml
jsonrpc: "2.0"
id: 20
method: tools/call
params:
  name: get_justification
  arguments:
    assumption: hypothesis_1
```

### Response (Success — facts found)

```json
{
  "jsonrpc": "2.0",
  "id": 20,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "[\"flies(tweety)\"]"
      }
    ]
  }
}
```

### Response (Success — no facts under assumption)

```json
{
  "jsonrpc": "2.0",
  "id": 20,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "[]"
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 20,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## list_assumptions

Enumerate all active assumptions and the facts each one supports.

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `memory` | string | no | [Mounted segment](#memory-parameter) |

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 21,
  "method": "tools/call",
  "params": {
    "name": "list_assumptions",
    "arguments": {}
  }
}
```

### Response (Success — assumptions found)

```json
{
  "jsonrpc": "2.0",
  "id": 21,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "[{\"assumption\":\"hypothesis_1\",\"facts\":[\"flies(tweety)\"]},{\"assumption\":\"default_rules\",\"facts\":[\"mortal(X)\"]}]"
      }
    ]
  }
}
```

### Response (Success — no active assumptions)

```json
{
  "jsonrpc": "2.0",
  "id": 21,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "[]"
      }
    ]
  }
}
```

## retract_assumption

Retract a named assumption and remove facts that lose their last justification. Facts supported by another assumption remain queryable.

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `assumption` | string | yes | Name of the assumption to retract |

- Apply the [assumption atom rules](#assume_fact). Invalid names return `InvalidArguments`.
- If the assumption is absent, handle `result.isError: true` and the message `Unknown assumption '<name>'`. Repeating a successful retraction can return this error.
- Read the success count as facts removed. A known assumption can remove zero facts if other assumptions still support them. See [WAL batching](architecture.md#wal-locking-and-recovery).

### Request

Send as JSON over MCP after the [assume_fact example](#assume_fact) in a disposable project. Repeat with a new request ID to exercise the unknown-assumption response.

```yaml
jsonrpc: "2.0"
id: 22
method: tools/call
params:
  name: retract_assumption
  arguments:
    assumption: hypothesis_1
```

### Response (Success)

```json
{
  "jsonrpc": "2.0",
  "id": 22,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Retracted assumption 'hypothesis_1': 1 fact(s) removed"
      }
    ]
  }
}
```

### Response (Error — assumption not found)

```json
{
  "jsonrpc": "2.0",
  "id": 122,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Unknown assumption 'hypothesis_1'"
      }
    ],
    "isError": true
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 22,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## retract_assumptions

Bulk-retract assumptions whose names match a glob and remove facts that lose their last justification.

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `pattern` | string | yes | Glob pattern to match assumption names (e.g. `"hypothesis_*"`) |

- Use a pattern matching `^[a-z*?][A-Za-z0-9_*?]*$`. Invalid patterns return `InvalidArguments`.
- `*` matches zero or more characters. `?` matches one character.
- A valid pattern with no matches succeeds with count 0. See [WAL batching](architecture.md#wal-locking-and-recovery).

### Request

Send as JSON over MCP after running the [assume_fact example](#assume_fact) again. Repeat with a new request ID to verify the zero-match response.

```yaml
jsonrpc: "2.0"
id: 23
method: tools/call
params:
  name: retract_assumptions
  arguments:
    pattern: "hypothesis_?"
```

### Response (Success — assumptions matched)

```json
{
  "jsonrpc": "2.0",
  "id": 23,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Retracted pattern 'hypothesis_?': 1 assumption(s) removed"
      }
    ]
  }
}
```

### Response (Success — no assumptions matched)

```json
{
  "jsonrpc": "2.0",
  "id": 123,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Retracted pattern 'hypothesis_?': 0 assumption(s) removed"
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 23,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## save_snapshot

Create a named point-in-time snapshot of the selected memory. ZPM writes a unique staging file, loads the closed candidate in a fresh Prolog engine, and renames it into place only after validation succeeds. The snapshot then becomes the new replay base on the next process startup; subsequent WAL entries are layered on top of it during recovery.

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | yes | Snapshot identifier. Reusing the name overwrites the checkpoint in this memory. |
| `memory` | string | no | Target mounted segment. Defaults to `default`. |

- `name` must be non-null and non-empty.
- Use a name other than `knowledge` or `knowledge.pl`. Both names are reserved for the segment base file.
- Check persistence before relying on the checkpoint.
- If serialization or fresh-engine validation fails, the candidate is removed and the previous snapshot, active WAL, and archived journals remain in place. Treat `ExecutionFailed` as a failed save, not as permission to delete the memory directory; see [snapshot recovery](snapshot-recovery.md) for older malformed snapshots.

### Request

Send as JSON over MCP with `feature_auth` mounted and persistence active.

```yaml
jsonrpc: "2.0"
id: 24
method: tools/call
params:
  name: save_snapshot
  arguments:
    name: auth_checkpoint
    memory: feature_auth
```

### Response (Success)

```json
{
  "jsonrpc": "2.0",
  "id": 24,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Snapshot 'auth_checkpoint' saved successfully."
      }
    ]
  }
}
```

### Response (Error — reserved name in durable mode)

```json
{
  "jsonrpc": "2.0",
  "id": 24,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "ExecutionFailed",
        "isError": true
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 24,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## restore_snapshot

Replace the selected memory’s in-memory knowledge with the named snapshot. Saved dynamic predicates are immediately queryable and visible in schema counts, including when restoring into an engine that has already processed mutations. See [snapshot loading and startup recovery](architecture.md#adr-0003-knowledge-base-persistence-via-wal-and-snapshots).

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | yes | Snapshot identifier. See [reserved names](#save_snapshot). |
| `memory` | string | no | Target mounted segment. Defaults to `default`. |

- `name` must be non-null and non-empty.
- Confirm that the snapshot exists before restoring. A missing or malformed file returns `ExecutionFailed` and can leave the engine cleared.
- Reserved names are rejected before the engine is cleared.

### Request

Send as JSON over MCP after saving the checkpoint above.

```yaml
jsonrpc: "2.0"
id: 25
method: tools/call
params:
  name: restore_snapshot
  arguments:
    name: auth_checkpoint
    memory: feature_auth
```

### Response (Success)

```json
{
  "jsonrpc": "2.0",
  "id": 25,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Snapshot 'auth_checkpoint' restored successfully."
      }
    ]
  }
}
```

### Verify restored knowledge

Before saving the example checkpoint, seed `feature_auth` with `remember_fact` using `fact: "checkpoint_probe(saved)"`. After restoring, send these as separate JSON requests over MCP. Expect a binding of `saved` for `X` and a clause count of 1 for `checkpoint_probe/1` in a fresh segment.

```yaml
- jsonrpc: "2.0"
  id: 125
  method: tools/call
  params:
    name: query_logic
    arguments:
      goal: checkpoint_probe(X)
      memory: feature_auth
- jsonrpc: "2.0"
  id: 126
  method: tools/call
  params:
    name: get_knowledge_schema
    arguments:
      memory: feature_auth
```

### Response (Error — missing or malformed snapshot)

```json
{
  "jsonrpc": "2.0",
  "id": 25,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "ExecutionFailed",
        "isError": true
      }
    ]
  }
}
```

### Response (Error — missing argument)

```json
{
  "jsonrpc": "2.0",
  "id": 25,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

## list_snapshots

Enumerate all snapshots known to the persistence layer with their metadata. Read-only.

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `memory` | string | no | [Mounted segment](#memory-parameter) |

### Request

Send as JSON over MCP after [saving the named checkpoint](#save_snapshot).

```yaml
jsonrpc: "2.0"
id: 26
method: tools/call
params:
  name: list_snapshots
  arguments:
    memory: feature_auth
```

### Response (Success — snapshots found)

```json
{
  "jsonrpc": "2.0",
  "id": 26,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Snapshots: [auth_checkpoint.pl, knowledge.pl]"
      }
    ]
  }
}
```

### Response (Success — no snapshots)

```json
{
  "jsonrpc": "2.0",
  "id": 26,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Snapshots: []"
      }
    ]
  }
}
```

## get_persistence_status

Report the operational state of the persistence layer. Use to confirm durability before relying on WAL recovery, or to diagnose why a `save_snapshot` returned `ExecutionFailed`.

### Input Schema

No arguments. Pass an empty object `{}`.

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 27,
  "method": "tools/call",
  "params": {
    "name": "get_persistence_status",
    "arguments": {}
  }
}
```

### Response (Success — durable)

```json
{
  "jsonrpc": "2.0",
  "id": 27,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\"mode\":\"durable\",\"journal_entries\":128,\"last_snapshot\":\"before_migration\",\"last_sequence\":170}"
      }
    ]
  }
}
```

### Response (Success — degraded)

```json
{
  "jsonrpc": "2.0",
  "id": 27,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\"mode\":\"degraded\",\"journal_entries\":0,\"last_snapshot\":null,\"last_sequence\":0}"
      }
    ]
  }
}
```

## create_memory

Provision a new memory segment on disk. Creates `.zpm/kb/<name>/` and writes a `knowledge.pl` header. Does not mount the segment — call `mount_memory` afterward to make it addressable.

**Annotations**: not read-only, not idempotent, destructive (allocates on-disk state).

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | yes | Segment name; must match `[a-z][a-z0-9_]*` (valid Prolog atom). |
| `scope` | string | no | `project` (default) or `global`. |

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 28,
  "method": "tools/call",
  "params": {
    "name": "create_memory",
    "arguments": { "name": "design_decisions" }
  }
}
```

### Response (Success)

```json
{
  "jsonrpc": "2.0",
  "id": 28,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Created memory: design_decisions"
      }
    ]
  }
}
```

### Response (Error — invalid name)

```json
{
  "jsonrpc": "2.0",
  "id": 28,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "InvalidArguments",
        "isError": true
      }
    ]
  }
}
```

### Response (Error — already exists)

```json
{
  "jsonrpc": "2.0",
  "id": 28,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "ExecutionFailed",
        "isError": true
      }
    ]
  }
}
```

## mount_memory

Start the segment’s engine, recover its persistence, and persist its presence in `.zpm/mounts.json` so it auto-mounts on subsequent startups.

**Annotations**: not read-only, not idempotent, destructive (mutates manifest).

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | yes | Segment name (must already exist on disk). |
| `mode` | string | no | `rw` (default) or `ro`. |

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 29,
  "method": "tools/call",
  "params": {
    "name": "mount_memory",
    "arguments": { "name": "design_decisions", "mode": "ro" }
  }
}
```

### Response (Success)

```json
{
  "jsonrpc": "2.0",
  "id": 29,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Mounted memory: design_decisions (ro)"
      }
    ]
  }
}
```

### Response (Error — segment does not exist)

```json
{
  "jsonrpc": "2.0",
  "id": 29,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "ExecutionFailed",
        "isError": true
      }
    ]
  }
}
```

## unmount_memory

Flush the segment's WAL, release its engine, and remove it from `.zpm/mounts.json`. Unmounting `default` is rejected.

**Annotations**: not read-only, not idempotent, destructive.

### Input Schema

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | yes | Segment name to unmount. |

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 30,
  "method": "tools/call",
  "params": {
    "name": "unmount_memory",
    "arguments": { "name": "design_decisions" }
  }
}
```

### Response (Success)

```json
{
  "jsonrpc": "2.0",
  "id": 30,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Unmounted memory: design_decisions"
      }
    ]
  }
}
```

### Response (Error — attempt to unmount default)

```json
{
  "jsonrpc": "2.0",
  "id": 30,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "ExecutionFailed",
        "isError": true
      }
    ]
  }
}
```

## list_memories

Enumerate all currently mounted segments along with their scope and mode. Read-only.

### Input Schema

No arguments. Pass an empty object `{}`.

### Request

```json
{
  "jsonrpc": "2.0",
  "id": 31,
  "method": "tools/call",
  "params": {
    "name": "list_memories",
    "arguments": {}
  }
}
```

### Response (Success — segments mounted)

```json
{
  "jsonrpc": "2.0",
  "id": 31,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "[{\"name\":\"default\",\"scope\":\"project\",\"mode\":\"rw\"},{\"name\":\"design_decisions\",\"scope\":\"project\",\"mode\":\"ro\"}]"
      }
    ]
  }
}
```

### Response (Success — only default mounted)

```json
{
  "jsonrpc": "2.0",
  "id": 31,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "[{\"name\":\"default\",\"scope\":\"project\",\"mode\":\"rw\"}]"
      }
    ]
  }
}
```

## End-to-End Example

Assert facts and rules, then query and trace dependencies:

```bash
# 1. Discover the server, then send independent metadata-bearing requests.
meta='"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientInfo":{"name":"example","version":"1.0"},"io.modelcontextprotocol/clientCapabilities":{}}'
{
  printf '%s\n' '{"jsonrpc":"2.0","id":0,"method":"server/discover","params":{}}'

  # 2. Assert facts
  printf '%s\n' "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"tools/call\",\"params\":{$meta,\"name\":\"remember_fact\",\"arguments\":{\"fact\":\"human(socrates)\"}}}"

  # 3. Define a rule
  printf '%s\n' "{\"jsonrpc\":\"2.0\",\"id\":2,\"method\":\"tools/call\",\"params\":{$meta,\"name\":\"define_rule\",\"arguments\":{\"head\":\"mortal(X)\",\"body\":\"human(X)\"}}}"

  # 4. Query — returns all bindings for mortal(X)
  printf '%s\n' "{\"jsonrpc\":\"2.0\",\"id\":3,\"method\":\"tools/call\",\"params\":{$meta,\"name\":\"query_logic\",\"arguments\":{\"goal\":\"mortal(X)\"}}}"

  # 5. Assert path/2 facts for dependency tracing
  printf '%s\n' "{\"jsonrpc\":\"2.0\",\"id\":4,\"method\":\"tools/call\",\"params\":{$meta,\"name\":\"remember_fact\",\"arguments\":{\"fact\":\"path(b,a)\"}}}"
  printf '%s\n' "{\"jsonrpc\":\"2.0\",\"id\":5,\"method\":\"tools/call\",\"params\":{$meta,\"name\":\"remember_fact\",\"arguments\":{\"fact\":\"path(c,a)\"}}}"

  # 6. Trace dependencies from "a"
  printf '%s\n' "{\"jsonrpc\":\"2.0\",\"id\":6,\"method\":\"tools/call\",\"params\":{$meta,\"name\":\"trace_dependency\",\"arguments\":{\"start_node\":\"a\"}}}"
} | ./zpm serve
# The tool responses are complete JSON-RPC results; query content includes {"X":"socrates"}
# and dependency content includes ["b","c"].
```

## Error Response Shape

For tool execution errors, check `result.isError` and read the text content. Clients may also surface the error flag on the content item.

```json
{
  "jsonrpc": "2.0",
  "id": N,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "<error string>",
        "isError": true
      }
    ]
  }
}
```

Error strings returned by the tools:

| String | Meaning |
|--------|---------|
| `InvalidArguments` | Required argument missing, null, empty, or segment name not a valid Prolog atom |
| `ExecutionFailed` | Engine rejected the operation (syntax error, Prolog failure), segment not mounted, segment is read-only, attempt to unmount `default`, or `create_memory` on existing segment |
| `Invalid Prolog syntax in rule: <detail>` | `define_rule` pre-validation caught unbalanced parentheses |
| `memory '<name>' is read-only` | Write tool targeted a `ro`-mounted segment (text accompanies `ExecutionFailed`) |
