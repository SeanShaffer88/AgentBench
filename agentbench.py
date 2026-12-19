#!/usr/bin/env python3
"""AgentBench - local AI agent and MCP workbench.

Registry of MCP servers, a real stdio MCP test (initialize + tools/list),
a run log for every test, and local model listing through Ollama.
Stdlib only.
"""
import argparse, json, subprocess, sys, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGISTRY_PATH = HERE / "servers.json"
LOG_DIR = Path.home() / ".agentbench" / "logs"
PROTOCOL_VERSION = "2024-11-05"

def load_registry(path=REGISTRY_PATH):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    names = [s["name"] for s in data["servers"]]
    if len(names) != len(set(names)):
        raise ValueError("duplicate server name in registry")
    return data["servers"]

def validate_server(server):
    problems = []
    for key in ("name", "transport", "command", "args", "description"):
        if key not in server: problems.append(f"missing {key}")
    if server.get("transport") not in ("stdio",):
        problems.append(f"unsupported transport: {server.get('transport')}")
    if not isinstance(server.get("args"), list):
        problems.append("args must be a list")
    return problems

def get_server(name, registry=None):
    registry = registry if registry is not None else load_registry()
    for s in registry:
        if s["name"].lower() == name.lower(): return s
    raise ValueError(f"unknown server: {name}")

def mcp_request(proc, req_id, method, params=None):
    msg = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params is not None: msg["params"] = params
    proc.stdin.write(json.dumps(msg) + "\n"); proc.stdin.flush()
    line = proc.stdout.readline()
    if not line: raise RuntimeError(f"no response to {method}")
    return json.loads(line)

def mcp_notify(proc, method, params=None):
    msg = {"jsonrpc": "2.0", "method": method}
    if params is not None: msg["params"] = params
    proc.stdin.write(json.dumps(msg) + "\n"); proc.stdin.flush()

def test_server(server, timeout=20, popen=subprocess.Popen):
    """Start the server, run initialize and tools/list, then stop it."""
    start = time.time()
    proc = popen([server["command"], *server["args"]],
                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                 stderr=subprocess.PIPE, text=True)
    try:
        init = mcp_request(proc, 1, "initialize", {
            "protocolVersion": PROTOCOL_VERSION, "capabilities": {},
            "clientInfo": {"name": "AgentBench", "version": "1.0.0"}})
        if "error" in init: raise RuntimeError(str(init["error"]))
        mcp_notify(proc, "notifications/initialized")
        tools = mcp_request(proc, 2, "tools/list")
        if "error" in tools: raise RuntimeError(str(tools["error"]))
        tool_names = [t["name"] for t in tools.get("result", {}).get("tools", [])]
        info = init.get("result", {}).get("serverInfo", {})
        return {"server": server["name"], "ok": True,
                "server_info": info, "tools": tool_names,
                "duration_s": round(time.time() - start, 3)}
    finally:
        try: proc.terminate(); proc.wait(timeout=5)
        except Exception: proc.kill()

def log_result(result, log_dir=LOG_DIR):
    log_dir = Path(log_dir); log_dir.mkdir(parents=True, exist_ok=True)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = log_dir / f"runs-{day}.jsonl"
    entry = {"utc": datetime.now(timezone.utc).isoformat(), **result}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    return path

def read_log(log_dir=LOG_DIR):
    entries = []
    for f in sorted(Path(log_dir).glob("runs-*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip(): entries.append(json.loads(line))
    return entries

def list_models(base="http://localhost:11434", opener=None):
    req = urllib.request.Request(base + "/api/tags", headers={"User-Agent": "AgentBench"})
    open_fn = opener or urllib.request.urlopen
    with open_fn(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return [m["name"] for m in data.get("models", [])]

def main(argv=None):
    ap = argparse.ArgumentParser(prog="agentbench", description="Local AI agent and MCP workbench.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("servers", help="list registered MCP servers")
    v = sub.add_parser("validate", help="validate the registry"); v.add_argument("name", nargs="?")
    t = sub.add_parser("test", help="test one server over stdio"); t.add_argument("name")
    t.add_argument("--timeout", type=int, default=20)
    tl = sub.add_parser("tools", help="list a server's tools"); tl.add_argument("name")
    sub.add_parser("models", help="list local Ollama models")
    sub.add_parser("log", help="show the run log")
    args = ap.parse_args(argv)
    if args.cmd == "servers":
        for s in load_registry():
            print(f"{s['name']:12} {s['transport']:6} {s['command']} {' '.join(s['args'])}  -  {s['description']}")
        return 0
    if args.cmd == "validate":
        servers = [get_server(args.name)] if args.name else load_registry()
        bad = 0
        for s in servers:
            problems = validate_server(s)
            print(f"{s['name']}: {'ok' if not problems else '; '.join(problems)}")
            bad += bool(problems)
        return 1 if bad else 0
    if args.cmd in ("test", "tools"):
        server = get_server(args.name)
        try:
            result = test_server(server, timeout=args.timeout)
        except Exception as exc:
            result = {"server": server["name"], "ok": False, "error": str(exc)}
        log_result(result)
        if args.cmd == "tools" and result.get("ok"):
            for name in result["tools"]: print(name)
        else:
            print(json.dumps(result, indent=2))
        return 0 if result.get("ok") else 1
    if args.cmd == "models":
        try:
            models = list_models()
        except Exception as exc:
            print(f"Ollama not reachable: {exc}", file=sys.stderr); return 2
        for m in models: print(m)
        return 0
    if args.cmd == "log":
        for e in read_log():
            state = "ok" if e.get("ok") else "FAIL"
            print(f"{e['utc']}  {e['server']:12} {state}  tools={len(e.get('tools', []))}")
        return 0
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
