#!/usr/bin/env python3
import json, sys
for line in sys.stdin:
    msg = json.loads(line)
    method = msg.get("method")
    if method == "initialize":
        out = {"jsonrpc": "2.0", "id": msg["id"], "result": {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "serverInfo": {"name": "fake-server", "version": "0.1.0"}}}
        print(json.dumps(out), flush=True)
    elif method == "tools/list":
        out = {"jsonrpc": "2.0", "id": msg["id"], "result": {"tools": [
            {"name": "echo", "description": "Echo text", "inputSchema": {"type": "object"}},
            {"name": "ping", "description": "Ping", "inputSchema": {"type": "object"}}]}}
        print(json.dumps(out), flush=True)
