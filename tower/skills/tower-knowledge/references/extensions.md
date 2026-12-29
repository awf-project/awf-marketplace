# Native sidecars

Directory = binary + `extension.toml`. Protocol: Tower JSON-RPC stdio, not client MCP.
Exposed names: `tower_<extension>_<tool>`; extension names beginning with `tower` reserved.
MCP listing and dispatch use the shared public-tool projection; see
[MCP public-tool catalog](mcp-public-tool-catalog.md).

`agent_memory` is the sidecar name with stable public tools named `tower_memory_*`. The
precedence-selected manifest receives host-owned agent-memory storage only when it declares
the `agent_memory_storage` capability. Authorization is based on the selected manifest, not on
an executable path, filename, or whether the executable is colocated with Tower. A declaration
on an unrelated extension is rejected. See [agent memory](agent-memory.md) for the public
workflow and namespace boundary.

Use this manifest shape for an agent-memory extension:

```toml
name = "agent_memory"
command = ["agent_memory_extension"]

[capabilities]
required = ["agent_memory_storage"]
```

Reload is opt-in. Mark only stateless extensions as reloadable; the host rejects the default
`unsupported` policy without touching the active process:

```toml
name = "ast"
version = "0.1.0"
command = ["ast_extension"]
activation = "eager"
reload = "stateless"
```

The replacement must keep the extension identity, protocol, reload policy, permissions,
capabilities, event subscriptions, tool set, descriptions, and schemas compatible with the
active contract. See [extension reload](extension-reload.md) for the control tool,
configuration, and lifecycle.

## Discovery/install

`--extensions-dir` > `TOWER_EXTENSIONS_DIR` > default global XDG `tower/extensions/`
then workspace `.tower/extensions/` (local wins collisions). Explicit directory replaces
search path.

For a stable release, install the published Tower binary and its bundled extensions together;
the installer resolves the release tag from downloaded release metadata unless a tag override is
provided. Keep the binary, extension directories, and selected install directory from the same
release. Use the installer's version and install-directory overrides for reproducible or isolated
installs, then pass the same extension directory to `tower mcp` when it is outside the defaults.
The installer replaces selected extension directories safely. Verify the installed binary and
manifests before restarting the daemon.

```bash
curl --proto '=https' --tlsv1.2 -fsSL \
  https://raw.githubusercontent.com/awf-project/tower/main/scripts/install.sh | sh

curl -fsSL https://raw.githubusercontent.com/awf-project/tower/main/scripts/install.sh \
  | TOWER_VERSION="$RELEASE_TAG" TOWER_INSTALL_DIR="$HOME/bin" sh
```

When `tower mcp` auto-spawns the daemon, it forwards the client's `--extensions-dir` value.
An already-running daemon keeps the extension directories captured at its own startup; changing
the flag on another client does not reconfigure that daemon. Restart the daemon and reconnect
clients after changing the selected directory.

`cargo build --workspace --bins` builds but does not install discovery scopes.
In a Tower checkout, install the built extensions with:

```bash
make install-extensions
make install-extensions GLOBAL=1 EXTENSIONS=lint
make install-extensions EXT_DEST=/tmp/tower-extensions EXTENSIONS=lint
```

The first command installs to the workspace-local `.tower/extensions/` scope. `GLOBAL=1`
selects the XDG data scope: `$XDG_DATA_HOME/tower/extensions/`, falling back to
`$HOME/.local/share/tower/extensions/`. `EXT_DEST` always wins over `GLOBAL=1` and the
local default. Use `EXTENSIONS` to select extension names and `EXT_PROFILE` to select the
build profile. The destination directory contains one subdirectory per extension, with
the executable and its `extension.toml` manifest together.

## Public SDK boundary and release archives

Bundled extensions use the same public `extension_sdk` boundary as external extensions. Treat
the SDK plugin, runtime, host, and canonical protocol types as the only supported integration
surface. A bundled extension must not depend on private engine internals, and its manifest must
declare the capabilities required by its host calls.

Validate the release archive after packaging and before publication. The release gate must
confirm that every required bundled extension has its executable and `extension.toml`, that
the archive contains no incomplete extension directory, and that each packaged manifest passes
the same compatibility checks used by `tower extension check`.

Run the repository's validation target when preparing a release:

```bash
make release-extension-validation-performance
```

Treat a verifier failure as a release-blocking packaging error. Do not publish an archive that
passes Tower binary checks but omits, mismatches, or cannot validate a bundled extension.

Match installation and discovery scopes. For a custom destination, pass the same directory
through `--extensions-dir` or `TOWER_EXTENSIONS_DIR`; an install destination alone does not
change a running daemon's search path. The installer creates missing directories and
overwrites files for the selected extensions. A build or copy failure returns non-zero;
inspect the destination and rerun after fixing the cause rather than treating a failed
install as active.

`make install` updates the Tower server; `make install-extensions` updates extension
artifacts only. After either update, restart the shared daemon and reconnect clients so
the new executable and manifest are loaded. `tower shutdown` stops the daemon for all
connected clients, so coordinate the restart when other clients share the workspace.

Disable an extension with `[extensions] disabled = ["lsp"]`, not `[plugins]`.

Discovery selects one manifest per extension name. Local `.tower/extensions/` shadows the global
installation; `--extensions-dir` or `TOWER_EXTENSIONS_DIR` replaces the normal search path. The
selected `agent_memory` manifest supplies both the storage dependency and the project namespace.
Therefore a local same-name override can continue reading and writing the existing project's
memory, while an unrelated extension cannot claim that namespace by declaring storage alone.

If the selected `agent_memory` extension cannot receive storage, Tower skips spawning it, logs one
warning with the extension name and reason, and returns `-32008` application errors to its tool
calls. Reasons are `not_declared`, `not_permitted`, and `workspace_identity_unavailable`. These
errors are explicit capability failures, not protocol faults, so they never add a quarantine
strike. The storage-selection rule remains unchanged.

```yaml
agent_memory_storage_failure:
  spawn_extension: false
  log: warning
  error_code: -32008
  quarantine_strike: false
```

Event subscribers require eager activation; lazy + subscriptions is rejected.
During staged startup, extension capabilities remain gated until the sidecar has initialized,
its index is synchronized, and its event stream has caught up. Buffer and reconcile watcher
events before delivering them in order to eager subscribers. The workspace event journal can
recover committed changes across daemon restarts, but it does not replay history into a lazy
subscription and does not relax the eager-activation requirement. A catch-up failure keeps the
affected capability blocked and is surfaced as
a typed watcher or sidecar failure; faults may skip/quarantine a sidecar without closing MCP.
Registered tools of an extension with no catch-up dependency can be discoverable before this
barrier; inspect readiness before invoking dependent tools. During shutdown, watcher callbacks
stop before further filesystem activity is published.
The LSP sidecar subscribes to initial indexed, changed, and deleted workspace events. It uses those
events to satisfy dynamic LSP watched-file registrations and document synchronization; it does not
install a second recursive filesystem watcher or spawn a server for a passive event. Event delivery
still requires eager activation. Reuse is limited to verified language/workspace-root keys, with
leased active work, idle/dead eviction, and complete process-tree cleanup; see [LSP sessions]
(lsp-sessions.md).
Diagnostics choose push or pull from each server's advertised capabilities. An absent
budget leaves the work unbounded; a bounded `server_timeout` leaves the resident session available
for reuse. MCP cancellation is forwarded through registry and sidecar dispatch, and cancelled
child work is reaped without quarantining the extension. See [semantic tools](semantic-tools.md)
and [watcher and LSP events](watcher-events.md) for the protocol and result contract.

The `lint` extension is lazy and is configured with `[lint.<language>]` entries. Each entry may
set a positive integer `timeout_secs`; omit it for no Tower-controlled duration limit:

```toml
[lint.javascript]
command = "eslint"
args = ["--format", "json"]
timeout_secs = 10
extensions = ["js", "jsx", "ts", "tsx"]
format = "eslint-json"
target = "append"
```

The deadline applies to checks, fix preparation, and post-fix verification. The runner terminates
and reaps the full linter process tree on expiry. `tower_lint_check` returns `lint_timeout` in its
successful structured payload; fix timeouts use `lint_fix_unavailable` before writes or
`lint_fix_apply_failed` after edits. See [semantic tools](semantic-tools.md) for extraction and
result details.

The `semantic_context` extension is eager because it consumes indexed, changed, and deleted file
events. Install it with the other sidecars, configure `[semantic_context]`, and restart the shared
daemon. It uses read-only host capabilities for workspace reads and an extension-owned SQLite
index; it does not send source to a remote embedding service unless `embedding.allow_remote = true`
and the endpoint is explicit HTTPS. Its public tools are `tower_semantic_reindex`,
`tower_semantic_search`, `tower_semantic_related_files`, and `tower_semantic_context_for_task`.
They remain visible when the provider is not configured but return an unsupported result. Wait for
semantic-context readiness before calling them; startup catch-up applies file events in order.
See [semantic retrieval](semantic-retrieval.md) for configuration, request examples, and failure
handling.

### Supervision and timeout faults

`[extensions].request_timeout_secs` optionally bounds initialization, tool invocation, and event
delivery. A configured expiry kills the child and returns a structured `Timeout` fault containing
the operation, supervision layer, and applied budget in milliseconds. An omitted budget waits
without a finite Tower deadline. Timeout expiry is recoverable: the supervisor drops the child and
the next lazy call respawns it after backoff; it does not add a quarantine strike. Crash and
protocol faults retain the normal consecutive-fault/quarantine policy.

Do not treat MCP cancellation as a timeout or quarantine event. The adapter-neutral cancellation
signal reaches active sidecar invocations, and the child process is reaped so a later call can
restart cleanly.

## Development

For external package development, use the `extension new`, `check`, and `link` workflow documented
in [external extension development](extension-development.md). It covers package validation,
workspace-only linked roots, collision checks, atomic persistence, and revalidation during daemon
startup.

Wire types: `crates/extension_protocol`; lifecycle: `initialize`, `invokeTool`,
`deliverEvent`, `shutdown`. Manifest capabilities gate host callbacks, not arbitrary OS
access: native sidecars are not sandboxed.

For new Rust sidecars, use the native SDK instead of implementing stdio JSON-RPC directly;
see [extension SDK](extension-sdk.md). Use its public in-memory host to test tools, events, seeded
reads, capability failures, and ordered edit proposals without spawning a sidecar. The host
validates every manifest tool before it is
advertised. Invalid tools or manifests are isolated, sanitized, and do not prevent valid
sibling extensions from loading.

Semantic writers declare `request_apply_edits` and call `workspace/applyEdits` with byte
spans/resolve-time hashes. Host owns validation, CAS, writes and index refresh; see
[safe edits](safe-edits.md). Reads/index/log/format also use host callbacks.
LSP symbol rename uses `request_apply_edits`; workspace path-rename planning is read-only
and uses the LSP `workspace/willRenameFiles` capability before the native rename applies
the complete move set. Other read-only LSP tools use `read_file`; diagnostics push uses
`notify`. Reference-aware safe deletion adds an internal AST declaration planner and an
internal LSP `plan_safe_delete` planner. The native `tower_safe_delete_symbol` orchestrates
both sidecars and owns final plan validation and mutation; extensions must return complete,
validated cleanup coverage or the native operation blocks. See [safe delete](safe-delete.md)
and [path rename](path-rename.md).
Agent-memory storage is a separate capability, not arbitrary filesystem access. The sidecar
uses typed host calls for opaque namespaced reads, bounded scans, and conditional transactions.
The host owns namespace isolation, persistence mode, recovery, authorization, and sanitized
failures. A successful MCP response does not imply durable persistence; memory writes expose a
`durable` acknowledgement.

Use `extension_sidecar_harness` to queue inbound host requests while waiting for host-call
replies. Release mutation/registry locks before mutation events to avoid reentrant deadlocks.

Engine architecture: DDD/hexagonal/microkernel; domain → ports, adapters → filesystem/
process/transport, composition root → wiring.
Merge gate: `cargo fmt --all --check`, `cargo clippy --workspace --all-targets -- -D warnings`,
`cargo build --workspace --bins`, `cargo test --workspace`, `cargo deny check`.
