#!/usr/bin/env python3
"""PostToolUse feedback for Write/Edit/MultiEdit of *.cs (lesson G-107). Stdlib only, fail-open.

If the file opens/creates scenes via EditorSceneManager and has a [MenuItem] but never calls
SaveCurrentModifiedScenesIfUserWantsTo, tell Claude (non-blocking, additionalContext).
Opt-out: env STUDIO_GUARD=off.
"""
import json
import os
import re
import sys

MSG = (
    "Studio rule G-107 (S1): this editor tool opens or creates scenes through EditorSceneManager "
    "and exposes a [MenuItem], but the file never calls "
    "EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo. Editor tools that open or create "
    "scenes call it first and restore the scene setup in finally, or are batch-only with no "
    "MenuItem; otherwise the user's unsaved scene changes can be lost. File: {path}"
)

COMMENTS = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
ALIAS = re.compile(
    r"using\s+(\w+)\s*=\s*(?:global::)?UnityEditor\.SceneManagement\.EditorSceneManager\s*;"
)
MENU = re.compile(r"\[\s*(?:\w+\s*,\s*)*MenuItem\s*\(")


def analyze(text):
    code = COMMENTS.sub("", text)
    names = ["EditorSceneManager"] + ALIAS.findall(code)
    opens = any(
        re.search(rf"\b{re.escape(n)}\s*\.\s*(?:OpenScene|NewScene)\b", code) for n in names
    )
    if not (opens and MENU.search(code)):
        return False
    return not re.search(r"\bSaveCurrentModifiedScenesIfUserWantsTo\b", code)


def decide(payload):
    if os.environ.get("STUDIO_GUARD", "").lower() == "off":
        return None
    if payload.get("tool_name") not in ("Write", "Edit", "MultiEdit"):
        return None
    path = (payload.get("tool_input") or {}).get("file_path")
    if not isinstance(path, str) or not path.lower().endswith(".cs"):
        return None
    if not os.path.isabs(path):
        path = os.path.join(payload.get("cwd") or os.getcwd(), path)
    if not os.path.isfile(path) or os.path.getsize(path) > 2_000_000:
        return None
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    if "EditorSceneManager" not in text and "SceneManagement" not in text:
        return None
    return MSG.format(path=path.replace("\\", "/")) if analyze(text) else None


def main():
    try:
        payload = json.load(sys.stdin)
        note = decide(payload)
        if note:
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": note,
                }
            }))
    except Exception:
        pass  # fail-open
    return 0


if __name__ == "__main__":
    sys.exit(main())
