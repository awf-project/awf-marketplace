# AST, LSP, lint

## AST

Language support depends on the workspace's Tower AST configuration. If the
tool reports the file as unsupported, use a configured language server or text search.
Spans use bytes and zero-based rows/columns.

Parser grammar updates can change accepted syntax and node spans while preserving
public node kinds. After changing a parser dependency, run `tower_ast_reindex`
before relying on AST results from existing files.

| Tool (`tower_ast_` prefix) | Arguments |
|---|---|
| `get_outline` | `path` |
| `find_symbols` | `path`, `symbol_name`, `kind` |
| `read_symbol` | `path`, `symbol_name`, `kind?` |
| `search_symbols` | `name`, `kind?` |
| `reindex` | none; rebuild cold/incomplete cross-file symbol cache |

Anchored writes: `replace_symbol_body`, `insert_before_symbol`, `insert_after_symbol`,
`delete_symbol`, all under `tower_ast_`. Selector: `path`, `symbol_name`, optional `kind`;
`replacement` required except for delete. Preview with `dry_run:true`.

Exactly one symbol must resolve. `ambiguous_symbol` returns candidates; filter by `kind`.
If ambiguity remains, use candidate spans and a version-guarded range edit.
Body replacement preserves signature; for brace-delimited functions supply the interior,
without braces. Bodyless declarations cannot use it. Delete removes only the declaration,
not references. Signature changes require range edits, not a dedicated semantic tool.
Apply/CAS/partial-write rules: [safe edits](safe-edits.md).

For reference-aware deletion, use the native `tower_safe_delete_symbol`, not
`tower_ast_delete_symbol`. It resolves the declaration through AST, asks the configured LSP
backend for references and cleanup edits, and applies only a complete validated plan. It blocks
when live references lack complete cleanup or when semantic analysis is unavailable or invalid;
see [safe delete](safe-delete.md) for the request and result contract.

## LSP

`.tower/config.toml`:

```toml
[lsp]
idle_timeout_secs = 300

[lsp.rust]
command = "rust-analyzer"
args = []
extensions = ["rs"]

[lsp.typescript]
command = "typescript-language-server"
args = ["--stdio"]
extensions = ["ts", "tsx"]

[lsp.python]
command = "pyright-langserver"
args = ["--stdio"]
extensions = ["py"]
```

Each `[lsp.<language>]` binds one server to extensions without dots. `command` may be a
PATH lookup or explicit path; relative explicit paths resolve from the workspace root. For an
absolute executable, preserve the configured invocation name when launching it; do not replace
the basename with a canonical target name. This matters for multicall launchers such as `rustup`:

```toml
[lsp.rust]
command = "/home/me/.cargo/bin/rustup"
args = ["run", "stable", "rust-analyzer"]
extensions = ["rs"]
```

The launcher must still see its configured invocation name so it can select the requested
toolchain behavior. Validate the resolved executable without losing that name.
`args` defaults to `[]`. Omit `idle_timeout_secs` to keep spawned sessions resident.
Malformed config is fatal at startup; absent `[lsp]` means no LSP servers.

The LSP sidecar lazily spawns one session per configured language and verified project root,
leases it during active work, reuses it for the same key, evicts dead/idle sessions, and respawns
on the next request. It verifies workspace ownership through the language's Cargo, Go, TypeScript,
or package-workspace declarations; it does not merge unrelated projects by shared ancestry or
server command. Monorepos may have multiple sessions for one language. See [LSP sessions]
(lsp-sessions.md) for the key, lease, passive-event, and process-tree lifecycle.
Nested project roots are preserved for language-server initialization, while navigation paths
remain workspace-relative. Apply the effective `.towerignore` policy, including the user-level,
workspace-root, and nested `.towerignore` files, to navigation results. Cache the policy decision per result path rather
than assuming the server root is the workspace root. If an exclusion rule cannot be read or
parsed, return a structured policy failure instead of silently returning a filtered result.

`tower_lsp_diagnostics`, `tower_lsp_definition`, `tower_lsp_references`,
`tower_lsp_hover`, `tower_lsp_implementations`, `tower_lsp_type_hierarchy`,
`tower_lsp_rename`.
Positions: zero-based `line`, UTF-16 code-unit `character`.

Use `tower_lsp_type_hierarchy` for supertypes, subtypes, or both at a symbol position. Its
`direction` is required; inspect `supported` before consuming the result arrays. The tool is
read-only and preserves external dependency/SDK symbols with explicit external locations. See
[type hierarchy](type-hierarchy.md) for the schema, location contract, and fallback behavior.

Read-only result shapes:

```json
{"path":"src/main.rs"}
```

```json
{"path":"src/main.rs","line":12,"character":8}
```

Unsupported read-only operations return normal tool results with `supported:false`,
empty/null payload, and optional `outcome`; fall back to AST/text tools. Runtime backend
failures may surface as tool errors or as structured `outcome` on rename.

`outcome` fields: `status` (`unsupported` or `error`), `code`, `language`, `command`,
`operation`, `path`, `phase` (`startup` or `runtime`), `message`. Stable codes:
`language_not_configured`, `capability_unavailable`, `server_missing`, `invalid_command`,
`server_not_executable`, `server_launch_failed`, `server_crashed`, `server_timeout`,
`server_transport_error`, `server_malformed_response`, `server_error`, `workspace_policy_error`.

`workspace_policy_error` identifies a failure while applying workspace or nested exclusion
policy. Treat it as an explicit navigation failure and surface its message/path to the caller;
do not reinterpret it as `unsupported` or as an empty result.

Dynamic `workspace/didChangeWatchedFiles` registrations are handled by the LSP sidecar and matched
against Tower's indexed workspace events, not by a second filesystem watcher. The registration,
matching, create/change/delete notification shapes, and session lifecycle are documented in
[watcher and LSP events](watcher-events.md).

Diagnostics resources: one `lsp://<language>/diagnostics` URI per configured language.
`tower_lsp_diagnostics` remains the direct pull path; resource-updated notifications signal
new published diagnostics when the client subscribes.

### Bounded diagnostics

`tower_lsp_diagnostics` synchronizes the current document before querying the server. Tower
selects the protocol from capabilities advertised during initialization:

- If `diagnosticProvider` is advertised, request `textDocument/diagnostic` and use its explicit
  result, including an explicit empty result for no diagnostics.
- Otherwise, wait for `textDocument/publishDiagnostics`; no publication is not equivalent to an
  empty diagnostic list.

Push diagnostics can emit resource-updated notifications for the language's diagnostics resource.
Document synchronization and the diagnostics request share the generated diagnostics deadline.
When that deadline expires, return a structured runtime outcome rather than treating the MCP
transport as failed. If no host budget is configured, do not synthesize a finite diagnostics
deadline:

```json
{
  "supported": true,
  "diagnostics": [],
  "outcome": {
    "status": "error",
    "code": "server_timeout",
    "operation": "diagnostics",
    "phase": "runtime"
  }
}
```

Do not quarantine or restart the sidecar after `server_timeout`; the resident session remains
usable and a later diagnostics call may recover. Timeout outcomes should preserve stable detail
fields for the operation, supervision layer, and applied budget when available. MCP cancellation
is distinct from `server_timeout`: propagate it to the active LSP request and reap the cancelled
work. Configure the optional host margin in [configuration and startup](configuration-and-startup.md).

### Initialization failure classification

Treat the final `initialized` notification write as part of the LSP handshake. If that write fails,
return an actionable structured `outcome` instead of a generic tool or MCP transport failure:

- `server_crashed`: the reader observed that the language-server process exited during startup.
- `server_timeout`: the handshake deadline expired while the final initialization write was pending.
- `server_transport_error`: the write failed for another transport reason while the process remained
  readable and the deadline had not expired.

Preserve the handshake deadline through this final write. Do not classify a write failure as
`server_transport_error` merely because the write returned an error after the deadline elapsed.
Discard the failed startup session and clean up its process tree; do not return it to the resident
session pool. Keep public diagnostics sanitized and branch on `outcome.code`:

```yaml
lsp_initialization_failure:
  supported: true
  outcome:
    status: error
    operation: initialize
    phase: startup
    code: server_timeout # server_crashed or server_transport_error are also valid
```

`tower_lsp_rename`: `path`, `line`, `character`, `new_name`, optional `dry_run`.
Preview affected files before applying. `prepareRename` runs internally when supported;
no separate MCP tool. `not_renameable` is a resolution failure.
Accepts text edits in `changes`/`documentChanges`; rejects file create/rename/delete
resource operations before writes. Rename returns:

```json
{"path":"src/lib.rs","line":10,"character":7,"new_name":"renamed","dry_run":true}
```

Dry-run result: `spans`, combined `preview`, `per_file`. Applied result: `applied`,
`files_changed`, `spans`, optional `preview`, `per_file`. Structured error result:
`code`, `message`, optional `path`, optional `outcome`. Stable rename error codes:
`not_renameable`, `unsupported_workspace_edit`, `unsupported_language`, `invalid_range`,
`backend_error`. Host apply failures stay in `per_file[*].error`.

Text replacement is not reference-aware rename.

Workspace path moves use `tower_rename_path`, not `tower_lsp_rename`. With semantic planning
enabled, the LSP extension advertises a read-only path-rename planning tool backed by
`workspace/willRenameFiles`; it returns a complete move set and workspace edits for the
native tool to validate and apply. See [path rename](path-rename.md) for the public contract,
policy choices, and CAS workflow.

## Lint

```toml
[lint.rust]
command = "cargo"
args = ["clippy", "--message-format=json"]
timeout_secs = 10
extensions = ["rs"]
format = "rustc-json"
target = "none"
```

`timeout_secs` is an optional positive integer in seconds and applies to each lint command,
including fix preparation and the post-fix verification pass. Omit it for no Tower-controlled
duration limit. Invalid values fail configuration loading. Tower derives a lint-specific host
deadline only for explicitly limited commands; the client deadline must also allow daemon
preparation and transport.

`tower_lint_check` reports diagnostics. Runner failures are successful tool payloads, not MCP
transport errors:

```json
{
  "supported": false,
  "diagnostics": [],
  "error": {"code": "lint_timeout", "message": "lint command timed out", "operation": "lint", "layer": "extension", "budget_ms": 10000}
}
```

Stable check error codes include `lint_missing_binary`, `lint_unparseable_output`,
`lint_nonzero_exit`, `lint_timeout`, and `lint_invalid_config`. On timeout Tower terminates and
reaps the command's process tree.

`tower_lint_fix` previews with
`{"path":"src/lib.rs","dry_run":true}`; omit dry-run to apply. Omit `path` to process
all matching indexed files. `unsafe:true` opts into non-safe suggestions.
Fix extraction: `rustc-json`, `eslint-json`; `generic-regex` supports diagnostics only.

Inspect `files_changed`, `fixes_skipped` (unsafe, unsupported, overlap, CAS, invalid range),
`remaining_diagnostics` (one follow-up pass after writes). Dry-run `fixes_applied` counts
previewed fixes while `files_changed` stays zero. A timeout during fix preparation returns
`lint_fix_unavailable` without changing files. A timeout during post-write verification returns
`lint_fix_apply_failed`, retains the timeout cause, and reports that edits were applied.
Formatting uses host `workspace/requestFormat`; no `tower_fmt_format` MCP tool.
