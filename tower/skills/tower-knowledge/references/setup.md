# Setup

Install the Tower executable and Python 3 (`python3`) in `PATH`. To build Tower from
source:

```bash
git clone https://github.com/awf-project/tower.git
cd tower
cargo build --workspace --bins
```

`tower init` at the project root scaffolds `.towerignore` and the workspace
`.tower/config.toml`, then synchronizes Tower MCP guidance in a root agent instruction file.
Tower also loads the optional user configuration from
`$XDG_CONFIG_HOME/tower/config.toml`, or `~/.config/tower/config.toml` when the variable is
unset or empty; the workspace file overrides it. See [configuration and startup](configuration-and-startup.md)
for merge and validation rules.
It creates each scaffold file only when absent and preserves existing bytes. A regular existing
`.towerignore` is valid: Tower prints a note, continues creating a missing config, synchronizes
instructions, and exits successfully. Running `tower init` in a fully initialized workspace also
succeeds and prints notes for the preserved files. A `.towerignore` that is not a regular file
(for example, a directory) is an initialization error. Tower does not start formatters or mark
the index complete. Instruction synchronization updates only Tower's marked
block and preserves the rest of the selected document. Use `tower init --sync-instructions` to
refresh guidance without creating or changing `.towerignore` or `.tower/config.toml`. If the
post-scaffold synchronization fails, keep the completed scaffold and rerun either command after
fixing the instruction target. See [instruction synchronization](instruction-synchronization.md)
for target selection and recovery.
Indexing follows `.towerignore`, independently of `.gitignore`. Without it, Tower warns
and indexes non-hidden files except `.git/`. Tower also reads the optional user-level
`$XDG_CONFIG_HOME/tower/.towerignore`, falling back to `~/.config/tower/.towerignore` when
`XDG_CONFIG_HOME` is unset, empty, or relative. The user file supplies base rules for every
workspace; workspace and nested files can override them with normal last-match-wins and `!`
negation semantics. See [configuration and startup](configuration-and-startup.md) for lookup and
malformed-file behavior.

```json
{"mcpServers":{"tower":{"command":"tower","args":["mcp"]}}}
```

Workspace resolution: `--workspace-dir <path>` > `TOWER_WORKSPACE` > cwd. Resolve the selected
path to the canonical workspace root before daemon socket selection, so relative and symlinked
spellings connect to the same daemon. See [configuration and startup](configuration-and-startup.md)
for socket fallback and ownership rules.
Explicit-root args: `["--workspace-dir","/path/to/project","mcp"]`.
To select extension discovery for a daemon that may be spawned by the client, pass
`--extensions-dir <dir>` to `tower mcp`:

```bash
tower mcp --workspace-dir /path/to/project --extensions-dir /tmp/tower-extensions
```

The client forwards this directory when it spawns the daemon. If a daemon is already running,
its extension directories do not change; restart it before expecting a new directory to load.
The required subcommand is `mcp`, not `serve` or the bare binary.

From the root of the workspace Tower should index, register it in Codex with an explicit
workspace:

```bash
codex mcp add tower -- tower --workspace-dir "$PWD" mcp
codex mcp list
```

This registers Tower globally in Codex and fixes its workspace to the current directory
at registration time. Starting Codex elsewhere does not change that workspace. Start a
new Codex session and use `/mcp` to verify the connection.

| Command | Effect |
|---|---|
| `tower mcp` | Connect/spawn daemon; relay stdio MCP |
| `tower status` | Inspect resolved workspace daemon |
| `tower daemon` | Run foreground daemon |
| `tower shutdown` | Stop daemon for all connected clients |

The shared daemon owns watcher, `.tower/db/`, and extensions. Clients may connect while the
daemon prepares the workspace and starts extensions, but dependent requests must wait for the
reported daemon/capability readiness state. Configuration changes and installed extension
replacements require daemon restart and client reconnection; account for connected clients.
`make install-extensions` does not update the Tower server, and installing to a directory
does not select it for discovery. See [configuration and startup](configuration-and-startup.md)
for staged startup, catch-up, socket recovery, and diagnostics, and [extensions](extensions.md)
for installation destinations and update responsibilities.
Missing indexed files: check root, ignore rules, then freshness. `tower_reindex` rebuilds
files/search and refreshes configured dependency snapshots; `tower_ast_reindex` separately rebuilds
symbols; `tower_semantic_reindex` rebuilds the embedding-backed semantic index. Semantic rebuilds
are separate from the VFS and AST indexes. Dependency roots are not watched for live changes.
Index absence does not prove disk absence. Deleting `.tower/db/` or the semantic SQLite store is
not a routine refresh; use the relevant reindex tool. See [semantic retrieval](semantic-retrieval.md).

Startup with legacy `[plugins]` configuration fails before engine or sidecar initialization;
edit the file manually and restart. See [configuration and startup](configuration-and-startup.md).

LSP config is validated at daemon startup when the LSP sidecar is enabled. Empty commands,
missing binaries, non-executable paths, failed launch probes, and an invalid active-LSP
diagnostics budget surface as LSP/configuration failures; fix the configuration file named by
the error, restart the daemon, then reconnect the MCP client. Language-server config, diagnostics budget, idle timeout,
and tool behavior: [configuration and startup](configuration-and-startup.md) and
[semantic tools](semantic-tools.md).

Sidecar discovery/install: [extensions](extensions.md).
Project-scoped memory setup and tool contracts: [agent memory](agent-memory.md).
