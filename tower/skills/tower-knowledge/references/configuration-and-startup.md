# Configuration and startup

Tower reads an optional user configuration first, then overlays the workspace settings from
`<workspace>/.tower/config.toml`:

1. `$XDG_CONFIG_HOME/tower/config.toml`
2. `~/.config/tower/config.toml` when `XDG_CONFIG_HOME` is unset or empty
3. `<workspace>/.tower/config.toml`

The workspace file wins. Tables merge recursively by key; arrays replace the inherited array.
For example, a machine-wide dependency root and semantic endpoint can be shared while a
workspace changes only its timeout:

```toml
# ~/.config/tower/config.toml
[dependencies]
[[dependencies.roots]]
id = "shared-libraries"
path = "../libraries"

[semantic_context.embedding]
base_url = "http://127.0.0.1:11434/v1"
timeout_ms = 30000
```

```toml
# <workspace>/.tower/config.toml
[semantic_context.embedding]
timeout_ms = 60000
```

The effective configuration keeps `shared-libraries` and the user endpoint, but uses
`timeout_ms = 60000`. A missing user file is ignored; if both files are absent, Tower uses
`TowerConfig::default()`. If `XDG_CONFIG_HOME` is unavailable and `HOME` is unavailable,
there is no user configuration path.

Parse errors and unknown keys fail startup and identify the file that contains the error.
`agent_memory.provider.timeout_ms = null` remains invalid and is checked separately in each
file before merging. Other schema validation, including legacy `[plugins]`, timeout bounds,
dependency roots, and extension settings, runs on the merged effective configuration.

## User-level ignore rules

Tower loads one optional user-level `.towerignore` before the workspace root and nested
`.towerignore` files:

1. `$XDG_CONFIG_HOME/tower/.towerignore` when `XDG_CONFIG_HOME` is absolute.
2. `~/.config/tower/.towerignore` when `XDG_CONFIG_HOME` is unset, empty, or relative.

If `HOME` is unavailable, no fallback path exists. A missing user file is harmless. The user file
is the base layer; workspace-root and nested files override it, and matching uses last-match-wins
semantics, including `!` negation. Apply patterns relative to the canonical workspace root:

```yaml
ignore_policy:
  user_file: "$XDG_CONFIG_HOME/tower/.towerignore"
  fallback_file: "~/.config/tower/.towerignore"
  precedence: [user, workspace_root, nested]
  matching: last_match_wins
```

For example, a shared user file can exclude generated content while a workspace re-includes a
needed path:

```text
# $XDG_CONFIG_HOME/tower/.towerignore
target/
node_modules/
dist/
```

```text
# <workspace>/.towerignore
!dist/fixtures/
```

The same user rules seed classification and the filesystem walker, so excluded files are absent
from inventories, searches, watches, and downstream workspace-scoped results. If the user file is
malformed, classification fails with `PathExclusionError::PolicyEvaluation`; the walker warns and
skips that matcher. When the user file exists, suppress the warning that a workspace
`.towerignore` is absent.

## Initialize without overwriting

```bash
tower init
```

Initialization creates the workspace `.tower/config.toml` and `.towerignore` only when the corresponding
file is absent. It preserves existing bytes and does not start formatters or create an
index-completion marker. If only one file exists, it creates the other. A regular existing
`.towerignore` is not an error: Tower prints a note, continues initialization, synchronizes the
marked Tower MCP guidance block, and exits 0. A second run in a fully initialized workspace
succeeds with notes for both preserved files. A non-regular `.towerignore` (such as a directory)
stops initialization. Use `tower init --sync-instructions` to refresh the guidance block without
changing either scaffold file.
See [instruction synchronization](instruction-synchronization.md) for target precedence, marker
validation, and recovery behavior.

## Canonical configuration

Use `[extensions]` for native sidecars and `[formatter.tools.<id>]` for host-owned formatters:

```toml
[extensions]
# Optional: request_timeout_secs = 30
disabled = ["lsp"]

# Optional live reload; all four fields are required to enable it.
[extensions.reload]
operation_timeout_secs = 30
initialize_timeout_secs = 10
drain_timeout_secs = 10
event_buffer_capacity = 256

[formatter.tools.rustfmt]
argv = ["rustfmt", "--edition", "{rust_edition}"]
extensions = ["rs"]

[formatter.tools.php-cs-fixer]
mode = "inplace"
argv = ["php-cs-fixer", "fix", "{path}"]
extensions = ["php"]
```

Formatter `mode` is `filter` by default (stdin to stdout) or `inplace` (the host-managed
temporary file is passed to the command). Use `{path}` when the formatter needs a path.
For Rust `filter` formatting, use `{rust_edition}` instead of hard-coding an edition. Tower
runs `cargo metadata --no-deps` from the nearest `Cargo.toml` and resolves the placeholder for
the file: it uses the target whose root contains the file, otherwise the deepest containing
target or package directory, and matches an externally referenced target source against sibling
packages through the workspace root. It honors workspace selection, legacy `[project]`
manifests, and target-specific editions. Metadata is cached per manifest and refreshed when a
dependent manifest changes. Without Cargo, Tower reads the manifests directly; a file outside
every package uses edition `2015`.

Initialization seeds this placeholder but does not rewrite an existing formatter configuration.
The generated configuration includes standard mappings; edit or remove them.

For trusted, read-only queries into other workspaces, configure explicit
`[[projects.queryable]]` entries. See [project queries](project-queries.md) for the schema,
selector rules, and safety boundary.

For bounded, read-only search of external source trees, configure `[dependencies]` roots. Roots
are scanned into a separate snapshot and are searched only when a request explicitly opts into
`scope.dependencies`; see [dependency search](dependency-search.md) for the schema and result
contract.

For optional host-owned command execution, configure an explicit `[shell]` policy. The daemon
exposes `tower_run_command` only when `enabled = true` and the allowlist is valid:

```toml
[shell]
enabled = true
timeout_secs = 30
stdout_max_bytes = 65536
stderr_max_bytes = 65536

[[shell.commands]]
name = "check"
argv = ["cargo", "check", "--workspace"]
```

Each command name is unique, 1–64 ASCII alphanumeric/`_`/`-` characters, and `argv` must have a
non-empty executable with no NUL bytes. `timeout_secs` must be 1–86,400. Each output limit must
be 1–16,777,216 bytes. Missing or disabled `[shell]` is inert; enabled policies with no commands,
duplicate names, or invalid values fail startup. Restart the daemon after changing the policy.
See [shell commands](shell-commands.md) for the tool contract and security boundary.

Agent memory is configured under the validated `[agent_memory]` section. Its storage policy,
record/query limits, privacy rules, and optional provider settings are host-owned; unknown
fields or invalid values fail startup. Choose the startup policy explicitly when durable data
is required, and keep provider enrichment disabled unless sending memory content to the
configured provider is acceptable. Use the installed configuration schema for exact field
names and limits; do not copy settings from another Tower version.

```toml
[agent_memory]
enabled = true

# Select the validated durable or in-memory startup policy in the installed schema.
# Configure limits, privacy rules, and optional provider enrichment here.
```

Changing agent-memory configuration requires a daemon restart and client reconnection. During
staged startup, `tower_memory_*` tools remain gated until host storage and the sidecar have
initialized. A recovery or storage failure blocks the affected capability; do not treat an
empty search result as proof that no durable records exist.

Semantic code retrieval is opt-in under `[semantic_context]`:

```toml
[semantic_context]
enabled = true

[semantic_context.embedding]
provider = "openai_compatible"
base_url = "http://127.0.0.1:11434/v1"
model = "nomic-embed-text"
timeout_ms = 30000
batch_size = 32
allow_remote = false

[semantic_context.timeouts]
search_ms = 30000
# reindex_ms = 900000

[semantic_context.chunking]
target_bytes = 4096
overlap_bytes = 512
max_file_bytes = 2097152

[semantic_context.store]
backend = "sqlite"
```

The section may be omitted or disabled; the four semantic tools remain discoverable but return
`status: "unsupported"` with `reason: "provider_not_configured"`, and no semantic database opens.
The service and model must already be running. `timeout_ms` bounds each embedding request;
`batch_size` caps the number of inputs in each provider request during startup catch-up;
`search_ms` bounds an interactive operation; `reindex_ms` optionally bounds a rebuild and startup
catch-up. `[extensions].request_timeout_secs` can still cap host supervision. The only supported
store is SQLite at `.tower/semantic_context/index.sqlite3`.

Optional `embedding.dimensions` validates vector size and `embedding.api_key_env` names an
environment variable for a bearer token. To send source to a non-loopback service, set
`embedding.allow_remote = true` and use an explicit HTTPS `base_url`; redirects and URL
credentials are rejected. Startup catch-up reuses stored vectors only when content, chunking,
model, dimensions, and the normalized provider endpoint all match; otherwise it batches the
affected chunks for re-embedding. An explicit `tower_semantic_reindex` always recomputes all
eligible chunks. Changing the model, vector dimensions, endpoint, or chunking settings therefore
cannot publish mixed embedding spaces and may require a full reindex. See [semantic retrieval](semantic-retrieval.md)
for the workflow and tool contract.

Workspace change history is configured under `[workspace_events]`:

```toml
[workspace_events]
max_retained_events = 10000
max_subscribers = 256
subscriber_inactivity_secs = 2592000
```

These defaults retain up to 10,000 ordered event records, 256 subscriber checkpoints, and expire
inactive checkpoints after 30 days. Values must be positive and representable; unknown keys,
zero, and overflow values fail startup. Event retention and subscriber-checkpoint retention are
independent. See [workspace event replay](workspace-event-replay.md) for the cursor contract and
history-gap recovery.

## Lint command deadlines

Configure a per-language command deadline under `[lint.<language>]`:

```toml
[lint.rust]
command = "cargo"
args = ["clippy", "--message-format=json"]
timeout_secs = 10
extensions = ["rs"]
format = "rustc-json"
target = "none"
```

`timeout_secs` is optional and must be a positive integer when present. Omit it for no
Tower-controlled duration limit. It bounds each lint command used by `tower_lint_check` or
`tower_lint_fix`, including fix preparation and the post-fix verification pass. Zero, negative,
fractional, non-integer, and unrepresentable values fail configuration loading.

Tower derives the lint host budget as:

```text
max(explicit [extensions].request_timeout_secs, 2 * max(explicit lint timeout_secs) + 1)
```

If neither host nor lint limit is configured, lint host supervision has no duration limit. Set an
external MCP client's deadline above any configured budget, with room for daemon preparation and
transport. A workspace-wide lint request can run commands for several files. See [semantic
tools](semantic-tools.md) for lint result and timeout contracts.

## LSP diagnostics budget

When `[extensions].request_timeout_secs` is configured and at least one `[lsp.<language>]` binding
is active, it must be at least `2` seconds. Tower reserves one second for the sidecar response and
generates the internal LSP initialization field
`diagnostics_timeout_secs = request_timeout_secs - 1`:

```toml
[extensions]
request_timeout_secs = 30

[lsp.typescript]
command = "typescript-language-server"
args = ["--stdio"]
extensions = ["ts", "tsx"]
```

The generated diagnostics deadline is not a TOML setting. If the host budget is omitted, LSP
requests and diagnostics have no Tower-controlled duration limit. When configured, a diagnostics
deadline expiration returns `server_timeout` while keeping the LSP sidecar and session available
for later calls. The handshake deadline also covers the final `initialized` notification write:
an expired deadline is `server_timeout`, while observed process exit is `server_crashed` and other
startup write failures are `server_transport_error`. A failed startup session is cleaned up and is
not reusable. Workspaces with no active LSP binding, or with `lsp` disabled, do not require the
two-second margin. See [semantic tools](semantic-tools.md) for capability selection, failure
classification, and result handling.

## Formatter, debug, and rr budgets

Formatter tools accept optional `timeout_secs` under `[formatter.tools.<id>]`:

```toml
[formatter.tools.rustfmt]
argv = ["rustfmt", "--edition", "{rust_edition}"]
extensions = ["rs"]
timeout_secs = 30
```

Omit it for no Tower-controlled formatter deadline. When present, it must be a positive integer
and covers the formatter subprocess and its filter/inplace commit path; atomic file updates and
bounded cleanup still apply.

Debug language entries accept optional positive `default_timeout_secs`; `[debug.record]` accepts
optional positive `record_timeout_secs`. Omit either for unlimited debug or rr operation time.
`idle_ttl_secs`, shutdown, cancellation, and process cleanup are separate lifecycle controls. See
[debugging](debugging.md) and [reverse debugging](reverse-debugging.md).

## Operation-timeout migration

Absent operation timeout settings no longer impose finite Tower deadlines. To retain an old budget,
set it explicitly: `request_timeout_secs` under `[extensions]`, `timeout_secs` under each affected
`[lint.<language>]` or `[formatter.tools.<id>]`, `default_timeout_secs` under `[debug.<language>]`,
or `record_timeout_secs` under `[debug.record]`. LSP's former internal request and diagnostics
limits are also removed; use the extension host budget when a bound is required. These operation
limits are distinct from daemon connection/preparation deadlines, idle TTLs, cancellation,
shutdown escalation, and process cleanup.

Other supported top-level tables configure LSP, debugging, and daemon behavior. Use the
corresponding reference for those fields.

## Staged startup and readiness

The daemon has separate startup phases:

1. Claim the workspace daemon socket and recover only a stale, unowned socket.
2. Prepare and reconcile the eligible workspace inventory.
3. Publish the daemon connection so clients can connect while background work continues.
4. Start extensions, synchronize their indexes and event streams, then publish their capabilities.

Do not infer readiness from a successful MCP connection. A client may connect during phases 2–4;
tools without a catch-up dependency may already be discoverable, while dependent tools remain
gated until their required extension capability is ready. Use the
readiness/startup fields in the installed MCP schemas or native diagnostic tools to distinguish
`starting`, `ready`, and failed/unavailable capabilities. Retry a gated request after readiness
instead of sending traffic directly to a starting sidecar.

Readiness is published atomically for a startup generation. If preparation, extension startup, or
catch-up fails, keep the affected capability unavailable, report the typed failure and timing
diagnostics, and clean up resources owned by that startup generation before recovery or retry.
Do not treat a partially initialized extension as ready.

## Migrate legacy configuration

The top-level `[plugins]` schema is rejected, including an empty table, `disabled`,
formatter entries, and files mixing legacy and canonical sections. Startup fails before
the engine or any sidecar starts, and the file remains unchanged.

Migrate manually: move extension settings to `[extensions]` and formatter entries to
`[formatter.tools.<id>]`, review the result, then restart. Tower does not rewrite legacy
configuration automatically.

## Workspace preparation and reconciliation

Before serving workspace-dependent requests, the daemon reconciles the eligible filesystem inventory with the
persisted index on every startup, even when a previous completion marker exists. It uses the
user-level and workspace `.towerignore` layers and the same eligibility rules as `tower_reindex`, preserves identities for
surviving paths, and reports added, removed, and unchanged counts on stderr:

```text
tower: reconciled index — 2 added, 1 removed, 310 unchanged
```

The update is transactional and idempotent. A failed reconciliation exposes no partial
workspace service; retry startup against the same persisted state. Unchanged files are not
re-read, rehashed, or rewritten merely because the daemon restarted.

## Watcher and extension catch-up

The native watcher manages directory subscriptions from the same configured workspace walker used
by indexing. It does not recursively watch ignored directory trees, which prevents ignored content
from consuming Linux inotify capacity. This includes trees excluded by the user-level
`.towerignore`. Directory creation, moves, and workspace or nested `.towerignore` changes
reconcile the subscription set and index eligibility; a populated tree moved into scope is indexed,
and a tree moved out of scope is removed from the index. Do not infer watch coverage from a raw
filesystem event inside an ignored subtree.

Startup and watcher recovery use a serialized catch-up barrier. Buffer watcher events while
workspace preparation is in progress; reconcile them, then deliver ordered events and replay
evidence to eager subscribers before acknowledging the barrier. Extension indexes and event
streams must be synchronized before their capabilities become ready. Treat readiness as false
until the relevant barrier succeeds.

A watcher channel, storage, sidecar, or catch-up failure is typed and blocks the affected
capability. Preserve the active daemon where possible, clean up failed startup ownership, and
retry recovery rather than serving a partially converged index. The persistent workspace event
journal can replay committed changes after a restart, but it does not make lazy extension
subscriptions valid; make event-consuming extensions eager.

## Socket ownership and diagnostics

Resolve the workspace to its canonical root before selecting a daemon socket. The normal socket
is `<canonical-workspace>/.tower/daemon.sock`. If that path exceeds the Unix socket address
limit, Tower uses `$XDG_RUNTIME_DIR/tower/<hash>.sock`, where the hash is derived from the same
canonical root. Absolute, relative, and symlinked spellings of one workspace therefore reach one
daemon regardless of whether the selected socket is short or uses the runtime-directory fallback.
Without `XDG_RUNTIME_DIR`, long socket paths have no runtime fallback and may still fail the
platform limit.

```yaml
workspace_aliases:
  - /work/app
  - ./app
  - /work/link-to-app
canonical_workspace: /work/app
daemon_socket: /work/app/.tower/daemon.sock
same_daemon: true
```

Only the owning daemon may publish the active socket generation. Probe liveness before removing
a socket: never delete a live owner, and recover a stale socket only after the probe proves it is
unowned. A generation mismatch indicates an obsolete client or publication; reconnect through the
workspace daemon instead of reusing the stale session.

Use startup/readiness diagnostics when timing or extension failures are unclear. Capture the
startup phase, capability state, failure code, and generation from the installed wire/MCP schema;
do not assume that transport success means sidecar readiness. Startup instrumentation is intended
to make slow extension initialization, failed catch-up, cancellation, and cleanup observable.

Lazy extensions cannot subscribe to file events. Persistent workspace replay is an explicit
subscriber workflow, not an implicit lazy-extension subscription.
See [extensions](extensions.md) for activation and delivery rules, [workspace event replay](workspace-event-replay.md) for recovery, and [setup](setup.md)
for workspace resolution and daemon lifecycle. See [watcher and LSP events](watcher-events.md)
for directory-level filtering and watched-file forwarding.
