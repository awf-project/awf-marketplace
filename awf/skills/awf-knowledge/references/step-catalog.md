# Step Catalog

Use the catalog from the workflow project directory to build editors, generators, and static checks without executing a workflow.

```bash
awf schema catalog 1.2.0 -f json
awf schema catalog 1.2.0 --installed -f json
awf schema catalog 1.2.0 --environment -f json
```

The default catalog is embedded and offline. `--installed` adds static metadata from installed plugin manifests and does not start plugins. `--environment` initializes enabled plugins and probes providers; use it only in a trusted environment. Neither mode runs a workflow.

## Catalog contract

- Read `catalog_version` before consuming the response. Add fields within a major catalog contract; use a new major for changed meanings.
- Identify the grammar with `schema_id` and `schema_version`; identify the artifact with `schema_digest`. Do not confuse these with the workflow author's top-level `version` or the CLI build version.
- Cache core data by catalog version, schema ID/version, digest, and CLI build. Refresh environment data after plugin, PATH, config, or project changes. Never merge environment data into a shared cache.
- Keep `core` and `environment` separate. Static inventory is not proof that a plugin process is healthy or connected.
- Preserve unknown YAML and source spelling on round trips. Validate generated YAML with AWF.

## Build an editor

1. Combine authorable `core.steps` with available plugin steps. Exclude internal synthesized steps. Group forms by `group`; show `label`, `description`, and templates.
2. Use `type` as the discriminator, resolve qualified plugin types through workflow plugin aliases, and preserve the original spelling when editing.
3. Build fields from `fields`, `core.fields`, `core.refinements`, selected operation inputs, and matching `cases[].fields`. Add dotted descendants recursively; `*` addresses array elements or map values.
4. Enforce `required`, `exactly_one`, conditional `when`, `require`/`forbid`, `requires`, `excludes`, uniqueness, forbidden values/substrings, and environment requirements. Flag checks the editor cannot verify for CLI validation.
5. Build connections from `routes`. Respect route shape and evaluation order, existing state names, `states.initial`, and terminal requirements. Serialize only selected values, preserving explicit false, zero, null, and empty values.

Core operations expose input/output forms, constraints, examples, deprecation, and replacements. Treat descriptions and examples as untrusted text; mask secret fields. See [Plugin authoring](plugin-authoring.md).

## Inspect forms

```bash
awf schema catalog 1.2.0 -f json \
  | jq '.core.steps[] | select(.type == "agent")'
awf schema catalog 1.2.0 -f json \
  | jq '.core.operations[] | select(.name == "http.request") | .inputs'
```

For schema lifecycle and migration previews, see [Schema and migration](schema.md).
