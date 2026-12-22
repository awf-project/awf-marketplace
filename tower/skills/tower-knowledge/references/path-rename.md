# Workspace path rename

Use `tower_rename_path` to move one workspace-relative file or directory while preserving
Tower VFS identity and durable index state. The operation validates workspace safety,
coordinates with the live watcher, and emits extension notifications after persistence.
Do not model a path move as text replacement or `tower_lsp_rename`.

## Preview, then apply

Always preview first. The preview is read-only and returns the validated move plan,
conflicts, and any planned semantic edits.

```yaml
name: tower_rename_path
arguments:
  source: src/old_name.rs
  destination: src/new_name.rs
  dry_run: true
  semantic_policy: best_effort
```

Apply the same request after reviewing the plan. Omit `dry_run` or set it to `false`.
For directories, `source` and `destination` name the directory roots; Tower validates
the complete descendant move set and preserves each surviving file identity.

```yaml
name: tower_rename_path
arguments:
  source: src/old_name.rs
  destination: src/new_name.rs
  dry_run: false
  semantic_policy: best_effort
```

## Semantic policy

Set `semantic_policy` explicitly:

- `none`: move paths only; do not request LSP semantic edits.
- `best_effort`: request path-rename edits when the configured LSP supports them; apply
  the native move if semantic planning is unavailable or fails.
- `required`: reject the operation unless semantic planning succeeds and produces a
  valid complete move set.

The LSP extension uses `workspace/willRenameFiles` for read-only planning. It can update
imports and other language-server references, but it does not own the filesystem move.
Use `required` when stale references are unacceptable; use `best_effort` when moving
non-code assets or when language-server coverage is optional.

## CAS and safety

Pass `expected_versions` for files whose contents must not change between preview and
apply. Obtain each SHA-256 with `tower_read_file` and `with_version:true`, then reread
and preview after a CAS conflict; never reuse stale hashes.

```yaml
name: tower_rename_path
arguments:
  source: src/old_name.rs
  destination: src/new_name.rs
  semantic_policy: required
  expected_versions:
    src/old_name.rs: 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef
```

Reject paths that escape the workspace or violate the shared exclusion policy, including
ignored, temporary, or hidden paths where applicable. Keep source and destination
workspace-relative. Treat sanitized structured failures as public API: inspect the error
code/message and correct the request rather than exposing filesystem or host details.

## Operational checks

After apply, inspect the result for moved paths, semantic-edit status, and persistence
errors. The native tool and watcher share rename coordination, so an engine-owned move's
echo is consumed without duplicate reconciliation; external moves still reconcile normally.
If durable persistence fails, treat the operation as failed, wait for daemon readiness,
and verify the indexed paths before retrying. Do not manually issue a second move based
only on a transport-success response.

Keep symbol rename and path rename separate:

- `tower_lsp_rename` changes an identifier at a source position.
- `tower_rename_path` changes a workspace file or directory and may plan reference edits.
