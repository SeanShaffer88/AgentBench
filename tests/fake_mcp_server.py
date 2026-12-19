#!/usr/bin/env python3
import json, sys, time
mode = sys.argv[1] if len(sys.argv) > 1 else "normal"
if mode == "silent":
    time.sleep(10)
if mode == "noisy":
    sys.stderr.write("x" * (1024 * 1024))
    sys.stderr.flush()
initialized = False
for line in sys.stdin:
    msg = json.loads(line)
    method = msg.get("method")
    if method == "notifications/initialized":
        initialized = True
    if method == "initialize":
        if mode == "split-delay":
            time.sleep(0.6)
        if mode == "partial":
            sys.stdout.write('{"jsonrpc":"2.0",')
            sys.stdout.flush()
            time.sleep(10)
        if mode == "noisy":
            print(json.dumps({"jsonrpc": "2.0", "method": "notifications/message"}), flush=True)
            for wrong_id in (True, 99, "1"):
                print(json.dumps({"jsonrpc": "2.0", "id": wrong_id, "error": {"message": "wrong ID"}}), flush=True)
        if mode == "wrong-id":
            print(json.dumps({"jsonrpc": "2.0", "id": True, "result": {}}), flush=True)
            time.sleep(10)
        out = {"jsonrpc": "2.0", "id": msg["id"], "result": {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "serverInfo": {"name": "fake-server", "version": "0.1.0"}}}
        print(json.dumps(out), flush=True)
    elif method == "tools/list":
        if not initialized:
            raise RuntimeError("missing initialized notification")
        if mode == "split-delay":
            time.sleep(0.6)
        if mode == "rpc-error":
            print(json.dumps({"jsonrpc": "2.0", "id": msg["id"],
                              "error": {"code": -32603, "message": "synthetic error"}}), flush=True)
            continue
        out = {"jsonrpc": "2.0", "id": msg["id"], "result": {"tools": [
            {"name": "echo", "description": "Echo text", "inputSchema": {"type": "object"}},
            {"name": "ping", "description": "Ping", "inputSchema": {"type": "object"}}]}}
        print(json.dumps(out), flush=True)
