"""build_log.py: exit codes, log rows, GPU queue is exclusive and survives a dead owner."""
import json, os, subprocess, sys, time
from pathlib import Path

S = Path(__file__).parents[1] / "plugins/studio/skills/blender-mcp/scripts/build_log.py"


def call(tmp, *a, wait=True):
    env = dict(os.environ, STUDIO_SCRATCH=str(tmp))
    p = subprocess.Popen([sys.executable, str(S), *map(str, a)], env=env, stdout=subprocess.PIPE, text=True)
    return (p.communicate()[0], p.returncode) if wait else p


def rows(d):
    return [json.loads(x) for x in (d / "timelog.jsonl").read_text(encoding="utf8").splitlines()]


def test_mark_run_and_exit_code(tmp_path):
    d = tmp_path / "a"
    assert "ELAPSED" in call(tmp_path, d, "mark", "plan", "start")[0]
    assert call(tmp_path, d, "run", "build", "x", "--", sys.executable, "-c", "raise SystemExit(3)")[1] == 3
    r = rows(d)
    assert [x["kind"] for x in r] == ["mark", "run"] and r[1]["rc"] == 3 and r[0]["t0"] == r[1]["t0"]
    assert call(tmp_path, d, "run", "build", "no command")[1] == 2


def test_gpu_queue_is_exclusive(tmp_path):
    code = f"import time;f=open(r'{tmp_path}/spans','a');a=time.time();time.sleep(.5);f.write(f'{{a}} {{time.time()}}\\n')"
    ps = [call(tmp_path, tmp_path / str(i), "run", "r", "x", "--gpu", "--", sys.executable, "-c", code, wait=False) for i in range(4)]
    assert all(p.wait(30) == 0 for p in ps)
    s = sorted(tuple(map(float, x.split())) for x in (tmp_path / "spans").read_text().splitlines())
    assert len(s) == 4 and all(b[0] >= a[1] for a, b in zip(s, s[1:]))
    assert not os.listdir(tmp_path / "studio_gpuq")


def test_dead_owner_does_not_block(tmp_path):
    q = tmp_path / "studio_gpuq"
    q.mkdir()
    (q / "00000000000000000001_1").write_text("")
    t = time.time()
    assert call(tmp_path, tmp_path / "a", "run", "r", "x", "--gpu", "--", sys.executable, "-c", "pass")[1] == 0
    assert time.time() - t < 5
