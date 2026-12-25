#!/usr/bin/env python3
"""One MCP tool call through the plugin's server, for demos and checks.

    python3 tests/mcp_call.py list_tasks '{"status":"queued","limit":5}'

Reads the HUB_* environment variables, exactly as the plugin does.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(os.path.dirname(HERE), "server", "hub_mcp.py")


def main():
    tool = sys.argv[1]
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    p = subprocess.Popen([sys.executable, SERVER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True)
    def rpc(method, params=None, mid=1):
        msg = {"jsonrpc": "2.0", "id": mid, "method": method}
        if params is not None:
            msg["params"] = params
        p.stdin.write(json.dumps(msg) + "\n")
        p.stdin.flush()
        return json.loads(p.stdout.readline())
    rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                       "clientInfo": {"name": "cli", "version": "1"}})
    res = rpc("tools/call", {"name": tool, "arguments": args}, mid=2)["result"]
    print(res["content"][0]["text"])
    if res.get("structuredContent"):
        print(json.dumps(res["structuredContent"], indent=2, ensure_ascii=False))
    p.stdin.close()
    p.wait(timeout=5)
    return 0 if not res.get("isError") else 1


if __name__ == "__main__":
    sys.exit(main())
