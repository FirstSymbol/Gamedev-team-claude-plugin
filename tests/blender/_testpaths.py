"""Shared paths for tests/blender: no machine-specific defaults.

  SCRIPTS            the pack scripts folder (plugins/studio/skills/blender-mcp/scripts)
  scratch(name)      $STUDIO_SCRATCH/<name>, else <OS temp>/<name>; created
  blender_exe()      run_in_blender.find_blender(): $BLENDER_EXE > PATH > install dirs > Steam libraries; None if absent
  data(env)          path from env var `env` if it exists, else None (owner-only data sets are opt-in)
  skip(msg)          print "SKIP <msg>" + "RESULT: SKIPPED" and exit 0 (missing data is not a failure)
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
SCRIPTS = os.path.join(REPO, "plugins", "studio", "skills", "blender-mcp", "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)


def scratch(name):
    d = os.path.join(os.environ.get("STUDIO_SCRATCH") or tempfile.gettempdir(), name)
    os.makedirs(d, exist_ok=True)
    return d


def blender_exe():
    import run_in_blender
    return run_in_blender.find_blender()


def data(env):
    p = os.environ.get(env)
    return p if p and os.path.exists(p) else None


def skip(msg):
    print("SKIP " + msg)
    print("RESULT: SKIPPED")
    sys.exit(0)
