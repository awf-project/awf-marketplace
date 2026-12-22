# CLI Reference

ZPM exposes a structured command-line interface. Running the binary without arguments or with `--help` prints usage and exits 0; unknown subcommands and flags exit 1 on stderr.

## Subcommands

| Subcommand | Description |
|------------|-------------|
| `init` | Initialize a `.zpm/` project directory in the current working directory |
| `serve` | Start the MCP server (STDIO transport). Requires a discoverable `.zpm/` project. |
| `memory create\|mount\|unmount\|list` | Manage named memory segments. See [Memory subcommand](#memory-subcommand). |
| `upgrade` | Upgrade the ZPM binary to the latest release |
| `version` | Print version string and exit 0 |
| `<tool-name> [args]` | Invoke an MCP tool directly from the shell. See [Tool subcommands](#tool-subcommands). |

## Flags

| Flag | Short | Description | Exit code |
|------|-------|-------------|-----------|
| `--help` | `-h` | Print usage text and exit | 0 |
| `--format` | | Output format for tool subcommands: `text` (default) or `json` | — |
| `--memory <name>` | | Target a specific mounted memory segment on knowledge/reasoning tool subcommands; default: `default` | — |

## Tool subcommands

Run `zpm --help` to list installed commands. Each invocation discovers the nearest ancestor `.zpm/` (starting in the working directory), loads mounted knowledge and starts the engine before dispatch.

**Serialize access.** Stop `zpm serve` before invoking tools against the same project. Concurrent writers can corrupt the journal. Even separate segments share the mount manifest.

### Argument convention

- Convert [MCP tool and field names](mcp-tools.md) to kebab-case. Use named flags for all fields, e.g. `zpm update-fact --old-fact 'state(job,new)' --new-fact 'state(job,done)'`.
- Check `zpm <tool-name> --help` for the installed flags. Quote Prolog terms to prevent shell expansion.
- Use `--memory <name>` for a mounted segment on knowledge and reasoning commands. The default is `default`. Writes to read-only segments exit 1.

For a writable `design_decisions` mount, keep the same segment across calls.

```sh
zpm remember-fact --fact 'rationale(api,security)' --memory design_decisions
zpm query-logic --goal 'rationale(X,security)' --memory design_decisions
```

### Script a tool call

Run this CI step with Bash, ZPM and jq on PATH. Use a fresh project so the example cannot modify existing knowledge.

```yaml
steps:
  - name: Verify a persisted fact
    shell: bash
    run: |
      set -euo pipefail
      work=$(mktemp -d)
      trap 'rm -rf "$work"' EXIT
      cd "$work"
      zpm init
      zpm get-persistence-status --format text
      zpm remember-fact --fact 'task_status(f017,pending)'
      zpm update-fact --old-fact 'task_status(f017,pending)' --new-fact 'task_status(f017,done)'
      zpm query-logic --goal 'task_status(X,done)' --format json |
        jq -er '.[0] | fromjson | .[0].X | select(. == "f017")'
      zpm list-snapshots --format json | jq -r '.[]'
```

### Output and exit codes

- `text` (default) prints each result block on stdout. `--format json` returns an array of text strings. Decode the first string with `fromjson` for `query-logic` bindings. Read plain status and snapshot messages with `jq -r '.[]'`.
- Exit 0 means the tool succeeded. An empty binding list is a successful query. Use `jq -e` to require a match.
- Exit 1 indicates invalid arguments, missing project or tool failure. Check stderr for diagnostics and the exit code before parsing stdout. A handler can return an error block on stdout.

### Tool index

| Subcommand | Write | Description |
|------------|-------|-------------|
| `echo` | no | Test connectivity |
| `remember-fact` | yes | Assert a Prolog fact |
| `define-rule` | yes | Assert a Prolog rule (`Head :- Body`) |
| `query-logic` | no | Execute a Prolog goal; returns variable bindings |
| `trace-dependency` | no | Traverse transitive dependencies via `path/2` |
| `verify-consistency` | no | Query `integrity_violation/N` predicates |
| `explain-why` | no | Reconstruct proof chain via `clause/2` |
| `get-knowledge-schema` | no | Introspect all user-defined predicates |
| `forget-fact` | yes | Retract the first matching fact |
| `clear-context` | yes | Retract all facts matching a category pattern |
| `update-fact` | yes | Atomic retract+assert (`old_fact` → `new_fact`) |
| `upsert-fact` | yes | Replace existing fact by functor+first arg or insert |
| `assume-fact` | yes | Assert a fact under a named assumption |
| `get-belief-status` | no | Query whether a belief is supported |
| `get-justification` | no | List facts supported by a given assumption |
| `list-assumptions` | no | Enumerate all active assumptions |
| `retract-assumption` | yes | Remove one assumption and cascade to dependent facts |
| `retract-assumptions` | yes | Bulk-remove assumptions matching a glob pattern |
| `save-snapshot` | yes | Create a named knowledge-base snapshot |
| `restore-snapshot` | yes | Restore from a named snapshot |
| `list-snapshots` | no | List available snapshots with metadata |
| `get-persistence-status` | no | Report journal size, last snapshot, and mode |
| `create-memory` | yes | Provision a new on-disk memory segment; does not mount |
| `mount-memory` | yes | Mount a segment into the engine; persists to `.zpm/mounts.json` |
| `unmount-memory` | yes | Flush WAL, unload segment, remove from manifest; cannot unmount `default` |
| `list-memories` | no | List all mounted segments with scope and mode |

## Memory subcommand

The `memory` subcommand group manages named segments. Segments survive process restart via `.zpm/mounts.json`; see [memory segments](memory-segments.md) for the full lifecycle.

| Form | Flags | Description |
|------|-------|-------------|
| `zpm memory create --name <name>` | `--scope project\|global` (default `project`) | Create segment directory and `knowledge.pl` header. Does not mount. |
| `zpm memory mount --name <name>` | `--mode rw\|ro` (default `rw`) | Mount segment; replay WAL; persist to manifest. |
| `zpm memory unmount --name <name>` | — | Flush WAL, unload segment, remove from manifest. Rejects `default`. |
| `zpm memory list` | `--format text\|json` | List mounted segments with name, scope, and mode. |

```sh
zpm memory create --name design_decisions
zpm memory mount --name design_decisions --mode ro
zpm memory list --format json
# => [{"name":"default","scope":"project","mode":"rw"},
#     {"name":"design_decisions","scope":"project","mode":"ro"}]
zpm memory unmount --name design_decisions
```

| Exit | Condition |
|------|-----------|
| 0 | Subcommand succeeded |
| 1 | Invalid name, missing segment, attempt to unmount `default`, or filesystem error |

## `init` subcommand

Creates the following layout in the current working directory:

```
.zpm/
  kb/
    default/   # Versionable: Prolog sources and snapshots for the default segment
  data/        # Ephemeral: per-segment WAL files and locks (gitignored)
  mounts.json  # Mount manifest (lists `default` initially)
  .gitignore   # Contains `data/`
```

- Idempotent: a second `zpm init` on an existing project exits 0 without modifying files.
- Commit `.zpm/kb/` and `.zpm/mounts.json` to version control so the team shares the same knowledge bases and segment list. `.zpm/data/` is runtime-only and excluded.
- Exits 1 on permission / filesystem errors.

## `serve` subcommand

On startup, `zpm serve`:

1. Walks up from the current working directory until it finds a `.zpm/` directory (bounded to the same filesystem device — does not cross mount points).
2. Reads `.zpm/mounts.json` and mounts every listed segment. On first boot (no manifest), creates the `default` segment, scans `.zpm/kb/` for existing segment subdirectories, and writes them into the manifest.
3. For each mounted segment, loads `.zpm/kb/<name>/*.pl` into its Prolog module via `engine.loadFile` and initialises `PersistenceManager` with the segment's WAL path (`.zpm/data/<name>.wal`) and snapshot directory (`.zpm/kb/<name>/`).
4. Begins reading MCP JSON-RPC frames on stdin; writes responses on stdout; logs on stderr.

Failure modes:

- No `.zpm/` found in the ancestry → exits 1 with `error: no project directory found` / `hint: run 'zpm init'`.
- `.zpm/data/` exists but is not writable → server starts in **degraded mode** (in-memory only, no WAL / snapshots). Verify with `get_persistence_status` (`mode == "degraded"`).
- `.pl` files that fail to load are logged to stderr; the server continues with the remaining files and segments.
- A segment listed in `mounts.json` whose directory no longer exists is logged and skipped; other segments continue to mount.

## Exit codes

| Code | Condition |
|------|-----------|
| 0 | Normal exit: server STDIO EOF, successful `init`, `version`, `upgrade`, `--help`, or successful tool subcommand |
| 1 | Unknown subcommand, unrecognised flag, `init` filesystem error, `serve` with no `.zpm/` in ancestry, or tool subcommand error |

## MCP client configuration

All MCP clients must pass the `serve` subcommand in their invocation. The binary alone does not start the MCP server.

**Claude Code (`~/.claude.json` or project `.mcp.json`):**

```json
{
  "mcpServers": {
    "zpm": {
      "command": "/path/to/zpm",
      "args": ["serve"]
    }
  }
}
```

**Claude Desktop (`claude_desktop_config.json`):**

```json
{
  "mcpServers": {
    "zpm": {
      "command": "/path/to/zpm",
      "args": ["serve"]
    }
  }
}
```

**Generic MCP client:**

```sh
/path/to/zpm serve
```

The process communicates exclusively over stdin/stdout. No TCP port is opened.

## Breaking change: implicit server start removed

Before this CLI was introduced, running the binary directly started the MCP server. That behaviour no longer exists. Any wrapper script, systemd unit, or MCP client config that invokes `zpm` without the `serve` subcommand must be updated to `zpm serve`.

## Breaking change: `.zpm/` project directory required

`zpm serve` now requires a `.zpm/` directory in the current directory or an ancestor. Existing setups that relied on an ambient working directory must be migrated:

1. `cd` to the project root.
2. Run `zpm init` once.
3. Move or re-create any existing `.pl` files into `.zpm/kb/default/` so they load automatically.
4. Update MCP client configs if they rely on the server running from a specific directory — the client's working directory at spawn time is the discovery root.

## Breaking change: per-segment KB directory layout

The KB directory layout moved from flat `.zpm/kb/*.pl` to per-segment `.zpm/kb/<name>/`. Pre-F021 knowledge bases must be re-initialized:

1. Back up existing `.zpm/kb/*.pl` and `.zpm/data/`.
2. Re-run `zpm init` against the project (or move the old `*.pl` files under `.zpm/kb/default/`).
3. Verify `.zpm/mounts.json` lists `default` and any additional segments you create.
4. Use `zpm memory create --name <name>` to add new segments before mounting.
