"""Route Tower exploration in Claude Code and Codex command hooks."""

import hashlib
import json
import os
import re
import shlex
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path


START_CONTEXT = (
    "Use the Tower tools exposed in this workspace. For literal or exhaustive "
    "lookup use text search; for a known symbol use AST or configured LSP; "
    "for code described by intent use tower_semantic_search. When resuming "
    "work or recalling a decision, try tower_memory_context_for_task, then "
    "tower_memory_get for selected hits. Fall back to local tools when needed."
)
READ_HINT = (
    "If Tower's AST supports the file in this workspace, use tower_ast_get_outline "
    "to locate declarations or tower_ast_read_symbol to fetch one body. "
    "Continue reading directly when you need the full file."
)
READ_THRESHOLD = 3
WINDOW_SECONDS = 120
NAVIGATION_TOOLS = {
    "tower_ast_get_outline", "tower_ast_find_symbols", "tower_ast_search_symbols",
    "tower_ast_read_symbol", "tower_lsp_definition", "tower_lsp_references",
    "tower_lsp_implementations", "tower_semantic_search", "tower_semantic_context_for_task",
}


def turn_memory_context(event):
    if event.get("permission_mode") == "plan":
        return None
    context = (
        "Before the final reply, if memory writes are available and permitted and "
        "this turn produced new project knowledge, call tower_memory_remember once "
        "for a concise handoff. Capture completed work, decisions and their reasons, "
        "verification results and open work as applicable. A decision alone qualifies. "
        "Choose decision, bugfix or task_note as record_type and include relevant paths "
        "in provenance. Skip routine Q&A and already saved outcomes. Omit secrets and "
        "raw conversation. Confirm durable=true before reporting persistence."
    )
    turn = event.get("turn_id") or event.get("prompt_id")
    session = event.get("session_id")
    if all(isinstance(value, str) and value for value in (session, turn)):
        # Replay of the same host event must address the same Tower record.
        digest = hashlib.sha256(json.dumps([session, turn]).encode()).hexdigest()
        return f"{context} Use idempotency_key=turn-{digest} for this handoff."
    return f"{context} Choose a stable idempotency_key and reuse it on retries."


def shell_read_path(command):
    # Recognize simple display commands only. Never evaluate shell input.
    if not isinstance(command, str) or re.search(r"[\n;&|`$<>]", command):
        return None
    try:
        parts = shlex.split(command)
    except ValueError:
        return None
    if parts[:1] == ["rtk"]:
        parts = parts[1:]
    if len(parts) < 2:
        return None
    program, *options, path = parts
    if path == "-" or (path.startswith("-") and options != ["--"]):
        return None
    if program in {"cat", "head", "tail"} and options in ([], ["--"]):
        return path
    if program in {"head", "tail"} and re.fullmatch(r"-n \d+|-\d+", " ".join(options)):
        return path
    if program == "sed" and re.fullmatch(r"-n \d+(,\d+)?p", " ".join(options)):
        return path
    return None


def reads_file(tool, args):
    if tool == "Read":
        path = args.get("file_path")
    elif tool == "tower_read_file":
        path = args.get("path")
    elif tool == "Bash":
        path = shell_read_path(args.get("command"))
    else:
        return False
    return isinstance(path, str) and bool(path.strip())


def navigation_hint(event):
    name, args = event.get("tool_name"), event.get("tool_input")
    if not isinstance(name, str) or not isinstance(args, dict):
        return None
    tool = name.rsplit("__", 1)[-1]
    navigation = tool in NAVIGATION_TOOLS
    if not navigation and not reads_file(tool, args):
        return None

    directory = os.getenv("CLAUDE_PLUGIN_DATA") or os.getenv("PLUGIN_DATA")
    session, cwd, call_id = (event.get(key) for key in ("session_id", "cwd", "tool_use_id"))
    if not directory or not all(isinstance(value, str) and value for value in (session, cwd, call_id)):
        return None
    scope = hashlib.sha256(json.dumps([session, cwd]).encode()).hexdigest()
    now = int(time.time())
    # A transaction keeps parallel tool completions from issuing duplicate hints.
    data = Path(directory)
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(data / "navigation.sqlite3", timeout=0.25)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS bursts "
                   "(scope TEXT PRIMARY KEY, started INTEGER NOT NULL, calls TEXT NOT NULL)")
        db.execute("DELETE FROM bursts WHERE started <= ?", (now - WINDOW_SECONDS,))
        if navigation:
            db.execute("DELETE FROM bursts WHERE scope = ?", (scope,))
            return None
        row = db.execute("SELECT calls FROM bursts WHERE scope = ?", (scope,)).fetchone()
        calls = json.loads(row[0]) if row else []
        if not isinstance(calls, list) or len(calls) >= READ_THRESHOLD or call_id in calls:
            return None
        calls.append(call_id)
        if row:
            db.execute("UPDATE bursts SET calls = ? WHERE scope = ?", (json.dumps(calls), scope))
        else:
            db.execute("INSERT INTO bursts VALUES (?, ?, ?)", (scope, now, json.dumps(calls)))
        if len(calls) == READ_THRESHOLD:
            return READ_HINT
    return None


def main():
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            return
        kind = event.get("hook_event_name")
        if kind == "SessionStart":
            context = START_CONTEXT
        elif kind == "UserPromptSubmit":
            context = turn_memory_context(event)
        elif kind == "PostToolUse":
            context = navigation_hint(event)
        else:
            return
        if context:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": kind, "additionalContext": context}}))
    except (ValueError, OSError, sqlite3.Error):
        # Advisories are optional when the event or plugin cache is unavailable.
        return


if __name__ == "__main__":
    main()
