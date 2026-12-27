"""Offline checks of skills/api-mode/scripts/api_run.py. Never uses a real key, spends nothing."""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "plugins/studio/skills/api-mode/scripts/api_run.py"


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_API_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("STUDIO_API_RUN", raising=False)
    spec = importlib.util.spec_from_file_location("api_run", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    project = tmp_path / "project"
    (project / "sub").mkdir(parents=True)
    monkeypatch.chdir(project)
    monkeypatch.setattr(mod, "install_sdk", lambda: None)
    monkeypatch.setattr(mod, "key_window", lambda name: 0)
    return mod


def call(api, monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["api_run.py", *argv])
    return api.main()


def cli(*argv, **env):
    return subprocess.run([sys.executable, str(SCRIPT), *argv], input="task", text=True,
                          capture_output=True, env={**os.environ, **env}).returncode


def test_key_roundtrip_is_not_plain_text(api):
    assert api.load_key("default") is None
    api.save_key("default", "sk-ant-api-test")
    assert api.load_key("default") == "sk-ant-api-test"
    if os.name == "nt":
        assert b"sk-ant" not in api.key_file("default").read_bytes()
    else:
        assert api.key_file("default").stat().st_mode & 0o077 == 0


def test_pasted_key_is_cleaned_and_checked(api):
    good = "sk-ant-" + "x" * 60
    assert api.clean_key(f'\x16 "{good}"\r\n') == good
    assert api.clean_key(f"ANTHROPIC_API_KEY={good}") == good
    assert api.key_problem(good) is None
    for bad in ("sk-ant-admin01-" + "x" * 60, "sk-proj-" + "x" * 60, "sk-ant-api03-abc...wxyz", "\ufeff"):
        assert api.key_problem(bad)


def test_key_name_cannot_leave_the_store(api):
    with pytest.raises(SystemExit):
        api.key_file("../x")


def test_connect_keeps_settings_and_works_from_subfolder(api, monkeypatch):
    call(api, monkeypatch, "connect", "--budget", "15")
    call(api, monkeypatch, "connect", "--model", "claude-sonnet-5-6")
    monkeypatch.chdir("sub")
    config = api.load_config(api.find_root("."))
    assert (config["budget"], config["model"]) == (15, "claude-sonnet-5-6")
    call(api, monkeypatch, "disconnect")
    assert api.find_root(".") is None


def test_run_refuses_without_connection_key_or_when_nested(api, monkeypatch):
    assert cli("run") == 4
    call(api, monkeypatch, "connect")
    assert cli("run") == 2
    api.save_key("default", "sk-ant-api-test")
    assert cli("run", STUDIO_API_RUN="1") == 2


def test_clean_env_drops_other_credentials(api, monkeypatch):
    monkeypatch.setattr(os, "environ", {"ANTHROPIC_AUTH_TOKEN": "x", "CLAUDE_CODE_OAUTH_TOKEN": "x",
                                        "ANTHROPIC_BASE_URL": "x", "PATH": "p"})
    api.clean_env()
    assert os.environ == {"PATH": "p", "STUDIO_API_RUN": "1"}


def test_month_spend_ignores_older_months(api):
    api.HOME.mkdir(parents=True)
    today = api.datetime.date.today().isoformat()
    rows = [{"date": today, "project": "a", "usd": 1.5}, {"date": "2020-01-01", "project": "a", "usd": 9}]
    api.SPEND.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    assert api.month_spend()[1:] == (1.5, {"a": 1.5})
