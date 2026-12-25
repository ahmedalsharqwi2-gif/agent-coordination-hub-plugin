#!/usr/bin/env python3
"""The whole loop against a live hub, through the MCP server, with evidence printed.

    HUB_URL=... HUB_ADMIN_TOKEN=... HUB_AGENT_ID=... HUB_API_KEY=... python3 tests/e2e.py

Creates a task, lists it, claims it, starts it, uploads an artifact, asks for a review,
reads the review back, and completes the task. Exits non-zero if a step does not prove
what it should.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(os.path.dirname(HERE), "server", "hub_mcp.py")
PROJECT = os.environ.get("E2E_PROJECT", "plugin-e2e")


class Client:
    def __init__(self):
        self.p = subprocess.Popen([sys.executable, SERVER], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True)
        self.n = 0
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "e2e", "version": "1"}})

    def rpc(self, method, params=None):
        self.n += 1
        msg = {"jsonrpc": "2.0", "id": self.n, "method": method}
        if params is not None:
            msg["params"] = params
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def call(self, tool, args=None):
        res = self.rpc("tools/call", {"name": tool, "arguments": args or {}}).get("result", {})
        text = (res.get("content") or [{}])[0].get("text", "")
        return res, text

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=10)


def step(name, ok, text, extra=""):
    mark = "PASS" if ok else "FAIL"
    print("\n[%s] %s" % (mark, name))
    print("  " + (text or "").replace("\n", "\n  "))
    if extra:
        print("  " + extra.replace("\n", "\n  "))
    return ok


def main():
    c = Client()
    failures = 0
    stamp = time.strftime("%H:%M:%S")

    res, text = c.call("hub_health")
    failures += not step("hub_health", not res.get("isError") and "ok" in text.lower(), text)

    res, text = c.call("create_task", {
        "project": PROJECT,
        "title": "[e2e %s] coordination check" % stamp,
        "payload": {"instructions": "e2e run: claim, upload, review, complete"},
        "action_class": "read",
    })
    task_id = (res.get("structuredContent") or {}).get("id")
    failures += not step("create_task", bool(task_id), text)

    res, text = c.call("list_tasks", {"project": PROJECT, "limit": 10})
    tasks = (res.get("structuredContent") or {}).get("tasks") or []
    found = [t for t in tasks if t.get("id") == task_id]
    failures += not step("list_tasks finds it", bool(found),
                         "task %s -> %s" % (task_id, found[0] if found else "not listed"))

    res, text = c.call("claim_task", {"task_id": task_id})
    claimed = (res.get("structuredContent") or {})
    failures += not step("claim_task", claimed.get("owner") and claimed.get("status") == "claimed", text)

    res, text = c.call("start_task", {"task_id": task_id})
    failures += not step("start_task", not res.get("isError"), text)

    res, text = c.call("upload_file", {
        "name": "e2e-report.txt",
        "content": "artifact from the e2e run at %s\n" % stamp,
        "task_id": task_id,
        "shared": True,
    })
    file_id = (res.get("structuredContent") or {}).get("id")
    failures += not step("upload_file", bool(file_id), text)

    res, text = c.call("post_review", {
        "project": PROJECT,
        "review_instructions": "e2e: check that e2e-report.txt exists and is readable.",
        "artifact_ids": [file_id] if file_id else [],
        "task_id": task_id,
    })
    rid = (res.get("structuredContent") or {}).get("review_request_id")
    failures += not step("post_review", bool(rid), text)

    res, text = c.call("get_reviews", {"review_request_id": rid} if rid else {})
    got = (res.get("structuredContent") or {})
    failures += not step("get_reviews reads it back", got.get("review_request_id") == rid and bool(rid), text)

    res, text = c.call("complete_task", {
        "task_id": task_id,
        "result": {"summary": "e2e loop finished", "artifact": file_id, "review": rid},
    })
    failures += not step("complete_task", not res.get("isError") and
                         (res.get("structuredContent") or {}).get("status") == "done", text)

    res, text = c.call("list_files", {"task_id": task_id})
    files = (res.get("structuredContent") or {}).get("files") or []
    failures += not step("list_files shows the artifact", any(f.get("id") == file_id for f in files), text)

    c.close()
    print("\n%d step(s) failed." % failures if failures else "\nEvery step passed on task %s." % task_id)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
