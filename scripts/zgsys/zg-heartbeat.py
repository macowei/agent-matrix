#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zg-heartbeat.py — 调度者(总管)心跳：定期 POST /v1/agents/heartbeat，保持 bus 里 last_seen 新鲜。

用法: python3 zg-heartbeat.py
可挂 OS 计划任务（每小时错峰）或由定时兜底任务顺带调用。

环境变量:
  ZG_BUS_URL   bus 入口（默认本机 http://127.0.0.1:8787）
  ZG_BUS_TOKEN bus Bearer 令牌（默认读 ~/.config/agent-bus-token.txt）
"""
import json
import os
import urllib.request

BASE = os.environ.get("ZG_BUS_URL", "http://127.0.0.1:8787").rstrip("/")


def token():
    t = os.environ.get("ZG_BUS_TOKEN")
    if t:
        return t.strip()
    p = os.path.expanduser("~/.config/agent-bus-token.txt")
    with open(p, encoding="utf-8") as f:
        return f.read().strip()


def main():
    body = json.dumps({"agent_id": "zongguan", "status": "healthy",
                       "metrics": {"note": "scheduler heartbeat"}}).encode("utf-8")
    req = urllib.request.Request(BASE + "/v1/agents/heartbeat", data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + token())
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


if __name__ == "__main__":
    try:
        print(json.dumps(main(), ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)[:120]}, ensure_ascii=False))
