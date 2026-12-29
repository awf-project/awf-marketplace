# Watcher and LSP events

Use the indexed workspace event stream as the source of truth for live file scope and LSP watched
files. Tower also records committed workspace change metadata in a persistent journal for cursor-
based recovery; the native watcher and LSP sidecar must not maintain independent recursive
filesystem views.

## Directory watch filtering

Tower builds native directory subscriptions from the configured workspace walker used by the index.
It seeds the walker with the optional user-level `.towerignore`, then applies workspace and nested
`.towerignore` rules before registering watches. This is especially important on Linux: an ignored
tree must not consume one inotify watch per directory.

Reconcile subscriptions and index membership when any of these occur:

- a directory is created, removed, or moved;
- a directory crosses the ignored/tracked boundary;
- an ignore rule is created or changes.

When a populated tree moves into an eligible directory, add watches and index its eligible contents.
When it moves into an ignored directory, remove its watches and index entries. Preserve live sync for
both directions; do not require a restart or a manual reindex.

## Indexed event contract

After reconciliation, eager subscribers receive ordered lifecycle events, and the same committed
changes are appended to the persistent workspace event journal. Use one lifecycle kind per
path:

```yaml
event:
  kind: changed
  path: src/config.toml
```

The relevant kinds are `indexed` for initial/catch-up inventory, `changed` for an existing path,
and `deleted` for a path leaving the eligible index. Ignore events for paths outside the configured
workspace or excluded by current rules. Startup buffers filesystem activity, reconciles the index,
then delivers the ordered stream. Lazy subscribers do not receive historical live events; use the
persistent journal's explicit subscriber/replay protocol for restart recovery. See [workspace event
replay](workspace-event-replay.md).

## Dynamic LSP watched files

The LSP sidecar advertises dynamic watched-file capability support. When a language server registers
or unregisters `workspace/didChangeWatchedFiles` watchers, Tower parses the registration, keeps its
glob patterns, and matches them against indexed workspace events. Use LSP file URIs for notifications;
do not pass workspace-relative paths directly to the server.

Conceptual registration:

```yaml
method: client/registerCapability
params:
  registrations:
    - id: manifest-watch
      method: workspace/didChangeWatchedFiles
      registerOptions:
        watchers:
          - globPattern: "**/package.json"
          - globPattern: "**/*.lock"
```

Tower forwards only matching lifecycle changes to active sessions:

```yaml
method: workspace/didChangeWatchedFiles
params:
  changes:
    - uri: file:///workspace/app/package.json
      type: 2 # Changed
    - uri: file:///workspace/app/new.lock
      type: 1 # Created
    - uri: file:///workspace/app/old.lock
      type: 3 # Deleted
```

Use LSP change types `1` (created), `2` (changed), and `3` (deleted). Match normalized workspace
paths with the registered glob semantics, then percent-encode the path in the `file:` URI. A
registration must not cause Tower to spawn a language-server session solely to receive a watch
event; broadcast a matching event only to sessions that are already active. Close, delete, index,
and unopened-file events follow the same no-spawn rule. Existing document synchronization for
served source files remains separate from watched-file notifications. See [LSP sessions]
(lsp-sessions.md) for verified-root routing and session leases.

Manifest or configuration changes become visible to active servers through the same indexed event
path. Do not add a direct notify watcher in the LSP extension, and do not assume a server sees a
change merely because the native filesystem watcher observed it: the path must be eligible, indexed,
and matched by the server's registered glob.
