#!/usr/bin/env python3
"""AgentBench - local AI agent and MCP workbench.

Registry of MCP servers, a real stdio MCP test (initialize + tools/list),
a run log for every test, and local model listing through Ollama.
Stdlib only.
"""
import argparse, json, math, queue, subprocess, sys, threading, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGISTRY_PATH = HERE / "servers.json"
LOG_DIR = Path.home() / ".agentbench" / "logs"
PROTOCOL_VERSION = "2024-11-05"
VERSION = "1.0.1"
DEFAULT_TIMEOUT = 20
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
CLEANUP_GRACE = 0.5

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

def mcp_send(proc, message):
    proc.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
    proc.stdin.flush()


def mcp_request(proc, req_id, method, deadline, params=None):
    msg = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params is not None:
        msg["params"] = params
    mcp_send(proc, msg)
    while time.monotonic() < deadline:
        line = proc.stdout.readline(MAX_RESPONSE_BYTES + 1)
        if not line:
            raise RuntimeError(f"no response to {method}: server closed stdout")
        if len(line) > MAX_RESPONSE_BYTES:
            raise RuntimeError(f"response to {method} exceeds the {MAX_RESPONSE_BYTES}-byte limit")
        if not line.endswith(b"\n"):
            raise RuntimeError(f"incomplete response to {method}")
        try:
            response = json.loads(line.decode("utf-8"))
        except (UnicodeError, ValueError) as exc:
            raise RuntimeError(f"invalid JSON-RPC from server while waiting for {method}") from exc
        if not isinstance(response, dict) or response.get("jsonrpc") != "2.0":
            raise RuntimeError(f"invalid JSON-RPC envelope while waiting for {method}")
        # Ignore server notifications, requests, and responses for other IDs.
        response_id = response.get("id")
        if "method" in response or type(response_id) is not int or response_id != req_id:
            continue
        if "error" in response:
            raise RuntimeError(f"{method} failed: {response['error']}")
        if not isinstance(response.get("result"), dict):
            raise RuntimeError(f"invalid result for {method}")
        return response["result"]
    raise TimeoutError(f"MCP stdio timed out while waiting for {method}")


def stop_server(proc):
    """Stop and reap only the process started by this test."""
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=CLEANUP_GRACE)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=CLEANUP_GRACE)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("could not stop the MCP server process") from exc


def test_server(server, timeout=DEFAULT_TIMEOUT, popen=subprocess.Popen):
    """Run the stdio handshake within one deadline, then stop the child."""
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a positive number of seconds")
    start = time.monotonic()
    deadline = start + timeout
    proc = popen([server["command"], *server["args"]],
                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                 stderr=subprocess.DEVNULL)
    outcome = queue.Queue(maxsize=1)

    def exchange():
        # Only this thread operates on or closes the pipes. Closing a pipe from
        # the caller could wait on the worker's blocked read or write.
        try:
            with proc.stdin, proc.stdout:
                init = mcp_request(proc, 1, "initialize", deadline, {
                    "protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                    "clientInfo": {"name": "AgentBench", "version": VERSION}})
                mcp_send(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})
                tools = mcp_request(proc, 2, "tools/list", deadline)
                result = (init.get("serverInfo", {}), [tool["name"] for tool in tools["tools"]])
        except Exception as exc:
            result = exc
        outcome.put(result)

    worker = threading.Thread(target=exchange, daemon=True, name="agentbench-stdio")
    try:
        worker.start()
        try:
            result = outcome.get(timeout=max(0, deadline - time.monotonic()))
        except queue.Empty as exc:
            raise TimeoutError(f"MCP stdio handshake exceeded {timeout:g} seconds") from exc
        if time.monotonic() >= deadline:
            raise TimeoutError(f"MCP stdio handshake exceeded {timeout:g} seconds")
        if isinstance(result, Exception):
            raise result
        info, tool_names = result
        return {"server": server["name"], "ok": True,
                "server_info": info, "tools": tool_names,
                "duration_s": round(time.monotonic() - start, 3)}
    finally:
        try:
            stop_server(proc)
        finally:
            if worker.ident is None:
                proc.stdin.close()
                proc.stdout.close()
            else:
                worker.join(timeout=CLEANUP_GRACE)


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
    tl = sub.add_parser("tools", help="list a server's tools"); tl.add_argument("name")
    for command in (t, tl):
        command.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                             help="total stdio handshake time in seconds (default: %(default)s)")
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
