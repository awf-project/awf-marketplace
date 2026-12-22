# Edit contracts

For existing files, `tower_read_file` with `with_version:true` returns content and
`version` (SHA-256 of raw bytes). Pass it as `expected_version` to `tower_edit_range`
or `tower_create_file`. Symbol-only reads do not supply whole-file versions.
Missing/null guards make native writes unconditional; `create_file` can overwrite.

Ranges are UTF-8 byte offsets `[start_byte,end_byte)`, with character-boundary endpoints:
equal offsets insert; empty replacement deletes. No implicit formatting.
Compute offsets from the versioned content. CAS conflict → reread and recompute;
never drop the guard or reuse stale offsets.

`tower_global_replace` affects all indexed occurrences, including comments/strings/prose.
`expected_versions` guards only listed paths; it **does not limit scope**. Search occurrences
first; use LSP rename for references or targeted edits for selective replacements.

AST/LSP edits use host `workspace/applyEdits`. Preview with `dry_run:true`; applying
recomputes against current content, so preview reserves nothing. Each mutating semantic
span needs a matching `base_hash`; overlapping spans reject that file's batch.
Inspect `per_file`, skipped edits, and `cas_conflict`; resolve/preview again after conflict.
Writes are atomic **per file**, with no cross-file rollback; global replacement and LSP
symbol rename can partially succeed across files. Workspace path rename validates the
native move plan before applying it and preserves VFS identity. Inspect structured path
rename failures and sanitized error fields; see [path rename](path-rename.md).
LSP rename may return structured unsupported/error payloads before host writes; inspect
`code`, `outcome`, and `per_file[*].error`.

`tower_safe_delete_symbol` is stricter than ordinary semantic edits: it validates the complete
declaration-removal and reference-cleanup plan, including all files and resolve-time hashes,
before the first write. It fails closed for incomplete, stale, overlapping, malformed, or
workspace-external cleanup. A later filesystem or persistence failure can still report
`partial_commit`; inspect per-file outcomes and `status` before retrying. See
[safe delete](safe-delete.md).

Tool-specific contracts: [semantic tools](semantic-tools.md).
