#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zg-screen-collect.py — AI 大屏 v1 collector（读 agent-bus bus.db + DSH cost-meter + EVO 打分）
在 NAS 上运行，写 <bus-dir>/dashboard/screen.json；本地 serve 读它即可。
用法: python3 zg-screen-collect.py [--bus-dir /vol1/1000/NAS-DSH/agent-bus] [--cost-ledger PATH] [--out PATH]
"""
import argparse, datetime, glob, json, os, sqlite3, time

TARGET_TITLE = {"caishen": "每日进化巡检", "codex": "代码任务", "xiaoling": "小灵任务", "doubao": "豆包对话", "adk": "ADK 任务", "zongguan": "总管任务"}


def task_title(params, target=""):
    try:
        p = json.loads(params or "{}")
    except Exception:
        p = {}
    if not isinstance(p, dict):
        return TARGET_TITLE.get(target, "任务请求")
    q = p.get("question") or p.get("title") or p.get("prompt") or p.get("text") or p.get("task") or ""
    if q:
        q = str(q).replace("只回复四个字：", "").replace("只回复四个字:", "").strip()
        return q[:18]
    if p.get("path"):
        return ("查看 " + str(p["path"]))[:18]
    if p.get("cmd"):
        return ("执行 " + str(p["cmd"]))[:18]
    return TARGET_TITLE.get(target, "任务请求")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bus-dir", default="/vol1/1000/NAS-DSH/agent-bus")
    ap.add_argument("--cost-ledger", default="/vol1/1000/.dsh/storages/cost-meter/ledger.json")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    bus = a.bus_dir
    out = a.out or os.path.join(bus, "dashboard", "screen.json")
    data = {"generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "ok": True}

    # --- agent-bus ---
    agents, task_counts, events, tasks = [], {}, [], []
    try:
        con = sqlite3.connect("file:%s?mode=ro" % os.path.join(bus, "data", "bus.db"), uri=True)
        for r in con.execute("select agent_id,node_id,status,last_seen,capabilities from agents order by agent_id"):
            caps = []
            try:
                caps = json.loads(r[4] or "[]")
            except Exception:
                pass
            agents.append({"id": r[0], "node": r[1], "status": r[2], "last_seen": r[3], "caps": len(caps)})
        for st, n in con.execute("select status,count(*) from tasks group by status"):
            task_counts[st] = n
        for r in con.execute("select id,task_id,ts,type,actor,payload from events order by id desc limit 24"):
            p = r[5] or "{}"
            try:
                p = json.loads(p)
            except Exception:
                p = {"raw": str(p)[:80]}
            events.append({"id": r[0], "task_id": r[1], "ts": r[2], "type": r[3], "actor": r[4], "payload": p})
        for r in con.execute("select task_id,initiator,target,type,status,created_at,finished_at,params from tasks order by created_at desc limit 16"):
            tasks.append({"task_id": r[0], "initiator": r[1] or "zongguan", "target": r[2], "type": r[3], "status": r[4],
                          "created_at": r[5], "finished_at": r[6], "title": task_title(r[7], r[2] or "")})
        con.close()
    except Exception as e:
        data["bus_error"] = str(e)
    # live detection: online=green(活跃心跳) / working=yellow(有任务在跑) / offline=red(心跳过期)
    try:
        active_targets = set()
        con2 = sqlite3.connect("file:%s?mode=ro" % os.path.join(bus, "data", "bus.db"), uri=True)
        for r in con2.execute("select distinct target from tasks where status in ('RUNNING','CLAIMED','IN_PROGRESS')"):
            if r[0]:
                active_targets.add(r[0])
        con2.close()
    except Exception:
        active_targets = set()
    nowts = time.time()
    for ag in agents:
        try:
            age = nowts - float(ag.get("last_seen") or 0)
        except Exception:
            age = 1e9
        ag["age"] = int(age)
        if ag["id"] == "zongguan":
            ag["live"] = "working" if ag["id"] in active_targets else "online"
        elif age > 300:
            ag["live"] = "offline"
        elif ag["id"] in active_targets:
            ag["live"] = "working"
        else:
            ag["live"] = "online"
    data["agents"] = agents
    data["task_counts"] = task_counts
    data["events"] = events
    data["tasks"] = tasks

    # --- cost-meter ---
    days, cost_tot = [], {"calls": 0, "input": 0, "output": 0, "cacheRead": 0, "cost": 0.0}
    try:
        led = json.load(open(a.cost_ledger, encoding="utf-8"))
        dd = led.get("days", {})
        for k in sorted(dd.keys())[-30:]:
            d = dd[k]
            row = {"date": k, "calls": d.get("calls", 0), "input": d.get("input", 0), "output": d.get("output", 0),
                   "cacheRead": d.get("cacheRead", 0), "cost": round(float(d.get("cost", 0) or 0), 4)}
            days.append(row)
            for kk in cost_tot:
                cost_tot[kk] += row[kk]
        cost_tot["cost"] = round(cost_tot["cost"], 4)
    except Exception as e:
        data["cost_error"] = str(e)
    data["cost_days"] = days
    data["cost_totals_30d"] = cost_tot
    data["agent_tokens"] = {"xiaoling": [{"date": d["date"], "calls": d["calls"], "input": d["input"], "output": d["output"], "cacheRead": d["cacheRead"]} for d in days]}

    # --- EVO ---
    evo = {"date": "", "total": 0, "categories": {}, "conclusions": {}, "top": []}
    try:
        files = sorted(glob.glob(os.path.join(bus, "brain", "data", "evo", "scored-*.json")))
        if files:
            j = json.load(open(files[-1], encoding="utf-8"))
            evo = {"date": j.get("date", ""), "total": j.get("total", 0), "categories": j.get("categories", {}), "conclusions": j.get("conclusions", {})}
            tops = [x for x in j.get("items", []) if x.get("conclusion") in ("适合当前用", "升级有用", "薅羊毛")]
            tops.sort(key=lambda x: (-int(x.get("relevance", 0)), {"适合当前用": 0, "升级有用": 1, "薅羊毛": 2}.get(x.get("conclusion"), 3)))
            evo["top"] = [{"id": x.get("id", ""), "t": (x.get("title") or "")[:90], "c": x.get("category"), "r": x.get("relevance"), "k": x.get("conclusion"), "n": (x.get("note") or "")[:96], "s": x.get("source"), "u": x.get("url", "")} for x in tops[:15]]
            src_cnt = {}
            for x in j.get("items", []):
                k = x.get("source") or "?"
                src_cnt[k] = src_cnt.get(k, 0) + 1
            evo["sources"] = src_cnt
    except Exception as e:
        evo["error"] = str(e)
    data["evo"] = evo

    # --- 记忆 brain/common ---
    brain = {"files": [], "changelog": []}
    try:
        common = os.path.join(bus, "brain", "common")
        if os.path.isdir(common):
            for fn in sorted(os.listdir(common)):
                if fn.endswith(".md") and fn != "CHANGELOG.md":
                    brain["files"].append({"name": fn, "bytes": os.path.getsize(os.path.join(common, fn))})
        cl = os.path.join(common, "CHANGELOG.md")
        if os.path.exists(cl):
            brain["changelog"] = [x.strip() for x in open(cl, encoding="utf-8", errors="ignore").read().splitlines() if x.strip()][-6:]
    except Exception:
        pass
    data["brain_common"] = brain

    # --- 通信矩阵/记忆/仓库 ---
    chan = {"channels": 0, "rows": 0, "mirror_rows": 0}
    try:
        for p in glob.glob(os.path.join(bus, "channels", "*", "*.jsonl")):
            chan["channels"] += 1
            chan["rows"] += sum(1 for _ in open(p, encoding="utf-8", errors="ignore"))
        for p in glob.glob(os.path.join(bus, "mirror", "*.jsonl")):
            chan["mirror_rows"] += sum(1 for _ in open(p, encoding="utf-8", errors="ignore"))
    except Exception:
        pass
    data["comm"] = chan
    try:
        data["gh"] = json.load(open(os.path.join(bus, "data", "gh-feedback.json"), encoding="utf-8")).get("issue_count", 0)
    except Exception:
        data["gh"] = 0
    try:
        snap = os.path.join(bus, "brain", "snapshot")
        data["brain_snapshots"] = sorted(os.listdir(snap)) if os.path.isdir(snap) else []
    except Exception:
        data["brain_snapshots"] = []

    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out + ".tmp"
    json.dump(data, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, out)
    print(json.dumps({"ok": True, "out": out, "agents": len(agents), "tasks": sum(task_counts.values()),
                      "events": len(events), "cost_days": len(days), "evo": evo.get("total", 0)}, ensure_ascii=False))

if __name__ == "__main__":
    main()
