# Reference-aware safe deletion

Use `tower_safe_delete_symbol` when removing a declaration must also account for references.
The native tool resolves exactly one declaration through AST, asks the configured semantic
backend for references and cleanup edits, validates the complete plan, then applies it through
the host mutation path. It fails closed when analysis cannot prove safe cleanup.

## Request

Preview first. `path` is workspace-relative; `symbol_name` must be nonempty. Add `kind` when
the name is ambiguous. Set `dry_run:true` to return the plan without changing files, versions,
or index state.

```yaml
name: tower_safe_delete_symbol
arguments:
  path: src/unused.rs
  symbol_name: obsolete_helper
  kind: function
  dry_run: true
```

Supported `kind` values are `function`, `struct`, `enum`, `trait`, `impl`, `method`, `module`,
`type_alias`, `const`, `static`, `macro_def`, and `class`.

If the preview returns `status: previewed`, inspect `proposed_edits` and `affected_files`, then
repeat the same request with `dry_run:false`:

```yaml
name: tower_safe_delete_symbol
arguments:
  path: src/unused.rs
  symbol_name: obsolete_helper
  kind: function
  dry_run: false
```

Dry-run does not reserve versions. Re-preview after any source change; apply can otherwise return
`cas_conflict`.

## Result and safety policy

The result includes `status`, optional `blocking_reason`, the resolved `declaration`,
`references`, `proposed_edits`, ordered `affected_files`, and optional `mutation_result`.

`status` values:

- `previewed`: complete plan validated; no mutation occurred.
- `applied`: requested mutation completed.
- `blocked`: no write was attempted; inspect `blocking_reason`.
- `partial_commit`: a commit-time filesystem or persistence failure occurred; inspect per-file
  outcomes before retrying.

Validation and CAS checks happen before the first write. A complete reference lookup can allow a
recursive function whose only uses are inside the declaration to be removed without cleanup
edits. Any usage outside the removed declaration requires complete backend cleanup. Unresolved,
unavailable, timed-out, malformed, stale, overlapping, incomplete, or workspace-external plans
block the operation.

Stable `blocking_reason` values are `not_found`, `ambiguous_symbol`, `invalid_declaration`,
`capability_unavailable`, `references_unresolved`, `live_references`, `cleanup_incomplete`,
`invalid_cleanup`, `cas_conflict`, and `backend_error`. Branch on these values, not diagnostic
text. Backend paths and details are sanitized.

Do not substitute `tower_ast_delete_symbol`: it deletes only the declaration span and leaves
references and call sites unchanged.
