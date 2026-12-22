# Initialization Diagnostic

Use `check_kb_initialized` to choose the project initialization path. It is read-only and idempotent. It inspects the active KB state and scans the selected project root for artifact names and file metadata; it never reads artifact contents.

## CLI usage

Run from an initialized ZPM CLI context and pass the target with `--project-root`; the target may be a different directory. Omit `--project-root` only when the current working directory is already an initialized ZPM project. If no initialized context exists, run `zpm init` directly.

```yaml
steps:
  - name: Choose the initialization path
    shell: bash
    run: |
      set -euo pipefail
      result=$(zpm check-kb-initialized --project-root /workspace/my-project --format json)
      payload=$(jq -er '.[0] | fromjson' <<<"$result")
      jq -r '.recommendation' <<<"$payload"
```

The CLI name is `check-kb-initialized`; the MCP name is `check_kb_initialized`.

## MCP request

`project_root` is optional and must be a non-empty string when supplied. The server returns the diagnostic JSON inside `result.content[0].text`.

```yaml
jsonrpc: "2.0"
id: 1
method: tools/call
params:
  name: check_kb_initialized
  arguments:
    project_root: /workspace/my-project
```

Omit `arguments` or `project_root` to scan the server's current working directory.

## Decision logic

Apply the first matching rule:

| KB state | Detected artifacts | Recommendation |
|---|---|---|
| non-empty | any | `kb_populated_no_action` |
| empty | one or more | `brownfield_init_recommended` |
| empty | none | `greenfield_ready` |

`greenfield_ready` and `brownfield_init_recommended` mean the project is ready for `zpm init`; the latter signals that existing project guidance and configuration should be reviewed before changing files.

## Response shape

```json
{
  "kb_state": {
    "empty": true,
    "predicates_count": 0,
    "facts_count": 0,
    "assumptions_count": 0,
    "last_snapshot": null,
    "last_snapshot_at": null
  },
  "detected_artifacts": {
    "adrs": ["docs/ADR/0001-overview.md"],
    "agent_instructions": ["AGENTS.md"],
    "readme": ["README.md"],
    "manifests": ["package.json"],
    "ci": [".github/workflows/ci.yml"]
  },
  "recommendation": "brownfield_init_recommended"
}
```

`kb_state.empty` is true when the KB has no facts and no active assumptions; rule-only predicates do not make it populated. `kb_state.last_snapshot_at` is an ISO-8601 timestamp or `null`. Artifact arrays are sorted and contain root-relative paths. Repeating the same request against unchanged state returns the same values.

## Artifact categories

The scanner traverses the root through three directory levels and follows no symlinks. It categorizes names only:

- `agent_instructions`: `AGENTS.md`, `CLAUDE.md`, or `GEMINI.md` at any scanned level.
- `readme`: root files whose names start with `README`.
- `manifests`: root `build.zig`, `build.zig.zon`, `package.json`, `Cargo.toml`, `composer.json`, `go.mod`, or `pyproject.toml`.
- `adrs`: Markdown files directly under `docs/ADR/`.
- `ci`: root `.gitlab-ci.yml` and YAML files directly under `.github/workflows/`.

Do not treat an artifact match as proof that the file is valid or that its contents are safe to read.

## Errors and privacy

- Missing, non-object, or malformed arguments return `InvalidArguments`.
- An empty or non-string `project_root` returns `InvalidArguments`.
- A nonexistent path or a path that is not a directory returns `InvalidArguments`.
- The diagnostic does not expose file contents, KB facts, assumption facts, credentials, or absolute root paths.
- It must not mutate facts, assumptions, snapshots, persistence state, or the engine. Verify that queries return the same bindings before and after the call when state preservation matters.

Use `get_kb_overview` after initialization when you need predicate samples, mounts, persistence health, or detailed snapshot information.
