"""build_log.py: action log + fair machine-wide GPU queue for headless builds. Plain Python, no bpy.
  python build_log.py DIR mark "<stage>" "<note>"                      note a stage, prints ELAPSED
  python build_log.py DIR run  "<stage>" "<what>" [--gpu] -- <command...>   run and time a command
Appends one JSON line per action to DIR/timelog.jsonl (run_s = work, lock_s = waiting for the GPU, rc = exit code).
--gpu: one render or bake at a time on this machine, first come first served; a killed owner never blocks the queue.
Exit code = the command's own. Queue folder: $STUDIO_SCRATCH or the OS temp dir, /studio_gpuq."""
import json, os, subprocess, sys, tempfile, time
from datetime import datetime


def _hold(path):
    """Create our ticket. While we live it cannot be removed (Windows) or locked (POSIX) by others."""
    f = open(path, "w")
    if os.name != "nt":
        import fcntl
        fcntl.flock(f, fcntl.LOCK_EX)
    return f


def _dead(path):
    """True when the ticket's owner is gone (the ticket is removed)."""
    try:
        if os.name != "nt":
            import fcntl
            with open(path) as f:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.remove(path)
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


def main(a):
    if len(a) < 3 or a[1] not in ("mark", "run") or (a[1] == "run" and "--" not in a):
        print(__doc__)
        return 2
    d, mode, stage = a[:3]
    note = a[3] if len(a) > 3 and a[3] not in ("--", "--gpu") else ""
    os.makedirs(d, exist_ok=True)
    log = os.path.join(d, "timelog.jsonl")
    start = time.time()
    if os.path.exists(log):
        with open(log, encoding="utf8") as f:
            start = json.loads(f.readline()).get("t0", start)
    elapsed = lambda: f"ELAPSED {(time.time() - start) / 60:.1f} min"

    def write(**k):
        row = dict(at=datetime.now().isoformat(timespec="seconds"), t0=round(start, 1), stage=stage, note=note, **k)
        with open(log, "a", encoding="utf8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    if mode == "mark":
        write(kind="mark")
        print(elapsed())
        return 0
    i = a.index("--")
    cmd, ticket, rc, t = a[i + 1:], None, 1, time.time()
    if not cmd:
        print(__doc__)
        return 2
    if "--gpu" in a[3:i]:
        q = os.path.join(os.environ.get("STUDIO_SCRATCH") or tempfile.gettempdir(), "studio_gpuq")
        os.makedirs(q, exist_ok=True)
        me = f"{time.time_ns():020d}_{os.getpid()}"
        ticket = _hold(os.path.join(q, me))
        while not all(_dead(os.path.join(q, n)) for n in sorted(os.listdir(q)) if n < me):
            time.sleep(.2)
    lock_s, t = time.time() - t, time.time()
    try:
        rc = subprocess.run(cmd).returncode
    except OSError as e:
        print(f"[build_log] cannot start: {e}")
    finally:
        run_s = time.time() - t
        if ticket:
            ticket.close()
            try:
                os.remove(os.path.join(q, me))
            except OSError:
                pass
        write(kind="run", run_s=round(run_s, 1), lock_s=round(lock_s, 1), rc=rc, cmd=" ".join(cmd)[:200])
    print(f"[build_log] {run_s:.1f}s run, {lock_s:.1f}s GPU wait, rc={rc} | {elapsed()}")
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
