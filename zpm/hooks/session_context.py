"""Supply ZPM guidance when a Claude Code or Codex session starts."""

import json
import sys


def main():
    try:
        event = json.load(sys.stdin)
    except (ValueError, OSError):
        return
    if not isinstance(event, dict) or event.get("hook_event_name") != "SessionStart":
        return

    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": (
            "When ZPM tools are available, use them for project facts, dependencies, "
            "rules and hypotheses. On a relevant task, use list_memories, select the "
            "mounted segment for the feature, architecture, feedback or other scope "
            "(default as fallback), then inspect get_knowledge_schema in that memory. "
            "Reuse the task segment chosen by the user or coordinating agent. "
            "Share its name with delegated agents and respect read-only mounts. "
            "If ZPM is unavailable, continue without creating replacement files. "
            "Before storing a new fact, query for it, check get_persistence_status "
            "and pass the selected writable memory explicitly. Leave snapshots to "
            "explicit user requests."
        ),
    }}))


if __name__ == "__main__":
    main()
