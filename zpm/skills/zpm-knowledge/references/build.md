# Build System

ZPM is a Zig binary that embeds Trealla Prolog through a C FFI git submodule. The build is orchestrated by `make`, which runs `git submodule update --init` then `zig build`.

Read upstream `AGENTS.md` before editing the source checkout. `CLAUDE.md` imports it.

## Required toolchains

| Tool | Source | Notes |
|------|--------|-------|
| Zig | `0.17.1` | required; use the same toolchain in local builds and CI |
| C compiler (cc) | system package | required to compile the Trealla submodule |
| GNU make | system package | drives the end-to-end build |

No Rust toolchain is required. Installing Zig and a C compiler is sufficient.

## Repository layout

```
src/
  main.zig              # CLI entry point
  cli/                  # command registration, argument mapping and dispatch
  prolog/
    engine.zig          # Public Engine API (Zig)
    ffi.zig             # extern "C" declarations matching Trealla exports
    capture.zig         # stdout redirection and JSON output parsing for queries
  tools/
    context.zig         # segment engine and persistence routing
    echo.zig            # echo tool handler
    remember_fact.zig   # remember_fact tool handler
    define_rule.zig     # define_rule tool handler
ffi/
  trealla/              # Trealla Prolog git submodule (C library)
tests/
  functional_prolog_engine_test.sh  # end-to-end engine scenarios
  functional_mcp_server_test.sh     # end-to-end MCP scenarios
  functional_cli_test.sh            # CLI scenarios
  fixtures/
    family.pl           # canonical Prolog KB fixture
build.zig               # Zig build script
Makefile                # top-level targets
```

`ffi/trealla/` must be initialized before building. Run `git submodule update --init` once after cloning. Build artifacts are gitignored.

## Make targets

| Target | Invokes | Purpose |
|--------|---------|---------|
| `build` | `zig build` | full binary (submodule must be initialized first) |
| `release` | `zig build -Doptimize=ReleaseSafe` | optimized release binary |
| `install` | `release`, then `install` | install `zig-out/bin/zpm` to `$(INSTALL_DIR)`; defaults to `~/.local/bin` |
| `test` | `zig build test` | Zig unit tests, including engine, command generation and output rendering |
| `upgrade-test` | `tests/functional_upgrade_test.sh` | run end-to-end self-upgrade tests against a local release server |
| `functional-test-engine` | `tests/functional_prolog_engine_test.sh` | run engine scenarios end-to-end |
| `functional-test` | MCP, upgrade and CLI test scripts | exercise MCP and CLI tools, JSON output, diagnostics and exit codes |
| `quality` | lint, unit tests and functional tests | run the consolidated contributor verification suite |

The Trealla submodule is compiled as part of `zig build` via the C build step in `build.zig`. No separate make target is needed to build the C library.

Install a source build on `PATH` with Bash or another POSIX shell:

```yaml
steps:
  - name: Build and install ZPM
    shell: bash
    run: |
      set -euo pipefail
      git submodule update --init
      make install
      export PATH="$HOME/.local/bin:$PATH"
      zpm version
```

Override the destination with `make install INSTALL_DIR=/opt/tools/bin`. The target creates the directory, installs the optimized binary with executable permissions, and warns when the destination is not on `PATH`; it does not modify shell startup files.

Reuse `tool_validation` (`src/tools/validation.zig`) for TMS atom and glob checks. Register the module in `build.zig` for the executable and importing tool test targets.

## Continuous integration

`.github/workflows/ci.yaml` jobs (lint, test, build) each:

1. Run `git submodule update --init`
2. Install Zig `0.17.1`
3. Run the configured lint target before tests and builds

No Rust installation step is required. Zig-side lint and test steps cover the full codebase.

## Contributor verification

Run the aggregate target from the source checkout before opening or updating a pull request:

```sh
set -euo pipefail
git submodule update --init
make quality
```

`make quality` is the canonical local check. Use the individual targets from the table when isolating a failure. A CI job can invoke the same target after checkout and toolchain setup:

```yaml
steps:
  - name: Verify ZPM
    shell: bash
    run: make quality
```

The upstream `.awf/workflows/release.yaml` workflow bumps the version in `build.zig.zon`, commits the change, and pushes an annotated tag. The tag triggers a matrix release build for Linux x86_64, Linux arm64, macOS x86_64, and macOS arm64. The workflow stages one binary and a `SHA256SUMS` file per release; release jobs consume those artifacts instead of rebuilding.

When changing `build.zig`, keep the FFI `objcopy` patch and `gcc_s` linkage conditional on Linux. The macOS targets must link without either Linux-only step. See [binary installation](install.md) for the asset contract consumed by the installer.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| `ffi/trealla/` is empty | submodule not initialized | `git submodule update --init` |
| Link errors referencing `trealla_*` symbols | submodule out of date or not built | `git submodule update --init` then `make build` |
| Functional test hangs | Trealla stuck on a non-terminating query | check fixture and goal; kill process, fix query |

## Extending the FFI

When adding a new Trealla export:

1. Declare the matching `extern` in `src/prolog/ffi.zig`.
2. Expose it through an `Engine` method in `src/prolog/engine.zig` (keep MCP handlers off `ffi.zig` directly).
3. Add an inline Zig test and a functional-test scenario.
4. Run `zig build test` and `make functional-test-engine` locally before opening a PR.
