import json, subprocess, sys, time

import pytest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import agentbench as ab

FAKE = Path(__file__).resolve().parent / "fake_mcp_server.py"

def fake_entry(mode='normal'):
    return {"name": "fake", "transport": "stdio", "command": sys.executable,
            "args": [str(FAKE), mode], "description": "Fake MCP server for tests.", "env": []}

def test_registry_valid():
    reg = ab.load_registry()
    assert len(reg) >= 5
    for s in reg:
        assert ab.validate_server(s) == [], s["name"]

def test_validate_catches_problems():
    bad = {"name": "x", "transport": "carrier-pigeon", "args": "nope"}
    problems = ab.validate_server(bad)
    assert any("transport" in p for p in problems)
    assert any("args" in p for p in problems)
    assert any("missing command" in p for p in problems)

def test_get_server_unknown():
    try: ab.get_server("nope"); assert False
    except ValueError: pass

def test_real_stdio_handshake():
    result = ab.test_server(fake_entry(), timeout=10)
    assert result["ok"]
    assert result["server_info"]["name"] == "fake-server"
    assert result["tools"] == ["echo", "ping"]

def test_log_roundtrip(tmp_path):
    ab.log_result({"server": "fake", "ok": True, "tools": ["echo"]}, log_dir=tmp_path)
    entries = ab.read_log(tmp_path)
    assert len(entries) == 1 and entries[0]["server"] == "fake"

def test_models_parse():
    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return json.dumps({"models": [{"name": "llama3.2"}, {"name": "qwen3"}]}).encode()
    models = ab.list_models(opener=lambda req, timeout=10: Resp())
    assert models == ["llama3.2", "qwen3"]


def test_drains_stderr_and_ignores_unrelated_messages():
    result = ab.test_server(fake_entry("noisy"), timeout=4)
    assert result["server_info"]["name"] == "fake-server"
    assert result["tools"] == ["echo", "ping"]


@pytest.mark.parametrize("mode, timeout", [("silent", 0.35), ("partial", 0.35),
                                             ("wrong-id", 0.35), ("split-delay", 1)])
def test_deadline_and_reap(mode, timeout):
    children = []

    def spawn(*args, **kwargs):
        proc = subprocess.Popen(*args, **kwargs)
        children.append(proc)
        return proc

    start = time.monotonic()
    try:
        with pytest.raises(TimeoutError, match="timed out|exceeded"):
            ab.test_server(fake_entry(mode), timeout=timeout, popen=spawn)
        assert time.monotonic() - start < timeout + 2
        assert len(children) == 1
        assert children[0].poll() is not None
        assert children[0].stdin.closed
        assert children[0].stdout.closed
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=2)


def test_matching_rpc_error_fails_clearly():
    with pytest.raises(RuntimeError, match="tools/list failed:.*synthetic error"):
        ab.test_server(fake_entry("rpc-error"), timeout=4)


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan")])
def test_invalid_timeout_does_not_spawn(timeout):
    def no_spawn(*args, **kwargs):
        pytest.fail("invalid timeout started a subprocess")

    with pytest.raises(ValueError, match="positive"):
        ab.test_server(fake_entry(), timeout=timeout, popen=no_spawn)


@pytest.mark.parametrize("command, mode, timeout, expected_status", [
    ("tools", "normal", "4", 0),
    ("test", "silent", "0.35", 1),
    ("tools", "silent", "0.35", 1),
])
def test_cli_entry_point(tmp_path, command, mode, timeout, expected_status):
    wrapper = (
        "from pathlib import Path; import sys; import agentbench as ab; "
        f"ab.get_server = lambda name: {fake_entry(mode)!r}; "
        f"real_log = ab.log_result; ab.log_result = lambda data: real_log(data, Path({str(tmp_path)!r})); "
        "raise SystemExit(ab.main(sys.argv[1:]))"
    )
    run = subprocess.run(
        [sys.executable, "-c", wrapper, command, "fake", "--timeout", timeout],
        cwd=FAKE.parent.parent, capture_output=True, text=True, timeout=5,
    )
    assert run.returncode == expected_status, run.stderr
    entries = ab.read_log(tmp_path)
    assert len(entries) == 1
    if expected_status == 0:
        assert run.stdout.splitlines() == ["echo", "ping"]
        assert entries[0]["ok"] is True
    else:
        assert "exceeded" in json.loads(run.stdout)["error"]
        assert entries[0]["ok"] is False
