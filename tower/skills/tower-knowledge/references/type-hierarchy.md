# Type hierarchy

Use `tower_lsp_type_hierarchy` to inspect inheritance relationships through a configured language
server. It is read-only and returns supertypes, subtypes, or both for a symbol position.

## Configure and query

Bind the file extension to an LSP server in `.tower/config.toml`; restart the daemon after changing
the configuration:

```toml
[lsp.rust]
command = "rust-analyzer"
args = []
extensions = ["rs"]
```

Call the namespaced tool with a workspace-relative path. `line` and `character` are zero-based;
`character` is a UTF-16 code-unit offset:

```json
{
  "name": "tower_lsp_type_hierarchy",
  "arguments": {
    "path": "src/lib.rs",
    "line": 12,
    "character": 7,
    "direction": "both"
  }
}
```

Use `supertypes` for parent types, `subtypes` for derived types, or `both` for separate result
arrays.

## Result locations

A supported response contains `supertypes` and `subtypes` arrays. Each item preserves `name`,
`kind`, optional `detail`, `range`, and `selectionRange`; ranges use zero-based UTF-16 coordinates.

```json
{
  "supported": true,
  "supertypes": [
    {
      "name": "Base",
      "kind": "class",
      "detail": null,
      "range": { "line": 2, "character": 6, "endLine": 2, "endCharacter": 10 },
      "selectionRange": { "line": 2, "character": 6, "endLine": 2, "endCharacter": 10 },
      "path": "src/base.rs",
      "externalUri": null,
      "external": false
    }
  ],
  "subtypes": []
}
```

Workspace items have a workspace-relative `path` and `external:false`. Items outside the workspace
remain visible with `path:null`, their `externalUri`, and `external:true`:

```json
{
  "path": null,
  "externalUri": "file:///external/library.rs",
  "external": true
}
```

Never pass `externalUri` to a workspace mutation tool. External hierarchy results are explicitly
read-only; Tower does not treat them as writable workspace paths.

## Unsupported and failure behavior

If no server is configured or it does not advertise type hierarchy, the call succeeds with empty
arrays and `supported:false`; inspect the `outcome` for the unsupported reason and fall back to AST
navigation or text search. Malformed arguments return a JSON-RPC error. Backend failures use the
standard read-only LSP outcome envelope and do not modify workspace files.

See [semantic tools](semantic-tools.md) for shared LSP configuration, session behavior, positions,
and outcome codes.
