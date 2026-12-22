# Local extension watch

Use the foreground watcher to rebuild, validate, and activate one local extension
after source changes. It supervises a direct child process; arguments after `--`
are passed as argv without a shell.

## Invocation

```bash
tower extension watch <NAME> <SOURCE> \
  --artifact <WORKSPACE_ARTIFACT> \
  --watch <SOURCE_INPUT> \
  --watch <OTHER_INPUT> \
  -- <BUILD_ARG>...
```

Example for a Rust extension:

```bash
tower extension watch weather ./weather \
  --artifact ./target/debug/weather_extension \
  --watch ./weather/src \
  --watch ./weather/extension.toml \
  -- cargo build --manifest-path ./weather/Cargo.toml
```

Required inputs:

- `<NAME>` must match the extension manifest name.
- `<SOURCE>` must contain `extension.toml`.
- `--artifact` names the deterministic staged artifact destination.
- `--watch` is repeatable and names existing source files or directories.
- `-- <BUILD_ARG>...` is required and is executed directly, without shell expansion.

The workspace is resolved by `--workspace-dir`, then `TOWER_WORKSPACE`, then the
current directory. Source, artifact, manifest, and watch paths must remain inside
the canonical workspace; parent components and symlink escapes are rejected.

## Activation policy

The watcher groups rapid filesystem events, builds a candidate, validates the
staged package, and promotes it only after validation succeeds. A failed build or
validation leaves the active extension untouched. Ctrl-C cancels the session and
does not promote a candidate.

Automatic daemon restart is disabled by default. Enable it only in a workspace
dedicated to extension development:

```toml
[extension_watch]
dedicated_workspace = true
grouping_interval_ms = 200
restart_attempt_limit = 3
```

`grouping_interval_ms` must be positive and controls event coalescing.
`restart_attempt_limit` must be positive and bounds activation and rollback
retries. With `dedicated_workspace = false`, the watcher keeps the validated
artifact and prints manual activation guidance instead of restarting the daemon.

The watcher coordinates with staged daemon and extension readiness and active dispatch counts. It
does not disrupt in-flight tool calls; if safety checks or bounded recovery fail,
the previous active artifact remains in service and the candidate remains staged
for manual handling. Ignored or untracked filesystem events are not published or staged for index
updates. On shutdown, stop the callback loop before producing further filesystem activity.

## Linked packages

For scaffolding, static validation, linking, canonical persistence, and startup discovery, see
[external extension development](extension-development.md). Use `extension watch` for repeated
local rebuilds and `extension check` to validate a package without launching its executable.
