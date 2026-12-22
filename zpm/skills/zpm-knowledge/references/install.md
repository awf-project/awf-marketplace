# Binary Installation

Use the POSIX installer for a release binary. It supports Linux and macOS on x86_64 and arm64, downloads from GitHub Releases, verifies SHA256 against `SHA256SUMS`, and installs to `~/.local/bin/zpm`.

## One-line install

Run this in a POSIX shell:

```sh
curl -fsSL https://raw.githubusercontent.com/awf-project/zpm/main/scripts/install.sh | sh
```

The installer creates `~/.local/bin` when needed. Add that directory to `PATH` if the shell cannot find `zpm`, then verify the installation:

```sh
export PATH="$HOME/.local/bin:$PATH"
zpm version
```

Do not pipe an unreviewed script into a privileged shell. The installer targets the current user's home directory and does not require `sudo`.

## Platform mapping

The installer maps the host to these release asset names:

| Host OS | Host architecture | Asset |
|---------|-------------------|--------|
| Linux | x86_64 | `zpm-linux-x86_64` |
| Linux | arm64/aarch64 | `zpm-linux-arm64` |
| macOS/Darwin | x86_64 | `zpm-darwin-x86_64` |
| macOS/Darwin | arm64/aarch64 | `zpm-darwin-arm64` |

Unsupported operating systems or architectures fail before downloading. The installer uses the latest GitHub Release unless its script is changed to select another release reference.

## CI usage

Run the installer in a disposable runner, export the install directory, and call the binary explicitly:

```yaml
steps:
  - name: Install ZPM
    shell: bash
    run: |
      set -euo pipefail
      curl -fsSL https://raw.githubusercontent.com/awf-project/zpm/main/scripts/install.sh | sh
      export PATH="$HOME/.local/bin:$PATH"
      zpm version
```

For a pinned or audited deployment, download the release asset and `SHA256SUMS` through the same release URL, verify the selected asset with `sha256sum` or `shasum -a 256`, then move it to `~/.local/bin/zpm`. Do not bypass checksum verification. To update an existing installation through the CLI, see [self-upgrading](upgrading.md).

## PATH and MCP clients

Shell startup files do not automatically inherit a PATH change made by the installer. Add this line to the appropriate shell profile, then start a new shell:

```sh
export PATH="$HOME/.local/bin:$PATH"
```

MCP clients may start with a restricted PATH. Configure the absolute path when needed:

```yaml
mcpServers:
  zpm:
    command: /home/alice/.local/bin/zpm
    args: [serve]
```

Use `zpm serve` in the client configuration; the installed binary does not implicitly start the server.

## Release asset contract

Release automation must publish all four assets and one checksum manifest:

```yaml
assets:
  - zpm-linux-x86_64
  - zpm-linux-arm64
  - zpm-darwin-x86_64
  - zpm-darwin-arm64
  - SHA256SUMS
```

Keep the asset names synchronized across `scripts/install.sh` and `.github/workflows/release.yaml`. A missing asset or checksum entry makes installation fail rather than install an unverified binary.
