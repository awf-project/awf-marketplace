# External extension development

Use the extension CLI when an extension lives outside the Tower checkout. The workflow is:
scaffold a public-SDK plugin, build, statically validate, run public contract tests, link to a
workspace, then restart that workspace's daemon.

## Scaffold

Generate a Rust extension in a new or empty directory:

```bash
tower extension new weather ./weather
cd ./weather
cargo build
```

`new` writes a starter Cargo project using the public SDK, `extension.toml`, an SDK entry point,
and a tool test. The
package name must start with an ASCII letter or `_`, then contain only ASCII letters, digits,
`_`, or `-`; it is normalized to lowercase with `-` changed to `_`. Reject Rust reserved names
and build-directory names. Do not scaffold into a file or non-empty directory. Publication is
staged and durable; a failed scaffold must not replace the destination.

The generated manifest declares the executable under the package root:

```toml
protocol_version = 1
name = "weather"
version = "0.1.0"
command = ["target/debug/weather"]
activation = "eager"

[[tools]]
name = "hello"
description = "Return a greeting."
schema_json = '{"type":"object"}'
```

Build before checking or linking. The declared executable must exist after the build.

Keep external extensions on the public dependency boundary:

```yaml
external_extension:
  runtime_dependency: extension_sdk
  protocol_dependency: extension_protocol_public_types
  private_engine_dependencies: []
  contract_tests: required
```

Use the same lifecycle and host-call contract tests as bundled extensions. Do not copy private
engine adapters into an external package to bypass SDK capabilities or protocol validation.

## Check

Validate without starting the sidecar:

```bash
tower extension check ./weather
```

`check` canonicalizes the package root and validates `extension.toml`, protocol compatibility,
package identity, semantic version syntax, manifest declarations, capabilities, and the first
`command` entry. The command must be relative, must not contain `..`, must resolve inside the
package, and must name a regular executable file. Manifest and executable symlink escapes are
rejected. A successful check reports the package name and version; it never launches the binary.

Use this YAML-shaped review checklist when deciding whether a package is ready to link:

```yaml
package:
  root: ./weather
  manifest: extension.toml
  built: true
  executable: target/debug/weather
  checked_without_launching: true
```

## Link

Link a validated package to an explicit workspace:

```bash
tower extension link ./weather --workspace-dir ../editor
```

`--workspace-dir` is required for `link`; it does not use `TOWER_WORKSPACE` or the current
directory fallback. The workspace must be a real directory with a real `.tower` directory and
non-symlink `config.toml` when present. Tower stores the package's canonical root, not the
spelling supplied on the command line.

Link validation rejects an extension-name collision and a public tool-name collision with an
installed or already-linked winner. Public names use the normal `tower_<extension>_<tool>`
projection. Re-linking the same canonical root is unchanged. Config writes use workspace locking,
staging, no-replace publication, and durability reporting; a durability warning means the link
was committed but the parent-directory sync was not confirmed.

The equivalent workspace-only configuration is:

```toml
[extensions]
linked = ["/absolute/path/to/weather"]
```

## Discovery and lifecycle

Restart the workspace daemon after linking, then reconnect clients:

```bash
tower shutdown
tower mcp
```

At startup Tower revalidates each linked root and isolates invalid, stale, unsafe, or conflicting
entries; one bad link must not prevent valid installed or linked extensions from loading. Linked
packages use the normal eager/lazy activation and disabled-name rules. An explicit
`--extensions-dir` or `TOWER_EXTENSIONS_DIR` replaces the default extension search path and
suppresses configured links for that daemon startup.

Use `extension check` for one-off validation and [extension watch](extension-watch.md) for
repeated local rebuilds. Watch still requires its source and artifact inputs to remain inside the
workspace.
