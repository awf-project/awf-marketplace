import json
import unittest
from pathlib import Path


class ZpmManifestTest(unittest.TestCase):
    def test_codex_plugin_selects_zpm_stdio_protocol(self):
        plugin_root = Path(__file__).resolve().parents[1] / "zpm"
        manifest = json.loads((plugin_root / ".codex-plugin/plugin.json").read_text())
        servers = json.loads((plugin_root / manifest["mcpServers"]).read_text())
        server = servers["mcpServers"]["zpm"]
        self.assertEqual(server["command"], "zpm")
        self.assertEqual(server["args"], ["serve"])
        self.assertEqual(server["env"]["CODEX_MCP_PROTOCOL_VERSION"], "2026-07-28")
