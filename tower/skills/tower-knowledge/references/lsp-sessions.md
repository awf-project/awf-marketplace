# LSP sessions

Use the LSP session pool as a lifecycle boundary, not as a global server cache. Tower may reuse a
language-server process only when it can verify that the file belongs to the same language-specific
workspace root.

## Verify workspace ownership before reuse

Resolve a project root only from a language's workspace declaration:

- Rust: Cargo workspace/package ownership.
- Go: Go workspace ownership.
- TypeScript: TypeScript project/workspace ownership.
- JavaScript: package-manager workspace ownership.

Do not merge projects merely because they share a filesystem ancestor, language, or server command.
Key each resident session by `(language, verified_root)`. An unrelated project must receive a
different session even when it uses the same executable.

Conceptual routing:

```yaml
requests:
  - path: crates/api/src/lib.rs
    language: rust
    verified_root: .
    session_key: [rust, .]
  - path: tools/src/main.rs
    language: rust
    verified_root: tools
    session_key: [rust, tools]
isolation:
  same_verified_root: reuse
  different_verified_root: isolate
  unverified_ownership: do_not_merge
```

Keep nested verified roots distinct when the language server requires separate project context.
Preserve the resolved root for server initialization while keeping public request paths
workspace-relative. See [semantic tools](semantic-tools.md) for request and result contracts.

Treat initialization as part of session startup. A failure while writing the final `initialized`
notification makes the session unusable: report the classified `server_crashed`, `server_timeout`,
or `server_transport_error` outcome, clean up the complete process tree, and do not make the entry
resident. See [semantic tools](semantic-tools.md) for the classification rule and handshake
deadline behavior.

## Lease and evict sessions

Lease a session for every active LSP operation, including document synchronization and diagnostics.
Do not evict a leased session. Release the lease when the operation completes, fails, or is
cancelled. Sweep resident entries for dead processes and for entries idle beyond
`[lsp].idle_timeout_secs`; start a fresh session on the next active request.

```yaml
session:
  key: [typescript, packages/editor]
  state: leased
  leases: 1
  idle_timeout_secs: 300
after_operation:
  state: resident
  leases: 0
  eviction: when_dead_or_idle
```

An idle timeout controls resident-session eviction; it does not replace request budgets,
cancellation, or daemon shutdown. Omit it only when resident sessions should remain until another
lifecycle event.

## Route passive events without spawning

Do not start a language server merely to route a close, delete, index, or watched-file event.
Route document and watched-file events only to sessions that are already active and own the
verified root. Indexing or deleting an unopened file must not create a session. An active request
may lease or start the matching session before synchronization.

```yaml
event:
  kind: changed
  path: packages/editor/package.json
  verified_root: packages/editor
routing:
  active_matching_sessions: notify
  inactive_matching_sessions: skip
  missing_session: do_not_spawn
```

The indexed event stream remains the source of truth for watched-file notifications; see
[watcher and LSP events](watcher-events.md).

## Clean up complete process trees

Launch each resident language server in an isolated process group. On eviction, cancellation, or
shutdown, attempt bounded graceful termination first, then force termination if the server or any
descendant remains. Reap direct and descendant processes before reporting cleanup complete.

```yaml
cleanup:
  process_group: isolated
  sequence: [graceful, bounded_wait, forced, reap_descendants]
  guarantee: no_server_or_descendant_survives
```

Treat cleanup failures as lifecycle failures and do not return a supposedly reusable session to the
pool. Process-tree cleanup protects workspace confidentiality and prevents helper processes from
outliving an evicted server.
