# Self-Upgrading

Use `zpm upgrade` to replace an installed ZPM binary with a verified GitHub Release asset.

## Quick start

Preview the stable upgrade plan, then apply it:

```sh
zpm upgrade --dry-run
zpm upgrade
```

Select prerelease builds explicitly:

```sh
zpm upgrade --channel dev
```

Use the dry run in CI to validate release metadata without changing the runner:

```yaml
steps:
  - name: Check for a stable ZPM upgrade
    shell: bash
    run: |
      set -euo pipefail
      zpm upgrade --channel stable --dry-run
```

The default channel is `stable`. The only valid values are `stable` and `dev`.

## Dry run

Run the dry run before changing a protected or shared installation:

```sh
zpm upgrade --channel stable --dry-run
```

The command resolves the channel, latest release, host platform, release asset, and checksum, then prints these fields:

```text
version: <release>
asset_url: <github-release-asset-url>
checksum: <sha256>
install_path: <current-zpm-path>
```

It exits 0 without replacing the binary. Use it to detect an unsupported platform, unavailable release, or inaccessible release metadata before an install attempt.

## Upgrade pipeline

The command performs these checks in order:

1. Query GitHub Releases for the selected channel.
2. Map the host OS and architecture to one release asset.
3. Fetch the asset and `SHA256SUMS` manifest.
4. Parse the checksum entry for the exact asset name.
5. Compute SHA256 and abort if it differs from the manifest.
6. Write the verified binary beside the current binary as `<binary>.new`.
7. Preserve executable permissions and atomically rename the temporary file over the current binary.

Never install or execute the downloaded binary before checksum verification. A network error, missing asset, malformed manifest, missing checksum, or checksum mismatch aborts without replacing the current binary. On checksum mismatch, the original binary remains byte-identical.

## Supported platforms

Release asset selection follows the installer mapping:

| Host | Architecture | Asset |
|------|--------------|-------|
| Linux | x86_64 | `zpm-linux-x86_64` |
| Linux | arm64/aarch64 | `zpm-linux-arm64` |
| macOS/Darwin | x86_64 | `zpm-darwin-x86_64` |
| macOS/Darwin | arm64/aarch64 | `zpm-darwin-arm64` |

Unsupported OS or architecture fails before installation. Keep this table synchronized with [binary installation](install.md).

## Permissions and failures

The current binary path must be writable, and the filesystem must permit creation and rename of its `.new` sibling. For a system-wide or protected path, install to a user-owned location or run the upgrade under the account that owns the binary; do not use `--dry-run` as a substitute for permission checks.

Treat any nonzero exit as an unsuccessful upgrade. Re-run `zpm version` after a successful upgrade. If the upgrade fails, keep using the existing binary and resolve the reported network, platform, checksum, or filesystem issue before retrying.

For source builds, use `make release` and `make install`; `zpm upgrade` targets release binaries published on GitHub.
