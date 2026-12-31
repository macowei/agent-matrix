#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zg-bus.py — 总管的 Agent Bus 客户端（派活/查状态/看 agent）
用法:
  python zg-bus.py agents
  python zg-bus.py dispatch <target> <capability> "<prompt>" [--wait 300] [--params key=val,...]
  python zg-bus.py task <task_id> [--wait 300]
  python zg-bus.py tasks [--target codex] [--status PENDING]
环境: ZG_BUS_URL 默认 http://10.15.190.68:8780（NAS 上给 CLAUDE 的 socat → bus 127.0.0.1:8787）
      ZG_BUS_TOKEN 默认读 C:\\agent-workspace\\config\\agent-bus-token.txt
"""
import argparse, json, os, sys, time, urllib.error, urllib.request, uuid

BASE = os.environ.get("ZG_BUS_URL", "http://10.15.190.68:8780").rstrip("/")


def token():
    t = os.environ.get("ZG_BUS_TOKEN")
    if t:
        return t.strip()
    p = r"C:\agent-workspace\config\agent-bus-token.txt"
    with open(p, encoding="utf-8") as f:
        return f.read().strip()


def call(method, path, payload=None, timeout=40):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + token())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return {"error": e.code, "body": json.loads(e.read().decode("utf-8", "replace"))}
        except Exception:
            return {"error": e.code}


def wait_task(tid, secs):
    end = time.time() + secs
    last = None
    while time.time() < end:
        g = call("GET", "/v1/tasks/" + tid)
        st = g.get("status")
        if st != last:
            print(json.dumps({"task_id": tid, "status": st}, ensure_ascii=False))
            last = st
        if st in ("SUCCEEDED", "FAILED", "TIMED_OUT", "CANCELLED"):
            print(json.dumps({"task_id": tid, "status": st, "result": g.get("result"), "error": g.get("error")}, ensure_ascii=False))
            return g
        time.sleep(3)
    print(json.dumps({"task_id": tid, "status": last, "note": "wait timeout"}, ensure_ascii=False))
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["agents", "dispatch", "task", "tasks"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--wait", type=int, default=0)
    ap.add_argument("--params", default="")
    ap.add_argument("--target", default="")
    ap.add_argument("--status", default="")
    a = ap.parse_args()
    if a.cmd == "agents":
        r = call("GET", "/v1/agents")
        print(json.dumps(r, ensure_ascii=False))
    elif a.cmd == "tasks":
        q = []
        if a.target:
            q.append("target=" + a.target)
        if a.status:
            q.append("status=" + a.status)
        r = call("GET", "/v1/tasks" + ("?" + "&".join(q) if q else ""))
        print(json.dumps(r, ensure_ascii=False)[:4000])
    elif a.cmd == "task":
        if a.wait:
            wait_task(a.args[0], a.wait)
        else:
            print(json.dumps(call("GET", "/v1/tasks/" + a.args[0]), ensure_ascii=False))
    else:
        target, cap, prompt = a.args[0], a.args[1], a.args[2]
        params = {"prompt": prompt}
        for kv in (a.params.split(",") if a.params else []):
            if "=" in kv:
                k, v = kv.split("=", 1)
                params[k] = v
        r = call("POST", "/v1/tasks", {"sender": "zongguan", "target": target, "capability": cap,
                                       "params": params, "idempotency_key": "zg-" + uuid.uuid4().hex[:12]})
        tid = r.get("task_id") or (r.get("task") or {}).get("task_id")
        print(json.dumps({"created": tid, "raw": r if not tid else None}, ensure_ascii=False))
        if tid and a.wait:
            wait_task(tid, a.wait)


if __name__ == "__main__":
    main()
