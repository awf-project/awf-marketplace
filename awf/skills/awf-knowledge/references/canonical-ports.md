# Canonical Ports

Use a canonical-port scaffold to define a stable, backend-neutral operation before implementing an adapter. Generate it with:

```bash
awf plugin init awf-plugin-notifier --kind canonical-port
cd awf-plugin-notifier
make test
make build
make install-local
awf plugin enable awf-plugin-notifier
awf run examples/demo.yaml
```

The scaffold includes a Go adapter interface, an offline mock, explicit SDK input/output schemas, contract tests, a README, and a runnable demo. Keep the adapter-specific translation behind the interface; do not make workflow YAML depend on a backend.

## Portable send contract

The canonical Notifier scaffold exposes the local send operation as `notifier.send`. Its portable inputs are `channel`, `text`, and optional `message_id` plus `rich`; its outputs are `message_id` and `channel`.

```yaml
name: notifier-demo
version: "1.0.0"

states:
  initial: send
  send:
    type: operation
    operation: notifier.send
    inputs:
      channel: "build-alerts"
      text: "Build completed"
      rich:
        color: "#2da44e"
    on_success: done
  done:
    type: terminal
    status: success
```

The scaffold validates the portable boundary before calling the adapter:

- Reject more than 32 top-level properties in `rich`.
- Treat empty `message_id` or `channel` as a sanitized operation failure.
- Return no partial results when input validation fails.
- Keep `operation` as the default kind when `--kind` is omitted.
- Quote generated manifest runtime IDs so YAML parses IDs such as `null` as strings.

The generated mock makes contract tests backend-free. Run those tests before replacing the mock with a real adapter. The isolated Go toolchain must meet the minimum declared by the generated `go.mod`; compatible newer local toolchains are accepted.

## Naming and CLI validation

The distribution name still must start with `awf-plugin-`; workflows use the derived runtime ID:

```yaml
operation: notifier.send       # correct: runtime-id.operation
# operation: awf-plugin-notifier.send  # incorrect: distribution name
```

Pass at most one `--kind`. Repeating it, for example `--kind operation --kind canonical-port`, fails validation before the output directory is created.
