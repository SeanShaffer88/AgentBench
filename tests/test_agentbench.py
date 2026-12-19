import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import agentbench as ab

FAKE = Path(__file__).resolve().parent / "fake_mcp_server.py"

def fake_entry():
    return {"name": "fake", "transport": "stdio", "command": sys.executable,
            "args": [str(FAKE)], "description": "Fake MCP server for tests.", "env": []}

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
