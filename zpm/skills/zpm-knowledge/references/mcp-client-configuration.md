# MCP Client Configuration

Configure the client to spawn `zpm serve` over stdio. The server discovers the nearest `.zpm/` directory from its working directory, so set `cwd` to the project root when the client does not inherit that directory.

Ensure `zpm` is on the client's `PATH`. GUI clients often use a restricted environment; replace `zpm` with an absolute path such as `/home/alice/.local/bin/zpm` when startup logs report `ENOENT` or `command not found`. See [binary installation](install.md).

## Claude Code

Run from the project root:

```sh
claude mcp add zpm -- zpm serve
```

Or commit a project-scoped `.mcp.json`:

```json
{
  "mcpServers": {
    "zpm": {
      "command": "zpm",
      "args": ["serve"]
    }
  }
}
```

## Claude Desktop

Edit `claude_desktop_config.json` and restart Claude Desktop:

```json
{
  "mcpServers": {
    "zpm": {
      "command": "zpm",
      "args": ["serve"],
      "cwd": "/absolute/path/to/your/project"
    }
  }
}
```

## Cursor

Create `.cursor/mcp.json` at the project root, or `~/.cursor/mcp.json` for a global entry:

```json
{
  "mcpServers": {
    "zpm": {
      "command": "zpm",
      "args": ["serve"]
    }
  }
}
```

## Zed

Add the server to `~/.config/zed/settings.json`:

```json
{
  "context_servers": {
    "zpm": {
      "command": {
        "path": "zpm",
        "args": ["serve"]
      }
    }
  }
}
```

## Gemini CLI

Add this entry to `.gemini/settings.json` at the project root, or to `~/.gemini/settings.json` for a global entry:

```json
{
  "mcpServers": {
    "zpm": {
      "command": "zpm",
      "args": ["serve"]
    }
  }
}
```

## Codex CLI

Add this table to `~/.codex/config.toml`:

```toml
[mcp_servers.zpm]
command = "zpm"
args = ["serve"]
```

## Configuration contract

Use this YAML shape when generating or validating a client entry:

```yaml
mcpServers:
  zpm:
    command: zpm
    args: [serve]
    cwd: /absolute/path/to/project  # optional; use the project root
```

The client owns the server process. Do not start a separate daemon or configure a TCP endpoint. For manual protocol testing, pipe JSON-RPC requests to `zpm serve`; see [CLI reference](cli.md#script-a-tool-call).
