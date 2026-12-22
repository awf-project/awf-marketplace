"""Exercise the hook commands as shipped in both marketplace plugins."""

import concurrent.futures
import json
import os
import re
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class PluginHooksTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = temp.name

    def invoke(self, plugin, event, **env):
        hooks = json.loads((ROOT / plugin / "hooks/hooks.json").read_text())["hooks"]
        for group in hooks.get(event["hook_event_name"], []):
            if not re.search(group.get("matcher", ""), event.get("tool_name", "")):
                continue
            hook, = group["hooks"]
            run = subprocess.run(
                hook["command"], shell=True, input=json.dumps(event), text=True,
                capture_output=True, timeout=hook["timeout"], check=True,
                env={**os.environ, "CLAUDE_PLUGIN_ROOT": str(ROOT / plugin),
                     "CLAUDE_PLUGIN_DATA": self.data, **env},
            )
            self.assertEqual(run.stderr, "")
            if run.stdout:
                result = json.loads(run.stdout)
                self.assertEqual(set(result), {"hookSpecificOutput"})
                output = result["hookSpecificOutput"]
                self.assertEqual(set(output), {"additionalContext", "hookEventName"})
                self.assertEqual(output["hookEventName"], event["hook_event_name"])
                return output["additionalContext"]
        return None

    def read(self, call, tool="Read", args=None, session="s1", cwd="/project", **env):
        return self.invoke("tower", {
            "hook_event_name": "PostToolUse", "session_id": session, "cwd": cwd,
            "tool_use_id": str(call), "tool_name": tool,
            "tool_input": {"file_path": "src/main.rs"} if args is None else args,
        }, **env)

    def test_startup_and_stop(self):
        for plugin, guidance in [("tower", "tower_memory_context_for_task"), ("zpm", "list_memories")]:
            with self.subTest(plugin=plugin):
                for source in ("startup", "compact"):
                    self.assertIn(guidance, self.invoke(plugin, {"hook_event_name": "SessionStart", "source": source}))
                self.assertIsNone(self.invoke(plugin, {"hook_event_name": "Stop"}))
        self.assertEqual(list(Path(self.data).iterdir()), [])

    def test_zpm_shares_task_memory(self):
        context = self.invoke("zpm", {"hook_event_name": "SessionStart"})
        for guidance in ("coordinating agent", "delegated agents", "read-only mounts",
                         "get_knowledge_schema", "get_persistence_status",
                         "without creating replacement files"):
            with self.subTest(guidance=guidance):
                self.assertIn(guidance, context)

    def test_turn_memory_key_for_each_client_and_replay(self):
        event = {"hook_event_name": "UserPromptSubmit", "session_id": "session",
                 "prompt": "private user prompt"}
        for turn_field in ("prompt_id", "turn_id"):
            with self.subTest(turn_field=turn_field):
                turn = {**event, turn_field: "first"}
                context = self.invoke("tower", turn)
                self.assertIn("tower_memory_remember", context)
                self.assertIn("durable=true", context)
                self.assertNotIn(event["prompt"], context)
                self.assertRegex(context, r"idempotency_key=turn-[0-9a-f]{64}-<record_type>")
                self.assertEqual(context, self.invoke("tower", turn))
                self.assertNotEqual(context, self.invoke("tower", {**turn, turn_field: "second"}))
                self.assertNotEqual(context, self.invoke("tower", {**turn, "session_id": "other"}))
        self.assertEqual(list(Path(self.data).iterdir()), [])

    def test_turn_memory_without_id_or_write_permission(self):
        event = {"hook_event_name": "UserPromptSubmit", "session_id": "session"}
        self.assertIn("stable idempotency_key", self.invoke("tower", event))
        self.assertIsNone(self.invoke("tower", {**event, "permission_mode": "plan"}))

    def test_turn_hook_explains_each_memory_record_type(self):
        context = self.invoke("tower", {"hook_event_name": "UserPromptSubmit"})
        for record_type in ("observation", "decision", "bugfix", "review_rule",
                            "task_note", "session_summary"):
            with self.subTest(record_type=record_type):
                self.assertIn(f"{record_type} for ", context)

    def test_mixed_clients_retries_and_reset(self):
        self.assertIsNone(self.read(1, "Bash", {"command": "rtk cat 'src/with space.go'"}))
        self.assertIsNone(self.read(1, "Bash", {"command": "rtk cat 'src/with space.go'"}))
        self.assertIsNone(self.read(2, "mcp__plugin_tower_tower__tower_read_file", {"path": "app.php"}))
        self.assertIn("tower_ast_read_symbol", self.read(3, "Bash", {"command": "sed -n '1,50p' src/lib.rs"}))
        self.assertIsNone(self.read(4))
        self.assertIsNone(self.read(5, "mcp__tower__tower_ast_get_outline", {"path": "src/lib.rs"}))
        self.assertIsNone(self.read(6))
        self.assertIsNone(self.read(7))
        self.assertIsNotNone(self.read(8))

    def test_reads_count_regardless_of_filename_extension(self):
        self.assertIsNone(self.read(1, args={"file_path": "src/main.zig"}))
        self.assertIsNone(self.read(2, "mcp__tower__tower_read_file", {"path": "src/view.custom"}))
        self.assertIn("tower_ast_get_outline", self.read(3, "Bash", {"command": "cat Makefile"}))

    def test_irrelevant_tools_and_missing_paths(self):
        for tool, args in [
            ("Read", {"file_path": ""}), ("Read", {}),
            ("Bash", {"command": "cat -"}), ("Bash", {"command": "head --help"}),
            ("Bash", {"command": "rg -n symbol src/a.rs"}),
            ("Bash", {"command": "cat a.rs && cat b.rs"}),
            ("Bash", {"command": "cat 'missing-quote.rs"}),
            ("Grep", {"pattern": "symbol"}), ("Bash", {"cmd": 123}),
        ]:
            self.assertIsNone(self.read(1, tool, args))
        self.assertEqual(list(Path(self.data).iterdir()), [])

    def test_scope_expiration_and_unavailable_cache(self):
        for call in (1, 2):
            self.assertIsNone(self.read(call))
        self.assertIsNone(self.read(3, session="other"))
        self.assertIsNone(self.read(3, cwd="/other"))
        with sqlite3.connect(Path(self.data) / "navigation.sqlite3") as db:
            db.execute("UPDATE bursts SET started = 0")
        self.assertIsNone(self.read(3))
        self.assertIsNone(self.read(4, CLAUDE_PLUGIN_DATA="", PLUGIN_DATA=""))
        self.assertIsNone(self.read(4, CLAUDE_PLUGIN_DATA=str(Path(self.data) / "navigation.sqlite3")))

    def test_concurrent_reads_issue_one_hint(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            outputs = list(pool.map(self.read, range(6)))
        self.assertEqual(sum(output is not None for output in outputs), 1)


if __name__ == "__main__":
    unittest.main()
