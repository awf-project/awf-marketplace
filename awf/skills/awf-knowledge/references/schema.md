# Workflow Schemas and Migration

## Declare the workflow schema

Use `schema.id` and `schema.version` to select the workflow grammar. Keep the top-level `version` for the workflow author's revision.

```yaml
name: deploy
version: "1.0.0"
schema:
  id: awf.workflow
  version: "1.2.0"
states:
  initial: deploy
  deploy:
    type: command
    command: ./deploy.sh
```

Schema artifacts are immutable. Current schemas are generated from the YAML model and built-in registries; historical schemas are bundled JSON artifacts. Validate a document against its declared schema. If the reference is absent, infer only when there is one unambiguous match; otherwise require the author to declare it. Reject unsupported future schemas and never validate an older document with the latest schema.

Inspect the available artifacts and their canonical digests:

```bash
awf schema list -f json
awf schema get 1.2.0 -f json
```

`schema get` returns the core artifact plus operation metadata from installed plugins and diagnostics. Historical artifacts may have no core catalog for authoring; preserve the source and use the exact artifact or a raw editor.

## Preview and save a migration

Always preview first:

```bash
awf migrate workflow.yaml --to 1.2.0 --diagnostics-json -f json
```

Inspect `source`, `target`, `migration_path`, `source_revision`, `draft`, `diff`, and `diagnostics`. Treat any blocking diagnostic as a manual-resolution task. An ambiguous source requires an explicit `schema.id` and `schema.version`; do not infer the source from the requested target.

Save only the exact preview you inspected:

```bash
awf migrate workflow.yaml --to 1.2.0 --write \
  --source-revision '<sha256-from-preview>'
```

`--write` requires `--source-revision`. AWF compares that revision immediately before saving and rejects stale writes. Migration renders a draft while preserving comments, key order, whitespace, unknown YAML, and explicit false, zero, empty, and null values where possible. It does not silently resolve ambiguous or lossy changes.

## Compatibility rules

- Use explicit compatibility epochs and migration edges; do not mutate a historical artifact to match current Go definitions.
- Preserve raw source identity for unsupported or partially understood documents.
- Keep plugin metadata separate from the core workflow grammar. Missing plugin metadata can produce a diagnostic; it must not make legacy plugins unusable.
- Validate the migrated file with `awf validate` before execution.

See [Step catalog](step-catalog.md) for catalog negotiation and [Plugin authoring](plugin-authoring.md) for plugin-provided metadata.
