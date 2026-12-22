# CLI Reference

Run `zpm --help` to discover available subcommands. See [exit codes](#exit-codes) when scripting CLI checks.

For a new installation, use the supported POSIX installer described in [binary installation](install.md). It installs the release binary, not a source checkout.

## Subcommands

| Subcommand | Description |
|------------|-------------|
| `init` | [Initialize the project and sync MCP guidance](#init-subcommand) in the current working directory |
| `serve` | Start the MCP server (STDIO transport). Requires a discoverable `.zpm/` project. |
| `memory create\|mount\|unmount\|list` | Manage named memory segments. See [Memory subcommand](#memory-subcommand). |
| `upgrade` | Upgrade the ZPM binary from GitHub Releases; supports stable/dev channels and dry runs |
| `version` | Print exactly `zpm <version>` plus a newline on stdout, with no stderr output, without opening a project |
| `<tool-name> [args]` | Invoke an MCP tool directly from the shell. See [Tool subcommands](#tool-subcommands). |

## Flags

| Flag | Short | Description | Exit code |
|------|-------|-------------|-----------|
| `--help` | `-h` | Print usage text and exit | 0 |
| `--format text\|json` | | Set the output format on any tool subcommand. Defaults to `text`. | — |
| `--memory <name>` | | Target a specific mounted memory segment on memory-aware commands | — |

## Tool subcommands

Each tool invocation discovers the nearest ancestor `.zpm/` (starting in the working directory), loads mounted knowledge and starts the engine before dispatch.

Coordinate concurrent sessions that change the shared mount manifest or checkpoint the same segment. Each process has its own in-memory engine. For WAL concurrency and recovery, see [WAL locking and recovery](architecture.md#wal-locking-and-recovery).

### Argument convention

- Convert [MCP tool and field names](mcp-tools.md) to kebab-case. Pass required fields as named `--flag value` options wherever the command exposes them.
- Check `zpm <tool-name> --help` for flags and positional arguments. Pass the rule head to `define-rule` and the fact to `assume-fact` positionally. Keep `--body` and `--assumption` named. Quote Prolog terms to prevent shell expansion.
- Look for `--memory` in the command's help before targeting a named segment. Use the flag on [memory-aware commands](mcp-tools.md#memory-parameter), including schema discovery, reasoning and snapshots. Omit it to use `default` for unqualified operations. Writes to read-only segments exit 1.
- `get-kb-overview` has no `--memory` flag and summarizes the active engine. Use `--sample-size 0` for a compact inventory, or `get-knowledge-schema --memory <name>` for a segment-specific predicate inventory.

For a complete named-segment example, follow the [memory lifecycle](memory-segments.md#cli-usage).

### Check version and help

Use `zpm version` for a script-safe installation check. On success it writes one canonical line, `zpm <version>\n`, to stdout and nothing to stderr. It flushes stdout and reports a stdout I/O failure as a command failure. `zpm version --help` exits 0 and describes the command without requiring a project.

Capture stdout and stderr separately when checking the contract:

```yaml
steps:
  - name: Verify ZPM version output and help
    shell: bash
    run: |
      set -euo pipefail
      version_stdout=$(mktemp)
      version_stderr=$(mktemp)
      help_stdout=$(mktemp)
      help_stderr=$(mktemp)
      trap 'rm -f "$version_stdout" "$version_stderr" "$help_stdout" "$help_stderr"' EXIT

      zpm version >"$version_stdout" 2>"$version_stderr"
      test "$(wc -l <"$version_stdout")" -eq 1
      grep -Eq '^zpm [^[:space:]]+$' "$version_stdout"
      test ! -s "$version_stderr"

      zpm version --help >"$help_stdout" 2>"$help_stderr"
      grep -F 'version' "$help_stdout"
      test ! -s "$help_stderr"
```

### Script a tool call

Run this CI step with Bash, ZPM and jq on PATH. Use a fresh project so the example cannot modify existing knowledge.

```yaml
steps:
  - name: Check the ZPM installation
    shell: bash
    run: zpm version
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
      zpm define-rule 'finished(X)' --body 'task_status(X,done)'
      zpm query-logic --goal 'finished(X)' --format json |
        jq -er '.[0] | fromjson | .[0].X | select(. == "f017")'
      zpm assume-fact 'task_status(f018,pending)' --assumption planned
      zpm list-snapshots --format json | jq -r '.[]'
```

### Output and exit codes

- `text` (default) prints each result block on stdout. `--format json` returns an array of text strings. Decode the first string with `fromjson` for `query-logic` bindings. Read plain status and snapshot messages with `jq -r '.[]'`.
- Exit 0 means the tool succeeded. An empty binding list is a successful query. Use `jq -e` to require a match.
- Check the exit code before parsing stdout. Tool errors can produce result blocks on stdout in either format.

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
| `get-knowledge-schema` | no | Inspect user-defined predicates in one memory |
| `get-kb-overview` | no | Summarize predicates, assumptions, snapshots, mounts and persistence; supports `--sample-size` |
| `find-predicate-references` | no | Locate rule, direct-fact, assumption, and optional cross-memory references to a predicate |
| `rename-predicate` | yes | Atomically rename a functor across facts, rules, TMS justifications, and optionally cross-memory references |
| `forget-fact` | yes | Retract the first matching fact |
| `clear-context` | yes | Retract matching facts in one memory. See [scoped bulk retraction](memory-segments.md#clear-one-segment). |
| `update-fact` | yes | Atomic retract+assert (`old_fact` → `new_fact`) |
| `upsert-fact` | yes | Replace existing fact by functor+first arg or insert |
| `assume-fact` | yes | Assert a fact under a named assumption |
| `get-belief-status` | no | Query whether a belief is supported |
| `get-justification` | no | List facts supported by a given assumption |
| `list-assumptions` | no | Enumerate all active assumptions |
| `retract-assumption` | yes | Remove one assumption. See [named retraction](mcp-tools.md#retract_assumption) for errors and fact counts. |
| `retract-assumptions` | yes | Remove matching assumptions. See [glob retraction](mcp-tools.md#retract_assumptions) for pattern rules. |
| `save-snapshot` | yes | Create a named knowledge-base snapshot |
| `restore-snapshot` | yes | Restore from a named snapshot. See [segment snapshots](#segment-snapshots). |
| `list-snapshots` | no | List available snapshots with metadata |
| `get-persistence-status` | no | Report journal size, last snapshot, and mode |
| [`check-kb-initialized`](initialization-diagnostic.md) | no | Choose the project initialization path without reading artifact contents |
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
| `zpm memory list` | — | List segments with name, scope, mode, and mount status. Use `zpm list-memories --format json` for JSON-wrapped tool output. |

```sh
zpm memory create --name design_decisions
zpm memory unmount --name design_decisions
zpm memory mount --name design_decisions --mode ro
zpm memory list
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

- Commit `.zpm/kb/` and `.zpm/mounts.json` to version control so the team shares the same knowledge bases and segment list. `.zpm/data/` is runtime-only and excluded.

### Synchronize project MCP guidance

1. Run `zpm init` from the project root. It updates one instruction file in that directory. It prefers an existing `AGENTS.md`, falls back to an existing `CLAUDE.md`, and creates `AGENTS.md` if neither exists.
2. Keep custom instructions outside `<!-- zpm:mcp:start -->` and `<!-- zpm:mcp:end -->`. ZPM appends the block when absent and replaces it when stale. The table comes from the same registry as [`tools/list`](mcp-tools.md#tool-discovery).
3. Rerun after upgrading ZPM to refresh the table. Reruns preserve existing knowledge and skip rewriting identical guidance. When updating a file, ZPM replaces it atomically and preserves its permissions and content outside the block.

Check stderr if `init` exits 1. Permission or filesystem errors can prevent synchronization. If the file has incomplete or duplicate markers, fix them before rerunning. Marker validation fails before replacing the instruction file.

Run this CI step with Bash and ZPM on PATH to check precedence and an idempotent rerun in a disposable project.

```yaml
steps:
  - name: Synchronize project MCP guidance
    shell: bash
    run: |
      set -euo pipefail
      work=$(mktemp -d)
      trap 'rm -rf "$work"' EXIT
      cd "$work"
      printf '# Project instructions\n' > AGENTS.md
      printf '# Claude instructions\n' > CLAUDE.md
      cp CLAUDE.md claude.before
      zpm init
      grep -Fx '# Project instructions' AGENTS.md
      grep -Fx '<!-- zpm:mcp:start -->' AGENTS.md
      cmp claude.before CLAUDE.md
      cp AGENTS.md agents.before
      zpm init
      cmp agents.before AGENTS.md
```

## Discover a segment's schema

Run this CI step with Bash, ZPM and jq on PATH. Check selector discovery in help, inspect the persisted named segment from a fresh invocation, and query it.

```yaml
steps:
  - name: Discover and query a named memory
    shell: bash
    run: |
      set -euo pipefail
      work=$(mktemp -d)
      trap 'rm -rf "$work"' EXIT
      cd "$work"
      zpm init
      zpm get-knowledge-schema --help | grep -F -- '--memory'
      zpm memory create --name feature_auth
      zpm memory mount --name feature_auth
      zpm remember-fact --fact 'auth_owner(api,platform)' --memory feature_auth
      zpm get-knowledge-schema --format json |
        jq -e '.[0] | fromjson | all(.predicates[]; .name != "auth_owner")'
      zpm get-knowledge-schema --memory feature_auth --format json |
        jq -e '.[0] | fromjson | any(.predicates[]; .name == "auth_owner" and .arity == 2)'
      zpm query-logic --goal 'auth_owner(api,Team)' --memory feature_auth |
        jq -e 'any(.[]; .Team == "platform")'
      zpm explain-why --fact 'auth_owner(api,platform)' --memory feature_auth
      zpm remember-fact --fact 'path(api,platform)' --memory feature_auth
      zpm trace-dependency --start-node platform --memory feature_auth
      zpm verify-consistency --memory feature_auth
      zpm assume-fact 'auth_ready(api)' --assumption rollout --memory feature_auth
      zpm get-belief-status --fact 'auth_ready(api)' --memory feature_auth
      zpm get-justification --assumption rollout --memory feature_auth
      zpm list-assumptions --memory feature_auth
      status=0
      output=$(zpm query-logic --goal true --memory unmounted_demo 2>&1) || status=$?
      test "$status" -eq 1
      test "$output" = 'ERROR: Memory not mounted: unmounted_demo'
```

See [MCP schema discovery](mcp-tools.md#get_knowledge_schema) for the corresponding request.

## Find predicate references

Use this read-only command before renaming a predicate or changing its arity. `functor` is required; pass `arity` to restrict the search. Use `--memory __all__` to aggregate mounted segments and `--include-cross-memory-refs false` to omit module-qualified references.

```yaml
steps:
  - name: Find all task_status references
    shell: bash
    run: |
      set -euo pipefail
      zpm find-predicate-references functor=task_status arity=2 memory=__all__ --format json
  - name: Verify the old predicate is unused after refactoring
    shell: bash
    run: |
      zpm find-predicate-references functor=old_name arity=2 --format json |
        jq -e '.[0] | fromjson | (.rules | length) == 0 and .direct_facts_count == 0 and (.facts_referenced_in_assumptions | length) == 0'
```

The command returns `target`, `memory`, `rules`, `direct_facts_count`, `facts_referenced_in_assumptions`, and `cross_memory_refs` as JSON inside the CLI result. Check the exit code before parsing output.

## Segment snapshots

Run with `feature_auth` mounted read-write in an initialized project. Use a fresh checkpoint name and run the restore only when you intend to replace the segment's current state.

```sh
zpm save-snapshot --name auth_checkpoint --memory feature_auth
zpm list-snapshots --memory feature_auth
zpm restore-snapshot --name auth_checkpoint --memory feature_auth
```

See [snapshot naming](mcp-tools.md#save_snapshot) and [restore behavior](mcp-tools.md#restore_snapshot).

## `serve` subcommand

On startup, `zpm serve`:

1. Walks up from the current working directory until it finds a `.zpm/` directory (bounded to the same filesystem device — does not cross mount points).
2. Reads `.zpm/mounts.json` and mounts every listed segment. On first boot (no manifest), creates the `default` segment, scans `.zpm/kb/` for existing segment subdirectories, and writes them into the manifest.
3. Loads each mounted segment into its own engine. See [bootstrap and engine ownership](architecture.md#adr-0006-per-segment-engines).
4. Begins reading MCP JSON-RPC frames on stdin; writes responses on stdout; logs on stderr.

Failure modes:

- No `.zpm/` found in the ancestry → exits 1 with `error: no project directory found` / `hint: run 'zpm init'`.
- `.zpm/data/` exists but is not writable → server starts in **degraded mode** (in-memory only, no WAL / snapshots). Verify with `get_persistence_status` (`mode == "degraded"`).
- For journal or restore warnings on stderr, see [WAL locking and recovery](architecture.md#wal-locking-and-recovery).
- `.pl` files that fail to load are logged to stderr; the server continues with the remaining files and segments.
- A segment listed in `mounts.json` whose directory no longer exists is logged and skipped; other segments continue to mount.

### Verify torn-tail recovery

Run this CI step with Bash, ZPM, and jq on PATH. It writes a partial record to a disposable project's WAL.

```yaml
steps:
  - name: Recover a torn WAL tail
    shell: bash
    run: |
      set -euo pipefail
      work=$(mktemp -d)
      trap 'rm -rf "$work"' EXIT
      cd "$work"
      zpm init
      zpm remember-fact --fact 'wal_probe(kept)'
      wal=.zpm/data/journal.wal
      good_bytes=$(wc -c < "$wal")
      printf '%s' '{"op":' >> "$wal"
      zpm serve </dev/null >/dev/null
      test "$(wc -c < "$wal")" -eq "$good_bytes"
      zpm query-logic --goal 'wal_probe(X)' --format json |
        jq -er '.[0] | fromjson | .[].X | select(. == "kept")'
```

## Exit codes

| Code | Condition |
|------|-----------|
| 0 | Explicit `--help`, successful subcommand, or server STDIO EOF |
| 1 | Bare `zpm` (prints usage), invalid subcommand or option, missing required argument, project bootstrap failure, or tool error |

## `upgrade` subcommand

Use the [self-upgrade workflow](upgrading.md) for channel selection, checksum verification, atomic replacement, dry-run output, platform support, and troubleshooting.

```sh
zpm upgrade --dry-run
zpm upgrade --channel dev
```

`--channel` accepts only `stable` or `dev` and defaults to `stable`. `--dry-run` performs release lookup, platform selection, and checksum resolution without downloading an install candidate or modifying the current binary.

The command exits nonzero for an unknown channel, unsupported platform, network or release-manifest failure, missing checksum, checksum mismatch, or install failure. A checksum mismatch leaves the existing binary byte-identical.

## Install a release binary

Use the installer when `zpm` is not already on `PATH`. It selects the host platform, downloads the matching release asset and `SHA256SUMS`, verifies the binary, and installs it under `~/.local/bin`. See [binary installation](install.md) for supported mappings, PATH setup, and CI usage.

## Migrate scripts to zig-cli

- Replace `zpm --version` and `zpm -v` with `zpm version`.
- Use explicit `zpm --help` for a successful usage check.
- Convert positional shorthand for named fields to the [argument convention](#argument-convention).

## MCP client configuration

Configure the client to spawn `zpm serve` over stdio. Supported examples cover Claude Code, Claude Desktop, Cursor, Zed, Gemini CLI, and Codex CLI; see [MCP client configuration](mcp-client-configuration.md) for exact files and schemas. Use an absolute binary path when the client cannot find `zpm` on `PATH`, and set the working directory to the project root when needed.

The process communicates exclusively over stdin/stdout. No TCP port is opened.

### Manual MCP discovery

Use one JSON-RPC request per line. Discover the server first, then attach the selected protocol and client metadata to every independent tool request. The server does not use the removed initialization notification flow.

```yaml
steps:
  - name: Discover ZPM
    shell: bash
    run: |
      printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"server/discover","params":{}}' |
        zpm serve
  - name: List tools with request metadata
    shell: bash
    run: |
      printf '%s\n' '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientInfo":{"name":"example","version":"1.0"},"io.modelcontextprotocol/clientCapabilities":{}}}}' |
        zpm serve
```

For a complete request envelope and tool-call result rules, see [MCP lifecycle](mcp-tools.md#lifecycle).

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
