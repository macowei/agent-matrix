#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zg-chan.py — 通信矩阵 channel CLI（2026-12-31）
往 agent-bus channels/<channel>/<date>.jsonl 追加一行（append-only）。
用法:
  python zg-chan.py --channel user-xiaoling --from user --to xiaoling --kind chat --text "..." \
                    [--project PE] [--task-id PE-001] [--ref "ds:session:turn"] [--bus-dir DIR] [--date YYYY-MM-DD]
"""
import argparse, json, os, datetime

DEFAULT_BUS = os.environ.get("ZG_BUS_DIR", "./agent-bus")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", required=True)
    ap.add_argument("--from", dest="frm", required=True)
    ap.add_argument("--to", required=True)
    ap.add_argument("--kind", default="chat", choices=["chat", "task", "report", "note"])
    ap.add_argument("--project", default="")
    ap.add_argument("--task-id", dest="task_id", default="")
    ap.add_argument("--text", required=True)
    ap.add_argument("--ref", default="")
    ap.add_argument("--bus-dir", default=DEFAULT_BUS)
    ap.add_argument("--date", default="")
    a = ap.parse_args()

    now = datetime.datetime.now().astimezone()
    date = a.date or now.strftime("%Y-%m-%d")
    d = os.path.join(a.bus_dir, "channels", a.channel)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, date + ".jsonl")
    n = 0
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            n = sum(1 for _ in f)
    rec = {
        "id": "c-%s-%04d" % (date.replace("-", ""), n + 1),
        "ts": now.isoformat(timespec="seconds"),
        "channel": a.channel,
        "from": a.frm,
        "to": a.to,
        "kind": a.kind,
        "project": a.project,
        "task_id": a.task_id,
        "text": a.text,
        "ref": a.ref,
    }
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(rec["id"])


if __name__ == "__main__":
    main()

