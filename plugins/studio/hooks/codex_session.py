#!/usr/bin/env python3
"""Codex SessionStart hook: tool mapping + a note when the studio roles are missing or outdated. Fail-open."""
import sys
from pathlib import Path

try:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "codex-setup" / "scripts"))
    import codex_agents
    codex_agents.session()
except Exception:
    pass
