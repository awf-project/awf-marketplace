# Native extension SDK

Use the public Rust `extension_sdk` for every new native sidecar, including bundled extensions.
It is the supported boundary for manifest-backed tools, stdio JSON-RPC, plugin lifecycle,
capability-safe host calls, deterministic in-memory testing, and sanitized public errors.
Do not import `core_engine` internals from an extension. Use the canonical protocol types
re-exported by `extension_protocol` when a protocol type is needed.

## Authoring flow

1. Add `extension_sdk` as the extension's runtime dependency; keep private engine crates out of
   the public extension dependency graph.
2. Keep the extension manifest beside the binary and embed or otherwise bind it through the
   SDK's manifest-backed tool builder.
3. Implement the SDK plugin contract: initialization, tool invocation, event delivery, and
   shutdown hooks as needed. Declare every host capability the plugin may use.
4. Start the sidecar with `extension_sdk::run` from `main`; keep the process entry point
   responsible only for selecting the plugin and exposing a fixed public failure message.
5. Run the shared public contract scenarios and extension-specific tests for initialization,
   host-call multiplexing, lifecycle events, invalid parameters, failures, and shutdown before
   installing the binary.

In `main`, pass the plugin implementation to the SDK's documented
`extension_sdk::run` entry point. Keep the process entry point responsible only for
selecting the plugin and exposing a fixed public failure message; do not recreate the
JSON-RPC loop or expose transport errors.

Represent the intended manifest contract explicitly when reviewing an extension:

```yaml
extension:
  protocol: tower-jsonrpc-stdio
  tools:
    - name: hello
      description: Return a greeting
      input_schema:
        type: object
        properties:
          name:
            type: string
        required: [name]
```

The installed manifest remains `extension.toml`; this YAML is a review fixture, not a
replacement manifest format. Keep each tool's name and description non-empty, its input
schema a JSON object schema, and all tool names unique. Validate before advertising tools.

## Runtime contract

- Complete SDK host calls made during initialization before acknowledging initialization.
- Multiplex concurrent inbound requests and host calls. Match each host response by JSON-RPC
  request ID; do not let an unrelated request, response, event, or malformed frame corrupt the
  pending call.
- Preserve protocol ordering where required and drain queued frames deterministically after a
  host-call wait. A slow host call must not lose or misroute sibling requests.
- Dispatch tools only after manifest validation; reject invalid parameters as protocol-level
  tool errors.
- Dispatch lifecycle events through the plugin hooks and run shutdown cleanup even after
  normal tool use.
- Make event subscribers eager. Lazy activation cannot safely receive subscriptions and is
  rejected for subscribing extensions. The persistent workspace journal supports explicit
  restart recovery, but it is not an implicit replay channel for lazy extensions.

Host calls are capability-enforced operations, not a general filesystem or process API. Check
the declared capability for every operation and return the SDK's capability-denied error when it
is absent. Malformed requests are ignored or returned as protocol errors without corrupting the
wait or stopping valid sibling sidecars.

Use this boundary checklist for a public plugin:

```yaml
public_plugin:
  dependencies: [extension_sdk]
  protocol_types: extension_protocol_reexports
  lifecycle: [initialize, invoke_tool, deliver_event, shutdown]
  host_calls:
    - declared_capability_required: true
    - private_engine_access: false
  tests: [shared_contracts, extension_specific_cases]
```

## In-memory host testing

Use the public SDK in-memory host for direct, repeatable extension tests. It is instance-local
and does not spawn a sidecar. Seed workspace files, invoke registered tools, deliver events,
inject host failures, inspect recorded calls, and inspect proposed edits through the same
`HostContext` contracts used by production dispatch.

Keep the test host contract explicit:

```yaml
host_test:
  workspace:
    files:
      notes/input.txt: seeded content
  capabilities:
    - request_apply_edits
  actions:
    - invoke_tool: summarize
    - deliver_event: workspace_changed
    - invoke_tool: update_notes
  assertions:
    - file_read: notes/input.txt
    - edit_batch_order: [notes/input.txt]
    - event_delivered: workspace_changed
```

Use typed workspace edit requests through `HostContext`; the SDK serializes them as
`workspace/applyEdits`. Do not encode edit payloads as an untyped host call. The in-memory host
validates workspace-relative paths, records proposed edit batches in submission order, and keeps
each host instance's seeded files and observations isolated. Treat proposals as test observations;
production host behavior still owns validation, compare-and-swap checks, writes, and index refresh.

Declare `request_apply_edits` before exercising edit requests. A missing capability must fail with
the SDK's capability-denied error and preserve the denied capability in its details. Assert the
exact error details, missing-file result, and order of every mixed edit batch. These assertions
keep in-memory tests aligned with the production host contract.

The host also forwards tool invocations and lifecycle events, so cover both direct tool behavior
and event handlers without starting a process. Prefer one host instance per scenario to prevent
seeded reads, event delivery, or proposed edits from leaking between tests.

Run the reusable contract suite for every public extension, then add extension-specific tests:

```text
cargo test -p extension_sdk --test external_extension_contracts
```

Run the extension's `public_contract` test target in the same check. Contract tests must cover
initialization completion, tool and event dispatch, declared and missing capabilities, sanitized
failures, shutdown, and protocol compatibility. Keep bundled and external extensions on the same
scenarios so a private-engine dependency cannot silently re-enter the public path.

## Process-backed test fixtures

When a daemon test must execute a generated script, make a child process write the file, wait for
the writer to exit, and only then spawn the script. A test process that writes the file directly
can race with a sibling test and leave the executable open for writing; on Unix, the subsequent
spawn can fail with `ETXTBSY`. Do not ignore the spawn error or infer fixture success only from a
later output file.

Use the writer's stdin for the script body so the parent never opens the fixture for writing:

```rust
use std::io;
use std::io::Write;
use std::path::Path;
use std::process::{Command, Stdio};

fn write_and_run_fixture(script_path: &Path, script_body: &str) -> io::Result<()> {
    let mut writer = Command::new("sh")
        .args(["-c", "cat > \"$1\" && chmod +x \"$1\"", "write-fixture"])
        .arg(script_path)
        .stdin(Stdio::piped())
        .spawn()?;
    writer
        .stdin
        .take()
        .expect("writer stdin")
        .write_all(script_body.as_bytes())?;
    assert!(writer.wait()?.success());

    let status = Command::new(script_path).status()?;
    assert!(status.success());
    Ok(())
}
```

Keep the invariant explicit in fixture reviews:

```yaml
process_fixture:
  writer: child_process
  execute_after_writer_exit: true
  spawn_errors: asserted
```

## Error and isolation boundaries

Keep private transport, host, and plugin failures inside the SDK. Return sanitized public
SDK/protocol errors and fixed process-level failure text; never include workspace paths,
request payloads, or internal transport details in extension-facing errors.

Treat discovery and sidecar protocol failures as per-extension failures. An invalid manifest,
malformed frame, or queued invalid request must not stop valid extensions or transfer daemon
ownership. Verify that a failed or lazily activated sidecar releases resources on shutdown.

## Verification

Run focused checks before broader workspace checks:

```text
cargo test -p extension_sdk --test in_memory_host
cargo test -p extension_sdk
cargo build --workspace --bins
cargo fmt --check
cargo clippy --workspace --all-targets -- -D warnings
```

For daemon integration, verify that the extension is lazy until its first tool call, host
calls finish before initialization acknowledgement, concurrent host-call responses remain
matched to their request IDs, invalid manifests are not advertised, and shutdown leaves no
protocol or workspace data exposed.

When testing timeout recovery, distinguish the intentional tool-call timeout from restart
startup: use a budget that leaves the respawned sidecar enough time to initialize under load,
then assert that the first failure reports `invokeTool`, not `initialize`. A tight shared budget
can make a slow restart look like the expected tool timeout and produce a flaky test.
