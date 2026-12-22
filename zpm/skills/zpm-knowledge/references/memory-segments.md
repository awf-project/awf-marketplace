# Memory Segments

Each mounted memory has an isolated Prolog engine and its own persistence. Store unqualified clauses in the segment's `knowledge.pl`. Put rules and the facts they depend on in the same segment.

## Concepts

| Term | Meaning |
|------|---------|
| Segment | A named knowledge base with isolated state and persistence. |
| `default` | Always-present segment, created on first boot, cannot be unmounted. |
| Scope | `project` (per-`.zpm/`) or `global` (shared across projects). |
| Mode | `rw` (read-write, default) or `ro` (read-only). |
| Mount | Loading a segment and making its engine addressable. |
| Manifest | `.zpm/mounts.json` — mount list persisted across CLI invocations. |

## Directory layout

```
.zpm/
  kb/
    default/         # default segment (auto-created on first boot)
      knowledge.pl
      <snapshot>.pl
    <name>/          # one directory per mounted segment
      knowledge.pl
      journal.wal
      journal.lock
      <name>.pl       # one or more named Prolog snapshots
  data/
    journal.wal      # default WAL
    journal.lock     # default WAL lock
  mounts.json        # mount manifest (auto-discovered on first boot)
```

Place knowledge bases from the old flat `.zpm/kb/` layout in segment directories. For named segments, put the base clauses in `knowledge.pl` and omit segment-level `:- module(...)` directives. Snapshot files are named `<name>.pl` and use Prolog source; do not expect a binary snapshot. Global memories live under `$XDG_DATA_HOME/zpm/kb/<name>/` or `~/.local/share/zpm/kb/<name>/` when `XDG_DATA_HOME` is unset.

## Lifecycle

```
create  → mount  → use (with --memory)  → unmount (optional)
                              ↓
                      survives restart
                      via mounts.json
```

1. **create** — provisions `.zpm/kb/<name>/knowledge.pl` and the segment directory. Mount the segment before use.
2. **mount** — loads the segment, registers it in the manifest, and makes it addressable via `--memory <name>` or the `memory` MCP parameter.
3. **use** — pass `--memory` (CLI) or `memory` (MCP) to memory-aware tools. Omitting it usually targets `default`. See query routing below.
4. **unmount** — flushes the WAL, unloads the segment, and removes it from the manifest. Unmounting `default` is rejected.

## Auto-mount on boot

`zpm serve` and every CLI tool subcommand read `.zpm/mounts.json` at startup and mount every listed segment automatically.

- First boot: if `mounts.json` is missing, ZPM creates `default`, scans `.zpm/kb/` for existing segment directories, and writes them into the manifest.
- Subsequent boots: the manifest is the source of truth. Manual re-mounting after each invocation is not required.

## CLI usage

Run these examples from an initialized project. See the [CLI reference](cli.md#argument-convention) for tool flags.

```sh
# Create a new project-scoped segment
zpm memory create --name design_decisions

# Mount it read-write (default mode)
zpm memory mount --name design_decisions

# Write into a specific segment
zpm remember-fact --fact 'rationale(api,security)' --memory design_decisions

# Query a specific segment
zpm query-logic --goal 'rationale(X,security)' --memory design_decisions

# List mounted segments with scope and mode
zpm memory list

# Mount read-only — writes return an error, reads succeed
zpm memory create --name reference_corpus
zpm memory mount --name reference_corpus --mode ro
zpm remember-fact --fact 'x(1)' --memory reference_corpus
# Exits 1 and prints ERROR: Memory is read-only
```

## Cross-memory queries

Run these examples after the CLI usage example. With `memory` omitted or set to `default`, `query_logic` strips a leading `segment:` selector when it matches a mounted segment and executes the rest of the goal in that segment. An unrecognized prefix is passed through to the default engine as Prolog syntax. An explicit non-default `memory` takes precedence over a recognized prefix. Pass a bare goal when selecting memory explicitly.

```sh
zpm remember-fact --fact 'owner(api,platform)'
zpm query-logic --goal 'design_decisions:rationale(X,Y)'
zpm query-logic --goal 'default:owner(X,Team)'
zpm memory unmount --name design_decisions
```

Each query runs in one engine. Fetch from each memory separately and combine results in the caller when a rule body or conjunction needs facts from multiple memories. Rename propagation and all-memory reference search iterate the mounted engines. A propagated rename commits all selected writable memories as one durable transaction; read-only memories are reported but never changed.

Long-running servers observe a durable generation for the mounted registry. When another process commits a multi-memory rename or related durable refresh, a stale server rebuilds its mounted engines from durable state before the next tool operation. This prevents reads or subsequent writes from using an engine that predates the committed transaction.

Use `find_predicate_references` with `memory: "__all__"` (or `--memory __all__`) to inspect predicate usage across mounted engines. Its `cross_memory_refs` entries identify the owning segment and module qualifier.

## Clear one segment

Run in a fresh project initialized with `zpm init`.

```sh
zpm memory create --name clear_demo
zpm memory mount --name clear_demo
zpm remember-fact --fact 'clear_demo_fact(default_value)'
zpm remember-fact --fact 'clear_demo_fact(segment_value)' --memory clear_demo
zpm clear-context --category 'clear_demo_fact(_)' --memory clear_demo
zpm query-logic --goal 'clear_demo_fact(X)' --memory clear_demo
# => []
zpm query-logic --goal 'clear_demo_fact(X)' --memory default
# => [{"X":"default_value"}]
```

See the [`clear_context` MCP request](mcp-tools.md#clear_context) and the [named snapshot commands](cli.md#segment-snapshots).

If a memory fails to mount after a snapshot-related startup warning, stop ZPM,
back up the complete memory directory, and use [snapshot recovery](snapshot-recovery.md).
Do not delete the directory: its active WAL may contain mutations newer than the
last snapshot.

## MCP tools

Four tools manage segments. See [MCP memory arguments](mcp-tools.md#memory-parameter) for selecting a segment in other tools.

### `create_memory`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | yes | Segment name (Prolog atom: `[a-z][a-z0-9_]*`) |
| `scope` | string | no | `project` (default) or `global` |

Creates the on-disk directory and `knowledge.pl` header. Does not mount.

```json
{"jsonrpc":"2.0","id":1,"method":"tools/call",
 "params":{"name":"create_memory","arguments":{"name":"design_decisions"}}}
```

### `mount_memory`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | yes | Segment name (must already exist on disk) |
| `mode` | string | no | `rw` (default) or `ro` |

Mounts the segment, replays its WAL, persists to `.zpm/mounts.json`.

```json
{"jsonrpc":"2.0","id":2,"method":"tools/call",
 "params":{"name":"mount_memory","arguments":{"name":"design_decisions","mode":"ro"}}}
```

### `unmount_memory`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | yes | Segment name to unmount |

Flushes the WAL, frees resources, removes from manifest. Returns `ExecutionFailed` for `default`.

```json
{"jsonrpc":"2.0","id":3,"method":"tools/call",
 "params":{"name":"unmount_memory","arguments":{"name":"design_decisions"}}}
```

### `list_memories`

No arguments. Returns mounted segments with scope and mode.

```json
{"jsonrpc":"2.0","id":4,"method":"tools/call",
 "params":{"name":"list_memories","arguments":{}}}
```

Response:

```json
{"jsonrpc":"2.0","id":4,"result":{"content":[{"type":"text",
 "text":"[{\"name\":\"default\",\"scope\":\"project\",\"mode\":\"rw\"},{\"name\":\"design_decisions\",\"scope\":\"project\",\"mode\":\"ro\"}]"}]}}
```

## Errors

| Condition | Tool result |
|-----------|-------------|
| Segment name not a valid Prolog atom | `InvalidArguments` |
| `create_memory` on existing name | `ExecutionFailed` |
| `mount_memory` on non-existent directory | `ExecutionFailed` |
| `unmount_memory` on `default` | `ExecutionFailed` |
| Tool targets unmounted segment | See [selector errors and snapshot fallback](mcp-tools.md#memory-parameter) |
| Write tool targets `ro` segment | `ExecutionFailed` |

## Verification recipe

```sh
zpm memory create --name test_seg
zpm memory mount --name test_seg
zpm remember-fact --fact 'x(one)' --memory test_seg
zpm query-logic --goal 'x(X)' --memory test_seg
# => [{"X":"one"}]

# Restart the process; manifest auto-mounts test_seg
zpm query-logic --goal 'x(X)' --memory test_seg
# => [{"X":"one"}]

# Switch to read-only; writes fail
zpm memory unmount --name test_seg
zpm memory mount --name test_seg --mode ro
zpm remember-fact --fact 'y(2)' --memory test_seg
# Exits 1 and prints ERROR: Memory is read-only
zpm query-logic --goal 'x(X)' --memory test_seg
# => [{"X":"one"}]
```
