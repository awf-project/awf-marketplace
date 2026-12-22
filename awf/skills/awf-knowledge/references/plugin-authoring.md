# Plugin Authoring Metadata

Publish static, public authoring metadata in the packaged `plugin.yaml`. This lets editors discover forms without starting plugin code. Keep runtime operation schemas and static authoring metadata aligned; AWF still uses live metadata for execution and validation.

## Manifest contract

Add a literal JSON string under the optional top-level `authoring` key:

```yaml
name: awf-plugin-echo
version: 1.0.0
capabilities:
  - operations
authoring: |
  {"protocol":1,"workflow_versions":["1.2.0"],"capabilities":{"operations":[{"name":"echo","description":"Echo text","inputs":{"text":{"type":"string","required":true,"allow_expression":true}},"outputs":{"output":{"type":"string"}},"examples":[{"text":"Hello"}]}]}}
```

Use the manifest name as the stable provider ID. Declare supported workflow schema versions exactly. Publish only public literals: never include credentials, environment secrets, internal paths, or executable instructions.

The runtime manifest parser ignores this extension, so legacy plugins remain compatible. The SDK can parse it with `sdk.ParseAuthoringMetadata`; expose forms with `Forms(capability)` and match local names against `Operations()` or `StepTypes()`.

## Operation and step forms

Describe operation inputs and outputs with canonical lower-case names. Include type, requiredness, defaults, descriptions, validation/constraints, examples, `allow_expression`, deprecation, and an explicit replacement where applicable. Use key presence—not truthiness—to represent defaults such as `false`, `0`, empty strings, and null.

Custom step forms must identify the step type, input mapping, fields, routes, and schema versions. Validators may expose forms and scope, but a validator never creates a workflow state.

Treat descriptions and examples as untrusted content. Editors must mask secret fields, honor deprecations, preserve unknown YAML, and run `awf validate` before execution.

## Discovery modes

```bash
awf schema catalog 1.2.0 --installed -f json
awf schema catalog 1.2.0 --environment -f json
```

`--installed` reads static manifests without starting plugin processes, providers, operations, or validators. `--environment` is live discovery and may execute third-party plugin code; use it only in a trusted environment. Keep static inventory separate from live health and operation lists. A missing or invalid descriptor should produce a diagnostic while leaving other providers available.

Live metadata requests are bounded and failure-isolated. Do not treat a loaded manifest as proof of a running connection. Legacy plugins remain usable through their existing operation and step lists, but they do not supply static authoring forms.

See [Step catalog](step-catalog.md) for the consumer contract and [Plugins](plugins.md) for runtime SDK and manifest behavior.
